"""Plugin do FetcherApp: comandos, política de frescor e catálogo no ``list``."""

from __future__ import annotations

import pytest
from quantilica.core.http import HttpClient
from quantilica.core.sync import FreshnessPolicy
from typer.testing import CliRunner

from inpe_fetcher import catalog
from inpe_fetcher.listagem import Listagem
from inpe_fetcher.plugin import InpeFetcherApp, app, fetcher

from .conftest import Fonte, servir_pastas

runner = CliRunner()


def test_fetcher_e_do_tipo_do_inpe() -> None:
    assert isinstance(fetcher, InpeFetcherApp)
    assert fetcher.source_id == "inpe"
    assert fetcher.info.cadencia == "daily"
    assert fetcher.freshness_policy == FreshnessPolicy.HEAD_OR_MANIFEST


def test_listagem_e_downloads_dividem_o_mesmo_cliente() -> None:
    """Dois clientes teriam dois ritmos e dobrariam a taxa no host."""
    assert catalog.listagem.client is fetcher.client


def test_comandos_do_sdk_e_do_lake() -> None:
    nomes = {c.name or c.callback.__name__ for c in app.registered_commands}
    assert {"sync", "check", "list", "convert", "pipeline"} <= nomes


def test_list_mostra_tudo_inclusive_o_que_nao_baixa(
    fonte: Fonte, cliente: HttpClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    servir_pastas(fonte)
    monkeypatch.setattr(
        catalog, "listagem", Listagem(cliente, base_url=fonte.url("/focos/csv"))
    )
    resultado = runner.invoke(app, ["list"])
    assert resultado.exit_code == 0, resultado.output
    assert "focos-mensal_202612" in resultado.output
    assert "focos-ams-mensal" in resultado.output  # fora da primeira versão
    assert "dataset(s) no catálogo" in resultado.output
