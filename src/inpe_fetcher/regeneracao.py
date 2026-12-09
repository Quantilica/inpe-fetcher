"""Arquivo regravado sem mudança de dado: o detector de regeração (P2) no fluxo.

O INPE regrava arquivos já publicados: o mês em curso todo dia, anos fechados de
tempos em tempos (o mensal de 2024 inteiro em junho de 2026, os anuais de 1998 a
2002 na mesma época). ``Last-Modified`` e ETag mudam, o carimbo ``@AAAAMMDD`` do
nome sai do ``Last-Modified`` e o ZIP traz a data de gravação do membro, então o
sha256 do bruto muda sem o dado mudar, e o lake, que decide por ele, reconverteria
tudo.

Depois de cada download, :func:`reconciliar` compara o conteúdo normalizado do
arquivo novo (sem BOM, sem diferença de quebra de linha, dentro do ZIP) com o da
versão anterior, com o ``quantilica.core.regeneration``:

* ``skipped``: o dado é o mesmo. O arquivo novo é descartado, a versão anterior
  continua vigente (e o lake a pula pelo sha256) e o manifesto dela anota a
  conferência em ``metadata["verificado_em"]``;
* ``changed``: o dado mudou. As duas versões ficam lado a lado e o manifesto
  novo guarda o hash do conteúdo, para a próxima conferência não reler o arquivo
  anterior;
* ``new``: primeira versão; só grava o hash.

Os CSVs do INPE não têm coluna de carimbo de geração (conferido em 09/12/2026 nas
três famílias de esquema), então a regra não ignora coluna nenhuma: só o
contêiner (BOM, quebra de linha, ZIP) é normalizado.
"""

from __future__ import annotations

import contextlib
import dataclasses
import datetime as dt
import logging
import re
import zipfile
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from quantilica.core.dates import isoformat_utc
from quantilica.core.lake import file_key
from quantilica.core.manifests import (
    DownloadManifest,
    manifest_sidecar_path,
    read_manifest_sidecar,
    write_manifest_sidecar,
)
from quantilica.core.regeneration import (
    RegenerationResult,
    RegenerationRule,
    detect_regeneration,
    with_content_hash,
)

__all__ = [
    "REGRA",
    "Reconciliacao",
    "abrir_csv",
    "reconciliar",
    "ultima_versao",
    "versao_anterior",
    "verificado_em",
]

logger = logging.getLogger(__name__)

REGRA = RegenerationRule(stamp_columns=(), delimiter=",", encoding="utf-8")
"""Todos os CSVs do INPE: UTF-8, ``,``, sem coluna de carimbo."""

_CARIMBO = re.compile(r"@(\d{8})(?:T(\d{6}))?")


@contextlib.contextmanager
def abrir_csv(path: Path) -> Iterator[BinaryIO]:
    """Abre o CSV de um bruto: o próprio arquivo ou o único CSV do ZIP."""
    if path.suffix.lower() != ".zip":
        with open(path, "rb") as fh:
            yield fh
        return
    with zipfile.ZipFile(path) as zf:
        membros = [n for n in zf.namelist() if n.lower().endswith(".csv")]
        if len(membros) != 1:
            raise ValueError(f"{path.name}: esperava 1 CSV no ZIP, achei {membros}")
        with zf.open(membros[0]) as fh:
            yield fh  # type: ignore[misc]


def _carimbo(path: Path) -> str:
    achado = _CARIMBO.search(path.name)
    if achado is None:
        return ""
    return f"{achado[1]}{achado[2] or '000000'}"


def ultima_versao(
    diretorio: Path, nome: str, *, excluindo: Path | None = None
) -> Path | None:
    """A versão mais recente do arquivo lógico de ``nome`` em ``diretorio``.

    O arquivo lógico é o de mesma chave (nome sem extensão nem ``@data``) e mesma
    extensão. Manifestos e temporários não contam.
    """
    if not diretorio.is_dir():
        return None
    chave = file_key(nome)
    sufixo = Path(nome).suffix.lower()
    candidatos = [
        p
        for p in diretorio.iterdir()
        if p != excluindo
        and p.is_file()
        and p.suffix.lower() == sufixo
        and not p.name.endswith((".manifest.json", ".tmp"))
        and file_key(p.name) == chave
    ]
    return max(candidatos, key=_carimbo, default=None)


