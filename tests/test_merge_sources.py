# -*- coding: utf-8 -*-
"""Jointures entre sources : les 6 types, la politique de colonnes-clés
(une seule colonne, nom de gauche, coalescée sur right/full), les
suffixes nommés, les anti-jointures sans multiplication de lignes — et
le miroir exec(code) == run() sur projet complet à chaque fois."""

import pandas as pd
import pytest
from pandas.testing import assert_frame_equal

from core import Project
from core.steps import LoadExcelStep, MergeSourcesStep

LEFT = pd.DataFrame({"ClientID": [1, 2, 2, 5], "Montant": [10.0, 20.0, 30.0, 50.0]})
RIGHT = pd.DataFrame({"ID": [1, 2, 4], "Ville": ["Angers", "Nantes", "Brest"]})


def _project(backend, tmp_path, right_frame=RIGHT, **merge_kwargs) -> Project:
    left_path = tmp_path / "gauche.xlsx"
    right_path = tmp_path / "droite.xlsx"
    LEFT.to_excel(left_path, sheet_name="Feuil1", index=False)
    right_frame.to_excel(right_path, sheet_name="Feuil1", index=False)

    project = Project(backend)
    clients = project.add_source("clients")
    clients.add_step(LoadExcelStep(path=str(right_path), sheet="Feuil1"))
    commandes = project.add_source("commandes")
    commandes.add_step(LoadExcelStep(path=str(left_path), sheet="Feuil1"))
    kwargs = {
        "right_source": "clients", "how": "left",
        "left_on": ["ClientID"], "right_on": ["ID"],
        "suffixes": ["_commandes", "_clients"],
    }
    kwargs.update(merge_kwargs)
    commandes.add_step(MergeSourcesStep(**kwargs))
    project.set_output("commandes")
    return project


def _run_and_exec(project):
    """run() du projet + exec de son code dans un scope vide, comparés."""
    result = project.run()
    scope = {}
    exec(project.generate_code(), scope)
    assert_frame_equal(scope["df"], result)
    return result


# ---------------------------------------------------------------------------
# Les 6 types de jointure
# ---------------------------------------------------------------------------
def test_left_join(backend, tmp_path):
    result = _run_and_exec(_project(backend, tmp_path, how="left"))
    assert list(result.columns) == ["ClientID", "Montant", "Ville"]
    assert list(result["ClientID"]) == [1, 2, 2, 5]
    assert pd.isna(result.loc[3, "Ville"])  # 5 sans correspondance


def test_inner_join(backend, tmp_path):
    result = _run_and_exec(_project(backend, tmp_path, how="inner"))
    assert list(result["ClientID"]) == [1, 2, 2]


def test_right_join_coalesces_key(backend, tmp_path):
    result = _run_and_exec(_project(backend, tmp_path, how="right"))
    # UNE colonne-clé (nom de gauche), les clés de droite sans
    # correspondance (4) présentes dedans — comportement uniforme.
    assert list(result.columns) == ["ClientID", "Montant", "Ville"]
    assert 4 in list(result["ClientID"])


def test_full_join_coalesces_key(backend, tmp_path):
    result = _run_and_exec(_project(backend, tmp_path, how="full"))
    assert sorted(result["ClientID"]) == [1, 2, 2, 4, 5]
    assert list(result.columns) == ["ClientID", "Montant", "Ville"]


def test_left_anti_keeps_left_columns_only(backend, tmp_path):
    result = _run_and_exec(_project(backend, tmp_path, how="left_anti"))
    assert list(result.columns) == ["ClientID", "Montant"]  # colonnes de gauche
    assert list(result["ClientID"]) == [5]
    assert list(result.index) == [0]  # reset_index


def test_right_anti_keeps_right_columns(backend, tmp_path):
    result = _run_and_exec(_project(backend, tmp_path, how="right_anti"))
    # Colonnes de droite, clé au nom de GAUCHE (politique uniforme).
    assert list(result.columns) == ["ClientID", "Ville"]
    assert list(result["ClientID"]) == [4]


def test_anti_join_no_row_multiplication(backend, tmp_path):
    """Des clés dupliquées à droite ne multiplient PAS les lignes de
    gauche (dédup des clés avant le merge indicateur)."""
    right_dup = pd.DataFrame({"ID": [1, 1, 2, 2], "Ville": ["a", "b", "c", "d"]})
    result = _run_and_exec(_project(backend, tmp_path, right_frame=right_dup,
                                    how="left_anti"))
    assert list(result["ClientID"]) == [5]  # une seule ligne, pas 2×


