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

## Lancement

```powershell
.\.venv\Scripts\python.exe main.py
```

1. **↧ Importer Excel…** (choix de la feuille si le classeur en a plusieurs) ;
2. sélectionner une ou plusieurs colonnes dans la grille (clic sur l'en-tête
   ou une cellule = colonne entière ; Ctrl/Shift = multi-sélection) — les
   dialogues de transformation se pré-remplissent avec cette sélection ;
3. appliquer des transformations via la barre d'outils ;
4. **</> Générer le code** → **⎘ Copier** (ou export `.py`).

L'aperçu est limité aux 1 000 premières lignes pour la fluidité ; le nombre
réel de lignes est affiché dans la barre d'état. Le nombre de décimales des
colonnes flottantes se règle dans la barre d'état (« Décimales ») — réglage
d'affichage uniquement : ni les données ni le code généré ne sont affectés
(contrat verrouillé par test). Les colonnes très larges sont plafonnées et
élidées (…), valeur complète en tooltip.

## Les transformations

| Transformation | Classe | Choix documentés |
|---|---|---|
| Import Excel | `LoadExcelStep` | Toujours l'étape 1. Le code généré pointe vers le **fichier d'origine** (aucune copie temporaire). |
| Changer le type | `ChangeTypeStep` | `int`/`bool` → dtypes **nullables** (`Int64`/`boolean`) par défaut, comme Power Query : survit aux colonnes Excel semi-vides. Paramètre `nullable=False` pour les dtypes stricts (non exposé dans l'UI). Le code généré commente le piège (`# entier nullable…`). **Limite connue** : `datetime` sans `format=` → inférence ambiguë jour/mois sur du texte FR. |
| Group by | `GroupByStep` | Agrégations nommées `{colonne}_{fonction}`, sortie plate (`as_index=False`), groupes NA conservés (`dropna=False`). Si un nom de sortie n'est pas un identifiant Python (espace…), le coder bascule sur `.agg(**{...})` au lieu de la forme mot-clé (qui serait un SyntaxError). |
| Filtrer | `FilterRowsStep` | Valeur typée par le **dialogue** selon le dtype (virgule décimale FR acceptée). `contient` est littéral (`regex=False`) et **exclut** les NA ; `ne contient pas` les **conserve**. Index réinitialisé après filtrage. |
| Trier | `SortRowsStep` | Multi-colonnes, sens par colonne, `ignore_index=True` (on raisonne en positions de lignes, pas en index pandas). |
| Supprimer des colonnes | `DropColumnsStep` | Colonne absente → étape en erreur signalée (pas d'échec silencieux). |
| Renommer | `RenameColumnStep` | L'applier valide explicitement (colonne absente, collision de nom) car `df.rename` ignore silencieusement ; le code généré reste le `rename` idiomatique nu. Seule divergence applier/code — sur la validation, jamais sur le résultat. |
| Remplacer des valeurs | `ReplaceValuesStep` | Correspondance sur la valeur **entière** de la cellule (pas de sous-chaîne). |
| Gérer les nulls | `HandleNullsStep` | `drop_rows` (colonnes cochées ou toutes), `fill_value`, `fill_mean`, `fill_median`, `ffill`, `bfill`. Les modes de remplissage **exigent** des colonnes explicites. Code généré : une ligne par colonne. |
| Créer une colonne | `AddColumnStep` | Builder guidé `nouvelle = colonne <op> (colonne \| constante)`, **sans aucun `eval`** (voir Sécurité). `concat` convertit via `.astype('string')` : les NA **restent NA** au lieu de devenir la chaîne `"nan"`. Pas d'imbrication : `(A+B)×C` = deux étapes. |

### Sécurité de la création de colonne

Pas de `df.eval()` ni d'évaluation d'expression : un pipeline sérialisé puis
rechargé (fonctionnalité future) ne pourra jamais exécuter de code
arbitraire chez son destinataire, et les étapes restent traduisibles vers un
autre moteur. L'extension prévue (backlog) est un mode « expression
avancée » validé par **whitelist AST** (`ast.parse` restreint à
`BinOp`/`Name`/`Constant`, compilé vers les primitives du backend) — jamais
un eval brut.

## Architecture

```
core/                    ← aucun import Qt
├── step.py              Step (ABC) : dataclasses déclaratives, SANS pandas
├── pipeline.py          Pipeline : liste d'étapes, cache incrémental, codegen
├── backend.py           Backend (ABC) + TablePreview (seul format vu par l'UI)
├── steps/               une dataclass par transformation
└── backends/
    └── pandas_backend.py  exécution + génération de code pandas
ui/                      ← PySide6 uniquement, zéro logique de transformation
├── qt.py                point d'entrée unique des imports Qt (portage PyQt6 = ce fichier)
├── theme.py             QSS centralisée (peaufinage du natif, zéro asset à bundler)
├── main_window.py       orchestration (appelle le Pipeline, rien d'autre)
├── table_model.py       QAbstractTableModel sur TablePreview (+ formatage d'affichage)
├── header_view.py       en-tête deux lignes nom/dtype (dtype secondaire)
├── steps_panel.py       panneau « Étapes appliquées »
├── code_dialog.py       panneau du code généré (copier / exporter .py)
└── step_dialogs/        une boîte de dialogue par transformation
main.py                  lancement (+ mode --selftest pour le packaging)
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
- **Plugins Qt** (dont `platforms/qwindows.dll`) : inclus par les hooks
  PySide6 de PyInstaller ≥ 6 ; vérifié par l'autotest ci-dessous ;
- **UPX désactivé** : la compression aggrave les faux positifs antivirus.

Vérification du binaire sans interaction (utilisée après chaque build) :

```powershell
dist\PyQuery.exe --selftest chemin\vers\fichier.xlsx rapport.txt
# rapport.txt : status, traduction chargée, dimensions ; rapport.png : capture
```

### Contraintes connues du one-file

- **Taille** : ≈ 68 Mo (PySide6 + pandas + NumPy embarqués) ;
- **Démarrage à froid** : le one-file s'auto-extrait dans un dossier
  temporaire à chaque lancement — ≈ 3 s mesurés sur cette machine
  (import Excel de 1 500 lignes compris) ; un build one-dir (`--onedir`)
  démarre nettement plus vite si c'est gênant ;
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
utilisable).

## Backlog post-MVP

- **`SOURCE = r'...'` en tête du script généré** : extraire le chemin du
  fichier en variable pour rendre le script portable quand l'Excel est
  déplacé ou partagé.
- **Mode « expression avancée » pour la création de colonne** : whitelist
  AST (voir Sécurité), jamais d'eval brut.
- **`PolarsBackend` effectif** + sélecteur de moteur dans l'UI (le point
  d'extension est prêt, voir section dédiée).
- Sauvegarde / rechargement de pipeline (`.json`) — la sérialisation
  existe (`Pipeline.to_dict/from_dict`) ; l'UI reste à faire.
- Édition des paramètres d'une étape existante (double-clic) —
  `Pipeline.replace_step` existe déjà.
- Drag & drop dans le panneau d'étapes (boutons Monter/Descendre en place).
- `format=` explicite pour la conversion datetime (lever la limite FR).
- Variante « remplacer dans le texte » (sous-chaîne) de `ReplaceValuesStep`.
