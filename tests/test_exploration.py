# -*- coding: utf-8 -*-
"""Couche exploration (lecture seule) du backend : column_profile,
dataset_overview, duplicated_rows.

Contrats : (1) valeurs correctes sur un dataset connu avec NA, doublons
et types mêlés ; (2) structures PURES (aucun type pandas ne fuit) ;
(3) LECTURE seule — l'exploration ne mute jamais les données.
"""

import datetime as dt

import pandas as pd
import pytest

from core.backend import ColumnProfile, DatasetOverview


@pytest.fixture
def data() -> pd.DataFrame:
    """Dataset connu : NA, doublons exacts, colonnes numériques / texte /
    datetime / booléenne."""
    return pd.DataFrame(
        {
            "Produit": ["A", "B", "A", None, "B", "A"],      # texte + 1 NA
            "Montant": pd.array([10, 20, 10, 40, 20, None], dtype="Int64"),
            "Prix": [1.5, 2.5, 1.5, 4.0, 2.5, 3.0],           # float, sans NA
            "Actif": [True, False, True, True, False, True],  # booléen
            "Date": pd.to_datetime(
                ["2026-01-01", "2026-02-01", "2026-01-01",
                 "2026-06-15", "2026-02-01", None]            # datetime + 1 NaT
            ),
        }
    )


# ---------------------------------------------------------------------------
# column_profile — champs toujours présents
# ---------------------------------------------------------------------------
def test_profile_common_fields_text(backend, data):
    p = backend.column_profile(data, "Produit")
    assert isinstance(p, ColumnProfile)
    assert p.name == "Produit"
    assert p.kind == "categorical"
    assert p.total == 6
    assert p.missing == 1
    assert p.missing_pct == pytest.approx(100 / 6)
    assert p.distinct == 2          # A, B (NA exclu)


def test_profile_top_values_text(backend, data):
    p = backend.column_profile(data, "Produit")
    # A×3, B×2 — triés par fréquence, valeur = str Python réel (pour prefill).
    assert p.top_values[0] == ("A", 3, pytest.approx(50.0))
    assert p.top_values[1] == ("B", 2, pytest.approx(200 / 6))
    assert all(isinstance(v, str) for v, _, _ in p.top_values)


def test_profile_numeric_int64(backend, data):
    p = backend.column_profile(data, "Montant")
    assert p.kind == "numeric"
    assert p.missing == 1
    assert p.numeric is not None
    assert p.numeric.min == 10.0
    assert p.numeric.max == 40.0
    # valeurs non-nulles : 10, 20, 10, 40, 20 → moyenne 20
    assert p.numeric.mean == pytest.approx(20.0)
    assert p.numeric.median == pytest.approx(20.0)
    assert isinstance(p.numeric.min, float)  # pas de numpy/Int64 qui fuit


def test_profile_numeric_quartiles(backend, data):
    p = backend.column_profile(data, "Prix")   # 1.5,2.5,1.5,4.0,2.5,3.0
    assert p.missing == 0
    assert p.numeric.q1 == pytest.approx(pd.Series([1.5, 2.5, 1.5, 4.0, 2.5, 3.0]).quantile(0.25))
    assert p.numeric.q3 == pytest.approx(pd.Series([1.5, 2.5, 1.5, 4.0, 2.5, 3.0]).quantile(0.75))
    assert p.numeric.std == pytest.approx(pd.Series([1.5, 2.5, 1.5, 4.0, 2.5, 3.0]).std())


def test_profile_boolean_is_categorical(backend, data):
    p = backend.column_profile(data, "Actif")
    assert p.kind == "categorical"   # booléen → top-valeurs, pas numérique
    values = dict((v, c) for v, c, _ in p.top_values)
    assert values == {True: 4, False: 2}
    assert all(isinstance(v, bool) for v, _, _ in p.top_values)


