"""Catálogo lido da listagem da fonte: grupos, extensões, baixável marcado."""

from __future__ import annotations

import datetime as dt
import logging
from pathlib import Path

import pytest
from quantilica.core.http import HttpClient

from inpe_fetcher import catalog
from inpe_fetcher.catalog import (
    GROUP_ALIASES,
    GROUPS,
    NOTA_FORA_DO_R1,
    PARTES,
    R1_GROUPS,
    list_datasets,
)
from inpe_fetcher.constants import COLUNAS, FAMILIAS
from inpe_fetcher.lake import converter
from inpe_fetcher.listagem import Listagem
from inpe_fetcher.plugin import fetcher
from inpe_fetcher.storage import DataRepository

from .conftest import Fonte, fixture_csv, pagina_indice, servir_pastas


@pytest.fixture
def lista(fonte: Fonte, cliente: HttpClient, monkeypatch: pytest.MonkeyPatch):
    """A listagem do catálogo apontada para o servidor local."""
    servir_pastas(fonte)
    nova = Listagem(cliente, base_url=fonte.url("/focos/csv"))
    monkeypatch.setattr(catalog, "listagem", nova)
    return nova


def test_sete_familias_quatro_do_brasil_e_tres_da_america_do_sul() -> None:
    assert len(FAMILIAS) == 7
    assert R1_GROUPS == ["focos-mensal", "focos-diario", "focos-historico"]
    assert {f.dataset_id for f in FAMILIAS if not f.r1} == {
        "focos-anual-ref",
        "focos-ams-mensal",
        "focos-ams-diario",
        "focos-ams-anual-ref",
    }
    assert set(GROUPS) == {f.dataset_id for f in FAMILIAS}


def test_tres_familias_de_esquema_com_fixture_cada_uma() -> None:
    """O cabeçalho de cada fixture é o da família de esquema que a fonte publica."""
    arquivos = {
        "focos": "focos-mensal",
        "anual-todos-satelites": "focos-anual-todos-satelites",
        "anual-satelite-referencia": "focos-anual-satelite-referencia",
    }
    assert set(arquivos) == set(COLUNAS) and len(COLUNAS) == 3
    assert [len(COLUNAS[e]) for e in arquivos] == [16, 13, 9]
    for esquema, nome in arquivos.items():
        cabecalho = fixture_csv(nome).splitlines()[0].decode().split(",")
        assert tuple(cabecalho) == COLUNAS[esquema]
    # o diário tem o mesmo esquema do mensal
    assert (
        fixture_csv("focos-diario").splitlines()[0]
        == (fixture_csv("focos-mensal").splitlines()[0])
    )


def test_list_datasets_all(lista: Listagem) -> None:
    datasets = list_datasets()
    assert len({e["id"] for e in datasets}) == len(datasets)  # ids únicos
    assert {e["group"] for e in datasets} == set(GROUPS)


def test_list_datasets_por_grupo_e_apelido(lista: Listagem) -> None:
    for group in GROUPS:
        assert list_datasets(group)
    for alias in GROUP_ALIASES:
        assert list_datasets(alias)
    with pytest.raises(ValueError, match="Grupo desconhecido"):
        list_datasets("grupo_inexistente_xyz")


def test_mensal_traz_zip_ate_2023_e_csv_depois(lista: Listagem) -> None:
    mensais = {e["id"]: e for e in list_datasets("focos-mensal")}
    assert list(mensais) == [
        "focos-mensal_202301",
        "focos-mensal_202312",
        "focos-mensal_202401",
        "focos-mensal_202611",
        "focos-mensal_202612",
    ]
    assert mensais["focos-mensal_202301"]["ext"] == "zip"
    assert mensais["focos-mensal_202312"]["ext"] == "zip"
    assert mensais["focos-mensal_202401"]["ext"] == "csv"
    ultimo = mensais["focos-mensal_202612"]
    assert (ultimo["year"], ultimo["month"], ultimo["tipo"]) == (2026, 12, "mensal")
    assert ultimo["url"].endswith("/mensal/Brasil/focos_mensal_br_202612.csv")
    assert ultimo["group"] == ultimo["base_id"] == "focos-mensal"


def test_diario_e_anual(lista: Listagem) -> None:
    (antigo, atual) = list_datasets("focos-diario")
    assert (antigo["id"], atual["id"]) == (
        "focos-diario_20261208",
        "focos-diario_20261209",
    )
    assert (atual["year"], atual["month"], atual["day"]) == (2026, 12, 9)
    anuais = list_datasets("focos-historico")
    assert [e["year"] for e in anuais] == [1998, 2022, 2023]
    assert all(e["ext"] == "zip" and e["download"] for e in anuais)


