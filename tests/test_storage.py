"""Nomes do bruto: pasta do grupo, período e carimbo da data de modificação."""

import datetime as dt
from pathlib import Path

from inpe_fetcher.storage import DataRepository

DIA = dt.date(2026, 12, 9)


def _caminho(raiz: Path, **entrada: object) -> str:
    base = {"group": "x", "base_id": "x", "ext": "csv"}
    caminho = DataRepository(raiz).path_for_entry(
        {**base, **entrada}, last_modified=DIA
    )
    return caminho.relative_to(raiz).as_posix()


def test_nomes_por_mes_dia_e_ano(tmp_path: Path) -> None:
    assert _caminho(
        tmp_path, group="focos-mensal", base_id="focos-mensal", year=2026, month=12
    ) == ("focos-mensal/focos-mensal_2026-12@20261209.csv")
    assert _caminho(
        tmp_path,
        group="focos-diario",
        base_id="focos-diario",
        year=2026,
        month=12,
        day=9,
    ) == ("focos-diario/focos-diario_2026-12-09@20261209.csv")
    assert _caminho(
        tmp_path,
        group="focos-historico",
        base_id="focos-historico",
        ext="zip",
        year=2000,
    ) == ("focos-historico/focos-historico_2000@20261209.zip")
