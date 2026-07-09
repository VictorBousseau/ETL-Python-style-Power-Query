"""Brique condition partagée : « colonne <opérateur> valeur », en donnée pure.

C'est LE mécanisme d'évaluation de condition de PyQuery, utilisé par le
filtre multi-conditions et la colonne conditionnelle (et par le filtre
historique via le backend). Une condition est une dataclass déclarative
— exactement la discipline d'``AddColumnStep`` : l'opérateur appartient
à un ensemble FERMÉ (:data:`Condition.OPS`), la valeur est une donnée
scalaire typée par le dialogue, et c'est le backend qui traduit chaque
opérateur en opération pandas vectorisée.

SÉCURITÉ (contrat central du module) :

- aucun ``eval``/``exec``/``df.query()``/``df.eval()`` : la valeur n'est
  JAMAIS interprétée comme du code, elle est passée telle quelle à une
  comparaison vectorisée (applier) ou émise en littéral Python via
  ``repr()`` (coder) ;
- un opérateur hors whitelist est IMPOSSIBLE à construire
  (``ValueError`` dès ``__init__``) — donc rejeté au chargement d'un
  ``.json`` par la validation stricte de ``core.serialization`` ;
- la valeur est contrainte aux scalaires JSON (texte, nombre, booléen ;
  liste de scalaires pour « est parmi ») : pas d'objet arbitraire ;
- les opérateurs texte sont LITTÉRAUX (``regex=False``) : pas de regex
  utilisateur.

Sémantique des NA (héritée du filtre v1, documentée pour l'UI) :

- opérateurs texte (« contient », « commence par »…) : NA → faux
  (``na=False``) — un NA ne « contient » rien ;
- « ne contient pas » : NA → vrai (un NA ne contient effectivement pas
  la valeur) ;
- comparaisons (==, >, …) et « est parmi » : NA → faux (pandas) ;
- « est null » / « n'est pas null » : test explicite de nullité.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, ClassVar

#: Types de valeur autorisés : les scalaires JSON, rien d'autre.
SCALAR_TYPES = (str, int, float, bool)


@dataclass
class Condition:
    """Une condition élémentaire sur une ligne : ``colonne <op> valeur``.

    Pure donnée : ne sait ni s'évaluer ni écrire du code — les deux
    traductions vivent dans le backend (``_condition_mask`` /
    ``_condition_mask_code``), miroir l'une de l'autre sous le contrat
    ``exec(code) == run()``.
    """

    column: str
    op: str
    value: Any = None

    #: Whitelist fermée des opérateurs (extensible ici UNIQUEMENT).
    OPS: ClassVar[tuple[str, ...]] = (
        "==", "!=", ">", ">=", "<", "<=",
        "contains", "not_contains", "startswith", "endswith",
        "isna", "notna",
        "isin",
    )
    #: Opérateurs sans valeur associée.
    NO_VALUE_OPS: ClassVar[tuple[str, ...]] = ("isna", "notna")
    #: Opérateurs dont la valeur est une liste de scalaires.
    LIST_VALUE_OPS: ClassVar[tuple[str, ...]] = ("isin",)
    #: Libellés français (UI et labels d'étapes).
    OP_LABELS: ClassVar[dict[str, str]] = {
        "==": "égal à", "!=": "différent de",
        ">": "supérieur à", ">=": "supérieur ou égal à",
        "<": "inférieur à", "<=": "inférieur ou égal à",
        "contains": "contient", "not_contains": "ne contient pas",
        "startswith": "commence par", "endswith": "finit par",
        "isna": "est null (NA)", "notna": "n'est pas null (NA)",
        "isin": "est parmi",
    }

    def __post_init__(self) -> None:
        if not isinstance(self.column, str) or not self.column:
            raise ValueError("condition : nom de colonne manquant ou invalide")
        if self.op not in self.OPS:
            raise ValueError(f"opérateur de condition inconnu : {self.op!r}")
        if self.op in self.NO_VALUE_OPS:
            if self.value is not None:
                raise ValueError(
                    f"l'opérateur {self.OP_LABELS[self.op]!r} ne prend pas de valeur"
                )
        elif self.op in self.LIST_VALUE_OPS:
            if (
                not isinstance(self.value, list)
                or not self.value
                or not all(isinstance(v, SCALAR_TYPES) for v in self.value)
            ):
                raise ValueError(
                    "« est parmi » requiert une liste non vide de valeurs simples"
                )
        else:
            if self.value is None:
                raise ValueError(
                    f"l'opérateur {self.OP_LABELS[self.op]!r} requiert une valeur"
                )
            if not isinstance(self.value, SCALAR_TYPES):
                raise ValueError(
                    "valeur de condition invalide (texte, nombre ou booléen attendu)"
                )

    # ------------------------------------------------------------------
    def label(self) -> str:
        """Description lisible : « Montant supérieur à 100 »."""
        if self.op in self.NO_VALUE_OPS:
            return f"{self.column} {self.OP_LABELS[self.op]}"
        if self.op in self.LIST_VALUE_OPS:
            values = ", ".join(repr(v) for v in self.value)
            return f"{self.column} {self.OP_LABELS[self.op]} ({values})"
        return f"{self.column} {self.OP_LABELS[self.op]} {self.value!r}"

    # ------------------------------------------------------------------
    # (Dé)sérialisation — mêmes règles strictes que les étapes.
    # ------------------------------------------------------------------
    def to_dict(self) -> dict[str, Any]:
        return {"column": self.column, "op": self.op, "value": self.value}

    @classmethod
    def from_dict(cls, data: Any) -> "Condition":
        """Reconstruction STRICTE : exactement les clés attendues.

        Lève ``ValueError`` (jamais autre chose) pour que les
        ``__post_init__`` des étapes porteuses restent dans le contrat
        de ``core.serialization`` (ValueError → PipelineFileError).
        """
        if not isinstance(data, dict):
            raise ValueError("condition invalide : objet attendu")
        extra = set(data) - {"column", "op", "value"}
        if extra:
            raise ValueError(
                f"condition : paramètres inattendus ({', '.join(sorted(extra))})"
            )
        return cls(
            column=data.get("column"),
            op=data.get("op"),
            value=data.get("value"),
        )
