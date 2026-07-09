"""Dialogues des transformations « simples » : changement de type,
suppression, renommage, tri, filtre, remplacement de valeurs.

Même convention partout : ``__init__(columns, [dtypes,] preselected,
step=None)``, validation bloquante à l'OK, ``make_step()`` après
acceptation. ``step`` (édition d'une étape existante) pré-remplit tous
les champs depuis ses paramètres et prime sur ``preselected``.
"""

from __future__ import annotations

from collections.abc import Sequence

from core.steps import (
    ChangeTypeStep,
    DropColumnsStep,
    FilterRowsStep,
    RenameColumnStep,
    ReplaceValuesStep,
    SortRowsStep,
)

from ..qt import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    Qt,
    QVBoxLayout,
)
from .widgets import checked_columns, coerce_for_dtype, column_checklist


def _buttons(dialog: QDialog, on_accept) -> QDialogButtonBox:
    box = QDialogButtonBox(
        QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
    )
    box.accepted.connect(on_accept)
    box.rejected.connect(dialog.reject)
    return box


class ChangeTypeDialog(QDialog):
    """Colonne + type logique cible.

    Le paramètre ``nullable`` (non exposé dans l'UI) est préservé lors
    de l'édition d'une étape existante.
    """

    def __init__(
        self,
        columns: list[str],
        preselected: Sequence[str] = (),
        step: ChangeTypeStep | None = None,
        parent=None,
    ):
        super().__init__(parent)
        self.setWindowTitle("Changer le type")
        self._nullable = step.nullable if step is not None else True
        form = QFormLayout(self)
        self._column = QComboBox()
        self._column.addItems(columns)
        if step is not None:
            self._column.setCurrentText(step.column)
        elif preselected:
            self._column.setCurrentText(preselected[0])
        self._dtype = QComboBox()
        self._dtype.addItems(ChangeTypeStep.DTYPES)
        if step is not None:
            self._dtype.setCurrentText(step.dtype)
        form.addRow("Colonne :", self._column)
        form.addRow("Nouveau type :", self._dtype)
        buttons = _buttons(self, self.accept)  # combos : toujours valides
        form.addRow(buttons)

    def make_step(self) -> ChangeTypeStep:
        return ChangeTypeStep(
            column=self._column.currentText(),
            dtype=self._dtype.currentText(),
            nullable=self._nullable,
        )


class DropColumnsDialog(QDialog):
    """Cocher les colonnes à supprimer (pré-cochées depuis la grille)."""

    def __init__(
        self,
        columns: list[str],
        preselected: Sequence[str] = (),
        step: DropColumnsStep | None = None,
        parent=None,
    ):
        super().__init__(parent)
        self.setWindowTitle("Supprimer des colonnes")
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Colonnes à supprimer :"))
        preset = step.columns if step is not None else preselected
        self._checklist = column_checklist(columns, preset)
        layout.addWidget(self._checklist)
        layout.addWidget(_buttons(self, self._validate_and_accept))

    def make_step(self) -> DropColumnsStep:
        return DropColumnsStep(columns=checked_columns(self._checklist))

    def _validate_and_accept(self) -> None:
        if not checked_columns(self._checklist):
            QMessageBox.warning(self, "Sélection vide",
                                "Cochez au moins une colonne à supprimer.")
            return
        self.accept()


class RenameColumnDialog(QDialog):
    """Colonne à renommer (pré-remplie) + nouveau nom."""

    def __init__(
        self,
        columns: list[str],
        preselected: Sequence[str] = (),
        step: RenameColumnStep | None = None,
        parent=None,
    ):
        super().__init__(parent)
        self.setWindowTitle("Renommer une colonne")
        self._columns = list(columns)
        form = QFormLayout(self)
        self._old = QComboBox()
        self._old.addItems(columns)
        if step is not None:
            self._old.setCurrentText(step.old)
        elif preselected:
            self._old.setCurrentText(preselected[0])
        self._new = QLineEdit()
        if step is not None:
            self._new.setText(step.new)
        form.addRow("Colonne :", self._old)
        form.addRow("Nouveau nom :", self._new)
        form.addRow(_buttons(self, self._validate_and_accept))

    def make_step(self) -> RenameColumnStep:
        return RenameColumnStep(old=self._old.currentText(), new=self._new.text().strip())

    def _validate_and_accept(self) -> None:
        new = self._new.text().strip()
        if not new:
            QMessageBox.warning(self, "Nom manquant", "Saisissez le nouveau nom.")
            return
        if new != self._old.currentText() and new in self._columns:
            QMessageBox.warning(self, "Nom déjà utilisé",
                                f"La colonne « {new} » existe déjà.")
            return
        self.accept()


