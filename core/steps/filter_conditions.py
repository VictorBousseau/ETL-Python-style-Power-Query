"""Étape : filtrer les lignes sur PLUSIEURS conditions combinées (ET/OU).

Généralisation du filtre v1 (``FilterRowsStep``, conservé pour la
rétrocompatibilité des ``.json`` existants — voir la note ci-dessous).
Chaque condition est une :class:`~core.condition.Condition` de la brique
partagée : whitelist d'opérateurs fermée, valeur scalaire, jamais de
code. Le combinateur est GLOBAL (toutes en ET, ou toutes en OU) — pas de
mélange imbriqué : un arbre ET/OU serait un mini-langage, exactement la
surface qu'on refuse (même plafond que « pas d'imbrication » sur
AddColumnStep).

RÉTROCOMPATIBILITÉ : l'ancien kind ``filter_rows`` reste enregistré et
fonctionnel (son applier délègue à la même brique) — les pipelines
sauvegardés se rechargent à l'identique. L'UI ne crée plus que des
``filter_conditions`` ; éditer un ancien filtre le convertit en filtre
multi-conditions équivalent à la sauvegarde du dialogue.

SÉCURITÉ : ``__post_init__`` reconstruit chaque condition du tableau via
``Condition.from_dict`` (validation STRICTE, récursive) — une condition
malveillante imbriquée dans un ``.json`` (opérateur hors whitelist,
valeur non scalaire, clé inattendue) fait échouer la construction, donc
le chargement du fichier ENTIER, sans rien exécuter.

Sémantique NA : celle de la brique (documentée dans ``core/condition.py``),
plus la logique de Kleene de pandas pour la combinaison — un masque NA
est traité comme Faux par l'indexation (la ligne est exclue), comme dans
le filtre v1. L'index est réinitialisé après filtrage.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, ClassVar

from ..condition import Condition
from ..step import Step, register_step


@register_step
@dataclass
class FilterConditionsStep(Step):
    """Ne garde que les lignes vérifiant les conditions (toutes / au moins une)."""

    conditions: list
    combine: str = "and"

    kind = "filter_conditions"

    COMBINES: ClassVar[tuple[str, ...]] = ("and", "or")
    COMBINE_LABELS: ClassVar[dict[str, str]] = {"and": "ET", "or": "OU"}

    def __post_init__(self) -> None:
        if not isinstance(self.conditions, list) or not self.conditions:
            raise ValueError("filtre : au moins une condition requise")
        # Validation RÉCURSIVE : chaque entrée passe par la brique
        # partagée (Condition.from_dict strict) — c'est ici que se joue
        # la sécurité d'un .json contenant des conditions.
        self.conditions = [
            cond if isinstance(cond, Condition) else Condition.from_dict(cond)
            for cond in self.conditions
        ]
        if self.combine not in self.COMBINES:
            raise ValueError(f"combinateur de filtre inconnu : {self.combine!r}")

    def label(self) -> str:
        if len(self.conditions) == 1:
            return f"Filtré : {self.conditions[0].label()}"
        return (
            f"Filtré : {len(self.conditions)} conditions "
            f"({self.COMBINE_LABELS[self.combine]})"
        )

    def params(self) -> dict[str, Any]:
        return {
            "conditions": [cond.to_dict() for cond in self.conditions],
            "combine": self.combine,
        }
