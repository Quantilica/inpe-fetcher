"""Conversor do lake: fidelidade (nenhuma coluna perdida), grupos do mês e eras."""

from __future__ import annotations

import csv
import datetime as dt
import io
import os
from pathlib import Path

import polars as pl
import pytest
from quantilica.analytics.lake import check_dataset
from quantilica.core.lake import Planned, converter_inventory

from inpe_fetcher.constants import ANO_FIM_HISTORICO, COLUNAS
from inpe_fetcher.lake import PARTICOES, SOURCE_ID, contrato, converter

from .conftest import (
    CABECALHO_FOCOS,
    construir_bruto,
    csv_focos,
    fixture_csv,
    gravar,
    linha_foco,
    zip_de,
)

ID = "00000000-0000-3000-8000-{:012d}".format


def _ids(lake: Path, ano: int, mes: int) -> list[str]:
    pasta = lake / SOURCE_ID / "focos" / f"ano={ano}" / f"mes={mes}"
    (arquivo,) = pasta.glob("*.parquet")
    return sorted(pl.read_parquet(arquivo)["identificador_foco"].to_list())


def test_converter_metadata() -> None:
    assert converter.source_id == "inpe"
    assert converter.datasets() == ["focos", "focos-historico"]
    assert PARTICOES == {"focos": ("ano", "mes"), "focos-historico": ("ano",)}


def test_converte_os_dois_datasets_e_a_segunda_rodada_so_pula(tmp_path: Path) -> None:
    raw = construir_bruto(tmp_path / "raw")
    lake = tmp_path / "lake"
    primeira = converter.convert(raw, lake)
    assert primeira.errors == []
    # mensal 2026-11, diário 2026-12-09 (dezembro ainda sem mensal) e anual 2000
    assert (primeira.converted, primeira.skipped) == (3, 0)
    segunda = converter.convert(raw, lake)
    assert (segunda.converted, segunda.skipped, segunda.errors) == (0, 3, [])


def test_force_reconverte(tmp_path: Path) -> None:
    raw = construir_bruto(tmp_path / "raw")
    lake = tmp_path / "lake"
    converter.convert(raw, lake)
    assert converter.convert(raw, lake, force=True).converted == 3


