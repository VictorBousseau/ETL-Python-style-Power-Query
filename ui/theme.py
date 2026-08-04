"""Direction artistique centralisée de PyQuery : tokens + thèmes.

Point d'entrée UNIQUE du style. Toute couleur, tout rayon d'arrondi et
tout espacement vit dans un **jeu de tokens nommés** (:data:`LIGHT` /
:data:`DARK`) ; la QSS est GÉNÉRÉE à partir de ces tokens
(:func:`build_qss`). Conséquence recherchée : ajuster une couleur ou le
rayon d'arrondi se fait à UN seul endroit — aucune couleur en dur ne
doit traîner dans un widget (y compris les mini-graphes QPainter, qui
lisent :func:`chart_palette`).

Philosophie : outil métier sobre. Un seul accent bleu, décliné en
hover/pressed/sélection ; la qualité vient du soin et de la cohérence,
pas des effets. Deux thèmes complets (clair par défaut, sombre au
choix), bascule à chaud en réappliquant la QSS sur ``QApplication``.

La QSS reste une chaîne Python (rien à bundler) ; la police Inter, elle,
est le premier asset embarqué (voir ``ui/fonts.py``).
"""

from __future__ import annotations

from string import Template

# ---------------------------------------------------------------------------
# Tokens : la SEULE source des couleurs / rayons / espacements.
# Deux palettes de MÊMES clés → le QSS et les QPainter s'écrivent une fois.
# ---------------------------------------------------------------------------
_COMMON = {
    "radius": "5px",       # rayon d'arrondi unique (sobre)
    "radius_sm": "4px",
    "pad_btn": "5px 12px",  # padding des boutons
    "pad_field": "4px 8px",  # padding des champs de saisie
}

LIGHT = {
    **_COMMON,
    "bg": "#f3f4f6",           # fond général (fenêtre)
    "surface": "#ffffff",      # surfaces : panneaux, champs, grille
    "surface_alt": "#eceef1",  # surface secondaire : en-têtes, zébrures
    "text": "#1e2329",         # texte primaire
    "text_muted": "#697079",   # texte secondaire / hints / dtype
    "border": "#d6dadf",       # bordures fines
    "border_strong": "#c2c8cf",
    "hover": "#e9eef5",        # survol doux (lignes, entrées de menu)
    "accent": "#2f6fb2",       # accent bleu sobre (unique)
    "accent_hover": "#3a7dc2",
    "accent_pressed": "#265d97",
    "accent_fg": "#ffffff",    # texte sur accent
    "selection": "#2f6fb2",
    "selection_fg": "#ffffff",
    # Sélection de GRILLE : accent PÂLE (texte foncé conservé) — reposant
    # sur du tabulaire regardé longtemps, ne sature pas en multi-sélection.
    "grid_sel_bg": "#d6e4f5",
    "grid_sel_fg": "#1e2329",
    "disabled_bg": "#eef0f2",
    "disabled_fg": "#a8afb6",
    "error_bg": "#fce6e6",     # fond d'étape en erreur
    "error_fg": "#a11616",
    "explore": "#2b5c94",      # bleu « exploration » (bandeau lecture seule)
    "explore_bg": "#eaf2fb",
    "explore_border": "#cfe0f3",
    "action": "#2e7d32",       # vert « → Agir » (crée une étape)
    "result_marker": "#2f6fb2",  # ▶ source résultat
    # Mini-graphes QPainter
    "chart_bar": "#2f6fb2",
    "chart_bar_soft": "#cfe0f3",
    "chart_track": "#e8eaed",
    "chart_line": "#8a929b",
}

DARK = {
    **_COMMON,
    "bg": "#1d2025",
    "surface": "#262a31",
    "surface_alt": "#2e333b",
    "text": "#e6e8eb",
    "text_muted": "#9aa2ac",
    "border": "#3a404a",
    "border_strong": "#4a515d",
    "hover": "#313742",
    "accent": "#4a90d9",
    "accent_hover": "#5a9ee2",
    "accent_pressed": "#3f7fc0",
    "accent_fg": "#ffffff",
    "selection": "#3f6f9f",
    "selection_fg": "#ffffff",
    "grid_sel_bg": "#33475f",   # accent pâle sombre (texte clair conservé)
    "grid_sel_fg": "#e6e8eb",
    "disabled_bg": "#2a2e35",
    "disabled_fg": "#5f666f",
    "error_bg": "#4a2626",
    "error_fg": "#ff9a9a",
    "explore": "#8fbdec",
    "explore_bg": "#23303f",
    "explore_border": "#345069",
    "action": "#6fbf73",       # vert adouci (pas criard en sombre)
    "result_marker": "#5a9ee2",
    "chart_bar": "#4a90d9",
    "chart_bar_soft": "#33475f",
    "chart_track": "#343a43",
    "chart_line": "#7b838d",
}

