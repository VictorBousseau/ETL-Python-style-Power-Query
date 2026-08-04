"""Panneau latéral « Étapes appliquées ».

Ne connaît de `core/` que des labels et des index : la logique de
pipeline (suppression, déplacement, recalcul) reste dans `MainWindow`
→ `Pipeline`. L'étape source (index 0) n'est ni supprimable ni
déplaçable : les boutons sont désactivés pour elle.
"""

from __future__ import annotations

from .qt import (
    QColor,
    QHBoxLayout,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    Qt,
    QVBoxLayout,
    QWidget,
    Signal,
)


class StepsPanel(QWidget):
    """Liste ordonnée des étapes + boutons Monter / Descendre / Supprimer.

    Signaux :
    - ``step_selected(int)`` : afficher l'aperçu à cette étape ;
    - ``edit_requested(int)`` : rouvrir le dialogue de l'étape (édition) ;
    - ``delete_requested(int)`` : supprimer l'étape ;
    - ``move_requested(int, int)`` : déplacer l'étape (src, dst).
    """

    step_selected = Signal(int)
    edit_requested = Signal(int)
    delete_requested = Signal(int)
    move_requested = Signal(int, int)

    def __init__(self, parent=None):
        super().__init__(parent)
        from .theme import decorate

        # Pas de titre interne : le QDockWidget hôte affiche déjà le sien.
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self._list = QListWidget()
        self._list.currentRowChanged.connect(self._on_row_changed)
        self._list.itemDoubleClicked.connect(self._on_double_click)
        layout.addWidget(self._list)

        buttons = QHBoxLayout()
        self._up = QPushButton("Monter")
        self._up.clicked.connect(self._move_up)
        self._down = QPushButton("Descendre")
        self._down.clicked.connect(self._move_down)
        self._edit = QPushButton("Modifier")
        self._edit.setToolTip("Modifier les paramètres de l'étape (ou double-clic)")
        self._edit.clicked.connect(self._request_edit)
        self._delete = QPushButton("Supprimer")
        self._delete.clicked.connect(self._request_delete)
        for key, button in (
            ("step_up", self._up),
            ("step_down", self._down),
            ("step_edit", self._edit),
            ("step_delete", self._delete),
        ):
            decorate(button, key, self)
            buttons.addWidget(button)
        layout.addLayout(buttons)
        self._update_buttons()

    # ------------------------------------------------------------------
    # API publique
    # ------------------------------------------------------------------
    def set_steps(self, labels: list[str], current: int = -1) -> None:
        """Reconstruit la liste ; `current` = étape dont l'aperçu est affiché."""
        self._list.blockSignals(True)
        self._list.clear()
        for i, label in enumerate(labels):
            self._list.addItem(QListWidgetItem(f"{i + 1}. {label}"))
        if 0 <= current < len(labels):
            self._list.setCurrentRow(current)
        self._list.blockSignals(False)
        self._update_buttons()

    def set_error(self, index: int, message: str) -> None:
        """Signale l'étape fautive : préfixe ⚠ (visible même sélectionnée),
        fond rouge et message en tooltip. Couleurs LUES sur le thème actif
        (le rouge d'erreur reste lisible en clair comme en sombre)."""
        from .theme import token

        item = self._list.item(index)
        if item is not None:
            if not item.text().startswith("⚠"):
                item.setText(f"⚠ {item.text()}")
            item.setBackground(QColor(token("error_bg")))
            item.setForeground(QColor(token("error_fg")))
            item.setToolTip(message)

    def current_step(self) -> int:
        return self._list.currentRow()

    # ------------------------------------------------------------------
    # Interne
    # ------------------------------------------------------------------
    def _on_row_changed(self, row: int) -> None:
        self._update_buttons()
        if row >= 0:
            self.step_selected.emit(row)

    def _update_buttons(self) -> None:
        """L'étape source (0) est intouchable ; bornes de déplacement."""
        row = self._list.currentRow()
        count = self._list.count()
        movable = row > 0
        self._up.setEnabled(movable and row > 1)
        self._down.setEnabled(movable and row < count - 1)
        self._edit.setEnabled(movable)
        self._delete.setEnabled(movable)

    def _on_double_click(self, item) -> None:
        row = self._list.row(item)
        if row > 0:  # la source ne s'édite pas ici
            self.edit_requested.emit(row)

    def _request_edit(self) -> None:
        self.edit_requested.emit(self._list.currentRow())

    def _move_up(self) -> None:
        row = self._list.currentRow()
        self.move_requested.emit(row, row - 1)

    def _move_down(self) -> None:
        row = self._list.currentRow()
        self.move_requested.emit(row, row + 1)

    def _request_delete(self) -> None:
        self.delete_requested.emit(self._list.currentRow())
