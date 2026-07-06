"""Fenêtre principale de PyQuery.

Orchestration uniquement : les transformations vivent dans `core/`.
La fenêtre traduit les actions utilisateur en appels au `Pipeline`,
puis rafraîchit la grille (via `TablePreview`) et le panneau d'étapes.
"""

from __future__ import annotations

from core import Pipeline, Step, StepError
from core.backends import PandasBackend
from core.steps import LoadExcelStep

from .header_view import TwoLineHeaderView
from .qt import (
    QAbstractItemView,
    QAction,
    QDockWidget,
    QFileDialog,
    QInputDialog,
    QLabel,
    QMainWindow,
    QMessageBox,
    QSpinBox,
    Qt,
    QTableView,
    QToolBar,
)
from .code_dialog import CodeDialog
from .step_dialogs import (
    AddColumnDialog,
    DropColumnsDialog,
    FilterRowsDialog,
    GroupByDialog,
    HandleNullsDialog,
    RenameColumnDialog,
    ReplaceValuesDialog,
    SortRowsDialog,
)
from .steps_panel import StepsPanel
from .table_model import PreviewTableModel

#: Nombre max de lignes affichées dans la grille (le total réel est
#: indiqué dans la barre d'état).
MAX_PREVIEW_ROWS = 1000

#: Largeur max d'une colonne après ajustement au contenu : une colonne
#: texte très longue est élidée (…) au lieu de manger la grille —
#: valeur complète en tooltip.
MAX_COLUMN_WIDTH = 280


