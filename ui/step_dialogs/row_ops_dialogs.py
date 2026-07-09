"""Dialogues des opérations de lignes du lot 2 : doublons, N lignes,
remplir vers le bas/haut."""

from __future__ import annotations

from collections.abc import Sequence

from core.steps import DropDuplicatesStep, HandleNullsStep, KeepRowsStep

from ..qt import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QRadioButton,
    QSpinBox,
    QVBoxLayout,
)
from .widgets import checked_columns, column_checklist


def _buttons(dialog: QDialog, on_accept) -> QDialogButtonBox:
    box = QDialogButtonBox(
        QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
    )
    box.accepted.connect(on_accept)
    box.rejected.connect(dialog.reject)
    return box


class DropDuplicatesDialog(QDialog):
    """Doublons sur toutes les colonnes ou un sous-ensemble coché."""

    def __init__(self, columns: list[str], preselected: Sequence[str] = (),
                 step: DropDuplicatesStep | None = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Supprimer les doublons")
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(
            "Colonnes comparées (aucune cochée = ligne entière) :"
        ))
        preset = step.columns if step is not None else preselected
        self._checklist = column_checklist(columns, preset)
        layout.addWidget(self._checklist)
        self._keep = QComboBox()
        self._keep.addItem("Garder la première occurrence", userData="first")
        self._keep.addItem("Garder la dernière occurrence", userData="last")
        if step is not None:
            self._keep.setCurrentIndex(self._keep.findData(step.keep))
        layout.addWidget(self._keep)
        layout.addWidget(_buttons(self, self.accept))

    def make_step(self) -> DropDuplicatesStep:
        return DropDuplicatesStep(
            columns=checked_columns(self._checklist),
            keep=self._keep.currentData(),
        )


class KeepRowsDialog(QDialog):
    """Conserver / supprimer les N premières ou dernières lignes."""

    _MODE_LABELS = (
        ("keep_first", "Conserver les N premières lignes"),
        ("keep_last", "Conserver les N dernières lignes"),
        ("drop_first", "Supprimer les N premières lignes"),
        ("drop_last", "Supprimer les N dernières lignes"),
    )

    def __init__(self, columns: list[str], preselected: Sequence[str] = (),
                 step: KeepRowsStep | None = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Conserver / supprimer des lignes")
        form = QFormLayout(self)
        self._mode = QComboBox()
        for mode, label in self._MODE_LABELS:
            self._mode.addItem(label, userData=mode)
        self._n = QSpinBox()
        self._n.setRange(1, 100_000_000)
        if step is not None:
            self._mode.setCurrentIndex(self._mode.findData(step.mode))
            self._n.setValue(step.n)
        form.addRow("Action :", self._mode)
        form.addRow("N :", self._n)
        form.addRow(_buttons(self, self.accept))

    def make_step(self) -> KeepRowsStep:
        return KeepRowsStep(mode=self._mode.currentData(), n=self._n.value())


class FillDirectionDialog(QDialog):
    """Remplir vers le bas / vers le haut (cellules fusionnées d'Excel).

    PAS de nouvelle Step : construit un ``HandleNullsStep`` en mode
    ``ffill``/``bfill`` (applier et coder déjà testés depuis la v1).
    Distinct de « Gérer les nulls » dans le menu car l'intention diffère :
    ici on PROPAGE la valeur voisine (exports Excel à cellules
    fusionnées), là-bas on remplit par une valeur/statistique. L'édition
    d'une telle étape rouvre le dialogue « Gérer les nulls », plus
    général.
    """

    def __init__(self, columns: list[str], preselected: Sequence[str] = (),
                 step: HandleNullsStep | None = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Remplir vers le bas / vers le haut")
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Colonnes à remplir (au moins une) :"))
        preset = step.columns if step is not None else preselected
        self._checklist = column_checklist(columns, preset)
        layout.addWidget(self._checklist)
        self._down = QRadioButton("Vers le bas (propage la valeur précédente)")
        self._up = QRadioButton("Vers le haut (propage la valeur suivante)")
        (self._up if step is not None and step.mode == "bfill"
         else self._down).setChecked(True)
        layout.addWidget(self._down)
        layout.addWidget(self._up)
        layout.addWidget(_buttons(self, self._validate_and_accept))
        self._step: HandleNullsStep | None = None

    def make_step(self) -> HandleNullsStep:
        assert self._step is not None
        return self._step

    def _validate_and_accept(self) -> None:
        try:
            self._step = HandleNullsStep(
                mode="ffill" if self._down.isChecked() else "bfill",
                columns=checked_columns(self._checklist),
            )
        except ValueError as exc:
            QMessageBox.warning(self, "Paramètres invalides", str(exc))
            return
        self.accept()
