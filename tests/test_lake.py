"""Conversor do lake: fidelidade (nenhuma coluna perdida), grupos do mês e eras."""

from __future__ import annotations

import csv
import io
from pathlib import Path

import polars as pl
import pytest
from quantilica.analytics.lake import check_dataset
from quantilica.core.lake import Planned, converter_inventory

from inpe_fetcher.constants import ANO_FIM_HISTORICO, COLUNAS
from inpe_fetcher.lake import PARTICOES, SOURCE_ID, converter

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
    return sorted(pl.read_parquet(arquivo)["id"].to_list())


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
def test_fidelidade_lake_igual_ao_bruto(
    dataset: str, fixture: str, esquema: str, particao: str, tmp_path: Path
) -> None:
    """Nenhuma coluna some nem muda de valor (lake = bruto, mais proveniência).

    O lake guarda o texto da fonte: latitude e longitude com os espaços à esquerda,
    ``0`` e ``0.0`` como vieram, e campo vazio como nulo. Fora as colunas do bruto,
    só a ``_origem`` dos arquivos agrupados (proveniência).
    """
    raw = construir_bruto(tmp_path / "raw")
    lake = tmp_path / "lake"
    assert converter.convert(raw, lake, datasets=[dataset]).errors == []
    cabecalho, linhas = _esperado(fixture_csv(fixture))
    assert tuple(cabecalho) == COLUNAS[esquema]
    (parquet,) = (lake / SOURCE_ID / dataset / particao).glob("*.parquet")
    frame = pl.read_parquet(parquet)
    assert frame.height == len(linhas)
    assert frame.columns[: len(cabecalho)] == cabecalho  # mesma ordem da fonte
    assert set(frame.columns) - set(cabecalho) <= {"_origem"}
    for i, coluna in enumerate(cabecalho):
        origem = [linha[i] or None for linha in linhas]
        assert sorted(frame[coluna].to_list(), key=str) == sorted(origem, key=str)


def test_espacos_e_acentos_da_fonte_ficam_como_vieram(tmp_path: Path) -> None:
    raw = construir_bruto(tmp_path / "raw")
    lake = tmp_path / "lake"
    converter.convert(raw, lake, datasets=["focos"])
    (parquet,) = (lake / "inpe/focos/ano=2026/mes=11").glob("*.parquet")
    frame = pl.read_parquet(parquet)
    assert "  -1.530900" in frame["lat"].to_list()  # espaços à esquerda preservados
    assert "TOMÉ-AÇU" in frame["municipio"].to_list()
    assert "Amazônia" in frame["bioma"].to_list()
    assert frame.filter(pl.col("id").str.starts_with("8c3be1cf"))["frp"][0] is None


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


def test_era_dos_anuais_preenchidos_com_espacos_fica_como_a_fonte_publica(
    tmp_path: Path,
) -> None:
    """Anuais de 2018 a 2022 trazem ``" 14 "``; o lake guarda o texto como veio."""
    raw, lake = tmp_path / "raw", tmp_path / "lake"
    corpo = fixture_csv("focos-anual-todos-satelites-preenchido")
    gravar(
        raw / "focos-historico",
        "focos-historico_2022@20231010.zip",
        zip_de(corpo, "focos_br_todos-sats_2022.csv"),
    )
    res = converter.convert(raw, lake, datasets=["focos-historico"])
    assert (res.converted, res.errors) == (1, [])
    cabecalho, linhas = _esperado(corpo)
    (parquet,) = (lake / "inpe/focos-historico/ano=2022").glob("*.parquet")
    frame = pl.read_parquet(parquet)
    assert frame.columns == cabecalho
    for i, coluna in enumerate(cabecalho):
        assert frame[coluna].to_list() == [linha[i] or None for linha in linhas]
    assert frame["numero_dias_sem_chuva"].to_list() == [" 14 ", " 0 ", " 27 "]
    assert frame["id_area_industrial"].to_list() == [" 0 ", " 220 ", " 0 "]
    assert frame["risco_fogo"].to_list() == ["0.1", "-999", "1"]  # -999 fica
