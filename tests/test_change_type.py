# -*- coding: utf-8 -*-
"""Tests de ChangeTypeStep : applier pandas + code généré."""

import pandas as pd
import pytest
from pandas.testing import assert_frame_equal

from core.steps import ChangeTypeStep

from .conftest import exec_generated


def test_nullable_int_survives_na(backend, df):
    step = ChangeTypeStep(column="Quantité", dtype="int")  # nullable par défaut
    out = backend.apply_step(step, df)
    assert str(out["Quantité"].dtype) == "Int64"
    assert out["Quantité"].isna().sum() == 2  # les NA survivent


def test_strict_int(backend, df):
    step = ChangeTypeStep(column="Montant", dtype="int", nullable=False)
    out = backend.apply_step(step, df)
    assert str(out["Montant"].dtype) == "int64"


def test_datetime(backend):
    frame = pd.DataFrame({"Date": ["2026-01-05", "2026-02-11"]})
    step = ChangeTypeStep(column="Date", dtype="datetime")
    out = backend.apply_step(step, frame)
    assert str(out["Date"].dtype).startswith("datetime64")


def test_generated_code_matches_applier(backend, df):
    for step in (
        ChangeTypeStep(column="Quantité", dtype="int"),
        ChangeTypeStep(column="Montant", dtype="str"),
        ChangeTypeStep(column="Produit", dtype="category"),
    ):
        code = backend.code_for(step, "df")
        assert_frame_equal(exec_generated(code, df), backend.apply_step(step, df))


def test_nullable_comment_in_code(backend):
    code = backend.code_for(ChangeTypeStep(column="Quantité", dtype="int"), "df")
    assert code.endswith("# entier nullable (supporte les NA)")
    strict = backend.code_for(
        ChangeTypeStep(column="Quantité", dtype="int", nullable=False), "df"
    )
    assert "#" not in strict


def test_applier_does_not_mutate_input(backend, df):
    before = df.copy()
    backend.apply_step(ChangeTypeStep(column="Quantité", dtype="int"), df)
    assert_frame_equal(df, before)


def test_unknown_dtype():
    with pytest.raises(ValueError):
        ChangeTypeStep(column="Montant", dtype="decimal")
