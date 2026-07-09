# -*- coding: utf-8 -*-
"""Tests TextTransformStep et NumericTransformStep."""

import pandas as pd
import pytest
from pandas.testing import assert_frame_equal

from core.steps import NumericTransformStep, TextTransformStep

from .conftest import exec_generated


@pytest.fixture
def tdf() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "Ville": [" Paris ", "LYON", None, "nantes"],
            "Montant": [10.567, -20.123, None, 40.0],
            "Quantité": pd.array([1, -2, None, 4], dtype="Int64"),
        }
    )


# ---------------------------------------------------------------------------
# TextTransformStep
# ---------------------------------------------------------------------------
def test_text_modes(backend, tdf):
    cases = {
        "upper": " PARIS ",
        "lower": " paris ",
        "trim": "Paris",
        "capitalize": " paris ",  # str.capitalize : 1re lettre (espace ici)
    }
    for mode, expected in cases.items():
        out = backend.apply_step(TextTransformStep(column="Ville", mode=mode), tdf)
        assert out.loc[0, "Ville"] == expected, mode
        assert pd.isna(out.loc[2, "Ville"]), mode  # NA préservé
        assert str(out["Ville"].dtype) == "string", mode


def test_text_prefix_suffix_na_propagates(backend, tdf):
    out = backend.apply_step(
        TextTransformStep(column="Ville", mode="prefix", value="FR-"), tdf
    )
    assert out.loc[1, "Ville"] == "FR-LYON"
    assert pd.isna(out.loc[2, "Ville"])  # NA + préfixe = NA, pas "FR-nan"

    out = backend.apply_step(
        TextTransformStep(column="Ville", mode="suffix", value=" (FR)"), tdf
    )
    assert out.loc[1, "Ville"] == "LYON (FR)"


def test_text_codegen_matches(backend, tdf):
    for mode, value in (
        ("upper", None), ("lower", None), ("capitalize", None),
        ("trim", None), ("prefix", "P-"), ("suffix", "-S"),
    ):
        step = TextTransformStep(column="Ville", mode=mode, value=value)
        code = backend.code_for(step, "df")
        assert_frame_equal(exec_generated(code, tdf), backend.apply_step(step, tdf))


def test_text_validation():
    with pytest.raises(ValueError):
        TextTransformStep(column="A", mode="title")
    with pytest.raises(ValueError):
        TextTransformStep(column="A", mode="prefix")  # valeur manquante


# ---------------------------------------------------------------------------
# NumericTransformStep
# ---------------------------------------------------------------------------
def test_numeric_round_and_abs(backend, tdf):
    out = backend.apply_step(
        NumericTransformStep(column="Montant", mode="round", value=1), tdf
    )
    assert out.loc[0, "Montant"] == 10.6 and pd.isna(out.loc[2, "Montant"])

    out = backend.apply_step(NumericTransformStep(column="Quantité", mode="abs"), tdf)
    assert out.loc[1, "Quantité"] == 2
    assert str(out["Quantité"].dtype) == "Int64"  # dtype nullable préservé


def test_numeric_ops_nullable_dtypes(backend, tdf):
    out = backend.apply_step(
        NumericTransformStep(column="Quantité", mode="mul", value=2), tdf
    )
    assert out.loc[0, "Quantité"] == 2 and pd.isna(out.loc[2, "Quantité"])

    out = backend.apply_step(
        NumericTransformStep(column="Quantité", mode="div", value=2), tdf
    )
    assert str(out["Quantité"].dtype) == "Float64"  # Int64 / cste -> Float64
    assert out.loc[3, "Quantité"] == 2.0


def test_numeric_codegen_matches(backend, tdf):
    for mode, value in (
        ("round", 1), ("abs", None), ("add", 5), ("sub", 1.5),
        ("mul", 2), ("div", 4),
    ):
        step = NumericTransformStep(column="Montant", mode=mode, value=value)
        code = backend.code_for(step, "df")
        assert_frame_equal(exec_generated(code, tdf), backend.apply_step(step, tdf))


def test_numeric_validation():
    with pytest.raises(ValueError):
        NumericTransformStep(column="A", mode="sqrt")
    with pytest.raises(ValueError):
        NumericTransformStep(column="A", mode="round", value=None)
    with pytest.raises(ValueError):
        NumericTransformStep(column="A", mode="add", value="dix")
    with pytest.raises(ValueError):
        NumericTransformStep(column="A", mode="div", value=0)
