"""Étape : jointure de la source courante avec une autre source du projet.

L'étape de convergence du graphe multi-sources (acté au lot 1) : une
étape ORDINAIRE de la liste linéaire, qui référence la source de droite
par son NOM (``right_source``) — on peut continuer à transformer après
elle. C'est le backend qui reçoit le DataFrame de droite via le
resolver du :class:`~core.project.Project`.

COLONNES-CLÉS (choix documenté, uniforme) : une seule colonne-clé par
paire, portant le nom de GAUCHE, que les noms soient homonymes ou non —
implémenté par renommage des clés de droite avant un merge ``on=``.
pandas coalesce alors naturellement les valeurs sur ``right``/``full``
(les lignes sans correspondance à gauche reçoivent la clé de droite).
Limite : si la source de droite possède déjà une colonne portant le nom
d'une clé de GAUCHE (hors clé), le renommage créerait un doublon —
refusé à l'exécution avec un message clair.

ANTI-JOINTURES : ``left_anti`` = lignes de gauche sans correspondance,
colonnes de GAUCHE uniquement (comportement Power Query), via merge sur
les clés DÉDUPLIQUÉES de droite + ``indicator=True`` — pas de
multiplication de lignes par les doublons de droite. ``right_anti`` en
miroir (colonnes de droite, clés renommées aux noms de gauche).

COLLISIONS hors clés : suffixes EXPLICITES portés par le step
(``suffixes``), pré-remplis par le dialogue d'après les noms des
sources (``_commandes``/``_clients``) — jamais les ``_x``/``_y``
cryptiques de pandas.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, ClassVar

from ..step import Step, register_step


@register_step
@dataclass
class MergeSourcesStep(Step):
    """Joint la table courante (gauche) avec une source nommée (droite)."""

    right_source: str
    how: str
    left_on: list
    right_on: list
    suffixes: list | None = None

    kind = "merge"

    HOWS: ClassVar[tuple[str, ...]] = (
        "inner", "left", "right", "full", "left_anti", "right_anti",
    )
    HOW_LABELS: ClassVar[dict[str, str]] = {
        "inner": "interne (correspondances)",
        "left": "gauche",
        "right": "droite",
        "full": "externe complète",
        "left_anti": "anti gauche (sans correspondance)",
        "right_anti": "anti droite (sans correspondance)",
    }

    def __post_init__(self) -> None:
        if not isinstance(self.right_source, str) or not self.right_source:
            raise ValueError("jointure : nom de la source de droite manquant")
        if self.how not in self.HOWS:
            raise ValueError(f"type de jointure inconnu : {self.how!r}")
        for keys, side in ((self.left_on, "gauche"), (self.right_on, "droite")):
            if (
                not isinstance(keys, list)
                or not keys
                or not all(isinstance(k, str) and k for k in keys)
            ):
                raise ValueError(
                    f"jointure : clés de {side} invalides "
                    "(liste non vide de noms de colonnes attendue)"
                )
        if len(self.left_on) != len(self.right_on):
            raise ValueError(
                "jointure : autant de clés à gauche qu'à droite requises"
            )
        if self.suffixes is None:
            self.suffixes = ["_gauche", "_droite"]
        if (
            not isinstance(self.suffixes, list)
            or len(self.suffixes) != 2
            or not all(isinstance(s, str) and s for s in self.suffixes)
            or self.suffixes[0] == self.suffixes[1]
        ):
            raise ValueError(
                "jointure : suffixes invalides (deux textes distincts attendus)"
            )

    def label(self) -> str:
        pairs = ", ".join(
            left if left == right else f"{left} = {right}"
            for left, right in zip(self.left_on, self.right_on)
        )
        return (
            f"Jointure {self.HOW_LABELS[self.how].split(' (')[0]} "
            f"avec « {self.right_source} » ({pairs})"
        )

    def params(self) -> dict[str, Any]:
        return {
            "right_source": self.right_source,
            "how": self.how,
            "left_on": self.left_on,
            "right_on": self.right_on,
            "suffixes": self.suffixes,
        }
