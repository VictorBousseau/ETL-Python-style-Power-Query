# -*- coding: utf-8 -*-
"""Tests HandleNullsStep."""

import pytest
from pandas.testing import assert_frame_equal

from core.steps import HandleNullsStep

from .conftest import exec_generated


def test_drop_rows_subset(backend, df):
    out = backend.apply_step(HandleNullsStep(mode="drop_rows", columns=["Quantité"]), df)
    assert len(out) == 3
    assert out["Quantité"].notna().all()
    assert list(out.index) == [0, 1, 2]


def test_drop_rows_all_columns(backend, df):
    # columns vide = toutes les colonnes (Produit et Quantité ont des NA).
    out = backend.apply_step(HandleNullsStep(mode="drop_rows"), df)
    assert len(out) == 2


def test_fill_value(backend, df):
    out = backend.apply_step(
        HandleNullsStep(mode="fill_value", columns=["Quantité"], value=0.0), df
    )
    assert out["Quantité"].isna().sum() == 0
    assert list(out["Quantité"]) == [1.0, 0.0, 3.0, 4.0, 0.0]


def test_fill_mean(backend, df):
    out = backend.apply_step(HandleNullsStep(mode="fill_mean", columns=["Quantité"]), df)
    assert list(out["Quantité"]) == [1.0, 8.0 / 3, 3.0, 4.0, 8.0 / 3]


def test_fill_mean_on_text_raises(backend, df):
    with pytest.raises(Exception):
        backend.apply_step(HandleNullsStep(mode="fill_mean", columns=["Produit"]), df)


def test_ffill(backend, df):
    out = backend.apply_step(HandleNullsStep(mode="ffill", columns=["Quantité"]), df)
    assert list(out["Quantité"]) == [1.0, 1.0, 3.0, 4.0, 4.0]


def test_codegen_matches(backend, df):
    for step in (
        HandleNullsStep(mode="drop_rows", columns=["Quantité", "Produit"]),
        HandleNullsStep(mode="drop_rows"),
        HandleNullsStep(mode="fill_value", columns=["Quantité"], value=0.0),
        HandleNullsStep(mode="fill_median", columns=["Quantité", "Montant"]),
        HandleNullsStep(mode="bfill", columns=["Produit"]),
    ):
        code = backend.code_for(step, "df")
        assert_frame_equal(exec_generated(code, df), backend.apply_step(step, df))


def test_multicolumn_fill_generates_one_line_per_column(backend):
    step = HandleNullsStep(mode="fill_value", columns=["A", "B"], value=0)
    code = backend.code_for(step, "df")
    assert code.count("\n") == 1  # deux lignes
    assert "df['A'] = df['A'].fillna(0)" in code
    assert "df['B'] = df['B'].fillna(0)" in code


def test_validation():
    with pytest.raises(ValueError):
        HandleNullsStep(mode="interpolate", columns=["A"])
    with pytest.raises(ValueError):
        HandleNullsStep(mode="fill_mean")  # colonnes explicites requises
    with pytest.raises(ValueError):
        HandleNullsStep(mode="fill_value", columns=["A"])  # valeur requise
