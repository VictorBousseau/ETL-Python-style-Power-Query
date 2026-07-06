"""Fixtures communes : DataFrame d'exemple + backend pandas.

Convention de test pour CHAQUE transformation :
1. l'applier produit le résultat attendu (y compris cas limites : NA…) ;
2. le code généré, exécuté tel quel via ``exec``, produit un DataFrame
   strictement identique au résultat de l'applier.
"""

import pandas as pd
import pytest

from core.backends import PandasBackend


@pytest.fixture
def backend() -> PandasBackend:
    return PandasBackend()


@pytest.fixture
def df() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "Produit": ["A", "B", "A", None, "B"],
            "Région": ["Nord", "Nord", "Sud", "Sud", "Nord"],
            "Montant": [10.0, 20.0, 30.0, 40.0, 50.0],
            "Montant HT": [8.0, 16.0, 24.0, 32.0, 40.0],  # nom avec espace
            "Quantité": [1.0, None, 3.0, 4.0, None],       # float avec NA
        }
    )


def exec_generated(code: str, df: pd.DataFrame) -> pd.DataFrame:
    """Exécute le code généré comme le ferait un utilisateur (copier-coller)."""
    scope = {"df": df.copy(), "pd": pd}
    exec(code, scope)
    return scope["df"]