class MainWindow(QMainWindow):
    """Fenêtre principale : grille centrale + panneau d'étapes + barre d'outils."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("PyQuery — ETL pandas style Power Query")
        self.resize(1100, 640)

        self.backend = PandasBackend()
        self.pipeline = Pipeline(self.backend)

        # --- Grille centrale -------------------------------------------
        self.model = PreviewTableModel(self)
        self.table = QTableView()
        self.table.setHorizontalHeader(TwoLineHeaderView(self.table))
        self.table.setModel(self.model)
        self.table.setAlternatingRowColors(True)
        # Sélection par COLONNES (clic sur l'en-tête ou une cellule =
        # colonne entière, Ctrl/Shift = multi-sélection) : c'est cette
        # sélection que les dialogues de transformation pré-remplissent.
        self.table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectColumns
        )
        self.table.setSelectionMode(
            QAbstractItemView.SelectionMode.ExtendedSelection
        )
        self.setCentralWidget(self.table)

        # --- Panneau « Étapes appliquées » (dock droit) -----------------
        self.steps_panel = StepsPanel(self)
        self.steps_panel.step_selected.connect(self._show_step)
        self.steps_panel.delete_requested.connect(self._delete_step)
        self.steps_panel.move_requested.connect(self._move_step)
        dock = QDockWidget("Étapes appliquées", self)
        dock.setWidget(self.steps_panel)
        dock.setFeatures(QDockWidget.DockWidgetFeature.NoDockWidgetFeatures)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, dock)

        # --- Barre d'outils ---------------------------------------------
        toolbar = QToolBar("Transformations")
        toolbar.setMovable(False)
        self.addToolBar(toolbar)
        # Glyphes : uniquement des symboles Unicode monochromes (même
        # famille visuelle), pas d'emojis colorés ni d'assets image —
        # rien à bundler dans le spec PyInstaller.
        import_action = QAction("↧ Importer Excel…", self)
        import_action.triggered.connect(self._import_excel)
        toolbar.addAction(import_action)
        toolbar.addSeparator()
        # Une action par transformation ; les dialogues nécessitant les
        # dtypes (saisie typée) sont signalés par with_dtypes=True.
        for text, dialog_cls, with_dtypes in (
            ("Σ Regrouper", GroupByDialog, False),
            ("▼ Filtrer", FilterRowsDialog, True),
            ("⇅ Trier", SortRowsDialog, False),
            ("⊟ Suppr. colonnes", DropColumnsDialog, False),
            ("✎ Renommer", RenameColumnDialog, False),
            ("⇄ Remplacer", ReplaceValuesDialog, True),
            ("∅ Nulls", HandleNullsDialog, True),
            ("⊞ Colonne", AddColumnDialog, True),
        ):
            action = QAction(text, self)
            action.triggered.connect(
                lambda checked=False, cls=dialog_cls, dt=with_dtypes:
                self._open_step_dialog(cls, dt)
            )
            toolbar.addAction(action)
        toolbar.addSeparator()
        code_action = QAction("</> Générer le code", self)
        code_action.triggered.connect(self._show_code)
        toolbar.addAction(code_action)

        # --- Barre d'état ------------------------------------------------
        self._status = QLabel("Importez un fichier Excel pour commencer.")
        self.statusBar().addWidget(self._status)
        # Réglage discret du formatage des flottants (affichage SEUL :
        # ni les données ni le code généré ne sont affectés).
        self.statusBar().addPermanentWidget(QLabel("Décimales :"))
        self._decimals_spin = QSpinBox()
        self._decimals_spin.setRange(0, 6)
        self._decimals_spin.setValue(self.model.decimals)
        self._decimals_spin.setToolTip(
            "Décimales affichées pour les colonnes flottantes (affichage "
            "uniquement — le code généré n'est pas affecté)."
        )
        self._decimals_spin.valueChanged.connect(self.model.set_decimals)
        self.statusBar().addPermanentWidget(self._decimals_spin)

        # Index de la dernière étape en erreur déjà signalée par popup
        # (évite de re-popuper à chaque clic tant que l'erreur persiste).
        self._warned_error_index: int | None = None

    # ------------------------------------------------------------------
    # Import Excel
    # ------------------------------------------------------------------
    def _import_excel(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Importer un fichier Excel",
            "",
            "Fichiers Excel (*.xlsx *.xls)",
        )
        if not path:
            return

        try:
            sheets = self.backend.sheet_names(path)
        except Exception as exc:
            QMessageBox.critical(
                self, "Import impossible", f"Lecture du fichier impossible :\n{exc}"
            )
            return

        sheet: str = sheets[0]
        if len(sheets) > 1:
            sheet, ok = QInputDialog.getItem(
                self, "Choisir la feuille", "Feuille :", sheets, 0, False
            )
            if not ok:
                return

        self.load_file(path, sheet)

    def load_file(self, path: str, sheet: str | int = 0) -> None:
        """(Re)démarre le pipeline avec un import comme première étape.

        Séparé de `_import_excel` (dialogue) pour rester testable sans UI.
        """
        self.pipeline = Pipeline(self.backend)
        self.pipeline.add_step(LoadExcelStep(path=path, sheet=sheet))
        self._show_step(len(self.pipeline) - 1)

    # ------------------------------------------------------------------
    # Sélection de colonnes & ajout d'étapes
    # ------------------------------------------------------------------
    def selected_columns(self) -> list[str]:
        """Noms des colonnes sélectionnées dans la grille (ordre de la table).

        C'est le pivot de l'ergonomie clic-bouton : chaque dialogue de
        transformation pré-remplit ses champs avec cette sélection.
        """
        if self.model.preview is None:
            return []
        sections = sorted(
            {ix.column() for ix in self.table.selectionModel().selectedColumns()}
        )
        return [self.model.column_name(s) for s in sections]

    def _final_preview(self):
        """Aperçu (1 ligne suffit : colonnes + dtypes) de l'état FINAL du
        pipeline — les nouvelles étapes s'ajoutent en fin —, ou None si
        le pipeline est vide ou en erreur."""
        if not len(self.pipeline):
            QMessageBox.information(
                self, "Aucune donnée", "Importez d'abord un fichier Excel."
            )
            return None
        try:
            return self.pipeline.preview_at(len(self.pipeline) - 1, max_rows=1)
        except StepError as err:
            QMessageBox.warning(
                self, "Étape en erreur",
                f"Corrigez ou supprimez l'étape en erreur avant d'en ajouter :\n{err}",
            )
            return None

    def _add_step(self, step: Step) -> None:
        """Ajoute une étape en fin de pipeline et affiche son résultat."""
        self._show_step(self.pipeline.add_step(step))

    def _delete_step(self, index: int) -> None:
        """Supprime l'étape `index` et recalcule l'aval (via le cache,
        qui n'est invalidé qu'à partir de `index`)."""
        self.pipeline.remove_step(index)
        self._show_step(min(index, len(self.pipeline) - 1))

    def _move_step(self, src: int, dst: int) -> None:
        """Déplace une étape et affiche son résultat à sa nouvelle position."""
        self.pipeline.move_step(src, dst)
        self._show_step(dst)

    def _open_step_dialog(self, dialog_cls, with_dtypes: bool) -> None:
        """Ouvre un dialogue de transformation, pré-rempli avec la
        sélection de colonnes, puis ajoute l'étape construite."""
        preview = self._final_preview()
        if preview is None:
            return
        args = [preview.columns]
        if with_dtypes:
            args.append(preview.dtypes)
        dialog = dialog_cls(*args, preselected=self.selected_columns(), parent=self)
        if dialog.exec():
            self._add_step(dialog.make_step())

    def _fit_columns(self) -> None:
        """Ajuste les largeurs au contenu, plafonnées à MAX_COLUMN_WIDTH.

        L'en-tête mesure un échantillon de lignes (resizeContentsPrecision)
        pour rester fluide sur l'aperçu de 1000 lignes ; le texte élidé
        reste lisible via le tooltip (valeur complète).
        """
        self.table.resizeColumnsToContents()
        for i in range(self.model.columnCount()):
            if self.table.columnWidth(i) > MAX_COLUMN_WIDTH:
                self.table.setColumnWidth(i, MAX_COLUMN_WIDTH)

    # ------------------------------------------------------------------
    # Génération du code
    # ------------------------------------------------------------------
    def _show_code(self) -> None:
        """Ouvre le panneau du code pandas complet du pipeline."""
        if not len(self.pipeline):
            QMessageBox.information(
                self, "Aucune donnée", "Importez d'abord un fichier Excel."
            )
            return
        CodeDialog(self.pipeline.generate_code(), parent=self).exec()

    # ------------------------------------------------------------------
    # Rafraîchissement de l'aperçu
    # ------------------------------------------------------------------
    def _show_step(self, index: int) -> None:
        """Affiche l'état des données après l'étape `index`.

        Si une étape échoue (StepError), elle est surlignée dans le
        panneau et la grille affiche le dernier état VALIDE en amont :
        le pipeline reste consultable et éditable pour corriger.
        """
        labels = [step.label() for step in self.pipeline.steps]
        try:
            preview = self.pipeline.preview_at(index, MAX_PREVIEW_ROWS)
        except StepError as err:
            self.steps_panel.set_steps(labels, current=index)
            self.steps_panel.set_error(err.index, str(err))
            status = f"⚠ {err}"
            if err.index > 0:
                # L'amont (jusqu'à err.index - 1) est garanti valide :
                # il vient du cache ou a été recalculé avant l'échec.
                upstream = self.pipeline.preview_at(err.index - 1, MAX_PREVIEW_ROWS)
                self.model.set_preview(upstream)
                self._fit_columns()
                status += f" — aperçu figé à l'étape {err.index} (dernière valide)"
            else:
                self.model.set_preview(None)
            self._status.setText(status)
            if self._warned_error_index != err.index:
                self._warned_error_index = err.index
                QMessageBox.warning(self, "Étape en erreur", str(err))
            return

        self._warned_error_index = None
        self.model.set_preview(preview)
        self._fit_columns()
        self.steps_panel.set_steps(labels, current=index)

        shown = len(preview.rows)
        text = f"{preview.total_rows} lignes × {len(preview.columns)} colonnes"
        if preview.total_rows > shown:
            text += f" (aperçu limité aux {shown} premières lignes)"
        if index < len(self.pipeline) - 1:
            text += f" — aperçu à l'étape {index + 1}/{len(self.pipeline)}"
        self._status.setText(text)
