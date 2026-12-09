"""Documentação dos dados conforme a norma (normas/documentacao-dados no site)."""

from pathlib import Path

from quantilica.core import docs

from inpe_fetcher.lake import converter


def test_documentacao_dos_dados() -> None:
    docs.assert_fetcher_docs(
        Path(__file__).parents[1] / "docs", converter.datasets(), converter.source_id
    )


def test_documentacao_sem_avisos() -> None:
    problemas = docs.check_fetcher_docs(
        Path(__file__).parents[1] / "docs", converter.datasets(), converter.source_id
    )
    assert problemas == []
