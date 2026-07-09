"""Convention de nommage des variables du code généré multi-sources.

Une source nommée « Commandes 2026 » devient la variable
``df_commandes_2026``. La fonction est PURE et déterministe : le coder
d'une jointure peut calculer la variable de la source de droite sans
aucun contexte (le step ne porte que le nom de la source).

L'unicité est garantie en amont par :class:`~core.project.Project`, qui
refuse d'ajouter/renommer une source dont la variable entrerait en
collision avec celle d'une source existante (deux noms différents
peuvent produire le même slug : « Ventes 2024 » et « ventes-2024 »).
"""

from __future__ import annotations

import re
import unicodedata


def source_var(name: str) -> str:
    """Nom de variable Python du DataFrame d'une source."""
    ascii_name = (
        unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    )
    slug = re.sub(r"\W+", "_", ascii_name).strip("_").lower() or "source"
    if slug[0].isdigit():
        slug = "_" + slug
    return f"df_{slug}"
