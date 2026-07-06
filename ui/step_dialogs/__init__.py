"""Boîtes de dialogue de paramétrage des transformations.

Convention : chaque dialogue reçoit la liste des colonnes disponibles
(et leurs dtypes si la saisie doit être typée), plus les colonnes
pré-sélectionnées dans la grille ; il expose ``make_step()`` qui
construit la dataclass `Step` correspondante après acceptation.
Aucune logique de transformation ici — uniquement de la collecte de
paramètres.
"""

from .add_column_dialog import AddColumnDialog
from .group_by_dialog import GroupByDialog
from .nulls_dialog import HandleNullsDialog
from .simple_dialogs import (
    DropColumnsDialog,
    FilterRowsDialog,
    RenameColumnDialog,
    ReplaceValuesDialog,
    SortRowsDialog,
)

__all__ = [
    "AddColumnDialog",
    "DropColumnsDialog",
    "FilterRowsDialog",
    "GroupByDialog",
    "HandleNullsDialog",
    "RenameColumnDialog",
    "ReplaceValuesDialog",
    "SortRowsDialog",
]
