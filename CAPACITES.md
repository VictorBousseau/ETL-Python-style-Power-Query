# PyQuery — Référence des capacités

> **But de ce document.** Décrire, de façon exhaustive et précise, tout ce que
> l'application **PyQuery** sait faire : import, transformations, jointures,
> exploration, export, et surtout les **règles de comportement exactes**
> (sémantique des valeurs manquantes, des types, etc.).
>
> **Usage visé.** Ce fichier peut être fourni à un agent IA disposant d'un
> **éditeur avancé Power Query (langage M)** afin qu'il **reproduise** un
> pipeline PyQuery : chaque transformation indique son équivalent Power Query
> et le code pandas généré. Les sections « Règles garanties » listent les
> comportements testés (utiles pour reproduire le résultat exact, pas seulement
> l'intention).

PyQuery est un ETL de bureau (Windows) qui reproduit l'expérience Power Query /
Data Wrangler : on importe un fichier, on applique des transformations par
boutons (zéro code), on voit un aperçu à chaque étape, et l'application
**génère le code pandas équivalent** (copiable-collable, exécutable tel quel).

---

## 1. Modèle général

- **Projet** : un ou plusieurs **sources** nommées. Chaque source a son propre
  **pipeline linéaire** d'étapes. Les sources convergent par des étapes de
  **jointure** (`merge`) ou d'**empilement** (`append`). Une source est
  désignée comme **résultat** du projet.
- **Étape** : une transformation unitaire, paramétrée, visible dans le panneau
  « Étapes appliquées ». On peut la **modifier**, la **déplacer**, la
  **supprimer** ; le recalcul repart du cache à partir de l'étape touchée.
- **Aperçu** : la grille montre au plus **1 000 lignes** (le total réel est en
  barre d'état) ; les calculs de fond portent sur le dataset **complet**.
- **Exploration** (lecture seule) : un panneau séparé montre des statistiques
  **sans jamais modifier les données** ni créer d'étape.
- **Contrat central** : `exec(code_généré) == résultat_du_pipeline`, garanti par
  des tests (`assert_frame_equal`) à l'échelle de chaque étape ET du projet
  entier.

**Ordre imposé** : la première étape d'une source est **toujours** un import
(`load_excel` / `load_csv` / `load_parquet`).

---

## 2. Import de données (sources)

| Format | Étape | Paramètres | Comportement |
|---|---|---|---|
| Excel | `load_excel` | `path`, `sheet` (nom ou index, défaut 0) | `pd.read_excel`. Choix de la feuille si le classeur en a plusieurs. |
| CSV | `load_csv` | `path`, `sep` (`;` `,` `\t` `\|`), `decimal` (`,` ou `.`), `encoding` (`utf-8-sig`, `utf-8`, `latin-1`) | `pd.read_csv`. Profils prêts : **Excel FR** (`;` + `,` + `utf-8-sig`), **standard** (`,` + `.` + `utf-8`), **latin-1** (anciens fichiers). |
| Parquet | `load_parquet` | `path` | `pd.read_parquet`. Types (dtypes) embarqués dans le fichier. |

**Équivalent Power Query** : `Excel.Workbook`, `Csv.Document` (avec
`Delimiter`, `Encoding`, `QuoteStyle`), `Parquet.Document`.

**Règle CSV** : `sep`/`decimal`/`encoding` sont dans une **liste fermée**
(pas de valeur libre). L'export CSV de PyQuery utilise les mêmes profils
(symétrie lecture/écriture).

---

## 3. Transformations — catalogue complet

Format de chaque entrée : **ce que ça fait** · paramètres · **règles exactes** ·
équivalent Power Query · code pandas généré.

### 3.1 Colonnes — type, création, structure

#### Changer le type — `change_type`
- **Params** : `column`, `dtype` ∈ {`int`, `float`, `str`, `datetime`, `bool`, `category`}, `nullable` (défaut `true`).
- **Règles** : `int`/`bool` deviennent des dtypes **nullables** (`Int64`/`boolean`)
  par défaut — comme Power Query, ils survivent aux colonnes semi-vides. Mettre
  `nullable=false` pour `int64`/`bool` stricts. **Limite `datetime`** : sans
  format explicite, l'inférence jour/mois est ambiguë sur du texte FR.
- **PQ** : `Table.TransformColumnTypes` (`Int64.Type`, `type text`, `type date`…).
- **pandas** : `df['col'] = df['col'].astype('Int64')` ; datetime → `pd.to_datetime(df['col'])`.

#### Renommer une colonne — `rename_column`
- **Params** : `old`, `new`.
- **Règles** : refuse une colonne **absente** ou un **nom déjà pris** (validation
  explicite, là où `df.rename` échouerait en silence).
- **PQ** : `Table.RenameColumns`. · **pandas** : `df.rename(columns={old: new})`.

#### Dupliquer une colonne — `duplicate_column`
- **Params** : `column`, `new_column` (nom nouveau, collision refusée).
- **PQ** : `Table.DuplicateColumn`. · **pandas** : `df['new'] = df['col']`.

#### Créer une colonne (calcul) — `add_column`
- **Params** : `new_column`, `left` (colonne), `op` ∈ {`+`, `-`, `*`, `/`, `//`, `%`, `**`, `concat`}, et **soit** `right_column` **soit** `right_value` (constante).
- **Règles** : builder **guidé, sans aucun `eval`** (sécurité — voir §8). **Pas
  d'imbrication** : `(A+B)×C` = deux étapes. **`concat`** convertit via
  `.astype('string')` → concaténer un **nombre et du texte fonctionne**
  (le nombre est rendu en texte) et les **NA restent NA** (jamais la chaîne
  `"nan"`).
- **PQ** : colonne personnalisée (`Table.AddColumn`, `[A] + [B]`,
  `Text.From([A]) & [B]`). · **pandas** : `df['new'] = df['A'] + df['B']` ;
  concat → `df['new'] = df['A'].astype('string') + df['B'].astype('string')`.

#### Colonne conditionnelle — `conditional_column`
- **Params** : `new_column`, `branches` (liste de `{condition, value|column}`),
  `else_value` **ou** `else_column`.
- **Règles** : « si … alors … sinon … », **multi-branches**. Chaque condition =
  la **brique condition** (§4). Chaque issue = **constante** ou **colonne** (pas
  d'expression). Si une issue constante est du **texte**, la colonne résultat
  est forcée en `string`. Une condition **NA** est traitée comme **non
  vérifiée** (issue suivante ou « sinon »).
- **PQ** : `if … then … else if … else …`. · **pandas** : `np.where(...)`
  (1 branche) ou `np.select([...], [...], default=...)` (multi) ; `import numpy as np`
  ajouté en tête si nécessaire.

#### Colonne d'index — `add_index_column`
- **Params** : `new_column` (défaut `Index`), `start` (défaut 1).
- **Règles** : `1..N` ou `0..N-1` ; ajoutée **en fin** ; **fige l'ordre des
  lignes** au moment de l'étape.
- **PQ** : `Table.AddIndexColumn`. · **pandas** : `df['Index'] = range(start, len(df) + start)`.

#### Fractionner une colonne — `split_column`
- **Params** : `column`, `mode` ∈ {`delimiter`, `position`}, `delimiter`,
  `parts` (défaut 2), `position`.
- **Règles** : le **nombre de colonnes est fixé par l'utilisateur** (jamais
  déduit des données → code déterministe). Moins de parties → **NA** ; surplus
  **non découpé dans la dernière colonne** (`n=parts-1`). Mode `position` = coupe
  en 2. Colonnes produites en dtype `string`, **ajoutées en fin** (Power Query
  insère sur place — réordonner ensuite si besoin). Original supprimé.
- **PQ** : `Table.SplitColumn` (`Splitter.SplitTextByDelimiter` /
  `…ByPositions`). · **pandas** : `df['col'].str.split(delim, n=parts-1, expand=True)`.

#### Fusionner des colonnes — `merge_columns`
- **Params** : `columns` (ordre choisi), `new_column` (nom nouveau), `separator`
  (défaut espace), `keep_originals` (défaut `false`).
- **Règles** : discipline `.astype('string')` → les **NA se propagent** (Power
  Query traite null comme vide : **choix différent, assumé**).
- **PQ** : `Table.CombineColumns` (`Combiner.CombineTextByDelimiter`).
- **pandas** : `df['new'] = df['A'].astype('string') + sep + df['B'].astype('string')`.

#### Extraire du texte — `extract_text`
- **Params** : `column`, `mode` ∈ {`length`, `first`, `last`, `before`, `after`},
  `n`, `delimiter`, `new_column` (sinon remplace en place).
- **Règles** : `before`/`after` via `str.partition` — délimiteur **absent** →
  `before` = texte entier, `after` = vide (comme Power Query).
- **PQ** : `Text.Length`, `Text.Start`, `Text.End`, `Text.BeforeDelimiter`,
  `Text.AfterDelimiter`.

#### Réordonner les colonnes — `reorder_columns`
- **Params** : `order` (**liste complète** des colonnes).
- **Règles** : si l'amont a changé et que la liste ne correspond plus, l'étape
  est **signalée en erreur** (pas de réordonnancement partiel silencieux).
- **PQ** : `Table.ReorderColumns`. · **pandas** : `df = df[[...]]`.

#### Supprimer des colonnes — `drop_columns`
- **Params** : `columns`.
- **Règles** : colonne absente → étape en erreur signalée.
- **PQ** : `Table.RemoveColumns`. · **pandas** : `df = df.drop(columns=[...])`.

### 3.2 Texte — `text_transform`
- **Params** : `column`, `mode` ∈ {`upper`, `lower`, `capitalize`, `trim`,
  `prefix`, `suffix`}, `value` (pour préfixe/suffixe).
- **Règles** : toujours en dtype `string` → **NA + préfixe = NA**. Une étape par
  mode.
- **PQ** : `Text.Upper`, `Text.Lower`, `Text.Proper`, `Text.Trim`,
  `prefix & [col]`, `[col] & suffix`.

### 3.3 Numérique — `numeric_transform`
- **Params** : `column`, `mode` ∈ {`round`, `abs`, `add`, `sub`, `mul`, `div`},
  `value` (décimales pour `round` ; opérande pour l'arithmétique).
- **Règles** : dtypes nullables préservés (`Int64 ÷ constante → Float64`).
  **Division par zéro refusée** à la validation.
- **PQ** : `Number.Round`, `Number.Abs`, `[col] + n`, `[col] / n`.

### 3.4 Lignes

#### Filtrer les lignes — `filter_conditions`
- **Params** : `conditions` (liste, voir §4), `combine` ∈ {`and`, `or`}.
- **Règles** : **N conditions**, combinateur **global** ET/OU (pas de mélange
  imbriqué). Index réinitialisé après filtrage. Voir §4 pour les opérateurs et
  la sémantique NA.
- **PQ** : `Table.SelectRows` (`each [A] > 100 and Text.Contains([B], "x")`).
- **pandas** : `df = df[(cond1) & (cond2)].reset_index(drop=True)` (variable
  `_mask` intermédiaire à partir de 3 conditions).
- **Note** : un ancien filtre mono-condition (`filter_rows`) reste lisible dans
  les fichiers `.json` mais l'UI ne crée que des `filter_conditions`.

#### Trier les lignes — `sort_rows`
- **Params** : `by` (colonnes), `ascending` (booléen par colonne).
- **PQ** : `Table.Sort`. · **pandas** : `df.sort_values(by=[...], ascending=[...], ignore_index=True)`.

#### Supprimer les doublons — `drop_duplicates`
- **Params** : `columns` (sous-ensemble ou vide = ligne entière), `keep` ∈ {`first`, `last`}.
- **PQ** : `Table.Distinct`. · **pandas** : `df.drop_duplicates(subset=…, keep=…).reset_index(drop=True)`.

#### Conserver / supprimer N lignes — `keep_rows`
- **Params** : `mode` ∈ {`keep_first`, `keep_last`, `drop_first`, `drop_last`}, `n`.
- **Règles** : `n` > nombre de lignes : « conserver » garde tout, « supprimer »
  vide la table. Index réinitialisé.
- **PQ** : `Table.FirstN`, `Table.LastN`, `Table.Skip`, `Table.RemoveLastN`.

#### Remplacer des valeurs — `replace_values`
- **Params** : `column`, `old_value`, `new_value`.
- **Règles** : correspondance sur la **valeur entière** de la cellule (pas de
  sous-chaîne).
- **PQ** : `Table.ReplaceValue` (`Replacer.ReplaceValue`).

#### Gérer les nulls — `handle_nulls`
- **Params** : `mode` ∈ {`drop_rows`, `fill_value`, `fill_mean`, `fill_median`,
  `ffill`, `bfill`}, `columns`, `value`.
- **Règles** : les modes de remplissage **exigent** des colonnes explicites.
  `ffill`/`bfill` = propagation avant/arrière (« Remplir vers le bas/haut »).
- **PQ** : `Table.SelectRows`/`Table.RemoveRowsWithErrors`, `Table.ReplaceValue`,
  `Table.FillDown`, `Table.FillUp`.

### 3.5 Regrouper — `group_by`
- **Params** : `by` (colonnes), `aggregations` (paires `[colonne, fonction]`).
- **Fonctions** : `sum`, `mean`, `median`, `count`, `min`, `max`, `nunique`.
- **Règles** : sortie **plate** (`as_index=False`), colonnes nommées
  `{colonne}_{fonction}`, groupes **NA conservés** (`dropna=False`). Si un nom de
  sortie n'est pas un identifiant Python valide (espace…), le code bascule sur la
  forme `.agg(**{...})`.
- **PQ** : `Table.Group` (`{"Montant_sum", each List.Sum([Montant])}`).
- **pandas** : `df.groupby([...], as_index=False, dropna=False).agg(...)`.

---

## 4. Brique condition partagée

Utilisée par **Filtrer** et **Colonne conditionnelle**. Une condition =
`(colonne, opérateur, valeur)`.

| Opérateur | Sens | Valeur | Sémantique NA |
|---|---|---|---|
| `==` `!=` `>` `>=` `<` `<=` | comparaisons | scalaire typé | NA exclus (comparaison fausse) |
| `contains` | contient (littéral, **pas** regex) | texte | NA → faux (exclus) |
| `not_contains` | ne contient pas | texte | **NA conservés** |
| `startswith` / `endswith` | commence / finit par | texte | NA → faux |
| `isna` / `notna` | est / n'est pas nul | — | test explicite |
| `isin` | est parmi | **liste** de scalaires | NA → faux |

**Règles clés** :
- Les opérateurs texte sont **littéraux** (`regex=False`) : `.*`, `(HT`, etc. sont
  cherchés tels quels, pas comme des expressions régulières.
- La valeur est **typée par le dialogue** selon le dtype de la colonne (virgule
  décimale FR acceptée), jamais interprétée comme du code.
- **PQ** : `[col] = v`, `[col] <> v`, `Text.Contains([col], v)`,
  `Text.StartsWith`, `[col] = null`, `List.Contains({…}, [col])`.

---

## 5. Multi-sources : jointures et empilement

### Jointure — `merge`
- **Params** : `right_source` (source à joindre), `how`, `left_on`, `right_on`
  (paires de clés), `suffixes` (2 textes distincts).
- **Types (`how`)** : `inner`, `left`, `right`, `full` (externe complète),
  `left_anti` (gauche sans correspondance), `right_anti` (droite sans
  correspondance).
- **Règles** :
  - **Une seule colonne-clé par paire**, portant le **nom de gauche**, quel que
    soit le type (renommage des clés de droite puis `merge on=` ; pandas coalesce
    les valeurs sur `right`/`full`).
  - Collisions de noms **hors clés** → **suffixes nommés d'après les sources**
    (`_commandes`/`_clients`), pas les `_x`/`_y` de pandas.
  - **Anti-jointures** : clés du côté opposé **dédupliquées** (pas de
    multiplication de lignes), colonnes d'**un seul** côté.
  - Refus explicite si la source de droite possède déjà une colonne portant le
    nom d'une clé de gauche.
- **PQ** : `Table.NestedJoin` + `Table.ExpandTableColumn` ; anti =
  `JoinKind.LeftAnti`/`RightAnti`.
- **pandas** : `df = df.merge(_droite, on=['ClientID'], how='left', suffixes=('_g','_d'))`.

### Empilement — `append`
- **Params** : `right_source`.
- **Règles** : `pd.concat`. **Union des colonnes** (une colonne absente d'un côté
  → **NA**). **Promotion de dtype** : `Int64` + `float64` → `Float64` nullable.
  Chaîner plusieurs `append` pour empiler N sources.
- **PQ** : `Table.Combine` / « Ajouter des requêtes ».
- **pandas** : `df = pd.concat([df, df_autre], ignore_index=True)`.

**Graphe** : les sources sont ordonnées par tri topologique (une source jointe
est calculée avant). Les **cycles sont refusés**. Renommer une source réécrit
les références des sources dépendantes.

---

## 6. Exploration des données (lecture seule)

N'ajoute **jamais** d'étape et ne génère pas de code — calcul **à la demande**
sur le dataset **complet** de la source active.

- **Résumé de colonne** : type, nombre de valeurs, manquantes (n + %),
  distinctes. Puis selon le type :
  - **numérique** : min, max, moyenne, médiane, écart-type, Q1/Q3 (+ mini
    box-plot) ;
  - **texte / catégoriel / booléen** : valeurs les plus fréquentes (compte + %,
    avec bar chart) ;
  - **datetime** : plus ancienne, plus récente, étendue.
- **Vue d'ensemble** : lignes, colonnes, cellules vides, mémoire, **lignes en
  double**. « Voir les doublons » = aperçu **temporaire** de la grille (pas
  d'étape).
- **Raccourcis d'action** (le pont vers une vraie étape) : « Filtrer sur cette
  colonne », clic sur une valeur fréquente → filtre `colonne == valeur`, « Gérer
  les nulls sur cette colonne », « Supprimer les doublons ». Ces boutons ouvrent
  les **mêmes** dialogues d'étapes que les menus.

**Détails** : le `%` est calculé sur le **total** (l'écart à 100 % signale les
NA). Le booléen est traité en catégoriel.

---

## 7. Export du résultat

- **Excel** (`.xlsx`, feuille « Résultat »).
- **CSV Excel FR** (défaut) : `;` + virgule décimale + `utf-8-sig` (avec BOM).
- **CSV standard** : `,` + point décimal + `utf-8`.
- Exporte le résultat **complet** (pas l'aperçu de 1 000 lignes) de la source
  **résultat**. Distinct de « Générer le code » (qui exporte le script pandas).

---

## 8. Règles sémantiques garanties (comportements testés)

Ces règles sont **vérifiées par des tests** ; les reproduire garantit un
résultat identique, pas seulement une intention similaire.

1. **Concaténer un nombre et du texte** → **possible** : le nombre est converti
   en texte (`.astype('string')`). Les **NA restent NA** (jamais `"nan"`). Vaut
   pour `add_column`/`concat` et `merge_columns`.
2. **Texte et NA** : toute opération texte (`text_transform`, `split`, `extract`,
   `merge_columns`) utilise le dtype `string` nullable → un NA en entrée reste un
   NA en sortie (ex. NA + préfixe = NA).
3. **`contains` est littéral**, jamais une regex : rechercher `.*` ne matche que
   le texte contenant littéralement `.*`.
4. **Sémantique NA du filtre** : `contains`/comparaisons **excluent** les NA ;
   `not_contains` les **conserve**.
5. **Entiers nullables** : `int`/`bool` → `Int64`/`boolean` par défaut → une
   colonne d'entiers avec des trous reste utilisable (pas de conversion en
   `float` surprise). `Int64 ÷ constante → Float64`.
6. **Division par zéro** : refusée (impossible de créer l'étape).
7. **Fractionnement** : nombre de colonnes **fixé** (pas déduit des données) ;
   parties manquantes → NA ; surplus non découpé dans la dernière colonne ;
   colonnes ajoutées **en fin**, pas sur place.
8. **Fusion de sources** : une seule colonne-clé (nom de gauche), coalescée ;
   anti-jointures sans multiplication de lignes.
9. **Empilement** : union des colonnes (manquantes → NA) ; promotion de dtype
   `Int64` + `float64` → `Float64`.
10. **Remplacement** : sur la valeur **entière** de la cellule (pas de
    sous-chaîne).
11. **Group by** : groupes NA **conservés** ; noms de sortie `{col}_{func}`.
12. **Réordonner** exige la **liste complète** des colonnes.
13. **Opérations de ligne** (filtre, doublons, N lignes, tri) réinitialisent
    l'index (raisonnement en **positions**, pas en index pandas).
14. **Sécurité** : aucun `eval`/`exec`/`df.query()`/`df.eval()` nulle part ; les
    conditions et calculs sont des **données déclaratives** traduites en
    opérations vectorisées. Un fichier de pipeline `.json` partagé est inoffensif
    à l'ouverture (kinds/paramètres/références validés, cycles refusés — sinon
    rejet sans rien exécuter).
15. **Contrat de reproductibilité** : le code pandas généré, exécuté tel quel,
    produit **exactement** le même tableau que l'aperçu (étape par étape et sur
    le projet complet).

---

## 9. Notes pour reproduire dans Power Query

- PyQuery raisonne en **positions de lignes** (index réinitialisé) ; Power Query
  aussi (pas d'index implicite exposé) — cohérent.
- PyQuery **fusionne les colonnes en propageant les NA** ; Power Query traite
  `null` comme chaîne vide dans `Text.Combine`. Pour un résultat identique,
  reproduire la propagation (ex. tester `null` avant de concaténer).
- PyQuery **ajoute les colonnes de fractionnement en fin** ; Power Query les
  insère sur place. Ajouter un `Table.ReorderColumns` si l'ordre importe.
- Les **types nullables** (`Int64`) de PyQuery correspondent à `Int64.Type` de
  Power Query ; attention aux colonnes d'entiers avec `null`.
- Les **agrégations** disponibles : somme, moyenne, médiane, comptage, min, max,
  nombre de valeurs distinctes (`List.Sum`, `List.Average`, `List.Median`,
  `Table.RowCount`, `List.Min`, `List.Max`, `List.Distinct` + comptage).

---

*Document généré à partir du code source de PyQuery (v1.5, 26 types d'étapes,
6 types de jointure, 13 opérateurs de condition). Se reporter au `README.md`
pour l'architecture et au code `core/steps/` pour les détails d'implémentation.*
