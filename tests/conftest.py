"""Pytest configuration and fixtures for inpe-fetcher.

``fonte`` sobe um servidor HTTP local que imita o servidor de dados do INPE:
serve arquivos com ``Last-Modified`` e ``ETag`` à escolha do teste (para
simular a regravação) e recusa com 429 em HTML quando o teste manda. Nada sai
para a rede.
"""

from __future__ import annotations

import datetime as dt
import email.utils
import hashlib
import io
import threading
import zipfile
from collections.abc import Iterator
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from quantilica.core.http import HttpClient
from quantilica.core.manifests import (
    DownloadManifest,
    SourceMetadata,
    write_manifest_sidecar,
)

FIXTURES = Path(__file__).parent / "fixtures"
HTML_429 = b"<html><body><h1>429 Too Many Requests</h1></body></html>"


@dataclass
class Recurso:
    corpo: bytes
    last_modified: dt.datetime
    etag: str
    tipo: str = "application/octet-stream"


@dataclass
class Fonte:
    """Servidor falso do INPE."""

    porta: int = 0
    recursos: dict[str, Recurso] = field(default_factory=dict)
    pedidos: list[tuple[str, str]] = field(default_factory=list)
    recusas: dict[str, list[dict[str, str]]] = field(default_factory=dict)

    def servir(
        self,
        caminho: str,
        corpo: bytes,
        last_modified: dt.datetime,
        etag: str | None = None,
        tipo: str = "application/octet-stream",
    ) -> str:
        etag = etag or f'"{int(last_modified.timestamp()):x}-{len(corpo):x}"'
        self.recursos[caminho] = Recurso(corpo, last_modified, etag, tipo)
        return self.url(caminho)

    def recusar(self, caminho: str, vezes: int, **cabecalhos: str) -> None:
        """Os próximos ``vezes`` pedidos ao caminho recebem 429 com corpo HTML."""
        self.recusas[caminho] = [dict(cabecalhos) for _ in range(vezes)]

    def url(self, caminho: str) -> str:
        return f"http://127.0.0.1:{self.porta}{caminho}"

    def contar(self, metodo: str, caminho: str) -> int:
        return sum(1 for m, c in self.pedidos if (m, c) == (metodo, caminho))


def _handler(fonte: Fonte) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args: object) -> None:
            return

        def _responder(self, metodo: str) -> None:
            caminho = self.path.split("?")[0]
            fonte.pedidos.append((metodo, caminho))
            fila = fonte.recusas.get(caminho)
            if fila:
                extra = fila.pop(0)
                self.send_response(429)
                self.send_header("Content-Type", "text/html")
                self.send_header("Content-Length", str(len(HTML_429)))
                for chave, valor in extra.items():
                    self.send_header(chave.replace("_", "-"), valor)
                self.end_headers()
                if metodo == "GET":
                    self.wfile.write(HTML_429)
                return
            recurso = fonte.recursos.get(caminho)
            if recurso is None:
                self.send_response(404)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Type", recurso.tipo)
            self.send_header("Content-Length", str(len(recurso.corpo)))
            self.send_header(
                "Last-Modified",
                email.utils.format_datetime(recurso.last_modified, usegmt=True),
            )
            self.send_header("ETag", recurso.etag)
            self.end_headers()
            if metodo == "GET":
                self.wfile.write(recurso.corpo)

        def do_GET(self) -> None:
            self._responder("GET")

        def do_HEAD(self) -> None:
            self._responder("HEAD")

    return Handler


@pytest.fixture
def fonte() -> Iterator[Fonte]:
    estado = Fonte()
    servidor = ThreadingHTTPServer(("127.0.0.1", 0), _handler(estado))
    estado.porta = servidor.server_address[1]
    thread = threading.Thread(target=servidor.serve_forever, daemon=True)
    thread.start()
    try:
        yield estado
    finally:
        servidor.shutdown()
        servidor.server_close()
        thread.join(timeout=5)


@pytest.fixture
def cliente() -> Iterator[HttpClient]:
    """Cliente do SDK contra o servidor local, sem pausas longas."""
    with HttpClient(
        timeout=10, attempts=3, retry_base_delay=0.01, emulate_browser=True
    ) as c:
        yield c


def fixture_csv(nome: str) -> bytes:
    """O CSV de exemplo da família (cabeçalho real, linhas sintéticas)."""
    return (FIXTURES / f"{nome}.csv").read_bytes()


def fixture_html(nome: str) -> bytes:
    """A página de listagem gravada (``tests/fixtures/<nome>.html``)."""
    return (FIXTURES / f"{nome}.html").read_bytes()