THEMES = {"light": LIGHT, "dark": DARK}
DEFAULT_THEME = "light"


# ---------------------------------------------------------------------------
# Gabarit QSS : $tokens substitués depuis la palette active.
# (string.Template ne touche qu'aux $identifiants — les { } de la QSS et
#  les # des couleurs/objectNames sont laissés intacts.)
# ---------------------------------------------------------------------------
_QSS = Template("""
/* ===== Base ============================================================= */
QWidget {
    background: $bg;
    color: $text;
}
QMainWindow, QDialog {
    background: $bg;
}
QToolTip {
    background: $surface;
    color: $text;
    border: 1px solid $border_strong;
    border-radius: $radius_sm;
    padding: 3px 6px;
}

/* ===== Barre d'outils & boutons-menus =================================== */
QToolBar {
    background: $surface;
    border: none;
    border-bottom: 1px solid $border;
    spacing: 4px;
    padding: 4px 6px;
}
QToolButton {
    background: transparent;
    color: $text;
    border: 1px solid transparent;
    border-radius: $radius;
    padding: 5px 9px;
}
QToolButton:hover {
    background: $hover;
    border-color: $border;
}
QToolButton:pressed, QToolButton:checked {
    background: $accent;
    color: $accent_fg;
}
QToolButton::menu-indicator {
    subcontrol-position: right center;
    right: 4px;
}

/* ===== Boutons ========================================================== */
QPushButton {
    background: $surface;
    color: $text;
    border: 1px solid $border_strong;
    border-radius: $radius;
    padding: $pad_btn;
}
QPushButton:hover {
    background: $hover;
    border-color: $accent;
}
QPushButton:pressed {
    background: $surface_alt;
}
QPushButton:disabled {
    background: $disabled_bg;
    color: $disabled_fg;
    border-color: $border;
}
QPushButton:default, QPushButton#primaryButton {
    background: $accent;
    color: $accent_fg;
    border-color: $accent_pressed;
}
QPushButton:default:hover, QPushButton#primaryButton:hover {
    background: $accent_hover;
}
QPushButton:default:pressed, QPushButton#primaryButton:pressed {
    background: $accent_pressed;
}

/* ===== Champs de saisie ================================================= */
QLineEdit, QComboBox, QSpinBox, QPlainTextEdit {
    background: $surface;
    color: $text;
    border: 1px solid $border_strong;
    border-radius: $radius;
    padding: $pad_field;
    selection-background-color: $selection;
    selection-color: $selection_fg;
}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QPlainTextEdit:focus {
    border-color: $accent;
}
QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled {
    background: $disabled_bg;
    color: $disabled_fg;
}
QComboBox::drop-down {
    border: none;
    width: 18px;
}
QComboBox QAbstractItemView {
    background: $surface;
    color: $text;
    border: 1px solid $border_strong;
    border-radius: $radius_sm;
    selection-background-color: $accent;
    selection-color: $accent_fg;
    outline: none;
}
QSpinBox::up-button, QSpinBox::down-button {
    width: 16px;
    border-left: 1px solid $border;
    background: $surface_alt;
}

/* ===== Menus déroulants ================================================= */
QMenu {
    background: $surface;
    color: $text;
    border: 1px solid $border_strong;
    border-radius: $radius_sm;
    padding: 4px;
}
QMenu::item {
    padding: 5px 22px 5px 12px;
    border-radius: $radius_sm;
}
QMenu::item:selected {
    background: $accent;
    color: $accent_fg;
}
QMenu::separator {
    height: 1px;
    background: $border;
    margin: 4px 8px;
}

/* ===== Grille =========================================================== */
QTableView {
    background: $surface;
    alternate-background-color: $surface_alt;
    color: $text;
    gridline-color: $border;
    border: 1px solid $border;
    /* Sélection PÂLE (texte foncé conservé) : reposant sur du tabulaire. */
    selection-background-color: $grid_sel_bg;
    selection-color: $grid_sel_fg;
    outline: none;
}
QTableView::item {
    padding: 3px 6px;
}
QHeaderView::section {
    background: $surface_alt;
    color: $text;
    border: none;
    border-right: 1px solid $border;
    border-bottom: 1px solid $border_strong;
    padding: 3px 6px;
}
QTableCornerButton::section {
    background: $surface_alt;
    border: none;
    border-bottom: 1px solid $border_strong;
}

/* ===== Panneaux & docks ================================================= */
QDockWidget {
    color: $text;
    titlebar-close-icon: none;
    titlebar-normal-icon: none;
}
QDockWidget::title {
    background: $surface_alt;
    color: $text;
    padding: 5px 8px;
    border-bottom: 1px solid $border;
}
QListWidget {
    background: $surface;
    color: $text;
    border: 1px solid $border;
    border-radius: $radius_sm;
    outline: none;
}
QListWidget::item {
    padding: 4px 6px;
    border-radius: $radius_sm;
}
QListWidget::item:selected {
    background: $accent;
    color: $accent_fg;
}
QListWidget::item:hover:!selected {
    background: $hover;
}
QScrollArea {
    background: $bg;
    border: none;
}

/* ===== Barres de défilement (discrètes) ================================ */
QScrollBar:vertical {
    background: transparent;
    width: 12px;
    margin: 0;
}
QScrollBar::handle:vertical {
    background: $border_strong;
    border-radius: 5px;
    min-height: 28px;
    margin: 2px;
}
QScrollBar::handle:vertical:hover { background: $text_muted; }
QScrollBar:horizontal {
    background: transparent;
    height: 12px;
    margin: 0;
}
QScrollBar::handle:horizontal {
    background: $border_strong;
    border-radius: 5px;
    min-width: 28px;
    margin: 2px;
}
QScrollBar::handle:horizontal:hover { background: $text_muted; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; width: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }

/* ===== Barre d'état ===================================================== */
QStatusBar {
    background: $surface;
    border-top: 1px solid $border;
    padding: 2px 8px;
}
QStatusBar QLabel { margin: 1px 6px; }
QStatusBar::item { border: none; }

/* ===== Cases & radios =================================================== */
QCheckBox, QRadioButton { spacing: 6px; }
QMenuBar { background: $surface; color: $text; }
QMenuBar::item:selected { background: $accent; color: $accent_fg; }

/* ===== Éléments porteurs de sens (objectName) ========================== */
QLabel#hint {
    color: $text_muted;
}
/* Bandeau « Exploration — lecture seule » : bleu doux, on OBSERVE. */
QLabel#exploreBanner {
    background: $explore_bg;
    color: $explore;
    border: 1px solid $explore_border;
    border-radius: $radius_sm;
    padding: 5px 8px;
    font-style: italic;
}
/* Séparateur « → Agir » : vert, boutons qui CRÉENT une étape. */
QLabel#actLabel {
    color: $action;
    font-weight: 600;
    padding: 2px 0;
}
/* Choix d'une valeur fréquente (filtre colonne == valeur). */
QPushButton#valuePick {
    text-align: left;
    padding: 3px 8px;
    color: $explore;
    border-color: $border;
}
QPushButton#valuePick:hover {
    background: $explore_bg;
    border-color: $explore;
}
""")


# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------
#: Palette du thème actif (lue par les QPainter via chart_palette()).
_active = dict(LIGHT)
_active_name = DEFAULT_THEME


def build_qss(tokens: dict) -> str:
    """Génère la feuille de style complète à partir d'un jeu de tokens."""
    return _QSS.substitute(tokens)


def apply_theme(app, theme: str = DEFAULT_THEME) -> str:
    """Applique un thème (« light » / « dark ») à toute l'application.

    Réappliquer suffit à repeindre l'app à chaud. Retourne le nom du
    thème effectivement appliqué (repli sur le défaut si inconnu)."""
    global _active, _active_name
    name = theme if theme in THEMES else DEFAULT_THEME
    _active = dict(THEMES[name])
    _active_name = name
    app.setStyleSheet(build_qss(_active))
    return name


def active_theme() -> str:
    """Nom du thème courant (« light » / « dark »)."""
    return _active_name


def token(name: str) -> str:
    """Valeur d'un token de la palette active (couleur hex, rayon…)."""
    return _active[name]


def chart_palette() -> dict:
    """Couleurs (hex) des mini-graphes QPainter, lues sur le thème actif.

    Les widgets de ``summary_panel.py`` appellent ceci À CHAQUE peinture :
    aucune couleur de graphe n'est figée, le box-plot et le bar chart
    suivent donc le thème (clair comme sombre)."""
    return {
        "bar": _active["chart_bar"],
        "bar_soft": _active["chart_bar_soft"],
        "track": _active["chart_track"],
        "line": _active["chart_line"],
        "text": _active["text"],
        "text_muted": _active["text_muted"],
    }


