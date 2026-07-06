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
    spacing: 4px;
    padding: 3px 4px;
}
QToolBar QToolButton {
    padding: 4px 8px;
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
"""


def apply_theme(app) -> None:
    """Applique la feuille de style à l'application (une seule fois)."""
    app.setStyleSheet(STYLE)
