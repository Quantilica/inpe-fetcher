"""Cliente HTTP do inpe-fetcher: o do SDK, mais a política do servidor de dados.

O servidor de transferência do INPE não publica limite de taxa. O fetcher usa o
ritmo padrão para fonte nova: uma requisição por segundo ao host, no máximo duas
transferências simultâneas (há arquivos de centenas de megabytes) e, se vier um
429 (inclusive com corpo HTML), pausa o host inteiro, usando o ``Retry-After``
quando o servidor o manda e dobrando a pausa a cada 429 seguido quando não manda.
"""

from __future__ import annotations

from quantilica.cli.sdk import default_client
from quantilica.core.http import HostPolicy, HttpClient

from .constants import HOST

__all__ = ["host_policies", "inpe_client"]

INTERVALO = 1.0
"""Segundos entre requisições ao host."""
PAUSA_429 = 30.0
"""Pausa inicial do host depois de um 429 sem ``Retry-After``."""
PAUSA_MAXIMA = 300.0


def host_policies(
    *,
    intervalo: float = INTERVALO,
    pausa_429: float = PAUSA_429,
    pausa_maxima: float = PAUSA_MAXIMA,
    hosts: tuple[str, ...] = (HOST,),
) -> dict[str, HostPolicy]:
    """A política de cada host da fonte (pacing, concorrência e backoff de 429)."""
    politica = HostPolicy(
        min_interval=intervalo,
        max_concurrency=2,
        burst=1,
        backoff_base=pausa_429,
        backoff_max=pausa_maxima,
    )
    return dict.fromkeys(hosts, politica)


def inpe_client() -> HttpClient:
    """O ``default_client()`` do SDK, com a política de host do INPE."""
    client = default_client()
    client.host_policies = host_policies()
    return client
