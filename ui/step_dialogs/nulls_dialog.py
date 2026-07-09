"""Dialogue de paramétrage d'un `HandleNullsStep`."""

from __future__ import annotations

from collections.abc import Sequence

from core.steps import HandleNullsStep

from ..qt import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QLabel,
    QLineEdit,
    QMessageBox,
    QVBoxLayout,
)
from .widgets import checked_columns, coerce_for_dtype, column_checklist


class HandleNullsDialog(QDialog):
    """Mode de traitement des NA + colonnes concernées + valeur éventuelle."""

    def __init__(
        self,
        columns: list[str],
        dtypes: list[str],
        preselected: Sequence[str] = (),
        step: HandleNullsStep | None = None,
        parent=None,
    ):
        super().__init__(parent)
        self.setWindowTitle("Gérer les valeurs manquantes (NA)")
        self._dtypes = dict(zip(columns, dtypes))
        layout = QVBoxLayout(self)

        layout.addWidget(QLabel("Traitement :"))
        self._mode = QComboBox()
        for mode in HandleNullsStep.MODES:
            self._mode.addItem(HandleNullsStep.MODE_LABELS[mode].capitalize(), userData=mode)
        self._mode.currentIndexChanged.connect(self._on_mode_changed)
        layout.addWidget(self._mode)

        self._columns_label = QLabel(
            "Colonnes concernées (aucune cochée = toutes, pour la suppression) :"
        )
        layout.addWidget(self._columns_label)
        preset = step.columns if step is not None else preselected
        self._checklist = column_checklist(columns, preset)
        layout.addWidget(self._checklist)

        self._value_label = QLabel("Valeur de remplissage :")
        self._value = QLineEdit()
        layout.addWidget(self._value_label)
        layout.addWidget(self._value)

        if step is not None:  # édition
            self._mode.setCurrentIndex(self._mode.findData(step.mode))
            if step.value is not None:
                self._value.setText(str(step.value))

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._validate_and_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self._step: HandleNullsStep | None = None
        self._on_mode_changed()

    def make_step(self) -> HandleNullsStep:
        assert self._step is not None
        return self._step

    def _on_mode_changed(self) -> None:
        mode = self._mode.currentData()
        is_fill_value = mode == "fill_value"
        self._value_label.setVisible(is_fill_value)
        self._value.setVisible(is_fill_value)
        self._columns_label.setText(
            "Colonnes concernées (aucune cochée = toutes) :"
            if mode == "drop_rows"
            else "Colonnes à remplir (au moins une) :"
        )

    def _validate_and_accept(self) -> None:
        mode = self._mode.currentData()
        columns = checked_columns(self._checklist)
        try:
            value = None
            if mode == "fill_value":
                if not columns:
                    raise ValueError("cochez au moins une colonne à remplir")
                # Typage selon la première colonne cochée (les modes de
                # remplissage mélangeant des dtypes hétérogènes sont rares ;
                # en cas de doute, faire une étape par colonne).
                value = coerce_for_dtype(self._value.text(), self._dtypes[columns[0]])
            self._step = HandleNullsStep(mode=mode, columns=columns, value=value)
        except ValueError as exc:
            QMessageBox.warning(self, "Paramètres invalides", str(exc))
            return
        self.accept()
