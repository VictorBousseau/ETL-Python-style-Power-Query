"""Dialogues du lot 3 : filtre multi-conditions et colonne conditionnelle.

Les deux reposent sur la MÊME rangée d'édition de condition
(:class:`ConditionRow` : colonne / opérateur / valeur typée) — reflet UI
de la brique partagée ``core.condition.Condition``. La valeur est typée
selon le dtype de la colonne (via ``coerce_for_dtype``, comme le filtre
v1) : le core ne reçoit que des données déjà typées, jamais de saisie
brute à interpréter.

Contrat commun aux dialogues : ``__init__(columns, dtypes,
preselected=(), step=None, parent=None)``, validation bloquante à l'OK,
``make_step()`` après acceptation.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from core.condition import Condition
from core.steps import ConditionalColumnStep, FilterConditionsStep, FilterRowsStep

from ..qt import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QVBoxLayout,
    QWidget,
)
from .widgets import coerce_for_dtype

#: Opérateurs texte : saisie brute (pas de coercition par dtype).
_TEXT_OPS = ("contains", "not_contains", "startswith", "endswith")


class ConditionRow(QWidget):
    """Une condition éditable : colonne / opérateur / valeur.

    Rangée réutilisée par le filtre multi-conditions (liste dynamique)
    et par chaque branche de la colonne conditionnelle. ``condition()``
    construit la :class:`Condition` typée ou lève ``ValueError`` avec un
    message affichable.
    """

    def __init__(
        self,
        columns: list[str],
        dtypes: list[str],
        preselect: str | None = None,
        condition: Condition | None = None,
        parent=None,
    ):
        super().__init__(parent)
        self._dtypes = dict(zip(columns, dtypes))
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self._column = QComboBox()
        self._column.addItems(columns)
        self._op = QComboBox()
        for op in Condition.OPS:
            self._op.addItem(Condition.OP_LABELS[op], userData=op)
        self._op.currentIndexChanged.connect(self._sync_value_field)
        self._value = QLineEdit()

        layout.addWidget(self._column, 2)
        layout.addWidget(self._op, 2)
        layout.addWidget(self._value, 2)

        if condition is not None:  # édition
            self._column.setCurrentText(condition.column)
            self._op.setCurrentIndex(self._op.findData(condition.op))
            if condition.op in Condition.LIST_VALUE_OPS:
                self._value.setText(" ; ".join(str(v) for v in condition.value))
            elif condition.value is not None:
                self._value.setText(str(condition.value))
        elif preselect:
            self._column.setCurrentText(preselect)
        self._sync_value_field()

    def add_trailing_widget(self, widget: QWidget) -> None:
        """Ajoute un widget en bout de rangée (ex. bouton −)."""
        self.layout().addWidget(widget)

    def _sync_value_field(self) -> None:
        op = self._op.currentData()
        self._value.setEnabled(op not in Condition.NO_VALUE_OPS)
        self._value.setPlaceholderText(
            "valeurs séparées par ;" if op in Condition.LIST_VALUE_OPS else ""
        )

    def condition(self) -> Condition:
        """Condition typée selon le dtype de la colonne — ou ValueError."""
        column = self._column.currentText()
        op = self._op.currentData()
        dtype = self._dtypes[column]
        if op in Condition.NO_VALUE_OPS:
            value: Any = None
        elif op in Condition.LIST_VALUE_OPS:
            parts = [p.strip() for p in self._value.text().split(";")]
            parts = [p for p in parts if p]
            if not parts:
                raise ValueError(
                    f"« {Condition.OP_LABELS[op]} » : saisissez au moins une "
                    "valeur (séparées par des points-virgules)"
                )
            value = [coerce_for_dtype(p, dtype) for p in parts]
        elif op in _TEXT_OPS:
            value = self._value.text()  # opérateurs texte : saisie brute
        else:
            value = coerce_for_dtype(self._value.text(), dtype)
        return Condition(column=column, op=op, value=value)


class _OutputSelector(QWidget):
    """Issue « alors » / « sinon » : constante (texte/nombre) ou colonne.

    Même dualité fermée qu'``AddColumnStep`` — jamais d'expression. Le
    type de la constante est choisi EXPLICITEMENT (pas d'heuristique) :
    « 10 » peut être le texte "10" ou le nombre 10.
    """

    MODES = ("Texte", "Nombre", "Colonne")

    def __init__(self, columns: list[str], parent=None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self._mode = QComboBox()
        self._mode.addItems(self.MODES)
        self._mode.currentIndexChanged.connect(self._sync)
        self._constant = QLineEdit()
        self._column = QComboBox()
        self._column.addItems(columns)
        layout.addWidget(self._mode, 1)
        layout.addWidget(self._constant, 2)
        layout.addWidget(self._column, 2)
        self._sync()

    def _sync(self) -> None:
        is_column = self._mode.currentText() == "Colonne"
        self._constant.setVisible(not is_column)
        self._column.setVisible(is_column)

    def load(self, value: Any, column: str | None) -> None:
        """Pré-remplissage depuis une étape (value OU column)."""
        if column is not None:
            self._mode.setCurrentText("Colonne")
            self._column.setCurrentText(column)
        elif isinstance(value, str):
            self._mode.setCurrentText("Texte")
            self._constant.setText(value)
        else:
            self._mode.setCurrentText("Nombre")
            self._constant.setText("" if value is None else str(value))

    def payload(self) -> tuple[str, Any]:
        """``("value", constante_typée)`` ou ``("column", nom)`` — ou ValueError."""
        mode = self._mode.currentText()
        if mode == "Colonne":
            return "column", self._column.currentText()
        text = self._constant.text()
        if mode == "Nombre":
            return "value", coerce_for_dtype(text, "float64")  # int/float, virgule FR
        return "value", text


class FilterConditionsDialog(QDialog):
    """Filtre multi-conditions : liste dynamique de rangées + ET/OU global.

    Édite aussi bien un ``FilterConditionsStep`` qu'un ancien
    ``FilterRowsStep`` (converti en une condition — la sauvegarde produit
    alors un filtre multi-conditions équivalent).
    """

    def __init__(
        self,
        columns: list[str],
        dtypes: list[str],
        preselected: Sequence[str] = (),
        step: FilterConditionsStep | FilterRowsStep | None = None,
        parent=None,
    ):
        super().__init__(parent)
        self.setWindowTitle("Filtrer les lignes")
        self.setMinimumWidth(560)
        self._columns = list(columns)
        self._dtypes = list(dtypes)
        self._rows: list[ConditionRow] = []
        self._step: FilterConditionsStep | None = None

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Conserver les lignes qui vérifient :"))

        combine_row = QHBoxLayout()
        self._all = QRadioButton("Toutes les conditions (ET)")
        self._any = QRadioButton("Au moins une condition (OU)")
        self._all.setChecked(True)
        combine_row.addWidget(self._all)
        combine_row.addWidget(self._any)
        combine_row.addStretch()
        layout.addLayout(combine_row)

        self._rows_layout = QVBoxLayout()
        layout.addLayout(self._rows_layout)

        add_button = QPushButton("+ Ajouter une condition")
        add_button.clicked.connect(lambda: self._add_row())
        layout.addWidget(add_button)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._validate_and_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        if step is not None:  # édition (nouveau kind OU filtre v1)
            if isinstance(step, FilterRowsStep):
                conditions = [Condition(step.column, step.op, step.value)]
            else:
                conditions = step.conditions
                if step.combine == "or":
                    self._any.setChecked(True)
            for cond in conditions:
                self._add_row(condition=cond)
        else:
            self._add_row(preselect=preselected[0] if preselected else None)

    # ------------------------------------------------------------------
    def _add_row(self, condition: Condition | None = None,
                 preselect: str | None = None) -> None:
        row = ConditionRow(self._columns, self._dtypes,
                           preselect=preselect, condition=condition)
        remove = QPushButton("−")
        remove.setFixedWidth(28)
        remove.setToolTip("Retirer cette condition")
        remove.clicked.connect(lambda checked=False, r=row: self._remove_row(r))
        row.add_trailing_widget(remove)
        self._rows.append(row)
        self._rows_layout.addWidget(row)
        self._sync_remove_buttons()

    def _remove_row(self, row: ConditionRow) -> None:
        if len(self._rows) <= 1:
            return  # au moins une condition (bouton désactivé de toute façon)
        self._rows.remove(row)
        self._rows_layout.removeWidget(row)
        row.deleteLater()
        self._sync_remove_buttons()
        self.adjustSize()

    def _sync_remove_buttons(self) -> None:
        removable = len(self._rows) > 1
        for row in self._rows:
            button = row.layout().itemAt(row.layout().count() - 1).widget()
            button.setEnabled(removable)

    # ------------------------------------------------------------------
    def make_step(self) -> FilterConditionsStep:
        assert self._step is not None
        return self._step

    def _validate_and_accept(self) -> None:
        conditions = []
        for i, row in enumerate(self._rows):
            try:
                conditions.append(row.condition())
            except ValueError as exc:
                QMessageBox.warning(self, "Condition incomplète",
                                    f"Condition {i + 1} : {exc}")
                return
        self._step = FilterConditionsStep(
            conditions=conditions,
            combine="and" if self._all.isChecked() else "or",
        )
        self.accept()


class ConditionalColumnDialog(QDialog):
    """Colonne conditionnelle : branches « si… alors… » + « sinon » final."""

    def __init__(
        self,
        columns: list[str],
        dtypes: list[str],
        preselected: Sequence[str] = (),
        step: ConditionalColumnStep | None = None,
        parent=None,
    ):
        super().__init__(parent)
        self.setWindowTitle("Ajouter une colonne conditionnelle")
        self.setMinimumWidth(600)
        self._columns = list(columns)
        self._dtypes = list(dtypes)
        self._preselect = preselected[0] if preselected else None
        #: [(ConditionRow, _OutputSelector, widget conteneur de la branche)]
        self._branches: list[tuple[ConditionRow, _OutputSelector, QWidget]] = []
        self._step: ConditionalColumnStep | None = None

        layout = QVBoxLayout(self)
        name_row = QHBoxLayout()
        name_row.addWidget(QLabel("Nouvelle colonne :"))
        self._new_column = QLineEdit()
        name_row.addWidget(self._new_column)
        layout.addLayout(name_row)

        self._branches_layout = QVBoxLayout()
        layout.addLayout(self._branches_layout)

        add_button = QPushButton("+ Ajouter une branche (sinon si…)")
        add_button.clicked.connect(lambda: self._add_branch())
        layout.addWidget(add_button)

        separator = QFrame()
        separator.setFrameShape(QFrame.Shape.HLine)
        layout.addWidget(separator)
        layout.addWidget(QLabel("Sinon :"))
        self._else = _OutputSelector(self._columns)
        layout.addWidget(self._else)

        note = QLabel(
            "Chaque issue est une constante ou une colonne. Si une issue "
            "est du texte, la colonne résultat sera de type texte."
        )
        note.setObjectName("hint")  # stylé par ui/theme.py
        note.setWordWrap(True)
        layout.addWidget(note)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._validate_and_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        if step is not None:  # édition
            self._new_column.setText(step.new_column)
            for branch in step.branches:
                self._add_branch(branch=branch)
            self._else.load(step.else_value, step.else_column)
        else:
            self._add_branch()

    # ------------------------------------------------------------------
    def _add_branch(self, branch: dict | None = None) -> None:
        container = QWidget()
        box = QVBoxLayout(container)
        box.setContentsMargins(0, 4, 0, 4)

        condition = branch["condition"] if branch is not None else None
        row = ConditionRow(self._columns, self._dtypes,
                           preselect=self._preselect, condition=condition)
        header = QHBoxLayout()
        header.addWidget(QLabel(f"Si ({len(self._branches) + 1}) :"))
        header.addStretch()
        remove = QPushButton("−")
        remove.setFixedWidth(28)
        remove.setToolTip("Retirer cette branche")
        remove.clicked.connect(
            lambda checked=False, c=container: self._remove_branch(c)
        )
        header.addWidget(remove)
        box.addLayout(header)
        box.addWidget(row)

        then_row = QHBoxLayout()
        then_row.addWidget(QLabel("alors :"))
        output = _OutputSelector(self._columns)
        if branch is not None:
            output.load(branch.get("value"), branch.get("column"))
        then_row.addWidget(output, 1)
        box.addLayout(then_row)

        self._branches.append((row, output, container))
        self._branches_layout.addWidget(container)
        self._sync_remove_buttons()

    def _remove_branch(self, container: QWidget) -> None:
        if len(self._branches) <= 1:
            return
        self._branches = [b for b in self._branches if b[2] is not container]
        self._branches_layout.removeWidget(container)
        container.deleteLater()
        self._renumber()
        self._sync_remove_buttons()
        self.adjustSize()

    def _renumber(self) -> None:
        for i, (_, _, container) in enumerate(self._branches):
            label = container.findChildren(QLabel)[0]
            label.setText(f"Si ({i + 1}) :")

    def _sync_remove_buttons(self) -> None:
        removable = len(self._branches) > 1
        for _, _, container in self._branches:
            button = container.findChildren(QPushButton)[0]
            button.setEnabled(removable)

    # ------------------------------------------------------------------
    def make_step(self) -> ConditionalColumnStep:
        assert self._step is not None
        return self._step

    def _validate_and_accept(self) -> None:
        name = self._new_column.text().strip()
        if not name:
            QMessageBox.warning(self, "Nom manquant",
                                "Saisissez le nom de la nouvelle colonne.")
            return
        if name in self._columns:
            QMessageBox.warning(self, "Nom déjà utilisé",
                                f"La colonne « {name} » existe déjà.")
            return
        branches = []
        for i, (row, output, _) in enumerate(self._branches):
            try:
                condition = row.condition()
                key, value = output.payload()
            except ValueError as exc:
                QMessageBox.warning(self, "Branche incomplète",
                                    f"Branche {i + 1} : {exc}")
                return
            branches.append({"condition": condition, key: value})
        try:
            else_key, else_value = self._else.payload()
            self._step = ConditionalColumnStep(
                new_column=name,
                branches=branches,
                else_value=else_value if else_key == "value" else None,
                else_column=else_value if else_key == "column" else None,
            )
        except ValueError as exc:
            QMessageBox.warning(self, "« Sinon » incomplet", str(exc))
            return
        self.accept()
