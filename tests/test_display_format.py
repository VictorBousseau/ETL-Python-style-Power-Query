# -*- coding: utf-8 -*-
"""Tests du formatage d'affichage des flottants (PreviewTableModel).

Contrat verrouillé ici : le formatage est PUREMENT visuel — les données
du TablePreview et le code généré par le pipeline ne changent jamais,
quel que soit le réglage de décimales.
"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from core.backend import TablePreview
from ui.qt import QApplication, Qt
from ui.table_model import PreviewTableModel


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def model(qapp) -> PreviewTableModel:
    preview = TablePreview(
        columns=["Montant", "Moyenne", "Quantité", "Nom"],
        dtypes=["float64", "Float64", "Int64", "str"],  # Float64 = nullable
        rows=[(266.954, 12.5, 39, "abc"), (None, None, None, None)],
        total_rows=2,
    )
    m = PreviewTableModel()
    m.set_preview(preview)
    return m


def _display(model, row, col):
    return model.data(model.index(row, col), Qt.ItemDataRole.DisplayRole)


def test_float_formatted_at_default_precision(model):
    assert model.decimals == 2
    assert _display(model, 0, 0) == "266.95"
    assert _display(model, 0, 1) == "12.50"  # Float64 nullable aussi


def test_na_stays_empty_never_nan_nor_zero(model):
    for col in range(4):
        assert _display(model, 1, col) == ""
    model.set_decimals(0)
    assert _display(model, 1, 0) == ""  # pas "0" après changement de réglage


def test_non_float_columns_untouched(model):
    assert _display(model, 0, 2) == "39"    # Int64 : rendu entier inchangé
    assert _display(model, 0, 3) == "abc"   # texte inchangé


def test_set_decimals_changes_display_only(model):
    model.set_decimals(4)
    assert _display(model, 0, 0) == "266.9540"
    # Les données réelles du preview ne sont JAMAIS touchées.
    assert model.preview.rows[0][0] == 266.954
    # Tooltip : valeur complète non formatée.
    assert model.data(model.index(0, 0), Qt.ItemDataRole.ToolTipRole) == "266.954"


def test_generated_code_immune_to_display_setting(qapp, backend, df, tmp_path):
    """Le réglage d'affichage ne touche jamais le code généré (contrat)."""
    from ui.main_window import MainWindow

    path = tmp_path / "src.xlsx"
    df.to_excel(path, index=False)
    window = MainWindow()
    window.load_file(str(path))
    code_before = window.pipeline.generate_code()

    window._decimals_spin.setValue(5)  # passe par le vrai contrôle UI
    assert window.model.decimals == 5
    assert window.pipeline.generate_code() == code_before
