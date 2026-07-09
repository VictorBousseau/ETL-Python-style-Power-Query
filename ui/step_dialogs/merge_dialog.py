"""Dialogues de PROJET (lot 4) : jointure et empilement entre sources.

Contrat SPÉCIFIQUE (il leur faut les autres sources, pas seulement les
colonnes de la source active) : ``candidates`` = {nom de source
combinable → ses colonnes finales}. MainWindow construit ce dict en
EXCLUANT la source active et ses descendants (première ligne de défense
anti-cycle) ainsi que les sources en erreur.

Jointure : les suffixes de collision sont calculés d'après les noms des
sources (``_commandes``/``_clients``) à la création ; l'édition préserve
ceux du step tant que la source de droite ne change pas.
"""

from __future__ import annotations

from core.steps import AppendSourceStep, MergeSourcesStep

from ..qt import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class MergeSourcesDialog(QDialog):
    """Source à joindre + type de jointure + paires de clés dynamiques."""

    def __init__(
        self,
        left_columns: list[str],
        candidates: dict[str, list[str]],
        left_name: str = "",
        step: MergeSourcesStep | None = None,
        parent=None,
    ):
        super().__init__(parent)
        self.setWindowTitle("Joindre avec une autre source")
        self.setMinimumWidth(520)
        self._left_columns = list(left_columns)
        self._candidates = {name: list(cols) for name, cols in candidates.items()}
        self._left_name = left_name
        self._initial_step = step
        self._rows: list[QWidget] = []
        self._step: MergeSourcesStep | None = None

        layout = QVBoxLayout(self)

        header = QHBoxLayout()
        header.addWidget(QLabel("Joindre avec :"))
        self._right = QComboBox()
        self._right.addItems(list(self._candidates))
        header.addWidget(self._right, 1)
        header.addWidget(QLabel("Type :"))
        self._how = QComboBox()
        for how in MergeSourcesStep.HOWS:
            self._how.addItem(MergeSourcesStep.HOW_LABELS[how], userData=how)
        header.addWidget(self._how, 1)
        layout.addLayout(header)

        layout.addWidget(QLabel("Clés de jointure (colonne active = colonne jointe) :"))
        self._rows_layout = QVBoxLayout()
        layout.addLayout(self._rows_layout)

        add_button = QPushButton("+ Ajouter une paire de clés")
        add_button.clicked.connect(lambda: self._add_row())
        layout.addWidget(add_button)

        note = QLabel(
            "Une seule colonne-clé est conservée par paire (nom de la colonne "
            "active). Les autres collisions de noms sont suffixées d'après "
            "les sources."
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

        # Repeupler les combos de droite quand la source change.
        self._right.currentTextChanged.connect(self._on_right_changed)

        if step is not None:  # édition
            self._right.setCurrentText(step.right_source)
            self._how.setCurrentIndex(self._how.findData(step.how))
            for left, right in zip(step.left_on, step.right_on):
                self._add_row(left, right)
        else:
            for name in self._homonym_columns():
                self._add_row(name, name)
            if not self._rows:
                self._add_row()

    # ------------------------------------------------------------------
    def _right_columns(self) -> list[str]:
        return self._candidates.get(self._right.currentText(), [])

    def _homonym_columns(self) -> list[str]:
        """Colonnes présentes des deux côtés (pré-remplissage des clés)."""
        right = set(self._right_columns())
        return [c for c in self._left_columns if c in right]

    def _on_right_changed(self) -> None:
        """Nouvelle source de droite : repeuple les clés de droite."""
        while self._rows:
            self._remove_row(self._rows[0], force=True)
        for name in self._homonym_columns():
            self._add_row(name, name)
        if not self._rows:
            self._add_row()

    def _add_row(self, left: str | None = None, right: str | None = None) -> None:
        row = QWidget()
        box = QHBoxLayout(row)
        box.setContentsMargins(0, 0, 0, 0)
        left_combo = QComboBox()
        left_combo.addItems(self._left_columns)
        if left is not None:
            left_combo.setCurrentText(left)
        right_combo = QComboBox()
        right_combo.addItems(self._right_columns())
        if right is not None:
            right_combo.setCurrentText(right)
        remove = QPushButton("−")
        remove.setFixedWidth(28)
        remove.setToolTip("Retirer cette paire de clés")
        remove.clicked.connect(lambda checked=False, r=row: self._remove_row(r))
        box.addWidget(left_combo, 2)
        box.addWidget(QLabel("="))
        box.addWidget(right_combo, 2)
        box.addWidget(remove)
        row._left_combo = left_combo    # accès direct pour make_step
        row._right_combo = right_combo
        self._rows.append(row)
        self._rows_layout.addWidget(row)
        self._sync_remove_buttons()

    def _remove_row(self, row: QWidget, force: bool = False) -> None:
        if not force and len(self._rows) <= 1:
            return
        self._rows.remove(row)
        self._rows_layout.removeWidget(row)
        row.deleteLater()
        self._sync_remove_buttons()
        self.adjustSize()

    def _sync_remove_buttons(self) -> None:
        removable = len(self._rows) > 1
        for row in self._rows:
            row.layout().itemAt(row.layout().count() - 1).widget().setEnabled(removable)

    # ------------------------------------------------------------------
    def make_step(self) -> MergeSourcesStep:
        assert self._step is not None
        return self._step

    def _suffixes(self, right_source: str) -> list[str]:
        """Suffixes nommés d'après les sources ; ceux du step édité sont
        préservés tant que la source de droite ne change pas."""
        step = self._initial_step
        if step is not None and step.right_source == right_source:
            return list(step.suffixes)
        left = f"_{self._left_name}" if self._left_name else "_gauche"
        right = f"_{right_source}"
        if left == right:  # improbable (source jointe ≠ active), mais sûr
            right += "_droite"
        return [left, right]

    def _validate_and_accept(self) -> None:
        right_source = self._right.currentText()
        if not right_source:
            QMessageBox.warning(self, "Aucune source",
                                "Aucune autre source disponible à joindre.")
            return
        pairs = [
            (row._left_combo.currentText(), row._right_combo.currentText())
            for row in self._rows
        ]
        pairs = [(l, r) for l, r in pairs if l and r]
        if not pairs:
            QMessageBox.warning(self, "Clés manquantes",
                                "Ajoutez au moins une paire de clés de jointure.")
            return
        if len(set(pairs)) != len(pairs):
            QMessageBox.warning(self, "Clés en double",
                                "Une même paire de clés apparaît deux fois.")
            return
        try:
            self._step = MergeSourcesStep(
                right_source=right_source,
                how=self._how.currentData(),
                left_on=[l for l, _ in pairs],
                right_on=[r for _, r in pairs],
                suffixes=self._suffixes(right_source),
            )
        except ValueError as exc:
            QMessageBox.warning(self, "Jointure invalide", str(exc))
            return
        self.accept()


class AppendSourceDialog(QDialog):
    """Empiler une autre source sous la source active (pd.concat)."""

    def __init__(
        self,
        candidates: dict[str, list[str]],
        left_columns: list[str] | None = None,
        step: AppendSourceStep | None = None,
        parent=None,
    ):
        super().__init__(parent)
        self.setWindowTitle("Empiler une autre source")
        self.setMinimumWidth(420)
        self._step: AppendSourceStep | None = None
        left = list(left_columns or [])

        layout = QVBoxLayout(self)
        row = QHBoxLayout()
        row.addWidget(QLabel("Empiler les lignes de :"))
        self._right = QComboBox()
        self._right.addItems(list(candidates))
        row.addWidget(self._right, 1)
        layout.addLayout(row)

        note = QLabel(
            "Les lignes viennent s'ajouter sous la table actuelle. "
            "Colonnes : UNION des deux schémas — une colonne absente d'un "
            "côté est remplie de NA. Une colonne commune de types "
            "différents est promue par pandas (ex. entier + décimal → "
            "décimal nullable)."
        )
        note.setObjectName("hint")  # stylé par ui/theme.py
        note.setWordWrap(True)
        layout.addWidget(note)

        self._diff = QLabel()
        self._diff.setWordWrap(True)
        layout.addWidget(self._diff)

        def _update_diff() -> None:
            """Aperçu des colonnes qui ne matchent pas (aide au choix)."""
            right_cols = candidates.get(self._right.currentText(), [])
            only_left = [c for c in left if c not in right_cols]
            only_right = [c for c in right_cols if c not in left]
            parts = []
            if only_left:
                parts.append("Colonnes absentes de la source empilée (→ NA) : "
                             + ", ".join(only_left))
            if only_right:
                parts.append("Colonnes ajoutées par la source empilée (→ NA "
                             "sur les lignes actuelles) : " + ", ".join(only_right))
            self._diff.setText("\n".join(parts) if parts else
                               "Les deux schémas sont identiques.")

        self._right.currentTextChanged.connect(_update_diff)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._validate_and_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        if step is not None:
            self._right.setCurrentText(step.right_source)
        _update_diff()

    def make_step(self) -> AppendSourceStep:
        assert self._step is not None
        return self._step

    def _validate_and_accept(self) -> None:
        right = self._right.currentText()
        if not right:
            QMessageBox.warning(self, "Aucune source",
                                "Aucune autre source disponible à empiler.")
            return
        self._step = AppendSourceStep(right_source=right)
        self.accept()