def test_profile_datetime(backend, data):
    p = backend.column_profile(data, "Date")
    assert p.kind == "datetime"
    assert p.missing == 1
    assert p.datetime.min.startswith("2026-01-01")
    assert p.datetime.max.startswith("2026-06-15")
    assert "165 days" in p.datetime.span   # 2026-01-01 → 2026-06-15


def test_profile_all_na_numeric_has_no_stats(backend):
    df = pd.DataFrame({"X": pd.array([None, None], dtype="Int64")})
    p = backend.column_profile(df, "X")
    assert p.kind == "numeric"
    assert p.missing == 2 and p.distinct == 0
    assert p.numeric is None        # aucune valeur → pas de stats (pas de crash)


def test_profile_single_value_std_is_zero(backend):
    df = pd.DataFrame({"X": [42.0]})
    p = backend.column_profile(df, "X")
    assert p.numeric.std == 0.0     # std d'une seule valeur → 0, pas NaN


# ---------------------------------------------------------------------------
# dataset_overview
# ---------------------------------------------------------------------------
def test_overview_counts(backend, data):
    o = backend.dataset_overview(data)
    assert isinstance(o, DatasetOverview)
    assert o.total_rows == 6
    assert o.total_columns == 5
    assert o.total_cells == 30
    # NA : Produit(1) + Montant(1) + Date(1) = 3
    assert o.missing_cells == 3
    assert o.memory_bytes > 0


def test_overview_duplicate_rows(backend):
    # Lignes 0 et 2 identiques (A,10) → 1 doublon (l'occurrence en trop).
    df = pd.DataFrame({"P": ["A", "B", "A", "C"], "M": [10, 20, 10, 30]})
    o = backend.dataset_overview(df)
    assert o.duplicate_rows == 1


def test_overview_duplicates_in_fixture(backend, data):
    # Lignes 0/2 (A,10,1.5,True,01-01) et 1/4 (B,20,2.5,False,02-01) sont
    # entièrement identiques → 2 doublons (les 2 occurrences en trop).
    assert backend.dataset_overview(data).duplicate_rows == 2
    # duplicated_rows renvoie les 4 occurrences (2 paires).
    assert len(backend.duplicated_rows(data)) == 4


# ---------------------------------------------------------------------------
# duplicated_rows — sous-table pour l'aperçu (toutes occurrences)
# ---------------------------------------------------------------------------
def test_duplicated_rows_returns_all_occurrences(backend):
    df = pd.DataFrame({"P": ["A", "B", "A", "C", "B"], "M": [1, 2, 1, 3, 2]})
    dups = backend.duplicated_rows(df)
    assert len(dups) == 4                       # (A,1)×2 + (B,2)×2
    assert list(dups["P"]) == ["A", "B", "A", "B"]
    assert list(dups.index) == [0, 1, 2, 3]     # index réinitialisé


# ---------------------------------------------------------------------------
# LECTURE SEULE : l'exploration ne mute jamais les données
# ---------------------------------------------------------------------------
def test_exploration_never_mutates_data(backend, data):
    before = data.copy(deep=True)
    backend.column_profile(data, "Montant")
    backend.column_profile(data, "Produit")
    backend.dataset_overview(data)
    backend.duplicated_rows(data)
    pd.testing.assert_frame_equal(data, before)


def test_profiles_are_pure_no_pandas_types(backend, data):
    """Aucun type pandas/numpy ne fuit dans les structures rendues à l'UI."""
    import numpy as np

    for col in data.columns:
        p = backend.column_profile(data, col)
        assert type(p.total) is int and type(p.missing) is int
        assert type(p.missing_pct) is float and type(p.distinct) is int
        if p.numeric is not None:
            for f in (p.numeric.min, p.numeric.max, p.numeric.mean,
                      p.numeric.median, p.numeric.std, p.numeric.q1, p.numeric.q3):
                assert type(f) is float
        if p.top_values is not None:
            for value, count, pct in p.top_values:
                assert not isinstance(value, (np.generic,))
                assert type(count) is int and type(pct) is float
        if p.datetime is not None:
            assert type(p.datetime.min) is str and type(p.datetime.span) is str