def test_catalogo_mostra_tudo_com_o_baixavel_marcado(lista: Listagem) -> None:
    todos = list_datasets()
    baixam = [e for e in todos if e["download"]]
    nao_baixam = [e for e in todos if not e["download"]]
    assert {e["group"] for e in baixam} == set(R1_GROUPS)
    assert {e["group"] for e in nao_baixam} == {
        f.dataset_id for f in FAMILIAS if not f.r1
    }
    assert all(e["download_note"] == NOTA_FORA_DO_R1 for e in nao_baixam)
    assert not any("download_note" in e for e in baixam)


def test_apelidos_e_grupos_padrao(lista: Listagem) -> None:
    assert fetcher.resolve_groups(None) == R1_GROUPS
    assert fetcher.resolve_groups(["focos"]) == ["focos-mensal", "focos-diario"]
    assert fetcher.resolve_groups(["america-do-sul"]) == [
        "focos-ams-mensal",
        "focos-ams-diario",
        "focos-ams-anual-ref",
    ]
    assert {e["group"] for e in list_datasets("padrao")} == set(R1_GROUPS)


def test_arquivo_fora_do_padrao_e_ignorado_com_aviso(
    fonte: Fonte,
    cliente: HttpClient,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    fonte.servir(
        "/focos/csv/diario/Brasil/",
        pagina_indice(
            "diario/Brasil",
            [
                ("focos_diario_br_20261209.csv", "2026-12-09 05:06", "106K"),
                ("focos_diario_br_20261209.csv.bak", "2026-12-09 05:07", "106K"),
                ("novo_formato_20261209.parquet", "2026-12-09 05:07", "50K"),
            ],
        ),
        dt.datetime(2026, 12, 9, 8, 0, tzinfo=dt.UTC),
    )
    monkeypatch.setattr(
        catalog, "listagem", Listagem(cliente, base_url=fonte.url("/focos/csv"))
    )
    with caplog.at_level(logging.WARNING, logger="inpe_fetcher.catalog"):
        entradas = list_datasets("focos-diario")
    assert [e["id"] for e in entradas] == ["focos-diario_20261209"]
    avisos = " ".join(r.getMessage() for r in caplog.records)
    assert "novo_formato_20261209.parquet" in avisos
    assert "focos_diario_br_20261209.csv.bak" in avisos


def test_um_nome_so_do_grupo_a_pasta_e_ao_arquivo(
    lista: Listagem, tmp_path: Path
) -> None:
    """Grupo == pasta do bruto; o arquivo começa pela pasta; os ids seguem a gramática.

    Os grupos que alimentam o lake são o dataset (``focos-historico``) ou uma parte
    declarada dele (``focos-mensal`` e ``focos-diario`` em ``focos``); as outras
    quatro famílias não são baixadas nem convertidas e ficam só no catálogo.
    """
    identifiers = pytest.importorskip("quantilica.core.identifiers")
    check_dataset_id = identifiers.check_dataset_id
    check_lake_linkage = identifiers.check_lake_linkage
    repo = DataRepository(tmp_path)
    pastas: set[str] = set()
    for entry in list_datasets():
        caminho = repo.path_for_entry(entry, last_modified=dt.date(2026, 12, 9))
        pasta = caminho.relative_to(tmp_path).parts[0]
        assert pasta == entry["group"], entry["id"]
        assert caminho.name.startswith((f"{pasta}_", f"{pasta}@")), caminho.name
        assert entry["base_id"] == pasta
        if entry["download"]:
            pastas.add(pasta)

    for grupo in GROUPS:
        assert check_dataset_id(grupo, source_id="inpe", strict=True) == []
    for dataset in converter.datasets():
        assert check_dataset_id(dataset, source_id="inpe", strict=True) == []

    assert pastas == set(R1_GROUPS)
    assert (
        check_lake_linkage(pastas, converter.datasets(), parts=PARTES, strict=True)
        == []
    )
    # Cada família ligada ao lake aponta para um dataset que o conversor grava.
    assert {f.lake for f in FAMILIAS if f.lake} == set(converter.datasets())


def test_partes_do_focos_declaradas_no_catalogo() -> None:
    assert PARTES == {"focos": ("focos-mensal", "focos-diario")}
    assert all(parte.startswith(f"{ds}-") for ds, ps in PARTES.items() for parte in ps)
