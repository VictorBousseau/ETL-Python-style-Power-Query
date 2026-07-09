# -*- coding: utf-8 -*-
"""Tests du format .json de pipeline : roundtrip fichier + SÉCURITÉ.

Le contrat de sécurité : la reconstruction passe uniquement par le
registre kind → classe ; tout contenu inattendu est rejeté par une
PipelineFileError AVANT toute exécution. Jamais d'eval/exec/import
piloté par le fichier.
"""

import json

import pytest

from core import Pipeline
from core.serialization import (
    FORMAT_VERSION,
    PipelineFileError,
    load_pipeline,
    pipeline_to_document,
    save_pipeline,
)
from core.steps import ChangeTypeStep, FilterRowsStep, GroupByStep, LoadExcelStep


@pytest.fixture
def pipeline(backend, df, tmp_path) -> Pipeline:
    path = tmp_path / "src.xlsx"
    df.to_excel(path, index=False)
    pipe = Pipeline(backend)
    pipe.add_step(LoadExcelStep(path=str(path), sheet=0))
    pipe.add_step(ChangeTypeStep(column="Quantité", dtype="int"))
    pipe.add_step(FilterRowsStep(column="Montant", op=">", value=15.0))
    pipe.add_step(GroupByStep(by=["Région"], aggregations=[["Montant", "sum"]]))
    return pipe


def _valid_document(pipeline) -> dict:
    return pipeline_to_document(pipeline)


# ---------------------------------------------------------------------------
# Roundtrip fichier
# ---------------------------------------------------------------------------
def test_file_roundtrip_identical(backend, pipeline, tmp_path):
    file = tmp_path / "pipeline.json"
    save_pipeline(pipeline, file)
    clone = load_pipeline(file, backend)
    assert [s.to_dict() for s in clone.steps] == [s.to_dict() for s in pipeline.steps]
    assert clone.generate_code() == pipeline.generate_code()
    # Et le clone s'exécute : même résultat.
    assert clone.run().equals(pipeline.run())


def test_document_structure(pipeline):
    doc = pipeline_to_document(pipeline)
    assert doc["format_version"] == FORMAT_VERSION == 1
    assert list(doc["sources"]) == ["main"]       # extensible : sources nommées
    assert doc["output"] == "main"
    assert len(doc["sources"]["main"]["steps"]) == 4


def test_file_is_utf8_readable(pipeline, tmp_path):
    file = tmp_path / "pipeline.json"
    save_pipeline(pipeline, file)
    text = file.read_text(encoding="utf-8")
    assert "Quantité" in text  # ensure_ascii=False : accents lisibles


# ---------------------------------------------------------------------------
# Sécurité : contenus hostiles ou inattendus → rejet propre, zéro exécution
# ---------------------------------------------------------------------------
def test_unknown_kind_rejected(backend, pipeline, tmp_path):
    doc = _valid_document(pipeline)
    doc["sources"]["main"]["steps"][1] = {
        "kind": "os.system",  # kind bidon « inquiétant »
        "params": {"command": "echo pwned"},
    }
    file = tmp_path / "evil.json"
    file.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(PipelineFileError, match="inconnu.*os.system"):
        load_pipeline(file, backend)


def test_unexpected_param_rejected(backend, pipeline, tmp_path):
    doc = _valid_document(pipeline)
    # Champ inattendu injecté dans une étape légitime.
    doc["sources"]["main"]["steps"][1]["params"]["__import__"] = "os"
    file = tmp_path / "evil2.json"
    file.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(PipelineFileError, match="paramètres invalides"):
        load_pipeline(file, backend)


def test_invalid_param_value_rejected(backend, pipeline, tmp_path):
    doc = _valid_document(pipeline)
    doc["sources"]["main"]["steps"][1]["params"]["dtype"] = "exec"  # dtype inconnu
    file = tmp_path / "evil3.json"
    file.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(PipelineFileError, match="paramètres invalides"):
        load_pipeline(file, backend)


def test_future_version_rejected_with_clear_message(backend, pipeline, tmp_path):
    doc = _valid_document(pipeline)
    doc["format_version"] = 2
    file = tmp_path / "future.json"
    file.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(PipelineFileError, match="version 2 non supporté"):
        load_pipeline(file, backend)


def test_multi_source_rejected_not_half_read(backend, pipeline, tmp_path):
    # Point d'extension graphe : un fichier multi-sources (futur format)
    # est rejeté explicitement, pas interprété partiellement.
    doc = _valid_document(pipeline)
    doc["sources"]["clients"] = {"steps": doc["sources"]["main"]["steps"][:1]}
    file = tmp_path / "graph.json"
    file.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(PipelineFileError, match="multi-sources"):
        load_pipeline(file, backend)


