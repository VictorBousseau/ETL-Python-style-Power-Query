"""`Pipeline` : liste ordonnée d'étapes, recalcul incrémental, codegen."""

from __future__ import annotations

from typing import Any

from .backend import Backend, TablePreview
from .exceptions import StepError
from .step import Step, step_from_dict


class Pipeline:
    """Liste ordonnée de :class:`Step` rejouée par un :class:`Backend`.

    Le résultat après chaque étape est mémorisé dans ``_cache`` ; toute
    modification (ajout, suppression, déplacement) invalide le cache à
    partir de l'index touché. Ainsi, cliquer sur une étape ou ajouter
    une étape en fin de pipeline ne relit jamais le fichier Excel.

    En cas d'échec d'une étape, :class:`~core.exceptions.StepError` est
    levée avec l'index fautif : l'UI peut surligner l'étape dans le
    panneau sans crasher. Les résultats valides en amont restent en
    cache.
    """

    def __init__(self, backend: Backend):
        self.backend = backend
        self.steps: list[Step] = []
        self._cache: list[Any] = []  # _cache[i] = table après steps[i]

    def __len__(self) -> int:
        return len(self.steps)

    # ------------------------------------------------------------------
    # Édition du pipeline
    # ------------------------------------------------------------------
    def add_step(self, step: Step, index: int | None = None) -> int:
        """Insère `step` (en fin de pipeline par défaut) ; retourne son index."""
        if index is None:
            index = len(self.steps)
        self.steps.insert(index, step)
        self._invalidate_from(index)
        return index

    def remove_step(self, index: int) -> Step:
        """Retire et retourne l'étape `index` ; l'aval sera recalculé."""
        step = self.steps.pop(index)
        self._invalidate_from(index)
        return step

    def move_step(self, src: int, dst: int) -> None:
        """Déplace l'étape `src` vers la position `dst`."""
        step = self.steps.pop(src)
        self.steps.insert(dst, step)
        self._invalidate_from(min(src, dst))

    def replace_step(self, index: int, step: Step) -> None:
        """Remplace l'étape `index` (édition des paramètres d'une étape)."""
        self.steps[index] = step
        self._invalidate_from(index)

    # ------------------------------------------------------------------
    # Exécution
    # ------------------------------------------------------------------
    def result_at(self, index: int) -> Any:
        """Table telle qu'elle est après l'étape `index` (cache réutilisé).

        Lève :class:`StepError` si une étape de ``[cache..index]`` échoue.
        """
        if not 0 <= index < len(self.steps):
            raise IndexError(f"index d'étape hors limites : {index}")
        for i in range(len(self._cache), index + 1):
            data = self._cache[i - 1] if i > 0 else None
            step = self.steps[i]
            try:
                self._cache.append(self.backend.apply_step(step, data))
            except Exception as exc:
                raise StepError(i, step, exc) from exc
        return self._cache[index]

    def run(self) -> Any:
        """Table finale, toutes les étapes appliquées."""
        if not self.steps:
            raise ValueError("pipeline vide : ajouter d'abord une étape source")
        return self.result_at(len(self.steps) - 1)

    def preview_at(self, index: int, max_rows: int = 1000) -> TablePreview:
        """Aperçu plat (pour la grille) de l'état des données à l'étape `index`."""
        return self.backend.preview(self.result_at(index), max_rows)

    # ------------------------------------------------------------------
    # Génération de code
    # ------------------------------------------------------------------
    def generate_code(self, var: str = "df") -> str:
        """Script complet exécutable tel quel : imports en tête, puis un
        bloc commenté (nom lisible de l'étape) par étape."""
        lines = list(self.backend.imports())
        lines.append("")
        for i, step in enumerate(self.steps):
            lines.append(f"# Étape {i + 1} : {step.label()}")
            lines.append(self.backend.code_for(step, var))
            lines.append("")
        return "\n".join(lines).rstrip() + "\n"

    # ------------------------------------------------------------------
    # Sérialisation
    # ------------------------------------------------------------------
    def to_dict(self) -> dict[str, Any]:
        return {"steps": [step.to_dict() for step in self.steps]}

    @classmethod
    def from_dict(cls, data: dict[str, Any], backend: Backend) -> "Pipeline":
        pipeline = cls(backend)
        for step_data in data["steps"]:
            pipeline.add_step(step_from_dict(step_data))
        return pipeline

    # ------------------------------------------------------------------
    # Interne
    # ------------------------------------------------------------------
    def _invalidate_from(self, index: int) -> None:
        del self._cache[index:]
