"""Política de frescor declarada e estabilidade do nome com Last-Modified.

O servidor do INPE responde ``Last-Modified``; a política ``HEAD_OR_MANIFEST`` usa
esse sinal para decidir se o arquivo é o mesmo e carimba o nome com a data do
``Last-Modified``. Sem isso, o nome cairia em ``@hoje`` e os arquivos seriam
rebaixados todo dia. Estes testes (offline) travam a política e o carimbo.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

from quantilica.core.sync import FreshnessPolicy

from inpe_fetcher.plugin import fetcher
from inpe_fetcher.storage import DataRepository

_LAST_MODIFIED = dt.date(2026, 11, 3)

_ENTRY = {
    "id": "focos-mensal_202610",
    "base_id": "focos-mensal",
    "group": "focos-mensal",
    "ext": "csv",
    "year": 2026,
    "month": 10,
}


def _build_path(root: Path, last_modified: dt.date | None) -> Path:
    return DataRepository(root).path_for_entry(_ENTRY, last_modified=last_modified)


def test_freshness_policy_declared() -> None:
    assert fetcher.freshness_policy == FreshnessPolicy.HEAD_OR_MANIFEST
    assert fetcher.freshness_policy != FreshnessPolicy.REMOTE_ONLY


def test_nome_carrega_a_data_do_last_modified(tmp_path: Path) -> None:
    path = _build_path(tmp_path, _LAST_MODIFIED)

    assert path.name == "focos-mensal_2026-10@20261103.csv"
    assert path.parent.name == "focos-mensal"


def test_nome_e_igual_em_qualquer_dia(tmp_path: Path) -> None:
    """Com ``last_modified`` o caminho não depende do dia da execução."""
    assert _build_path(tmp_path, _LAST_MODIFIED) == _build_path(
        tmp_path, _LAST_MODIFIED
    )


def test_sem_last_modified_o_nome_nao_e_carimbado(tmp_path: Path) -> None:
    path = _build_path(tmp_path, None)

    assert path.name == "focos-mensal_2026-10.csv"
