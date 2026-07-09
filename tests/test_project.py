# -*- coding: utf-8 -*-
"""Tests du graphe multi-sources (`core.project.Project`) : résolution,
tri topologique, cycles, gestion des sources, et surtout le CACHE
TRANSITIF à l'étape près."""

import pandas as pd
import pytest

from core import Pipeline, Project, ProjectError, StepError
from core.naming import source_var
from core.steps import (
    FilterRowsStep,
    LoadExcelStep,
    MergeSourcesStep,
    RenameColumnStep,
    SortRowsStep,
)


def _write(tmp_path, name, frame):
    path = tmp_path / f"{name}.xlsx"
    frame.to_excel(path, sheet_name="Feuil1", index=False)
    return str(path)


@pytest.fixture
def files(tmp_path):
    return {
        "clients": _write(tmp_path, "clients", pd.DataFrame(
            {"ID": [1, 2, 3], "Ville": ["Angers", "Nantes", "Tours"]}
        )),
        "commandes": _write(tmp_path, "commandes", pd.DataFrame(
            {"ClientID": [1, 2, 2, 4], "Montant": [10.0, 20.0, 30.0, 40.0]}
        )),
        "autre": _write(tmp_path, "autre", pd.DataFrame(
            {"X": [3, 1, 2]}
        )),
    }


def _merge_step(right="clients"):
    return MergeSourcesStep(
        right_source=right, how="left",
        left_on=["ClientID"], right_on=["ID"],
        suffixes=["_commandes", "_clients"],
    )


@pytest.fixture
def project(backend, files) -> Project:
    """clients ← commandes (jointure) ; « autre » indépendante."""
    project = Project(backend)
    clients = project.add_source("clients")
    clients.add_step(LoadExcelStep(path=files["clients"], sheet="Feuil1"))
    commandes = project.add_source("commandes")
    commandes.add_step(LoadExcelStep(path=files["commandes"], sheet="Feuil1"))
    commandes.add_step(_merge_step())
    commandes.add_step(RenameColumnStep(old="Ville", new="Ville client"))
    autre = project.add_source("autre")
    autre.add_step(LoadExcelStep(path=files["autre"], sheet="Feuil1"))
    autre.add_step(SortRowsStep(by=["X"], ascending=[True]))
    return project


# ---------------------------------------------------------------------------
# Résolution et graphe
# ---------------------------------------------------------------------------
def test_merge_resolves_other_source(project):
    result = project.run("commandes")
    assert list(result.columns) == ["ClientID", "Montant", "Ville client"]
    assert list(result["Ville client"])[:3] == ["Angers", "Nantes", "Nantes"]
    assert pd.isna(result.loc[3, "Ville client"])  # client 4 : pas de correspondance


def test_dependencies_and_dependents(project):
    assert project.dependencies("commandes") == {"clients"}
    assert project.dependencies("clients") == set()
    assert project.dependents("clients") == {"commandes"}
    assert project.dependents("autre") == set()


def test_topological_order(project):
    order = project.topological_order()
    assert order.index("clients") < order.index("commandes")
    assert set(order) == {"clients", "commandes", "autre"}


def test_output_defaults_to_first_source(project):
    assert project.output == "clients"
    project.set_output("commandes")
    assert project.run().shape == project.run("commandes").shape


def test_missing_reference_is_step_error(project):
    commandes = project.sources["commandes"]
    commandes.replace_step(1, _merge_step(right="fantome"))
    with pytest.raises(StepError) as err:
        project.run("commandes")
    assert err.value.index == 1
    assert "introuvable" in str(err.value)
    # L'amont de la jointure reste utilisable.
    assert commandes.result_at(0) is not None


def test_runtime_cycle_detected_never_hangs(backend, files):
    project = Project(backend)
    a = project.add_source("a")
    a.add_step(LoadExcelStep(path=files["clients"], sheet="Feuil1"))
    a.add_step(MergeSourcesStep(right_source="b", how="inner",
                                left_on=["ID"], right_on=["ID"]))
    b = project.add_source("b")
    b.add_step(LoadExcelStep(path=files["clients"], sheet="Feuil1"))
    b.add_step(MergeSourcesStep(right_source="a", how="inner",
                                left_on=["ID"], right_on=["ID"]))
    with pytest.raises(StepError, match="cycle"):
        project.run("a")
    with pytest.raises(ProjectError, match="cycle"):
        project.topological_order()


def test_source_in_error_reported_clearly(project, files):
    clients = project.sources["clients"]
    clients.add_step(FilterRowsStep(column="Inexistante", op="isna"))
    with pytest.raises(StepError) as err:
        project.run("commandes")
    assert "clients" in str(err.value) and "en erreur" in str(err.value)


# ---------------------------------------------------------------------------
# Gestion des sources
# ---------------------------------------------------------------------------
def test_add_source_name_conflicts_rejected(project):
    with pytest.raises(ProjectError, match="existe déjà"):
        project.add_source("clients")
    with pytest.raises(ProjectError, match="collision"):
        project.add_source("Clients")  # même variable df_clients
    with pytest.raises(ProjectError, match="vide"):
        project.add_source("  ")


