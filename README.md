# PyQuery — ETL Excel → pandas, style Power Query

Application desktop Windows qui reproduit l'expérience **Power Query / Data
Wrangler** : on importe un fichier Excel, on applique des transformations en
cliquant sur des boutons (zéro code), l'aperçu de la grille se met à jour à
chaque étape, et on récupère à la fin le **code pandas équivalent**, prêt à
copier-coller — exécutable tel quel, hors de l'application.

![Aperçu](docs/apercu_toutes_transformations.png)

Chaque transformation est une **étape** du panneau « Étapes appliquées » :
cliquer sur une étape affiche l'état des données à ce moment-là ; on peut
supprimer, monter ou descendre une étape (l'aval est recalculé). Si une
étape devient invalide (ex. suppression d'un group by dont une étape aval
référence les colonnes), elle est marquée ⚠ en rouge, la grille affiche le
dernier état valide, et le pipeline reste éditable pour corriger.

## Installation

Prérequis : Python 3.11+ (développé et testé sous 3.14, pandas 3.x).

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Deux fichiers de dépendances aux publics distincts : **`requirements.txt`**
(planchers `>=`, pour **développer** avec des versions récentes) et
**`requirements-lock.txt`** (pins `==` exacts + PyInstaller, pour
**reproduire à l'identique le build de l'exe** — voir « Build de
l'exécutable »).

## Lancement

```powershell
.\.venv\Scripts\python.exe main.py
```

La barre d'outils est organisée en **groupes** : un bouton-menu par
famille (Fichier, Colonnes, Texte, Numérique, Lignes, **Combiner**) +
deux actions directes (Σ Regrouper, </> Code). Chaque transformation vit
dans le menu de son groupe.

1. **Fichier → Importer un fichier…** (Excel, CSV ou Parquet — choix de
   la feuille pour Excel, du profil pour CSV) : démarre un **nouveau
   projet** avec une source ;
2. sélectionner une ou plusieurs colonnes dans la grille (clic sur l'en-tête
   ou une cellule = colonne entière ; Ctrl/Shift = multi-sélection) — les
   dialogues de transformation se pré-remplissent avec cette sélection ;
3. appliquer des transformations via la barre d'outils ; double-clic sur une
   étape du panneau (ou bouton **Modifier**) pour rééditer ses paramètres en
   place — le recalcul repart du cache à partir de l'étape modifiée ;
4. **Combiner → Ajouter une source…** importe un 2ᵉ fichier comme source
   supplémentaire (sans écraser le projet) ; **Joindre…** / **Empiler…**
   convergent la source active avec une autre. Le panneau **Sources**
   (dock droit) liste toutes les sources : clic = bascule (grille +
   étapes suivent), ▶ marque la source **résultat** (Code / Export) ;
5. **Générer le code** → **⎘ Copier** (ou export `.py`) : tout le projet,
   sources dans l'ordre topologique ;
6. **Enregistrer… / Ouvrir…** : le projet se sauvegarde en `.json`
   (voir « Format de fichier pipeline ») ; **Exporter…** : écrit le
   résultat COMPLET (pas l'aperçu) de la source résultat en `.xlsx` ou `.csv`.

L'aperçu est limité aux 1 000 premières lignes pour la fluidité ; le nombre
réel de lignes est affiché dans la barre d'état. Le nombre de décimales des
colonnes flottantes se règle dans la barre d'état (« Décimales ») — réglage
d'affichage uniquement : ni les données ni le code généré ne sont affectés
(contrat verrouillé par test). Les colonnes très larges sont plafonnées et
élidées (…), valeur complète en tooltip.

## Les transformations

| Transformation | Classe | Choix documentés |
|---|---|---|
| Import Excel | `LoadExcelStep` | Première étape d'une source. Le code généré pointe vers le **fichier d'origine** (aucune copie temporaire). |
| Import CSV | `LoadCsvStep` | **Symétrie lecture/écriture avec les exports** : profils « Excel FR » (`;` + virgule décimale + `utf-8-sig`), « standard » (`,` + point + `utf-8`), et repli `latin-1` (anciens exports Windows). Séparateur / décimale / encodage en **whitelist fermée** (jamais de chaîne libre passée à `read_csv` depuis un `.json`). |
| Import Parquet | `LoadParquetStep` | Format binaire typé : dtypes embarqués, ni séparateur ni encodage. Nécessite `pyarrow` (embarqué dans l'exe). |
| Changer le type | `ChangeTypeStep` | `int`/`bool` → dtypes **nullables** (`Int64`/`boolean`) par défaut, comme Power Query : survit aux colonnes Excel semi-vides. Paramètre `nullable=False` pour les dtypes stricts (non exposé dans l'UI). Le code généré commente le piège (`# entier nullable…`). **Limite connue** : `datetime` sans `format=` → inférence ambiguë jour/mois sur du texte FR. |
| Group by | `GroupByStep` | Agrégations nommées `{colonne}_{fonction}`, sortie plate (`as_index=False`), groupes NA conservés (`dropna=False`). Si un nom de sortie n'est pas un identifiant Python (espace…), le coder bascule sur `.agg(**{...})` au lieu de la forme mot-clé (qui serait un SyntaxError). |
| Filtrer (multi-conditions) | `FilterConditionsStep` | N conditions de la **brique partagée** (voir section dédiée), combinateur global **ET/OU** — pas de mélange imbriqué (ce serait un mini-langage : refusé, même plafond que « pas d'imbrication » sur AddColumnStep). Valeur typée par le **dialogue** selon le dtype (virgule FR). `contient` littéral (`regex=False`), **exclut** les NA ; `ne contient pas` les **conserve** ; `est parmi` = liste de valeurs. Index réinitialisé. ≥ 3 conditions : code généré multi-ligne (variable `_mask`). |
| Filtrer (v1, hérité) | `FilterRowsStep` | **Conservé pour la rétrocompatibilité** : les `.json` v1/v1.5 se rechargent à l'identique (son applier délègue à la brique partagée — zéro logique dupliquée). Plus d'entrée de menu : l'édition d'un ancien filtre ouvre le dialogue multi-conditions pré-rempli, et la sauvegarde produit un `filter_conditions` équivalent. |
| Trier | `SortRowsStep` | Multi-colonnes, sens par colonne, `ignore_index=True` (on raisonne en positions de lignes, pas en index pandas). |
| Supprimer des colonnes | `DropColumnsStep` | Colonne absente → étape en erreur signalée (pas d'échec silencieux). |
| Renommer | `RenameColumnStep` | L'applier valide explicitement (colonne absente, collision de nom) car `df.rename` ignore silencieusement ; le code généré reste le `rename` idiomatique nu. Seule divergence applier/code — sur la validation, jamais sur le résultat. |
| Remplacer des valeurs | `ReplaceValuesStep` | Correspondance sur la valeur **entière** de la cellule (pas de sous-chaîne). |
| Gérer les nulls | `HandleNullsStep` | `drop_rows` (colonnes cochées ou toutes), `fill_value`, `fill_mean`, `fill_median`, `ffill`, `bfill`. Les modes de remplissage **exigent** des colonnes explicites. Code généré : une ligne par colonne. |
| Remplir vers le bas / haut | `HandleNullsStep` (réutilisée) | **Pas de nouvelle Step** : entrée de menu + dialogue dédiés qui construisent un `HandleNullsStep` `ffill`/`bfill` (applier/coder déjà testés). Distinct de « Gérer les nulls » par l'intention : ici on PROPAGE la valeur voisine (exports Excel à cellules fusionnées), là-bas on remplit par une valeur/statistique. |
| Créer une colonne | `AddColumnStep` | Builder guidé `nouvelle = colonne <op> (colonne \| constante)`, **sans aucun `eval`** (voir Sécurité). `concat` convertit via `.astype('string')` : les NA **restent NA** au lieu de devenir la chaîne `"nan"`. Pas d'imbrication : `(A+B)×C` = deux étapes. |
| Colonne conditionnelle | `ConditionalColumnStep` | « Si… alors… sinon » façon Power Query, branches multiples. Chaque condition = la **brique partagée** ; chaque issue = **constante ou colonne** (dualité fermée d'AddColumnStep, jamais une expression). Code : `np.where(...)` à une branche, `np.select([...], [...])` au-delà — `import numpy as np` ajouté en tête **seulement si nécessaire**. Une condition NA = non vérifiée (`.fillna(False)`, cohérent avec le filtre). Dtype : **si une issue constante est du texte → `string` nullable forcé** (discipline concat) ; limite assumée : `np.where` passe un `Int64` nullable en float en présence de NA. |
| Fractionner une colonne | `SplitColumnStep` | **Nombre de colonnes FIXÉ par l'utilisateur** (jamais déduit des données : code généré déterministe et reproductible). Lignes avec moins de parties → NA ; surplus NON découpé dans la dernière colonne (`n=parts-1`). Mode position = coupe en 2. Colonnes produites en dtype `string`, ajoutées **en fin** (Power Query insère sur place — réordonner ensuite si besoin) ; le coder délimiteur émet une variable intermédiaire `_parts`. |
| Fusionner des colonnes | `MergeColumnsStep` | Ordre choisi + séparateur, discipline `.astype('string')` : les **NA se propagent** (Power Query traite null comme vide — choix différent, assumé). Le nom fusionné doit être nouveau. Option conserver les originaux. |
| Extraire du texte | `ExtractTextStep` | longueur / N premiers / N derniers / avant / après délimiteur (`str.partition` : délimiteur absent → « avant » = texte entier, « après » = vide, comme Power Query). Nouvelle colonne ou remplacement en place. |
| Transformer le texte | `TextTransformStep` | Une Step paramétrique (mode) : MAJUSCULES, minuscules, capitaliser, trim, préfixe, suffixe — une ligne de code générée par mode, toujours en dtype `string` (NA + préfixe = NA). Trois entrées de menu pré-positionnent le mode. |
| Transformation numérique | `NumericTransformStep` | Arrondi (N décimales), valeur absolue, +/−/×/÷ constante. Dtypes nullables préservés (`Int64` ÷ constante → `Float64`, comportement pandas). Division par zéro refusée à la validation. |
| Dupliquer une colonne | `DuplicateColumnStep` | Copie sous un nom nouveau (collision refusée par l'applier). |
| Colonne d'index | `AddIndexColumnStep` | 1..N ou 0..N-1, ajoutée en fin ; fige l'ordre des lignes au moment de l'étape. Code : `range(start, len(df) + start)`. |
| Réordonner les colonnes | `ReorderColumnsStep` | Liste COMPLÈTE exigée : si l'amont a changé, l'étape est signalée en erreur plutôt que de réordonner partiellement. Code : `df = df[[…]]`. |
| Supprimer les doublons | `DropDuplicatesStep` | Ligne entière ou sous-ensemble coché, première/dernière occurrence, index réinitialisé. |
| Conserver / supprimer N lignes | `KeepRowsStep` | head/tail/iloc + `reset_index(drop=True)`. N > nb de lignes : « conserver » garde tout, « supprimer » vide la table. |
| Joindre (jointure) | `MergeSourcesStep` | Combine la source active avec une autre (voir « Modèle multi-sources »). 6 types : `inner`/`left`/`right`/`full` + anti-jointures `left_anti`/`right_anti`. **Une seule colonne-clé par paire** (nom de gauche), quel que soit le type — renommage des clés de droite puis merge `on=` (pandas coalesce sur right/full). Collisions hors clés : **suffixes nommés d'après les sources** (`_commandes`/`_clients`). Anti-jointures : clés de droite **dédupliquées** (pas de multiplication de lignes), colonnes d'un seul côté. |
| Empiler (append) | `AppendSourceStep` | Ajoute les lignes d'une autre source (`pd.concat`). **Union des colonnes** (manquantes → NA ; l'intersection perdrait des données). **Promotion de dtype** documentée : `Int64` + `float64` → `Float64` nullable — le code généré (même `pd.concat`) reproduit la promotion. |

### Sécurité de la création de colonne

Pas de `df.eval()` ni d'évaluation d'expression : un pipeline sérialisé puis
rechargé (fonctionnalité future) ne pourra jamais exécuter de code
arbitraire chez son destinataire, et les étapes restent traduisibles vers un
autre moteur. L'extension prévue (backlog) est un mode « expression
avancée » validé par **whitelist AST** (`ast.parse` restreint à
`BinOp`/`Name`/`Constant`, compilé vers les primitives du backend) — jamais
un eval brut.

### La brique condition partagée (`core/condition.py`)

Le filtre multi-conditions et la colonne conditionnelle reposent sur le
**même** mécanisme : une `Condition` = dataclass déclarative
`(colonne, opérateur, valeur)` — un seul système, pas deux parallèles.

- **Whitelist fermée de 13 opérateurs** : comparaisons (`==` `!=` `>`
  `>=` `<` `<=`), texte (`contient`, `ne contient pas`, `commence par`,
  `finit par` — tous **littéraux**, `regex=False`, pas de regex
  utilisateur), nullité (`est null`, `n'est pas null`), appartenance
  (`est parmi` une liste de valeurs).
- **Jamais d'évaluation de code** : pas d'`eval`/`exec`/`df.query()`/
  `df.eval()`. La valeur est une **donnée scalaire** (texte/nombre/
  booléen — un objet arbitraire est refusé à la construction) passée à
  une comparaison vectorisée (applier) ou émise en littéral Python via
  `repr()` (code généré). Un opérateur hors whitelist est impossible à
  construire (`ValueError` dès `__init__`).
- **Validation récursive au chargement** : les étapes porteuses
  reconstruisent chaque condition via `Condition.from_dict` (strict) —
  une condition malveillante **imbriquée** dans un `.json` (dans le
  tableau du filtre ou dans une branche de colonne conditionnelle) fait
  échouer le chargement du fichier entier, sans rien exécuter. Testé
  sur documents hostiles, plus une **preuve statique par AST** qu'aucun
  chemin de la brique n'appelle eval/exec/compile/query
  ([tests/test_conditions.py](tests/test_conditions.py),
  [tests/test_serialization.py](tests/test_serialization.py)).
- **Traduction dans le backend uniquement** (`_condition_mask` /
  `_condition_mask_code`, miroir l'une de l'autre) : le point
  d'extension Polars habituel. Le filtre v1 délègue à cette brique —
  l'équivalence est garantie par les tests existants.

## Modèle multi-sources : un graphe de sources qui convergent

Jusqu'au lot 3, un pipeline = une liste linéaire d'étapes sur un
DataFrame. Le lot 4 introduit **plusieurs sources nommées** qui
convergent par des jointures/empilements — sans réécrire l'existant.

**`Project` au-dessus de `Pipeline`** ([core/project.py](core/project.py)) :

- chaque source reste un `Pipeline` linéaire **inchangé** (mêmes 24
  transformations, même cache par index, mêmes dialogues, même codegen) ;
- `Project` tient `sources: dict[str, Pipeline]` + `output` (la source
  qui produit le résultat final). Le **mono-source est le cas dégénéré**
  (`{"main": ...}`) : aucun `if multi_source`, et la codegen d'un projet
  à une source est **identique au byte près** au pipeline seul ;
- la jointure/l'empilement sont des **étapes ordinaires** de la liste
  linéaire (`MergeSourcesStep`, `AppendSourceStep`) qui référencent une
  autre source par son **nom** (`right_source`) — on peut transformer
  avant et après. Le graphe n'est **pas stocké** : les arêtes se lisent
  dans les étapes, jamais de désynchronisation.

**Le seul point de contact** entre un `Pipeline` et le graphe : les
étapes combinantes ont besoin du résultat d'une autre source. Le backend
reçoit un `resolve(nom) -> DataFrame` **optionnel** (`None` en
mono-source → les tests isolés d'un pipeline sont intouchés) ; les 22
appliers non combinants ne changent pas d'une ligne.

**Résolution du graphe** : tri topologique (DFS tricolore, ordre
d'insertion → déterministe). **Cycles refusés par trois défenses** : le
dialogue de jointure exclut les descendants de la source active (on ne
peut pas créer de cycle à la souris) ; le chargement `.json` trie et
rejette ; le resolver tient une pile (défense en profondeur à
l'exécution). Jamais de boucle infinie.

**Cache transitif à l'étape près** — le point délicat : muter une étape
de la source A invalide A à partir de cette étape, **et** toute source
qui dépend de A **à partir de sa première étape combinante** seulement
(les étapes amont à la jointure restent en cache), transitivement. Une
source indépendante n'est jamais touchée. Mécanisme : un hook sur
`Pipeline._invalidate_from` notifie le `Project`, qui propage par
ensemble sale en convergeant sur l'index minimal (point fixe — termine
même sur un état cyclique).

**Codegen multi-sources** : une variable par source (`df_commandes`,
`df_clients` — slug déterministe), blocs émis dans l'**ordre
topologique** sous une bannière `# ===== Source : … =====`, imports
hoistés une fois en tête, et `df = df_<résultat>` en fin. L'invariant
`exec(generate_code()) == run()` tient à l'échelle du projet.

**Dépendances cassées inter-sources** : supprimer/renommer une source
dont une autre dépend suit le même esprit que les dépendances d'étapes —
`StepError` claire (« source “clients” introuvable »), source fautive
signalée ⚠, le reste navigable. Le renommage **réécrit** automatiquement
les références des dépendants.

**Sécurité** : un `.json` multi-sources hostile (référence de source
inexistante, **cycle**, `output` inconnu, `how` hors whitelist, clé de
jointure non scalaire, collision de variables entre noms de sources) est
rejeté par `PipelineFileError` — validation récursive descendant jusqu'à
chaque paramètre, rien d'exécuté ([tests/test_serialization.py](tests/test_serialization.py),
[tests/test_project.py](tests/test_project.py)).

## Format de fichier pipeline (`.json`, `format_version: 1`)

Un pipeline enregistré est de la **donnée déclarative pure** : à
l'ouverture, la reconstruction passe exclusivement par le registre
`kind → classe` — un `kind` inconnu, un paramètre inattendu ou une
version future sont rejetés avec un message clair, sans rien exécuter
(aucun eval/exec/import piloté par le fichier). Un pipeline partagé est
donc inoffensif chez son destinataire ; c'est testé sur documents
hostiles dans [tests/test_serialization.py](tests/test_serialization.py).

```json
{
  "format_version": 1,
  "app": "pyquery",
  "sources": {
    "clients":   { "steps": [ {"kind": "load_excel", "params": {}} ] },
    "commandes": { "steps": [
      {"kind": "load_csv", "params": {}},
      {"kind": "merge", "params": {"right_source": "clients", "how": "left",
                                   "left_on": ["ClientID"], "right_on": ["ID"]}}
    ] }
  },
  "output": "commandes"
}
```

**`format_version` reste 1** : la structure multi-sources était **déjà**
le format du lot 1 (`sources` à entrées nommées + `output`) — c'était
l'intention. Les seuls éléments nouveaux sont des *kinds* (`merge`,
`append`, `load_csv`, `load_parquet`), et un `.json` **mono-source
v1/v1.5 se recharge tel quel** (projet à une source « main »). Passer à
2 forcerait deux chemins d'écriture sans raison. Au chargement d'un
graphe : chaque `right_source` doit exister, `output` doit exister, le
graphe doit être **acyclique** — sinon `PipelineFileError`, rien
d'exécuté. Détails dans [core/serialization.py](core/serialization.py).

Si le fichier source d'une source n'existe plus à l'emplacement
enregistré, l'application propose de le re-sélectionner (en vérifiant,
pour Excel, que la feuille attendue existe) et recalcule tout.

## Export du résultat

**Exporter…** écrit le résultat complet du pipeline (`pipeline.run()`,
pas l'aperçu limité à 1 000 lignes) en :

- **`.xlsx`** (feuille « Résultat ») ;
- **`.csv` point-virgule — Excel FR** (défaut) : séparateur `;`,
  virgule décimale, UTF-8 **avec BOM** (`utf-8-sig`) pour qu'Excel FR
  l'ouvre correctement ;
- **`.csv` virgule — standard** : `,` et point décimal, pour l'échange
  de données.

Un pipeline en erreur (dépendance cassée) refuse d'exporter avec un
message clair. Cet export de *données* coexiste avec « Générer le
code » qui exporte le *script*.

## Exploration des données (lecture seule)

À la manière de Data Wrangler, PyQuery sépare deux mondes : **explorer**
(observer les données) et **transformer** (ajouter une étape). Le
panneau **« Résumé & exploration »** (dock de GAUCHE, à l'opposé des
panneaux d'action à droite — la position même porte la distinction)
informe sans jamais modifier le pipeline ni générer de code.

**Règle d'or** : l'exploration ne crée aucune étape. Le seul pont vers
l'action est un bouton explicite, sous un séparateur vert « → Agir »,
qui ouvre un dialogue d'étape **existant** pré-rempli.

**Calcul à la demande sur le dataset complet.** Les statistiques portent
sur `project.run()` de la source active (résultat COMPLET, pas l'aperçu
plafonné à 1 000 lignes), et se déclenchent au clic sur « Analyser »
(pas automatiquement à chaque sélection de colonne, pour ne pas
recalculer sur un gros fichier). Le **cache incrémental** garantit qu'
« Analyser » sur N colonnes successives ne relance pas `run()` : un seul
calcul, N profils sur le même résultat.

**Couche découplée.** Le calcul vit dans le backend
(`column_profile(data, column)`, `dataset_overview(data)`,
`duplicated_rows(data)`) et ne rend que des **structures pures**
(`ColumnProfile`, `DatasetOverview` — jamais un DataFrame), comme
`TablePreview`. Un futur `PolarsBackend` fournira les mêmes stats. Ces
méthodes sont en **lecture seule** : un test verrouille qu'elles ne
mutent jamais les données, un autre que rien ne fuit en type pandas.

- **Résumé de colonne** — toujours : type, nombre de valeurs, manquantes
  (n + %), distinctes. Puis selon le type (`kind`, décidé par le core) :
  min/max/moyenne/médiane/écart-type/quartiles + **mini box-plot** pour
  le numérique ; **top-valeurs** (compte + %) avec **bar chart** et
  boutons `= valeur` (clic → filtre `colonne == valeur`) pour le
  texte/catégoriel ; bornes min/max/étendue pour le datetime. Le
  booléen est traité en catégoriel ; les % sont sur le total (l'écart à
  100 % signale les NA). Graphes rendus en **QPainter natif** — aucune
  dépendance graphique à bundler (pas de matplotlib).
- **Vue d'ensemble** — lignes, colonnes, cellules vides, mémoire, et
  **lignes en double**. « Voir les N doublons » affiche les lignes
  identiques dans la grille (aperçu **temporaire** d'exploration,
  réversible en cliquant une étape, **ne crée pas d'étape**), distinct
  du bouton d'action « Supprimer les doublons… ».
- **Raccourcis d'action** — « Filtrer sur cette colonne », « Gérer les
  nulls sur cette colonne », « Supprimer les doublons » ouvrent les
  dialogues d'étapes existants pré-remplis. Ils passent par le **même**
  `_open_step_dialog` que les menus : l'étape produite est identique
  (testé), pas de chemin parallèle.

Si la source active est en erreur, l'analyse affiche un message clair au
lieu de planter.

## Grille interactive (en-têtes enrichis)

À la manière de Data Wrangler, chaque en-tête de colonne montre, sous le
nom et le dtype, une **mini-distribution** dessinée en QPainter :

- **numérique** : mini box-plot compact (min/Q1/médiane/Q3/max) ;
- **texte/catégoriel** : barre segmentée des valeurs dominantes — ou un
  **aplat neutre** au-delà de ~90 % de valeurs distinctes (identifiants,
  texte libre : la segmentation n'apporterait rien) ;
- **tous types** : une fine barre **valide / manquant** (proportion de
  NA d'un coup d'œil, l'info la plus utile).

**Échantillon vs analyse exacte.** Les mini-headers se calculent sur
l'**échantillon d'aperçu** (≤ 1000 lignes, déjà en cache) — instantanés,
signalés par un marqueur `~` et un tooltip. Le panneau « Analyser »
(dock gauche) reste la **vérité exacte sur le dataset complet**, à la
demande. Les deux se complètent : coup d'œil immédiat vs mesure précise.

**Performance.** Les stats sont calculées **une seule fois** par
changement d'aperçu (dans `_show_step`, via `column_profile` sur
l'échantillon) et poussées à l'en-tête ; le rendu de chaque mini-graphe
est mis en cache en **QPixmap** (un par colonne, régénéré seulement si la
largeur ou le thème change). Au scroll, la peinture ne fait que blitter —
aucune stat recalculée. Mini-graphes theme-aware (clair/sombre).

**Actions depuis l'en-tête.** Un **caret ▾** (clic gauche) ou le **clic
droit** ouvre un menu : Filtrer · Trier ↑/↓ · Changer le type · Supprimer
la colonne · Analyser. Chaque action passe par le **même**
`_open_step_dialog(preselected=[colonne])` que les menus — l'étape
produite est identique (testé), pas de chemin parallèle. Le **tri d'en-tête
ajoute une étape `sort_rows`** (pas un tri d'affichage temporaire),
cohérent avec « tout est une étape reflétée dans le code » — le menu le
signale (« ajoute une étape »). Le clic gauche hors caret garde la
sélection de colonne existante.

## Thème et apparence

- **Police Inter** (SIL Open Font License, redistribuable) — premier asset
  bundlé du projet, dans `assets/fonts/` (Regular / Medium / SemiBold /
  Bold, ≈ 1,6 Mo). Chargée au démarrage par `ui/fonts.py` via
  `QFontDatabase.addApplicationFont` puis `QApplication.setFont`, dans les
  deux chemins de `main.py`. **Fallback silencieux** sur la police système
  (Segoe UI) si les `.ttf` manquent — jamais de crash. Licence :
  `assets/fonts/Inter-LICENSE.txt`.
- **Thème clair + sombre.** `ui/theme.py` est un **système de tokens** :
  deux palettes de mêmes clés (`LIGHT`, `DARK`) définissent toutes les
  couleurs, le rayon d'arrondi et l'échelle d'espacement ; la QSS est
  **générée** à partir des tokens (`build_qss`). Ajuster une couleur ou un
  rayon se fait donc à **un seul endroit** — aucune couleur n'est en dur
  dans un widget, y compris les mini-graphes QPainter (qui lisent
  `chart_palette()` à chaque peinture et suivent le thème).
- **Accent bleu sobre** unique, décliné hover/pressed/sélection. La
  sélection de grille est un accent **pâle** (texte foncé conservé),
  reposant sur du tabulaire.
- **Bascule à chaud** : menu **Affichage → Mode sombre** réapplique la QSS
  sur `QApplication` (pas de redémarrage). Le choix est **persisté** entre
  sessions via `QSettings` (défaut : clair).
- Les couleurs **porteuses de sens** sont des tokens : bleu « exploration »
  (bandeau lecture seule), vert « → Agir » (adouci en sombre), rouge
  d'erreur des étapes ⚠ (lisible dans les deux thèmes).

## Architecture

```
core/                    ← aucun import Qt
├── step.py              Step (ABC) : dataclasses déclaratives, SANS pandas
├── condition.py         brique condition partagée (whitelist d'opérateurs)
├── pipeline.py          Pipeline : liste d'étapes, cache incrémental, codegen
├── project.py           Project : graphe de sources nommées (multi-sources)
├── naming.py            slug déterministe nom de source → variable de code
├── backend.py           Backend (ABC) + TablePreview + structures d'exploration
│                        (ColumnProfile / DatasetOverview — seuls formats vus par l'UI)
├── serialization.py     format .json versionné (sécurité + graphe multi-sources)
├── steps/               une dataclass par transformation
└── backends/
    └── pandas_backend.py  exécution + génération de code pandas + exports
ui/                      ← PySide6 uniquement, zéro logique de transformation
├── qt.py                point d'entrée unique des imports Qt (portage PyQt6 = ce fichier)
├── theme.py             système de tokens (LIGHT/DARK) → QSS générée + thème clair/
│                        sombre + chart_palette() ; table d'icônes ACTION_ICONS
│                        (QStyle ou glyphes Unicode) ; tout passe par decorate()
├── fonts.py             chargement de la police Inter (asset bundlé, fallback système)
├── main_window.py       orchestration (Project + source active, thème, rien d'autre)
├── table_model.py       QAbstractTableModel sur TablePreview (+ formatage d'affichage)
├── header_view.py       en-tête enrichi nom/dtype/mini-distribution (QPainter,
│                        cache pixmap) + caret/menu d'en-tête + tooltip échantillon
├── sources_panel.py     panneau « Sources » (bascule, résultat, renommer)
├── steps_panel.py       panneau « Étapes appliquées » (source active)
├── summary_panel.py     panneau « Exploration » lecture seule (stats, mini-graphes QPainter)
├── code_dialog.py       panneau du code généré (copier / exporter .py)
└── step_dialogs/        une boîte de dialogue par transformation
assets/fonts/            police Inter (.ttf) + licence OFL — premier asset bundlé
main.py                  lancement (police + thème ; + mode --selftest pour le packaging)
```

- Le résultat de chaque étape est mis en **cache** ; modifier/supprimer/
  déplacer l'étape *i* n'invalide le cache qu'à partir de *i* — cliquer sur
  une étape ou en ajouter une ne relit jamais le fichier Excel.
- Les appliers ne mutent **jamais** leur entrée (le cache en dépend).
- Contrat testé systématiquement : le code généré, exécuté tel quel,
  produit un DataFrame **strictement identique** (`assert_frame_equal`) au
  résultat du pipeline — étape par étape ET sur le pipeline complet.

## Comment ajouter un backend Polars

C'est le point d'extension central de l'architecture. Trois faits le rendent
peu coûteux :

1. **Les `Step` sont des dataclasses déclaratives sans pandas.** Une étape
   ne porte que ses paramètres (`ChangeTypeStep(column="Montant",
   dtype="float")`), un identifiant de type (`kind`) et un label. Elle ne
   sait ni s'exécuter ni écrire du code.
2. **Le backend est une double table de dispatch** `kind → applier` et
   `kind → coder`. `PandasBackend` enregistre, pour chaque `kind`, une
   fonction d'exécution `(step, data) -> data` et une fonction de génération
   `(step, var) -> str` (voir `PandasBackend._register_builtin`).
3. **L'UI ne voit jamais un DataFrame** : elle consomme des `TablePreview`
   (colonnes, dtypes, lignes en tuples Python, total), produits par
   `Backend.preview()`.

Écrire `PolarsBackend` se limite donc à :

```python
# core/backends/polars_backend.py
import polars as pl
from ..backend import Backend, TablePreview

class PolarsBackend(Backend):
    name = "polars"

    def __init__(self):
        self._appliers, self._coders = {}, {}
        self.register("load_excel", self._apply_load_excel, self._code_load_excel)
        self.register("change_type", ...)   # un enregistrement par kind
        ...

    def imports(self):
        return ["import polars as pl"]

    def preview(self, data: pl.DataFrame, max_rows=1000) -> TablePreview:
        head = data.head(max_rows)
        return TablePreview(columns=data.columns,
                            dtypes=[str(t) for t in data.dtypes],
                            rows=head.rows(), total_rows=len(data))
    ...
```

…c'est-à-dire les deux jeux de fonctions (un applier + un coder par `kind`,
avec les traductions de types logiques propres à Polars), plus `preview` /
`sheet_names` / `imports`. **Ni `core/step.py`, ni `core/pipeline.py`, ni
les classes d'étapes, ni `ui/` ne changent** — on injecte simplement
`Pipeline(PolarsBackend())` au lieu de `Pipeline(PandasBackend())`. Les
appliers Polars ne doivent pas muter leur entrée (contrat du cache), et le
harnais de tests existant (`tests/`) est réutilisable en paramétrant la
fixture `backend`.

## Build de l'exécutable Windows (.exe)

```powershell
.\.venv\Scripts\python.exe -m pip install pyinstaller
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm pyquery.spec
# → dist\PyQuery.exe (one-file, sans console)
```

Le [pyquery.spec](pyquery.spec) traite les pièges classiques :

- **Traductions Qt** : `main.py` charge `qtbase_<locale>.qm` via
  `QTranslator` ; le spec bundle les `.qm` sous `PySide6/translations/`
  (sinon les boutons standard retombent en anglais dans l'exe) ;
- **Moteurs Excel** : `openpyxl` et `xlrd` sont importés dynamiquement par
  pandas → `hiddenimports` explicites ;
- **Moteur Parquet** : `pyarrow` est chargé dynamiquement par
  `pd.read_parquet` → `collect_all("pyarrow")` embarque ses extensions C
  (l'autotest lit un `.parquet` en mémoire pour le vérifier) ;
- **Police Inter** : les `.ttf` d'`assets/fonts/` sont ajoutés aux `datas`
  et cherchés via `sys._MEIPASS` une fois gelé ; l'autotest expose
  `font_loaded=True` (famille « Inter » présente dans `QFontDatabase`) ;
- **Plugins Qt** (dont `platforms/qwindows.dll`) : inclus par les hooks
  PySide6 de PyInstaller ≥ 6 ; vérifié par l'autotest ci-dessous ;
- **UPX désactivé** : la compression aggrave les faux positifs antivirus.

Vérification du binaire sans interaction (utilisée après chaque build) :

```powershell
dist\PyQuery.exe --selftest chemin\vers\fichier.xlsx rapport.txt
# rapport.txt : status, traduction chargée, dimensions ; rapport.png : capture
```

### Contraintes connues du one-file

- **Taille** : ≈ 96 Mo (PySide6 + pandas + NumPy + **pyarrow** pour le
  Parquet embarqués ; pyarrow ajoute ≈ 28 Mo — c'est le prix du support
  Parquet) ;
- **Démarrage à froid** : le one-file s'auto-extrait dans un dossier
  temporaire à chaque lancement — ≈ 5 s mesurés sur cette machine
  (import Excel + vérification Parquet compris) ; un build one-dir
  (`--onedir`) démarre nettement plus vite si c'est gênant ;
- **Antivirus** : les exécutables PyInstaller one-file non signés
  déclenchent régulièrement des faux positifs (SmartScreen/Defender ou AV
  tiers). Parades : build one-dir, exclusion locale, ou signature de code ;
- l'exe est spécifique à l'architecture de build (Windows x64).

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest tests -q
```

Convention : pour chaque transformation, (1) l'applier est testé sur ses cas
limites (NA, non-mutation de l'entrée), (2) le code généré exécuté via
`exec` doit être `assert_frame_equal`-identique au résultat de l'applier.
S'y ajoutent les tests du pipeline complet (code de bout en bout,
sérialisation aller-retour) et de la gestion d'étapes (cache invalidé au bon
index, dépendances cassées → `StepError` avec l'index fautif, amont
utilisable). Pour le multi-sources ([tests/test_project.py](tests/test_project.py),
[tests/test_merge_sources.py](tests/test_merge_sources.py)) : jointures
× 6 types avec `exec == run` sur projet complet, cache transitif à
l'étape près (dont le point-fixe à deux chemins), cycles refusés sans
boucle infinie, et graphes `.json` hostiles rejetés.

## Backlog

Fait en v1.5 lot 1 : sauvegarde/rechargement `.json` (format versionné),
export du résultat (`.xlsx`/`.csv`), édition d'étape en place, système
d'icônes centralisé, dialogue « Changer le type » (manquait en v1).
Fait en v1.5 lot 2 : toolbar en groupes (boutons-menus, table
déclarative `TRANSFORM_DIALOGS` — un nouveau bouton = une ligne), et
11 transformations : fractionner, fusionner, extraire, texte (casse/
trim/préfixe/suffixe), numérique (arrondi/abs/arithmétique), dupliquer,
index, réordonner, doublons, N lignes, remplir bas/haut.
Fait en v1.5 lot 3 : brique condition partagée (`core/condition.py`,
whitelist fermée, preuve AST sans eval/exec), filtre multi-conditions
ET/OU (l'ancien filtre reste chargeable), colonne conditionnelle
si/alors/sinon multi-branches (`np.where`/`np.select`, import numpy
conditionnel).
Fait en v1.5 lot 4 : **multi-sources et jointures** — `Project` (graphe
de sources nommées) au-dessus de `Pipeline` (mono-source = cas
dégénéré, codegen byte-identique), jointures 6 types (+ anti), append
(union + promotion de dtype), import CSV/Parquet, panneau Sources,
cache transitif à l'étape près, cycles refusés. Le format `.json` reste
en version 1.
Fait en v1.5 lot 5 : **exploration des données** (lecture seule, façon
Data Wrangler) — panneau Résumé (stats de colonne, box-plot / bar chart
en QPainter natif), vue d'ensemble (lignes/doublons/mémoire), raccourcis
d'action vers les dialogues d'étapes existants. Découplé (stats dans le
backend, structures pures), calcul à la demande sur le dataset complet,
n'ajoute jamais d'étape.
Fait en v1.5 lot 6 : **direction artistique** — police Inter (premier
asset bundlé), système de tokens `LIGHT`/`DARK` → QSS générée, thème
clair + sombre avec bascule à chaud (menu Affichage) et persistance
QSettings, accent bleu sobre, sélection de grille pâle. Zéro changement
de comportement.
Fait en v1.5 lot 7 : **grille interactive** façon Data Wrangler —
en-têtes enrichis (mini box-plot / barre segmentée / barre valide-
manquant, calculés sur l'échantillon, cache pixmap par colonne), menu
d'en-tête (caret + clic droit) routant vers les mêmes étapes que les
menus, tri d'en-tête = étape `sort_rows`. Affichage pur : ne touche ni
pipeline ni codegen.

- **Histogramme numérique** dans le résumé (bins calculés côté backend)
  — le box-plot actuel se dessine des seules stats ; un histogramme
  demanderait d'étendre `NumericStats` avec les comptes de bins.
- **`SOURCE = r'...'` en tête du script généré** : extraire le chemin du
  fichier en variable pour rendre le script portable quand l'Excel est
  déplacé ou partagé.
- **Mode « expression avancée » pour la création de colonne** : whitelist
  AST (voir Sécurité), jamais d'eval brut.
- **`PolarsBackend` effectif** + sélecteur de moteur dans l'UI (le point
  d'extension est prêt, voir section dédiée).
- Drag & drop dans le panneau d'étapes (boutons Monter/Descendre en place).
- `format=` explicite pour la conversion datetime (lever la limite FR).
- Variante « remplacer dans le texte » (sous-chaîne) de `ReplaceValuesStep`.
