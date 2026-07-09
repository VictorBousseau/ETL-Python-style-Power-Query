# -*- coding: utf-8 -*-
"""Contrat global : le code généré du pipeline COMPLET, exécuté tel quel,
reproduit exactement le résultat du pipeline (pas seulement étape par
étape — l'enchaînement des coders multi-lignes (group by, nulls) avec
les mono-lignes ne se vérifie qu'à cette échelle).
"""

import pandas as pd
from pandas.testing import assert_frame_equal

from core import Pipeline
from core.steps import (
    AddColumnStep,
    ChangeTypeStep,
    DropColumnsStep,
    FilterRowsStep,
    GroupByStep,
    HandleNullsStep,
    LoadExcelStep,
    RenameColumnStep,
    ReplaceValuesStep,
    SortRowsStep,
)


def _demo_pipeline(backend, tmp_path) -> Pipeline:
    """Pipeline de démo à 10 étapes couvrant TOUTES les transformations,
    avec NA dans les colonnes texte et numériques."""
    frame = pd.DataFrame(
        {
            "Produit": ["Clavier", "Souris", None, "Écran", "Clavier", "Souris"] * 5,
            "Région": ["Nord", "Sud", "Nord", "Est", "Sud", "Nord"] * 5,
            "Quantité": [1.0, None, 3.0, 4.0, None, 6.0] * 5,
            "Montant": [50.0, 150.0, 250.0, 80.0, 320.0, 110.0] * 5,
        }
    )
    path = tmp_path / "demo.xlsx"
    frame.to_excel(path, sheet_name="Ventes", index=False)

    pipeline = Pipeline(backend)
    pipeline.add_step(LoadExcelStep(path=str(path), sheet="Ventes"))
    pipeline.add_step(ChangeTypeStep(column="Quantité", dtype="int"))
    pipeline.add_step(HandleNullsStep(mode="fill_value", columns=["Quantité"], value=0))
    pipeline.add_step(FilterRowsStep(column="Montant", op=">", value=100))
    pipeline.add_step(ReplaceValuesStep(column="Région", old_value="Nord", new_value="N"))
    pipeline.add_step(
        GroupByStep(
            by=["Produit", "Région"],
            aggregations=[["Montant", "sum"], ["Quantité", "mean"]],
        )
    )
    pipeline.add_step(
        AddColumnStep(new_column="Clé", left="Produit", op="concat", right_column="Région")
    )
    pipeline.add_step(RenameColumnStep(old="Montant_sum", new="CA"))
    pipeline.add_step(SortRowsStep(by=["CA"], ascending=[False]))
    pipeline.add_step(DropColumnsStep(columns=["Quantité_mean"]))
    return pipeline


def test_full_pipeline_code_reproduces_run(backend, tmp_path):
    """LE contrat de l'outil : copier-coller le code = revoir l'aperçu."""
    pipeline = _demo_pipeline(backend, tmp_path)
    code = pipeline.generate_code()

    scope = {}  # exécution autonome : les imports viennent du code généré
    exec(code, scope)

    assert_frame_equal(scope["df"], pipeline.run())


def test_full_pipeline_code_is_commented_and_standalone(backend, tmp_path):
    pipeline = _demo_pipeline(backend, tmp_path)
    code = pipeline.generate_code()
    assert code.startswith("import pandas as pd")
    for i, step in enumerate(pipeline.steps):
        assert f"# Étape {i + 1} : {step.label()}" in code


def test_lot2_combined_pipeline_code_reproduces_run(backend, tmp_path):
    """E2E lot 2 : enchaîne les nouvelles transformations (split, texte,
    doublons, fill down, fusion, extraction, numérique, index, réordre,
    N lignes) mêlées aux anciennes — le code généré reproduit run()."""
    from core.steps import (
        AddIndexColumnStep,
        DropDuplicatesStep,
        ExtractTextStep,
        KeepRowsStep,
        MergeColumnsStep,
        NumericTransformStep,
        ReorderColumnsStep,
        SplitColumnStep,
        TextTransformStep,
    )

    frame = pd.DataFrame(
        {
            "Réf": ["a-1", "b-2", "a-1", None, "c-3-x", "b-2"],
            "Ville": [" paris ", "LYON", " paris ", "nantes", None, "LYON"],
            "Groupe": ["G1", None, None, "G2", None, "G3"],
            "Montant": [10.567, 20.123, 10.567, 30.0, 40.999, 20.123],
        }
    )
    path = tmp_path / "lot2.xlsx"
    frame.to_excel(path, sheet_name="Data", index=False)

    pipeline = Pipeline(backend)
    pipeline.add_step(LoadExcelStep(path=str(path), sheet="Data"))
    pipeline.add_step(SplitColumnStep(column="Réf", mode="delimiter",
                                      delimiter="-", parts=2))
    pipeline.add_step(TextTransformStep(column="Ville", mode="trim"))
    pipeline.add_step(TextTransformStep(column="Ville", mode="upper"))
    pipeline.add_step(HandleNullsStep(mode="ffill", columns=["Groupe"]))  # fill down
    pipeline.add_step(DropDuplicatesStep())
    pipeline.add_step(MergeColumnsStep(columns=["Réf_1", "Ville"],
                                       new_column="Clé", separator="@",
                                       keep_originals=True))
    pipeline.add_step(ExtractTextStep(column="Clé", mode="before",
                                      delimiter="@", new_column="Préfixe"))
    pipeline.add_step(NumericTransformStep(column="Montant", mode="round", value=1))
    pipeline.add_step(AddIndexColumnStep(new_column="N", start=1))
    pipeline.add_step(ReorderColumnsStep(order=[
        "N", "Clé", "Préfixe", "Réf_1", "Réf_2", "Ville", "Groupe", "Montant",
    ]))
    pipeline.add_step(KeepRowsStep(mode="keep_first", n=4))

    result = pipeline.run()
    code = pipeline.generate_code()
    scope = {}
    exec(code, scope)
    assert_frame_equal(scope["df"], result)

    # Sanity : fill down a propagé, doublons exacts supprimés, index 1..4.
    assert result["Groupe"].notna().all()
    assert list(result["N"]) == [1, 2, 3, 4]
    assert result.loc[0, "Ville"] == "PARIS"

    # Et le roundtrip fichier vaut aussi pour les nouvelles étapes.
    from core.serialization import pipeline_from_document, pipeline_to_document
    clone = pipeline_from_document(pipeline_to_document(pipeline), backend)
    assert clone.generate_code() == code


