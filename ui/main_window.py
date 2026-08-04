"""Fenêtre principale de PyQuery.

Orchestration uniquement : les transformations vivent dans `core/`.
La fenêtre traduit les actions utilisateur en appels au `Pipeline`,
puis rafraîchit la grille (via `TablePreview`) et le panneau d'étapes.
"""

from __future__ import annotations

from pathlib import Path

from core import Pipeline, Project, ProjectError, Step, StepError
from core.backends import PandasBackend
from core.condition import Condition
from core.serialization import PipelineFileError, load_project, save_project
from core.steps import (
    AppendSourceStep,
    FilterConditionsStep,
    LoadCsvStep,
    LoadExcelStep,
    LoadParquetStep,
    MergeSourcesStep,
    SortRowsStep,
)

from .header_view import TwoLineHeaderView
from .qt import (
    QAbstractItemView,
    QAction,
    QApplication,
    QDockWidget,
    QFileDialog,
    QInputDialog,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QSettings,
    QSpinBox,
    Qt,
    QTableView,
    QToolBar,
    QToolButton,
    QWidget,
)
from .code_dialog import CodeDialog
from .step_dialogs import (
    AddColumnDialog,
    AddIndexColumnDialog,
    AppendSourceDialog,
    ChangeTypeDialog,
    ConditionalColumnDialog,
    DropColumnsDialog,
    DropDuplicatesDialog,
    DuplicateColumnDialog,
    ExtractTextDialog,
    FillDirectionDialog,
    FilterConditionsDialog,
    GroupByDialog,
    HandleNullsDialog,
    KeepRowsDialog,
    MergeColumnsDialog,
    MergeSourcesDialog,
    NumericTransformDialog,
    RenameColumnDialog,
    ReorderColumnsDialog,
    ReplaceValuesDialog,
    SortRowsDialog,
    SplitColumnDialog,
    TextTransformDialog,
)
from .sources_panel import SourcesPanel
from .steps_panel import StepsPanel
from .summary_panel import SummaryPanel
from .table_model import PreviewTableModel
from .theme import active_theme, apply_theme, decorate

#: Nombre max de lignes affichées dans la grille (le total réel est
#: indiqué dans la barre d'état).
MAX_PREVIEW_ROWS = 1000

#: Largeur max d'une colonne après ajustement au contenu : une colonne
#: texte très longue est élidée (…) au lieu de manger la grille —
#: valeur complète en tooltip.
MAX_COLUMN_WIDTH = 280

#: Table unique des transformations : (kind, libellé de menu, groupe de
#: la toolbar, dialogue, le dialogue reçoit-il les dtypes, kwargs
#: supplémentaires du dialogue). Sert à la fois à construire la barre
#: d'outils (chaque entrée rejoint le menu de son groupe ; groupe None =
#: bouton direct) ET à retrouver le dialogue d'une étape à éditer (le
#: PREMIER dialogue rencontré pour un kind, sans kwargs). Un même kind
#: peut avoir plusieurs entrées de menu avec un mode pré-positionné
#: (ex. « Changer la casse… » / « Préfixe / suffixe… »). Les lots
#: suivants ajoutent leurs entrées ICI, dans l'ordre logique du menu.
TRANSFORM_DIALOGS = (
    # --- groupe Colonnes : type/nom, création, découpage, structure ---
    ("change_type", "Changer le type…", "columns", ChangeTypeDialog, False, {}),
    ("rename_column", "Renommer une colonne…", "columns", RenameColumnDialog, False, {}),
    ("duplicate_column", "Dupliquer une colonne…", "columns", DuplicateColumnDialog, False, {}),
    ("add_column", "Créer une colonne…", "columns", AddColumnDialog, True, {}),
    ("conditional_column", "Colonne conditionnelle…", "columns", ConditionalColumnDialog, True, {}),
    ("add_index_column", "Ajouter une colonne d'index…", "columns", AddIndexColumnDialog, False, {}),
    ("split_column", "Fractionner une colonne…", "columns", SplitColumnDialog, False, {}),
    ("merge_columns", "Fusionner des colonnes…", "columns", MergeColumnsDialog, False, {}),
    ("extract_text", "Extraire du texte…", "columns", ExtractTextDialog, False, {}),
    ("reorder_columns", "Réordonner les colonnes…", "columns", ReorderColumnsDialog, False, {}),
    ("drop_columns", "Supprimer des colonnes…", "columns", DropColumnsDialog, False, {}),
    # --- groupe Texte (un kind, trois entrées pré-positionnées) ---
    ("text_transform", "Changer la casse…", "text", TextTransformDialog, False,
     {"initial_mode": "upper"}),
    ("text_transform", "Nettoyer les espaces (trim)…", "text", TextTransformDialog, False,
     {"initial_mode": "trim"}),
    ("text_transform", "Préfixe / suffixe…", "text", TextTransformDialog, False,
     {"initial_mode": "prefix"}),
    # --- groupe Numérique (idem) ---
    ("numeric_transform", "Arrondir…", "numeric", NumericTransformDialog, False,
     {"initial_mode": "round"}),
    ("numeric_transform", "Valeur absolue…", "numeric", NumericTransformDialog, False,
     {"initial_mode": "abs"}),
    ("numeric_transform", "Opération arithmétique…", "numeric", NumericTransformDialog, False,
     {"initial_mode": "add"}),
    # --- groupe Lignes : sélection, ordre, réduction, nulls ---
    # Le filtre multi-conditions (lot 3) remplace le filtre v1 dans le
    # menu : une seule entrée « Filtrer ». L'ancien kind filter_rows
    # reste chargeable (.json existants) — son édition ouvre ce même
    # dialogue, voir DIALOG_BY_KIND ci-dessous.
    ("filter_conditions", "Filtrer les lignes…", "rows", FilterConditionsDialog, True, {}),
    ("sort_rows", "Trier les lignes…", "rows", SortRowsDialog, False, {}),
    ("drop_duplicates", "Supprimer les doublons…", "rows", DropDuplicatesDialog, False, {}),
    ("keep_rows", "Conserver / supprimer N lignes…", "rows", KeepRowsDialog, False, {}),
    ("replace_values", "Remplacer des valeurs…", "rows", ReplaceValuesDialog, True, {}),
    ("handle_nulls", "Gérer les nulls…", "rows", HandleNullsDialog, True, {}),
    # « Remplir vers le bas/haut » construit un HandleNullsStep
    # (ffill/bfill) : pas de nouvelle Step, dialogue dédié — l'édition
    # d'une telle étape rouvre « Gérer les nulls », plus général. La clé
    # « fill_direction » n'est PAS un kind d'étape (icône uniquement).
    ("fill_direction", "Remplir vers le bas / haut…", "rows", FillDirectionDialog, False, {}),
    # --- action phare, bouton direct ---
    ("group_by", "Regrouper", None, GroupByDialog, False, {}),
)

