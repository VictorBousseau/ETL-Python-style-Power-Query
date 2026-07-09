"""Dialogue de paramétrage d'un `GroupByStep`."""

from __future__ import annotations

from collections.abc import Sequence

from core.steps import GroupByStep

from ..qt import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    Qt,
    QVBoxLayout,
)


class GroupByDialog(QDialog):
    """Choix des colonnes de regroupement (cases à cocher, pré-remplies
    depuis la sélection de la grille) et des agrégations (colonne +
    fonction, plusieurs possibles)."""

    def __init__(
        self,
        columns: list[str],
        preselected: Sequence[str] = (),
        step: GroupByStep | None = None,
        parent=None,
    ):
        super().__init__(parent)
        self.setWindowTitle("Regrouper (group by)")
        self.setMinimumWidth(380)
        preset = set(step.by) if step is not None else set(preselected)

        layout = QVBoxLayout(self)

        # --- Colonnes de regroupement -----------------------------------
        layout.addWidget(QLabel("Regrouper par :"))
        self._by_list = QListWidget()
        self._by_list.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self._by_list.setMaximumHeight(140)
        for name in columns:
            item = QListWidgetItem(name)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(
                Qt.CheckState.Checked if name in preset else Qt.CheckState.Unchecked
            )
            self._by_list.addItem(item)
        layout.addWidget(self._by_list)

        # --- Agrégations --------------------------------------------------
        layout.addWidget(QLabel("Agrégations :"))
        row = QHBoxLayout()
        self._agg_column = QComboBox()
        self._agg_column.addItems(columns)
        # Par défaut : première colonne hors regroupement (celle qu'on
        # veut généralement agréger).
        for i, name in enumerate(columns):
            if name not in preset:
                self._agg_column.setCurrentIndex(i)
                break
        self._agg_func = QComboBox()
        self._agg_func.addItems(GroupByStep.AGG_FUNCS)
        add_button = QPushButton("Ajouter")
        add_button.clicked.connect(self._add_aggregation)
        row.addWidget(self._agg_column, 2)
        row.addWidget(self._agg_func, 1)
        row.addWidget(add_button)
        layout.addLayout(row)

        self._agg_list = QListWidget()
        self._agg_list.setMaximumHeight(110)
        layout.addWidget(self._agg_list)
        remove_button = QPushButton("Retirer l'agrégation sélectionnée")
        remove_button.clicked.connect(self._remove_aggregation)
        layout.addWidget(remove_button)

        # --- OK / Annuler -------------------------------------------------
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._validate_and_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        if step is not None:  # édition : reprendre les agrégations
            for col, func in step.aggregations:
                self._append_aggregation(col, func)

    # ------------------------------------------------------------------
    # API publique
    # ------------------------------------------------------------------
    def make_step(self) -> GroupByStep:
        """Construit l'étape depuis l'état du dialogue (après accept)."""
        return GroupByStep(by=self.checked_by(), aggregations=self._aggregations())

    def checked_by(self) -> list[str]:
        """Colonnes de regroupement cochées, dans l'ordre de la table."""
        return [
            self._by_list.item(i).text()
            for i in range(self._by_list.count())
            if self._by_list.item(i).checkState() == Qt.CheckState.Checked
        ]

    # ------------------------------------------------------------------
    # Interne
    # ------------------------------------------------------------------
    def _aggregations(self) -> list[list[str]]:
        return [
            self._agg_list.item(i).data(Qt.ItemDataRole.UserRole)
            for i in range(self._agg_list.count())
        ]

    def _add_aggregation(self) -> None:
        self._append_aggregation(
            self._agg_column.currentText(), self._agg_func.currentText()
        )

    def _append_aggregation(self, col: str, func: str) -> None:
        if [col, func] in self._aggregations():
            return  # doublon : produirait deux colonnes de sortie identiques
        item = QListWidgetItem(f"{func}({col})  →  {col}_{func}")
        item.setData(Qt.ItemDataRole.UserRole, [col, func])
        self._agg_list.addItem(item)

    def _remove_aggregation(self) -> None:
        for item in self._agg_list.selectedItems():
            self._agg_list.takeItem(self._agg_list.row(item))

    def _validate_and_accept(self) -> None:
        if not self.checked_by():
            QMessageBox.warning(
                self, "Regroupement incomplet",
                "Cochez au moins une colonne de regroupement.",
            )
            return
        if not self._aggregations():
            QMessageBox.warning(
                self, "Regroupement incomplet",
                "Ajoutez au moins une agrégation (colonne + fonction).",
            )
            return
        self.accept()
