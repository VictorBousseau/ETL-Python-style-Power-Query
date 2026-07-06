"""Modèle Qt de la grille d'aperçu.

Un `QAbstractTableModel` en lecture seule branché sur un
:class:`~core.backend.TablePreview` — jamais sur un DataFrame : la
grille reste agnostique du moteur de données (pandas, Polars…).
"""

from __future__ import annotations

from core.backend import TablePreview

from .qt import QAbstractTableModel, QModelIndex, Qt


#: Décimales affichées par défaut pour les colonnes flottantes.
DEFAULT_DECIMALS = 2


class PreviewTableModel(QAbstractTableModel):
    """Expose un `TablePreview` à un `QTableView` (perf : pas de widgets par cellule).

    Le formatage des flottants (`decimals`) est PUREMENT un réglage
    d'affichage, appliqué dans :meth:`data` au moment du rendu : les
    données du `TablePreview` et le code généré par le pipeline ne sont
    jamais affectés (contrat verrouillé par test).
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._preview: TablePreview | None = None
        self._decimals = DEFAULT_DECIMALS
        self._float_columns: set[int] = set()

    # ------------------------------------------------------------------
    # API publique
    # ------------------------------------------------------------------
    def set_preview(self, preview: TablePreview | None) -> None:
        """Remplace les données affichées (reset complet du modèle)."""
        self.beginResetModel()
        self._preview = preview
        # Seules les colonnes flottantes (float64, Float64 nullable…)
        # sont formatées ; Int64, texte, datetime gardent leur rendu.
        self._float_columns = (
            {
                i
                for i, dtype in enumerate(preview.dtypes)
                if dtype.lower().startswith("float")
            }
            if preview is not None
            else set()
        )
        self.endResetModel()

    @property
    def preview(self) -> TablePreview | None:
        return self._preview

    @property
    def decimals(self) -> int:
        return self._decimals

    def set_decimals(self, decimals: int) -> None:
        """Change le nombre de décimales affichées (affichage uniquement)."""
        if decimals == self._decimals:
            return
        self._decimals = decimals
        if self._preview is not None and self._preview.rows:
            self.dataChanged.emit(
                self.index(0, 0),
                self.index(len(self._preview.rows) - 1, len(self._preview.columns) - 1),
                [Qt.ItemDataRole.DisplayRole],
            )

    # ------------------------------------------------------------------
    # Interface QAbstractTableModel
    # ------------------------------------------------------------------
    def rowCount(self, parent=QModelIndex()) -> int:
        if parent.isValid() or self._preview is None:
            return 0
        return len(self._preview.rows)

    def columnCount(self, parent=QModelIndex()) -> int:
        if parent.isValid() or self._preview is None:
            return 0
        return len(self._preview.columns)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or self._preview is None:
            return None
        if role == Qt.ItemDataRole.DisplayRole:
            value = self._preview.rows[index.row()][index.column()]
            if value is None:  # NA normalisé par le backend : cellule vide
                return ""
            if index.column() in self._float_columns:
                return f"{value:.{self._decimals}f}"
            return str(value)
        if role == Qt.ItemDataRole.ToolTipRole:
            # Valeur complète non formatée (utile quand la colonne est
            # plafonnée en largeur et le texte élidé).
            value = self._preview.rows[index.row()][index.column()]
            return "" if value is None else str(value)
        return None

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if self._preview is None:
            return None
        if orientation == Qt.Orientation.Horizontal:
            if role == Qt.ItemDataRole.DisplayRole:
                # Nom de colonne + dtype sur 2 lignes, comme Data Wrangler.
                return f"{self._preview.columns[section]}\n{self._preview.dtypes[section]}"
            if role == Qt.ItemDataRole.ToolTipRole:
                return f"{self._preview.columns[section]} ({self._preview.dtypes[section]})"
        elif role == Qt.ItemDataRole.DisplayRole:
            return str(section + 1)
        return None

    # ------------------------------------------------------------------
    # Aide pour la sélection de colonnes (transformations à venir)
    # ------------------------------------------------------------------
    def column_name(self, section: int) -> str:
        """Nom brut de la colonne `section` (sans le dtype affiché)."""
        assert self._preview is not None
        return self._preview.columns[section]

    def column_dtype(self, section: int) -> str:
        """Dtype de la colonne `section` (pour l'en-tête deux lignes)."""
        assert self._preview is not None
        return self._preview.dtypes[section]
