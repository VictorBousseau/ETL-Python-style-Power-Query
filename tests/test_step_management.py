# -*- coding: utf-8 -*-
"""Tests de la gestion d'étapes du Pipeline : suppression, déplacement,
invalidation ciblée du cache, et dépendances cassées (StepError propre,
amont utilisable)."""

import pandas as pd
import pytest
from pandas.testing import assert_frame_equal

from core import Pipeline, StepError
from core.steps import (
    ChangeTypeStep,
    FilterRowsStep,
    GroupByStep,
    LoadExcelStep,
    RenameColumnStep,
    SortRowsStep,
)


@pytest.fixture
def pipeline(backend, df, tmp_path) -> Pipeline:
    """load → filtre Montant > 15 → group by Région → rename Montant_sum→CA."""
    path = tmp_path / "src.xlsx"
    df.to_excel(path, index=False)
    pipe = Pipeline(backend)
    pipe.add_step(LoadExcelStep(path=str(path)))
    pipe.add_step(FilterRowsStep(column="Montant", op=">", value=15.0))
    pipe.add_step(GroupByStep(by=["Région"], aggregations=[["Montant", "sum"]]))
    pipe.add_step(RenameColumnStep(old="Montant_sum", new="CA"))
    return pipe


def test_remove_middle_step_recomputes(backend, pipeline):
    assert list(pipeline.run()["CA"]) == [70.0, 70.0]  # Nord: 20+50, Sud: 30+40
    pipeline.remove_step(1)  # retire le filtre
    assert list(pipeline.run()["CA"]) == [80.0, 70.0]  # Nord: 10+20+50


def test_remove_invalidates_cache_from_index_only(pipeline):
    pipeline.run()
    source_result = pipeline._cache[0]
    assert len(pipeline._cache) == 4
    pipeline.remove_step(2)  # invalide à partir de l'index 2
    assert len(pipeline._cache) == 2
    pipeline_result = pipeline.result_at(0)
    # L'amont n'a PAS été recalculé : même objet, pas de relecture Excel.
    assert pipeline_result is source_result


def test_move_step_recomputes(backend, df, tmp_path):
    path = tmp_path / "src2.xlsx"
    df.to_excel(path, index=False)
    pipe = Pipeline(backend)
    pipe.add_step(LoadExcelStep(path=str(path)))
    pipe.add_step(FilterRowsStep(column="Montant", op=">", value=15.0))
    pipe.add_step(SortRowsStep(by=["Montant"], ascending=[False]))
    before = pipe.run()
    # Filtre et tri commutent : le déplacement change l'ordre des étapes
    # mais pas le résultat final.
    pipe.move_step(2, 1)
    assert [s.kind for s in pipe.steps] == ["load_excel", "sort_rows", "filter_rows"]
    assert_frame_equal(pipe.run(), before)


def test_broken_dependency_raises_clean_steperror(pipeline):
    pipeline.run()
    # Supprimer le group by : le rename aval référence Montant_sum → cassé.
    pipeline.remove_step(2)
    with pytest.raises(StepError) as excinfo:
        pipeline.run()
    err = excinfo.value
    assert err.index == 2  # le rename, désormais à l'index 2
    assert "Montant_sum" in str(err)
    # L'amont reste utilisable : aperçu à l'étape précédente OK.
    upstream = pipeline.preview_at(err.index - 1)
    assert upstream.total_rows == 4  # filtre appliqué (Montant > 15)
    # Et le code se génère toujours (génération statique, pour inspection).
    assert "rename" in pipeline.generate_code()


def test_broken_dependency_by_move(pipeline):
    pipeline.run()
    # Monter le rename AVANT le group by : Montant_sum n'existe pas encore.
    pipeline.move_step(3, 1)
    with pytest.raises(StepError) as excinfo:
        pipeline.run()
    assert excinfo.value.index == 1
    # Réparer en le redescendant : tout refonctionne.
    pipeline.move_step(1, 3)
    assert list(pipeline.run()["CA"]) == [70.0, 70.0]


def test_replace_step_invalidates_cache_from_index(pipeline):
    """Édition d'étape : remplacement EN PLACE + recalcul depuis l'index."""
    pipeline.run()
    source_result = pipeline._cache[0]
    pipeline.replace_step(1, FilterRowsStep(column="Montant", op=">", value=25.0))
    assert len(pipeline._cache) == 1  # invalidé à partir de l'étape modifiée
    out = pipeline.run()
    assert pipeline._cache[0] is source_result  # l'amont n'est pas recalculé
    assert list(out["CA"]) == [50.0, 70.0]  # seuil 25 : Nord=50, Sud=30+40
    assert pipeline.steps[1].value == 25.0  # position inchangée


def test_pipeline_repairable_after_error(pipeline):
    pipeline.remove_step(2)  # casse le rename
    with pytest.raises(StepError):
        pipeline.run()
    pipeline.remove_step(2)  # supprime l'étape fautive
    out = pipeline.run()
    assert "Montant" in out.columns  # état : load + filtre
    assert len(out) == 4
