# -*- coding: utf-8 -*-
"""Tests DropColumnsStep, RenameColumnStep, SortRowsStep."""

import pytest
from pandas.testing import assert_frame_equal

from core.steps import DropColumnsStep, RenameColumnStep, SortRowsStep

from .conftest import exec_generated


# ---------------------------------------------------------------------------
# DropColumnsStep
# ---------------------------------------------------------------------------
def test_drop_applier(backend, df):
    out = backend.apply_step(DropColumnsStep(columns=["Montant HT", "Quantité"]), df)
    assert list(out.columns) == ["Produit", "Région", "Montant"]


def test_drop_missing_column_raises(backend, df):
    with pytest.raises(KeyError):
        backend.apply_step(DropColumnsStep(columns=["Inexistante"]), df)


def test_drop_codegen_matches(backend, df):
    step = DropColumnsStep(columns=["Montant HT"])
    code = backend.code_for(step, "df")
    assert_frame_equal(exec_generated(code, df), backend.apply_step(step, df))


def test_drop_validation():
    with pytest.raises(ValueError):
        DropColumnsStep(columns=[])


# ---------------------------------------------------------------------------
# RenameColumnStep
# ---------------------------------------------------------------------------
def test_rename_applier(backend, df):
    out = backend.apply_step(RenameColumnStep(old="Montant", new="CA"), df)
    assert "CA" in out.columns and "Montant" not in out.columns


def test_rename_missing_old_raises(backend, df):
    # df.rename ignorerait silencieusement : le backend doit lever.
    with pytest.raises(KeyError):
        backend.apply_step(RenameColumnStep(old="Inexistante", new="X"), df)


def test_rename_collision_raises(backend, df):
    with pytest.raises(ValueError):
        backend.apply_step(RenameColumnStep(old="Montant", new="Région"), df)


def test_rename_codegen_matches(backend, df):
    step = RenameColumnStep(old="Montant HT", new="HT")
    code = backend.code_for(step, "df")
    assert_frame_equal(exec_generated(code, df), backend.apply_step(step, df))


def test_rename_validation():
    with pytest.raises(ValueError):
        RenameColumnStep(old="Montant", new="")


# ---------------------------------------------------------------------------
# SortRowsStep
# ---------------------------------------------------------------------------
def test_sort_applier_desc(backend, df):
    out = backend.apply_step(SortRowsStep(by=["Montant"], ascending=[False]), df)
    assert list(out["Montant"]) == [50.0, 40.0, 30.0, 20.0, 10.0]
    assert list(out.index) == [0, 1, 2, 3, 4]  # index réinitialisé


def test_sort_applier_multi(backend, df):
    out = backend.apply_step(
        SortRowsStep(by=["Région", "Montant"], ascending=[True, False]), df
    )
    assert list(out["Région"])[:3] == ["Nord", "Nord", "Nord"]
    assert list(out["Montant"])[:3] == [50.0, 20.0, 10.0]


def test_sort_codegen_matches(backend, df):
    step = SortRowsStep(by=["Région", "Montant"], ascending=[True, False])
    code = backend.code_for(step, "df")
    assert_frame_equal(exec_generated(code, df), backend.apply_step(step, df))


def test_sort_validation():
    with pytest.raises(ValueError):
        SortRowsStep(by=[], ascending=[])
    with pytest.raises(ValueError):
        SortRowsStep(by=["A", "B"], ascending=[True])


def test_sort_label():
    step = SortRowsStep(by=["Montant", "Date"], ascending=[False, True])
    assert step.label() == "Trié : Montant ↓, Date ↑"
