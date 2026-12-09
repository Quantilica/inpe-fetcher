"""Listagem de diretório (autoindex do Apache) do servidor de dados do INPE.

A fonte não tem catálogo além da própria listagem: cada pasta é uma página
``Index of ...`` com uma linha por arquivo (nome, data, tamanho aproximado). Este
módulo lê essa página e devolve os arquivos. O texto da página pode vir em UTF-8
(o servidor atual) ou em ISO-8859-1 (autoindex de outros servidores do mesmo tipo,
com acento no título e no nome do arquivo): a codificação sai do cabeçalho
``Content-Type``, depois de um ``<meta charset>`` e, por último, de uma tentativa
em UTF-8 que cai para ISO-8859-1.
"""

from __future__ import annotations

import datetime as dt
import re
import threading
from dataclasses import dataclass
from typing import Any
from urllib.parse import unquote

from .constants import BASE_URL

__all__ = [
    "ArquivoListado",
    "Listagem",
    "decodificar",
    "parse_indice",
    "tamanho_aproximado",
]

_CHARSET_HEADER = re.compile(r"charset\s*=\s*[\"']?([\w.:-]+)", re.IGNORECASE)
_CHARSET_META = re.compile(rb"<meta[^>]+charset\s*=\s*[\"']?([\w.:-]+)", re.IGNORECASE)
_LINHA = re.compile(r"<tr\b|\n", re.IGNORECASE)
_LINK = re.compile(r"<a\s+[^>]*?href\s*=\s*\"([^\"]*)\"", re.IGNORECASE)
_TAG = re.compile(r"<[^>]+>")
_DATA_TAMANHO = re.compile(
    r"(\d{4}-\d{2}-\d{2} \d{2}:\d{2})\s+(-|\d+(?:\.\d+)?[KMGT]?)(?=\s|$)"
)
_UNIDADES = {"": 1, "K": 1 << 10, "M": 1 << 20, "G": 1 << 30, "T": 1 << 40}


@dataclass(frozen=True)
class ArquivoListado:
    """Uma linha da listagem.

    Attributes:
        nome: Nome do arquivo (ou da subpasta, com ``/`` no fim), já decodificado.
        modificado: Data e hora da coluna "Last modified" (hora do servidor, sem
            fuso); ``None`` se a linha não a traz.
        tamanho: Tamanho aproximado em bytes (a listagem arredonda: ``389M``);
            ``None`` para subpasta ou linha sem tamanho.
    """

    nome: str
    modificado: dt.datetime | None = None
    tamanho: int | None = None

    @property
    def diretorio(self) -> bool:
        """É uma subpasta."""
        return self.nome.endswith("/")


def tamanho_aproximado(texto: str) -> int | None:
    """Bytes de um tamanho de autoindex (``1.8M``, ``22``); ``-`` dá ``None``."""
    texto = texto.strip()
    if not texto or texto == "-":
        return None
    unidade = texto[-1] if texto[-1].isalpha() else ""
    numero = texto[:-1] if unidade else texto
    try:
        return int(float(numero) * _UNIDADES[unidade.upper()])
    except (ValueError, KeyError):
        return None


def decodificar(corpo: bytes, content_type: str | None = None) -> tuple[str, str]:
    """Texto de uma página de listagem e a codificação usada.

    Ordem: ``charset`` do ``Content-Type``, ``<meta charset>`` da página, UTF-8
    estrito e, se falhar, ISO-8859-1 (que lê qualquer sequência de bytes).
    """
    declarada = None
    if content_type and (achado := _CHARSET_HEADER.search(content_type)):
        declarada = achado[1]
    elif achado_meta := _CHARSET_META.search(corpo[:4096]):
        declarada = achado_meta[1].decode("ascii", "replace")
    if declarada:
        try:
            return corpo.decode(declarada), declarada.lower()
        except (LookupError, UnicodeDecodeError):
            pass
    try:
        return corpo.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        return corpo.decode("iso-8859-1"), "iso-8859-1"


def parse_indice(html: str, *, encoding: str = "utf-8") -> list[ArquivoListado]:
    """Os arquivos e subpastas de uma página de autoindex.

    Ignora o ``Parent Directory``, os links de ordenação (``?C=N;O=D``) e links
    absolutos. ``encoding`` é a codificação da página, usada para decodificar o
    nome percent-encoded (``%E7`` é ``ç`` em ISO-8859-1).
    """
    achados: list[ArquivoListado] = []
    vistos: set[str] = set()
    for linha in _LINHA.split(html):
        link = _LINK.search(linha)
        if link is None:
            continue
        href = link[1]
        if not href or href[0] in "?#/" or "://" in href:
            continue
        nome = unquote(href, encoding=encoding, errors="replace")
        if nome in vistos:
            continue
        vistos.add(nome)
        modificado: dt.datetime | None = None
        tamanho: int | None = None
        resto = _TAG.sub(" ", linha[link.end() :])
        if medidas := _DATA_TAMANHO.search(resto):
            modificado = dt.datetime.strptime(medidas[1], "%Y-%m-%d %H:%M")
            tamanho = tamanho_aproximado(medidas[2])
        achados.append(ArquivoListado(nome, modificado, tamanho))
    return achados


class Listagem:
    """Lê as pastas da fonte, uma requisição por pasta e por processo.

    Args:
        client: O cliente HTTP (com a política do host); sem ele, o ``default_client()``
            do SDK com a política da fonte.
        base_url: Raiz das pastas (``BASE_URL``).
    """

    def __init__(self, client: Any = None, *, base_url: str = BASE_URL) -> None:
        self._client = client
        self.base_url = base_url.rstrip("/")
        self._cache: dict[str, list[ArquivoListado]] = {}
        self._lock = threading.Lock()

    @property
    def client(self) -> Any:
        """O cliente HTTP, criado na primeira necessidade."""
        if self._client is None:
            from .client import inpe_client

            self._client = inpe_client()
        return self._client

    @client.setter
    def client(self, valor: Any) -> None:
        self._client = valor
        self.limpar()

    def url(self, pasta: str, nome: str = "") -> str:
        """URL de uma pasta (ou de um arquivo dela)."""
        base = f"{self.base_url}/{pasta.strip('/')}/"
        return base + nome

    def listar(self, pasta: str) -> list[ArquivoListado]:
        """Os itens de uma pasta. Levanta a exceção do cliente se a requisição falha."""
        with self._lock:
            if pasta in self._cache:
                return list(self._cache[pasta])
        resposta = self.client.get(self.url(pasta))
        texto, codificacao = decodificar(
            resposta.content, resposta.headers.get("Content-Type")
        )
        itens = parse_indice(texto, encoding=codificacao)
        with self._lock:
            self._cache[pasta] = itens
        return list(itens)

    def limpar(self) -> None:
        """Esquece as pastas já lidas."""
        with self._lock:
            self._cache.clear()
