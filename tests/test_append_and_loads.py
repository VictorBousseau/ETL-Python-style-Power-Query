# -*- coding: utf-8 -*-
"""Empilement de sources (append) et nouvelles sources CSV/Parquet.

Points exigés : union des colonnes (manquantes → NA), PROMOTION DE
DTYPE par pd.concat (Int64 + float64 → Float64 nullable) avec
l'invariant exec == run malgré la promotion, et symétrie
lecture/écriture CSV avec les profils d'export du lot 1.
"""

import pandas as pd
import pytest
from pandas.testing import assert_frame_equal

from core import Project
from core.steps import (
    AppendSourceStep,
    LoadCsvStep,
    LoadExcelStep,
    LoadParquetStep,
)

from .conftest import exec_generated


def _excel_source(project, name, tmp_path, frame):
    path = tmp_path / f"{name}.xlsx"
    frame.to_excel(path, sheet_name="Feuil1", index=False)
    pipeline = project.add_source(name)
    pipeline.add_step(LoadExcelStep(path=str(path), sheet="Feuil1"))
    return pipeline


def _run_and_exec(project):
    result = project.run()
    scope = {}
    exec(project.generate_code(), scope)
    assert_frame_equal(scope["df"], result)
    return result


# ---------------------------------------------------------------------------
# Append
# ---------------------------------------------------------------------------
def test_append_same_schema(backend, tmp_path):
    project = Project(backend)
    _excel_source(project, "a2024", tmp_path,
                  pd.DataFrame({"Produit": ["x"], "Montant": [1.0]}))
    haut = _excel_source(project, "haut", tmp_path,
                         pd.DataFrame({"Produit": ["a", "b"], "Montant": [10.0, 20.0]}))
    haut.add_step(AppendSourceStep(right_source="a2024"))
    project.set_output("haut")
    result = _run_and_exec(project)
    assert list(result["Produit"]) == ["a", "b", "x"]
    assert list(result.index) == [0, 1, 2]  # ignore_index


def test_append_union_of_columns_fills_na(backend, tmp_path):
    project = Project(backend)
    _excel_source(project, "bas", tmp_path,
                  pd.DataFrame({"Produit": ["x"], "Remise": [0.1]}))
    haut = _excel_source(project, "haut", tmp_path,
                         pd.DataFrame({"Produit": ["a"], "Montant": [10.0]}))
    haut.add_step(AppendSourceStep(right_source="bas"))
    project.set_output("haut")
    result = _run_and_exec(project)
    # Union : colonnes de la table courante d'abord, puis les nouvelles.
    assert list(result.columns) == ["Produit", "Montant", "Remise"]
    assert pd.isna(result.loc[1, "Montant"])  # absente en bas → NA
    assert pd.isna(result.loc[0, "Remise"])   # absente en haut → NA


def test_append_dtype_promotion_int64_float64(backend, tmp_path):
    """LE cas demandé : Montant en Int64 nullable d'un côté, float64 de
    l'autre → pd.concat promeut en Float64 NULLABLE, et le code généré
    (même pd.concat) reproduit exactement le résultat."""
    from core.steps import ChangeTypeStep

    project = Project(backend)
    _excel_source(project, "flottants", tmp_path,
                  pd.DataFrame({"Montant": [1.5, 2.5]}))
    entiers = _excel_source(project, "entiers", tmp_path,
                            pd.DataFrame({"Montant": [1, 2]}))
    entiers.add_step(ChangeTypeStep(column="Montant", dtype="int"))  # → Int64
    assert str(project.run("entiers")["Montant"].dtype) == "Int64"

    entiers.add_step(AppendSourceStep(right_source="flottants"))
    project.set_output("entiers")
    result = _run_and_exec(project)  # exec == run malgré la promotion
    assert str(result["Montant"].dtype) == "Float64"  # promotion nullable
    assert list(result["Montant"]) == [1.0, 2.0, 1.5, 2.5]


def test_append_chainable_and_anti_cycle(backend, tmp_path):
    project = Project(backend)
    _excel_source(project, "b1", tmp_path, pd.DataFrame({"X": [1]}))
    _excel_source(project, "b2", tmp_path, pd.DataFrame({"X": [2]}))
    total = _excel_source(project, "total", tmp_path, pd.DataFrame({"X": [0]}))
    total.add_step(AppendSourceStep(right_source="b1"))
    total.add_step(AppendSourceStep(right_source="b2"))
    project.set_output("total")
    assert list(_run_and_exec(project)["X"]) == [0, 1, 2]
    # L'append alimente le graphe comme la jointure.
    assert project.dependencies("total") == {"b1", "b2"}
    assert project.dependents("b1") == {"total"}


def test_append_step_validation_and_label():
    step = AppendSourceStep(right_source="ventes 2025")
    assert step.label() == "Empilé avec « ventes 2025 »"
    assert AppendSourceStep(**step.params()) == step
    with pytest.raises(ValueError, match="empilement"):
        AppendSourceStep(right_source="")


