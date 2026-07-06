# -*- coding: utf-8 -*-
"""Tests de GroupByStep : applier pandas + code généré."""

import pandas as pd
import pytest
from pandas.testing import assert_frame_equal

from core.step import step_from_dict
from core.steps import GroupByStep

from .conftest import exec_generated


def test_applier_values_and_columns(backend, df):
    step = GroupByStep(
        by=["Produit"],
        aggregations=[["Montant", "sum"], ["Montant", "count"], ["Quantité", "mean"]],
    )
    out = backend.apply_step(step, df)

    assert list(out.columns) == ["Produit", "Montant_sum", "Montant_count", "Quantité_mean"]
    # Groupe NA conservé (dropna=False, comme Power Query) : A, B et None.
    assert len(out) == 3

    by_product = out.set_index("Produit")
    assert by_product.loc["A", "Montant_sum"] == 40.0
    assert by_product.loc["B", "Montant_count"] == 2
    assert by_product.loc["A", "Quantité_mean"] == 2.0  # mean ignore les NA


def test_applier_multi_by(backend, df):
    step = GroupByStep(by=["Produit", "Région"], aggregations=[["Montant", "max"]])
    out = backend.apply_step(step, df)
    assert list(out.columns) == ["Produit", "Région", "Montant_max"]
    assert len(out) == 4  # (A,Nord) (B,Nord) (A,Sud) (None,Sud)


def test_applier_does_not_mutate_input(backend, df):
    before = df.copy()
    backend.apply_step(GroupByStep(by=["Région"], aggregations=[["Montant", "sum"]]), df)
    assert_frame_equal(df, before)


def test_generated_code_matches_applier(backend, df):
    step = GroupByStep(
        by=["Produit", "Région"],
        aggregations=[["Montant", "sum"], ["Quantité", "mean"]],
    )
    code = backend.code_for(step, "df")
    assert_frame_equal(exec_generated(code, df), backend.apply_step(step, df))


def test_generated_code_non_identifier_output(backend, df):
    # « Montant HT_sum » n'est pas un identifiant Python : la forme
    # mot-clé serait un SyntaxError, le coder doit passer par **{...}.
    step = GroupByStep(by=["Région"], aggregations=[["Montant HT", "sum"]])
    code = backend.code_for(step, "df")
    assert "**{" in code
    assert_frame_equal(exec_generated(code, df), backend.apply_step(step, df))


def test_validation():
    with pytest.raises(ValueError):
        GroupByStep(by=[], aggregations=[["Montant", "sum"]])
    with pytest.raises(ValueError):
        GroupByStep(by=["Produit"], aggregations=[])
    with pytest.raises(ValueError):
        GroupByStep(by=["Produit"], aggregations=[["Montant", "variance"]])


def test_serialization_roundtrip():
    step = GroupByStep(by=("Produit",), aggregations=[("Montant", "sum")])  # tuples ok
    clone = step_from_dict(step.to_dict())
    assert clone == step
    assert clone.aggregations == [["Montant", "sum"]]  # normalisé en listes


def test_label():
    step = GroupByStep(by=["Produit"], aggregations=[["Montant", "sum"]])
    assert step.label() == "Regroupement : Produit → sum(Montant)"