def test_rename_source_rewrites_references(project):
    project.rename_source("clients", "annuaire")
    step = project.sources["commandes"].steps[1]
    assert step.right_source == "annuaire"
    assert "annuaire" in project.sources
    assert project.output == "annuaire"  # l'output suit le renommage
    result = project.run("commandes")   # et tout s'exécute encore
    assert "Ville client" in result.columns
    assert "df_annuaire" in project.generate_code()


def test_remove_source_breaks_dependents_cleanly(project):
    assert project.dependents("clients") == {"commandes"}  # l'UI confirme avec ça
    project.remove_source("clients")
    with pytest.raises(StepError, match="introuvable"):
        project.run("commandes")
    assert project.output == "commandes"  # repli sur la première restante


# ---------------------------------------------------------------------------
# CACHE TRANSITIF — le point délicat du lot
# ---------------------------------------------------------------------------
def test_cache_invalidation_is_transitive_and_step_precise(project):
    clients = project.sources["clients"]
    commandes = project.sources["commandes"]
    autre = project.sources["autre"]
    # Remplit tous les caches.
    project.run("commandes")
    project.run("autre")
    assert len(clients._cache) == 1
    assert len(commandes._cache) == 3
    assert len(autre._cache) == 2

    # Mutation dans CLIENTS (amont) : ajoute un filtre.
    clients.add_step(FilterRowsStep(column="ID", op="<=", value=2))

    assert len(clients._cache) == 1        # invalidée à partir de l'étape ajoutée
    # COMMANDES : tronquée à partir de sa jointure (index 1) — l'étape
    # amont (import, index 0) reste en cache.
    assert len(commandes._cache) == 1
    # AUTRE, indépendante : cache INTACT.
    assert len(autre._cache) == 2

    # Et le recalcul reflète la mutation (le filtre ID <= 2 ne change
    # rien ici : les clients 1 et 2 restent, 4 n'a jamais correspondu).
    result = project.run("commandes")
    assert list(result["Ville client"])[:3] == ["Angers", "Nantes", "Nantes"]
    assert pd.isna(result.loc[3, "Ville client"])


def test_switching_semantics_no_invalidation_on_read(project):
    """Lire/prévisualiser ne doit jamais invalider (le hook ne se
    déclenche que sur mutation)."""
    project.run("commandes")
    before = len(project.sources["commandes"]._cache)
    project.run("clients")
    project.run("autre")
    assert len(project.sources["commandes"]._cache) == before


def test_cache_fixed_point_two_paths(backend, files):
    """T référence A (index 4) ET C (index 2) qui référence A : la
    propagation doit converger sur l'index MINIMAL (2), même si le
    chemin direct (4) est traité d'abord."""
    project = Project(backend)
    a = project.add_source("a")
    a.add_step(LoadExcelStep(path=files["clients"], sheet="Feuil1"))
    c = project.add_source("c")
    c.add_step(LoadExcelStep(path=files["clients"], sheet="Feuil1"))
    c.add_step(MergeSourcesStep(right_source="a", how="inner",
                                left_on=["ID"], right_on=["ID"],
                                suffixes=["_c", "_a"]))
    t = project.add_source("t")
    t.add_step(LoadExcelStep(path=files["clients"], sheet="Feuil1"))
    t.add_step(SortRowsStep(by=["ID"], ascending=[True]))
    t.add_step(MergeSourcesStep(right_source="c", how="inner",
                                left_on=["ID"], right_on=["ID"],
                                suffixes=["_t", "_c"]))
    t.add_step(RenameColumnStep(old="Ville", new="V"))
    t.add_step(MergeSourcesStep(right_source="a", how="inner",
                                left_on=["ID"], right_on=["ID"],
                                suffixes=["_t", "_a"]))
    project.run("t")
    assert len(t._cache) == 5

    a.add_step(FilterRowsStep(column="ID", op=">", value=0))  # mutation de A

    assert len(t._cache) == 2  # index minimal : la jointure avec C, pas celle avec A


def test_single_source_project_codegen_is_byte_identical(backend, files):
    project = Project(backend)
    seule = project.add_source("seule")
    seule.add_step(LoadExcelStep(path=files["clients"], sheet="Feuil1"))
    seule.add_step(SortRowsStep(by=["ID"], ascending=[False]))
    assert project.generate_code() == seule.generate_code()
    assert "df_seule" not in project.generate_code()  # variable df, pas de bannière


def test_multi_source_codegen_topological_and_executable(project):
    project.set_output("commandes")
    code = project.generate_code()
    # Ordre topologique : clients avant commandes.
    assert code.index("# ===== Source : clients =====") < code.index(
        "# ===== Source : commandes ====="
    )
    assert code.rstrip().endswith("# Résultat : source « commandes »")
    scope = {}
    exec(code, scope)
    pd.testing.assert_frame_equal(scope["df"], project.run())
    # Les variables suivent la convention de nommage.
    assert source_var("commandes") == "df_commandes"
    assert "df_commandes = df_commandes.merge(" in code


def test_combiner_outside_project_clear_error(backend, df):
    """Une étape merge appliquée hors projet (sans resolver) → erreur
    claire, pas de crash obscur."""
    with pytest.raises(RuntimeError, match="hors projet"):
        backend.apply_step(_merge_step(), df)