def test_unknown_root_keys_tolerated(backend, pipeline, tmp_path):
    # Compat ascendante : un fichier v1 enrichi de métadonnées reste lisible.
    doc = _valid_document(pipeline)
    doc["metadata"] = {"author": "victor", "created": "2026-07-06"}
    file = tmp_path / "enriched.json"
    file.write_text(json.dumps(doc), encoding="utf-8")
    assert len(load_pipeline(file, backend).steps) == 4


@pytest.mark.parametrize(
    "mutate",
    [
        lambda d: d.pop("format_version"),
        lambda d: d.update(format_version="1"),      # str au lieu d'int
        lambda d: d.pop("sources"),
        lambda d: d.update(sources={}),
        lambda d: d["sources"]["main"].pop("steps"),
        lambda d: d["sources"]["main"].update(steps=[]),
        lambda d: d["sources"]["main"]["steps"].__setitem__(0, "pas un objet"),
        lambda d: d["sources"]["main"]["steps"][0].pop("kind"),
        lambda d: d["sources"]["main"]["steps"][0].pop("params"),
    ],
)
def test_malformed_documents_rejected(backend, pipeline, tmp_path, mutate):
    doc = _valid_document(pipeline)
    mutate(doc)
    file = tmp_path / "bad.json"
    file.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(PipelineFileError):
        load_pipeline(file, backend)


def test_not_json_rejected(backend, tmp_path):
    file = tmp_path / "notjson.json"
    file.write_text("{ceci n'est pas du json", encoding="utf-8")
    with pytest.raises(PipelineFileError, match="JSON invalide"):
        load_pipeline(file, backend)


def test_missing_file_clean_error(backend, tmp_path):
    with pytest.raises(PipelineFileError, match="lecture impossible"):
        load_pipeline(tmp_path / "absent.json", backend)


# ---------------------------------------------------------------------------
# Sécurité lot 3 : condition malveillante IMBRIQUÉE dans une étape.
# La validation stricte doit descendre récursivement jusqu'à chaque
# condition du tableau — le chargement du fichier ENTIER échoue
# proprement, rien n'est exécuté.
# ---------------------------------------------------------------------------
def _doc_with_step(pipeline, step_entry: dict) -> dict:
    doc = pipeline_to_document(pipeline)
    doc["sources"]["main"]["steps"].append(step_entry)
    return doc


#: Étapes hostiles : dans chaque cas, la 1re condition est légitime et
#: le poison est enfoui plus profond (2e condition, branche, issue).
HOSTILE_CONDITION_STEPS = [
    # filter_conditions : opérateur hors whitelist dans la 2e condition.
    {"kind": "filter_conditions", "params": {"conditions": [
        {"column": "Montant", "op": ">", "value": 10},
        {"column": "Montant", "op": "eval", "value": "__import__('os')"},
    ], "combine": "and"}},
    # filter_conditions : valeur non scalaire (objet) dans une condition.
    {"kind": "filter_conditions", "params": {"conditions": [
        {"column": "Montant", "op": "==", "value": {"__reduce__": "os.system"}},
    ], "combine": "or"}},
    # filter_conditions : clé inattendue dans une condition.
    {"kind": "filter_conditions", "params": {"conditions": [
        {"column": "Montant", "op": ">", "value": 1, "exec": "os.system"},
    ], "combine": "and"}},
    # filter_conditions : combinateur hors whitelist.
    {"kind": "filter_conditions", "params": {"conditions": [
        {"column": "Montant", "op": ">", "value": 1},
    ], "combine": "eval"}},
    # conditional_column : opérateur hostile dans la condition d'une branche.
    {"kind": "conditional_column", "params": {
        "new_column": "X",
        "branches": [
            {"condition": {"column": "Montant", "op": ">", "value": 1},
             "value": "ok"},
            {"condition": {"column": "Montant", "op": "query",
                           "value": "@pd.eval"}, "value": "pwned"},
        ],
        "else_value": "n", "else_column": None}},
    # conditional_column : issue de branche non scalaire.
    {"kind": "conditional_column", "params": {
        "new_column": "X",
        "branches": [
            {"condition": {"column": "Montant", "op": "isna"},
             "value": ["import", "os"]},
        ],
        "else_value": 0, "else_column": None}},
    # conditional_column : clé inattendue dans une branche.
    {"kind": "conditional_column", "params": {
        "new_column": "X",
        "branches": [
            {"condition": {"column": "Montant", "op": "isna"},
             "value": 1, "eval": "os.system"},
        ],
        "else_value": 0, "else_column": None}},
]


@pytest.mark.parametrize("entry", HOSTILE_CONDITION_STEPS,
                         ids=[f"hostile_{i}" for i in range(len(HOSTILE_CONDITION_STEPS))])
