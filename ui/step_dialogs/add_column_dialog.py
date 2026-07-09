"""Dialogue de paramétrage d'un `AddColumnStep` (builder guidé, sans eval)."""

from __future__ import annotations

from collections.abc import Sequence

from core.steps import AddColumnStep

from ..qt import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QRadioButton,
    QWidget,
)
from .widgets import coerce_for_dtype


#: Libellés d'opérateurs affichés dans la combo.
_OP_LABELS = {
    "+": "+  (addition)",
    "-": "−  (soustraction)",
    "*": "×  (multiplication)",
    "/": "÷  (division)",
    "//": "//  (division entière)",
    "%": "%  (modulo)",
    "**": "**  (puissance)",
    "concat": "concat  (concaténer en texte)",
}


class AddColumnDialog(QDialog):
    """``nouvelle = colonne <op> (colonne | constante)``.

    Pas d'expressions imbriquées : ``(A+B)*C`` = deux étapes, comme
    Power Query.
    """

    def __init__(
        self,
        columns: list[str],
        dtypes: list[str],
        preselected: Sequence[str] = (),
        step: AddColumnStep | None = None,
        parent=None,
    ):
        super().__init__(parent)
        self.setWindowTitle("Créer une colonne")
        self._columns = list(columns)
        self._dtypes = dict(zip(columns, dtypes))
        self._editing = step  # en édition, le nom courant reste autorisé
        form = QFormLayout(self)

        self._name = QLineEdit()
        self._left = QComboBox()
        self._left.addItems(columns)
        if preselected:
            self._left.setCurrentText(preselected[0])
        self._op = QComboBox()
        for op in AddColumnStep.OPS:
            self._op.addItem(_OP_LABELS[op], userData=op)

        # Opérande droit : colonne OU constante.
        right_widget = QWidget()
        right_layout = QHBoxLayout(right_widget)
        right_layout.setContentsMargins(0, 0, 0, 0)
        self._right_is_column = QRadioButton("Colonne")
        self._right_is_column.setChecked(True)
        self._right_is_constant = QRadioButton("Constante")
        self._right_column = QComboBox()
        self._right_column.addItems(columns)
        if len(preselected) > 1:
            self._right_column.setCurrentText(preselected[1])
        self._right_value = QLineEdit()
        self._right_value.setEnabled(False)
        self._right_is_column.toggled.connect(self._toggle_right)
        right_layout.addWidget(self._right_is_column)
        right_layout.addWidget(self._right_column, 1)
        right_layout.addWidget(self._right_is_constant)
        right_layout.addWidget(self._right_value, 1)

        form.addRow("Nom de la nouvelle colonne :", self._name)
        form.addRow("Opérande gauche :", self._left)
        form.addRow("Opérateur :", self._op)
        form.addRow("Opérande droit :", right_widget)
        note = QLabel("Pour une formule imbriquée comme (A+B)×C : deux étapes.")
        note.setObjectName("hint")  # stylé par ui/theme.py (QLabel#hint)
        form.addRow(note)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._validate_and_accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)
        self._step: AddColumnStep | None = None

        if step is not None:  # édition
            self._name.setText(step.new_column)
            self._left.setCurrentText(step.left)
            self._op.setCurrentIndex(self._op.findData(step.op))
            if step.right_column is not None:
                self._right_is_column.setChecked(True)
                self._right_column.setCurrentText(step.right_column)
            else:
                self._right_is_constant.setChecked(True)
                self._right_value.setText(str(step.right_value))

    def make_step(self) -> AddColumnStep:
        assert self._step is not None
        return self._step

    def _toggle_right(self) -> None:
        use_column = self._right_is_column.isChecked()
        self._right_column.setEnabled(use_column)
        self._right_value.setEnabled(not use_column)

    def _validate_and_accept(self) -> None:
        name = self._name.text().strip()
        op = self._op.currentData()
        try:
            if not name:
                raise ValueError("saisissez le nom de la nouvelle colonne")
            if name in self._columns and not (
                self._editing is not None and name == self._editing.new_column
            ):
                raise ValueError(f"la colonne « {name} » existe déjà")
            right_column = right_value = None
            if self._right_is_column.isChecked():
                right_column = self._right_column.currentText()
            elif op == "concat":
                right_value = self._right_value.text()  # texte brut
            else:
                # Constante numérique, typée selon l'opérande gauche.
                right_value = coerce_for_dtype(
                    self._right_value.text(), self._dtypes[self._left.currentText()]
                )
            self._step = AddColumnStep(
                new_column=name,
                left=self._left.currentText(),
                op=op,
                right_column=right_column,
                right_value=right_value,
            )
        except ValueError as exc:
            QMessageBox.warning(self, "Paramètres invalides", str(exc))
            return
        self.accept()
