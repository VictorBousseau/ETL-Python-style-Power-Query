# -*- coding: utf-8 -*-
"""Tests FilterRowsStep et ReplaceValuesStep."""

import pytest
from pandas.testing import assert_frame_equal

from core.steps import FilterRowsStep, ReplaceValuesStep

from .conftest import exec_generated


# ---------------------------------------------------------------------------
# FilterRowsStep — applier
# ---------------------------------------------------------------------------
def test_filter_numeric_comparison(backend, df):
    out = backend.apply_step(FilterRowsStep(column="Montant", op=">", value=25.0), df)
    assert list(out["Montant"]) == [30.0, 40.0, 50.0]
    assert list(out.index) == [0, 1, 2]  # index réinitialisé


def test_filter_equality_on_text(backend, df):
    out = backend.apply_step(FilterRowsStep(column="Région", op="==", value="Sud"), df)
    assert len(out) == 2


def test_filter_contains_excludes_na(backend, df):
    # Produit contient un None : il ne doit PAS apparaître (na=False).
    out = backend.apply_step(FilterRowsStep(column="Produit", op="contains", value="A"), df)
    assert list(out["Produit"]) == ["A", "A"]


def test_filter_not_contains_keeps_na(backend, df):
    # Sémantique documentée : un NA « ne contient pas » la valeur → conservé.
    out = backend.apply_step(
        FilterRowsStep(column="Produit", op="not_contains", value="A"), df
    )
    assert len(out) == 3  # B, None, B


def test_filter_isna_notna(backend, df):
    assert len(backend.apply_step(FilterRowsStep(column="Quantité", op="isna"), df)) == 2
    assert len(backend.apply_step(FilterRowsStep(column="Quantité", op="notna"), df)) == 3


def test_filter_codegen_matches(backend, df):
    for step in (
        FilterRowsStep(column="Montant", op=">=", value=30.0),
        FilterRowsStep(column="Région", op="!=", value="Nord"),
        FilterRowsStep(column="Produit", op="contains", value="A"),
        FilterRowsStep(column="Produit", op="not_contains", value="A"),
        FilterRowsStep(column="Produit", op="startswith", value="B"),
        FilterRowsStep(column="Quantité", op="isna"),
    ):
        code = backend.code_for(step, "df")
        assert_frame_equal(exec_generated(code, df), backend.apply_step(step, df))


def test_filter_validation():
    with pytest.raises(ValueError):
        FilterRowsStep(column="Montant", op="between", value=1)
    with pytest.raises(ValueError):
        FilterRowsStep(column="Montant", op=">")  # valeur manquante


def test_filter_label():
    step = FilterRowsStep(column="Produit", op="contains", value="HDMI")
    assert step.label() == "Filtré : Produit contient 'HDMI'"


# ---------------------------------------------------------------------------
# ReplaceValuesStep
# ---------------------------------------------------------------------------
def test_replace_text(backend, df):
    out = backend.apply_step(
        ReplaceValuesStep(column="Région", old_value="Nord", new_value="N"), df
    )
    assert list(out["Région"]) == ["N", "N", "Sud", "Sud", "N"]


def test_replace_numeric(backend, df):
    out = backend.apply_step(
        ReplaceValuesStep(column="Montant", old_value=10.0, new_value=0.0), df
    )
    assert out["Montant"].iloc[0] == 0.0


def test_replace_only_target_column(backend, df):
    # « Sud » existe aussi dans Région : seule la colonne visée change.
    out = backend.apply_step(
        ReplaceValuesStep(column="Produit", old_value="B", new_value="Sud"), df
    )
    assert list(out["Région"]) == list(df["Région"])


def test_replace_does_not_mutate_input(backend, df):
    before = df.copy()
    backend.apply_step(
        ReplaceValuesStep(column="Région", old_value="Nord", new_value="N"), df
    )
    assert_frame_equal(df, before)


def test_replace_codegen_matches(backend, df):
    step = ReplaceValuesStep(column="Région", old_value="Nord", new_value="N")
    code = backend.code_for(step, "df")
    assert_frame_equal(exec_generated(code, df), backend.apply_step(step, df))