def test_hostile_nested_condition_fails_whole_file(backend, pipeline, tmp_path, entry):
    doc = _doc_with_step(pipeline, entry)
    file = tmp_path / "evil_condition.json"
    file.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(PipelineFileError, match="paramètres invalides"):
        load_pipeline(file, backend)


# ---------------------------------------------------------------------------
# Sécurité lot 4 : graphe multi-sources hostile → PipelineFileError,
# rien d'exécuté. Validation récursive comme pour les conditions.
# ---------------------------------------------------------------------------
def _two_source_document(pipeline) -> dict:
    """Document valide à deux sources : « main » + « clients » jointe."""
    doc = pipeline_to_document(pipeline)
    load = dict(doc["sources"]["main"]["steps"][0])  # même fichier, peu importe
    doc["sources"]["clients"] = {"steps": [load]}
    doc["sources"]["main"]["steps"].append({
        "kind": "merge",
        "params": {"right_source": "clients", "how": "left",
                   "left_on": ["Région"], "right_on": ["Région"],
                   "suffixes": ["_main", "_clients"]},
    })
    return doc


def test_multi_source_document_roundtrips(backend, pipeline, tmp_path):
    from core.serialization import load_project, project_to_document, save_project

    doc = _two_source_document(pipeline)
    file = tmp_path / "multi.json"
    file.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    project = load_project(file, backend)
    assert set(project.sources) == {"main", "clients"}
    assert project.output == "main"
    file2 = tmp_path / "multi2.json"
    save_project(project, file2)
    clone = load_project(file2, backend)
    assert project_to_document(clone) == project_to_document(project)
    assert clone.generate_code() == project.generate_code()


def test_legacy_mono_source_loads_as_project(backend, pipeline, tmp_path):
    """Un .json v1/v1.5 mono-source se recharge tel quel en projet."""
    from core.serialization import load_project

    file = tmp_path / "legacy.json"
    save_pipeline(pipeline, file)
    project = load_project(file, backend)
    assert list(project.sources) == ["main"]
    assert project.output == "main"
    assert project.generate_code() == pipeline.generate_code()  # byte-identique


@pytest.mark.parametrize("mutate,message", [
    # Référence de source inexistante.
    (lambda d: d["sources"]["main"]["steps"][-1]["params"].update(
        right_source="fantome"), "inexistante"),
    # Cycle : clients joint main qui joint clients.
    (lambda d: d["sources"]["clients"]["steps"].append({
        "kind": "merge",
        "params": {"right_source": "main", "how": "inner",
                   "left_on": ["Région"], "right_on": ["Région"]},
    }), "cycle"),
    # output vers une source inexistante.
    (lambda d: d.update(output="fantome"), "output"),
    # Type de jointure hors whitelist.
    (lambda d: d["sources"]["main"]["steps"][-1]["params"].update(
        how="exec"), "paramètres invalides"),
    # Clés non scalaires / structure invalide.
    (lambda d: d["sources"]["main"]["steps"][-1]["params"].update(
        left_on=[{"code": "x"}]), "paramètres invalides"),
    (lambda d: d["sources"]["main"]["steps"][-1]["params"].update(
        left_on="Région"), "paramètres invalides"),
    # Suffixes hostiles.
    (lambda d: d["sources"]["main"]["steps"][-1]["params"].update(
        suffixes=[";import os", ";import os"]), "paramètres invalides"),
    # Deux noms de sources qui produisent la même variable de code.
    (lambda d: d["sources"].update({"Main": d["sources"]["clients"]}), "collision"),
])
def test_hostile_multi_source_rejected(backend, pipeline, tmp_path, mutate, message):
    doc = _two_source_document(pipeline)
    mutate(doc)
    file = tmp_path / "evil_graph.json"
    file.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    from core.serialization import load_project
    with pytest.raises(PipelineFileError, match=message):
        load_project(file, backend)


def test_valid_condition_steps_roundtrip(backend, pipeline, tmp_path):
    """Contre-épreuve : les mêmes kinds avec des conditions saines
    s'enregistrent et se rechargent à l'identique."""
    from core.condition import Condition
    from core.steps import ConditionalColumnStep, FilterConditionsStep

    pipeline.add_step(FilterConditionsStep(
        conditions=[
            Condition("Région", "isin", ["Nord", "Sud"]),
            Condition("Montant_sum", ">", 0),
        ],
        combine="and",
    ))
    pipeline.add_step(ConditionalColumnStep(
        new_column="Niveau",
        branches=[{"condition": Condition("Montant_sum", ">=", 50.0),
                   "value": "haut"}],
        else_value="bas",
    ))
    file = tmp_path / "lot3.json"
    save_pipeline(pipeline, file)
    clone = load_pipeline(file, backend)
    assert [s.to_dict() for s in clone.steps] == [s.to_dict() for s in pipeline.steps]
    assert clone.generate_code() == pipeline.generate_code()
