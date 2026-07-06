# -*- coding: utf-8 -*-
"""Tests AddColumnStep (builder guidé, sans eval)."""

import pytest
from pandas.testing import assert_frame_equal

from core.steps import AddColumnStep

from .conftest import exec_generated


def test_column_op_column(backend, df):
    step = AddColumnStep(new_column="TVA", left="Montant", op="-", right_column="Montant HT")
    out = backend.apply_step(step, df)
    assert list(out["TVA"]) == [2.0, 4.0, 6.0, 8.0, 10.0]
    assert list(out.columns)[-1] == "TVA"


def test_column_op_constant(backend, df):
    step = AddColumnStep(new_column="Double", left="Montant", op="*", right_value=2)
    out = backend.apply_step(step, df)
    assert list(out["Double"]) == [20.0, 40.0, 60.0, 80.0, 100.0]


def test_concat_columns_na_propagates(backend, df):
    # Produit contient un None : le résultat doit être NA, PAS "nanSud".
    step = AddColumnStep(new_column="Clé", left="Produit", op="concat", right_column="Région")
    out = backend.apply_step(step, df)
    assert out["Clé"].iloc[0] == "ANord"
    assert out["Clé"].isna().iloc[3]
    assert not out["Clé"].astype("object").eq("nanSud").any()


def test_concat_with_text_constant(backend, df):
    step = AddColumnStep(new_column="Aff", left="Région", op="concat", right_value=" (zone)")
    out = backend.apply_step(step, df)
    assert out["Aff"].iloc[0] == "Nord (zone)"


def test_concat_with_non_text_constant(backend, df):
    # Constante non-texte : convertie en str explicitement.
    step = AddColumnStep(new_column="V", left="Région", op="concat", right_value=2)
    out = backend.apply_step(step, df)
    assert out["V"].iloc[0] == "Nord2"


def test_codegen_matches(backend, df):
    for step in (
        AddColumnStep(new_column="TVA", left="Montant", op="-", right_column="Montant HT"),
        AddColumnStep(new_column="Ratio", left="Montant", op="/", right_value=100),
        AddColumnStep(new_column="Clé", left="Produit", op="concat", right_column="Région"),
        AddColumnStep(new_column="Aff", left="Région", op="concat", right_value=" ok"),
    ):
        code = backend.code_for(step, "df")
        assert_frame_equal(exec_generated(code, df), backend.apply_step(step, df))


def test_concat_code_has_explicit_conversion_comment(backend):
    step = AddColumnStep(new_column="X", left="A", op="concat", right_column="B")
    code = backend.code_for(step, "df")
    assert ".astype('string')" in code
    assert "les NA restent NA" in code


def test_does_not_mutate_input(backend, df):
    before = df.copy()
    backend.apply_step(
        AddColumnStep(new_column="X", left="Montant", op="+", right_value=1), df
    )
    assert_frame_equal(df, before)


def test_validation():
    with pytest.raises(ValueError):
        AddColumnStep(new_column="", left="A", op="+", right_value=1)
    with pytest.raises(ValueError):
        AddColumnStep(new_column="X", left="A", op="@", right_value=1)
    with pytest.raises(ValueError):
        AddColumnStep(new_column="X", left="A", op="+")  # aucun opérande droit
    with pytest.raises(ValueError):
        AddColumnStep(new_column="X", left="A", op="+", right_column="B", right_value=1)


def test_label():
    step = AddColumnStep(new_column="Marge", left="PV", op="-", right_column="PA")
    assert step.label() == "Colonne ajoutée : Marge = PV - PA"
    step = AddColumnStep(new_column="Clé", left="A", op="concat", right_value="-fin")
    assert step.label() == "Colonne ajoutée : Clé = concat(A, '-fin')"
