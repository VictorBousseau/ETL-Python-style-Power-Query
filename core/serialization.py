"""Sérialisation fichier du pipeline (``.json``) — format durable et sûr.

SÉCURITÉ (le contrat central) : le JSON est de la donnée déclarative
pure. La reconstruction passe EXCLUSIVEMENT par le registre
``STEP_REGISTRY`` (kind → classe d'étape) : un ``kind`` inconnu, un
paramètre inattendu ou une structure invalide sont rejetés par une
:class:`PipelineFileError` explicite, sans rien exécuter. Aucun
``eval``/``exec``/import dynamique piloté par le contenu du fichier —
un pipeline partagé est inoffensif chez son destinataire.

FORMAT (``format_version`` = 1) :

.. code-block:: json

    {
      "format_version": 1,
      "app": "pyquery",
      "sources": {
        "main": {
          "steps": [
            {"kind": "load_excel", "params": {"path": "...", "sheet": "Ventes"}},
            {"kind": "change_type", "params": {"column": "Montant", "dtype": "float", "nullable": true}}
          ]
        }
      },
      "output": "main"
    }

MULTI-SOURCES (lot 4) : la structure prévue au lot 1 est maintenant
exploitée SANS changer de version — plusieurs entrées nommées dans
``sources`` (chaque source reste une liste LINÉAIRE d'étapes, comme les
requêtes Power Query), la convergence par des étapes ``merge``/``append``
dont les paramètres référencent une autre source par son nom
(``"right_source": "clients"``), et ``output`` désigne la source du
résultat final. ``format_version`` reste 1 : les seuls éléments
nouveaux sont des kinds (rejetés proprement par les lecteurs
antérieurs : « version plus récente ») et le multi-sources lui-même
(déjà rejeté par les lecteurs antérieurs avec « mettez l'application à
jour »). Validations de graphe au chargement : toute référence de
source doit exister, ``output`` doit exister, et le graphe doit être
ACYCLIQUE — sinon :class:`PipelineFileError`, rien n'est exécuté.

Compatibilité : les clés inconnues au niveau racine ou d'une source
sont ignorées (un lecteur v1 accepte un fichier v1 enrichi) ; en
revanche la validation des étapes est STRICTE (kind connu, paramètres
attendus uniquement), car c'est là que se joue la sécurité.

Les fonctions historiques ``pipeline_*``/``save_pipeline``/
``load_pipeline`` restent : wrappers mono-source au comportement
inchangé (un fichier multi-sources y est rejeté comme avant).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .backend import Backend
from .pipeline import Pipeline
from .project import Project, ProjectError, step_references
from .step import STEP_REGISTRY

#: Version du format écrit par cette application.
FORMAT_VERSION = 1

#: Nom de l'unique source d'un pipeline linéaire v1.
DEFAULT_SOURCE_NAME = "main"


class PipelineFileError(Exception):
    """Fichier de pipeline invalide, illisible ou non supporté.

    Toujours levée AVANT toute exécution : porter un message clair
    pour l'UI est sa seule fonction.
    """


# ---------------------------------------------------------------------------
# Écriture
# ---------------------------------------------------------------------------
def project_to_document(project: Project) -> dict[str, Any]:
    """Représentation JSON-sérialisable d'un projet (format ci-dessus)."""
    return {
        "format_version": FORMAT_VERSION,
        "app": "pyquery",
        "sources": {
            name: {"steps": [step.to_dict() for step in pipeline.steps]}
            for name, pipeline in project.sources.items()
        },
        "output": project.output,
    }


def pipeline_to_document(pipeline: Pipeline) -> dict[str, Any]:
    """Wrapper mono-source historique (source unique « main »)."""
    return {
        "format_version": FORMAT_VERSION,
        "app": "pyquery",
        "sources": {
            DEFAULT_SOURCE_NAME: {
                "steps": [step.to_dict() for step in pipeline.steps],
            }
        },
        "output": DEFAULT_SOURCE_NAME,
    }


