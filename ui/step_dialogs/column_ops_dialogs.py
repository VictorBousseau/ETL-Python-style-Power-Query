"""Dialogues des opérations de colonnes du lot 2 : fractionner, fusionner,
extraire, dupliquer, index, réordonner."""

from __future__ import annotations

from collections.abc import Sequence

from core.steps import (
    AddIndexColumnStep,
    DuplicateColumnStep,
    ExtractTextStep,
    MergeColumnsStep,
    ReorderColumnsStep,
    SplitColumnStep,
)

from ..qt import (
    QComboBox,
    QCheckBox,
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
    QRadioButton,
    QSpinBox,
    Qt,
    QVBoxLayout,
)


def _buttons(dialog: QDialog, on_accept) -> QDialogButtonBox:
    box = QDialogButtonBox(
        QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
    )
    box.accepted.connect(on_accept)
    box.rejected.connect(dialog.reject)
    return box


class SplitColumnDialog(QDialog):
    """Fractionner : délimiteur (N colonnes fixé) ou position (2 colonnes)."""

    def __init__(self, columns: list[str], preselected: Sequence[str] = (),
                 step: SplitColumnStep | None = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Fractionner une colonne")
        form = QFormLayout(self)

        self._column = QComboBox()
        self._column.addItems(columns)
        if preselected:
            self._column.setCurrentText(preselected[0])

        self._mode_delim = QRadioButton("Par délimiteur")
        self._mode_delim.setChecked(True)
        self._mode_pos = QRadioButton("À une position")
        mode_row = QHBoxLayout()
        mode_row.addWidget(self._mode_delim)
        mode_row.addWidget(self._mode_pos)
        self._mode_delim.toggled.connect(self._toggle_mode)

        self._delimiter = QLineEdit("-")
        self._parts = QSpinBox()
        self._parts.setRange(2, 50)
        self._position = QSpinBox()
        self._position.setRange(1, 10000)

        form.addRow("Colonne :", self._column)
        form.addRow(mode_row)
        form.addRow("Délimiteur :", self._delimiter)
        form.addRow("Nombre de colonnes :", self._parts)
        form.addRow("Position (nb de caractères) :", self._position)
        note = QLabel("Nombre de colonnes FIXE : parties manquantes → NA, "
                      "surplus non découpé dans la dernière colonne.")
        note.setObjectName("hint")
        note.setWordWrap(True)
        form.addRow(note)
        form.addRow(_buttons(self, self._validate_and_accept))
        self._step: SplitColumnStep | None = None

        if step is not None:
            self._column.setCurrentText(step.column)
            (self._mode_delim if step.mode == "delimiter" else self._mode_pos).setChecked(True)
            if step.delimiter is not None:
                self._delimiter.setText(step.delimiter)
            self._parts.setValue(step.parts)
            if step.position is not None:
                self._position.setValue(step.position)
        self._toggle_mode()

    def make_step(self) -> SplitColumnStep:
        assert self._step is not None
        return self._step

    def _toggle_mode(self) -> None:
        delim = self._mode_delim.isChecked()
        self._delimiter.setEnabled(delim)
        self._parts.setEnabled(delim)
        self._position.setEnabled(not delim)

    def _validate_and_accept(self) -> None:
        try:
            if self._mode_delim.isChecked():
                self._step = SplitColumnStep(
                    column=self._column.currentText(), mode="delimiter",
                    delimiter=self._delimiter.text(), parts=self._parts.value(),
                )
            else:
                self._step = SplitColumnStep(
                    column=self._column.currentText(), mode="position",
                    position=self._position.value(),
                )
        except ValueError as exc:
            QMessageBox.warning(self, "Paramètres invalides", str(exc))
            return
        self.accept()


class MergeColumnsDialog(QDialog):
    """Fusionner des colonnes, dans l'ordre d'ajout, avec séparateur."""

    def __init__(self, columns: list[str], preselected: Sequence[str] = (),
                 step: MergeColumnsStep | None = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Fusionner des colonnes")
        self.setMinimumWidth(380)
        layout = QVBoxLayout(self)

        row = QHBoxLayout()
        self._column = QComboBox()
        self._column.addItems(columns)
        add_button = QPushButton("Ajouter")
        add_button.clicked.connect(
            lambda: self._append_column(self._column.currentText())
        )
        row.addWidget(self._column, 1)
        row.addWidget(add_button)
        layout.addWidget(QLabel("Colonnes à fusionner (dans l'ordre d'ajout) :"))
        layout.addLayout(row)

        self._selected = QListWidget()
        self._selected.setMaximumHeight(110)
        layout.addWidget(self._selected)
        remove_button = QPushButton("Retirer la colonne sélectionnée")
        remove_button.clicked.connect(self._remove_column)
        layout.addWidget(remove_button)

        form = QFormLayout()
        self._separator = QLineEdit(" ")
        self._new_name = QLineEdit()
        self._keep = QCheckBox("Conserver les colonnes d'origine")
        form.addRow("Séparateur :", self._separator)
        form.addRow("Nom de la colonne fusionnée :", self._new_name)
        form.addRow(self._keep)
        layout.addLayout(form)
        note = QLabel("Les NA se propagent (ligne NA → résultat NA).")
        note.setObjectName("hint")
        layout.addWidget(note)
        layout.addWidget(_buttons(self, self._validate_and_accept))
        self._step: MergeColumnsStep | None = None

        if step is not None:
            for col in step.columns:
                self._append_column(col)
            self._separator.setText(step.separator)
            self._new_name.setText(step.new_column)
            self._keep.setChecked(step.keep_originals)
        else:
            for col in preselected:
                self._append_column(col)

    def make_step(self) -> MergeColumnsStep:
        assert self._step is not None
        return self._step

    def _columns_list(self) -> list[str]:
        return [self._selected.item(i).text() for i in range(self._selected.count())]

    def _append_column(self, col: str) -> None:
        if col not in self._columns_list():
            self._selected.addItem(QListWidgetItem(col))

    def _remove_column(self) -> None:
        for item in self._selected.selectedItems():
            self._selected.takeItem(self._selected.row(item))

    def _validate_and_accept(self) -> None:
        try:
            self._step = MergeColumnsStep(
                columns=self._columns_list(),
                new_column=self._new_name.text().strip(),
                separator=self._separator.text(),
                keep_originals=self._keep.isChecked(),
            )
        except ValueError as exc:
            QMessageBox.warning(self, "Paramètres invalides", str(exc))
            return
        self.accept()


class ExtractTextDialog(QDialog):
    """Extraction texte : longueur, N premiers/derniers, avant/après délim."""

    _MODE_LABELS = (
        ("length", "Longueur du texte"),
        ("first", "N premiers caractères"),
        ("last", "N derniers caractères"),
        ("before", "Texte avant le délimiteur"),
        ("after", "Texte après le délimiteur"),
    )

    def __init__(self, columns: list[str], preselected: Sequence[str] = (),
                 step: ExtractTextStep | None = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Extraire du texte")
        form = QFormLayout(self)

        self._column = QComboBox()
        self._column.addItems(columns)
        if preselected:
            self._column.setCurrentText(preselected[0])
        self._mode = QComboBox()
        for mode, label in self._MODE_LABELS:
            self._mode.addItem(label, userData=mode)
        self._mode.currentIndexChanged.connect(self._toggle_fields)
        self._n = QSpinBox()
        self._n.setRange(1, 10000)
        self._delimiter = QLineEdit("-")
        self._new_name = QLineEdit()
        self._new_name.setPlaceholderText("(vide = remplacer la colonne)")

        form.addRow("Colonne :", self._column)
        form.addRow("Extraction :", self._mode)
        form.addRow("N :", self._n)
        form.addRow("Délimiteur :", self._delimiter)
        form.addRow("Nouvelle colonne :", self._new_name)
        form.addRow(_buttons(self, self._validate_and_accept))
        self._step: ExtractTextStep | None = None

        if step is not None:
            self._column.setCurrentText(step.column)
            self._mode.setCurrentIndex(self._mode.findData(step.mode))
            if step.n is not None:
                self._n.setValue(step.n)
            if step.delimiter is not None:
                self._delimiter.setText(step.delimiter)
            self._new_name.setText(step.new_column or "")
        self._toggle_fields()

    def make_step(self) -> ExtractTextStep:
        assert self._step is not None
        return self._step

    def _toggle_fields(self) -> None:
        mode = self._mode.currentData()
        self._n.setEnabled(mode in ("first", "last"))
        self._delimiter.setEnabled(mode in ("before", "after"))

    def _validate_and_accept(self) -> None:
        mode = self._mode.currentData()
        try:
            self._step = ExtractTextStep(
                column=self._column.currentText(),
                mode=mode,
                n=self._n.value() if mode in ("first", "last") else None,
                delimiter=self._delimiter.text() if mode in ("before", "after") else None,
                new_column=self._new_name.text().strip() or None,
            )
        except ValueError as exc:
            QMessageBox.warning(self, "Paramètres invalides", str(exc))
            return
        self.accept()


class DuplicateColumnDialog(QDialog):
    """Dupliquer une colonne sous un nouveau nom."""

    def __init__(self, columns: list[str], preselected: Sequence[str] = (),
                 step: DuplicateColumnStep | None = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Dupliquer une colonne")
        self._columns = list(columns)
        form = QFormLayout(self)
        self._column = QComboBox()
        self._column.addItems(columns)
        if step is not None:
            self._column.setCurrentText(step.column)
        elif preselected:
            self._column.setCurrentText(preselected[0])
        self._new_name = QLineEdit(
            step.new_column if step is not None
            else f"{self._column.currentText()} (copie)"
        )
        form.addRow("Colonne :", self._column)
        form.addRow("Nom de la copie :", self._new_name)
        form.addRow(_buttons(self, self._validate_and_accept))
        self._step: DuplicateColumnStep | None = None

    def make_step(self) -> DuplicateColumnStep:
        assert self._step is not None
        return self._step

    def _validate_and_accept(self) -> None:
        try:
            new = self._new_name.text().strip()
            if new in self._columns:
                raise ValueError(f"la colonne « {new} » existe déjà")
            self._step = DuplicateColumnStep(
                column=self._column.currentText(), new_column=new
            )
        except ValueError as exc:
            QMessageBox.warning(self, "Paramètres invalides", str(exc))
            return
        self.accept()


class AddIndexColumnDialog(QDialog):
    """Colonne d'index 1..N ou 0..N-1."""

    def __init__(self, columns: list[str], preselected: Sequence[str] = (),
                 step: AddIndexColumnStep | None = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Ajouter une colonne d'index")
        self._columns = list(columns)
        form = QFormLayout(self)
        self._new_name = QLineEdit(step.new_column if step is not None else "Index")
        self._start_1 = QRadioButton("Départ à 1")
        self._start_0 = QRadioButton("Départ à 0")
        (self._start_0 if step is not None and step.start == 0
         else self._start_1).setChecked(True)
        row = QHBoxLayout()
        row.addWidget(self._start_1)
        row.addWidget(self._start_0)
        form.addRow("Nom de la colonne :", self._new_name)
        form.addRow(row)
        form.addRow(_buttons(self, self._validate_and_accept))
        self._step: AddIndexColumnStep | None = None

    def make_step(self) -> AddIndexColumnStep:
        assert self._step is not None
        return self._step

    def _validate_and_accept(self) -> None:
        try:
            new = self._new_name.text().strip()
            if new in self._columns:
                raise ValueError(f"la colonne « {new} » existe déjà")
            self._step = AddIndexColumnStep(
                new_column=new, start=1 if self._start_1.isChecked() else 0
            )
        except ValueError as exc:
            QMessageBox.warning(self, "Paramètres invalides", str(exc))
            return
        self.accept()


class ReorderColumnsDialog(QDialog):
    """Réordonner les colonnes (Monter/Descendre, cohérent avec le panneau)."""

    def __init__(self, columns: list[str], preselected: Sequence[str] = (),
                 step: ReorderColumnsStep | None = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Réordonner les colonnes")
        self.setMinimumWidth(320)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Ordre des colonnes :"))
        self._list = QListWidget()
        initial = (
            step.order
            if step is not None and set(step.order) == set(columns)
            else list(columns)
        )
        for name in initial:
            self._list.addItem(QListWidgetItem(name))
        layout.addWidget(self._list)
        row = QHBoxLayout()
        up = QPushButton("▲ Monter")
        up.clicked.connect(lambda: self._move(-1))
        down = QPushButton("▼ Descendre")
        down.clicked.connect(lambda: self._move(+1))
        row.addWidget(up)
        row.addWidget(down)
        layout.addLayout(row)
        layout.addWidget(_buttons(self, self.accept))

    def make_step(self) -> ReorderColumnsStep:
        return ReorderColumnsStep(
            order=[self._list.item(i).text() for i in range(self._list.count())]
        )

    def _move(self, offset: int) -> None:
        row = self._list.currentRow()
        target = row + offset
        if row < 0 or not (0 <= target < self._list.count()):
            return
        item = self._list.takeItem(row)
        self._list.insertItem(target, item)
        self._list.setCurrentRow(target)
