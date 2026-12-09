"""Typer plugin for quantilica-cli integration."""

from __future__ import annotations

import dataclasses
import datetime as dt
import threading
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

from quantilica.cli.sdk import CheckPlanItem, FetcherApp, make_resolve_groups
from quantilica.core.manifests import DownloadManifest, read_manifest_sidecar
from quantilica.core.registry import FetcherInfo
from quantilica.core.sync import FreshnessPolicy

from . import catalog
from .catalog import GROUP_ALIASES, GROUPS, R1_GROUPS, list_datasets
from .client import inpe_client
from .regeneracao import REGRA, Reconciliacao, reconciliar, ultima_versao, verificado_em
from .storage import DataRepository

__all__ = ["JANELAS", "REVALIDAR_APOS", "InpeFetcherApp", "app", "fetcher"]

JANELAS: dict[str, dt.timedelta] = {
    "mensal": dt.timedelta(hours=12),
    "diario": dt.timedelta(hours=1),
    "anual": dt.timedelta(hours=12),
}
"""Um arquivo conferido há menos que isto não é baixado de novo. O mensal do mês em
curso é regravado uma vez por dia, de madrugada; o diário do dia, várias vezes."""
REVALIDAR_APOS = dt.timedelta(days=30)
"""Um arquivo fechado (mês passado, ano passado, dia com mais de um dia) com o mesmo
tamanho da fonte só é rebaixado, para conferir o conteúdo, depois deste prazo."""

RAZAO_RECENTE = "verificado-recentemente"
RAZAO_TAMANHO = "size-match"
RAZAO_REGERADO = "regerado-sem-mudanca"


def path_builder(
    output_dir: Path, entry: dict[str, Any], last_modified: dt.date | None
) -> Path:
    """Build local storage path for a dataset entry."""
    return DataRepository(output_dir).path_for_entry(entry, last_modified=last_modified)


def _fechado(entry: dict[str, Any], hoje: dt.date) -> bool:
    """O período já acabou: a fonte não deve mais mudar o dado do arquivo."""
    tipo = entry.get("tipo")
    if tipo == "diario":
        dia = dt.date(int(entry["year"]), int(entry["month"]), int(entry["day"]))
        return dia < hoje - dt.timedelta(days=1)
    if tipo == "mensal":
        return (int(entry["year"]), int(entry["month"])) < (hoje.year, hoje.month)
    return int(entry["year"]) < hoje.year