def _write_document(document: dict[str, Any], path: str | Path) -> None:
    Path(path).write_text(
        json.dumps(document, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def save_project(project: Project, path: str | Path) -> None:
    """Écrit le projet en ``.json`` (UTF-8, indenté, accents lisibles)."""
    _write_document(project_to_document(project), path)


def save_pipeline(pipeline: Pipeline, path: str | Path) -> None:
    """Écrit un pipeline mono-source en ``.json`` (wrapper historique)."""
    _write_document(pipeline_to_document(pipeline), path)


# ---------------------------------------------------------------------------
# Lecture (validation stricte des étapes)
# ---------------------------------------------------------------------------
def project_from_document(document: Any, backend: Backend) -> Project:
    """Reconstruit un PROJET (une ou plusieurs sources) depuis un
    document déjà parsé.

    Lève :class:`PipelineFileError` pour toute structure invalide,
    version non supportée, ``kind`` inconnu, paramètre inattendu,
    référence de source inexistante, ``output`` inconnu ou CYCLE entre
    sources — sans jamais rien exécuter.
    """
    if not isinstance(document, dict):
        raise PipelineFileError("le fichier ne contient pas un objet JSON")

    version = document.get("format_version")
    if version is None:
        raise PipelineFileError("champ 'format_version' manquant")
    if not isinstance(version, int) or version < 1:
        raise PipelineFileError(f"'format_version' invalide : {version!r}")
    if version > FORMAT_VERSION:
        raise PipelineFileError(
            f"format version {version} non supporté par cette version de "
            f"PyQuery (maximum : {FORMAT_VERSION}) — mettez l'application à jour"
        )

    sources = document.get("sources")
    if not isinstance(sources, dict) or not sources:
        raise PipelineFileError("champ 'sources' manquant ou vide")

    project = Project(backend)
    for source_name, source in sources.items():
        if not isinstance(source_name, str) or not source_name.strip():
            raise PipelineFileError("nom de source vide ou invalide")
        if not isinstance(source, dict) or not isinstance(source.get("steps"), list):
            raise PipelineFileError(
                f"source « {source_name} » : liste 'steps' manquante"
            )
        steps_data = source["steps"]
        if not steps_data:
            raise PipelineFileError(f"source « {source_name} » : aucune étape")
        pipeline = Pipeline(backend)
        for i, entry in enumerate(steps_data):
            pipeline.add_step(_build_step(entry, index=i, source=source_name))
        try:
            project.add_source(source_name, pipeline)
        except ProjectError as exc:  # collision de noms/variables
            raise PipelineFileError(str(exc)) from exc

    # --- Validation du GRAPHE (même sévérité que les étapes) ----------
    for source_name, pipeline in project.sources.items():
        for i, step in enumerate(pipeline.steps):
            ref = step_references(step)
            if ref is not None and ref not in project.sources:
                raise PipelineFileError(
                    f"source « {source_name} », étape {i + 1} : référence une "
                    f"source inexistante « {ref} ». Rien n'a été exécuté."
                )
    try:
        project.topological_order()
    except ProjectError as exc:  # cycle
        raise PipelineFileError(f"{exc}. Rien n'a été exécuté.") from exc

    output = document.get("output")
    if output is None and len(project.sources) == 1:
        output = next(iter(project.sources))
    if output not in project.sources:
        raise PipelineFileError(
            f"champ 'output' invalide : source « {output} » inexistante"
        )
    project.output = output
    return project


def pipeline_from_document(document: Any, backend: Backend) -> Pipeline:
    """Wrapper mono-source historique : comportement inchangé, un
    document multi-sources est rejeté explicitement."""
    if isinstance(document, dict):
        sources = document.get("sources")
        if isinstance(sources, dict) and len(sources) > 1:
            raise PipelineFileError(
                "pipeline multi-sources non supporté par cette version de PyQuery "
                f"(sources : {', '.join(sources)})"
            )
    project = project_from_document(document, backend)
    (pipeline,) = project.sources.values()
    # Détache la source du projet jetable (usage isolé).
    pipeline.resolve_source = None
    pipeline.on_invalidate = None
    return pipeline


def _build_step(entry: Any, index: int, source: str | None = None):
    """Reconstruit UNE étape, strictement via le registre."""
    where = f"étape {index + 1}"
    if source is not None:
        where = f"source « {source} », {where}"
    if not isinstance(entry, dict):
        raise PipelineFileError(f"{where} : entrée invalide (objet attendu)")
    kind = entry.get("kind")
    params = entry.get("params")
    if not isinstance(kind, str) or not kind:
        raise PipelineFileError(f"{where} : champ 'kind' manquant ou invalide")
    step_cls = STEP_REGISTRY.get(kind)
    if step_cls is None:
        raise PipelineFileError(
            f"{where} : type d'étape inconnu « {kind} » — fichier issu d'une "
            "version plus récente de PyQuery, ou fichier altéré. Rien n'a été exécuté."
        )
    if not isinstance(params, dict):
        raise PipelineFileError(f"{where} ({kind}) : champ 'params' manquant ou invalide")
    if not all(isinstance(key, str) for key in params):
        raise PipelineFileError(f"{where} ({kind}) : noms de paramètres invalides")
    try:
        # Constructeur de dataclass : un paramètre inattendu → TypeError,
        # une valeur invalide → ValueError (validation des __post_init__).
        return step_cls(**params)
    except (TypeError, ValueError) as exc:
        raise PipelineFileError(f"{where} ({kind}) : paramètres invalides — {exc}") from exc


def _read_document(path: str | Path) -> Any:
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError as exc:
        raise PipelineFileError(f"lecture impossible : {exc}") from exc
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise PipelineFileError(f"JSON invalide : {exc}") from exc


def load_project(path: str | Path, backend: Backend) -> Project:
    """Lit un ``.json`` de projet (une ou plusieurs sources)."""
    return project_from_document(_read_document(path), backend)


def load_pipeline(path: str | Path, backend: Backend) -> Pipeline:
    """Lit un ``.json`` de pipeline mono-source (wrapper historique)."""
    return pipeline_from_document(_read_document(path), backend)
