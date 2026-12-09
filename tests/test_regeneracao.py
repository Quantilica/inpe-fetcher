"""Detector de regeração (P2): mesmo dado com carimbo, ETag e contêiner novos."""

from __future__ import annotations

import datetime as dt
import hashlib
from pathlib import Path

from quantilica.core.manifests import read_manifest_sidecar
from quantilica.core.regeneration import detect_regeneration

from inpe_fetcher.regeneracao import (
    REGRA,
    abrir_csv,
    reconciliar,
    ultima_versao,
    verificado_em,
)

from .conftest import csv_focos, fixture_csv, gravar, linha_foco, zip_de

CSV = fixture_csv("focos-mensal")
OUTRO = (
    CSV
    + linha_foco("zzzzzzzz-0000-3000-8000-000000000001", "2026-11-30").encode()
    + b"\n"
)
PASTA = "focos-mensal"


def com_crlf(corpo: bytes, *, bom: bool = True) -> bytes:
    """O mesmo CSV com CRLF entre os registros e, se pedido, BOM."""
    texto = corpo.decode("utf-8-sig").replace("\n", "\r\n")
    return (b"\xef\xbb\xbf" if bom else b"") + texto.encode("utf-8")


def _bruto(pasta: Path, nome: str, corpo: bytes, **kw: str) -> Path:
    return gravar(pasta / PASTA, nome, corpo, **kw)


def test_mesmo_dado_etag_novo_da_skipped(tmp_path: Path) -> None:
    """A segunda execução sobre arquivo regerado sem mudança é ``skipped``."""
    antigo = _bruto(tmp_path, "focos-mensal_2026-11@20261201.csv", CSV, etag='"a-1"')
    regerado = com_crlf(CSV)  # BOM, CRLF, ETag e data novos; o dado é o mesmo
    novo = _bruto(
        tmp_path,
        "focos-mensal_2026-11@20261202.csv",
        regerado,
        etag='"b-2"',
        quando="2026-12-02T05:00:00Z",
    )
    assert hashlib.sha256(regerado).hexdigest() != hashlib.sha256(CSV).hexdigest()

    with abrir_csv(novo) as fh:
        resultado = detect_regeneration(
            fh,
            REGRA,
            previous_manifest=read_manifest_sidecar(antigo),
            previous_source=antigo,
            new_etag='"b-2"',
        )
    assert resultado.status == "skipped"
    assert resultado.etag_changed is True


def test_dado_diferente_e_changed_e_primeira_versao_e_new(tmp_path: Path) -> None:
    antigo = _bruto(tmp_path, "focos-mensal_2026-11@20261201.csv", CSV)
    novo = _bruto(tmp_path, "focos-mensal_2026-11@20261202.csv", OUTRO)
    with abrir_csv(novo) as fh:
        assert (
            detect_regeneration(fh, REGRA, previous_source=antigo).status == "changed"
        )
    with abrir_csv(antigo) as fh:
        assert detect_regeneration(fh, REGRA).status == "new"


def test_zip_regravado_com_data_nova_dentro_e_o_mesmo_dado(tmp_path: Path) -> None:
    """O ZIP anual muda de bytes (data do membro, pasta ``tmp/``); o dado, não."""
    a = _bruto(
        tmp_path,
        "focos-mensal_2023-01@20231212.zip",
        zip_de(CSV, "focos_mensal_br_202301.csv", (2023, 9, 15, 10, 48, 0)),
    )
    b = _bruto(
        tmp_path,
        "focos-mensal_2023-01@20261217.zip",
        zip_de(CSV, "tmp/focos_mensal_br_202301.csv", (2026, 6, 17, 13, 39, 0)),
        quando="2026-06-17T16:42:00Z",
    )
    assert a.read_bytes() != b.read_bytes()
    with abrir_csv(b) as novo, abrir_csv(a) as anterior:
        resultado = detect_regeneration(novo, REGRA, previous_source=anterior)
    assert resultado.status == "skipped"


def test_zip_sem_exatamente_um_csv_e_erro(tmp_path: Path) -> None:
    import zipfile

    destino = tmp_path / "dois.zip"
    with zipfile.ZipFile(destino, "w") as zf:
        zf.writestr("a.csv", CSV)
        zf.writestr("b.csv", CSV)
    try:
        with abrir_csv(destino):
            raise AssertionError("devia falhar")
    except ValueError as exc:
        assert "esperava 1 CSV" in str(exc)


