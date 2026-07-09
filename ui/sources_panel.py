"""Panneau latéral « Sources » (l'esprit du volet Requêtes de Power Query).

Liste compacte de toutes les sources du projet : la source ACTIVE est la
ligne sélectionnée (la grille et le panneau d'étapes la suivent), la
source RÉSULTAT — celle que « Code » et « Exporter » produisent — est
marquée d'un ▶. Ne connaît de `core/` que des noms : ajout, renommage,
suppression et bascule restent orchestrés par `MainWindow` → `Project`.
"""

from __future__ import annotations

from .qt import (
    QHBoxLayout,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    Qt,
    QVBoxLayout,
    QWidget,
    Signal,
)


class SourcesPanel(QWidget):
    """Liste des sources + boutons Ajouter / Renommer / Résultat / Supprimer.

    Signaux :
    - ``source_selected(str)`` : basculer la source active ;
    - ``add_requested()`` : importer un fichier comme nouvelle source ;
    - ``rename_requested(str)`` : renommer la source ;
    - ``output_requested(str)`` : définir la source comme résultat ;
    - ``delete_requested(str)`` : supprimer la source.
    """

    source_selected = Signal(str)
    add_requested = Signal()
    rename_requested = Signal(str)
    output_requested = Signal(str)
    delete_requested = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        from .theme import decorate

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self._list = QListWidget()
        self._list.setMaximumHeight(120)
        self._list.currentRowChanged.connect(self._on_row_changed)
        layout.addWidget(self._list)

        buttons = QHBoxLayout()
        self._add = QPushButton("Ajouter")
        self._add.setToolTip("Importer un fichier comme nouvelle source")
        self._add.clicked.connect(self.add_requested.emit)
        self._rename = QPushButton("Renommer")
        self._rename.clicked.connect(lambda: self._emit_for_current(self.rename_requested))
        self._output = QPushButton("Résultat")
        self._output.setToolTip(
            "Définir cette source comme résultat du projet "
            "(celle que « Code » et « Exporter » produisent)"
        )
        self._output.clicked.connect(lambda: self._emit_for_current(self.output_requested))
        self._delete = QPushButton("Supprimer")
        self._delete.clicked.connect(lambda: self._emit_for_current(self.delete_requested))
        for key, button in (
            ("add_source", self._add),
            ("source_rename", self._rename),
            ("source_output", self._output),
            ("source_delete", self._delete),
        ):
            decorate(button, key, self)
            buttons.addWidget(button)
        layout.addLayout(buttons)
        self._update_buttons()

    # ------------------------------------------------------------------
    # API publique
    # ------------------------------------------------------------------
    def set_sources(self, names: list[str], active: str | None,
                    output: str | None) -> None:
        """Reconstruit la liste ; sélectionne la source active."""
        self._list.blockSignals(True)
        self._list.clear()
        for name in names:
            label = f"▶ {name}" if name == output else f"   {name}"
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, name)
            if name == output:
                item.setToolTip("Source résultat du projet")
            self._list.addItem(item)
            if name == active:
                self._list.setCurrentItem(item)
        self._list.blockSignals(False)
        self._update_buttons()

    def current_source(self) -> str | None:
        item = self._list.currentItem()
        return None if item is None else item.data(Qt.ItemDataRole.UserRole)

    # ------------------------------------------------------------------
    # Interne
    # ------------------------------------------------------------------
    def _on_row_changed(self, row: int) -> None:
        self._update_buttons()
        if row >= 0:
            self.source_selected.emit(
                self._list.item(row).data(Qt.ItemDataRole.UserRole)
            )

    def _emit_for_current(self, signal) -> None:
        name = self.current_source()
        if name is not None:
            signal.emit(name)

    def _update_buttons(self) -> None:
        has_source = self._list.currentRow() >= 0
        for button in (self._rename, self._output, self._delete):
            button.setEnabled(has_source)
