"""Universal Hive Parquet Lake converter for inpe-fetcher.

Dois datasets, que juntos cobrem de 1998 em diante sem sobreposição:

* ``focos`` (``ano=/mes=``): os focos de 2023 em diante, com ``id``. Um Parquet
  por mês, com o arquivo mensal e, no mês aberto, os diários que o mensal ainda não
  cobre (o mensal é regravado de madrugada, o diário do dia várias vezes). Um foco
  que está nos dois entra uma vez só: o mensal vence e o diário perde as linhas
  cujo ``id`` já está nele;
* ``focos-historico`` (``ano=``): os anuais de todos os satélites de 1998 a 2022,
  sem ``id``. De 2023 em diante o anual existe na fonte, mas o mensal manda (tem
  ``id``), então o anual desses anos não vai para o lake.

O Parquet é tipado pelo contrato de colunas de cada dataset
(``contratos/<dataset_id>.columns.toml``, empacotado e lido por :func:`contrato`):
nomes descritivos (``latitude``, ``nome_uf``, ``codigo_municipio_ibge``...), latitude,
longitude, dias sem chuva, precipitação, risco de fogo e potência radiativa em
``float64`` e o instante da passagem do satélite em ``timestamp_utc``. Os espaços
das pontas que a fonte põe em latitude e longitude saem na conversão. Campo vazio é
nulo e o ``-999`` que a fonte usa para "sem valor" continua ``-999`` (a fonte não o
explica); ``id``, códigos e nomes seguem texto. Nenhuma coluna é descartada e
nenhuma linha se perde: valor que não casa com o tipo vira nulo, dentro do limite
do contrato, é contado e vai para os avisos da conversão.

O conversor não usa o ``SpecLakeConverter`` porque o ``focos`` junta vários brutos
num Parquet só, com regra de cobertura entre eles (``write_group``).
"""

from __future__ import annotations

import contextlib
import csv
import io
import logging
import os
import re
import shutil
import tempfile
import zipfile
from collections.abc import Sequence
from dataclasses import dataclass, field
from functools import cache
from importlib import resources
from pathlib import Path

import polars as pl

try:
    from quantilica.analytics.lake import (
        LAKE_SCRATCH_ENV,
        ConvertResult,
        GroupMember,
        LakeWriter,
    )
except ImportError as exc:
    raise ImportError(
        "inpe_fetcher.lake requer o extra 'analysis': "
        "uv add 'inpe-fetcher[analysis]' "
        "--index https://index.quantilica.com/simple/"
    ) from exc

from quantilica.analytics.lake_tipos import TiposError, conform_polars
from quantilica.analytics.schema import DataContract
from quantilica.core.lake import (
    SCHEMA_VERSION,
    DatasetDescriptor,
    Planned,
    composite_file_key,
    partition_types_for,
    select_current,
)

from inpe_fetcher import __version__

from .constants import ANO_FIM_HISTORICO, COLUNAS

__all__ = [
    "PARTICOES",
    "SOURCE_ID",
    "Bruto",
    "InpeConverter",
    "contrato",
    "converter",
    "ler_brutos",
]

logger = logging.getLogger(__name__)

SOURCE_ID = "inpe"
CONTRACTS_PACKAGE = "inpe_fetcher"
CONTRACTS_DIR = "contratos"
CONTRACT_SUFFIX = ".columns.toml"


@cache
def contrato(dataset_id: str) -> DataContract:
    """Contrato de colunas empacotado de ``dataset_id`` (em cache).

    O contrato é ``contratos/<dataset_id>.columns.toml`` dentro do pacote, lido por
    :mod:`importlib.resources` para valer também a partir de uma wheel.

    Raises:
        FileNotFoundError: O dataset não tem contrato empacotado.
        ContratoInvalido: O contrato quebra as regras de um contrato tipado.
    """
    resource = (
        resources.files(CONTRACTS_PACKAGE)
        / CONTRACTS_DIR
        / f"{dataset_id}{CONTRACT_SUFFIX}"
    )
    if not resource.is_file():
        raise FileNotFoundError(
            f"sem contrato de colunas empacotado para {dataset_id!r}"
        )
    return DataContract.from_toml(resource.read_text(encoding="utf-8"))


