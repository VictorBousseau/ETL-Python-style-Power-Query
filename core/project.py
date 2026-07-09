"""`Project` : graphe de sources nommées qui convergent par jointures.

Couche AU-DESSUS de :class:`~core.pipeline.Pipeline`, jamais à sa
place : chaque source reste une liste linéaire d'étapes avec son cache
par index, ses dialogues, sa codegen — le projet ne fait que trois
choses :

1. **résoudre** les références entre sources (une étape ``merge`` de la
   source B référence la source A par son nom → le resolver fournit le
   DataFrame de A, calculé via son propre cache) ;
2. **propager** les invalidations de cache aux sources dépendantes,
   transitivement et À L'ÉTAPE PRÈS (voir :meth:`_propagate`) ;
3. **ordonner** la génération de code (tri topologique).

Le graphe n'est PAS stocké : les arêtes se lisent dans les étapes
(attribut ``right_source``) — aucune désynchronisation possible entre
graphe déclaré et réalité.

Le mono-source est le cas dégénéré (``sources = {"main": ...}``) : aucun
``if multi_source`` nulle part, et la codegen d'un projet à une source
est identique AU BYTE PRÈS à celle du pipeline seul.

CYCLES — trois lignes de défense, jamais de boucle infinie : le
dialogue de jointure ne propose pas les descendants de la source active
(UI) ; le chargement d'un ``.json`` trie topologiquement et rejette
(``PipelineFileError``) ; et le resolver tient une pile de résolution
(défense en profondeur → erreur claire à l'exécution).
"""

from __future__ import annotations

from typing import Any

from .backend import Backend
from .exceptions import StepError
from .naming import source_var
from .pipeline import Pipeline
from .step import Step


class ProjectError(Exception):
    """Erreur de graphe : source introuvable, cycle, nom invalide…"""


class ProjectCycleError(ProjectError):
    """Cycle entre sources détecté à l'exécution : propagé TEL QUEL à
    travers les couches (le message « cycle A → B → A » est plus utile
    que la chaîne des « source en erreur » qui l'envelopperaient)."""


def step_references(step: Step) -> str | None:
    """Nom de la source référencée par une étape combinante, sinon None."""
    return getattr(step, "right_source", None)


