# -*- coding: utf-8 -*-
"""Tests de la brique condition partagée (``core.condition.Condition``).

Trois contrats :
1. VALIDATION : impossible de construire une condition hors whitelist
   (opérateur inconnu, valeur non scalaire, structure inattendue) ;
2. SÉMANTIQUE : masque booléen par opérateur, y compris le comportement
   NA hérité du filtre v1 ;
3. SÉCURITÉ : miroir applier/coder — le code généré exécuté via ``exec``
   reproduit le masque, et une valeur hostile reste une donnée inerte
   (jamais évaluée comme du code).
"""

import pandas as pd
import pytest
from pandas.testing import assert_series_equal

from core.condition import Condition


# ---------------------------------------------------------------------------
# 1. Validation : la whitelist est infranchissable dès la construction
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("op", [
    "eval", "exec", "__import__", "; import os", "=~", "regex", "in", "",
])
def test_unknown_operator_rejected(op):
    with pytest.raises(ValueError, match="opérateur de condition inconnu"):
        Condition(column="Montant", op=op, value=1)


def test_missing_value_rejected():
    with pytest.raises(ValueError, match="requiert une valeur"):
        Condition(column="Montant", op=">")


def test_no_value_op_refuses_value():
    with pytest.raises(ValueError, match="ne prend pas de valeur"):
        Condition(column="Montant", op="isna", value=0)


@pytest.mark.parametrize("value", [
    {"__code__": "x"}, [1, 2], ("a",), object(), b"bytes",
])
def test_non_scalar_value_rejected(value):
    """La valeur est contrainte aux scalaires JSON — pas d'objet arbitraire."""
    with pytest.raises(ValueError, match="valeur de condition invalide"):
        Condition(column="Montant", op="==", value=value)


@pytest.mark.parametrize("value", [
    "Nord", [], [[1]], [{"a": 1}], [None, "x"], 42,
])
def test_isin_requires_flat_scalar_list(value):
    with pytest.raises(ValueError, match="est parmi"):
        Condition(column="Région", op="isin", value=value)


def test_invalid_column_rejected():
    with pytest.raises(ValueError, match="colonne"):
        Condition(column="", op="isna")
    with pytest.raises(ValueError, match="colonne"):
        Condition(column=None, op="isna")


def test_from_dict_is_strict():
    """Mêmes règles que les étapes : clé inattendue ou structure → refus."""
    ok = Condition.from_dict({"column": "Montant", "op": ">", "value": 10})
    assert ok == Condition("Montant", ">", 10)
    with pytest.raises(ValueError, match="paramètres inattendus"):
        Condition.from_dict({"column": "A", "op": ">", "value": 1, "code": "x"})
    with pytest.raises(ValueError, match="objet attendu"):
        Condition.from_dict(["Montant", ">", 10])
    with pytest.raises(ValueError):
        Condition.from_dict({"op": ">", "value": 1})  # colonne manquante


def test_roundtrip_to_from_dict():
    for cond in (
        Condition("Montant", ">=", 10.5),
        Condition("Région", "isin", ["Nord", "Sud"]),
        Condition("Produit", "isna"),
    ):
        assert Condition.from_dict(cond.to_dict()) == cond


# ---------------------------------------------------------------------------
# 2. Sémantique : masque par opérateur, NA compris
# ---------------------------------------------------------------------------
#: (condition, indices attendus dans le df de conftest)
SEMANTIC_CASES = [
    (Condition("Montant", "==", 30.0), [2]),
    (Condition("Montant", "!=", 30.0), [0, 1, 3, 4]),
    (Condition("Montant", ">", 20.0), [2, 3, 4]),
    (Condition("Montant", ">=", 20.0), [1, 2, 3, 4]),
    (Condition("Montant", "<", 20.0), [0]),
    (Condition("Montant", "<=", 20.0), [0, 1]),
    (Condition("Région", "contains", "or"), [0, 1, 4]),        # NA exclus
    (Condition("Produit", "contains", "A"), [0, 2]),           # NA → False
    (Condition("Produit", "not_contains", "A"), [1, 3, 4]),    # NA CONSERVÉ
    (Condition("Région", "startswith", "N"), [0, 1, 4]),
    (Condition("Région", "endswith", "d"), [0, 1, 2, 3, 4]),
    (Condition("Produit", "isna"), [3]),
    (Condition("Produit", "notna"), [0, 1, 2, 4]),
    (Condition("Région", "isin", ["Sud", "Est"]), [2, 3]),
    (Condition("Quantité", "isin", [1.0, 3.0]), [0, 2]),       # NA → False
]


@pytest.mark.parametrize("cond,expected", SEMANTIC_CASES,
                         ids=[c.label() for c, _ in SEMANTIC_CASES])
def test_mask_semantics(backend, df, cond, expected):
    mask = backend._condition_mask(cond, df)
    assert list(df.index[mask]) == expected


