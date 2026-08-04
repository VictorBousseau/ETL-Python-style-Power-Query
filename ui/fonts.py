"""Chargement de la police d'application (Inter).

Premier asset bundlé du projet (licence SIL Open Font, redistribuable —
voir ``assets/fonts/Inter-LICENSE.txt``). Chargé au démarrage AVANT la
création de la fenêtre, dans les deux chemins de ``main.py`` (normal et
``--selftest``).

Robustesse : si les ``.ttf`` sont absents ou corrompus, on retombe
SILENCIEUSEMENT sur la police système (Segoe UI) — l'application ne
crashe jamais pour une histoire de police (log discret, pas de popup).
"""

from __future__ import annotations

import sys
from pathlib import Path

from .qt import QFont, QFontDatabase

#: Famille cible et graisses embarquées.
FONT_FAMILY = "Inter"
_FONT_FILES = (
    "Inter-Regular.ttf",
    "Inter-Medium.ttf",
    "Inter-SemiBold.ttf",
    "Inter-Bold.ttf",
)
#: Taille de base (pt). ~13 px à 96 DPI sous Windows.
BASE_POINT_SIZE = 10


def _fonts_dir() -> Path:
    """Dossier des polices, en dev comme dans l'exe gelé (PyInstaller
    extrait les ``datas`` sous ``sys._MEIPASS``)."""
    if getattr(sys, "frozen", False):
        base = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    else:
        base = Path(__file__).resolve().parent.parent
    return base / "assets" / "fonts"


def load_application_font(app) -> bool:
    """Charge Inter et l'applique comme police par défaut de l'app.

    Retourne ``True`` si la famille « Inter » est disponible après
    chargement (prouvable via ``QFontDatabase``), ``False`` si on est
    retombé sur la police système. Ne lève jamais.
    """
    directory = _fonts_dir()
    loaded_any = False
    for name in _FONT_FILES:
        path = directory / name
        try:
            if path.exists() and QFontDatabase.addApplicationFont(str(path)) != -1:
                loaded_any = True
        except Exception:  # binding capricieux, fichier corrompu…
            pass

    # Preuve indépendante du succès : la famille est-elle enregistrée ?
    available = FONT_FAMILY in QFontDatabase.families()
    if loaded_any and available:
        font = QFont(FONT_FAMILY, BASE_POINT_SIZE)
        font.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
        app.setFont(font)
        return True

    # Fallback silencieux : police système, log discret (pas de popup).
    print("[PyQuery] Police Inter indisponible — repli sur la police système.",
          file=sys.stderr)
    return False
