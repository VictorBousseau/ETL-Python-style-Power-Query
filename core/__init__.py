"""Couche modèle de PyQuery : étapes, pipeline et backends.

Ce package ne dépend PAS de Qt. Les classes d'étapes (`core.steps`) ne
dépendent pas non plus de pandas : l'exécution et la génération de code
sont déléguées à un `Backend` (pandas aujourd'hui, Polars demain).
"""

from .backend import Backend, TablePreview
from .exceptions import StepError
from .pipeline import Pipeline
from .step import STEP_REGISTRY, Step, register_step, step_from_dict

__all__ = [
    "Backend",
    "Pipeline",
    "Step",
    "StepError",
    "TablePreview",
    "STEP_REGISTRY",
    "register_step",
    "step_from_dict",
]
