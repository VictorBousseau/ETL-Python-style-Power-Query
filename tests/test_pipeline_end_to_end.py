# -*- coding: utf-8 -*-
"""Contrat global : le code généré du pipeline COMPLET, exécuté tel quel,
reproduit exactement le résultat du pipeline (pas seulement étape par
étape — l'enchaînement des coders multi-lignes (group by, nulls) avec
les mono-lignes ne se vérifie qu'à cette échelle).
"""

import pandas as pd
from pandas.testing import assert_frame_equal

from core import Pipeline
from core.steps import (
    AddColumnStep,
    ChangeTypeStep,
    DropColumnsStep,
    FilterRowsStep,
    GroupByStep,
    HandleNullsStep,
    LoadExcelStep,
    RenameColumnStep,
    ReplaceValuesStep,
    SortRowsStep,
)


def _demo_pipeline(backend, tmp_path) -> Pipeline:
    """Pipeline de démo à 10 étapes couvrant TOUTES les transformations,
    avec NA dans les colonnes texte et numériques."""
    frame = pd.DataFrame(
        {
            "Produit": ["Clavier", "Souris", None, "Écran", "Clavier", "Souris"] * 5,
            "Région": ["Nord", "Sud", "Nord", "Est", "Sud", "Nord"] * 5,
            "Quantité": [1.0, None, 3.0, 4.0, None, 6.0] * 5,
            "Montant": [50.0, 150.0, 250.0, 80.0, 320.0, 110.0] * 5,
        }
    )
    path = tmp_path / "demo.xlsx"
    frame.to_excel(path, sheet_name="Ventes", index=False)

    pipeline = Pipeline(backend)
    pipeline.add_step(LoadExcelStep(path=str(path), sheet="Ventes"))
    pipeline.add_step(ChangeTypeStep(column="Quantité", dtype="int"))
    pipeline.add_step(HandleNullsStep(mode="fill_value", columns=["Quantité"], value=0))
    pipeline.add_step(FilterRowsStep(column="Montant", op=">", value=100))
    pipeline.add_step(ReplaceValuesStep(column="Région", old_value="Nord", new_value="N"))
    pipeline.add_step(
        GroupByStep(
            by=["Produit", "Région"],
            aggregations=[["Montant", "sum"], ["Quantité", "mean"]],
        )
    )
    pipeline.add_step(
        AddColumnStep(new_column="Clé", left="Produit", op="concat", right_column="Région")
    )
    pipeline.add_step(RenameColumnStep(old="Montant_sum", new="CA"))
    pipeline.add_step(SortRowsStep(by=["CA"], ascending=[False]))
    pipeline.add_step(DropColumnsStep(columns=["Quantité_mean"]))
    return pipeline


def test_full_pipeline_code_reproduces_run(backend, tmp_path):
    """LE contrat de l'outil : copier-coller le code = revoir l'aperçu."""
    pipeline = _demo_pipeline(backend, tmp_path)
    code = pipeline.generate_code()

    scope = {}  # exécution autonome : les imports viennent du code généré
    exec(code, scope)

    assert_frame_equal(scope["df"], pipeline.run())


def test_full_pipeline_code_is_commented_and_standalone(backend, tmp_path):
    pipeline = _demo_pipeline(backend, tmp_path)
    code = pipeline.generate_code()
    assert code.startswith("import pandas as pd")
    for i, step in enumerate(pipeline.steps):
        assert f"# Étape {i + 1} : {step.label()}" in code


def test_full_pipeline_serialization_roundtrip(backend, tmp_path):
    """Un pipeline sérialisé puis rechargé génère exactement le même code."""
    pipeline = _demo_pipeline(backend, tmp_path)
    clone = Pipeline.from_dict(pipeline.to_dict(), backend)
    assert clone.generate_code() == pipeline.generate_code()
