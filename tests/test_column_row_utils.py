# -*- coding: utf-8 -*-
"""Tests DuplicateColumn, AddIndexColumn, ReorderColumns, DropDuplicates,
KeepRows."""

import pandas as pd
import pytest
from pandas.testing import assert_frame_equal

from core.steps import (
    AddIndexColumnStep,
    DropDuplicatesStep,
    DuplicateColumnStep,
    KeepRowsStep,
    ReorderColumnsStep,
)

from .conftest import exec_generated


@pytest.fixture
def tdf() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "Produit": ["A", "B", "A", "A", "B"],
            "Région": ["N", "N", "N", "S", "N"],
            "Montant": [10.0, 20.0, 10.0, 30.0, 20.0],
        }
    )


# --- duplicate_column ------------------------------------------------------
def test_duplicate(backend, tdf):
    step = DuplicateColumnStep(column="Montant", new_column="Montant (copie)")
    out = backend.apply_step(step, tdf)
    assert list(out["Montant (copie)"]) == list(tdf["Montant"])
    with pytest.raises(ValueError, match="existe déjà"):
        backend.apply_step(
            DuplicateColumnStep(column="Montant", new_column="Produit"), tdf
        )
    code = backend.code_for(step, "df")
    assert_frame_equal(exec_generated(code, tdf), out)


# --- add_index_column ------------------------------------------------------
def test_add_index(backend, tdf):
    out = backend.apply_step(AddIndexColumnStep(new_column="Idx", start=1), tdf)
    assert list(out["Idx"]) == [1, 2, 3, 4, 5]
    out = backend.apply_step(AddIndexColumnStep(new_column="Idx", start=0), tdf)
    assert list(out["Idx"]) == [0, 1, 2, 3, 4]
    step = AddIndexColumnStep(new_column="Idx", start=1)
    code = backend.code_for(step, "df")
    assert_frame_equal(exec_generated(code, tdf), backend.apply_step(step, tdf))


# --- reorder_columns -------------------------------------------------------
def test_reorder(backend, tdf):
    step = ReorderColumnsStep(order=["Montant", "Produit", "Région"])
    out = backend.apply_step(step, tdf)
    assert list(out.columns) == ["Montant", "Produit", "Région"]
    code = backend.code_for(step, "df")
    assert_frame_equal(exec_generated(code, tdf), out)


def test_reorder_mismatch_raises(backend, tdf):
    # L'amont a changé (colonne manquante) : erreur claire, pas de réordre
    # partiel silencieux.
    with pytest.raises(ValueError, match="ne correspond plus"):
        backend.apply_step(ReorderColumnsStep(order=["Montant", "Produit"]), tdf)
    with pytest.raises(ValueError):
        ReorderColumnsStep(order=["A", "A"])


# --- drop_duplicates -------------------------------------------------------
def test_drop_duplicates_all_columns(backend, tdf):
    out = backend.apply_step(DropDuplicatesStep(), tdf)
    # Deux doublons exacts : (A, N, 10.0) et (B, N, 20.0) -> 3 lignes.
    assert len(out) == 3
    assert list(out.index) == [0, 1, 2]


def test_drop_duplicates_subset_keep_last(backend, tdf):
    step = DropDuplicatesStep(columns=["Produit"], keep="last")
    out = backend.apply_step(step, tdf)
    assert len(out) == 2
    assert list(out["Région"]) == ["S", "N"]  # dernières occurrences de A et B


def test_drop_duplicates_codegen(backend, tdf):
    for step in (
        DropDuplicatesStep(),
        DropDuplicatesStep(columns=["Produit", "Région"], keep="last"),
    ):
        code = backend.code_for(step, "df")
        assert_frame_equal(exec_generated(code, tdf), backend.apply_step(step, tdf))


def test_drop_duplicates_validation():
    with pytest.raises(ValueError):
        DropDuplicatesStep(keep="all")


# --- keep_rows -------------------------------------------------------------
def test_keep_rows_modes(backend, tdf):
    assert list(
        backend.apply_step(KeepRowsStep(mode="keep_first", n=2), tdf)["Montant"]
    ) == [10.0, 20.0]
    assert list(
        backend.apply_step(KeepRowsStep(mode="keep_last", n=2), tdf)["Montant"]
    ) == [30.0, 20.0]
    assert list(
        backend.apply_step(KeepRowsStep(mode="drop_first", n=3), tdf)["Montant"]
    ) == [30.0, 20.0]
    assert list(
        backend.apply_step(KeepRowsStep(mode="drop_last", n=1), tdf)["Montant"]
    ) == [10.0, 20.0, 10.0, 30.0]
    # n > nombre de lignes : conserver garde tout, supprimer vide la table.
    assert len(backend.apply_step(KeepRowsStep(mode="keep_first", n=99), tdf)) == 5
    assert len(backend.apply_step(KeepRowsStep(mode="drop_first", n=99), tdf)) == 0
    # Index réinitialisé.
    out = backend.apply_step(KeepRowsStep(mode="keep_last", n=2), tdf)
    assert list(out.index) == [0, 1]


def test_keep_rows_codegen(backend, tdf):
    for mode in KeepRowsStep.MODES:
        step = KeepRowsStep(mode=mode, n=2)
        code = backend.code_for(step, "df")
        assert_frame_equal(exec_generated(code, tdf), backend.apply_step(step, tdf))


def test_keep_rows_validation():
    with pytest.raises(ValueError):
        KeepRowsStep(mode="keep_first", n=0)
    with pytest.raises(ValueError):
        KeepRowsStep(mode="middle", n=1)
