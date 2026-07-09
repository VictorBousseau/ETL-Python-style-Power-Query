# -*- coding: utf-8 -*-
"""Filtre multi-conditions (ET/OU) : applier, code généré, validation
récursive et rétrocompatibilité avec le filtre mono-condition v1."""

import pandas as pd
import pytest
from pandas.testing import assert_frame_equal

from core.condition import Condition
from core.steps import FilterConditionsStep, FilterRowsStep

from .conftest import exec_generated


def _apply_and_exec(backend, step, df):
    """Applique l'étape ET exécute son code généré ; vérifie l'égalité."""
    result = backend.apply_step(step, df)
    executed = exec_generated(backend.code_for(step, "df"), df)
    assert_frame_equal(executed, result)
    return result


# ---------------------------------------------------------------------------
# Sémantique ET / OU
# ---------------------------------------------------------------------------
def test_single_condition_matches_legacy_filter(backend, df):
    """Une condition unique = exactement le filtre v1 (même code généré)."""
    new = FilterConditionsStep(conditions=[Condition("Montant", ">", 20.0)])
    old = FilterRowsStep(column="Montant", op=">", value=20.0)
    assert_frame_equal(backend.apply_step(new, df), backend.apply_step(old, df))
    assert backend.code_for(new, "df") == backend.code_for(old, "df")


def test_and_keeps_rows_matching_all(backend, df):
    step = FilterConditionsStep(
        conditions=[
            Condition("Région", "==", "Nord"),
            Condition("Montant", ">=", 20.0),
        ],
        combine="and",
    )
    result = _apply_and_exec(backend, step, df)
    assert list(result["Montant"]) == [20.0, 50.0]
    assert result.index.tolist() == [0, 1]  # reset_index


def test_or_keeps_rows_matching_any(backend, df):
    step = FilterConditionsStep(
        conditions=[
            Condition("Produit", "isna"),
            Condition("Montant", "<", 15.0),
        ],
        combine="or",
    )
    result = _apply_and_exec(backend, step, df)
    assert list(result["Montant"]) == [10.0, 40.0]


def test_three_conditions_generate_readable_mask_lines(backend, df):
    step = FilterConditionsStep(
        conditions=[
            Condition("Montant", ">", 5.0),
            Condition("Région", "contains", "o"),
            Condition("Produit", "notna"),
        ],
        combine="and",
    )
    code = backend.code_for(step, "df")
    assert code.splitlines()[0].startswith("_mask = ")
    assert "_mask &= " in code
    _apply_and_exec(backend, step, df)


def test_or_with_na_semantics(backend, df):
    """OU : `ne contient pas` garde les NA, l'union les garde aussi."""
    step = FilterConditionsStep(
        conditions=[
            Condition("Produit", "not_contains", "A"),
            Condition("Montant", ">", 45.0),
        ],
        combine="or",
    )
    result = _apply_and_exec(backend, step, df)
    # B(20), NA(40), B(50) — les NA de Produit sont conservés.
    assert list(result["Montant"]) == [20.0, 40.0, 50.0]


def test_isin_condition_in_filter(backend, df):
    step = FilterConditionsStep(
        conditions=[Condition("Région", "isin", ["Sud"])],
    )
    result = _apply_and_exec(backend, step, df)
    assert set(result["Région"]) == {"Sud"}


# ---------------------------------------------------------------------------
# Validation (récursive) et labels
# ---------------------------------------------------------------------------
def test_empty_conditions_rejected():
    with pytest.raises(ValueError, match="au moins une condition"):
        FilterConditionsStep(conditions=[])


def test_unknown_combine_rejected():
    with pytest.raises(ValueError, match="combinateur"):
        FilterConditionsStep(
            conditions=[Condition("A", "isna")], combine="xor"
        )


def test_nested_condition_validated_recursively():
    """Une condition hostile DANS le tableau fait échouer la construction."""
    with pytest.raises(ValueError, match="opérateur de condition inconnu"):
        FilterConditionsStep(
            conditions=[
                {"column": "A", "op": "==", "value": 1},
                {"column": "B", "op": "eval", "value": "os.system"},
            ]
        )
    with pytest.raises(ValueError, match="paramètres inattendus"):
        FilterConditionsStep(
            conditions=[{"column": "A", "op": "==", "value": 1, "code": "x"}]
        )


def test_labels():
    one = FilterConditionsStep(conditions=[Condition("Montant", ">", 100)])
    assert one.label() == "Filtré : Montant supérieur à 100"
    two = FilterConditionsStep(
        conditions=[Condition("A", "isna"), Condition("B", "notna")],
        combine="or",
    )
    assert two.label() == "Filtré : 2 conditions (OU)"


# ---------------------------------------------------------------------------
# Sérialisation : roundtrip + rétrocompatibilité v1
# ---------------------------------------------------------------------------
def test_step_roundtrip_via_dict():
    step = FilterConditionsStep(
        conditions=[
            Condition("Montant", ">=", 10.5),
            Condition("Région", "isin", ["Nord", "Sud"]),
        ],
        combine="or",
    )
    clone = FilterConditionsStep(**step.params())
    assert clone == step
    assert clone.to_dict() == step.to_dict()


def test_legacy_filter_rows_json_still_loads(backend, tmp_path, df):
    """Un .json v1/v1.5 contenant l'ancien filtre se recharge à l'identique."""
    from core.serialization import pipeline_from_document

    path = tmp_path / "data.xlsx"
    df.to_excel(path, sheet_name="Feuil1", index=False)
    document = {
        "format_version": 1,
        "app": "pyquery",
        "sources": {"main": {"steps": [
            {"kind": "load_excel",
             "params": {"path": str(path), "sheet": "Feuil1"}},
            {"kind": "filter_rows",
             "params": {"column": "Montant", "op": ">", "value": 20.0}},
        ]}},
        "output": "main",
    }
    pipeline = pipeline_from_document(document, backend)
    assert isinstance(pipeline.steps[1], FilterRowsStep)
    result = pipeline.run()
    assert list(result["Montant"]) == [30.0, 40.0, 50.0]
    executed = exec_generated(pipeline.generate_code(), pd.DataFrame())
    assert_frame_equal(executed, result)
