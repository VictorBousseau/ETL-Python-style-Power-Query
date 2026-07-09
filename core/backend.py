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


# ---------------------------------------------------------------------------
# Exploration (lecture seule) : structures pures rendues à l'UI.
#
# Comme TablePreview, ces dataclasses ne contiennent AUCUN type pandas —
# l'UI d'exploration ne voit jamais un DataFrame. Aucune de ces
# structures ni des méthodes qui les produisent ne modifie les données
# ni ne génère de code : l'exploration informe, elle n'agit pas.
# ---------------------------------------------------------------------------
@dataclass
class NumericStats:
    """Statistiques d'une colonne numérique (valeurs Python natives)."""

    min: float
    max: float
    mean: float
    median: float
    std: float
    q1: float
    q3: float


@dataclass
class DatetimeStats:
    """Bornes d'une colonne temporelle (chaînes lisibles, pas de Timestamp)."""

    min: str          # plus ancienne (ISO)
    max: str          # plus récente (ISO)
    span: str         # étendue max - min, lisible


@dataclass
class ColumnProfile:
    """Résumé d'UNE colonne, calculé sur le dataset COMPLET.

    ``kind`` indique quelle section de détail est renseignée :
    ``"numeric"`` → ``numeric`` ; ``"categorical"`` → ``top_values`` ;
    ``"datetime"`` → ``datetime`` ; ``"other"`` → aucune.
    """

    name: str
    dtype: str
    kind: str                       # numeric | categorical | datetime | other
    total: int                      # nombre total de valeurs (lignes)
    missing: int                    # valeurs manquantes (NA)
    missing_pct: float              # % de NA sur le total
    distinct: int                   # valeurs distinctes (hors NA)
    numeric: "NumericStats | None" = None
    #: (valeur, compte, % du total) — valeur = scalaire Python réel, pour
    #: pré-remplir une condition « colonne == valeur » côté UI.
    top_values: "list[tuple] | None" = None
    datetime: "DatetimeStats | None" = None


@dataclass
class DatasetOverview:
    """Vue d'ensemble d'une table complète (source active)."""

    total_rows: int
    total_columns: int
    duplicate_rows: int             # lignes entièrement identiques (doublons)
    total_cells: int
    missing_cells: int
    memory_bytes: int


class Backend(ABC):
    """Moteur d'exécution des étapes et de génération de code.

    Pour ajouter un moteur Polars : implémenter cette interface
    (``PolarsBackend``) en couvrant les mêmes ``kind`` d'étapes.
    Ni ``core.pipeline``, ni ``core.steps``, ni ``ui/`` ne changent.
    """

    #: Nom lisible du backend (« pandas », « polars »…).
    name: str = ""

    @abstractmethod
    def apply_step(self, step: Step, data: Any, resolve=None) -> Any:
        """Applique `step` à `data` et retourne la nouvelle table.

        `data` vaut ``None`` pour une étape source (import Excel).
        Ne doit JAMAIS muter `data` : le pipeline met en cache les
        résultats intermédiaires.

        ``resolve`` (``Callable[[str], table] | None``) : résolveur de
        source fourni par le projet multi-sources — seules les étapes
        combinantes (jointure, append) le consomment, pour obtenir la
        table de leur source de droite. ``None`` en usage mono-source.
        """

    @abstractmethod
    def code_for(self, step: Step, var: str = "df") -> str:
        """Ligne(s) de code équivalente(s) à `step`, réassignant `var`."""

    @abstractmethod
    def imports(self, steps: list[Step] | None = None) -> list[str]:
        """Lignes d'import à placer en tête du script généré.

        ``steps`` permet au backend de n'émettre que les imports
        réellement nécessaires (ex. numpy si une colonne conditionnelle
        est présente) — le script généré reste autonome et minimal.
        """

    @abstractmethod
    def preview(self, data: Any, max_rows: int = 1000) -> TablePreview:
        """Extrait un aperçu plat (limité à `max_rows`) consommable par l'UI."""

    # ------------------------------------------------------------------
    # Exploration (lecture seule) — ne modifie rien, ne génère pas de code.
    # ------------------------------------------------------------------
    @abstractmethod
    def column_profile(self, data: Any, column: str, top: int = 10) -> "ColumnProfile":
        """Résumé statistique d'une colonne, sur la table COMPLÈTE.

        Fonction de LECTURE pure : ne modifie pas `data`, n'ajoute pas
        d'étape, ne génère pas de code. ``top`` = nombre de valeurs les
        plus fréquentes retournées pour une colonne catégorielle.
        """

    @abstractmethod
    def dataset_overview(self, data: Any) -> "DatasetOverview":
        """Vue d'ensemble de la table complète (lignes, doublons, NA…).

        Fonction de LECTURE pure (voir :meth:`column_profile`).
        """

    @abstractmethod
    def duplicated_rows(self, data: Any) -> Any:
        """Sous-table des lignes en double (toutes occurrences, ``keep=False``).

        Retourne une table du même type opaque que le backend manipule —
        l'UI la repasse à :meth:`preview` pour l'afficher SANS créer
        d'étape (filtre d'exploration temporaire, réversible).
        """

    @abstractmethod
    def sheet_names(self, path: str) -> list[str]:
        """Feuilles d'un fichier Excel (pour la boîte de dialogue d'import)."""

    @abstractmethod
    def write_excel(self, data: Any, path: str) -> None:
        """Exporte la table COMPLÈTE (pas l'aperçu) en ``.xlsx``."""

    @abstractmethod
    def write_csv(self, data: Any, path: str, sep: str = ";", decimal: str = ",") -> None:
        """Exporte la table complète en ``.csv`` UTF-8 avec BOM (utf-8-sig).

        Défauts pensés pour Excel FR : séparateur ``;`` et virgule
        décimale. Passer ``sep=","``/``decimal="."`` pour un CSV standard.
        """