def _uma_linha(exc: BaseException, limite: int = 900) -> str:
    """A mensagem de erro em uma linha, para a falha de cast manter coluna e exemplos.

    O motor lista as colunas nas linhas depois da primeira; ficar só com a primeira
    esconderia qual coluna quebrou.
    """
    partes = [linha.strip() for linha in str(exc).splitlines() if linha.strip()]
    texto = " ".join(partes) if partes else repr(exc)
    return texto if len(texto) <= limite else texto[: limite - 1] + "…"


PARTICOES: dict[str, tuple[str, ...]] = {
    "focos": ("ano", "mes"),
    "focos-historico": ("ano",),
}
"""Chaves de partição de cada dataset do lake."""

_NOME = re.compile(
    r"^(?P<grupo>focos-[a-z-]+)_(?P<ano>\d{4})(?:-(?P<mes>\d{2}))?"
    r"(?:-(?P<dia>\d{2}))?@(?P<carimbo>\d{8})"
)
_EXTENSOES = frozenset({".csv", ".zip"})


@dataclass(frozen=True)
class Bruto:
    """Um arquivo bruto do INPE, com o que o nome diz dele.

    Attributes:
        path: O arquivo.
        grupo: Pasta do bruto (``focos-mensal``, ``focos-diario``,
            ``focos-historico``).
        ano: Ano do arquivo.
        mes: Mês (mensal e diário) ou ``None``.
        dia: Dia (diário) ou ``None``.
        carimbo: ``Last-Modified`` da fonte, ``AAAAMMDD`` (a versão do arquivo).
    """

    path: Path
    grupo: str
    ano: int
    mes: int | None
    dia: int | None
    carimbo: str

    @property
    def data(self) -> str:
        """``AAAAMMDD`` do dia de um diário."""
        return f"{self.ano:04d}{self.mes or 0:02d}{self.dia or 0:02d}"


def _bruto(path: Path) -> Bruto | None:
    achado = _NOME.match(path.name)
    if achado is None:
        return None
    return Bruto(
        path,
        achado["grupo"],
        int(achado["ano"]),
        int(achado["mes"]) if achado["mes"] else None,
        int(achado["dia"]) if achado["dia"] else None,
        achado["carimbo"],
    )


def _arquivos(pasta: Path) -> list[Path]:
    if not pasta.is_dir():
        return []
    return sorted(
        p
        for p in pasta.iterdir()
        if p.is_file() and p.suffix.lower() in _EXTENSOES and not p.name.startswith(".")
    )


def ler_brutos(raiz: Path, grupo: str) -> tuple[list[Bruto], list[Bruto]]:
    """Os brutos de uma pasta do bruto: ``(vigentes, superados)``.

    A versão vigente de cada arquivo lógico é a de carimbo mais novo; as outras são
    versões anteriores (``superado``). Arquivo com nome fora do padrão é ignorado.
    """
    arquivos = _arquivos(raiz / grupo)
    vigentes = set(select_current(arquivos))
    atuais: list[Bruto] = []
    antigos: list[Bruto] = []
    for caminho in arquivos:
        bruto = _bruto(caminho)
        if bruto is None:
            continue
        (atuais if caminho in vigentes else antigos).append(bruto)
    return atuais, antigos


def _coberto(diario: Bruto, mensal: Bruto | None) -> bool:
    """O mensal do mês já traz o dia do diário.

    O mensal é regravado de madrugada com os dias até a véspera da gravação, e o
    carimbo do nome é a data dessa gravação: ele cobre os dias anteriores a ela.
    O diário da própria data do carimbo (o dia em curso) não é coberto.
    """
    return mensal is not None and mensal.carimbo > diario.data


@dataclass
class _Mes:
    mensal: Bruto | None = None
    diarios: list[Bruto] = field(default_factory=list)
    cobertos: list[Bruto] = field(default_factory=list)


