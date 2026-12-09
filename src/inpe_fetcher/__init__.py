"""Coletor e conversor Lake Hive dos focos de queimadas do INPE (Programa Queimadas)."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("inpe-fetcher")
except PackageNotFoundError:
    __version__ = "0.0.0"

__all__ = ["__version__"]
