"""Listagem de diretório (autoindex do Apache): leitura e codificação."""

from __future__ import annotations

import datetime as dt

import pytest
from quantilica.core.http import HttpClient

from inpe_fetcher.listagem import (
    Listagem,
    decodificar,
    parse_indice,
    tamanho_aproximado,
)

from .conftest import Fonte, fixture_html

AGORA = dt.datetime(2026, 12, 9, 5, 0, tzinfo=dt.UTC)


def test_tamanhos_aproximados() -> None:
    assert tamanho_aproximado("1.8M") == int(1.8 * 1024**2)
    assert tamanho_aproximado(" 86M") == 86 * 1024**2
    assert tamanho_aproximado("106K") == 106 * 1024
    assert tamanho_aproximado("22") == 22
    assert tamanho_aproximado("-") is None
    assert tamanho_aproximado("") is None


def test_pagina_gravada_do_servidor_do_inpe() -> None:
    texto, codificacao = decodificar(
        fixture_html("indice-mensal"), "text/html;charset=UTF-8"
    )
    assert codificacao == "utf-8"
    itens = parse_indice(texto, encoding=codificacao)
    # sem o Parent Directory nem os links de ordenação do cabeçalho (?C=N;O=D)
    assert [i.nome for i in itens] == [
        "focos_mensal_br_202301.zip",
        "focos_mensal_br_202312.zip",
        "focos_mensal_br_202401.csv",
        "focos_mensal_br_202611.csv",
        "focos_mensal_br_202612.csv",
    ]
    ultimo = itens[-1]
    assert ultimo.modificado == dt.datetime(2026, 12, 9, 2, 56)
    assert ultimo.tamanho == 13 * 1024**2
    assert not ultimo.diretorio


def test_subpastas_aparecem_marcadas() -> None:
    html = (
        '<tr><td><a href="Brasil/">Brasil/</a></td>'
        '<td align="right">2026-12-01 23:56  </td><td align="right">  - </td></tr>'
        '<tr><td><a href="America_Sul/">America_Sul/</a></td>'
        '<td align="right">2026-12-01 23:55  </td><td align="right">  - </td></tr>'
    )
    itens = parse_indice(html)
    assert [(i.nome, i.diretorio, i.tamanho) for i in itens] == [
        ("Brasil/", True, None),
        ("America_Sul/", True, None),
    ]


def test_listagem_em_pre_do_apache_antigo() -> None:
    html = (
        "<pre>\n"
        '<a href="?C=N;O=D">Name</a>   <a href="?C=M;O=A">Last modified</a>\n'
        '<a href="/queimadas/focos/csv/">Parent Directory</a>   -\n'
        '<a href="focos_diario_br_20261208.csv">focos_diario_br_20261208.csv</a> '
        "2026-12-09 03:05  1.1M\n"
        '<a href="focos_diario_br_20261209.csv">focos_diario_br_20261209.csv</a> '
        "2026-12-09 05:06  106K\n"
        "</pre>"
    )
    itens = parse_indice(html)
    assert [(i.nome, i.tamanho) for i in itens] == [
        ("focos_diario_br_20261208.csv", int(1.1 * 1024**2)),
        ("focos_diario_br_20261209.csv", 106 * 1024),
    ]


def _pagina_latin1() -> bytes:
    """Autoindex em ISO-8859-1, com acento no título e no nome de um arquivo."""
    html = (
        "<html><head><title>Índice de /dados/focos</title></head><body><table>"
        '<tr><td><a href="focos_mensal_br_202301.zip">focos_mensal_br_202301.zip</a>'
        "</td><td>2023-12-12 12:10  </td><td>1.8M</td></tr>"
        '<tr><td><a href="relat%F3rio%20de%20a%E7%E3o.txt">relatório de ação.txt</a>'
        "</td><td>2023-12-12 12:11  </td><td>12K</td></tr>"
        "</table></body></html>"
    )
    return html.encode("iso-8859-1")


def test_iso_8859_1_pelo_cabecalho_content_type() -> None:
    texto, codificacao = decodificar(_pagina_latin1(), "text/html; charset=ISO-8859-1")
    assert codificacao == "iso-8859-1" and "Índice" in texto
    itens = parse_indice(texto, encoding=codificacao)
    assert [i.nome for i in itens] == [
        "focos_mensal_br_202301.zip",
        "relatório de ação.txt",
    ]


def test_iso_8859_1_pelo_meta_e_pela_queda_do_utf_8() -> None:
    com_meta = _pagina_latin1().replace(b"<head>", b'<head><meta charset="ISO-8859-1">')
    texto, codificacao = decodificar(com_meta, "text/html")
    assert codificacao == "iso-8859-1" and "Índice" in texto
    # sem declarar nada: o UTF-8 estrito falha e a leitura cai para ISO-8859-1
    texto, codificacao = decodificar(_pagina_latin1(), None)
    assert codificacao == "iso-8859-1" and "Índice" in texto
    # UTF-8 válido continua UTF-8
    assert decodificar("Índice".encode(), None) == ("Índice", "utf-8")


def test_charset_desconhecido_cai_para_a_deteccao() -> None:
    texto, codificacao = decodificar(
        "Índice".encode(), "text/html; charset=inexistente-9"
    )
    assert (texto, codificacao) == ("Índice", "utf-8")


@pytest.fixture
def listagem(fonte: Fonte, cliente: HttpClient) -> Listagem:
    return Listagem(cliente, base_url=fonte.url("/focos/csv"))


def test_listar_le_a_pasta_uma_vez_por_processo(
    fonte: Fonte, listagem: Listagem
) -> None:
    fonte.servir(
        "/focos/csv/mensal/Brasil/",
        fixture_html("indice-mensal"),
        AGORA,
        tipo="text/html;charset=UTF-8",
    )
    primeira = listagem.listar("mensal/Brasil")
    segunda = listagem.listar("mensal/Brasil")
    assert primeira == segunda and len(primeira) == 5
    assert fonte.contar("GET", "/focos/csv/mensal/Brasil/") == 1
    listagem.limpar()
    listagem.listar("mensal/Brasil")
    assert fonte.contar("GET", "/focos/csv/mensal/Brasil/") == 2


def test_listar_decodifica_a_pagina_pelo_content_type(
    fonte: Fonte, listagem: Listagem
) -> None:
    fonte.servir(
        "/focos/csv/anual/",
        _pagina_latin1(),
        AGORA,
        tipo="text/html; charset=ISO-8859-1",
    )
    nomes = [i.nome for i in listagem.listar("anual")]
    assert "relatório de ação.txt" in nomes


def test_listar_propaga_a_falha_da_fonte(fonte: Fonte, listagem: Listagem) -> None:
    with pytest.raises(Exception, match="404"):
        listagem.listar("nao/existe")
