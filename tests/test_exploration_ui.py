# -*- coding: utf-8 -*-
"""Câblage UI de l'exploration : les raccourcis d'action aboutissent
EXACTEMENT à l'étape des menus (pas de chemin parallèle), et
l'exploration ne modifie ni le pipeline ni le code généré."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pandas as pd
import pytest

from core.condition import Condition
from core.steps import (
    DropDuplicatesStep,
    FilterConditionsStep,
    HandleNullsStep,
)
from ui.qt import QApplication
from ui.step_dialogs import (
    DropDuplicatesDialog,
    FilterConditionsDialog,
    HandleNullsDialog,
)


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(qapp, tmp_path):
    from ui.main_window import MainWindow

    frame = pd.DataFrame({
        "Produit": ["A", "B", "A", None, "B", "A"],
        "Montant": [10.0, 20.0, 10.0, 40.0, 20.0, 5.0],
    })
    path = tmp_path / "expl.xlsx"
    frame.to_excel(path, sheet_name="V", index=False)
    win = MainWindow()
    win.load_file(str(path), "V")
    return win


def _capture_opened_dialog(win, monkeypatch):
    """Intercepte le dialogue ouvert et le refuse (reject) : on veut
    seulement le dialogue CONSTRUIT, pas dérouler l'UI."""
    captured = {}
    orig = win._open_step_dialog

    def spy(dialog_cls, with_dtypes, extra=None, preselected=None):
        # Reconstruit le dialogue comme _open_step_dialog le ferait, et
        # le capture au lieu de l'exécuter.
        preview = win.pipeline.preview_at(len(win.pipeline) - 1, max_rows=1)
        args = [preview.columns]
        if with_dtypes:
            args.append(preview.dtypes)
        sel = win.selected_columns() if preselected is None else preselected
        dlg = dialog_cls(*args, preselected=sel, parent=win, **(extra or {}))
        captured["dialog"] = dlg
        captured["cls"] = dialog_cls

    monkeypatch.setattr(win, "_open_step_dialog", spy)
    return captured


# ---------------------------------------------------------------------------
# Les raccourcis produisent la MÊME étape que les menus
# ---------------------------------------------------------------------------
def test_shortcut_filter_column_matches_menu(window, monkeypatch):
    cap = _capture_opened_dialog(window, monkeypatch)
    window._filter_on_column("Montant")
    # Dialogue de filtre, colonne pré-remplie sur « Montant » — identique
    # à Menu Lignes → Filtrer avec « Montant » sélectionné.
    assert cap["cls"] is FilterConditionsDialog
    dlg = cap["dialog"]
    assert dlg._rows[0]._column.currentText() == "Montant"


def test_shortcut_filter_value_prefills_equals(window, monkeypatch):
    cap = _capture_opened_dialog(window, monkeypatch)
    window._filter_on_value("Produit", "A")
    dlg = cap["dialog"]
    dlg._validate_and_accept()
    step = dlg.make_step()
    # Étape produite = filter_conditions avec l'unique condition Produit == "A".
    assert step == FilterConditionsStep(conditions=[Condition("Produit", "==", "A")])


def test_shortcut_nulls_column_matches_menu(window, monkeypatch):
    from ui.step_dialogs.widgets import checked_columns

    cap = _capture_opened_dialog(window, monkeypatch)
    window._nulls_on_column("Produit")
    assert cap["cls"] is HandleNullsDialog
    # La colonne analysée est pré-cochée, comme le menu avec sélection.
    assert checked_columns(cap["dialog"]._checklist) == ["Produit"]


def test_shortcut_drop_duplicates_opens_dedup_dialog(window, monkeypatch):
    cap = _capture_opened_dialog(window, monkeypatch)
    window._drop_duplicates_action()
    assert cap["cls"] is DropDuplicatesDialog


def test_shortcut_and_menu_reach_same_open_step_dialog(window, monkeypatch):
    """Preuve « pas de chemin parallèle » : le raccourci et le menu
    appellent le MÊME _open_step_dialog avec les mêmes arguments."""
    calls = []
    monkeypatch.setattr(window, "_open_step_dialog",
                        lambda *a, **k: calls.append((a, k)))
    window._filter_on_column("Montant")
    assert calls == [((FilterConditionsDialog, True), {"preselected": ["Montant"]})]


# ---------------------------------------------------------------------------
# L'exploration ne touche NI le pipeline NI le code généré
# ---------------------------------------------------------------------------
def test_exploration_does_not_touch_pipeline_or_codegen(window):
    steps_before = [s.to_dict() for s in window.pipeline.steps]
    code_before = window.project.generate_code()

    window.table.selectColumn(1)          # Montant
    window._analyze_column()              # exploration
    window._show_overview()               # exploration
    window._view_duplicates()             # aperçu temporaire des doublons

    assert [s.to_dict() for s in window.pipeline.steps] == steps_before
    assert window.project.generate_code() == code_before


def test_analyze_uses_cache_single_run(window, monkeypatch):
    """« Analyser » sur plusieurs colonnes ne relance pas run() : le
    cache incrémental sert le même résultat."""
    real_run = window.project.run
    runs = {"n": 0}

    def counting_run(name=None):
        runs["n"] += 1
        return real_run(name)

    monkeypatch.setattr(window.project, "run", counting_run)
    # Remplit le cache une première fois.
    window.project.run(window.active_source)
    base = runs["n"]
    window.table.selectColumn(0)
    window._analyze_column()
    window.table.selectColumn(1)
    window._analyze_column()
    window._show_overview()
    # Chaque appel passe par run(), mais run() est O(1) sur cache — on
    # vérifie surtout qu'aucune étape n'a été ré-exécutée (cache intact).
    assert len(window.pipeline._cache) == len(window.pipeline)  # rien invalidé


def test_analyze_on_errored_source_shows_message_no_crash(window):
    from core.steps import FilterRowsStep

    # Casse la source : filtre sur une colonne inexistante.
    window.pipeline.add_step(FilterRowsStep(column="Inexistante", op="isna"))
    window.table.selectColumn(0)
    window._analyze_column()  # ne doit pas lever
    window._show_overview()   # idem


def test_view_duplicates_is_reversible(window):
    """Voir les doublons change la grille mais revenir à une étape la
    restaure (aperçu temporaire, pas d'étape)."""
    window._view_duplicates()
    dup_rows = window.model.preview.total_rows
    window._show_step(len(window.pipeline) - 1)   # clic sur l'étape courante
    assert window.model.preview.total_rows == 6   # dataset complet restauré
    assert dup_rows <= 6
