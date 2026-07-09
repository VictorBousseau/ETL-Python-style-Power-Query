"""Feuille de style centralisée de PyQuery.

Point d'entrée UNIQUE du style : tout ajustement visuel passe par la
chaîne :data:`STYLE` (appliquée une fois dans ``main.py``), jamais par
des ``setStyleSheet`` dispersés dans les widgets. La QSS est embarquée
en constante Python plutôt qu'en fichier ``.qss`` pour ne rien avoir à
bundler dans le spec PyInstaller.

Philosophie : on peaufine le rendu natif Windows (espacements,
hiérarchie), on ne le remplace pas — pas de thème coloré custom.
"""

STYLE = """
/* --- Barre d'outils : un peu d'air entre les boutons ------------------ */
QToolBar {
    spacing: 3px;
    padding: 3px 4px;
}
QToolBar QToolButton {
    padding: 4px 6px;
}

/* --- Grille : respiration verticale dans les cellules ------------------ */
QTableView::item {
    padding: 2px 6px;
}

/* --- Panneau « Étapes appliquées » ------------------------------------- */
QListWidget::item {
    padding: 4px 4px;
}

/* --- Barre d'état -------------------------------------------------------- */
QStatusBar {
    padding: 2px 8px;
}
QStatusBar QLabel {
    margin: 1px 6px;
}

/* --- Notes discrètes dans les dialogues (setObjectName("hint")) --------- */
QLabel#hint {
    color: #6a6a6a;
}

/* --- Panneau d'exploration : bandeau « lecture seule » ------------------ */
/* Fond bleu doux + italique : signale d'un coup d'œil qu'on OBSERVE (on ne
   transforme pas). Contraste voulu avec le panneau « Étapes appliquées ». */
QLabel#exploreBanner {
    background: #eaf2fb;
    color: #2b5c94;
    border: 1px solid #cfe0f3;
    border-radius: 3px;
    padding: 4px 8px;
    font-style: italic;
}

/* Séparateur « → Agir » : vert, pour distinguer les boutons qui CRÉENT
   une étape des affichages d'exploration au-dessus. */
QLabel#actLabel {
    color: #2e7d32;
    font-weight: bold;
    padding: 2px 0;
}

/* Boutons de choix d'une valeur fréquente (filtre colonne == valeur). */
QPushButton#valuePick {
    text-align: left;
    padding: 2px 8px;
    color: #2b5c94;
}
"""


def apply_theme(app) -> None:
    """Applique la feuille de style à l'application (une seule fois)."""
    app.setStyleSheet(STYLE)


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
