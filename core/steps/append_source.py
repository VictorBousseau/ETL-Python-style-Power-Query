"""Étape : empiler une autre source sous la table courante (append).

L'« Ajouter des requêtes » de Power Query : les lignes de la source
référencée viennent S'AJOUTER sous les lignes courantes (``pd.concat``).
Comme la jointure, c'est une étape ORDINAIRE de la liste linéaire qui
référence l'autre source par son nom — toute la mécanique du graphe
(anti-cycle, cache transitif, tri topologique) s'applique telle quelle.

SCHÉMAS NON IDENTIQUES (choix documenté) : UNION des colonnes — une
colonne absente d'un côté est remplie de NA (l'intersection perdrait des
données en silence). Ordre : les colonnes de la table courante d'abord,
puis les colonnes propres à la source empilée.

PROMOTION DE TYPE (comportement pandas, documenté) : une colonne
présente des deux côtés avec des dtypes différents est promue par
``pd.concat`` — ``Int64`` + ``float64`` → ``Float64`` (nullable) ;
une colonne booléenne trouée par l'union → ``object``. Le code généré
passe par le même ``pd.concat`` : l'invariant exec == run tient.

Empiler N sources = chaîner N étapes d'empilement.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ..step import Step, register_step


@register_step
@dataclass
class AppendSourceStep(Step):
    """Ajoute les lignes d'une source nommée sous la table courante."""

    right_source: str

    kind = "append"

    def __post_init__(self) -> None:
        if not isinstance(self.right_source, str) or not self.right_source:
            raise ValueError("empilement : nom de la source à empiler manquant")

    def label(self) -> str:
        return f"Empilé avec « {self.right_source} »"

    def params(self) -> dict[str, Any]:
        return {"right_source": self.right_source}
