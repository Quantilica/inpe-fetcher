"""Catálogo de arquivos de focos do INPE, lido da listagem de diretório da fonte.

Cada família de arquivos (:data:`~inpe_fetcher.constants.FAMILIAS`) é um grupo
(``focos-mensal``, ``focos-diario``, ``focos-historico``...), e a entrada de cada
arquivo leva ``group == dataset_id``: é o nome da pasta do bruto e o
``dataset_id`` do manifesto. A pasta de uma família que alimenta um dataset do
lake tem o nome dele (``focos-historico``) ou é uma parte dele
(``focos-mensal`` e ``focos-diario`` são partes de ``focos``, declaradas em
:data:`PARTES`). As entradas saem da listagem do servidor, então o
catálogo mostra o que a fonte publica no dia (incluindo a extensão de cada mês,
que mudou de ZIP para CSV em 2024), com o baixável marcado (``download`` e
``download_note``, convenção do SDK):

* ``sync`` baixa o mensal e o diário do Brasil e o anual de todos os satélites;
* fora do conjunto padrão (``download: False``): o anual só do satélite de
  referência e as pastas da América do Sul.

Os apelidos agrupam as famílias (``focos`` baixa o mensal e o diário; ``padrao``
baixa o conjunto padrão inteiro).
"""

from __future__ import annotations

import logging
from typing import Any

from .constants import FAMILIAS, Familia, familia_de
from .listagem import Listagem

__all__ = [
    "GROUPS",
    "GROUP_ALIASES",
    "NOTA_FORA_DO_R1",
    "PARTES",
    "R1_GROUPS",
    "entries_for",
    "list_datasets",
    "listagem",
]

logger = logging.getLogger(__name__)

NOTA_FORA_DO_R1 = "ainda não coletado por este pacote (entra numa versão seguinte)"

listagem = Listagem()
"""A listagem usada por ``list`` e ``sync`` (os testes trocam o cliente e a raiz)."""

GROUPS: dict[str, dict[str, Any]] = {
    familia.dataset_id: {"name": familia.titulo, "entries": []} for familia in FAMILIAS
}

R1_GROUPS: list[str] = [f.dataset_id for f in FAMILIAS if f.r1]

PARTES: dict[str, tuple[str, ...]] = {
    "focos": tuple(f.dataset_id for f in FAMILIAS if f.lake == "focos"),
}
"""Dataset do lake -> pastas do bruto que são partes dele (``<dataset>-<parte>``)."""

GROUP_ALIASES: dict[str, list[str]] = {
    "focos": ["focos-mensal", "focos-diario"],
    "mensal": ["focos-mensal"],
    "diario": ["focos-diario"],
    "anual": ["focos-historico"],
    "america-do-sul": ["focos-ams-mensal", "focos-ams-diario", "focos-ams-anual-ref"],
    "padrao": R1_GROUPS,
}


def _entry(familia: Familia, nome: str, partes: dict[str, str]) -> dict[str, Any]:
    """A entrada de um arquivo listado, a partir dos grupos do padrão do nome."""
    ano = int(partes["ano"])
    mes = int(partes["mes"]) if partes.get("mes") else None
    dia = int(partes["dia"]) if partes.get("dia") else None
    periodo = f"{ano}"
    if mes is not None:
        periodo += f"{mes:02d}"
    if dia is not None:
        periodo += f"{dia:02d}"
    entry: dict[str, Any] = {
        "id": f"{familia.dataset_id}_{periodo}",
        "base_id": familia.dataset_id,
        "name": f"{familia.titulo} ({periodo})",
        "url": listagem.url(familia.pasta, nome),
        "ext": partes["ext"],
        "group": familia.dataset_id,
        "source": "inpe",
        "tipo": familia.tipo,
        "year": ano,
        "download": familia.r1,
    }
    if mes is not None:
        entry["month"] = mes
    if dia is not None:
        entry["day"] = dia
    if not familia.r1:
        entry["download_note"] = NOTA_FORA_DO_R1
    return entry


def entries_for(
    familia: Familia, *, listagem_: Listagem | None = None
) -> list[dict[str, Any]]:
    """As entradas de uma família, lidas da listagem da pasta dela.

    Arquivo cujo nome não segue o padrão da família é ignorado, com um aviso no
    log (um nome novo na fonte não pode passar em silêncio).
    """
    fonte = listagem_ or listagem
    entradas: list[dict[str, Any]] = []
    for item in fonte.listar(familia.pasta):
        if item.diretorio:
            continue
        achado = familia.padrao.match(item.nome)
        if achado is None:
            logger.warning(
                "%s: arquivo fora do padrão ignorado: %s", familia.dataset_id, item.nome
            )
            continue
        entradas.append(_entry(familia, item.nome, achado.groupdict()))
    entradas.sort(key=lambda e: e["id"])
    return entradas


def _group_entries(group: str, listagem_: Listagem | None) -> list[dict[str, Any]]:
    """Entradas de um grupo canônico (nunca de apelido)."""
    return entries_for(familia_de(group), listagem_=listagem_)


def list_datasets(
    group: str | None = None,
    *,
    listagem_: Listagem | None = None,
) -> list[dict[str, Any]]:
    """Entradas de um grupo, de um apelido de família ou (``None``) de todos.

    Faz uma requisição por pasta (uma por processo; a listagem fica em cache).
    """
    if group is None:
        keys = list(GROUPS)
    else:
        keys = GROUP_ALIASES.get(group) or [group]
    entries: list[dict[str, Any]] = []
    for key in keys:
        entries.extend(_group_entries(key, listagem_))
    return entries
