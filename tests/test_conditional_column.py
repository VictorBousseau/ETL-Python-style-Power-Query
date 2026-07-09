# -*- coding: utf-8 -*-
"""Colonne conditionnelle (si… alors… sinon…) : np.where à une branche,
np.select à plusieurs, issues constante/colonne, dtype string forcé sur
issues texte, import numpy conditionnel, validation récursive."""

import pandas as pd
import pytest
from pandas.testing import assert_frame_equal

from core import Pipeline
from core.condition import Condition
from core.steps import ConditionalColumnStep, LoadExcelStep

from .conftest import exec_generated


def _apply_and_exec(backend, step, df):
    """Applique l'étape ET exécute son code (avec l'import numpy que le
    pipeline complet place en tête) ; vérifie l'égalité."""
    result = backend.apply_step(step, df)
    code = "import numpy as np\n" + backend.code_for(step, "df")
    assert_frame_equal(exec_generated(code, df), result)
    return result


# ---------------------------------------------------------------------------
# Une branche → np.where
# ---------------------------------------------------------------------------
def test_single_branch_text_outputs(backend, df):
    step = ConditionalColumnStep(
        new_column="Taille",
        branches=[{"condition": Condition("Montant", ">", 25.0),
                   "value": "grand"}],
        else_value="petit",
    )
    code = backend.code_for(step, "df")
    assert "np.where(" in code and "np.select(" not in code
    result = _apply_and_exec(backend, step, df)
    assert list(result["Taille"]) == ["petit", "petit", "grand", "grand", "grand"]
    assert result["Taille"].dtype == "string"  # issues texte → string nullable


def test_single_branch_numeric_outputs_keep_numeric_dtype(backend, df):
    step = ConditionalColumnStep(
        new_column="Bonus",
        branches=[{"condition": Condition("Région", "==", "Nord"),
                   "value": 1.5}],
        else_value=0.0,
    )
    result = _apply_and_exec(backend, step, df)
    assert list(result["Bonus"]) == [1.5, 1.5, 0.0, 0.0, 1.5]
    assert result["Bonus"].dtype == "float64"  # pas de texte → dtype naturel
    assert ".astype('string')" not in backend.code_for(step, "df")


def test_column_outputs(backend, df):
    """Issues « colonne » : la valeur vient d'une autre colonne, ligne à ligne."""
    step = ConditionalColumnStep(
        new_column="Retenu",
        branches=[{"condition": Condition("Produit", "isna"),
                   "column": "Montant HT"}],
        else_column="Montant",
    )
    result = _apply_and_exec(backend, step, df)
    assert list(result["Retenu"]) == [10.0, 20.0, 30.0, 32.0, 50.0]


def test_condition_na_falls_to_else(backend, df):
    """Une condition NA (dtype nullable) = non vérifiée → issue « sinon »."""
    tdf = df.copy()
    tdf["Produit"] = tdf["Produit"].astype("string")
    step = ConditionalColumnStep(
        new_column="EstA",
        branches=[{"condition": Condition("Produit", "==", "A"),
                   "value": "oui"}],
        else_value="non",
    )
    result = _apply_and_exec(backend, step, tdf)
    assert list(result["EstA"]) == ["oui", "non", "oui", "non", "non"]


# ---------------------------------------------------------------------------
# Branches multiples → np.select
# ---------------------------------------------------------------------------
def test_multiple_branches_first_match_wins(backend, df):
    step = ConditionalColumnStep(
        new_column="Catégorie",
        branches=[
            {"condition": Condition("Montant", ">=", 40.0), "value": "haut"},
            {"condition": Condition("Montant", ">=", 20.0), "value": "moyen"},
        ],
        else_value="bas",
    )
    code = backend.code_for(step, "df")
    assert "np.select(_conditions, _valeurs" in code
    result = _apply_and_exec(backend, step, df)
    assert list(result["Catégorie"]) == ["bas", "moyen", "moyen", "haut", "haut"]


def test_heterogeneous_outputs_forced_to_string(backend, df):
    """Constante texte + colonne numérique : résultat forcé en string."""
    step = ConditionalColumnStep(
        new_column="Mixte",
        branches=[
            {"condition": Condition("Produit", "isna"), "value": "inconnu"},
        ],
        else_column="Montant",
    )
    result = _apply_and_exec(backend, step, df)
    assert result["Mixte"].dtype == "string"
    assert result.loc[3, "Mixte"] == "inconnu"
    assert "astype('string')" in backend.code_for(step, "df")