def _meses(raiz: Path) -> tuple[dict[tuple[int, int], _Mes], list[Bruto]]:
    """O que alimenta cada mês do ``focos`` e os brutos que ficam de fora.

    Returns:
        tuple: ``{(ano, mes): _Mes}`` (o mensal vigente, os diários que entram e os
        diários cobertos pelo mensal) e as versões anteriores de mensais e diários.
    """
    mensais, antigos_m = ler_brutos(raiz, "focos-mensal")
    diarios, antigos_d = ler_brutos(raiz, "focos-diario")
    meses: dict[tuple[int, int], _Mes] = {}
    for mensal in mensais:  # todos os mensais antes: a cobertura depende deles
        assert mensal.mes is not None
        meses.setdefault((mensal.ano, mensal.mes), _Mes()).mensal = mensal
    for diario in diarios:
        assert diario.mes is not None
        mes = meses.setdefault((diario.ano, diario.mes), _Mes())
        destino = mes.cobertos if _coberto(diario, mes.mensal) else mes.diarios
        destino.append(diario)
    return meses, [*antigos_m, *antigos_d]


# --- leitura dos CSVs ----------------------------------------------------------


def _ler_texto(caminho: Path) -> pl.LazyFrame:
    """A leitura de um CSV do INPE: tudo texto, campo vazio é nulo.

    Os nomes e os tipos entram depois, pelo contrato.
    """
    return pl.scan_csv(
        caminho,
        separator=",",
        has_header=True,
        infer_schema=False,
        encoding="utf8",
        quote_char='"',
        truncate_ragged_lines=False,
    )


def _cabecalho(caminho: Path) -> tuple[str, ...]:
    """O cabeçalho de um bruto (CSV ou ZIP de um CSV), sem extrair nada."""
    if caminho.suffix.lower() != ".zip":
        with open(caminho, encoding="utf-8-sig", newline="") as fh:
            return tuple(next(csv.reader(fh), ()))
    with zipfile.ZipFile(caminho) as zf:
        membros = [n for n in zf.namelist() if n.lower().endswith(".csv")]
        if len(membros) != 1:
            raise ValueError(f"{caminho.name}: esperava 1 CSV no ZIP, achei {membros}")
        with zf.open(membros[0]) as bruto:
            texto = io.TextIOWrapper(bruto, encoding="utf-8-sig", newline="")
            return tuple(next(csv.reader(texto), ()))


def _conferir(caminho: Path, esquema: str) -> None:
    """Falha, dizendo o que mudou, se o cabeçalho não é o da família de esquema."""
    esperado, achado = COLUNAS[esquema], _cabecalho(caminho)
    if achado != esperado:
        novas = [c for c in achado if c not in esperado]
        faltam = [c for c in esperado if c not in achado]
        raise ValueError(
            f"{caminho.name}: cabeçalho diferente do esquema '{esquema}' "
            f"(colunas novas: {novas}; ausentes: {faltam}); "
            "uma era nova de esquema pede um dataset próprio"
        )


def _scratch() -> str | None:
    return os.environ.get(LAKE_SCRATCH_ENV) or None


def _csv_do_bruto(path: Path, pilha: contextlib.ExitStack) -> Path:
    """O CSV de um bruto: o próprio arquivo, ou o único CSV do ZIP, extraído.

    O nome do membro varia (``focos_br_todos-sats_2000.csv`` ou
    ``tmp/focos_br_todos-sats_2000.csv``); só importa que haja um.
    """
    if path.suffix.lower() != ".zip":
        return path
    with zipfile.ZipFile(path) as zf:
        membros = [n for n in zf.namelist() if n.lower().endswith(".csv")]
        if len(membros) != 1:
            raise ValueError(f"{path.name}: esperava 1 CSV no ZIP, achei {membros}")
        pasta = Path(tempfile.mkdtemp(prefix="inpe-", dir=_scratch()))
        pilha.callback(shutil.rmtree, pasta, True)
        destino = pasta / Path(membros[0]).name
        with zf.open(membros[0]) as origem, open(destino, "wb") as saida:
            shutil.copyfileobj(origem, saida, 1 << 24)
    return destino


def _aviso(arquivo: str, falhas: dict[str, int]) -> str:
    colunas = ", ".join(f"{c} ({n})" for c, n in falhas.items())
    return (
        f"{arquivo}: valores fora do formato do tipo viraram nulo, por coluna: "
        f"{colunas}"
    )


# --- conversor -----------------------------------------------------------------


