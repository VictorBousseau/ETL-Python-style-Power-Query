"""Toutes les transformations disponibles (une classe par transformation).

Importer ce package suffit à enregistrer chaque étape dans
``core.step.STEP_REGISTRY`` (via le décorateur ``@register_step``).
"""

from .add_column import AddColumnStep
from .add_index_column import AddIndexColumnStep
from .append_source import AppendSourceStep
from .change_type import ChangeTypeStep
from .conditional_column import ConditionalColumnStep
from .drop_columns import DropColumnsStep
from .drop_duplicates import DropDuplicatesStep
from .duplicate_column import DuplicateColumnStep
from .extract_text import ExtractTextStep
from .filter_conditions import FilterConditionsStep
from .filter_rows import FilterRowsStep
from .group_by import GroupByStep
from .handle_nulls import HandleNullsStep
from .keep_rows import KeepRowsStep
from .load_csv import LoadCsvStep
from .load_excel import LoadExcelStep
from .load_parquet import LoadParquetStep
from .merge_columns import MergeColumnsStep
from .merge_sources import MergeSourcesStep
from .numeric_transform import NumericTransformStep
from .rename_column import RenameColumnStep
from .reorder_columns import ReorderColumnsStep
from .replace_values import ReplaceValuesStep
from .sort_rows import SortRowsStep
from .split_column import SplitColumnStep
from .text_transform import TextTransformStep

__all__ = [
    "AddColumnStep",
    "AddIndexColumnStep",
    "AppendSourceStep",
    "ChangeTypeStep",
    "ConditionalColumnStep",
    "DropColumnsStep",
    "DropDuplicatesStep",
    "DuplicateColumnStep",
    "ExtractTextStep",
    "FilterConditionsStep",
    "FilterRowsStep",
    "GroupByStep",
    "HandleNullsStep",
    "KeepRowsStep",
    "LoadCsvStep",
    "LoadExcelStep",
    "LoadParquetStep",
    "MergeColumnsStep",
    "MergeSourcesStep",
    "NumericTransformStep",
    "RenameColumnStep",
    "ReorderColumnsStep",
    "ReplaceValuesStep",
    "SortRowsStep",
    "SplitColumnStep",
    "TextTransformStep",
]
