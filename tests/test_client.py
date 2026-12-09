"""Limite de taxa (P1): pacing por host e backoff de 429, inclusive com corpo HTML."""

from __future__ import annotations

import pytest
from quantilica.core.http import HostPolicy, HttpClient, HttpStatusError
from quantilica.core.retry import RetryError

from inpe_fetcher.client import (
    INTERVALO,
    PAUSA_429,
    PAUSA_MAXIMA,
    host_policies,
    inpe_client,
)
from inpe_fetcher.constants import HOST

from .conftest import Fonte


def test_politica_do_host() -> None:
    politicas = host_policies()
    assert set(politicas) == {HOST}
    for politica in politicas.values():
        assert politica.min_interval == INTERVALO == 1.0
        assert politica.max_concurrency == 2
        assert politica.backoff_base == PAUSA_429
        assert politica.backoff_max == PAUSA_MAXIMA
        assert politica.breaker_threshold == 0  # disjuntor desligado (sem 2ª revisão)


def test_cliente_padrao_leva_a_politica_e_os_cabecalhos_do_sdk() -> None:
    cliente = inpe_client()
    try:
        assert cliente.host_policies == host_policies()
        assert cliente.emulate_browser is True
    finally:
        cliente.close()


class _Relogio:
    """Relógio e sono falsos: o teste enxerga as pausas sem esperar por elas."""

    def __init__(self) -> None:
        self.agora = 1000.0
        self.pausas: list[float] = []

    def clock(self) -> float:
        return self.agora

    def sleep(self, segundos: float) -> None:
        self.pausas.append(segundos)
        self.agora += segundos


def _cliente(politica: HostPolicy, relogio: _Relogio) -> HttpClient:
    cliente = HttpClient(
        timeout=10,
        attempts=5,
        retry_base_delay=0.01,
        emulate_browser=True,
        host_policies={"127.0.0.1": politica},
    )
    cliente._clock = relogio.clock
    cliente._sleep = relogio.sleep
    return cliente


def test_429_em_html_pausa_o_host_e_dobra_a_pausa(fonte: Fonte) -> None:
    caminho = "/focos/csv/mensal/Brasil/focos_mensal_br_202612.csv"
    url = fonte.servir(caminho, b"a,b\n1,2\n", _agora())
    fonte.recusar(caminho, 2)  # duas recusas em HTML, sem Retry-After
    relogio = _Relogio()
    politica = HostPolicy(min_interval=0.0, backoff_base=30.0, backoff_max=300.0)
    with _cliente(politica, relogio) as cliente:
        resposta = cliente.get(url)
    assert resposta.status_code == 200
    assert fonte.contar("GET", caminho) == 3
    pausas = [p for p in relogio.pausas if p >= 1]
    assert pausas[:2] == [30.0, 60.0]  # backoff_base, depois o dobro


def test_429_com_retry_after_obedece_o_servidor(fonte: Fonte) -> None:
    caminho = "/focos/csv/diario/Brasil/focos_diario_br_20261209.csv"
    url = fonte.servir(caminho, b"a\n1\n", _agora())
    fonte.recusar(caminho, 1, Retry_After="7")
    relogio = _Relogio()
    politica = HostPolicy(min_interval=0.0, backoff_base=30.0, backoff_max=None)
    with _cliente(politica, relogio) as cliente:
        assert cliente.get(url).status_code == 200
    assert 7.0 in relogio.pausas


def test_429_sem_fim_vira_erro_em_vez_de_laco(fonte: Fonte) -> None:
    caminho = "/focos/csv/anual/Brasil_todos_sats/focos_br_todos-sats_2000.zip"
    url = fonte.servir(caminho, b"a\n", _agora())
    fonte.recusar(caminho, 99)
    relogio = _Relogio()
    politica = HostPolicy(min_interval=0.0, backoff_base=1.0, backoff_max=2.0)
    with _cliente(politica, relogio) as cliente, pytest.raises(RetryError) as erro:
        cliente.get(url)
    causa = erro.value.__cause__
    assert isinstance(causa, HttpStatusError) and causa.status_code == 429
    assert fonte.contar("GET", caminho) == 5  # `attempts`, nem uma a mais


def test_pacing_espaca_as_requisicoes_do_host(fonte: Fonte) -> None:
    caminho = "/focos/csv/mensal/Brasil/focos_mensal_br_202611.csv"
    url = fonte.servir(caminho, b"a\n1\n", _agora())
    relogio = _Relogio()
    politica = HostPolicy(min_interval=1.0, backoff_base=30.0)
    with _cliente(politica, relogio) as cliente:
        for _ in range(4):
            cliente.get(url)
    # 4 requisições a 1 req/s: três esperas de ~1 s entre elas
    assert sum(relogio.pausas) == pytest.approx(3.0, abs=0.2)


def _agora():
    import datetime as dt

    return dt.datetime(2026, 12, 1, 4, 0, tzinfo=dt.UTC)
