"""Étape source : import d'un fichier Parquet.

Format binaire typé : ni séparateur ni encodage à choisir — les dtypes
sont embarqués dans le fichier. Nécessite ``pyarrow`` (embarqué dans
l'exécutable).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..step import Step, register_step


@register_step
@dataclass
class LoadParquetStep(Step):
    """Lit un fichier Parquet — étape source (ignore la table d'entrée)."""

    path: str

    kind = "load_parquet"

    def label(self) -> str:
        return f"Source : {Path(self.path).name}"

    def params(self) -> dict[str, Any]:
        return {"path": self.path}