class Project:
    """Sources nommées (chacune un :class:`Pipeline`) + source résultat."""

    def __init__(self, backend: Backend):
        self.backend = backend
        self.sources: dict[str, Pipeline] = {}  # ordre d'insertion = UI
        self.output: str | None = None          # source du résultat final

    def __len__(self) -> int:
        return len(self.sources)

    # ------------------------------------------------------------------
    # Gestion des sources
    # ------------------------------------------------------------------
    def add_source(self, name: str, pipeline: Pipeline | None = None) -> Pipeline:
        """Crée (ou adopte) une source nommée et la câble au graphe."""
        self._check_name(name)
        if pipeline is None:
            pipeline = Pipeline(self.backend)
        self.sources[name] = pipeline
        self._wire(name, pipeline)
        if self.output is None:
            self.output = name
        return pipeline

    def remove_source(self, name: str) -> None:
        """Supprime une source. Les étapes des dépendants qui la
        référencent tomberont en erreur signalée (source introuvable) —
        l'UI confirme en amont en listant les dépendants."""
        self._require(name)
        pipeline = self.sources.pop(name)
        pipeline.resolve_source = None
        pipeline.on_invalidate = None
        # Les caches des dépendants contiennent des résultats de la
        # source disparue : invalidation transitive standard.
        self._propagate(name)
        if self.output == name:
            self.output = next(iter(self.sources), None)

    def rename_source(self, old: str, new: str) -> None:
        """Renomme une source ET réécrit les références des dépendants
        (refactor sûr : les références sont des chaînes dans les params)."""
        if new == old:
            return
        self._require(old)
        self._check_name(new)
        # Reconstruit le dict en préservant l'ordre d'affichage.
        self.sources = {
            (new if key == old else key): pl for key, pl in self.sources.items()
        }
        self._wire(new, self.sources[new])
        if self.output == old:
            self.output = new
        for pipeline in self.sources.values():
            for index, step in enumerate(pipeline.steps):
                if step_references(step) == old:
                    params = dict(step.params())
                    params["right_source"] = new
                    pipeline.replace_step(index, type(step)(**params))

    def set_output(self, name: str) -> None:
        self._require(name)
        self.output = name

    def _check_name(self, name: str) -> None:
        if not isinstance(name, str) or not name.strip():
            raise ProjectError("nom de source vide")
        if name in self.sources:
            raise ProjectError(f"la source « {name} » existe déjà")
        var = source_var(name)
        for other in self.sources:
            if source_var(other) == var:
                raise ProjectError(
                    f"le nom « {name} » entre en collision avec la source "
                    f"« {other} » dans le code généré ({var}) — choisissez "
                    "un nom plus distinct"
                )

    def _require(self, name: str) -> None:
        if name not in self.sources:
            raise ProjectError(f"source « {name} » introuvable")

    def _wire(self, name: str, pipeline: Pipeline) -> None:
        pipeline.resolve_source = self._resolve
        pipeline.on_invalidate = lambda source=name: self._propagate(source)

    # ------------------------------------------------------------------
    # Graphe : dépendances, tri topologique, cycles
    # ------------------------------------------------------------------
    def dependencies(self, name: str) -> set[str]:
        """Sources directement référencées par les étapes de `name`."""
        self._require(name)
        return {
            ref
            for step in self.sources[name].steps
            if (ref := step_references(step)) is not None
        }

    def dependents(self, name: str, transitive: bool = False) -> set[str]:
        """Sources qui référencent `name` (directement ou transitivement)."""
        result = {
            candidate
            for candidate in self.sources
            if name in self.dependencies(candidate)
        }
        if transitive:
            queue = list(result)
            while queue:
                current = queue.pop()
                for candidate in self.sources:
                    if candidate not in result and current in self.dependencies(candidate):
                        result.add(candidate)
                        queue.append(candidate)
        return result

    def topological_order(self) -> list[str]:
        """Sources ordonnées dépendances d'abord (DFS tricolore, ordre
        d'insertion → déterministe). Lève :class:`ProjectError` sur cycle."""
        WHITE, GREY, BLACK = 0, 1, 2
        color = {name: WHITE for name in self.sources}
        order: list[str] = []

        def visit(name: str, path: list[str]) -> None:
            if color[name] == BLACK:
                return
            if color[name] == GREY:
                cycle = path[path.index(name):] + [name]
                raise ProjectError(
                    "cycle entre les sources : " + " → ".join(cycle)
                )
            color[name] = GREY
            for dep in sorted(self.dependencies(name)):
                if dep in self.sources:  # référence cassée → gérée à l'exécution
                    visit(dep, path + [name])
            color[name] = BLACK
            order.append(name)

        for name in self.sources:
            visit(name, [])
        return order

    # ------------------------------------------------------------------
    # Résolution (exécution) — pile anti-cycle, erreurs claires
    # ------------------------------------------------------------------
    #: Pile des sources en cours de résolution (anti-cycle, défense en
    #: profondeur — les cycles sont normalement bloqués par l'UI et le
    #: chargement de fichier).
    _resolving: list[str]

    def _resolve(self, name: str) -> Any:
        stack = getattr(self, "_resolving", None)
        if stack is None:
            stack = self._resolving = []
        if name not in self.sources:
            raise ProjectError(
                f"source « {name} » introuvable (supprimée ou renommée ?)"
            )
        if name in stack:
            raise ProjectCycleError(
                "cycle entre les sources : " + " → ".join(stack + [name])
            )
        stack.append(name)
        try:
            return self.sources[name].run()
        except StepError as exc:
            if isinstance(exc.original, ProjectCycleError):
                raise exc.original from exc  # le message du cycle prime
            raise ProjectError(
                f"la source « {name} » est en erreur "
                f"(étape {exc.index + 1} : {exc.step.label()})"
            ) from exc
        finally:
            stack.pop()

    def run(self, name: str | None = None) -> Any:
        """Résultat d'une source (par défaut : la source résultat)."""
        target = name if name is not None else self.output
        if target is None:
            raise ProjectError("projet vide : aucune source")
        self._require(target)
        return self.sources[target].run()

    # ------------------------------------------------------------------
    # Cache transitif — LE point délicat du multi-sources
    # ------------------------------------------------------------------
    def _propagate(self, origin: str) -> None:
        """La source `origin` a été invalidée (mutation) : tronque le
        cache de chaque source dépendante à partir de sa PREMIÈRE étape
        combinante qui référence une source salie — transitivement, par
        point fixe sur l'index minimal (une source déjà salie peut
        devoir être re-tronquée plus tôt si un second chemin l'atteint
        par une jointure antérieure). Termine toujours : l'index de
        troncature décroît strictement, borné par 0 — même sur un état
        cyclique hostile. Ne repasse JAMAIS par le hook on_invalidate
        (troncature directe, anti-réentrance). Les sources qui ne
        dépendent pas d'`origin` ne sont pas touchées."""
        invalidated: dict[str, int] = {}
        queue = [origin]
        while queue:
            current = queue.pop()
            for name, pipeline in self.sources.items():
                if name == current:
                    continue
                index = self._first_reference_index(pipeline, current)
                if index is not None and index < invalidated.get(name, float("inf")):
                    invalidated[name] = index
                    del pipeline._cache[index:]
                    queue.append(name)

    @staticmethod
    def _first_reference_index(pipeline: Pipeline, source: str) -> int | None:
        for index, step in enumerate(pipeline.steps):
            if step_references(step) == source:
                return index
        return None

    # ------------------------------------------------------------------
    # Génération de code multi-sources
    # ------------------------------------------------------------------
    def generate_code(self) -> str:
        """Script complet : sources dans l'ordre topologique, une
        variable par source, ``df`` final = source résultat.

        Cas dégénéré mono-source : sortie IDENTIQUE AU BYTE PRÈS à
        ``Pipeline.generate_code()`` (variable ``df``, ni bannière ni
        alias) — garantie de non-régression."""
        if not self.sources:
            raise ProjectError("projet vide : aucune source")
        if len(self.sources) == 1:
            (pipeline,) = self.sources.values()
            return pipeline.generate_code()
        order = self.topological_order()
        all_steps = [s for name in order for s in self.sources[name].steps]
        lines = list(self.backend.imports(all_steps))
        lines.append("")
        for name in order:
            lines.append(f"# ===== Source : {name} =====")
            lines.extend(self.sources[name].code_body(var=source_var(name)))
        lines.append(f"df = {source_var(self.output)}  # Résultat : source « {self.output} »")
        return "\n".join(lines).rstrip() + "\n"