def zip_de(
    corpo: bytes, membro: str, data: tuple[int, ...] = (2026, 6, 17, 13, 39, 0)
) -> bytes:
    """Um ZIP com um membro só (``membro`` pode ter pasta: ``tmp/x.csv``)."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(zipfile.ZipInfo(membro, date_time=data), corpo)  # type: ignore[arg-type]
    return buffer.getvalue()


CABECALHO_FOCOS = fixture_csv("focos-mensal").splitlines()[0].decode()


def linha_foco(id_: str, dia: str, hora: str = "00:00:00", **extra: str) -> str:
    """Uma linha da família ``focos`` (mensal e diário) com o ``id`` e o dia dados."""
    campos = {
        "lat": "  -2.192900",
        "lon": " -53.743600",
        "satelite": "GOES-19",
        "municipio": "PRAINHA",
        "estado": "PARÁ",
        "pais": "Brasil",
        "municipio_id": "1506005",
        "estado_id": "15",
        "pais_id": "33",
        "bioma": "Amazônia",
        "frp": "52.7",
        "dias_sem_chuva": "",
        "precipitacao": "",
        "risco_fogo": "",
    }
    campos.update(extra)
    return ",".join(
        [
            id_,
            campos["lat"],
            campos["lon"],
            f"{dia} {hora}",
            campos["satelite"],
            campos["municipio"],
            campos["estado"],
            campos["pais"],
            campos["municipio_id"],
            campos["estado_id"],
            campos["pais_id"],
            campos["dias_sem_chuva"],
            campos["precipitacao"],
            campos["risco_fogo"],
            campos["bioma"],
            campos["frp"],
        ]
    )


def csv_focos(*linhas: str) -> bytes:
    """Um CSV da família ``focos`` com as linhas dadas."""
    return ("\n".join([CABECALHO_FOCOS, *linhas]) + "\n").encode()


def gravar(
    pasta: Path,
    nome: str,
    corpo: bytes,
    *,
    etag: str = '"a-1"',
    quando: str = "2026-12-01T05:00:00Z",
    dataset_id: str | None = None,
) -> Path:
    """Grava um bruto com o manifesto lateral, como a coleta faz."""
    pasta.mkdir(parents=True, exist_ok=True)
    caminho = pasta / nome
    caminho.write_bytes(corpo)
    manifest = DownloadManifest(
        source_id="inpe",
        dataset_id=dataset_id or pasta.name,
        url=f"https://exemplo.invalido/{nome}",
        fetched_at=quando,
        sha256=hashlib.sha256(corpo).hexdigest(),
        size_bytes=len(corpo),
        source_meta=SourceMetadata(etag=etag),
    )
    write_manifest_sidecar(caminho, manifest)
    return caminho


def construir_bruto(raiz: Path) -> Path:
    """Um bruto com um arquivo de cada família do conjunto padrão.

    Mensal de 2026-11 (fechado), diário de 2026-12-09 (dia em curso, sem mensal de
    dezembro) e anual de 2000, em ZIP com a pasta ``tmp/`` no nome do membro.
    """
    gravar(
        raiz / "focos-mensal",
        "focos-mensal_2026-11@20261201.csv",
        fixture_csv("focos-mensal"),
    )
    gravar(
        raiz / "focos-diario",
        "focos-diario_2026-12-09@20261209.csv",
        fixture_csv("focos-diario"),
    )
    gravar(
        raiz / "focos-historico",
        "focos-historico_2000@20260617.zip",
        zip_de(
            fixture_csv("focos-anual-todos-satelites"),
            "tmp/focos_br_todos-sats_2000.csv",
        ),
    )
    return raiz


def pagina_indice(pasta: str, itens: list[tuple[str, str, str]]) -> bytes:
    """Uma página de autoindex do Apache (``nome``, ``AAAA-MM-DD hh:mm``, tamanho)."""
    linhas = [
        '<tr class="even"><td class="indexcolicon"><img src="/icons/back.gif" '
        'alt="[PARENTDIR]"></td><td class="indexcolname"><a href="/focos/">'
        'Parent Directory</a></td><td class="indexcollastmod">&nbsp;</td>'
        '<td class="indexcolsize">  - </td></tr>'
    ]
    for nome, quando, tamanho in itens:
        linhas.append(
            '<tr class="odd"><td class="indexcolicon"><img src="/icons/text.gif" '
            f'alt="[TXT]"></td><td class="indexcolname"><a href="{nome}">{nome}</a>'
            f'</td><td class="indexcollastmod">{quando}  </td>'
            f'<td class="indexcolsize">{tamanho}</td></tr>'
        )
    return (
        f"<html><head><title>Index of {pasta}</title></head><body>"
        f'<table id="indexlist">{"".join(linhas)}</table></body></html>'
    ).encode()


def servir_pastas(fonte: Fonte, quando: dt.datetime | None = None) -> None:
    """Serve a listagem de cada pasta do Brasil e da América do Sul."""
    quando = quando or dt.datetime(2026, 12, 9, 8, 0, tzinfo=dt.UTC)
    html = "text/html;charset=UTF-8"
    paginas = {
        "mensal/Brasil": fixture_html("indice-mensal"),
        "diario/Brasil": pagina_indice(
            "diario/Brasil",
            [
                ("focos_diario_br_20261208.csv", "2026-12-09 03:05", "1.1M"),
                ("focos_diario_br_20261209.csv", "2026-12-09 05:06", "106K"),
            ],
        ),
        "anual/Brasil_todos_sats": pagina_indice(
            "anual/Brasil_todos_sats",
            [
                ("focos_br_todos-sats_1998.zip", "2026-06-17 13:39", "2.4M"),
                ("focos_br_todos-sats_2022.zip", "2023-10-10 15:40", "69M"),
                ("focos_br_todos-sats_2023.zip", "2024-05-03 09:33", "68M"),
            ],
        ),
        "anual/Brasil_sat_ref": pagina_indice(
            "anual/Brasil_sat_ref",
            [("focos_br_ref_2003.zip", "2023-08-09 12:38", "6.4M")],
        ),
        "mensal/America_Sul": pagina_indice(
            "mensal/America_Sul",
            [
                ("focos_mensal_202301.zip", "2023-08-31 17:24", "126M"),
                ("focos_mensal_202612.csv", "2026-12-09 02:55", "17M"),
            ],
        ),
        "diario/America_Sul": pagina_indice(
            "diario/America_Sul",
            [("focos_diario_20261209.csv", "2026-12-09 05:04", "133K")],
        ),
        "anual/AMS_sat_ref": pagina_indice(
            "anual/AMS_sat_ref",
            [("focos_ams_ref_2003.zip", "2023-08-09 15:39", "12M")],
        ),
    }
    for pasta, corpo in paginas.items():
        fonte.servir(f"/focos/csv/{pasta}/", corpo, quando, tipo=html)