# ---------------------------------------------------------------------------
# Sources CSV : symétrie lecture/écriture avec les profils d'export lot 1
# ---------------------------------------------------------------------------
FRAME = pd.DataFrame({
    "Produit": ["Clé à molette", "Écrou"],   # accents : éprouve l'encodage
    "Montant": [10.5, 20.25],                # décimales : éprouve decimal=
})


def test_csv_roundtrip_fr_profile(backend, tmp_path):
    """Un CSV écrit par l'export FR du lot 1 se relit à l'identique."""
    path = tmp_path / "export_fr.csv"
    backend.write_csv(FRAME, str(path))  # défaut lot 1 : ; + virgule + utf-8-sig
    step = LoadCsvStep(path=str(path))   # défaut lot 4 : le même profil
    result = backend.apply_step(step, None)
    assert_frame_equal(result, FRAME)
    assert_frame_equal(exec_generated(backend.code_for(step, "df"), FRAME), result)


def test_csv_roundtrip_standard_export(backend, tmp_path):
    """L'export « standard » du lot 1 (qui écrit toujours utf-8-sig) se
    relit avec sep=','/decimal='.' — utf-8-sig relit aussi bien un
    fichier utf-8 sans BOM, c'est le profil le plus sûr."""
    path = tmp_path / "export_std.csv"
    backend.write_csv(FRAME, str(path), sep=",", decimal=".")
    step = LoadCsvStep(path=str(path), sep=",", decimal=".", encoding="utf-8-sig")
    result = backend.apply_step(step, None)
    assert_frame_equal(result, FRAME)


def test_csv_standard_profile_reads_plain_utf8(backend, tmp_path):
    """Le profil « standard » lit un CSV utf-8 sans BOM du monde réel."""
    path = tmp_path / "monde.csv"
    path.write_text("Produit,Montant\nClé,10.5\n", encoding="utf-8")
    step = LoadCsvStep(path=str(path), sep=",", decimal=".", encoding="utf-8")
    result = backend.apply_step(step, None)
    assert result.loc[0, "Produit"] == "Clé"
    assert result.loc[0, "Montant"] == 10.5


def test_csv_latin1_fallback(backend, tmp_path):
    path = tmp_path / "legacy.csv"
    path.write_bytes("Produit;Montant\nClé;10,5\n".encode("latin-1"))
    step = LoadCsvStep(path=str(path), encoding="latin-1")
    result = backend.apply_step(step, None)
    assert result.loc[0, "Produit"] == "Clé"
    assert result.loc[0, "Montant"] == 10.5
    assert_frame_equal(exec_generated(backend.code_for(step, "df"), FRAME), result)


def test_csv_step_whitelists():
    with pytest.raises(ValueError, match="séparateur"):
        LoadCsvStep(path="x.csv", sep="||")
    with pytest.raises(ValueError, match="décimale"):
        LoadCsvStep(path="x.csv", decimal=";")
    with pytest.raises(ValueError, match="encodage"):
        LoadCsvStep(path="x.csv", encoding="cp437; import os")
    with pytest.raises(ValueError, match="identiques"):
        LoadCsvStep(path="x.csv", sep=",", decimal=",")


def test_csv_profiles_match_lot1_exports():
    fr = LoadCsvStep.PROFILES["CSV point-virgule — Excel FR"]
    assert fr == {"sep": ";", "decimal": ",", "encoding": "utf-8-sig"}
    std = LoadCsvStep.PROFILES["CSV virgule — standard"]
    assert std == {"sep": ",", "decimal": ".", "encoding": "utf-8"}


# ---------------------------------------------------------------------------
# Source Parquet
# ---------------------------------------------------------------------------
def test_parquet_roundtrip(backend, tmp_path):
    path = tmp_path / "data.parquet"
    typed = pd.DataFrame({
        "Produit": pd.array(["a", None], dtype="string"),
        "Montant": pd.array([1, None], dtype="Int64"),  # dtypes embarqués
    })
    typed.to_parquet(path)
    step = LoadParquetStep(path=str(path))
    result = backend.apply_step(step, None)
    assert str(result["Montant"].dtype) == "Int64"  # types préservés
    assert_frame_equal(result, typed)
    assert_frame_equal(exec_generated(backend.code_for(step, "df"), FRAME), result)


def test_hostile_json_load_csv_rejected(backend, tmp_path):
    """Un .json avec un encodage/séparateur hostile → rejet propre."""
    import json

    from core.serialization import PipelineFileError, load_project

    doc = {
        "format_version": 1, "app": "pyquery",
        "sources": {"main": {"steps": [
            {"kind": "load_csv", "params": {
                "path": "x.csv", "encoding": "utf-8'); import os #"}},
        ]}},
        "output": "main",
    }
    file = tmp_path / "evil_csv.json"
    file.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(PipelineFileError, match="paramètres invalides"):
        load_project(file, backend)