# ---------------------------------------------------------------------------
# Système d'icônes : table centrale action → icône
# ---------------------------------------------------------------------------
#: Deux formes d'icône, aucune ne demande d'asset à bundler :
#: - ("std", "<nom>") : QStyle.StandardPixmap — icône SYSTÈME native,
#:   pour les actions à équivalent évident (ouvrir, enregistrer,
#:   supprimer, monter/descendre…) ;
#: - ("glyph", "…") : glyphe Unicode monochrome préfixé au libellé,
#:   pour les transformations sans équivalent système. Famille unique :
#:   symboles mathématiques / flèches de Segoe UI Symbol.
#:
#: RÈGLE pour les lots suivants : tout nouveau bouton s'ajoute ICI puis
#: passe par ``decorate()`` — jamais d'icône choisie localement.
ACTION_ICONS: dict[str, tuple[str, str]] = {
    # Boutons-menus de la toolbar (un par famille de transformations)
    "menu_file": ("std", "SP_DirIcon"),
    "menu_columns": ("glyph", "▥"),
    "menu_text": ("glyph", "ab"),
    "menu_numeric": ("glyph", "±"),
    "menu_rows": ("glyph", "▤"),
    "menu_combine": ("glyph", "⋈"),  # nœud papillon = symbole de jointure
    # Panneau « Sources » et actions multi-sources
    "add_source": ("glyph", "⊕"),
    "source_rename": ("glyph", "✎"),
    "source_output": ("glyph", "▶"),
    "source_delete": ("std", "SP_TrashIcon"),
    # Fichier / données
    "import_excel": ("std", "SP_DialogOpenButton"),
    "open_pipeline": ("std", "SP_DirOpenIcon"),
    "save_pipeline": ("std", "SP_DialogSaveButton"),
    "export_result": ("std", "SP_ArrowDown"),
    "generate_code": ("glyph", "</>"),
    # Transformations (clés = Step.kind)
    "change_type": ("glyph", "Aa"),
    "group_by": ("glyph", "Σ"),
    "filter_rows": ("glyph", "▼"),
    "filter_conditions": ("glyph", "▼"),   # même famille que le filtre v1
    "conditional_column": ("glyph", "∴"),  # « donc » mathématique (si→alors)
    "sort_rows": ("glyph", "⇅"),
    "drop_columns": ("glyph", "⊟"),
    "rename_column": ("glyph", "✎"),
    "replace_values": ("glyph", "⇄"),
    "handle_nulls": ("glyph", "∅"),
    "add_column": ("glyph", "⊞"),
    "split_column": ("glyph", "◫"),
    "merge_columns": ("glyph", "∪"),
    # ⊂ et non ✂ : les ciseaux prennent un rendu emoji coloré sous Windows.
    "extract_text": ("glyph", "⊂"),
    "text_transform": ("glyph", "aA"),
    "numeric_transform": ("glyph", "#"),
    "duplicate_column": ("glyph", "⧉"),
    "add_index_column": ("glyph", "№"),
    "reorder_columns": ("glyph", "↔"),
    "drop_duplicates": ("glyph", "≠"),
    "keep_rows": ("glyph", "↕"),
    "fill_direction": ("glyph", "⇓"),
    "merge": ("glyph", "⋈"),
    "append": ("glyph", "⊎"),  # union disjointe = empilement
    # Panneau « Étapes appliquées »
    "step_up": ("std", "SP_ArrowUp"),
    "step_down": ("std", "SP_ArrowDown"),
    "step_edit": ("glyph", "✎"),
    "step_delete": ("std", "SP_TrashIcon"),
    # Dialogue de code
    "copy_code": ("glyph", "⎘"),
}


def decorate(target, key: str, widget) -> None:
    """Applique l'icône de la table à une QAction ou un QAbstractButton.

    ``widget`` fournit le ``style()`` pour les icônes système. Si le
    ``StandardPixmap`` n'existe pas dans la version de Qt utilisée, le
    libellé reste nu (jamais de tofu ni de crash).
    """
    from .qt import QStyle  # import local : theme est chargé très tôt

    spec = ACTION_ICONS.get(key)
    if spec is None:
        return
    mode, value = spec
    if mode == "std":
        pixmap = getattr(QStyle.StandardPixmap, value, None)
        if pixmap is not None:
            target.setIcon(widget.style().standardIcon(pixmap))
        return
    target.setText(f"{value} {target.text()}")
