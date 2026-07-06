"""Interface `Backend` : exécution des étapes et génération de code.

C'est LE point d'extension Polars. Un backend sait, pour chaque `kind`
d'étape connu :

- l'appliquer à une table (:meth:`Backend.apply_step`) ;
- produire le code source équivalent (:meth:`Backend.code_for`).

Le type concret de « table » (``pandas.DataFrame`` aujourd'hui,
``polars.DataFrame`` demain) est opaque pour le `Pipeline` et pour
l'UI : la grille Qt ne consomme que des :class:`TablePreview`.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

from .step import Step


@dataclass
class TablePreview:
    """Aperçu plat d'une table, indépendant du moteur de données.

    Seul format que l'UI consomme : le ``QAbstractTableModel`` de la
    grille n'importe jamais pandas.
    """

    columns: list[str]
    dtypes: list[str]          # même longueur que `columns`
    rows: list[tuple]          # au plus `max_rows` lignes, valeurs Python
    total_rows: int            # nombre réel de lignes de la table complète


class Backend(ABC):
    """Moteur d'exécution des étapes et de génération de code.

    Pour ajouter un moteur Polars : implémenter cette interface
    (``PolarsBackend``) en couvrant les mêmes ``kind`` d'étapes.
    Ni ``core.pipeline``, ni ``core.steps``, ni ``ui/`` ne changent.
    """

    #: Nom lisible du backend (« pandas », « polars »…).
    name: str = ""

    @abstractmethod
    def apply_step(self, step: Step, data: Any) -> Any:
        """Applique `step` à `data` et retourne la nouvelle table.

        `data` vaut ``None`` pour une étape source (import Excel).
        Ne doit JAMAIS muter `data` : le pipeline met en cache les
        résultats intermédiaires.
        """

    @abstractmethod
    def code_for(self, step: Step, var: str = "df") -> str:
        """Ligne(s) de code équivalente(s) à `step`, réassignant `var`."""

    @abstractmethod
    def imports(self) -> list[str]:
        """Lignes d'import à placer en tête du script généré."""

    @abstractmethod
    def preview(self, data: Any, max_rows: int = 1000) -> TablePreview:
        """Extrait un aperçu plat (limité à `max_rows`) consommable par l'UI."""

    @abstractmethod
    def sheet_names(self, path: str) -> list[str]:
        """Feuilles d'un fichier Excel (pour la boîte de dialogue d'import)."""
