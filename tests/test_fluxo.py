"""O fluxo dia a dia: regravação sem mudança de dado não reconverte o lake.

Servidor local, sem rede. A fonte regrava arquivos já publicados (``Last-Modified`` e
``ETag`` novos, BOM e quebras de linha diferentes, ZIP com outro nome de membro); o
fetcher guarda uma versão só e o lake, na segunda rodada, dá ``skipped``.
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import pytest
from quantilica.core.http import HttpClient

from inpe_fetcher.lake import converter
from inpe_fetcher.plugin import (
    JANELAS,
    RAZAO_RECENTE,
    RAZAO_REGERADO,
    RAZAO_TAMANHO,
    fetcher,
)

from .conftest import Fonte, fixture_csv, linha_foco, zip_de
from .test_regeneracao import com_crlf

HOJE = dt.datetime(2026, 12, 9, 12, 0, tzinfo=dt.UTC)
CSV = fixture_csv("focos-mensal")
MENSAL = "/focos/csv/mensal/Brasil/focos_mensal_br_202612.csv"
ANUAL = "/focos/csv/anual/Brasil_todos_sats/focos_br_todos-sats_2000.zip"
DIARIO = "/focos/csv/diario/Brasil/focos_diario_br_20261209.csv"


def noite(n: int, hora: int = 5) -> dt.datetime:
    """``Last-Modified`` da fonte na madrugada ``n`` (dezembro de 2026)."""
    return dt.datetime(2026, 12, n, hora, 0, tzinfo=dt.UTC)


def entrada_mensal(fonte: Fonte, ano: int = 2026, mes: int = 12, **extra: object):
    return {
        "id": f"focos-mensal_{ano}{mes:02d}",
        "base_id": "focos-mensal",
        "group": "focos-mensal",
        "year": ano,
        "month": mes,
        "ext": "csv",
        "tipo": "mensal",
        "download": True,
        "url": fonte.url(
            f"/focos/csv/mensal/Brasil/focos_mensal_br_{ano}{mes:02d}.csv"
        ),
        **extra,
    }


def entrada_anual(fonte: Fonte, ano: int = 2000) -> dict:
    return {
        "id": f"focos-historico_{ano}",
        "base_id": "focos-historico",
        "group": "focos-historico",
        "year": ano,
        "ext": "zip",
        "tipo": "anual",
        "download": True,
        "url": fonte.url(
            f"/focos/csv/anual/Brasil_todos_sats/focos_br_todos-sats_{ano}.zip"
        ),
    }


def entrada_diaria(fonte: Fonte, dia: int = 9) -> dict:
    return {
        "id": f"focos-diario_202612{dia:02d}",
        "base_id": "focos-diario",
        "group": "focos-diario",
        "year": 2026,
        "month": 12,
        "day": dia,
        "ext": "csv",
        "tipo": "diario",
        "download": True,
        "url": fonte.url(
            f"/focos/csv/diario/Brasil/focos_diario_br_202612{dia:02d}.csv"
        ),
    }


@pytest.fixture
def app(cliente: HttpClient, monkeypatch: pytest.MonkeyPatch):
    """O fetcher com o cliente do servidor local e um relógio que o teste controla."""
    monkeypatch.setattr(fetcher, "client", cliente)
    relogio = {"agora": HOJE}
    monkeypatch.setattr(fetcher, "_agora", lambda: relogio["agora"])
    fetcher._reconciliacoes.clear()

    def datar_pelo_relogio_do_teste(raw: Path) -> None:
        """O SDK grava ``fetched_at`` com a hora real; no teste vale o relógio falso.

        Sem isto a idade de uma conferência dependeria do dia em que a suíte roda
        (manifesto "no futuro" do relógio falso vira "conferido há pouco").
        """
        for sidecar in Path(raw).rglob("*.manifest.json"):
            dados = json.loads(sidecar.read_text(encoding="utf-8"))
            quando = dt.datetime.fromisoformat(dados["fetched_at"])
            if quando.tzinfo is None:
                quando = quando.replace(tzinfo=dt.UTC)
            if quando > relogio["agora"]:
                dados["fetched_at"] = relogio["agora"].isoformat()
                sidecar.write_text(json.dumps(dados), encoding="utf-8")

    for nome in ("download_entry", "download_datasets"):
        original = getattr(fetcher, nome)

        def embrulhado(*args, _orig=original, **kwargs):
            resultado = _orig(*args, **kwargs)
            datar_pelo_relogio_do_teste(args[1])
            return resultado

        monkeypatch.setattr(fetcher, nome, embrulhado)
    app = type("App", (), {"relogio": relogio})()
    app.avancar = lambda **kw: relogio.update(
        agora=relogio["agora"] + dt.timedelta(**kw)
    )
    return app


def _versoes(pasta: Path) -> list[str]:
    return sorted(
        p.name for p in pasta.iterdir() if not p.name.endswith(".manifest.json")
    )


def test_segunda_execucao_sobre_arquivo_regerado_e_skipped(
    fonte: Fonte, app, tmp_path: Path
) -> None:
    raw, lake = tmp_path / "raw", tmp_path / "lake"
    entrada = entrada_mensal(fonte)

    # dia 1: primeira coleta do mês
    fonte.servir(MENSAL, CSV, noite(1), etag='"n1-a"')
    caminho1 = fetcher.download_entry(entrada, raw)
    assert caminho1.name == "focos-mensal_2026-12@20261201.csv"
    assert fetcher.download_skip_reason(entrada, caminho1) is None
    primeira = converter.convert(raw, lake, datasets=["focos"])
    assert (primeira.converted, primeira.skipped, primeira.errors) == (1, 0, [])

    # dia 2: mesmo dado, ETag, data, BOM e quebras de linha novos
    app.avancar(days=1)
    fonte.servir(MENSAL, com_crlf(CSV), noite(2), etag='"n2-b"')
    caminho2 = fetcher.download_entry(entrada, raw)
    assert caminho2 == caminho1  # a versão vigente continua a de ontem
    assert fetcher.download_skip_reason(entrada, caminho2) == RAZAO_REGERADO
    assert _versoes(raw / "focos-mensal") == ["focos-mensal_2026-12@20261201.csv"]

    # o lake: a segunda execução não reconverte nada
    segunda = converter.convert(raw, lake, datasets=["focos"])
    assert (segunda.converted, segunda.skipped, segunda.errors) == (0, 1, [])


def test_anual_fechado_regerado_com_outro_zip_e_skipped(
    fonte: Fonte, app, tmp_path: Path
) -> None:
    """Ano fechado: o ZIP novo tem outro tamanho e outro membro, o dado é o mesmo."""
    raw, lake = tmp_path / "raw", tmp_path / "lake"
    entrada = entrada_anual(fonte)
    dados = fixture_csv("focos-anual-todos-satelites")
    antigo = zip_de(dados, "focos_br_todos-sats_2000.csv", (2025, 9, 8, 14, 10, 0))
    fonte.servir(ANUAL, antigo, noite(1), tipo="application/zip")
    primeiro = fetcher.download_entry(entrada, raw)
    assert converter.convert(raw, lake, datasets=["focos-historico"]).converted == 1

    app.avancar(days=1)
    novo = zip_de(dados, "tmp/focos_br_todos-sats_2000.csv", (2026, 6, 17, 13, 42, 0))
    assert len(novo) != len(antigo)
    fonte.servir(ANUAL, novo, noite(2), tipo="application/zip")
    # o tamanho mudou: o check manda baixar, e o detector descarta o regerado
    assert fetcher.check_entry(entrada, raw).action == "download"
    segundo = fetcher.download_entry(entrada, raw)
    assert segundo == primeiro
    assert fetcher.download_skip_reason(entrada, segundo) == RAZAO_REGERADO
    assert _versoes(raw / "focos-historico") == ["focos-historico_2000@20261201.zip"]
    res = converter.convert(raw, lake, datasets=["focos-historico"])
    assert (res.converted, res.skipped, res.errors) == (0, 1, [])


def test_dado_que_mudou_guarda_as_duas_versoes_e_reconverte(
    fonte: Fonte, app, tmp_path: Path
) -> None:
    raw, lake = tmp_path / "raw", tmp_path / "lake"
    entrada = entrada_mensal(fonte)
    fonte.servir(MENSAL, CSV, noite(1))
    fetcher.download_entry(entrada, raw)
    converter.convert(raw, lake, datasets=["focos"])

    app.avancar(days=1)
    maior = (
        CSV
        + linha_foco("ffffffff-0000-3000-8000-000000000009", "2026-12-01").encode()
        + b"\n"
    )
    fonte.servir(MENSAL, maior, noite(2))
    novo = fetcher.download_entry(entrada, raw)
    assert novo.name == "focos-mensal_2026-12@20261202.csv"
    assert fetcher.download_skip_reason(entrada, novo) is None
    assert len(_versoes(raw / "focos-mensal")) == 2  # a anterior fica ao lado
    res = converter.convert(raw, lake, datasets=["focos"])
    assert (res.converted, res.skipped) == (1, 0)


def test_mesma_janela_nao_baixa_de_novo(fonte: Fonte, app, tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    entrada = entrada_mensal(fonte)
    fonte.servir(MENSAL, CSV, noite(1))
    primeiro = fetcher.download_entry(entrada, raw)
    gets = fonte.contar("GET", MENSAL)
    app.avancar(hours=1)
    de_novo = fetcher.download_entry(entrada, raw)
    assert de_novo == primeiro
    assert fonte.contar("GET", MENSAL) == gets  # conferido há menos de 12 h


def test_force_baixa_mesmo_conferido_hoje(fonte: Fonte, app, tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    entrada = entrada_mensal(fonte)
    fonte.servir(MENSAL, CSV, noite(1))
    fetcher.download_entry(entrada, raw)
    gets = fonte.contar("GET", MENSAL)
    fonte.servir(MENSAL, com_crlf(CSV), noite(2))
    forcado = fetcher.download_entry(entrada, raw, force=True)
    assert fonte.contar("GET", MENSAL) == gets + 1
    assert fetcher.download_skip_reason(entrada, forcado) == RAZAO_REGERADO


def test_entrada_fora_do_conjunto_padrao_nunca_vai_a_rede(
    fonte: Fonte, app, tmp_path: Path
) -> None:
    entrada = entrada_anual(fonte) | {
        "download": False,
        "download_note": "fora da primeira versão",
    }
    caminho = fetcher.download_entry(entrada, tmp_path)
    assert fetcher.download_skip_reason(entrada, caminho) == "fora da primeira versão"
    assert not caminho.exists()
    item = fetcher.check_entry(entrada, tmp_path)
    assert item.action == "skip-up-to-date" and item.reason.startswith("nao-baixa")
    assert fonte.pedidos == []


# -- check ---------------------------------------------------------------------


def _coletado(fonte: Fonte, raw: Path, entrada: dict, caminho: str, corpo: bytes):
    """Coleta a entrada; a fixture ``app`` data o manifesto pelo relógio do teste."""
    fonte.servir(caminho, corpo, noite(1))
    fetcher.download_entry(entrada, raw)
    return entrada


def test_check_mensal_conferido_ha_pouco_nao_faz_requisicao(
    fonte: Fonte, app, tmp_path: Path
) -> None:
    entrada = _coletado(fonte, tmp_path, entrada_mensal(fonte), MENSAL, CSV)
    antes = len(fonte.pedidos)
    item = fetcher.check_entry(entrada, tmp_path)
    assert (item.action, item.reason) == ("skip-up-to-date", RAZAO_RECENTE)
    assert len(fonte.pedidos) == antes
    assert JANELAS["mensal"] == dt.timedelta(hours=12)
    assert JANELAS["diario"] == dt.timedelta(hours=1)


def test_check_mes_aberto_baixa_depois_da_janela(
    fonte: Fonte, app, tmp_path: Path
) -> None:
    entrada = _coletado(fonte, tmp_path, entrada_mensal(fonte), MENSAL, CSV)
    app.avancar(hours=13)
    fonte.servir(MENSAL, com_crlf(CSV), noite(10), etag='"x-y"')
    assert fetcher.check_entry(entrada, tmp_path).action == "download"


def test_check_mes_fechado_com_mesmo_tamanho_nao_rebaixa(
    fonte: Fonte, app, tmp_path: Path
) -> None:
    caminho = "/focos/csv/mensal/Brasil/focos_mensal_br_202611.csv"
    entrada = _coletado(fonte, tmp_path, entrada_mensal(fonte, mes=11), caminho, CSV)
    app.avancar(days=1)
    fonte.servir(caminho, CSV, noite(2), etag='"x-y"')  # regravado: mesmo tamanho
    item = fetcher.check_entry(entrada, tmp_path)
    assert (item.action, item.reason) == ("skip-up-to-date", RAZAO_TAMANHO)
    assert item.remote_size == len(CSV)


def test_check_mes_fechado_com_tamanho_novo_baixa(
    fonte: Fonte, app, tmp_path: Path
) -> None:
    caminho = "/focos/csv/mensal/Brasil/focos_mensal_br_202611.csv"
    entrada = _coletado(fonte, tmp_path, entrada_mensal(fonte, mes=11), caminho, CSV)
    app.avancar(days=1)
    fonte.servir(caminho, CSV + b"x,y\n", noite(2))
    assert fetcher.check_entry(entrada, tmp_path).action == "download"


def test_check_fechado_depois_de_30_dias_confere_o_conteudo(
    fonte: Fonte, app, tmp_path: Path
) -> None:
    dados = zip_de(fixture_csv("focos-anual-todos-satelites"), "tmp/x.csv")
    entrada = _coletado(fonte, tmp_path, entrada_anual(fonte), ANUAL, dados)
    app.avancar(days=31)
    fonte.servir(ANUAL, dados, noite(2))
    assert fetcher.check_entry(entrada, tmp_path).action == "download"


def test_check_diario_do_dia_baixa_e_o_de_antes_de_ontem_nao(
    fonte: Fonte, app, tmp_path: Path
) -> None:
    hoje = _coletado(fonte, tmp_path, entrada_diaria(fonte, 9), DIARIO, CSV)
    antigo_caminho = "/focos/csv/diario/Brasil/focos_diario_br_20261205.csv"
    antigo = _coletado(fonte, tmp_path, entrada_diaria(fonte, 5), antigo_caminho, CSV)
    app.avancar(hours=2)  # passou a janela de 1 h
    fonte.servir(DIARIO, CSV + b"x\n", noite(9, 14))
    fonte.servir(antigo_caminho, CSV, noite(9, 14), etag='"x-y"')
    assert fetcher.check_entry(hoje, tmp_path).action == "download"
    item = fetcher.check_entry(antigo, tmp_path)
    assert (item.action, item.reason) == ("skip-up-to-date", RAZAO_TAMANHO)


def test_check_sem_versao_local_baixa(fonte: Fonte, app, tmp_path: Path) -> None:
    fonte.servir(MENSAL, CSV, noite(1))
    item = fetcher.check_entry(entrada_mensal(fonte), tmp_path)
    assert (item.action, item.reason) == ("download", "not-present")


def test_sync_conta_o_regerado_como_pulado_nao_como_baixado(
    fonte: Fonte, app, tmp_path: Path
) -> None:
    """Pelo ``download_datasets`` (o que o ``sync`` usa), em paralelo."""
    raw = tmp_path / "raw"
    entrada = entrada_mensal(fonte)
    fonte.servir(MENSAL, CSV, noite(1))
    ok, total, erros = fetcher.download_datasets([entrada], raw, workers=2)
    assert (ok, total, erros) == (1, 1, [])
    assert fetcher.last_download_stats.skipped_items == []

    app.avancar(days=1)
    fonte.servir(MENSAL, com_crlf(CSV), noite(2), etag='"n2-b"')
    ok, total, erros = fetcher.download_datasets([entrada], raw, workers=2)
    assert (ok, total, erros) == (1, 1, [])
    assert fetcher.last_download_stats.skipped_items == [
        ("focos-mensal_202612", RAZAO_REGERADO)
    ]
    assert _versoes(raw / "focos-mensal") == ["focos-mensal_2026-12@20261201.csv"]


def test_429_em_html_no_download_pausa_e_tenta_de_novo(
    fonte: Fonte, app, tmp_path: Path
) -> None:
    """O servidor recusa o primeiro pedido com 429 em HTML; o arquivo vem depois."""
    entrada = entrada_mensal(fonte)
    fonte.servir(MENSAL, CSV, noite(1))
    fonte.recusar(MENSAL, 1, Retry_After="0")
    caminho = fetcher.download_entry(entrada, tmp_path)
    assert caminho.read_bytes() == CSV
    assert fonte.recusas[MENSAL] == []  # a recusa foi consumida e o host esperou


def test_pagina_html_no_lugar_do_csv_nao_vira_bruto(
    fonte: Fonte, app, tmp_path: Path
) -> None:
    """Resposta 200 com página de erro no lugar do CSV não substitui o arquivo."""
    fonte.servir(
        MENSAL, b"<html><body>Manutencao</body></html>", noite(1), tipo="text/html"
    )
    with pytest.raises(Exception) as erro:  # noqa: PT011 - a validação é do SDK
        fetcher.download_entry(entrada_mensal(fonte), tmp_path)
    assert "html" in str(erro.value).lower() or "csv" in str(erro.value).lower()
    assert not list(tmp_path.rglob("*.csv"))
