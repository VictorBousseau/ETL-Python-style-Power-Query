"""Classe de base `Step` et registre de sérialisation.

Une étape est purement **déclarative** : elle porte ses paramètres, un
nom lisible et un identifiant de type (`kind`), rien d'autre. Elle ne
sait ni s'exécuter ni écrire du code — ces deux responsabilités sont
déléguées au `Backend` courant, qui dispatche sur `kind`. C'est ce qui
permet de brancher un backend Polars sans toucher ni aux étapes ni à
l'UI.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class Step(ABC):
    """Transformation unitaire du pipeline (une ligne du panneau « Étapes »).

    Contrat d'une sous-classe :

    - définir ``kind`` : identifiant stable du type d'étape, utilisé pour
      le dispatch dans les backends et la sérialisation ;
    - implémenter :meth:`label` : nom lisible affiché dans l'UI ;
    - implémenter :meth:`params` : dict JSON-sérialisable suffisant pour
      reconstruire l'étape (``cls(**params)``).

    Les sous-classes sont des ``@dataclass`` : les paramètres sont les
    champs, ce qui donne gratuitement ``__init__``, ``__eq__`` et la
    reconstruction depuis :func:`step_from_dict`.
    """

    #: Identifiant stable du type d'étape (dispatch backend + sérialisation).
    kind: str = ""

    @abstractmethod
    def label(self) -> str:
        """Nom lisible affiché dans le panneau « Étapes appliquées »."""

    @abstractmethod
    def params(self) -> dict[str, Any]:
        """Paramètres JSON-sérialisables de l'étape."""

    def to_dict(self) -> dict[str, Any]:
        """Forme sérialisée : ``{"kind": ..., "params": {...}}``."""
        return {"kind": self.kind, "params": self.params()}

    def __repr__(self) -> str:
        return f"{type(self).__name__}({self.params()!r})"


#: Registre global ``kind -> classe`` alimenté par :func:`register_step`.
STEP_REGISTRY: dict[str, type[Step]] = {}


def register_step(cls: type[Step]) -> type[Step]:
    """Décorateur de classe : enregistre une étape pour la désérialisation."""
    if not cls.kind:
        raise ValueError(f"{cls.__name__} doit définir un attribut de classe `kind`")
    if cls.kind in STEP_REGISTRY:
        raise ValueError(f"kind dupliqué : {cls.kind!r}")
    STEP_REGISTRY[cls.kind] = cls
    return cls


def step_from_dict(data: dict[str, Any]) -> Step:
    """Reconstruit une étape depuis sa forme sérialisée (:meth:`Step.to_dict`)."""
    cls = STEP_REGISTRY[data["kind"]]
    return cls(**data["params"])