def test_lot3_combined_pipeline_code_reproduces_run(backend, tmp_path):
    """E2E lot 3 : filtre multi-conditions (ET puis OU) et colonne
    conditionnelle (np.where puis np.select) mêlés aux étapes
    existantes — le code généré, avec son import numpy en tête,
    reproduit run() dans un scope VIDE."""
    from core.condition import Condition
    from core.steps import (
        ConditionalColumnStep,
        FilterConditionsStep,
        SortRowsStep,
        TextTransformStep,
    )

    frame = pd.DataFrame(
        {
            "Produit": ["Clavier", "Souris", None, "Écran", "Clavier", "Câble"],
            "Région": ["Nord", "Sud", "Nord", "Est", "Sud", None],
            "Quantité": [1.0, None, 3.0, 4.0, 5.0, 6.0],
            "Montant": [50.0, 150.0, 250.0, 80.0, 320.0, 110.0],
        }
    )
    path = tmp_path / "lot3.xlsx"
    frame.to_excel(path, sheet_name="Ventes", index=False)

    pipeline = Pipeline(backend)
    pipeline.add_step(LoadExcelStep(path=str(path), sheet="Ventes"))
    pipeline.add_step(TextTransformStep(column="Produit", mode="upper"))
    # Filtre ET à 3 conditions (code multi-ligne _mask).
    pipeline.add_step(FilterConditionsStep(
        conditions=[
            Condition("Montant", ">", 60.0),
            Condition("Produit", "notna"),
            Condition("Région", "isin", ["Nord", "Sud", "Est"]),
        ],
        combine="and",
    ))
    # Colonne conditionnelle à 2 branches (np.select) + issue colonne.
    pipeline.add_step(ConditionalColumnStep(
        new_column="Catégorie",
        branches=[
            {"condition": Condition("Montant", ">=", 300.0), "value": "haut"},
            {"condition": Condition("Montant", ">=", 150.0), "value": "moyen"},
        ],
        else_value="bas",
    ))
    # Une branche (np.where), issues hétérogènes → string forcé.
    pipeline.add_step(ConditionalColumnStep(
        new_column="Repère",
        branches=[
            {"condition": Condition("Catégorie", "==", "bas"),
             "column": "Produit"},
        ],
        else_value="→ à contrôler",
    ))
    # Filtre OU par-dessus la colonne créée.
    pipeline.add_step(FilterConditionsStep(
        conditions=[
            Condition("Catégorie", "!=", "bas"),
            Condition("Quantité", ">=", 4.0),
        ],
        combine="or",
    ))
    pipeline.add_step(SortRowsStep(by=["Montant"], ascending=[False]))

    result = pipeline.run()
    code = pipeline.generate_code()
    assert code.startswith("import numpy as np\nimport pandas as pd")

    scope = {}  # aucun module pré-importé : le script est autonome
    exec(code, scope)
    assert_frame_equal(scope["df"], result)

    # Sanity : catégories et filtre OU cohérents. La ligne ÉCRAN (bas)
    # n'est conservée que par la 2e condition du OU (Quantité >= 4).
    assert list(result["Montant"]) == [320.0, 150.0, 80.0]
    assert list(result["Catégorie"]) == ["haut", "moyen", "bas"]
    assert result["Catégorie"].dtype == "string"
    assert result.loc[2, "Repère"] == "ÉCRAN"          # issue colonne (branche)
    assert result.loc[0, "Repère"] == "→ à contrôler"  # issue « sinon »

    # Roundtrip .json : les conditions imbriquées se rechargent à l'identique.
    from core.serialization import pipeline_from_document, pipeline_to_document
    clone = pipeline_from_document(pipeline_to_document(pipeline), backend)
    assert clone.generate_code() == code