# ---------------------------------------------------------------------------
# Politique de clés et collisions
# ---------------------------------------------------------------------------
def test_homonym_keys_single_column_no_rename_line(backend, tmp_path):
    right = pd.DataFrame({"ClientID": [1, 2], "Ville": ["Angers", "Nantes"]})
    project = _project(backend, tmp_path, right_frame=right,
                       left_on=["ClientID"], right_on=["ClientID"], how="left")
    result = _run_and_exec(project)
    assert list(result.columns) == ["ClientID", "Montant", "Ville"]
    assert ".rename(" not in project.generate_code()  # pas de renommage inutile


def test_heteronym_keys_single_left_named_column(backend, tmp_path):
    project = _project(backend, tmp_path, how="left")
    result = _run_and_exec(project)
    assert "ID" not in result.columns          # la clé de droite a disparu
    assert "ClientID" in result.columns        # au profit du nom de gauche
    assert "_droite = df_clients.rename(columns={'ID': 'ClientID'})" in (
        project.generate_code()
    )


def test_non_key_collision_uses_named_suffixes(backend, tmp_path):
    right = pd.DataFrame({"ID": [1, 2], "Montant": [99.0, 98.0]})
    result = _run_and_exec(_project(backend, tmp_path, right_frame=right,
                                    how="left"))
    assert "Montant_commandes" in result.columns
    assert "Montant_clients" in result.columns


def test_right_key_rename_collision_refused(backend, tmp_path):
    """La source de droite possède déjà une colonne au nom de la clé de
    gauche → refus explicite (le renommage créerait un doublon)."""
    from core import StepError

    right = pd.DataFrame({"ID": [1, 2], "ClientID": [7, 8]})
    project = _project(backend, tmp_path, right_frame=right, how="left")
    with pytest.raises(StepError, match="contient déjà"):
        project.run()


def test_multiple_key_pairs(backend, tmp_path):
    left_path = tmp_path / "g2.xlsx"
    right_path = tmp_path / "d2.xlsx"
    pd.DataFrame({"A": [1, 1, 2], "B": ["x", "y", "x"], "V": [10, 20, 30]}).to_excel(
        left_path, sheet_name="F", index=False)
    pd.DataFrame({"A2": [1, 2], "B": ["x", "x"], "W": [7, 8]}).to_excel(
        right_path, sheet_name="F", index=False)
    project = Project(backend)
    droite = project.add_source("droite")
    droite.add_step(LoadExcelStep(path=str(right_path), sheet="F"))
    gauche = project.add_source("gauche")
    gauche.add_step(LoadExcelStep(path=str(left_path), sheet="F"))
    gauche.add_step(MergeSourcesStep(
        right_source="droite", how="inner",
        left_on=["A", "B"], right_on=["A2", "B"],
        suffixes=["_g", "_d"],
    ))
    project.set_output("gauche")
    result = _run_and_exec(project)
    assert list(result.columns) == ["A", "B", "V", "W"]
    assert list(result["V"]) == [10, 30]


# ---------------------------------------------------------------------------
# Validation du step
# ---------------------------------------------------------------------------
def test_step_validation():
    ok = {"right_source": "r", "how": "inner", "left_on": ["a"], "right_on": ["b"]}
    with pytest.raises(ValueError, match="type de jointure"):
        MergeSourcesStep(**{**ok, "how": "eval"})
    with pytest.raises(ValueError, match="clés de gauche"):
        MergeSourcesStep(**{**ok, "left_on": []})
    with pytest.raises(ValueError, match="clés de droite"):
        MergeSourcesStep(**{**ok, "right_on": [1]})
    with pytest.raises(ValueError, match="autant de clés"):
        MergeSourcesStep(**{**ok, "left_on": ["a", "b"]})
    with pytest.raises(ValueError, match="suffixes"):
        MergeSourcesStep(**{**ok, "suffixes": ["_x"]})
    with pytest.raises(ValueError, match="suffixes"):
        MergeSourcesStep(**{**ok, "suffixes": ["_x", "_x"]})
    with pytest.raises(ValueError, match="source de droite"):
        MergeSourcesStep(**{**ok, "right_source": ""})


def test_step_label_and_roundtrip():
    step = MergeSourcesStep(right_source="clients", how="left",
                            left_on=["ClientID"], right_on=["ID"])
    assert step.label() == "Jointure gauche avec « clients » (ClientID = ID)"
    assert MergeSourcesStep(**step.params()) == step

    homonym = MergeSourcesStep(right_source="r", how="inner",
                               left_on=["ID"], right_on=["ID"])
    assert "(ID)" in homonym.label()