class SortRowsDialog(QDialog):
    """Clés de tri ordonnées (colonne + sens), pré-remplies depuis la grille."""

    def __init__(
        self,
        columns: list[str],
        preselected: Sequence[str] = (),
        step: SortRowsStep | None = None,
        parent=None,
    ):
        super().__init__(parent)
        self.setWindowTitle("Trier les lignes")
        self.setMinimumWidth(360)
        layout = QVBoxLayout(self)

        row = QHBoxLayout()
        self._column = QComboBox()
        self._column.addItems(columns)
        self._order = QComboBox()
        self._order.addItems(["Croissant", "Décroissant"])
        add_button = QPushButton("Ajouter")
        add_button.clicked.connect(self._add_key)
        row.addWidget(self._column, 2)
        row.addWidget(self._order, 1)
        row.addWidget(add_button)
        layout.addLayout(row)

        self._keys = QListWidget()
        self._keys.setMaximumHeight(110)
        layout.addWidget(self._keys)
        remove_button = QPushButton("Retirer la clé sélectionnée")
        remove_button.clicked.connect(self._remove_key)
        layout.addWidget(remove_button)
        layout.addWidget(_buttons(self, self._validate_and_accept))

        if step is not None:  # édition : reprendre les clés existantes
            for col, asc in zip(step.by, step.ascending):
                self._append_key(col, asc)
        else:
            for name in preselected:  # sélection grille = clés croissantes
                self._append_key(name, True)

    def make_step(self) -> SortRowsStep:
        entries = [
            self._keys.item(i).data(Qt.ItemDataRole.UserRole)
            for i in range(self._keys.count())
        ]
        return SortRowsStep(
            by=[col for col, _ in entries],
            ascending=[asc for _, asc in entries],
        )

    def _add_key(self) -> None:
        self._append_key(
            self._column.currentText(), self._order.currentText() == "Croissant"
        )

    def _append_key(self, col: str, asc: bool) -> None:
        existing = [
            self._keys.item(i).data(Qt.ItemDataRole.UserRole)[0]
            for i in range(self._keys.count())
        ]
        if col in existing:
            return
        item = QListWidgetItem(f"{col} {'↑' if asc else '↓'}")
        item.setData(Qt.ItemDataRole.UserRole, [col, asc])
        self._keys.addItem(item)

    def _remove_key(self) -> None:
        for item in self._keys.selectedItems():
            self._keys.takeItem(self._keys.row(item))

    def _validate_and_accept(self) -> None:
        if self._keys.count() == 0:
            QMessageBox.warning(self, "Tri vide", "Ajoutez au moins une clé de tri.")
            return
        self.accept()


class FilterRowsDialog(QDialog):
    """Condition « colonne / opérateur / valeur », valeur typée par dtype."""

    def __init__(
        self,
        columns: list[str],
        dtypes: list[str],
        preselected: Sequence[str] = (),
        step: FilterRowsStep | None = None,
        parent=None,
    ):
        super().__init__(parent)
        self.setWindowTitle("Filtrer les lignes")
        self._dtypes = dict(zip(columns, dtypes))
        form = QFormLayout(self)

        self._column = QComboBox()
        self._column.addItems(columns)
        if preselected:
            self._column.setCurrentText(preselected[0])
        self._op = QComboBox()
        for op in FilterRowsStep.OPS:
            self._op.addItem(FilterRowsStep.OP_LABELS[op], userData=op)
        self._op.currentIndexChanged.connect(self._toggle_value_field)
        self._value = QLineEdit()

        form.addRow("Colonne :", self._column)
        form.addRow("Condition :", self._op)
        form.addRow("Valeur :", self._value)
        form.addRow(_buttons(self, self._validate_and_accept))
        self._step: FilterRowsStep | None = None

        if step is not None:  # édition
            self._column.setCurrentText(step.column)
            self._op.setCurrentIndex(self._op.findData(step.op))
            self._value.setText("" if step.value is None else str(step.value))
            self._toggle_value_field()

    def make_step(self) -> FilterRowsStep:
        assert self._step is not None
        return self._step

    def _toggle_value_field(self) -> None:
        self._value.setEnabled(self._op.currentData() not in FilterRowsStep.NO_VALUE_OPS)

    def _validate_and_accept(self) -> None:
        column = self._column.currentText()
        op = self._op.currentData()
        try:
            if op in FilterRowsStep.NO_VALUE_OPS:
                value = None
            elif op in ("contains", "not_contains", "startswith", "endswith"):
                value = self._value.text()  # opérateurs texte : saisie brute
            else:
                value = coerce_for_dtype(self._value.text(), self._dtypes[column])
            self._step = FilterRowsStep(column=column, op=op, value=value)
        except ValueError as exc:
            QMessageBox.warning(self, "Condition invalide", str(exc))
            return
        self.accept()


class ReplaceValuesDialog(QDialog):
    """Remplacement valeur entière → valeur, typées selon le dtype."""

    def __init__(
        self,
        columns: list[str],
        dtypes: list[str],
        preselected: Sequence[str] = (),
        step: ReplaceValuesStep | None = None,
        parent=None,
    ):
        super().__init__(parent)
        self.setWindowTitle("Remplacer des valeurs")
        self._dtypes = dict(zip(columns, dtypes))
        form = QFormLayout(self)

        self._column = QComboBox()
        self._column.addItems(columns)
        if step is not None:
            self._column.setCurrentText(step.column)
        elif preselected:
            self._column.setCurrentText(preselected[0])
        self._old = QLineEdit()
        self._new = QLineEdit()
        if step is not None:
            self._old.setText(str(step.old_value))
            self._new.setText(str(step.new_value))
        form.addRow("Colonne :", self._column)
        form.addRow("Valeur à remplacer :", self._old)
        form.addRow("Nouvelle valeur :", self._new)
        note = QLabel("Correspondance sur la valeur entière de la cellule.")
        note.setObjectName("hint")  # stylé par ui/theme.py (QLabel#hint)
        form.addRow(note)
        form.addRow(_buttons(self, self._validate_and_accept))
        self._step: ReplaceValuesStep | None = None

    def make_step(self) -> ReplaceValuesStep:
        assert self._step is not None
        return self._step

    def _validate_and_accept(self) -> None:
        column = self._column.currentText()
        dtype = self._dtypes[column]
        try:
            self._step = ReplaceValuesStep(
                column=column,
                old_value=coerce_for_dtype(self._old.text(), dtype),
                new_value=coerce_for_dtype(self._new.text(), dtype),
            )
        except ValueError as exc:
            QMessageBox.warning(self, "Valeur invalide", str(exc))
            return
        self.accept()
