"""Étape : regroupement + agrégations (group by)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, ClassVar

from ..step import Step, register_step


@register_step
@dataclass
class GroupByStep(Step):
    """Regroupe par une ou plusieurs colonnes et agrège les autres.

    ``aggregations`` : liste de paires ``[colonne, fonction]`` — une
    paire = une colonne de sortie, nommée ``{colonne}_{fonction}``
    (voir :meth:`output_names`). Les fonctions sont des noms *logiques*
    (:attr:`AGG_FUNCS`), traduits par chaque backend.

    Cette étape change la forme de la table (colonnes ET nombre de
    lignes) : tout l'aval du pipeline est recalculé après elle. Les
    groupes NA sont conservés (comportement Power Query).
    """

    by: list[str]
    aggregations: list[list[str]]

    kind = "group_by"

    #: Fonctions d'agrégation proposées dans l'UI.
    AGG_FUNCS: ClassVar[tuple[str, ...]] = (
        "sum", "mean", "median", "count", "min", "max", "nunique",
    )

    def __post_init__(self) -> None:
        # Normalise (tuples acceptés en entrée, listes en interne pour
        # une sérialisation JSON fidèle).
        self.by = list(self.by)
        self.aggregations = [list(pair) for pair in self.aggregations]
        if not self.by:
            raise ValueError("au moins une colonne de regroupement est requise")
        if not self.aggregations:
            raise ValueError("au moins une agrégation est requise")
        for pair in self.aggregations:
            if len(pair) != 2:
                raise ValueError(
                    f"agrégation invalide : {pair!r} (attendu [colonne, fonction])"
                )
            if pair[1] not in self.AGG_FUNCS:
                raise ValueError(
                    f"fonction d'agrégation inconnue : {pair[1]!r} "
                    f"(attendu : {', '.join(self.AGG_FUNCS)})"
                )

    def output_names(self) -> list[str]:
        """Noms des colonnes agrégées produites : ``{colonne}_{fonction}``."""
        return [f"{col}_{func}" for col, func in self.aggregations]

    def label(self) -> str:
        aggs = ", ".join(f"{func}({col})" for col, func in self.aggregations)
        return f"Regroupement : {', '.join(self.by)} → {aggs}"

    def params(self) -> dict[str, Any]:
        return {"by": self.by, "aggregations": self.aggregations}
