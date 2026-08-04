# -*- coding: utf-8 -*-
"""Passe visuelle (lot 6) : chargement de la police, système de tokens,
bascule de thème et persistance. Purement présentation — aucun test de
logique métier ici."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

import pytest

from ui.qt import QApplication, QFontDatabase, QSettings
from ui import theme


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def _restore_light(qapp):
    """Chaque test repart et se termine en thème clair."""
    theme.apply_theme(qapp, "light")
    yield
    theme.apply_theme(qapp, "light")


# ---------------------------------------------------------------------------
# Police Inter
# ---------------------------------------------------------------------------
def test_font_loads_in_dev(qapp):
    from ui.fonts import FONT_FAMILY, load_application_font

    ok = load_application_font(qapp)
    assert ok is True
    assert FONT_FAMILY in QFontDatabase.families()
    assert qapp.font().family() == FONT_FAMILY


# ---------------------------------------------------------------------------
# Tokens & QSS
# ---------------------------------------------------------------------------
def test_both_palettes_share_keys():
    assert set(theme.LIGHT) == set(theme.DARK)  # QSS unique pour les deux


def test_build_qss_has_no_unresolved_token():
    for name, tokens in theme.THEMES.items():
        qss = theme.build_qss(tokens)
        assert "$" not in qss, f"token non résolu dans {name}"
        assert tokens["accent"] in qss


def test_apply_theme_switches_active_palette(qapp):
    theme.apply_theme(qapp, "dark")
    assert theme.active_theme() == "dark"
    assert theme.chart_palette()["bar"] == theme.DARK["chart_bar"]
    theme.apply_theme(qapp, "light")
    assert theme.active_theme() == "light"
    assert theme.chart_palette()["bar"] == theme.LIGHT["chart_bar"]


def test_unknown_theme_falls_back_to_default(qapp):
    assert theme.apply_theme(qapp, "fuchsia") == theme.DEFAULT_THEME


def test_grid_selection_is_pale_not_full_accent():
    # Ajustement validé : sélection de grille en accent PÂLE, texte foncé.
    assert theme.LIGHT["grid_sel_bg"] != theme.LIGHT["accent"]
    assert theme.LIGHT["grid_sel_fg"] == theme.LIGHT["text"]


def test_error_tokens_exist_for_both_themes():
    for tokens in (theme.LIGHT, theme.DARK):
        assert tokens["error_bg"] and tokens["error_fg"]


# ---------------------------------------------------------------------------
# Bascule + persistance (QSettings isolé dans un .ini temporaire)
# ---------------------------------------------------------------------------
@pytest.fixture
def isolated_settings(tmp_path):
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope,
                      str(tmp_path))
    yield
    QSettings().clear()


def test_toggle_updates_theme_and_persists(qapp, isolated_settings):
    from ui.main_window import MainWindow

    win = MainWindow()
    assert theme.active_theme() == "light"
    win._toggle_dark_theme(True)
    assert theme.active_theme() == "dark"
    assert QSettings().value("theme") == "dark"    # persisté
    win._toggle_dark_theme(False)
    assert theme.active_theme() == "light"
    assert QSettings().value("theme") == "light"


def test_dark_action_present(qapp, isolated_settings):
    from ui.main_window import MainWindow

    win = MainWindow()
    assert win._dark_action.isCheckable()
    assert win._dark_action.text() == "Mode sombre"