class InpeFetcherApp(FetcherApp):
    """``FetcherApp`` que não rebaixa o que o INPE só regravou.

    O que muda em relação ao SDK:

    * ``check_entry``: entrada conferida há pouco (12 h o mensal e o anual, 1 h o
      diário) não faz requisição; mês, ano ou dia fechados, com o mesmo tamanho na
      fonte, só voltam a ser baixados depois de 30 dias; o resto (o mês em curso e
      os dois últimos dias) é baixado quando o ``HEAD`` mostra arquivo novo;
    * ``download_entry``: depois do download, o detector de regeração
      (:mod:`inpe_fetcher.regeneracao`) descarta o arquivo que só foi regerado;
    * entradas com ``download: False`` (fora do conjunto padrão) aparecem no
      ``list`` e nunca geram requisição.
    """

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._reconciliacoes: dict[str, Reconciliacao] = {}
        self._lock = threading.Lock()
        self._agora: Callable[[], dt.datetime] = lambda: dt.datetime.now(dt.UTC)

    # -- local ---------------------------------------------------------------

    def _local(
        self, entry: dict[str, Any], output_dir: Path
    ) -> tuple[Path, DownloadManifest] | None:
        modelo = self.path_builder(output_dir, entry, None)
        versao = ultima_versao(modelo.parent, modelo.name)
        if versao is None:
            return None
        manifest = read_manifest_sidecar(versao)
        return (versao, manifest) if manifest is not None else None

    def _pular(
        self,
        entry: dict[str, Any],
        manifest: DownloadManifest,
        *,
        remote_size: int | None = None,
    ) -> str | None:
        """Motivo para não baixar, ou ``None`` se deve baixar."""
        agora = self._agora()
        conferido = verificado_em(manifest)
        if conferido is None:
            return None
        idade = agora - conferido
        if idade < JANELAS.get(str(entry.get("tipo")), dt.timedelta(hours=12)):
            return RAZAO_RECENTE
        if (
            remote_size is not None
            and manifest.size_bytes == remote_size
            and _fechado(entry, agora.date())
            and idade < REVALIDAR_APOS
        ):
            return RAZAO_TAMANHO
        return None

    # -- check ---------------------------------------------------------------

    def check_entry(self, entry: dict[str, Any], output_dir: Path) -> CheckPlanItem:
        """Veredito de frescor sem baixar (ver a docstring da classe)."""
        local = self._local(entry, output_dir)
        eid = str(entry.get("id", "unknown"))
        if not entry.get("download", True):
            return self._item(
                entry,
                eid,
                output_dir,
                "skip-up-to-date",
                f"nao-baixa: {entry.get('download_note', 'fora do catálogo coletado')}",
                local,
            )
        if local is not None:
            razao = self._pular(entry, local[1])
            if razao == RAZAO_RECENTE:
                return self._item(
                    entry, eid, output_dir, "skip-up-to-date", razao, local
                )
        item = super().check_entry(entry, output_dir)
        if item.action == "download" and local is not None:
            razao = self._pular(entry, local[1], remote_size=item.remote_size)
            if razao is not None:
                return dataclasses.replace(
                    item,
                    action="skip-up-to-date",
                    reason=razao,
                    local_exists=True,
                    local_path=str(local[0]),
                )
        return item

    def _item(
        self,
        entry: dict[str, Any],
        eid: str,
        output_dir: Path,
        action: str,
        reason: str,
        local: tuple[Path, DownloadManifest] | None,
    ) -> CheckPlanItem:
        caminho = local[0] if local else self.path_builder(output_dir, entry, None)
        return CheckPlanItem(
            dataset=str(entry.get("group") or eid),
            id=eid,
            url=str(entry["url"]),
            partition=None,
            local_path=str(caminho),
            remote_etag=None,
            remote_last_modified=None,
            remote_size=None,
            local_exists=local is not None,
            action=action,
            reason=reason,
            entry=dict(entry),
        )

    # -- sync ----------------------------------------------------------------

    def download_entry(
        self,
        entry: dict[str, Any],
        output_dir: Path,
        *,
        dry_run: bool = False,
        progress: Any = None,
        force: bool = False,
    ) -> Path:
        """Baixa a entrada e descarta o bruto que só foi regerado."""
        if not entry.get("download", True):
            return self.path_builder(output_dir, entry, None)
        if not force and not dry_run:
            local = self._local(entry, output_dir)
            if local is not None and self._pular(entry, local[1]) == RAZAO_RECENTE:
                return local[0]
        kwargs: dict[str, Any] = {"dry_run": dry_run, "progress": progress}
        if force:
            kwargs["force"] = True
        path = super().download_entry(entry, output_dir, **kwargs)
        if dry_run:
            return path
        feito = reconciliar(path, regra=REGRA, agora=self._agora())
        with self._lock:
            self._reconciliacoes[str(feito.mantido)] = feito
        return feito.mantido

    def download_skip_reason(self, entry: dict[str, Any], path: Path) -> str | None:
        """Entrada que não baixa e bruto só regerado não contam como baixados."""
        if not entry.get("download", True):
            return str(entry.get("download_note") or "nao-baixa")
        with self._lock:
            feito = self._reconciliacoes.pop(str(path), None)
        if feito is not None and feito.resultado.skipped:
            return RAZAO_REGERADO
        return None


ALIASES: dict[str, list[str]] = {a: list(g) for a, g in GROUP_ALIASES.items()}


def _resolver(
    padrao: Callable[[Iterable[str] | None], list[str]],
) -> Callable[[Iterable[str] | None], list[str]]:
    """Sem grupos pedidos, só o conjunto padrão; o resto se pede pelo nome."""

    def resolve(keys: Iterable[str] | None = None) -> list[str]:
        return padrao(R1_GROUPS if keys is None else keys)

    return resolve


fetcher = InpeFetcherApp(
    name="inpe",
    help=(
        "Coletor e conversor Lake Hive dos focos de queimadas do INPE "
        "(Programa Queimadas)"
    ),
    info=FetcherInfo(
        id="inpe",
        nome="Instituto Nacional de Pesquisas Espaciais - Programa Queimadas",
        orgao="Instituto Nacional de Pesquisas Espaciais (INPE)",
        licenca=(
            "Sem licença declarada; dados públicos pela Lei 12.527/2011 (LAI) "
            "e Decreto 8.777/2016"
        ),
        homepage="https://terrabrasilis.dpi.inpe.br/queimadas/portal/dados-abertos/",
        cadencia="daily",
        dominio="ambiental",
    ),
    groups_dict=GROUPS,
    aliases_dict=ALIASES,
    list_datasets=list_datasets,
    path_builder=path_builder,
    default_output=Path("/data/inpe"),
    client=inpe_client(),
    freshness_policy=FreshnessPolicy.HEAD_OR_MANIFEST,
)
catalog.listagem.client = fetcher.client  # o ``list`` e o ``sync`` dividem o ritmo
fetcher.resolve_groups = _resolver(make_resolve_groups(GROUPS, ALIASES))


def convert(
    input_dir: Path,
    lake_dir: Path,
    *,
    dataset: list[str] | None = None,
    force: bool = False,
) -> Any:
    """Converte arquivos brutos de inpe para o lake Hive (Parquet)."""
    try:
        from inpe_fetcher import lake
    except ImportError as exc:
        raise RuntimeError(
            "Conversão para o lake requer o extra 'analysis'. "
            "Instale com: quantilica install inpe --extra analysis"
        ) from exc
    return lake.converter.convert(input_dir, lake_dir, datasets=dataset, force=force)


fetcher.command_convert(convert)
fetcher.command_pipeline(convert)

app = fetcher.app
