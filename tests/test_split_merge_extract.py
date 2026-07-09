# -*- coding: utf-8 -*-
"""Tests SplitColumnStep, MergeColumnsStep, ExtractTextStep."""

import pandas as pd
import pytest
from pandas.testing import assert_frame_equal

from core.steps import ExtractTextStep, MergeColumnsStep, SplitColumnStep

from .conftest import exec_generated


@pytest.fixture
def tdf() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "Réf": ["A-1-x", "B-2", "C-3-y-z", None, "D"],
            "Ville": [" Paris ", "LYON", None, "nantes", "Lille"],
            "Code": ["FR75", "FR69", "FR44", None, "FR59"],
            "Montant": [10.0, 20.0, 30.0, 40.0, 50.0],
        }
    )


# ---------------------------------------------------------------------------
# SplitColumnStep
# ---------------------------------------------------------------------------
def test_split_delimiter_deterministic_columns(backend, tdf):
    step = SplitColumnStep(column="Réf", mode="delimiter", delimiter="-", parts=3)
    out = backend.apply_step(step, tdf)
    assert "Réf" not in out.columns
    assert list(out.columns)[-3:] == ["Réf_1", "Réf_2", "Réf_3"]
    # Moins de parties -> NA ; plus de parties -> surplus dans la dernière.
    assert out.loc[0, "Réf_3"] == "x"
    assert pd.isna(out.loc[1, "Réf_3"])          # "B-2" n'a que 2 parties
    assert out.loc[2, "Réf_3"] == "3-y-z"[2:]    # "y-z" non redécoupé
    assert pd.isna(out.loc[3, "Réf_1"])          # NA source -> NA partout
    assert str(out["Réf_1"].dtype) == "string"   # dtype string nullable


def test_split_position(backend, tdf):
    step = SplitColumnStep(column="Code", mode="position", position=2)
    out = backend.apply_step(step, tdf)
    assert out.loc[0, "Code_1"] == "FR" and out.loc[0, "Code_2"] == "75"
    assert pd.isna(out.loc[3, "Code_1"])


def test_split_collision_raises(backend, tdf):
    frame = tdf.copy()
    frame["Réf_1"] = 1
    with pytest.raises(ValueError, match="existe déjà"):
        backend.apply_step(
            SplitColumnStep(column="Réf", mode="delimiter", delimiter="-", parts=2),
            frame,
        )


def test_split_codegen_matches(backend, tdf):
    for step in (
        SplitColumnStep(column="Réf", mode="delimiter", delimiter="-", parts=3),
        SplitColumnStep(column="Code", mode="position", position=2),
    ):
        code = backend.code_for(step, "df")
        assert_frame_equal(exec_generated(code, tdf), backend.apply_step(step, tdf))


def test_split_validation():
    with pytest.raises(ValueError):
        SplitColumnStep(column="A", mode="delimiter", delimiter="", parts=2)
    with pytest.raises(ValueError):
        SplitColumnStep(column="A", mode="delimiter", delimiter="-", parts=1)
    with pytest.raises(ValueError):
        SplitColumnStep(column="A", mode="position", position=0)
    with pytest.raises(ValueError):
        SplitColumnStep(column="A", mode="magie")


# ---------------------------------------------------------------------------
# MergeColumnsStep
# ---------------------------------------------------------------------------
def test_merge_na_propagates(backend, tdf):
    step = MergeColumnsStep(columns=["Ville", "Code"], new_column="Clé", separator="|")
    out = backend.apply_step(step, tdf)
    assert out.loc[0, "Clé"] == " Paris |FR75"
    assert pd.isna(out.loc[2, "Clé"])  # Ville NA -> NA, jamais "nanFR44"
    assert "Ville" not in out.columns and "Code" not in out.columns
    assert str(out["Clé"].dtype) == "string"


def test_merge_keep_originals(backend, tdf):
    step = MergeColumnsStep(
        columns=["Ville", "Code"], new_column="Clé", keep_originals=True
    )
    out = backend.apply_step(step, tdf)
    assert "Ville" in out.columns and "Clé" in out.columns


def test_merge_codegen_matches(backend, tdf):
    for step in (
        MergeColumnsStep(columns=["Ville", "Code"], new_column="Clé", separator="|"),
        MergeColumnsStep(columns=["Code", "Ville"], new_column="K", separator="",
                         keep_originals=True),
    ):
        code = backend.code_for(step, "df")
        assert_frame_equal(exec_generated(code, tdf), backend.apply_step(step, tdf))


def test_merge_validation():
    with pytest.raises(ValueError):
        MergeColumnsStep(columns=["A"], new_column="X")
    with pytest.raises(ValueError):
        MergeColumnsStep(columns=["A", "A"], new_column="X")
    with pytest.raises(ValueError):
        MergeColumnsStep(columns=["A", "B"], new_column="A")  # nom non nouveau


# ---------------------------------------------------------------------------
# ExtractTextStep
# ---------------------------------------------------------------------------
def test_extract_modes(backend, tdf):
    out = backend.apply_step(
        ExtractTextStep(column="Réf", mode="length", new_column="Long"), tdf
    )
    assert out.loc[0, "Long"] == 5 and pd.isna(out.loc[3, "Long"])

    out = backend.apply_step(ExtractTextStep(column="Code", mode="first", n=2), tdf)
    assert out.loc[0, "Code"] == "FR"  # remplacement en place

    out = backend.apply_step(
        ExtractTextStep(column="Réf", mode="before", delimiter="-", new_column="Avant"),
        tdf,
    )
    assert out.loc[0, "Avant"] == "A"
    assert out.loc[4, "Avant"] == "D"  # délimiteur absent -> texte entier

    out = backend.apply_step(
        ExtractTextStep(column="Réf", mode="after", delimiter="-", new_column="Après"),
        tdf,
    )
    assert out.loc[0, "Après"] == "1-x"  # après la PREMIÈRE occurrence
    assert out.loc[4, "Après"] == ""     # délimiteur absent -> vide
    assert pd.isna(out.loc[3, "Après"])  # NA -> NA


def test_extract_codegen_matches(backend, tdf):
    for step in (
        ExtractTextStep(column="Réf", mode="length", new_column="L"),
        ExtractTextStep(column="Code", mode="first", n=2),
        ExtractTextStep(column="Code", mode="last", n=2, new_column="Fin"),
        ExtractTextStep(column="Réf", mode="before", delimiter="-", new_column="B"),
        ExtractTextStep(column="Réf", mode="after", delimiter="-", new_column="A2"),
    ):
        code = backend.code_for(step, "df")
        assert_frame_equal(exec_generated(code, tdf), backend.apply_step(step, tdf))


def test_extract_validation():
    with pytest.raises(ValueError):
        ExtractTextStep(column="A", mode="first")  # n manquant
    with pytest.raises(ValueError):
        ExtractTextStep(column="A", mode="before")  # délimiteur manquant
    with pytest.raises(ValueError):
        ExtractTextStep(column="A", mode="inconnu")