class InpeConverter:
    """Converte os brutos do INPE para o lake e diz o que cada bruto alimenta."""

    source_id = SOURCE_ID

    def __init__(self, *, version: str) -> None:
        self.version = version

    def datasets(self) -> list[str]:
        """Ids dos datasets que o conversor grava no lake."""
        return list(PARTICOES)

    def _descritor(self, dataset_id: str) -> DatasetDescriptor:
        chaves = PARTICOES[dataset_id]
        return DatasetDescriptor(
            source_id=SOURCE_ID,
            dataset_id=dataset_id,
            alias=dataset_id,
            partition_keys=list(chaves),
            partition_types=partition_types_for(chaves),
            schema_version=SCHEMA_VERSION,
        )

    # -- inventário ----------------------------------------------------------

    def inventory(self, input_dir: Path) -> list[Planned]:
        """Para cada bruto, o dataset que ele alimenta (ou por que não gera Parquet).

        ``superado``: versão anterior de um arquivo, diário que o mensal já cobre
        e anual de 2023 em diante (o mensal, com ``id``, o substitui). Arquivos fora
        das pastas dos três grupos coletados não são listados.
        """
        raiz = Path(input_dir)
        if not raiz.is_dir():
            return []
        planejado: list[Planned] = []
        meses, antigos = _meses(raiz)
        for mes in meses.values():
            if mes.mensal is not None:
                planejado.append(Planned(mes.mensal.path, dataset="focos"))
            planejado.extend(Planned(b.path, dataset="focos") for b in mes.diarios)
            planejado.extend(
                Planned(b.path, skip_reason="superado") for b in mes.cobertos
            )
        planejado.extend(Planned(b.path, skip_reason="superado") for b in antigos)
        anuais, antigos_a = ler_brutos(raiz, "focos-historico")
        for bruto in anuais:
            if bruto.ano <= ANO_FIM_HISTORICO:
                planejado.append(Planned(bruto.path, dataset="focos-historico"))
            else:
                planejado.append(Planned(bruto.path, skip_reason="superado"))
        planejado.extend(Planned(b.path, skip_reason="superado") for b in antigos_a)
        return sorted(planejado, key=lambda p: str(p.path))

    # -- conversão -----------------------------------------------------------

    def convert(
        self,
        input_dir: Path | str,
        lake_dir: Path | str,
        *,
        datasets: Sequence[str] | None = None,
        force: bool = False,
    ) -> ConvertResult:
        """Converte a versão vigente de cada bruto; o que já está no lake é pulado."""
        resultado = ConvertResult()
        raiz, lago = Path(input_dir), Path(lake_dir)
        if not raiz.is_dir():
            resultado.errors.append(f"diretório '{raiz}' não existe")
            return resultado
        pedidos = list(datasets) if datasets is not None else self.datasets()
        for nome in pedidos:
            if nome not in PARTICOES:
                resultado.errors.append(f"dataset desconhecido: {nome}")
        if "focos" in pedidos:
            self._focos(raiz, lago, resultado, force=force)
        if "focos-historico" in pedidos:
            self._historico(raiz, lago, resultado, force=force)
        return resultado

    def _historico(
        self, raiz: Path, lago: Path, resultado: ConvertResult, *, force: bool
    ) -> None:
        anuais, _ = ler_brutos(raiz, "focos-historico")
        alvo = sorted((b for b in anuais if b.ano <= ANO_FIM_HISTORICO), key=_ordem)
        if not alvo:
            return
        escritor = LakeWriter(
            lago / SOURCE_ID / "focos-historico",
            self._descritor("focos-historico"),
            force=force,
        )
        tipado = contrato("focos-historico")
        with escritor.session():
            for bruto in alvo:
                try:
                    _conferir(bruto.path, "anual-todos-satelites")
                    feito = escritor.write_duckdb(
                        bruto.path,
                        partitions={"ano": bruto.ano},
                        separator=",",
                        encoding="utf-8",
                        header=True,
                        converter=f"{SOURCE_ID}-fetcher {self.version}",
                        quote='"',
                        escape='"',
                        decimal_comma=False,
                        members="*.csv",
                        contract=tipado,
                    )
                except Exception as exc:
                    resultado.errors.append(f"{bruto.path.name}: {_uma_linha(exc)}")
                    continue
                if feito.status == "skipped":
                    resultado.skipped += 1
                    continue
                resultado.converted += 1
                if falhas := {c: n for c, n in feito.cast_nulls.items() if n}:
                    aviso = _aviso(bruto.path.name, falhas)
                    logger.warning(aviso)
                    resultado.warnings.append(aviso)

    def _focos(
        self, raiz: Path, lago: Path, resultado: ConvertResult, *, force: bool
    ) -> None:
        meses, _ = _meses(raiz)
        if not meses:
            return
        tipado = contrato("focos")
        escritor = LakeWriter(
            lago / SOURCE_ID / "focos", self._descritor("focos"), force=force
        )
        with escritor.session():
            for (ano, mes), plano in sorted(meses.items()):
                brutos = [plano.mensal] if plano.mensal else []
                brutos += sorted(plano.diarios, key=_ordem)
                grupo = f"focos_{ano}{mes:02d}"
                particoes = {"ano": ano, "mes": mes}
                try:
                    # Antes de ler qualquer CSV: o mês que já está no lake com os
                    # mesmos brutos e o mesmo contrato é pulado sem tipar nada.
                    leves = [
                        GroupMember(
                            src=b.path,
                            data=pl.DataFrame(),
                            key=composite_file_key(b.path),
                            contract=tipado,
                        )
                        for b in brutos
                    ]
                    if escritor.is_current_group(
                        grupo,
                        leves,
                        partitions=particoes,
                        contract_version=tipado.version,
                        member_stats=True,
                    ):
                        resultado.skipped += len(brutos)
                        continue
                    with contextlib.ExitStack() as pilha:
                        membros = [
                            self._membro(b, plano.mensal, pilha, resultado.warnings)
                            for b in brutos
                        ]
                        feito = escritor.write_group(
                            grupo,
                            membros,
                            partitions=particoes,
                            converter=f"{SOURCE_ID}-fetcher {self.version}",
                            contract_version=tipado.version,
                            member_stats=True,
                        )
                except Exception as exc:
                    resultado.errors.append(
                        f"focos ano={ano} mes={mes:02d}: {_uma_linha(exc)}"
                    )
                    continue
                resultado.converted += len(feito.written)
                resultado.skipped += len(feito.kept)

    def _membro(
        self,
        bruto: Bruto,
        mensal: Bruto | None,
        pilha: contextlib.ExitStack,
        avisos: list[str],
    ) -> GroupMember:
        """O membro de um bruto no grupo do mês, já tipado pelo contrato.

        O mensal entra inteiro. O diário perde as linhas cujo ``id`` já está no
        mensal do mesmo mês (a regra de cobertura por data deixa de fora o diário
        que o mensal já traz; este filtro cobre o resto, as linhas que as duas
        gravações têm em comum). Valor que não casa com o tipo vira nulo, dentro do
        limite do contrato, e entra em ``avisos``.

        Raises:
            ValueError: O cabeçalho não é o do esquema ``focos``.
            LakeError: Mais valores fora do tipo do que o contrato tolera, ou
                coluna que o contrato não declara (mensagem completa do motor).
        """
        tipado = contrato("focos")
        _conferir(bruto.path, "focos")
        quadro = _ler_texto(_csv_do_bruto(bruto.path, pilha))
        if mensal is not None and bruto.grupo != "focos-mensal":
            ids = _ler_texto(_csv_do_bruto(mensal.path, pilha)).select("id")
            quadro = quadro.join(ids, on="id", how="anti")
        try:
            conforme = conform_polars(quadro, tipado, partition_keys=("ano", "mes"))
        except TiposError as exc:
            raise ValueError(f"{bruto.path.name}: {exc}") from exc
        if conforme.cast_nulls:
            aviso = _aviso(bruto.path.name, dict(conforme.cast_nulls))
            logger.warning(aviso)
            avisos.append(aviso)
        return GroupMember(
            src=bruto.path,
            data=conforme.data,
            key=composite_file_key(bruto.path),
            contract=tipado,
            cast_nulls=conforme.cast_nulls,
            cast_report=conforme.cast_report,
            missing_columns=conforme.missing,
        )


def _ordem(bruto: Bruto) -> tuple[int, int, int, str]:
    return (bruto.ano, bruto.mes or 0, bruto.dia or 0, bruto.carimbo)


converter = InpeConverter(version=__version__)
