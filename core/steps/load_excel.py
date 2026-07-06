"""Étape source : import d'un fichier Excel."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..step import Step, register_step


@register_step
@dataclass
class LoadExcelStep(Step):
    """Lit un fichier Excel — toujours la première étape du pipeline.

    En tant qu'étape source, elle ignore la table d'entrée (``None``).
    Équivalent pandas : ``pd.read_excel(path, sheet_name=sheet)``.
    """

    path: str
    sheet: str | int = 0

    kind = "load_excel"

    def label(self) -> str:
        text = f"Source : {Path(self.path).name}"
        if isinstance(self.sheet, str):
            text += f" (feuille « {self.sheet} »)"
        return text

    def params(self) -> dict[str, Any]:
        return {"path": self.path, "sheet": self.sheet}
