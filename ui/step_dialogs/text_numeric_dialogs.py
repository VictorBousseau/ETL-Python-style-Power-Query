"""Dialogues des transformations texte et numériques (lot 2).

``initial_mode`` permet aux entrées de menu (« Changer la casse… »,
« Arrondir… ») de pré-positionner le mode ; l'utilisateur peut toujours
en changer dans la combo — un seul kind, un seul dialogue par famille.
"""

from __future__ import annotations

from collections.abc import Sequence

from core.steps import NumericTransformStep, TextTransformStep

from ..qt import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLineEdit,
    QMessageBox,
)


def _buttons(dialog: QDialog, on_accept) -> QDialogButtonBox:
    box = QDialogButtonBox(
        QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
    )
    box.accepted.connect(on_accept)
    box.rejected.connect(dialog.reject)
    return box


class TextTransformDialog(QDialog):
    """Casse, trim, préfixe/suffixe sur une colonne texte."""

    _MODE_LABELS = (
        ("upper", "MAJUSCULES"),
        ("lower", "minuscules"),
        ("capitalize", "Première lettre en majuscule"),
        ("trim", "Supprimer les espaces de début/fin"),
        ("prefix", "Ajouter un préfixe"),
        ("suffix", "Ajouter un suffixe"),
    )

    def __init__(self, columns: list[str], preselected: Sequence[str] = (),
                 step: TextTransformStep | None = None,
                 initial_mode: str | None = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Transformer le texte")
        form = QFormLayout(self)
        self._column = QComboBox()
        self._column.addItems(columns)
        if preselected:
            self._column.setCurrentText(preselected[0])
        self._mode = QComboBox()
        for mode, label in self._MODE_LABELS:
            self._mode.addItem(label, userData=mode)
        self._mode.currentIndexChanged.connect(self._toggle_value)
        self._value = QLineEdit()
        form.addRow("Colonne :", self._column)
        form.addRow("Transformation :", self._mode)
        form.addRow("Valeur (préfixe/suffixe) :", self._value)
        form.addRow(_buttons(self, self._validate_and_accept))
        self._step: TextTransformStep | None = None

        if step is not None:
            self._column.setCurrentText(step.column)
            self._mode.setCurrentIndex(self._mode.findData(step.mode))
            if step.value is not None:
                self._value.setText(step.value)
        elif initial_mode is not None:
            self._mode.setCurrentIndex(self._mode.findData(initial_mode))
        self._toggle_value()

    def make_step(self) -> TextTransformStep:
        assert self._step is not None
        return self._step

    def _toggle_value(self) -> None:
        self._value.setEnabled(self._mode.currentData() in ("prefix", "suffix"))

    def _validate_and_accept(self) -> None:
        mode = self._mode.currentData()
        try:
            self._step = TextTransformStep(
                column=self._column.currentText(),
                mode=mode,
                value=self._value.text() if mode in ("prefix", "suffix") else None,
            )
        except ValueError as exc:
            QMessageBox.warning(self, "Paramètres invalides", str(exc))
            return
        self.accept()


class NumericTransformDialog(QDialog):
    """Arrondi, valeur absolue, opération arithmétique avec une constante."""

    _MODE_LABELS = (
        ("round", "Arrondir (N décimales)"),
        ("abs", "Valeur absolue"),
        ("add", "Ajouter (+)"),
        ("sub", "Soustraire (−)"),
        ("mul", "Multiplier (×)"),
        ("div", "Diviser (÷)"),
    )

    def __init__(self, columns: list[str], preselected: Sequence[str] = (),
                 step: NumericTransformStep | None = None,
                 initial_mode: str | None = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Transformation numérique")
        form = QFormLayout(self)
        self._column = QComboBox()
        self._column.addItems(columns)
        if preselected:
            self._column.setCurrentText(preselected[0])
        self._mode = QComboBox()
        for mode, label in self._MODE_LABELS:
            self._mode.addItem(label, userData=mode)
        self._mode.currentIndexChanged.connect(self._toggle_value)
        self._value = QLineEdit()
        form.addRow("Colonne :", self._column)
        form.addRow("Opération :", self._mode)
        form.addRow("Valeur / décimales :", self._value)
        form.addRow(_buttons(self, self._validate_and_accept))
        self._step: NumericTransformStep | None = None

        if step is not None:
            self._column.setCurrentText(step.column)
            self._mode.setCurrentIndex(self._mode.findData(step.mode))
            if step.value is not None:
                self._value.setText(str(step.value))
        elif initial_mode is not None:
            self._mode.setCurrentIndex(self._mode.findData(initial_mode))
        self._toggle_value()

    def make_step(self) -> NumericTransformStep:
        assert self._step is not None
        return self._step

    def _toggle_value(self) -> None:
        self._value.setEnabled(self._mode.currentData() != "abs")

    def _validate_and_accept(self) -> None:
        mode = self._mode.currentData()
        text = self._value.text().strip().replace(",", ".")
        try:
            value = None
            if mode == "round":
                try:
                    value = int(float(text)) if text else None
                except ValueError:
                    raise ValueError(f"« {text} » n'est pas un nombre de décimales")
            elif mode != "abs":
                try:
                    value = int(text)
                except ValueError:
                    try:
                        value = float(text)
                    except ValueError:
                        raise ValueError(f"« {text} » n'est pas un nombre") from None
            self._step = NumericTransformStep(
                column=self._column.currentText(), mode=mode, value=value
            )
        except ValueError as exc:
            QMessageBox.warning(self, "Paramètres invalides", str(exc))
            return
        self.accept()
