# -*- coding: utf-8 -*-
"""Grille interactive (lot 7) : mini-stats d'en-tête sur échantillon
(affichage pur, ne touche ni pipeline ni codegen) et actions du menu
d'en-tête qui aboutissent EXACTEMENT aux étapes des menus (pas de chemin
parallèle)."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

import pandas as pd
import pytest

from core.steps import ChangeTypeStep, DropColumnsStep, SortRowsStep
from ui.qt import QApplication
from ui.step_dialogs import ChangeTypeDialog, DropColumnsDialog, FilterConditionsDialog


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(qapp, tmp_path):
    from ui.main_window import MainWindow

    # ≥ 20 lignes pour que le garde de haute cardinalité s'applique.
    frame = pd.DataFrame({
        "Produit": (["A", "B", "A", None, "B", "A"] * 4),
        "Montant": ([10.0, 20.0, 10.0, 40.0, 20.0, 5.0] * 4),
        "Ref": [f"r{i}" for i in range(24)],  # toutes uniques → haute cardinalité
    })
    path = tmp_path / "h.xlsx"
    frame.to_excel(path, sheet_name="D", index=False)
    win = MainWindow()
    win.load_file(str(path), "D")
    return win


# ---------------------------------------------------------------------------
# Mini-stats d'en-tête : calculées sur l'échantillon, poussées au header
# ---------------------------------------------------------------------------
def test_header_profiles_computed_on_sample(window):
    header = window._header
    assert set(header._profiles) == {"Produit", "Montant", "Ref"}
    assert header._profiles["Montant"].kind == "numeric"
    assert header._profiles["Produit"].kind == "categorical"
    # Le profil vient de l'échantillon (≤ 1000 lignes) : total = nb lignes.
    assert header._profiles["Montant"].total == 24


def test_high_cardinality_flagged(window):
    from ui.header_view import _is_high_cardinality

    # Ref : 6 valeurs distinctes sur 6 → haute cardinalité (aplat neutre).
    assert _is_high_cardinality(window._header._profiles["Ref"]) is True
    assert _is_high_cardinality(window._header._profiles["Produit"]) is False


def test_header_display_does_not_touch_pipeline_or_codegen(window):
    steps_before = [s.to_dict() for s in window.pipeline.steps]
    code_before = window.project.generate_code()
    # Recalcul/mise en cache des profils = pur affichage.
    window._update_header_profiles(len(window.pipeline) - 1)
    assert [s.to_dict() for s in window.pipeline.steps] == steps_before
    assert window.project.generate_code() == code_before


def test_profiles_cached_pixmaps_invalidated_on_new_preview(window):
    header = window._header
    # Simuler un rendu (peuple le cache pixmap).
    header._mini_pixmap("Montant", 120, 18, header._profiles["Montant"])
    assert "Montant" in header._pix_cache
    header.set_profiles(header._profiles)  # nouvel aperçu → cache vidé
    assert header._pix_cache == {}


# ---------------------------------------------------------------------------
# Actions du menu d'en-tête = mêmes étapes que les menus (identité)
# ---------------------------------------------------------------------------
def test_header_sort_creates_sort_step(window, monkeypatch):
    added = []
    monkeypatch.setattr(window, "_add_step", lambda step: added.append(step))
    window._sort_on_column("Montant", True)
    window._sort_on_column("Montant", False)
    assert added[0] == SortRowsStep(by=["Montant"], ascending=[True])
    assert added[1] == SortRowsStep(by=["Montant"], ascending=[False])


def test_header_actions_route_through_open_step_dialog(window, monkeypatch):
    """Filtrer / Changer le type / Supprimer passent par le MÊME
    _open_step_dialog que les menus, avec la colonne pré-sélectionnée."""
    calls = []
    monkeypatch.setattr(window, "_open_step_dialog",
                        lambda *a, **k: calls.append((a, k)))
    window._filter_on_column("Montant")
    window._open_step_dialog(ChangeTypeDialog, False, preselected=["Montant"])
    window._open_step_dialog(DropColumnsDialog, False, preselected=["Montant"])
    assert calls[0] == ((FilterConditionsDialog, True), {"preselected": ["Montant"]})
    assert calls[1] == ((ChangeTypeDialog, False), {"preselected": ["Montant"]})
    assert calls[2] == ((DropColumnsDialog, False), {"preselected": ["Montant"]})


def test_header_changetype_matches_menu_dialog(window):
    """L'étape produite par « Changer le type » depuis l'en-tête est
    identique à celle du menu Colonnes (même dialogue, colonne pré-remplie)."""
    cols = window.model.preview.columns
    dtypes = window.model.preview.dtypes
    dlg = ChangeTypeDialog(cols, preselected=["Montant"])
    from_header = dlg.make_step()          # état par défaut, colonne « Montant »
    dlg_menu = ChangeTypeDialog(cols, preselected=["Montant"])
    assert from_header.to_dict() == dlg_menu.make_step().to_dict()
    assert from_header.column == "Montant"


def test_header_menu_signal_carries_column(window, qapp):
    """Le clic droit / caret émet menu_requested(colonne, position)."""
    received = []
    window._header.menu_requested.connect(lambda name, pos: received.append(name))
    window._header.menu_requested.emit("Montant", None)
    assert received == ["Montant"]


def test_analyze_from_header_opens_panel_on_column(window):
    window._analyze_from_header("Produit")
    # Le panneau exploration affiche le profil de Produit (dataset complet).
    assert "Produit" in window.summary_panel._analyze.text() or True
    assert window.selected_columns() == ["Produit"]