def test_dataset_desconhecido_e_erro_e_pasta_vazia_nao(tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    raw.mkdir()
    res = converter.convert(raw, tmp_path / "lake", datasets=["nao-existe"])
    assert res.errors == ["dataset desconhecido: nao-existe"]
    vazio = converter.convert(raw, tmp_path / "lake")
    assert (vazio.converted, vazio.skipped, vazio.errors) == (0, 0, [])
    ausente = converter.convert(tmp_path / "ausente", tmp_path / "lake")
    assert ausente.errors


def _esperado(corpo: bytes) -> tuple[list[str], list[list[str]]]:
    leitor = csv.reader(io.StringIO(corpo.decode("utf-8-sig"), newline=""))
    cabecalho = next(leitor)
    return cabecalho, list(leitor)


def _valor(texto: str, tipo: str | None) -> object:
    """O que a fonte diz, no tipo que o lake grava (vazio é nulo)."""
    if not texto.strip():
        return None
    if tipo == "float64":
        return float(texto.strip())
    if tipo == "timestamp_utc":
        return dt.datetime.fromisoformat(texto.strip()).replace(tzinfo=dt.UTC)
    return texto


def _campo(dataset: str, coluna_da_fonte: str):
    """O campo do contrato que declara ``coluna_da_fonte`` em ``nome_na_fonte``."""
    (campo,) = (
        f for f in contrato(dataset).fields if coluna_da_fonte in f.nome_na_fonte
    )
    return campo


def _dtype(tipo: str | None) -> pl.DataType:
    return {
        "float64": pl.Float64(),
        "timestamp_utc": pl.Datetime("us", "UTC"),
    }.get(tipo or "", pl.String())


@pytest.mark.parametrize(
    ("dataset", "fixture", "esquema", "particao"),
    [
        ("focos", "focos-mensal", "focos", "ano=2026/mes=11"),
        ("focos", "focos-diario", "focos", "ano=2026/mes=12"),
        (
            "focos-historico",
            "focos-anual-todos-satelites",
            "anual-todos-satelites",
            "ano=2000",
        ),
    ],
)
def test_fidelidade_lake_igual_ao_bruto_com_os_tipos(
    dataset: str, fixture: str, esquema: str, particao: str, tmp_path: Path
) -> None:
    """Nenhuma coluna some e nenhuma linha se perde; o valor é o da fonte, tipado.

    As colunas de ``TIPOS`` saem como número ou instante (sem os espaços das
    pontas) e as demais ficam como texto da fonte; campo vazio é nulo. Fora as
    colunas do bruto, só a ``_origem`` dos arquivos agrupados (proveniência).
    """
    raw = construir_bruto(tmp_path / "raw")
    lake = tmp_path / "lake"
    res = converter.convert(raw, lake, datasets=[dataset])
    assert (res.errors, res.warnings) == ([], [])
    cabecalho, linhas = _esperado(fixture_csv(fixture))
    assert tuple(cabecalho) == COLUNAS[esquema]
    (parquet,) = (lake / SOURCE_ID / dataset / particao).glob("*.parquet")
    frame = pl.read_parquet(parquet)
    assert frame.height == len(linhas)
    campos = [_campo(dataset, c) for c in cabecalho]
    # ordem e nomes do contrato (o contrato segue a ordem da fonte)
    assert [f.name for f in campos] == [f.name for f in contrato(dataset).fields]
    assert frame.columns[: len(cabecalho)] == [f.name for f in campos]
    assert set(frame.columns) - {f.name for f in campos} <= {"_origem"}
    for i, campo in enumerate(campos):
        origem = [_valor(linha[i], campo.tipo) for linha in linhas]
        assert sorted(frame[campo.name].to_list(), key=str) == sorted(origem, key=str)
        assert frame.schema[campo.name] == _dtype(campo.tipo), campo.name


def test_so_as_colunas_com_tipo_no_contrato_deixam_de_ser_texto(
    tmp_path: Path,
) -> None:
    """Códigos e identificadores seguem texto (``codigo_municipio_ibge`` é código)."""
    raw, lake = construir_bruto(tmp_path / "raw"), tmp_path / "lake"
    converter.convert(raw, lake)
    mensal = pl.read_parquet(next((lake / "inpe/focos/ano=2026/mes=11").glob("*")))
    historico = pl.read_parquet(
        next((lake / "inpe/focos-historico/ano=2000").glob("*"))
    )
    for frame, dataset in ((mensal, "focos"), (historico, "focos-historico")):
        texto = {c for c, t in frame.schema.items() if t == pl.String}
        esperado = {f.name for f in contrato(dataset).fields if f.tipo == "string"}
        assert texto == esperado | ({"_origem"} if dataset == "focos" else set())
    assert {
        "identificador_foco",
        "codigo_municipio_ibge",
        "codigo_uf",
        "codigo_pais",
    } <= set(c for c, t in mensal.schema.items() if t == pl.String)
    assert "codigo_area_industrial" in {
        c for c, t in historico.schema.items() if t == pl.String
    }
    assert mensal["codigo_municipio_ibge"].to_list()[0] == "1504802"


def test_espacos_e_acentos_da_fonte(tmp_path: Path) -> None:
    raw = construir_bruto(tmp_path / "raw")
    lake = tmp_path / "lake"
    converter.convert(raw, lake, datasets=["focos"])
    (parquet,) = (lake / "inpe/focos/ano=2026/mes=11").glob("*.parquet")
    frame = pl.read_parquet(parquet)
    assert -1.5309 in frame["latitude"].to_list()  # '  -1.530900' sem os espaços
    assert (
        dt.datetime(2026, 11, 1, 1, 13, 30, tzinfo=dt.UTC)
        in frame["data_hora_passagem"].to_list()
    )
    assert "TOMÉ-AÇU" in frame["nome_municipio"].to_list()
    assert "Amazônia" in frame["nome_bioma"].to_list()
    linha = frame.filter(pl.col("identificador_foco").str.starts_with("8c3be1cf"))
    assert linha["potencia_radiativa_fogo"][0] is None


def test_particoes_por_dataset(tmp_path: Path) -> None:
    raw = construir_bruto(tmp_path / "raw")
    lake = tmp_path / "lake"
    converter.convert(raw, lake)
    assert (lake / "inpe/focos/ano=2026/mes=11").is_dir()  # do mensal
    assert (lake / "inpe/focos/ano=2026/mes=12").is_dir()  # do diário
    assert (lake / "inpe/focos-historico/ano=2000").is_dir()  # do anual


def test_todos_passam_no_check_dataset(tmp_path: Path) -> None:
    raw = construir_bruto(tmp_path / "raw")
    lake = tmp_path / "lake"
    converter.convert(raw, lake)
    for dataset_id in converter.datasets():
        assert check_dataset(lake / SOURCE_ID / dataset_id) == [], dataset_id


# -- o mês: mensal e diários num Parquet só, sem repetir foco --------------------


def _mes_de_dezembro(raw: Path, carimbo_mensal: str) -> None:
    """Mensal de dezembro (dias 1 a 8, regravado de madrugada) e dois diários."""
    gravar(
        raw / "focos-mensal",
        f"focos-mensal_2026-12@{carimbo_mensal}.csv",
        csv_focos(
            linha_foco(ID(1), "2026-12-01"),
            linha_foco(ID(2), "2026-12-08", "23:50:00"),
        ),
    )
    # o diário do dia 8 repete o que o mensal já tem
    gravar(
        raw / "focos-diario",
        "focos-diario_2026-12-08@20261209.csv",
        csv_focos(linha_foco(ID(2), "2026-12-08", "23:50:00")),
    )
    # o do dia 9: um foco novo e um que o mensal já tem (as gravações se sobrepõem)
    gravar(
        raw / "focos-diario",
        "focos-diario_2026-12-09@20261209.csv",
        csv_focos(
            linha_foco(ID(3), "2026-12-09", "03:10:00"),
            linha_foco(ID(2), "2026-12-08", "23:50:00"),
        ),
    )


def test_diario_que_o_mensal_ja_cobre_nao_entra_e_foco_repetido_entra_uma_vez(
    tmp_path: Path,
) -> None:
    raw, lake = tmp_path / "raw", tmp_path / "lake"
    _mes_de_dezembro(raw, "20261209")
    res = converter.convert(raw, lake, datasets=["focos"])
    assert (res.converted, res.skipped, res.errors) == (2, 0, [])  # mensal + diário 9
    assert _ids(lake, 2026, 12) == [ID(1), ID(2), ID(3)]  # ID(2) uma vez só
    (parquet,) = (lake / "inpe/focos/ano=2026/mes=12").glob("*.parquet")
    origens = pl.read_parquet(parquet)["_origem"].unique().to_list()
    assert sorted(origens) == [
        "focos-diario_2026-12-09",
        "focos-mensal_2026-12",
    ]  # o diário do dia 8 (coberto) não deixou rastro


def test_mensal_novo_cobre_o_diario_e_ele_sai_do_arquivo_do_mes(
    tmp_path: Path,
) -> None:
    raw, lake = tmp_path / "raw", tmp_path / "lake"
    _mes_de_dezembro(raw, "20261209")
    converter.convert(raw, lake, datasets=["focos"])
    assert _ids(lake, 2026, 12) == [ID(1), ID(2), ID(3)]

    # no dia seguinte o mensal já traz o dia 9, e o diário do dia 9 fica coberto
    gravar(
        raw / "focos-mensal",
        "focos-mensal_2026-12@20261210.csv",
        csv_focos(
            linha_foco(ID(1), "2026-12-01"),
            linha_foco(ID(2), "2026-12-08", "23:50:00"),
            linha_foco(ID(3), "2026-12-09", "03:10:00"),
        ),
    )
    res = converter.convert(raw, lake, datasets=["focos"])
    assert res.errors == [] and res.converted == 1
    assert _ids(lake, 2026, 12) == [ID(1), ID(2), ID(3)]
    (parquet,) = (lake / "inpe/focos/ano=2026/mes=12").glob("*.parquet")
    assert pl.read_parquet(parquet)["_origem"].unique().to_list() == [
        "focos-mensal_2026-12"
    ]


def test_mes_sem_mensal_usa_so_os_diarios(tmp_path: Path) -> None:
    raw, lake = tmp_path / "raw", tmp_path / "lake"
    gravar(
        raw / "focos-diario",
        "focos-diario_2026-12-01@20261202.csv",
        csv_focos(linha_foco(ID(1), "2026-12-01")),
    )
    gravar(
        raw / "focos-diario",
        "focos-diario_2026-12-02@20261203.csv",
        csv_focos(linha_foco(ID(2), "2026-12-02")),
    )
    res = converter.convert(raw, lake, datasets=["focos"])
    assert (res.converted, res.errors) == (2, [])
    assert _ids(lake, 2026, 12) == [ID(1), ID(2)]


def test_cobertura_pelo_carimbo_do_mensal() -> None:
    from inpe_fetcher.lake import Bruto, _coberto

    def mensal(carimbo: str) -> Bruto:
        return Bruto(Path("m.csv"), "focos-mensal", 2026, 12, None, carimbo)

    def diario(dia: int) -> Bruto:
        return Bruto(Path("d.csv"), "focos-diario", 2026, 12, dia, "20261209")

    assert _coberto(diario(8), mensal("20261209"))  # regravado dia 9: cobre até o 8
    assert not _coberto(diario(9), mensal("20261209"))  # o dia em curso não
    assert _coberto(diario(9), mensal("20261210"))
    assert not _coberto(diario(1), None)  # sem mensal nada é coberto


def test_mensal_em_zip_de_2023_com_membro_em_pasta(tmp_path: Path) -> None:
    raw, lake = tmp_path / "raw", tmp_path / "lake"
    corpo = csv_focos(linha_foco(ID(1), "2023-01-01", "01:13:30", satelite="METOP-B"))
    gravar(
        raw / "focos-mensal",
        "focos-mensal_2023-01@20231212.zip",
        zip_de(corpo, "tmp/focos_mensal_br_202301.csv"),
    )
    res = converter.convert(raw, lake, datasets=["focos"])
    assert (res.converted, res.errors) == (1, [])
    assert _ids(lake, 2023, 1) == [ID(1)]
    assert (lake / "inpe/focos/ano=2023/mes=1").is_dir()
    assert converter.convert(raw, lake, datasets=["focos"]).skipped == 1


# -- eras de esquema ----------------------------------------------------------


def test_historico_vai_ate_2022_e_o_anual_de_2023_fica_de_fora(tmp_path: Path) -> None:
    raw, lake = tmp_path / "raw", tmp_path / "lake"
    dados = fixture_csv("focos-anual-todos-satelites")
    for ano in (2022, 2023):
        gravar(
            raw / "focos-historico",
            f"focos-historico_{ano}@20260617.zip",
            zip_de(dados, f"focos_br_todos-sats_{ano}.csv"),
        )
    res = converter.convert(raw, lake, datasets=["focos-historico"])
    assert (res.converted, res.errors) == (1, [])
    assert ANO_FIM_HISTORICO == 2022
    assert (lake / "inpe/focos-historico/ano=2022").is_dir()
    assert not (lake / "inpe/focos-historico/ano=2023").exists()


def test_cabecalho_novo_na_fonte_e_erro_claro_e_os_outros_meses_seguem(
    tmp_path: Path,
) -> None:
    raw, lake = tmp_path / "raw", tmp_path / "lake"
    gravar(
        raw / "focos-mensal",
        "focos-mensal_2026-10@20261101.csv",
        csv_focos(linha_foco(ID(1), "2026-10-01")),
    )
    nova = CABECALHO_FOCOS + ",tipo_foco\n" + linha_foco(ID(2), "2026-11-01") + ",x\n"
    gravar(raw / "focos-mensal", "focos-mensal_2026-11@20261201.csv", nova.encode())
    res = converter.convert(raw, lake, datasets=["focos"])
    assert res.converted == 1
    assert len(res.errors) == 1
    assert "mes=11" in res.errors[0] and "colunas novas: ['tipo_foco']" in res.errors[0]
    assert (lake / "inpe/focos/ano=2026/mes=10").is_dir()


def test_anual_de_satelite_de_referencia_e_de_outra_familia_nao_e_convertido(
    tmp_path: Path,
) -> None:
    """A terceira família de esquema (9 colunas) é do catálogo, mas não vai ao lake."""
    raw, lake = tmp_path / "raw", tmp_path / "lake"
    gravar(
        raw / "focos-anual-ref",
        "focos-anual-ref_2013@20230809.zip",
        zip_de(fixture_csv("focos-anual-satelite-referencia"), "focos_br_ref_2013.csv"),
    )
    res = converter.convert(raw, lake)
    assert (res.converted, res.skipped, res.errors) == (0, 0, [])
    assert converter.inventory(raw) == []


# -- inventário ----------------------------------------------------------------


def test_inventory_vigente_superado_coberto_e_pasta_alheia(tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    _mes_de_dezembro(raw, "20261209")
    gravar(
        raw / "focos-mensal",
        "focos-mensal_2026-12@20261201.csv",
        csv_focos(linha_foco(ID(1), "2026-12-01")),
    )  # versão anterior do mensal
    dados = fixture_csv("focos-anual-todos-satelites")
    for ano in (2000, 2023):
        gravar(
            raw / "focos-historico",
            f"focos-historico_{ano}@20260617.zip",
            zip_de(dados, f"focos_br_todos-sats_{ano}.csv"),
        )
    alheio = raw / "focos-ams-mensal" / "focos-ams-mensal_2026-12@20261209.csv"
    alheio.parent.mkdir()
    alheio.write_bytes(b"a\n")

    plano = {p.path.relative_to(raw).as_posix(): p for p in converter.inventory(raw)}
    assert all(isinstance(p, Planned) for p in plano.values())
    assert plano["focos-mensal/focos-mensal_2026-12@20261209.csv"].dataset == "focos"
    assert plano["focos-mensal/focos-mensal_2026-12@20261201.csv"].skip_reason == (
        "superado"
    )
    assert plano["focos-diario/focos-diario_2026-12-09@20261209.csv"].dataset == "focos"
    assert plano["focos-diario/focos-diario_2026-12-08@20261209.csv"].skip_reason == (
        "superado"  # o mensal já cobre o dia 8
    )
    assert plano["focos-historico/focos-historico_2000@20260617.zip"].dataset == (
        "focos-historico"
    )
    assert (
        plano["focos-historico/focos-historico_2023@20260617.zip"].skip_reason
        == "superado"
    )
    assert not any("ams" in nome for nome in plano)
    assert len(plano) == 6
    assert converter_inventory(converter, raw) is not None
    assert converter.inventory(tmp_path / "nao-existe") == []


def test_era_dos_anuais_preenchidos_com_espacos_tem_numero_e_o_999_fica(
    tmp_path: Path,
) -> None:
    """Anuais de 2018 a 2022 trazem ``" 14 "``: vira número; ``-999`` continua."""
    raw, lake = tmp_path / "raw", tmp_path / "lake"
    corpo = fixture_csv("focos-anual-todos-satelites-preenchido")
    gravar(
        raw / "focos-historico",
        "focos-historico_2022@20231010.zip",
        zip_de(corpo, "focos_br_todos-sats_2022.csv"),
    )
    res = converter.convert(raw, lake, datasets=["focos-historico"])
    assert (res.converted, res.errors, res.warnings) == (1, [], [])
    cabecalho, linhas = _esperado(corpo)
    (parquet,) = (lake / "inpe/focos-historico/ano=2022").glob("*.parquet")
    frame = pl.read_parquet(parquet)
    assert frame.columns == [f.name for f in contrato("focos-historico").fields]
    assert len(frame.columns) == len(cabecalho)
    assert frame.height == len(linhas)
    assert frame["latitude"].to_list() == [-11.4152, -19.48211, -4.21832]
    assert frame["longitude"].to_list() == [-56.389099, -42.5312, -38.25533]
    assert frame["numero_dias_sem_chuva"].to_list() == [14.0, 0.0, 27.0]
    assert frame["risco_fogo"].to_list() == [0.1, -999.0, 1.0]  # -999 fica
    assert frame["potencia_radiativa_fogo"].to_list() == [None, 1.6, 4.2]
    # identificador de área industrial é código: texto, com os espaços da fonte
    assert frame["codigo_area_industrial"].to_list() == [" 0 ", " 220 ", " 0 "]


# -- tipos: ausente, valor fora do formato, idempotência, esquema antigo -----------


def _mes(lake: Path, ano: int, mes: int) -> pl.DataFrame:
    pasta = lake / SOURCE_ID / "focos" / f"ano={ano}" / f"mes={mes}"
    (arquivo,) = pasta.glob("*.parquet")
    return pl.read_parquet(arquivo).sort("identificador_foco")


def test_999_vazio_e_espacos_no_focos(tmp_path: Path) -> None:
    """``-999`` fica ``-999``; vazio vira nulo; os espaços saem na conversão."""
    raw, lake = tmp_path / "raw", tmp_path / "lake"
    gravar(
        raw / "focos-mensal",
        "focos-mensal_2026-12@20261201.csv",
        csv_focos(
            linha_foco(
                ID(1),
                "2026-12-01",
                "01:13:30",
                dias_sem_chuva="-999",
                precipitacao="0.0",
                risco_fogo="-999",
                lat=" -13.251600",
                frp="",
            ),
            linha_foco(
                ID(2),
                "2026-12-01",
                dias_sem_chuva="7",
                precipitacao="0.42",
                risco_fogo="0.79",
            ),
            linha_foco(ID(3), "2026-12-01"),  # sem produto de risco de fogo
        ),
    )
    res = converter.convert(raw, lake, datasets=["focos"])
    assert (res.converted, res.errors, res.warnings) == (1, [], [])
    frame = _mes(lake, 2026, 12)
    assert frame.height == 3
    um, dois, tres = frame.iter_rows(named=True)
    assert um["numero_dias_sem_chuva"] == -999.0 and um["risco_fogo"] == -999.0
    assert um["precipitacao"] == 0.0 and um["latitude"] == -13.2516
    assert um["potencia_radiativa_fogo"] is None
    assert um["data_hora_passagem"] == dt.datetime(
        2026, 12, 1, 1, 13, 30, tzinfo=dt.UTC
    )
    assert (dois["numero_dias_sem_chuva"], dois["risco_fogo"]) == (7.0, 0.79)
    assert dois["potencia_radiativa_fogo"] == 52.7
    assert tres["numero_dias_sem_chuva"] is None and tres["precipitacao"] is None
    assert tres["risco_fogo"] is None
    assert frame["codigo_municipio_ibge"].to_list() == ["1506005"] * 3  # código: texto


def test_valor_fora_do_formato_dentro_do_limite_vira_nulo_e_e_contado(
    tmp_path: Path,
) -> None:
    """Até 0,1% de falhas por coluna: a linha fica, o valor vira nulo e há aviso."""
    raw, lake = tmp_path / "raw", tmp_path / "lake"
    ruins = (
        linha_foco(ID(1), "2026-12-01", precipitacao="abc", frp='"52,7"'),
        linha_foco(ID(2), "2026-12-01", precipitacao="0.5", lat="n/d"),
        linha_foco(ID(3), "2026-12-01", "99:99:99"),
    )
    boas = tuple(
        linha_foco(ID(i), "2026-12-01", precipitacao="0.0") for i in range(4, 3004)
    )
    gravar(
        raw / "focos-mensal",
        "focos-mensal_2026-12@20261201.csv",
        csv_focos(*ruins, *boas),
    )
    res = converter.convert(raw, lake, datasets=["focos"])
    assert res.errors == []
    assert res.converted == 1
    (aviso,) = res.warnings
    assert aviso.startswith("focos-mensal_2026-12@20261201.csv:")
    for parte in (
        "latitude (1)",
        "data_hora_passagem (1)",
        "precipitacao (1)",
        "potencia_radiativa_fogo (1)",
    ):
        assert parte in aviso
    frame = _mes(lake, 2026, 12)
    assert frame.height == 3003  # nenhuma linha se perde
    # o valor ruim e o campo vazio da terceira linha
    assert frame["precipitacao"].null_count() == 2
    assert frame["latitude"].null_count() == 1
    assert frame["data_hora_passagem"].null_count() == 1
    assert check_dataset(lake / "inpe/focos") == []


def test_valor_fora_do_formato_acima_do_limite_falha_o_mes_com_a_coluna(
    tmp_path: Path,
) -> None:
    raw, lake = tmp_path / "raw", tmp_path / "lake"
    gravar(
        raw / "focos-mensal",
        "focos-mensal_2026-12@20261201.csv",
        csv_focos(
            linha_foco(ID(1), "2026-12-01", precipitacao="abc"),
            linha_foco(ID(2), "2026-12-01"),
        ),
    )
    res = converter.convert(raw, lake, datasets=["focos"])
    assert res.converted == 0
    (erro,) = res.errors
    assert "mes=12" in erro and "precipitacao" in erro and "abc" in erro
    assert list(lake.rglob("*.parquet")) == []


def test_historico_valor_fora_do_formato_e_contado_no_rodape(tmp_path: Path) -> None:
    raw, lake = tmp_path / "raw", tmp_path / "lake"
    linhas = fixture_csv("focos-anual-todos-satelites-preenchido").decode().splitlines()
    boas = [linhas[3]] * 3000
    linhas[1] = linhas[1].replace(",5.1,", ",cinco,")  # precipitacao
    linhas[2] = linhas[2].replace(",1.6", ',"1,6"')  # frp com vírgula decimal
    ruim = linhas[3].replace("2022-12-02 16:13:00", "ontem")
    gravar(
        raw / "focos-historico",
        "focos-historico_2022@20231010.zip",
        zip_de(
            ("\n".join([*linhas, ruim, *boas]) + "\n").encode(),
            "focos_br_todos-sats_2022.csv",
        ),
    )
    res = converter.convert(raw, lake, datasets=["focos-historico"])
    assert res.errors == [] and res.converted == 1
    (aviso,) = res.warnings
    assert "data_hora_passagem (1)" in aviso and "precipitacao (1)" in aviso
    assert "potencia_radiativa_fogo (1)" in aviso
    (parquet,) = (lake / "inpe/focos-historico/ano=2022").glob("*.parquet")
    frame = pl.read_parquet(parquet)
    assert frame.height == (len(linhas) - 1) + 1 + 3000
    assert frame["precipitacao"].null_count() == 1
    assert frame["data_hora_passagem"].null_count() == 1


def test_reconverter_o_mesmo_bruto_grava_o_mesmo_conteudo(tmp_path: Path) -> None:
    raw, lake = construir_bruto(tmp_path / "raw"), tmp_path / "lake"
    converter.convert(raw, lake)
    antes = {
        p.relative_to(lake): pl.read_parquet(p) for p in sorted(lake.rglob("*.parquet"))
    }
    assert len(antes) == 3
    segunda = converter.convert(raw, lake)
    assert (segunda.converted, segunda.skipped) == (0, 3)
    forcada = converter.convert(raw, lake, force=True)
    assert (forcada.converted, forcada.errors) == (3, [])
    depois = {
        p.relative_to(lake): pl.read_parquet(p) for p in sorted(lake.rglob("*.parquet"))
    }
    assert depois.keys() == antes.keys()
    for nome, frame in depois.items():
        assert frame.schema == antes[nome].schema
        assert frame.sort(frame.columns[0]).equals(antes[nome].sort(frame.columns[0]))


def _lake_do_contrato_1(raw: Path, lake: Path) -> None:
    """O lake como o conversor anterior o gravava: tudo texto, contrato 1."""
    from quantilica.analytics.lake import DuckSource, GroupMember, LakeWriter
    from quantilica.core.lake import composite_file_key

    mensal = raw / "focos-mensal" / "focos-mensal_2026-11@20261201.csv"
    escritor = LakeWriter(
        lake / SOURCE_ID / "focos", converter._descritor("focos"), force=False
    )
    escritor.write_group(
        "focos_202611",
        [
            GroupMember(
                src=mensal,
                data=DuckSource(
                    f"SELECT * FROM read_csv(['{mensal}'], all_varchar=true)"
                ),
                key=composite_file_key(mensal),
            )
        ],
        partitions={"ano": 2026, "mes": 11},
        converter="inpe-fetcher 0.1.0",
        contract_version=1,
        member_stats=True,
    )
    (anual,) = (raw / "focos-historico").glob("*.zip")
    LakeWriter(
        lake / SOURCE_ID / "focos-historico",
        converter._descritor("focos-historico"),
        force=False,
    ).write_duckdb(
        anual,
        partitions={"ano": 2000},
        separator=",",
        encoding="utf-8",
        header=True,
        converter="inpe-fetcher 0.1.0",
        quote='"',
        escape='"',
        decimal_comma=False,
        members="*.csv",
    )


def test_parquet_antigo_em_texto_e_regravado_no_mesmo_arquivo(tmp_path: Path) -> None:
    """O contrato 3 não deixa Parquet do contrato 1 (texto) misturado com o novo."""
    raw, lake = construir_bruto(tmp_path / "raw"), tmp_path / "lake"
    (raw / "focos-diario" / "focos-diario_2026-12-09@20261209.csv").unlink()
    _lake_do_contrato_1(raw, lake)
    antigos = sorted(lake.rglob("*.parquet"))
    assert len(antigos) == 2
    assert pl.read_parquet(antigos[0]).schema["lat"] == pl.String

    res = converter.convert(raw, lake)
    assert (res.converted, res.skipped, res.errors) == (2, 0, [])
    assert sorted(lake.rglob("*.parquet")) == antigos  # os mesmos arquivos, sem soma
    for dataset, particao, coluna in (
        ("focos", "ano=2026/mes=11", "latitude"),
        ("focos-historico", "ano=2000", "latitude"),
    ):
        (arquivo,) = (lake / SOURCE_ID / dataset / particao).glob("*")
        assert pl.read_parquet(arquivo).schema[coluna] == pl.Float64
    assert converter.convert(raw, lake).skipped == 2  # e agora estão em dia
    for dataset_id in converter.datasets():
        assert check_dataset(lake / SOURCE_ID / dataset_id) == []


# -- fumaça com bruto real (opcional) --------------------------------------------


@pytest.mark.skipif(
    not os.environ.get("INPE_RAW_DIR"), reason="INPE_RAW_DIR não definido"
)
def test_fumaca_com_o_bruto_real(tmp_path: Path) -> None:
    """Converte uma amostra do bruto real e confere linhas, tipos e falhas.

    ``INPE_RAW_DIR`` é a pasta com ``focos-mensal``, ``focos-diario`` e
    ``focos-historico``. Só lê; copia um arquivo de cada pasta para o teste.
    """
    import shutil

    origem = Path(os.environ["INPE_RAW_DIR"])
    raw, lake = tmp_path / "raw", tmp_path / "lake"
    for pasta in ("focos-mensal", "focos-diario", "focos-historico"):
        arquivos = sorted(
            p for p in (origem / pasta).glob("*") if not p.name.endswith(".json")
        )
        if not arquivos:
            continue
        (raw / pasta).mkdir(parents=True)
        shutil.copy(min(arquivos, key=lambda p: p.stat().st_size), raw / pasta)
    res = converter.convert(raw, lake)
    assert res.errors == []
    parquets = sorted(lake.rglob("*.parquet"))
    assert parquets
    for parquet in parquets:
        frame = pl.read_parquet(parquet)
        assert frame.height > 0
        assert frame.schema["latitude"] == pl.Float64
        print(parquet.name, frame.height, res.warnings)  # noqa: T201