#: kind → (dialogue, dtypes) pour l'ÉDITION : premier dialogue déclaré.
DIALOG_BY_KIND: dict = {}
for _kind, _, _, _cls, _dt, _ in TRANSFORM_DIALOGS:
    DIALOG_BY_KIND.setdefault(_kind, (_cls, _dt))
# Rétrocompat : éditer un filtre v1 (mono-condition, .json existants)
# ouvre le dialogue multi-conditions pré-rempli d'une condition ; la
# sauvegarde produit un filter_conditions équivalent.
DIALOG_BY_KIND["filter_rows"] = DIALOG_BY_KIND["filter_conditions"]
# La jointure et l'empilement sont des dialogues de PROJET (il leur
# faut les autres sources et leurs colonnes) : _edit_step les route vers
# des chemins dédiés, ces entrées documentent les dialogues utilisés.
DIALOG_BY_KIND["merge"] = (MergeSourcesDialog, False)
DIALOG_BY_KIND["append"] = (AppendSourceDialog, False)

#: Groupes de la toolbar : (clé d'icône, titre du bouton-menu).
TOOLBAR_GROUPS = (
    ("menu_columns", "Colonnes"),
    ("menu_text", "Texte"),
    ("menu_numeric", "Numérique"),
    ("menu_rows", "Lignes"),
)


