"""Sem o extra ``analysis``, ``convert`` deve falhar com saída limpa."""

from __future__ import annotations

import sys

import pytest
from typer.testing import CliRunner

import inpe_fetcher
from inpe_fetcher.plugin import app


def _sem_lake(monkeypatch) -> None:
    """Simula o extra ausente: importar o módulo lake levanta ImportError."""
    monkeypatch.delattr(inpe_fetcher, "lake", raising=False)
    monkeypatch.setitem(sys.modules, "inpe_fetcher.lake", None)


@pytest.mark.xfail(
    strict=True,
    reason=(
        "plugin.convert levanta RuntimeError (não ImportError): o SDK não "
        "traduz a falta do extra em saída limpa e o traceback escapa"
    ),
)
def test_convert_sem_extra_analysis_sai_com_codigo_1(tmp_path, monkeypatch):
    """A falta do extra vira saída 1 com instrução de instalação, sem traceback."""
    _sem_lake(monkeypatch)

    result = CliRunner().invoke(
        app, ["convert", "-i", str(tmp_path), "-o", str(tmp_path / "lake")]
    )

    assert result.exit_code == 1
    assert isinstance(result.exception, SystemExit), repr(result.exception)
    assert "analysis" in result.output


def test_plugin_traduz_erro_com_mensagem_acionavel(tmp_path, monkeypatch):
    """A mensagem do erro manda instalar o extra, sem ``pip install``."""
    from inpe_fetcher import plugin

    _sem_lake(monkeypatch)

    with pytest.raises(RuntimeError, match="--extra analysis") as info:
        plugin.convert(tmp_path, tmp_path / "lake")

    assert "pip install" not in str(info.value)