# ---------------------------------------------------------------------------
# 3. Miroir applier/coder + sécurité
# ---------------------------------------------------------------------------
def _exec_mask(backend, cond, df) -> pd.Series:
    """Évalue l'EXPRESSION générée comme le ferait le code copié-collé."""
    code = f"mask = {backend._condition_mask_code(cond, 'df')}"
    scope = {"df": df.copy(), "pd": pd}
    exec(code, scope)
    return scope["mask"]


@pytest.mark.parametrize("cond,expected", SEMANTIC_CASES,
                         ids=[c.label() for c, _ in SEMANTIC_CASES])
def test_generated_expression_mirrors_applier(backend, df, cond, expected):
    """LE contrat : la traduction code reproduit la traduction exécution."""
    assert_series_equal(
        _exec_mask(backend, cond, df),
        backend._condition_mask(cond, df),
        check_names=False,
    )


HOSTILE_STRINGS = [
    "__import__('os').system('del *')",
    "'); import os; ('",
    "x'] ; __import__('os') #",
    'a"b\\c\nd',            # quotes, backslash, saut de ligne : repr doit tenir
    "${jndi:ldap://x}",
    "=CMD|'/C calc'!A0",
]


@pytest.mark.parametrize("payload", HOSTILE_STRINGS)
def test_hostile_value_is_inert_data(backend, payload):
    """Une valeur hostile est comparée comme TEXTE, jamais évaluée.

    On le prouve en exécutant le code généré : le masque vaut False
    partout (aucune ligne ne contient le payload) et l'exécution n'a
    aucun effet de bord possible — l'expression ne contient le payload
    que comme littéral chaîne (repr).
    """
    df = pd.DataFrame({"C": ["a", "b", None]})
    for op in ("==", "contains", "startswith", "endswith"):
        cond = Condition("C", op, payload)
        mask = backend._condition_mask(cond, df)
        assert not mask.any()
        assert_series_equal(_exec_mask(backend, cond, df), mask,
                            check_names=False)


@pytest.mark.parametrize("payload", HOSTILE_STRINGS)
def test_hostile_value_matches_literally_not_as_regex_or_code(backend, payload):
    """Si la donnée CONTIENT réellement le payload, il matche — en littéral."""
    df = pd.DataFrame({"C": [payload, "autre"]})
    cond = Condition("C", "==", payload)
    assert list(backend._condition_mask(cond, df)) == [True, False]
    assert list(_exec_mask(backend, cond, df)) == [True, False]


def test_contains_is_literal_not_regex(backend):
    """`contient` est littéral : les métacaractères regex sont inertes."""
    df = pd.DataFrame({"C": ["a.*b", "aXXb", "prix (HT)"]})
    cond = Condition("C", "contains", ".*")
    mask = backend._condition_mask(cond, df)
    assert list(mask) == [True, False, False]  # une regex matcherait aXXb
    assert_series_equal(_exec_mask(backend, cond, df), mask, check_names=False)
    # Parenthèse non fermée : une regex lèverait, le littéral matche.
    cond = Condition("C", "contains", "(HT")
    assert list(backend._condition_mask(cond, df)) == [False, False, True]


def test_hostile_column_name_stays_a_key(backend):
    """Un nom de colonne hostile n'est qu'une clé absente → KeyError propre
    (StepError côté pipeline), jamais du code."""
    df = pd.DataFrame({"C": [1]})
    cond = Condition("'] ; __import__('os') #", "==", 1)
    with pytest.raises(KeyError):
        backend._condition_mask(cond, df)
    code = f"mask = {backend._condition_mask_code(cond, 'df')}"
    with pytest.raises(KeyError):
        exec(code, {"df": df.copy(), "pd": pd})


def test_no_eval_exec_query_in_condition_code_paths():
    """Preuve statique (AST) : aucun APPEL à eval/exec/compile/__import__
    ni à df.query/df.eval dans la brique condition ni dans sa traduction
    backend — les docstrings peuvent en parler, le code jamais."""
    import ast
    import inspect
    import textwrap

    import core.condition as condition_module
    from core.backends.pandas_backend import PandasBackend

    forbidden_names = {"eval", "exec", "compile", "__import__"}
    forbidden_attrs = {"query", "eval"}

    def calls_of(source: str):
        tree = ast.parse(textwrap.dedent(source))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                func = node.func
                if isinstance(func, ast.Name):
                    assert func.id not in forbidden_names, ast.dump(node)
                if isinstance(func, ast.Attribute):
                    assert func.attr not in forbidden_attrs, ast.dump(node)

    calls_of(inspect.getsource(condition_module))
    calls_of(inspect.getsource(PandasBackend._condition_mask))
    calls_of(inspect.getsource(PandasBackend._condition_mask_code))
    calls_of(inspect.getsource(PandasBackend._apply_filter_rows))
    calls_of(inspect.getsource(PandasBackend._code_filter_rows))
