"""Layout do bruto do inpe-fetcher.

``<saída>/<grupo>/<grupo>_<período>@AAAAMMDD.<ext>``, onde o período é o mês
(``2026-12``), o dia (``2026-12-09``) ou o ano (``2000``). O carimbo ``@AAAAMMDD``
é o ``Last-Modified`` da fonte. A fonte regrava arquivos já publicados: a coleta só
guarda uma versão nova quando o conteúdo mudou (ver :mod:`inpe_fetcher.regeneracao`).
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any

from quantilica.core.storage import (
    BaseDataRepository,
    build_stamped_filename,
    format_partition_token,
)

__all__ = ["DataRepository"]


class DataRepository(BaseDataRepository):
    """Gerencia o armazenamento local dos brutos do INPE."""

    def __init__(self, root: Path | str) -> None:
        super().__init__(root)

    def path_for_entry(
        self,
        entry: dict[str, Any],
        *,
        last_modified: dt.date | None = None,
    ) -> Path:
        """Caminho local de uma entrada do catálogo."""
        group = entry.get("group", "default")
        ext = entry.get("ext", "csv")
        base_id = entry.get("base_id", entry.get("id", "dataset"))
        filename = build_stamped_filename(
            base_id,
            format_partition_token(entry),
            ext=ext,
            timestamp=last_modified,
        )
        return self.storage.path_for(f"{group}/{filename}")
