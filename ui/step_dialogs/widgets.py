"""Aides partagées par les dialogues de transformation."""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any

from ..qt import QListWidget, QListWidgetItem, Qt, QAbstractItemView

#: Nombre décimal saisi à la française (« 3,14 »).
_FR_DECIMAL = re.compile(r"^-?\d+,\d+$")


def column_checklist(
    columns: Sequence[str], preselected: Sequence[str] = ()
) -> QListWidget:
    """Liste de colonnes à cases à cocher, pré-cochées depuis la grille."""
    preset = set(preselected)
    widget = QListWidget()
    widget.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
    widget.setMaximumHeight(140)
    for name in columns:
        item = QListWidgetItem(name)
        item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
        item.setCheckState(
            Qt.CheckState.Checked if name in preset else Qt.CheckState.Unchecked
        )
        widget.addItem(item)
    return widget


def checked_columns(widget: QListWidget) -> list[str]:
    """Colonnes cochées d'une `column_checklist`, dans l'ordre d'affichage."""
    return [
        widget.item(i).text()
        for i in range(widget.count())
        if widget.item(i).checkState() == Qt.CheckState.Checked
    ]


def coerce_for_dtype(text: str, dtype: str) -> Any:
    """Type la saisie utilisateur selon le dtype de la colonne cible.

    Colonnes numériques → int/float (virgule française acceptée),
    booléennes → bool, tout le reste (texte, datetime, category) → str
    brut. Lève ValueError avec un message clair si la saisie n'est pas
    convertible — les dialogues l'affichent sans fermer.
    """
    text = text.strip()
    d = dtype.lower()
    if d.startswith(("int", "uint", "float")):
        normalized = text.replace(",", ".") if _FR_DECIMAL.match(text) else text
        try:
            return int(normalized)
        except ValueError:
            try:
                return float(normalized)
            except ValueError:
                raise ValueError(
                    f"« {text} » n'est pas un nombre (colonne de type {dtype})"
                ) from None
    if d.startswith("bool"):
        if text.lower() in ("true", "vrai", "1", "oui"):
            return True
        if text.lower() in ("false", "faux", "0", "non"):
            return False
        raise ValueError(f"« {text} » n'est pas un booléen (vrai/faux)")
    return text