def test_reconciliar_descarta_o_regerado_e_anota_a_conferencia(tmp_path: Path) -> None:
    antigo = _bruto(tmp_path, "focos-mensal_2026-11@20261201.csv", CSV)
    novo = _bruto(
        tmp_path,
        "focos-mensal_2026-11@20261202.csv",
        com_crlf(CSV),
        quando="2026-12-02T05:00:00Z",
    )
    quando = dt.datetime(2026, 12, 2, 5, 30, tzinfo=dt.UTC)
    feito = reconciliar(novo, agora=quando)

    assert feito.status == "skipped"
    assert feito.mantido == antigo and feito.descartado == novo
    assert (
        not novo.exists() and not novo.with_name(novo.name + ".manifest.json").exists()
    )
    assert antigo.read_bytes() == CSV  # a versão anterior não foi tocada
    manifest = read_manifest_sidecar(antigo)
    assert manifest is not None
    assert manifest.content_sha256 and manifest.normalizer == REGRA.name
    assert manifest.metadata["verificado_em"] == "2026-12-02T05:30:00Z"
    assert verificado_em(manifest) == quando


def test_reconciliar_dado_novo_guarda_as_duas_versoes_e_o_hash(tmp_path: Path) -> None:
    antigo = _bruto(tmp_path, "focos-mensal_2026-11@20261201.csv", CSV)
    novo = _bruto(tmp_path, "focos-mensal_2026-11@20261202.csv", OUTRO)
    feito = reconciliar(novo)
    assert feito.status == "changed" and feito.mantido == novo
    assert antigo.exists() and novo.exists()
    manifest = read_manifest_sidecar(novo)
    assert manifest is not None and manifest.content_sha256


def test_reconciliar_primeira_versao_e_new(tmp_path: Path) -> None:
    unico = _bruto(tmp_path, "focos-mensal_2026-11@20261201.csv", CSV)
    feito = reconciliar(unico)
    assert feito.status == "new" and feito.mantido == unico
    manifest = read_manifest_sidecar(unico)
    assert manifest is not None and manifest.normalizer == REGRA.name


def test_noite_seguinte_compara_pelo_hash_do_manifesto(tmp_path: Path) -> None:
    """Depois da primeira noite o hash já está no manifesto: nem relê a anterior."""
    antigo = _bruto(tmp_path, "focos-mensal_2026-11@20261201.csv", CSV)
    reconciliar(antigo)  # grava o hash do conteúdo
    novo = _bruto(
        tmp_path,
        "focos-mensal_2026-11@20261202.csv",
        com_crlf(CSV, bom=False),
        quando="2026-12-02T05:00:00Z",
    )
    manifest = read_manifest_sidecar(antigo)
    with abrir_csv(novo) as fh:
        resultado = detect_regeneration(fh, REGRA, previous_manifest=manifest)
    assert resultado.status == "skipped"


def test_linha_a_mais_no_mes_corrente_nao_e_regeracao(tmp_path: Path) -> None:
    """O mês aberto cresce todo dia: dado novo é ``changed``, não ``skipped``."""
    ontem = csv_focos(
        linha_foco("a" * 8 + "-0000-3000-8000-000000000001", "2026-12-01")
    )
    hoje = csv_focos(
        linha_foco("a" * 8 + "-0000-3000-8000-000000000001", "2026-12-01"),
        linha_foco("a" * 8 + "-0000-3000-8000-000000000002", "2026-12-02"),
    )
    _bruto(tmp_path, "focos-mensal_2026-12@20261202.csv", ontem)
    novo = _bruto(tmp_path, "focos-mensal_2026-12@20261203.csv", hoje)
    assert reconciliar(novo).status == "changed"


def test_ultima_versao_ignora_manifestos_outras_chaves_e_o_proprio(
    tmp_path: Path,
) -> None:
    pasta = tmp_path / PASTA
    a = _bruto(tmp_path, "focos-mensal_2026-11@20261201.csv", CSV)
    b = _bruto(tmp_path, "focos-mensal_2026-11@20261203.csv", CSV)
    _bruto(tmp_path, "focos-mensal_2026-10@20261205.csv", CSV)  # outro mês
    (pasta / "focos-mensal_2026-11@20261206.csv.tmp").write_bytes(b"x")
    assert ultima_versao(pasta, "focos-mensal_2026-11@20261209.csv") == b
    assert ultima_versao(pasta, b.name, excluindo=b) == a
    assert ultima_versao(tmp_path / "nao-existe", "x@20261201.csv") is None