class MainWindow(QMainWindow):
    """Fenêtre principale : grille centrale + panneau d'étapes + barre d'outils."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("PyQuery — ETL pandas style Power Query")
        self.resize(1280, 680)

        self.backend = PandasBackend()
        # Le projet tient les sources nommées (chacune un Pipeline) ; la
        # fenêtre travaille toujours sur la SOURCE ACTIVE via la
        # propriété `pipeline` — les handlers d'étapes restent ceux du
        # mono-source. `_idle_pipeline` évite les cas spéciaux quand le
        # projet est vide (aucun fichier importé).
        self.project = Project(self.backend)
        self.active_source: str | None = None
        self._idle_pipeline = Pipeline(self.backend)

        # --- Grille centrale -------------------------------------------
        self.model = PreviewTableModel(self)
        self.table = QTableView()
        self._header = TwoLineHeaderView(self.table)
        self._header.menu_requested.connect(self._open_header_menu)
        self.table.setHorizontalHeader(self._header)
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

        # --- Panneau « Sources » (dock droit, au-dessus des étapes) -----
        self.sources_panel = SourcesPanel(self)
        self.sources_panel.source_selected.connect(self._switch_source)
        self.sources_panel.add_requested.connect(self._add_source)
        self.sources_panel.rename_requested.connect(self._rename_source)
        self.sources_panel.output_requested.connect(self._set_output)
        self.sources_panel.delete_requested.connect(self._delete_source)
        sources_dock = QDockWidget("Sources", self)
        sources_dock.setWidget(self.sources_panel)
        sources_dock.setFeatures(QDockWidget.DockWidgetFeature.NoDockWidgetFeatures)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, sources_dock)

        # --- Panneau « Étapes appliquées » (source active) ---------------
        self.steps_panel = StepsPanel(self)
        self.steps_panel.step_selected.connect(self._show_step)
        self.steps_panel.edit_requested.connect(self._edit_step)
        self.steps_panel.delete_requested.connect(self._delete_step)
        self.steps_panel.move_requested.connect(self._move_step)
        dock = QDockWidget("Étapes appliquées", self)
        dock.setWidget(self.steps_panel)
        dock.setFeatures(QDockWidget.DockWidgetFeature.NoDockWidgetFeatures)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, dock)
        self.splitDockWidget(sources_dock, dock, Qt.Orientation.Vertical)

        # --- Panneau « Exploration » (dock GAUCHE : lecture seule) --------
        # Placé à GAUCHE, à l'opposé des panneaux d'action (Sources /
        # Étapes, à droite) : la position même signale « ici on observe,
        # là on agit ». Aucune de ses actions ne modifie le pipeline sans
        # passer par un bouton « Agir » explicite.
        self.summary_panel = SummaryPanel(self)
        self.summary_panel.analyze_requested.connect(self._analyze_column)
        self.summary_panel.overview_requested.connect(self._show_overview)
        self.summary_panel.filter_column.connect(self._filter_on_column)
        self.summary_panel.filter_value.connect(self._filter_on_value)
        self.summary_panel.nulls_column.connect(self._nulls_on_column)
        self.summary_panel.view_duplicates.connect(self._view_duplicates)
        self.summary_panel.drop_duplicates.connect(self._drop_duplicates_action)
        explore_dock = QDockWidget("Résumé & exploration", self)
        explore_dock.setWidget(self.summary_panel)
        explore_dock.setFeatures(QDockWidget.DockWidgetFeature.NoDockWidgetFeatures)
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, explore_dock)

        # --- Barre de menus : Affichage → thème (clair / sombre) --------
        # Menu natif au-dessus de la toolbar (ne réorganise pas la barre
        # d'outils validée). La bascule est à chaud (réapplication QSS)
        # et persistée via QSettings.
        view_menu = self.menuBar().addMenu("Affichage")
        self._dark_action = QAction("Mode sombre", self, checkable=True)
        self._dark_action.setChecked(active_theme() == "dark")
        self._dark_action.toggled.connect(self._toggle_dark_theme)
        view_menu.addAction(self._dark_action)

        # --- Barre d'outils ---------------------------------------------
        # Organisation en GROUPES : un bouton-menu par famille (Fichier,
        # Colonnes, Texte, Numérique, Lignes) + deux actions phares en
        # boutons directs (Regrouper, Code). Les lots suivants ajoutent
        # leurs entrées dans le menu du bon groupe, la barre ne s'élargit
        # plus. Icônes : TOUT passe par ACTION_ICONS de ui/theme.py.
        self._toolbar = QToolBar("Actions")
        self._toolbar.setMovable(False)
        self._toolbar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.addToolBar(self._toolbar)

        file_menu = self._add_menu_button("menu_file", "Fichier")
        for key, text, tooltip, slot in (
            ("import_excel", "Importer un fichier…", "Nouveau projet depuis un fichier Excel, CSV ou Parquet", self._import_excel),
            ("open_pipeline", "Ouvrir un pipeline…", "Ouvrir un pipeline enregistré (.json)", self._open_pipeline),
            ("save_pipeline", "Enregistrer le pipeline…", "Enregistrer le pipeline (.json)", self._save_pipeline),
            ("export_result", "Exporter le résultat…", "Exporter le résultat complet (.xlsx / .csv)", self._export_result),
        ):
            action = QAction(text, self)
            action.setToolTip(tooltip)
            action.triggered.connect(slot)
            decorate(action, key, self)
            file_menu.addAction(action)
        self._toolbar.addSeparator()

        # Menus des familles de transformations.
        self._menus = {"file": file_menu}
        for icon_key, title in TOOLBAR_GROUPS:
            group = icon_key.removeprefix("menu_")
            self._menus[group] = self._add_menu_button(icon_key, title)
        # Une action par transformation, dans le menu de son groupe ;
        # les dialogues nécessitant les dtypes sont signalés par
        # with_dtypes=True. groupe None = bouton direct (action phare).
        # Groupe « Combiner » : actions de PROJET (autres sources
        # nécessaires) — câblées sur des slots dédiés, pas sur
        # _open_step_dialog. Construit avant la boucle pour précéder le
        # bouton direct « Regrouper » dans la barre.
        combine_menu = self._add_menu_button("menu_combine", "Combiner")
        self._menus["combine"] = combine_menu
        for key, text, tooltip, slot in (
            ("add_source", "Ajouter une source…",
             "Importer un autre fichier (Excel, CSV, Parquet) comme nouvelle source",
             self._add_source),
            ("merge", "Joindre avec une autre source…",
             "Jointure de la source active avec une autre (clés, type)",
             self._open_merge_dialog),
            ("append", "Empiler une autre source…",
             "Ajouter les lignes d'une autre source sous la source active",
             self._open_append_dialog),
        ):
            action = QAction(text, self)
            action.setToolTip(tooltip)
            action.triggered.connect(slot)
            decorate(action, key, self)
            combine_menu.addAction(action)

        for kind, text, group, dialog_cls, with_dtypes, extra in TRANSFORM_DIALOGS:
            action = QAction(text, self)
            action.triggered.connect(
                lambda checked=False, cls=dialog_cls, dt=with_dtypes, kw=extra:
                self._open_step_dialog(cls, dt, kw)
            )
            decorate(action, kind, self)
            if group is None:
                self._toolbar.addAction(action)
            else:
                self._menus[group].addAction(action)
        self._toolbar.addSeparator()
        code_action = QAction("Code", self)
        code_action.setToolTip("Générer le code pandas complet du pipeline")
        code_action.triggered.connect(self._show_code)
        decorate(code_action, "generate_code", self)
        self._toolbar.addAction(code_action)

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
    # Thème (clair / sombre) — présentation uniquement
    # ------------------------------------------------------------------
    def _toggle_dark_theme(self, dark: bool) -> None:
        """Bascule le thème à chaud et le mémorise (QSettings).

        Réappliquer la QSS repeint les widgets standard ; on force en
        plus le repaint des mini-graphes QPainter (peinture custom) pour
        qu'ils suivent immédiatement le nouveau thème."""
        name = "dark" if dark else "light"
        apply_theme(QApplication.instance(), name)
        QSettings().setValue("theme", name)
        # Les widgets à paintEvent custom (box-plot, bar chart) ne se
        # repeignent pas via le seul changement de QSS : on les rafraîchit.
        for widget in self.findChildren(QWidget):
            widget.update()

    # ------------------------------------------------------------------
    # Source active : la fenêtre travaille toujours sur CE pipeline
    # ------------------------------------------------------------------
    @property
    def pipeline(self) -> Pipeline:
        """Pipeline de la source active (les handlers d'étapes — ajout,
        édition, réordre, aperçu — sont ceux du mono-source, inchangés).
        Projet vide → pipeline inerte sans étapes (mêmes messages
        « Importez d'abord un fichier » qu'avant)."""
        if self.active_source is not None and self.active_source in self.project.sources:
            return self.project.sources[self.active_source]
        return self._idle_pipeline

    def _refresh_sources_panel(self) -> None:
        self.sources_panel.set_sources(
            list(self.project.sources), self.active_source, self.project.output
        )

    def _switch_source(self, name: str) -> None:
        """Bascule la source active : grille et panneau d'étapes suivent.
        Aucune invalidation de cache — c'est une lecture."""
        if name == self.active_source or name not in self.project.sources:
            return
        self.active_source = name
        self._warned_error_index = None
        self._show_step(max(len(self.pipeline) - 1, 0))

    def _source_name_from_path(self, path: str) -> str:
        """Nom de source proposé : le nom du fichier, rendu unique et
        sans collision de variable de code (contrainte du Project)."""
        base = Path(path).stem.strip() or "source"
        name, attempt = base, 2
        while True:
            try:
                self.project._check_name(name)
                return name
            except ProjectError:
                name = f"{base} {attempt}"
                attempt += 1

    def _add_source(self) -> None:
        """« Ajouter une source » : importe un fichier SANS toucher aux
        sources existantes (contrairement à Fichier → Importer, qui
        démarre un nouveau projet)."""
        load_step = self._pick_source_file()
        if load_step is None:
            return
        name = self._source_name_from_path(load_step.path)
        pipeline = self.project.add_source(name)
        pipeline.add_step(load_step)
        self.active_source = name
        self._warned_error_index = None
        self._show_step(0)

    def _rename_source(self, name: str) -> None:
        new, ok = QInputDialog.getText(
            self, "Renommer la source", "Nouveau nom :", text=name
        )
        new = new.strip()
        if not ok or not new or new == name:
            return
        try:
            self.project.rename_source(name, new)
        except ProjectError as exc:
            QMessageBox.warning(self, "Renommage impossible", str(exc))
            return
        if self.active_source == name:
            self.active_source = new
        self._show_step(max(len(self.pipeline) - 1, 0))

    def _delete_source(self, name: str) -> None:
        dependents = sorted(self.project.dependents(name, transitive=True))
        message = f"Supprimer la source « {name} » et toutes ses étapes ?"
        if dependents:
            message += (
                "\n\n⚠ Ces sources en dépendent et passeront en erreur : "
                + ", ".join(dependents)
            )
        answer = QMessageBox.question(
            self, "Supprimer la source", message,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.project.remove_source(name)
        if self.active_source == name:
            self.active_source = self.project.output
        self._warned_error_index = None
        if self.active_source is None:
            self.model.set_preview(None)
            self.steps_panel.set_steps([])
            self._refresh_sources_panel()
            self._status.setText("Importez un fichier Excel pour commencer.")
        else:
            self._show_step(max(len(self.pipeline) - 1, 0))

    def _set_output(self, name: str) -> None:
        try:
            self.project.set_output(name)
        except ProjectError as exc:
            QMessageBox.warning(self, "Impossible", str(exc))
            return
        self._refresh_sources_panel()
        self._status.setText(
            f"« {name} » est maintenant la source résultat (Code / Export)."
        )

    # ------------------------------------------------------------------
    # Jointure entre sources
    # ------------------------------------------------------------------
    def _merge_candidates(self) -> dict[str, list[str]]:
        """Sources joignables avec la source active : toutes SAUF elle et
        ses descendants (anti-cycle, première ligne de défense) et sauf
        celles en erreur (leurs colonnes sont inconnues)."""
        blocked = {self.active_source} | self.project.dependents(
            self.active_source, transitive=True
        )
        candidates: dict[str, list[str]] = {}
        for name, pipeline in self.project.sources.items():
            if name in blocked or not len(pipeline):
                continue
            try:
                preview = pipeline.preview_at(len(pipeline) - 1, max_rows=1)
            except StepError:
                continue  # source en erreur : injoignable tant que non corrigée
            candidates[name] = preview.columns
        return candidates

    def _open_merge_dialog(self) -> None:
        preview = self._final_preview()
        if preview is None:
            return
        candidates = self._merge_candidates()
        if not candidates:
            QMessageBox.information(
                self, "Aucune source à joindre",
                "Ajoutez d'abord une autre source (menu Combiner) — et "
                "vérifiez qu'elle n'est pas en erreur ni dépendante de "
                "la source active.",
            )
            return
        dialog = MergeSourcesDialog(
            preview.columns, candidates, left_name=self.active_source, parent=self
        )
        if dialog.exec():
            self._add_step(dialog.make_step())

    def _open_append_dialog(self) -> None:
        preview = self._final_preview()
        if preview is None:
            return
        candidates = self._merge_candidates()
        if not candidates:
            QMessageBox.information(
                self, "Aucune source à empiler",
                "Ajoutez d'abord une autre source (menu Combiner) — et "
                "vérifiez qu'elle n'est pas en erreur ni dépendante de "
                "la source active.",
            )
            return
        dialog = AppendSourceDialog(candidates, left_columns=preview.columns,
                                    parent=self)
        if dialog.exec():
            self._add_step(dialog.make_step())

    def _edit_append_step(self, index: int, step: AppendSourceStep) -> None:
        try:
            input_preview = self.pipeline.preview_at(index - 1, max_rows=1)
        except StepError as err:
            QMessageBox.warning(
                self, "Étape en erreur",
                f"Impossible de modifier : une étape en amont est en erreur.\n{err}",
            )
            return
        candidates = self._merge_candidates()
        if step.right_source not in candidates and step.right_source in self.project.sources:
            source = self.project.sources[step.right_source]
            try:
                candidates[step.right_source] = source.preview_at(
                    len(source) - 1, max_rows=1
                ).columns
            except StepError:
                candidates[step.right_source] = []
        dialog = AppendSourceDialog(candidates, left_columns=input_preview.columns,
                                    step=step, parent=self)
        if dialog.exec():
            self.pipeline.replace_step(index, dialog.make_step())
            self._show_step(index)

    def _edit_merge_step(self, index: int, step: MergeSourcesStep) -> None:
        """Édition d'une jointure : dialogue de projet (autres sources)."""
        try:
            input_preview = self.pipeline.preview_at(index - 1, max_rows=1)
        except StepError as err:
            QMessageBox.warning(
                self, "Étape en erreur",
                f"Impossible de modifier : une étape en amont est en erreur.\n{err}",
            )
            return
        candidates = self._merge_candidates()
        # La source actuellement jointe doit rester proposée (même si le
        # reste du projet a bougé), sinon l'édition serait impossible.
        if step.right_source not in candidates and step.right_source in self.project.sources:
            source = self.project.sources[step.right_source]
            try:
                candidates[step.right_source] = source.preview_at(
                    len(source) - 1, max_rows=1
                ).columns
            except StepError:
                pass
        dialog = MergeSourcesDialog(
            input_preview.columns, candidates,
            left_name=self.active_source, step=step, parent=self,
        )
        if dialog.exec():
            self.pipeline.replace_step(index, dialog.make_step())
            self._show_step(index)

    # ------------------------------------------------------------------
    # Import Excel
    # ------------------------------------------------------------------
    def _add_menu_button(self, icon_key: str, title: str) -> QMenu:
        """Ajoute un bouton-menu de groupe à la toolbar, retourne son menu.

        InstantPopup plutôt que MenuButtonPopup : ce dernier remplace la
        face du bouton par la dernière action utilisée, ce qui ferait
        disparaître le nom du groupe — or c'est lui qui structure la
        barre pour un outil métier.
        """
        button = QToolButton(self)
        button.setText(title)
        button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        decorate(button, icon_key, self)
        menu = QMenu(button)
        button.setMenu(menu)
        self._toolbar.addWidget(button)
        return menu

    def _confirm_discard_pipeline(self) -> bool:
        """Demande confirmation avant d'écraser le PROJET de travail."""
        total_steps = sum(len(p) for p in self.project.sources.values())
        if total_steps <= 1:
            return True
        detail = f"{total_steps} étapes"
        if len(self.project) > 1:
            detail += f", {len(self.project)} sources"
        answer = QMessageBox.question(
            self,
            "Remplacer le projet ?",
            f"Le projet actuel ({detail}) sera remplacé.\n"
            "Pensez à l'enregistrer si besoin. Continuer ?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        return answer == QMessageBox.StandardButton.Yes

    #: Filtres du dialogue d'import (Excel + les formats du lot 4).
    _IMPORT_FILTERS = (
        "Fichiers de données (*.xlsx *.xls *.csv *.parquet);;"
        "Excel (*.xlsx *.xls);;CSV (*.csv);;Parquet (*.parquet)"
    )

    def _pick_source_file(self) -> Step | None:
        """Dialogue fichier + paramètres selon le format : retourne
        l'étape SOURCE prête à l'emploi (LoadExcel / LoadCsv /
        LoadParquet), ou None si annulé."""
        path, _ = QFileDialog.getOpenFileName(
            self, "Importer un fichier", "", self._IMPORT_FILTERS
        )
        if not path:
            return None
        suffix = Path(path).suffix.lower()
        if suffix == ".csv":
            # Mêmes profils que l'export (symétrie lecture/écriture).
            profiles = list(LoadCsvStep.PROFILES)
            profile, ok = QInputDialog.getItem(
                self, "Format du CSV", "Profil :", profiles, 0, False
            )
            if not ok:
                return None
            return LoadCsvStep(path=path, **LoadCsvStep.PROFILES[profile])
        if suffix == ".parquet":
            return LoadParquetStep(path=path)
        try:
            sheets = self.backend.sheet_names(path)
        except Exception as exc:
            QMessageBox.critical(
                self, "Import impossible", f"Lecture du fichier impossible :\n{exc}"
            )
            return None
        sheet: str = sheets[0]
        if len(sheets) > 1:
            sheet, ok = QInputDialog.getItem(
                self, "Choisir la feuille", "Feuille :", sheets, 0, False
            )
            if not ok:
                return None
        return LoadExcelStep(path=path, sheet=sheet)

    def _import_excel(self) -> None:
        """Fichier → Importer : DÉMARRE UN NOUVEAU PROJET (l'ajout d'une
        source à un projet existant passe par Combiner → Ajouter)."""
        if not self._confirm_discard_pipeline():
            return
        load_step = self._pick_source_file()
        if load_step is not None:
            self._start_project(load_step)

    def _start_project(self, load_step: Step) -> None:
        """(Re)démarre le projet avec une source unique importée."""
        self.project = Project(self.backend)
        name = self._source_name_from_path(load_step.path)
        pipeline = self.project.add_source(name)
        pipeline.add_step(load_step)
        self.active_source = name
        self._warned_error_index = None
        self._show_step(len(self.pipeline) - 1)

    def load_file(self, path: str, sheet: str | int = 0) -> None:
        """Démarre un projet depuis un Excel (API historique, testable
        sans UI — les smoke tests s'appuient dessus)."""
        self._start_project(LoadExcelStep(path=path, sheet=sheet))

    # ------------------------------------------------------------------
    # Pipeline : enregistrer / ouvrir (.json)
    # ------------------------------------------------------------------
    def _save_pipeline(self) -> None:
        if not any(len(p) for p in self.project.sources.values()):
            QMessageBox.information(
                self, "Aucune donnée", "Importez d'abord un fichier Excel."
            )
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Enregistrer le pipeline", "pipeline.json",
            "Pipeline PyQuery (*.json)",
        )
        if not path:
            return
        try:
            save_project(self.project, path)
        except OSError as exc:
            QMessageBox.critical(self, "Enregistrement impossible", str(exc))
            return
        self._status.setText(f"Pipeline enregistré : {path}")

    def _open_pipeline(self) -> None:
        if not self._confirm_discard_pipeline():
            return
        path, _ = QFileDialog.getOpenFileName(
            self, "Ouvrir un pipeline", "", "Pipeline PyQuery (*.json)"
        )
        if not path:
            return
        try:
            loaded = load_project(path, self.backend)
        except PipelineFileError as exc:
            # Fichier invalide, altéré ou d'une version plus récente :
            # rejet propre AVANT toute exécution (voir core/serialization).
            QMessageBox.critical(self, "Pipeline illisible", str(exc))
            return
        for name, pipeline in loaded.sources.items():
            if not self._ensure_source_available(pipeline, name):
                return
        self.project = loaded
        self.active_source = loaded.output
        self._warned_error_index = None
        self._show_step(len(self.pipeline) - 1)

    def _ensure_source_available(self, pipeline: Pipeline, source: str = "") -> bool:
        """Vérifie que le fichier Excel d'une source existe encore.

        S'il a disparu : propose de le re-sélectionner, contrôle que la
        feuille attendue existe dans le nouveau fichier, et remplace
        l'étape source via ``replace_step(0, …)`` — ce qui invalide le
        cache depuis l'étape 0 (changer de fichier impose de tout
        recalculer).
        """
        first = pipeline.steps[0]
        if not isinstance(first, (LoadExcelStep, LoadCsvStep, LoadParquetStep)):
            return True
        if Path(first.path).exists():
            return True
        which = f"de la source « {source} »" if source else "du pipeline"
        answer = QMessageBox.question(
            self,
            "Fichier source introuvable",
            f"Le fichier {which} est introuvable :\n"
            f"{first.path}\n\nVoulez-vous le re-sélectionner ?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return False
        file_filter = {
            LoadExcelStep: "Fichiers Excel (*.xlsx *.xls)",
            LoadCsvStep: "Fichiers CSV (*.csv)",
            LoadParquetStep: "Fichiers Parquet (*.parquet)",
        }[type(first)]
        new_path, _ = QFileDialog.getOpenFileName(
            self, "Re-sélectionner le fichier source", "", file_filter
        )
        if not new_path:
            return False
        if isinstance(first, LoadExcelStep):
            try:
                sheets = self.backend.sheet_names(new_path)
            except Exception as exc:
                QMessageBox.critical(
                    self, "Fichier illisible",
                    f"Lecture du fichier impossible :\n{exc}",
                )
                return False
            if isinstance(first.sheet, str) and first.sheet not in sheets:
                QMessageBox.critical(
                    self, "Feuille absente",
                    f"La feuille « {first.sheet} » attendue par le pipeline "
                    f"n'existe pas dans {Path(new_path).name}.\n"
                    f"Feuilles disponibles : {', '.join(sheets)}",
                )
                return False
            if isinstance(first.sheet, int) and first.sheet >= len(sheets):
                QMessageBox.critical(
                    self, "Feuille absente",
                    f"Le pipeline attend la feuille n°{first.sheet + 1} mais "
                    f"{Path(new_path).name} n'en contient que {len(sheets)}.",
                )
                return False
        # Même étape, nouveau chemin : le cache repart de l'étape 0.
        pipeline.replace_step(
            0, type(first)(**{**first.params(), "path": new_path})
        )
        return True

    # ------------------------------------------------------------------
    # Export du résultat (données complètes, pas l'aperçu)
    # ------------------------------------------------------------------
    def _export_result(self) -> None:
        """Exporte le résultat de la source RÉSULTAT (▶ dans le panneau
        Sources), pas nécessairement la source affichée."""
        if self.project.output is None or not len(
            self.project.sources[self.project.output]
        ):
            QMessageBox.information(
                self, "Aucune donnée", "Importez d'abord un fichier Excel."
            )
            return
        try:
            result = self.project.run()
        except (StepError, ProjectError) as err:
            QMessageBox.warning(
                self, "Export impossible",
                f"La source résultat « {self.project.output} » est en erreur — "
                f"corrigez ou supprimez l'étape fautive avant d'exporter :\n{err}",
            )
            return
        filters = (
            "Classeur Excel (*.xlsx);;"
            "CSV point-virgule — Excel FR (*.csv);;"
            "CSV virgule — standard (*.csv)"
        )
        path, selected = QFileDialog.getSaveFileName(
            self, "Exporter le résultat", "resultat.xlsx", filters
        )
        if not path:
            return
        try:
            if path.lower().endswith(".csv"):
                if "standard" in selected:
                    self.backend.write_csv(result, path, sep=",", decimal=".")
                else:  # défaut FR : ; + virgule décimale + BOM utf-8-sig
                    self.backend.write_csv(result, path)
            else:
                self.backend.write_excel(result, path)
        except Exception as exc:
            QMessageBox.critical(self, "Export impossible", str(exc))
            return
        total = self.backend.preview(result, max_rows=1).total_rows
        self._status.setText(f"Résultat exporté ({total} lignes) : {path}")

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

    def _edit_step(self, index: int) -> None:
        """Rouvre le dialogue de l'étape `index`, pré-rempli, et la
        remplace EN PLACE (le cache est invalidé à partir d'elle)."""
        if index <= 0:
            return  # la source ne s'édite pas ici (voir _import_excel)
        step = self.pipeline.steps[index]
        if isinstance(step, MergeSourcesStep):
            # Dialogues de projet : il leur faut les autres sources.
            self._edit_merge_step(index, step)
            return
        if isinstance(step, AppendSourceStep):
            self._edit_append_step(index, step)
            return
        entry = DIALOG_BY_KIND.get(step.kind)
        if entry is None:
            QMessageBox.information(
                self, "Étape non modifiable",
                f"L'étape « {step.label()} » ne se modifie pas depuis le panneau.",
            )
            return
        dialog_cls, with_dtypes = entry
        try:
            # Colonnes/dtypes tels qu'ils sont À L'ENTRÉE de l'étape
            # éditée (pas l'état final du pipeline).
            input_preview = self.pipeline.preview_at(index - 1, max_rows=1)
        except StepError as err:
            QMessageBox.warning(
                self, "Étape en erreur",
                f"Impossible de modifier : une étape en amont est en erreur.\n{err}",
            )
            return
        args = [input_preview.columns]
        if with_dtypes:
            args.append(input_preview.dtypes)
        dialog = dialog_cls(*args, step=step, parent=self)
        if dialog.exec():
            self.pipeline.replace_step(index, dialog.make_step())
            self._show_step(index)

    def _delete_step(self, index: int) -> None:
        """Supprime l'étape `index` et recalcule l'aval (via le cache,
        qui n'est invalidé qu'à partir de `index`)."""
        self.pipeline.remove_step(index)
        self._show_step(min(index, len(self.pipeline) - 1))

    def _move_step(self, src: int, dst: int) -> None:
        """Déplace une étape et affiche son résultat à sa nouvelle position."""
        self.pipeline.move_step(src, dst)
        self._show_step(dst)

    def _open_step_dialog(self, dialog_cls, with_dtypes: bool, extra=None,
                          preselected=None) -> None:
        """Ouvre un dialogue de transformation, pré-rempli, puis ajoute
        l'étape construite. ``extra`` = kwargs du dialogue (ex. mode
        pré-positionné, ou ``step=`` pour un pré-remplissage complet).
        ``preselected`` force la sélection de colonnes (défaut : celle de
        la grille) — c'est le SEUL point d'entrée d'ajout d'étape, partagé
        par les menus ET les raccourcis d'exploration (pas de chemin
        parallèle)."""
        preview = self._final_preview()
        if preview is None:
            return
        args = [preview.columns]
        if with_dtypes:
            args.append(preview.dtypes)
        if preselected is None:
            preselected = self.selected_columns()
        dialog = dialog_cls(
            *args, preselected=preselected, parent=self, **(extra or {})
        )
        if dialog.exec():
            self._add_step(dialog.make_step())

    # ------------------------------------------------------------------
    # Exploration (lecture seule) — ne modifie JAMAIS le pipeline
    # ------------------------------------------------------------------
    def _active_result(self):
        """Résultat COMPLET de la source active, via le cache incrémental.

        Appels successifs sans mutation du pipeline → même objet en
        cache : « Analyser » sur N colonnes ne relance pas run() N fois.
        Retourne ``None`` (avec message dans le panneau) si la source est
        vide ou en erreur — jamais de crash."""
        if self.active_source is None or not len(self.pipeline):
            self.summary_panel.show_message(
                "Importez un fichier pour explorer les données.")
            return None
        try:
            return self.project.run(self.active_source)
        except (StepError, ProjectError) as err:
            self.summary_panel.show_message(
                f"Impossible d'analyser : la source « {self.active_source} » "
                f"est en erreur.\n{err}")
            return None

    def _analyze_column(self) -> None:
        """Calcule le profil de la colonne sélectionnée sur le dataset
        COMPLET (à la demande), et l'affiche dans le panneau."""
        columns = self.selected_columns()
        if not columns:
            self.summary_panel.show_message(
                "Sélectionnez d'abord une colonne dans la grille.")
            return
        data = self._active_result()
        if data is None:
            return
        # Curseur d'attente : le calcul est synchrone (suffisant pour des
        # tailles raisonnables) mais peut durer sur un très gros fichier.
        self.setCursor(Qt.CursorShape.WaitCursor)
        try:
            profile = self.backend.column_profile(data, columns[0])
        finally:
            self.unsetCursor()
        self.summary_panel.show_profile(profile)
        self._status.setText(f"Analyse de « {columns[0]} » "
                             f"(sur {len(data)} lignes) — exploration.")

    def _show_overview(self) -> None:
        data = self._active_result()
        if data is None:
            return
        self.setCursor(Qt.CursorShape.WaitCursor)
        try:
            overview = self.backend.dataset_overview(data)
        finally:
            self.unsetCursor()
        self.summary_panel.show_overview(overview)
        self._status.setText("Vue d'ensemble du dataset — exploration.")

    def _view_duplicates(self) -> None:
        """Affiche les lignes en double dans la grille — aperçu
        TEMPORAIRE d'exploration : ne crée AUCUNE étape, réversible en
        cliquant une étape du panneau."""
        data = self._active_result()
        if data is None:
            return
        dups = self.backend.duplicated_rows(data)
        self.model.set_preview(self.backend.preview(dups, MAX_PREVIEW_ROWS))
        self._fit_columns()
        self._set_header_profiles_from(dups)  # en-têtes cohérents avec le sous-ensemble
        self._status.setText(
            f"⧉ Aperçu temporaire des {len(dups)} lignes en double "
            "(exploration — aucune étape créée). Cliquez une étape pour revenir.")

    # --- Raccourcis d'action : le PONT vers une vraie étape ------------
    # Chacun passe par _open_step_dialog (le chemin normal d'ajout) : le
    # dialogue et l'étape produite sont EXACTEMENT ceux des menus.
    def _filter_on_column(self, column: str) -> None:
        self._open_step_dialog(FilterConditionsDialog, True, preselected=[column])

    def _filter_on_value(self, column: str, value) -> None:
        """Clic sur une valeur fréquente → filtre « colonne == valeur »,
        via le MÊME dialogue (pré-rempli d'une condition)."""
        step = FilterConditionsStep(conditions=[Condition(column, "==", value)])
        self._open_step_dialog(FilterConditionsDialog, True, extra={"step": step})

    def _nulls_on_column(self, column: str) -> None:
        self._open_step_dialog(HandleNullsDialog, True, preselected=[column])

    def _drop_duplicates_action(self) -> None:
        self._open_step_dialog(DropDuplicatesDialog, False)

    # --- Menu d'en-tête de colonne (caret gauche / clic droit) ---------
    def _build_header_menu(self, column: str) -> QMenu:
        """Menu contextuel d'une colonne, façon tableur. Chaque action
        crée l'étape correspondante par le CHEMIN NORMAL (le même que les
        menus / le panneau exploration) — aucun chemin parallèle."""
        menu = QMenu(self)
        menu.addAction("Filtrer sur cette colonne…",
                       lambda: self._filter_on_column(column))
        # Le tri d'en-tête AJOUTE une étape sort_rows (pas un tri visuel
        # temporaire) — cohérent avec « tout est étape, reflété en code ».
        menu.addAction("Trier ↑ (ajoute une étape)",
                       lambda: self._sort_on_column(column, True))
        menu.addAction("Trier ↓ (ajoute une étape)",
                       lambda: self._sort_on_column(column, False))
        menu.addSeparator()
        menu.addAction("Changer le type…",
                       lambda: self._open_step_dialog(
                           ChangeTypeDialog, False, preselected=[column]))
        menu.addAction("Supprimer cette colonne…",
                       lambda: self._open_step_dialog(
                           DropColumnsDialog, False, preselected=[column]))
        menu.addSeparator()
        menu.addAction("Analyser cette colonne (dataset complet)",
                       lambda: self._analyze_from_header(column))
        return menu

    def _open_header_menu(self, column: str, global_pos) -> None:
        self._build_header_menu(column).exec(global_pos)

    def _sort_on_column(self, column: str, ascending: bool) -> None:
        """Tri depuis l'en-tête = étape sort_rows mono-colonne (même kind
        que le menu Lignes → Trier)."""
        preview = self._final_preview()
        if preview is None:
            return
        self._add_step(SortRowsStep(by=[column], ascending=[ascending]))

    def _analyze_from_header(self, column: str) -> None:
        """« Analyser » depuis l'en-tête : sélectionne la colonne et ouvre
        le panneau exact du Lot 5 (dataset complet)."""
        if self.model.preview is None:
            return
        try:
            index = self.model.preview.columns.index(column)
        except ValueError:
            return
        self.table.selectColumn(index)
        self._analyze_column()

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

    def _update_header_profiles(self, index: int) -> None:
        """Calcule les mini-stats d'en-tête sur l'ÉCHANTILLON (≤ 1000 lignes)
        de l'état affiché — UNE fois par changement d'aperçu, mises en cache
        dans l'en-tête (le scroll ne recalcule rien). Affichage pur : ne
        touche ni le pipeline ni la codegen. Le panneau « Analyser » reste
        la vérité exacte sur le dataset complet."""
        try:
            data = self.pipeline.result_at(index)
        except StepError:
            self._header.clear_profiles()
            return
        self._set_header_profiles_from(data)

    def _set_header_profiles_from(self, data) -> None:
        """Pousse à l'en-tête les profils de l'échantillon d'une table."""
        sample = data.head(MAX_PREVIEW_ROWS)
        # Clé = str(col) pour matcher column_name() du modèle (colonnes en
        # chaînes) ; l'indexation column_profile utilise la vraie colonne.
        profiles = {
            str(col): self.backend.column_profile(sample, col)
            for col in sample.columns
        }
        self._header.set_profiles(profiles)

    # ------------------------------------------------------------------
    # Génération du code
    # ------------------------------------------------------------------
    def _show_code(self) -> None:
        """Code pandas du PROJET complet : toutes les sources dans
        l'ordre topologique, `df` final = source résultat (mono-source :
        sortie identique à avant)."""
        if not any(len(p) for p in self.project.sources.values()):
            QMessageBox.information(
                self, "Aucune donnée", "Importez d'abord un fichier Excel."
            )
            return
        try:
            code = self.project.generate_code()
        except ProjectError as exc:
            QMessageBox.warning(self, "Code impossible", str(exc))
            return
        CodeDialog(code, parent=self).exec()

    # ------------------------------------------------------------------
    # Rafraîchissement de l'aperçu
    # ------------------------------------------------------------------
    def _show_step(self, index: int) -> None:
        """Affiche l'état des données après l'étape `index`.

        Si une étape échoue (StepError), elle est surlignée dans le
        panneau et la grille affiche le dernier état VALIDE en amont :
        le pipeline reste consultable et éditable pour corriger.
        """
        self._refresh_sources_panel()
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
                self._update_header_profiles(err.index - 1)
                status += f" — aperçu figé à l'étape {err.index} (dernière valide)"
            else:
                self.model.set_preview(None)
                self._header.clear_profiles()
            self._status.setText(status)
            if self._warned_error_index != err.index:
                self._warned_error_index = err.index
                QMessageBox.warning(self, "Étape en erreur", str(err))
            return

        self._warned_error_index = None
        self.model.set_preview(preview)
        self._fit_columns()
        self._update_header_profiles(index)
        self.steps_panel.set_steps(labels, current=index)

        shown = len(preview.rows)
        text = f"{preview.total_rows} lignes × {len(preview.columns)} colonnes"
        if len(self.project) > 1 and self.active_source is not None:
            text = f"[{self.active_source}] {text}"
        if preview.total_rows > shown:
            text += f" (aperçu limité aux {shown} premières lignes)"
        if index < len(self.pipeline) - 1:
            text += f" — aperçu à l'étape {index + 1}/{len(self.pipeline)}"
        self._status.setText(text)