def test_full_pipeline_serialization_roundtrip(backend, tmp_path):
    """Un pipeline sérialisé puis rechargé génère exactement le même code."""
    pipeline = _demo_pipeline(backend, tmp_path)
    clone = Pipeline.from_dict(pipeline.to_dict(), backend)
    assert clone.generate_code() == pipeline.generate_code()


def test_lot4_multisource_project_join_and_append(backend, tmp_path):
    """E2E lot 4 : un PROJET à 4 sources mêlant jointure ET empilement,
    avec transformations avant et après chaque convergence. Contrat :
    exec(project.generate_code()) == project.run(), imports (numpy)
    hoistés une fois, ordre topologique respecté, et roundtrip .json.

    Graphe :
        clients ─┐
                 ├─► commandes (join clients, filtre) ─┐
        n_2024 ──┤                                     ├─► total (append n_2025)
        n_2025 ──┘  (chacune : filtre/colonne cond.)   ┘
    """
    from core import Project
    from core.condition import Condition
    from core.steps import (
        AppendSourceStep,
        ConditionalColumnStep,
        FilterConditionsStep,
        LoadCsvStep,
        MergeSourcesStep,
    )

    def excel(name, frame, sheet="F"):
        path = tmp_path / f"{name}.xlsx"
        frame.to_excel(path, sheet_name=sheet, index=False)
        return str(path)

    # clients (référentiel, joint)
    clients_path = excel("clients", pd.DataFrame(
        {"ID": [1, 2, 3], "Ville": ["Angers", "Nantes", "Tours"]}))
    # n_2024 : CSV écrit au profil FR du lot 1 (symétrie lecture/écriture)
    n2024 = pd.DataFrame({"ClientID": [1, 2, 4], "Montant": [10.5, 20.0, 40.0]})
    csv_path = tmp_path / "n2024.csv"
    backend.write_csv(n2024, str(csv_path))
    n2025_path = excel("n2025", pd.DataFrame(
        {"ClientID": [2, 3], "Montant": [55.0, 99.0]}))

    project = Project(backend)

    src_clients = project.add_source("clients")
    src_clients.add_step(LoadExcelStep(path=clients_path, sheet="F"))

    src_2024 = project.add_source("commandes")
    src_2024.add_step(LoadCsvStep(path=str(csv_path)))  # profil FR par défaut
    src_2024.add_step(MergeSourcesStep(
        right_source="clients", how="left",
        left_on=["ClientID"], right_on=["ID"],
        suffixes=["_commandes", "_clients"]))
    # Filtre multi-conditions APRÈS la jointure (post-merge).
    src_2024.add_step(FilterConditionsStep(
        conditions=[Condition("Montant", ">", 15.0)], combine="and"))
    # Colonne conditionnelle → import numpy hoisté au niveau projet.
    src_2024.add_step(ConditionalColumnStep(
        new_column="Palier",
        branches=[{"condition": Condition("Montant", ">=", 50.0), "value": "haut"}],
        else_value="bas"))

    src_2025 = project.add_source("n2025")
    src_2025.add_step(LoadExcelStep(path=n2025_path, sheet="F"))
    src_2025.add_step(ConditionalColumnStep(
        new_column="Palier",
        branches=[{"condition": Condition("Montant", ">=", 50.0), "value": "haut"}],
        else_value="bas"))

    # total : démarre depuis n2025 (déjà munie de « Palier »), empile
    # « commandes » dessous (schémas voisins : « Ville » absente de
    # n2025 → NA sur ces lignes), puis trie sur le montant décroissant.
    total = project.add_source("total")
    total.add_step(LoadExcelStep(path=n2025_path, sheet="F"))
    total.add_step(ConditionalColumnStep(
        new_column="Palier",
        branches=[{"condition": Condition("Montant", ">=", 50.0), "value": "haut"}],
        else_value="bas"))
    total.add_step(AppendSourceStep(right_source="commandes"))
    total.add_step(SortRowsStep(by=["Montant"], ascending=[False]))
    project.set_output("total")

    result = project.run()
    code = project.generate_code()
    assert code.startswith("import numpy as np\nimport pandas as pd")

    # Ordre topologique : clients avant commandes, commandes avant total.
    assert code.index("# ===== Source : clients =====") < code.index(
        "# ===== Source : commandes =====")
    assert code.index("# ===== Source : commandes =====") < code.index(
        "# ===== Source : total =====")

    scope = {}
    exec(code, scope)
    assert_frame_equal(scope["df"], result)

    # Sanity : l'append a bien uni les colonnes. « Ville » vient de la
    # jointure dans « commandes » ; elle est NA sur les 2 lignes venant
    # de n2025 (colonne absente → union) PLUS la ligne ClientID=4 de
    # commandes (client sans correspondance dans le référentiel) = 3.
    assert "Ville" in result.columns
    assert result["Ville"].isna().sum() == 3
    assert len(result) == 4  # 2 (n2025) + 2 (commandes après filtre)

    # Roundtrip .json du projet entier (4 sources, join + append).
    from core.serialization import project_from_document, project_to_document
    clone = project_from_document(project_to_document(project), backend)
    assert clone.generate_code() == code
