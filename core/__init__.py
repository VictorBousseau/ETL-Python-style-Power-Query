"""Couche modèle de PyQuery : étapes, pipeline et backends.

Ce package ne dépend PAS de Qt. Les classes d'étapes (`core.steps`) ne
dépendent pas non plus de pandas : l'exécution et la génération de code
sont déléguées à un `Backend` (pandas aujourd'hui, Polars demain).
"""

from .backend import (
    Backend,
    ColumnProfile,
    DatasetOverview,
    DatetimeStats,
    NumericStats,
    TablePreview,
)
from .condition import Condition
from .exceptions import StepError
from .pipeline import Pipeline
from .project import Project, ProjectError
from .step import STEP_REGISTRY, Step, register_step, step_from_dict

__all__ = [
    "Backend",
    "ColumnProfile",
    "Condition",
    "DatasetOverview",
    "DatetimeStats",
    "NumericStats",
    "Project",
    "ProjectError",
    "Pipeline",
    "Step",
    "StepError",
    "TablePreview",
    "STEP_REGISTRY",
    "register_step",
    "step_from_dict",
]