# ---------------------------------------------------------------------------
# Import numpy conditionnel : le script complet reste autonome et minimal
# ---------------------------------------------------------------------------
def test_numpy_import_only_when_needed(backend, df, tmp_path):
    path = tmp_path / "data.xlsx"
    df.to_excel(path, sheet_name="Feuil1", index=False)

    pipeline = Pipeline(backend)
    pipeline.add_step(LoadExcelStep(path=str(path), sheet="Feuil1"))
    assert "import numpy" not in pipeline.generate_code()

    pipeline.add_step(ConditionalColumnStep(
        new_column="Taille",
        branches=[{"condition": Condition("Montant", ">", 25.0),
                   "value": "grand"}],
        else_value="petit",
    ))
    code = pipeline.generate_code()
    assert code.startswith("import numpy as np\nimport pandas as pd")

    # Autonome : exec dans un scope VIDE (aucun module pré-importé).
    scope = {}
    exec(code, scope)
    assert_frame_equal(scope["df"], pipeline.run())


# ---------------------------------------------------------------------------
# Validation stricte (récursive) et labels
# ---------------------------------------------------------------------------
def test_branchless_rejected():
    with pytest.raises(ValueError, match="au moins une branche"):
        ConditionalColumnStep(new_column="X", branches=[], else_value=0)


def test_hostile_nested_condition_rejected():
    with pytest.raises(ValueError, match="opérateur de condition inconnu"):
        ConditionalColumnStep(
            new_column="X",
            branches=[{"condition": {"column": "A", "op": "exec", "value": "x"},
                       "value": 1}],
            else_value=0,
        )


def test_branch_requires_exactly_one_output():
    cond = {"column": "A", "op": "isna"}
    with pytest.raises(ValueError, match="exactement l'une des deux"):
        ConditionalColumnStep(
            new_column="X",
            branches=[{"condition": cond, "value": 1, "column": "B"}],
            else_value=0,
        )
    with pytest.raises(ValueError, match="exactement l'une des deux"):
        ConditionalColumnStep(
            new_column="X", branches=[{"condition": cond}], else_value=0,
        )


def test_branch_unexpected_key_rejected():
    with pytest.raises(ValueError, match="paramètres inattendus"):
        ConditionalColumnStep(
            new_column="X",
            branches=[{"condition": {"column": "A", "op": "isna"},
                       "value": 1, "exec": "os"}],
            else_value=0,
        )


def test_non_scalar_branch_value_rejected():
    with pytest.raises(ValueError, match="valeur invalide"):
        ConditionalColumnStep(
            new_column="X",
            branches=[{"condition": {"column": "A", "op": "isna"},
                       "value": {"code": "x"}}],
            else_value=0,
        )


def test_else_requires_exactly_one_output():
    branch = {"condition": {"column": "A", "op": "isna"}, "value": 1}
    with pytest.raises(ValueError, match="sinon"):
        ConditionalColumnStep(new_column="X", branches=[branch])
    with pytest.raises(ValueError, match="sinon"):
        ConditionalColumnStep(new_column="X", branches=[branch],
                              else_value=0, else_column="B")


def test_labels():
    one = ConditionalColumnStep(
        new_column="Taille",
        branches=[{"condition": Condition("Montant", ">", 100), "value": "g"}],
        else_value="p",
    )
    assert one.label() == "Colonne conditionnelle : Taille (si Montant supérieur à 100)"
    two = ConditionalColumnStep(
        new_column="Cat",
        branches=[
            {"condition": Condition("A", "isna"), "value": 1},
            {"condition": Condition("B", "isna"), "value": 2},
        ],
        else_value=0,
    )
    assert two.label() == "Colonne conditionnelle : Cat (2 branches)"


def test_step_roundtrip_via_dict():
    step = ConditionalColumnStep(
        new_column="Cat",
        branches=[
            {"condition": Condition("Montant", ">=", 40.0), "value": "haut"},
            {"condition": Condition("Région", "isin", ["Nord"]), "column": "Produit"},
        ],
        else_value="bas",
    )
    clone = ConditionalColumnStep(**step.params())
    assert clone == step
    assert clone.to_dict() == step.to_dict()
