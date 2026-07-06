"""Exceptions du moteur PyQuery."""

from __future__ import annotations


class StepError(Exception):
    """Échec d'une étape lors du recalcul du pipeline.

    Porte l'index de l'étape fautive pour que l'UI puisse la surligner
    dans le panneau « Étapes appliquées » et afficher un message clair
    sans crasher.
    """

    def __init__(self, index: int, step: "Step", original: Exception):
        self.index = index
        self.step = step
        self.original = original
        super().__init__(
            f"Étape {index + 1} « {step.label()} » : {original}"
        )
