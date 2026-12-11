"""Constantes e tabela das famílias de arquivos de focos do INPE.

O Programa Queimadas do INPE publica os focos de queimadas e incêndios em CSV,
num servidor de transferência com listagem de diretório (autoindex do Apache):

``https://dataserver-coids.inpe.br/queimadas/queimadas/focos/csv/<intervalo>/<área>/``

* ``mensal/Brasil``: um arquivo por mês desde 2023-01 (ZIP até 2023-12, CSV
  depois); o do mês em curso é regravado todo dia;
* ``diario/Brasil``: um CSV por dia, numa janela de cerca de 30 dias; o do dia
  é regravado várias vezes;
* ``anual/Brasil_todos_sats``: um ZIP por ano, de 1998 a 2025, com todos os
  satélites; anos fechados são regerados pela fonte;
* ``anual/Brasil_sat_ref``: o mesmo, só com o satélite de referência.

Três famílias de esquema aparecem nas pastas do Brasil (as colunas de cada uma
estão em :data:`COLUNAS`). As pastas da América do Sul entram no catálogo sem
baixar; os focos por estado (``anual/EstadosBr_sat_ref``) e a janela de dez
minutos (``10min``) ficam fora do catálogo.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

__all__ = [
    "ANO_FIM_HISTORICO",
    "BASE_URL",
    "COLUNAS",
    "FAMILIAS",
    "HOST",
    "TIPOS",
    "Familia",
    "familia_de",
]

HOST = "dataserver-coids.inpe.br"
BASE_URL = f"https://{HOST}/queimadas/queimadas/focos/csv"

ANO_FIM_HISTORICO = 2022
"""Último ano do ``focos-historico`` no lake. De 2023 em diante o mensal manda:
ele traz o ``id`` de cada foco, que o anual não tem."""

Tipo = Literal["mensal", "diario", "anual"]

COLUNAS: dict[str, tuple[str, ...]] = {
    # Mensal e diário do Brasil: 16 colunas, com id (UUID), municipio_id e frp.
    "focos": (
        "id",
        "lat",
        "lon",
        "data_hora_gmt",
        "satelite",
        "municipio",
        "estado",
        "pais",
        "municipio_id",
        "estado_id",
        "pais_id",
        "numero_dias_sem_chuva",
        "precipitacao",
        "risco_fogo",
        "bioma",
        "frp",
    ),
    # Anual de todos os satélites: 13 colunas, sem id.
    "anual-todos-satelites": (
        "latitude",
        "longitude",
        "data_pas",
        "satelite",
        "pais",
        "estado",
        "municipio",
        "bioma",
        "numero_dias_sem_chuva",
        "precipitacao",
        "risco_fogo",
        "id_area_industrial",
        "frp",
    ),
    # Anual do satélite de referência: 9 colunas.
    "anual-satelite-referencia": (
        "id_bdq",
        "foco_id",
        "lat",
        "lon",
        "data_pas",
        "pais",
        "estado",
        "municipio",
        "bioma",
    ),
}
"""Cabeçalho de cada família de esquema, na ordem em que a fonte o publica."""

TIPOS: dict[str, dict[str, str]] = {
    "focos": {
        "lat": "DOUBLE",
        "lon": "DOUBLE",
        "data_hora_gmt": "TIMESTAMP",
        "numero_dias_sem_chuva": "DOUBLE",
        "precipitacao": "DOUBLE",
        "risco_fogo": "DOUBLE",
        "frp": "DOUBLE",
    },
    "anual-todos-satelites": {
        "latitude": "DOUBLE",
        "longitude": "DOUBLE",
        "data_pas": "TIMESTAMP",
        "numero_dias_sem_chuva": "DOUBLE",
        "precipitacao": "DOUBLE",
        "risco_fogo": "DOUBLE",
        "frp": "DOUBLE",
    },
}
"""Tipo (``DOUBLE`` ou ``TIMESTAMP``, em UTC e sem fuso) das colunas que o lake grava
como número ou instante; as demais colunas de :data:`COLUNAS` ficam texto. O ``-999``
da fonte (valor ausente) é número e fica como veio."""


@dataclass(frozen=True)
class Familia:
    """Uma família de arquivos da fonte (uma pasta e um padrão de nome).

    Attributes:
        dataset_id: Id do grupo no catálogo e da pasta do bruto.
        pasta: Caminho da pasta na fonte, a partir de :data:`BASE_URL`.
        padrao: Expressão do nome do arquivo, com os grupos ``ano``/``mes``/``dia``
            que o nome traz.
        tipo: ``mensal``, ``diario`` ou ``anual``.
        titulo: Nome legível.
        esquema: Chave de :data:`COLUNAS`, ou ``None`` onde o pacote não lê as
            colunas (famílias que só aparecem no catálogo).
        lake: Dataset do lake que o bruto alimenta (``None``: nenhum).
        r1: Entra no ``sync`` e no lake da primeira versão.
    """

    dataset_id: str
    pasta: str
    padrao: re.Pattern[str]
    tipo: Tipo
    titulo: str
    esquema: str | None = None
    lake: str | None = None
    r1: bool = False


def _padrao(texto: str) -> re.Pattern[str]:
    return re.compile(texto)


FAMILIAS: tuple[Familia, ...] = (
    Familia(
        "focos-mensal",
        "mensal/Brasil",
        _padrao(r"^focos_mensal_br_(?P<ano>\d{4})(?P<mes>\d{2})\.(?P<ext>csv|zip)$"),
        "mensal",
        "Focos do mês, Brasil",
        "focos",
        "focos",
        True,
    ),
    Familia(
        "focos-diario",
        "diario/Brasil",
        _padrao(
            r"^focos_diario_br_(?P<ano>\d{4})(?P<mes>\d{2})(?P<dia>\d{2})"
            r"\.(?P<ext>csv)$"
        ),
        "diario",
        "Focos do dia, Brasil",
        "focos",
        "focos",
        True,
    ),
    Familia(
        "focos-historico",
        "anual/Brasil_todos_sats",
        _padrao(r"^focos_br_todos-sats_(?P<ano>\d{4})\.(?P<ext>zip)$"),
        "anual",
        "Focos do ano, Brasil, todos os satélites",
        "anual-todos-satelites",
        "focos-historico",
        True,
    ),
    Familia(
        "focos-anual-ref",
        "anual/Brasil_sat_ref",
        _padrao(r"^focos_br_ref_(?P<ano>\d{4})\.(?P<ext>zip)$"),
        "anual",
        "Focos do ano, Brasil, satélite de referência",
        "anual-satelite-referencia",
    ),
    Familia(
        "focos-ams-mensal",
        "mensal/America_Sul",
        _padrao(r"^focos_mensal_(?P<ano>\d{4})(?P<mes>\d{2})\.(?P<ext>csv|zip)$"),
        "mensal",
        "Focos do mês, América do Sul",
    ),
    Familia(
        "focos-ams-diario",
        "diario/America_Sul",
        _padrao(
            r"^focos_diario_(?P<ano>\d{4})(?P<mes>\d{2})(?P<dia>\d{2})"
            r"\.(?P<ext>csv)$"
        ),
        "diario",
        "Focos do dia, América do Sul",
    ),
    Familia(
        "focos-ams-anual-ref",
        "anual/AMS_sat_ref",
        _padrao(r"^focos_ams_ref_(?P<ano>\d{4})\.(?P<ext>zip)$"),
        "anual",
        "Focos do ano, América do Sul, satélite de referência",
    ),
)


def familia_de(dataset_id: str) -> Familia:
    """A família de um id de grupo (``ValueError`` se não existir)."""
    for familia in FAMILIAS:
        if familia.dataset_id == dataset_id:
            return familia
    raise ValueError(f"Grupo desconhecido: {dataset_id!r}")
