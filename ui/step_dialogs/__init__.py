"""Boîtes de dialogue de paramétrage des transformations.

Convention : chaque dialogue reçoit la liste des colonnes disponibles
(et leurs dtypes si la saisie doit être typée), plus les colonnes
pré-sélectionnées dans la grille ; il expose ``make_step()`` qui
construit la dataclass `Step` correspondante après acceptation.
``step=`` (édition) pré-remplit tous les champs et prime sur la
sélection. Aucune logique de transformation ici — uniquement de la
collecte de paramètres.
"""

from .add_column_dialog import AddColumnDialog
from .column_ops_dialogs import (
    AddIndexColumnDialog,
    DuplicateColumnDialog,
    ExtractTextDialog,
    MergeColumnsDialog,
    ReorderColumnsDialog,
    SplitColumnDialog,
)
from .condition_dialogs import ConditionalColumnDialog, FilterConditionsDialog
from .group_by_dialog import GroupByDialog
from .merge_dialog import AppendSourceDialog, MergeSourcesDialog
from .nulls_dialog import HandleNullsDialog
from .row_ops_dialogs import (
    DropDuplicatesDialog,
    FillDirectionDialog,
    KeepRowsDialog,
)
from .simple_dialogs import (
    ChangeTypeDialog,
    DropColumnsDialog,
    FilterRowsDialog,
    RenameColumnDialog,
    ReplaceValuesDialog,
    SortRowsDialog,
)
from .text_numeric_dialogs import NumericTransformDialog, TextTransformDialog

__all__ = [
    "AddColumnDialog",
    "AppendSourceDialog",
    "AddIndexColumnDialog",
    "ChangeTypeDialog",
    "ConditionalColumnDialog",
    "DropColumnsDialog",
    "DropDuplicatesDialog",
    "DuplicateColumnDialog",
    "ExtractTextDialog",
    "FillDirectionDialog",
    "FilterConditionsDialog",
    "FilterRowsDialog",
    "GroupByDialog",
    "HandleNullsDialog",
    "KeepRowsDialog",
    "MergeColumnsDialog",
    "MergeSourcesDialog",
    "NumericTransformDialog",
    "RenameColumnDialog",
    "ReorderColumnsDialog",
    "ReplaceValuesDialog",
    "SortRowsDialog",
    "SplitColumnDialog",
    "TextTransformDialog",
]
