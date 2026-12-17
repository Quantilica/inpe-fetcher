"""O Parquet tipado do lake do INPE: contrato de colunas empacotado e tipos gravados."""

from __future__ import annotations

import json
from importlib import resources
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from quantilica.analytics.lake import check_dataset
from quantilica.analytics.lake_nomes import (
    nome_conforma,
    tipo_logico_de_arrow,
    tipos_logicos_esperados,
)
from quantilica.analytics.schema import DataContract

from inpe_fetcher.constants import COLUNAS
from inpe_fetcher.lake import PARTICOES, SOURCE_ID, contrato, converter

from .conftest import construir_bruto

ARROW = {
    "float64": "double",
    "string": "string",
    "timestamp_utc": "timestamp[us, tz=UTC]",
}
CASOS = {
    "focos": ("focos", "ano=2026/mes=11"),
    "focos-historico": ("anual-todos-satelites", "ano=2000"),
}


def test_um_contrato_por_dataset_do_conversor() -> None:
    pasta = resources.files("inpe_fetcher") / "contratos"
    nomes = {
        item.name.removesuffix(".columns.toml")
        for item in pasta.iterdir()
        if item.name.endswith(".columns.toml")
    }
    assert nomes == set(converter.datasets()) == set(PARTICOES)


@pytest.mark.parametrize("dataset", list(CASOS))
def test_contrato_empacotado_e_achado_pelo_importlib_resources(dataset: str) -> None:
    recurso = resources.files("inpe_fetcher") / "contratos" / f"{dataset}.columns.toml"
    assert recurso.is_file()
    c = contrato(dataset)
    assert isinstance(c, DataContract)
    assert (c.dataset_id, c.version, c.conformado) == (dataset, 3, True)
    assert c.colunas_extras == "erro"
    assert contrato(dataset) is c  # em cache
    again = DataContract.from_toml(c.to_toml())
    assert again.sha256() == c.sha256()


def test_contrato_inexistente_e_erro() -> None:
    with pytest.raises(FileNotFoundError, match="nao-existe"):
        contrato("nao-existe")


@pytest.mark.parametrize("dataset", list(CASOS))
def test_definicao_nomes_descricoes_e_fonte(dataset: str) -> None:
    esquema = CASOS[dataset][0]
    c = contrato(dataset)
    c.check_definition()
    fontes = [n for f in c.fields for n in f.nome_na_fonte]
    assert fontes == list(COLUNAS[esquema])  # toda coluna da fonte, na ordem dela
    for f in c.fields:
        assert f.description and f.description.rstrip().endswith("."), f.name
        assert nome_conforma(f.name), f.name
        assert f.required, f.name
        if f.tipo == "float64":
            assert f.separador_decimal == "." and f.unidade, f.name
        # o -999 fica literal: nenhuma sentinela até o INPE explicá-lo
        assert not f.sentinelas, f.name


@pytest.mark.parametrize("dataset", list(CASOS))
def test_nomes_e_tipos_gravados_sem_large_string_nem_null(
    dataset: str, tmp_path: Path
) -> None:
    raw, lake = construir_bruto(tmp_path / "raw"), tmp_path / "lake"
    res = converter.convert(raw, lake, datasets=[dataset])
    assert (res.errors, res.warnings) == ([], [])
    pasta = lake / SOURCE_ID / dataset / CASOS[dataset][1]
    (parquet,) = pasta.glob("*.parquet")
    schema = pq.read_schema(parquet)
    c = contrato(dataset)
    esperado = {f.name: ARROW[f.tipo] for f in c.fields}  # type: ignore[index]
    if dataset == "focos":
        esperado["_origem"] = "string"
    assert {f.name: str(f.type) for f in schema} == esperado
    for f in schema:
        assert not pa.types.is_large_string(f.type), f.name
        assert not pa.types.is_null(f.type), f.name
        permitido = tipos_logicos_esperados(f.name)
        if permitido is not None:
            assert tipo_logico_de_arrow(str(f.type)) in permitido, f.name
    assert check_dataset(lake / SOURCE_ID / dataset) == []
    rodape = pq.read_metadata(parquet).metadata
    assert rodape[b"quantilica.schema_version"] == b"2"
    cast_nulls = json.loads(rodape.get(b"quantilica.cast_nulls", b"{}"))
    assert cast_nulls == {}
    assert rodape[b"quantilica.contract.sha256"].decode() == c.sha256()


def test_coluna_extra_no_bruto_falha_o_arquivo(tmp_path: Path) -> None:
    from .conftest import CABECALHO_FOCOS, gravar, linha_foco

    raw, lake = tmp_path / "raw", tmp_path / "lake"
    corpo = CABECALHO_FOCOS + ",tipo_foco\n" + linha_foco("a", "2026-12-01") + ",x\n"
    gravar(raw / "focos-mensal", "focos-mensal_2026-12@20261201.csv", corpo.encode())
    res = converter.convert(raw, lake, datasets=["focos"])
    assert res.converted == 0 and "tipo_foco" in res.errors[0]
