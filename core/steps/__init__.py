"""Toutes les transformations disponibles (une classe par transformation).

Importer ce package suffit à enregistrer chaque étape dans
``core.step.STEP_REGISTRY`` (via le décorateur ``@register_step``).
"""

from .add_column import AddColumnStep
from .change_type import ChangeTypeStep
from .drop_columns import DropColumnsStep
from .filter_rows import FilterRowsStep
from .group_by import GroupByStep
from .handle_nulls import HandleNullsStep
from .load_excel import LoadExcelStep
from .rename_column import RenameColumnStep
from .replace_values import ReplaceValuesStep
from .sort_rows import SortRowsStep

__all__ = [
    "AddColumnStep",
    "ChangeTypeStep",
    "DropColumnsStep",
    "FilterRowsStep",
    "GroupByStep",
    "HandleNullsStep",
    "LoadExcelStep",
    "RenameColumnStep",
    "ReplaceValuesStep",
    "SortRowsStep",
]