def versao_anterior(path: Path) -> Path | None:
    """A versão mais recente do mesmo arquivo lógico, fora o próprio ``path``."""
    return ultima_versao(path.parent, path.name, excluindo=path)


@dataclass(frozen=True)
class Reconciliacao:
    """Resultado de :func:`reconciliar`.

    Attributes:
        resultado: A decisão do detector (``skipped``, ``changed`` ou ``new``).
        mantido: O arquivo que continua sendo a versão vigente.
        descartado: O bruto regerado que foi removido (só em ``skipped``).
    """

    resultado: RegenerationResult
    mantido: Path
    descartado: Path | None = None

    @property
    def status(self) -> str:
        """``skipped``, ``changed`` ou ``new``."""
        return self.resultado.status


def verificado_em(manifest: DownloadManifest) -> dt.datetime | None:
    """Quando o conteúdo do arquivo foi conferido pela última vez com a fonte."""
    candidatos = [manifest.fetched_at, manifest.metadata.get("verificado_em")]
    datas: list[dt.datetime] = []
    for texto in candidatos:
        if not texto:
            continue
        try:
            data = dt.datetime.fromisoformat(str(texto))
        except ValueError:
            continue
        datas.append(data if data.tzinfo else data.replace(tzinfo=dt.UTC))
    return max(datas, default=None)


def _etag(manifest: DownloadManifest | None) -> str | None:
    if manifest is None or manifest.source_meta is None:
        return None
    return manifest.source_meta.etag


def reconciliar(
    path: Path,
    *,
    regra: RegenerationRule = REGRA,
    agora: dt.datetime | None = None,
) -> Reconciliacao:
    """Decide se o bruto recém-baixado é só uma regeração da versão anterior.

    Args:
        path: O arquivo recém-baixado (``nome@AAAAMMDD.ext``) e, ao lado, o
            manifesto gravado pelo download.
        regra: A regra de normalização do dataset.
        agora: Relógio (testes).

    Returns:
        Reconciliacao: O que foi decidido e qual arquivo ficou vigente.
    """
    novo_manifest = read_manifest_sidecar(path)
    anterior = versao_anterior(path)
    anterior_manifest = read_manifest_sidecar(anterior) if anterior else None

    with contextlib.ExitStack() as pilha:
        novo = pilha.enter_context(abrir_csv(path))
        fonte_anterior = pilha.enter_context(abrir_csv(anterior)) if anterior else None
        resultado = detect_regeneration(
            novo,
            regra,
            previous_manifest=anterior_manifest,
            previous_source=fonte_anterior,
            new_sha256=novo_manifest.sha256 if novo_manifest else None,
            new_etag=_etag(novo_manifest),
        )

    if resultado.skipped and anterior is not None:
        marca = isoformat_utc(agora)
        if anterior_manifest is not None:
            enriquecido = with_content_hash(
                anterior_manifest, resultado.content_sha256, regra
            )
            enriquecido = dataclasses.replace(
                enriquecido,
                metadata={**enriquecido.metadata, "verificado_em": marca},
            )
            write_manifest_sidecar(anterior, enriquecido)
        path.unlink()
        manifest_sidecar_path(path).unlink(missing_ok=True)
        logger.info(
            "%s: regerado sem mudança de dado (%s); mantida a versão %s",
            path.name,
            resultado.reason,
            anterior.name,
        )
        return Reconciliacao(resultado, anterior, descartado=path)

    if novo_manifest is not None:
        write_manifest_sidecar(
            path, with_content_hash(novo_manifest, resultado.content_sha256, regra)
        )
    logger.info("%s: %s (%s)", path.name, resultado.status, resultado.reason)
    return Reconciliacao(resultado, path)
