"""Implémentation pandas du :class:`~core.backend.Backend`.

Chaque type d'étape est branché par une paire de fonctions enregistrées
dans deux tables de dispatch (clé = ``Step.kind``) :

- un **applier** ``(step, data) -> data`` : exécute la transformation ;
- un **coder** ``(step, var) -> str`` : produit le code pandas équivalent.

Ajouter une transformation = une classe dans ``core/steps/`` + une paire
applier/coder ici (enregistrée dans :meth:`PandasBackend._register_builtin`).
Un futur ``PolarsBackend`` suivra exactement le même schéma avec ses
propres appliers/coders.
"""

from __future__ import annotations

from typing import Any, Callable

import numpy as np
import pandas as pd

from ..backend import (
    Backend,
    ColumnProfile,
    DatasetOverview,
    DatetimeStats,
    NumericStats,
    TablePreview,
)
from ..condition import Condition
from ..naming import source_var
from ..step import Step
from ..steps import (
    AddColumnStep,
    AddIndexColumnStep,
    AppendSourceStep,
    ChangeTypeStep,
    ConditionalColumnStep,
    DropColumnsStep,
    DropDuplicatesStep,
    DuplicateColumnStep,
    ExtractTextStep,
    FilterConditionsStep,
    FilterRowsStep,
    GroupByStep,
    HandleNullsStep,
    KeepRowsStep,
    LoadCsvStep,
    LoadExcelStep,
    LoadParquetStep,
    MergeColumnsStep,
    MergeSourcesStep,
    NumericTransformStep,
    RenameColumnStep,
    ReorderColumnsStep,
    ReplaceValuesStep,
    SortRowsStep,
    SplitColumnStep,
    TextTransformStep,
)

Applier = Callable[[Step, Any], Any]
Coder = Callable[[Step, str], str]


class PandasBackend(Backend):
    """Backend pandas : exécution des étapes et génération de code pandas."""

    name = "pandas"

    #: Traduction des types logiques de ChangeTypeStep vers les dtypes pandas
    #: (int et bool dépendent de `step.nullable`, voir :meth:`_pandas_dtype`).
    _DTYPES = {
        "float": "float64",
        "str": "string",
        "category": "category",
    }

    def __init__(self) -> None:
        self._appliers: dict[str, Applier] = {}
        self._coders: dict[str, Coder] = {}
        # kind → applier combinant (step, gauche, droite) : étapes qui
        # consomment la table d'une AUTRE source (jointure, append).
        self._combiners: dict[str, Callable[[Step, Any, Any], Any]] = {}
        # kind → imports supplémentaires requis par le code généré de
        # cette étape (ex. numpy pour la colonne conditionnelle).
        self._extra_imports: dict[str, tuple[str, ...]] = {}
        self._register_builtin()

    # ------------------------------------------------------------------
    # Interface Backend
    # ------------------------------------------------------------------
    def apply_step(self, step: Step, data: Any, resolve=None) -> Any:
        combiner = self._combiners.get(step.kind)
        if combiner is not None:
            if resolve is None:
                raise RuntimeError(
                    f"étape {step.kind!r} hors projet : aucune source à résoudre"
                )
            return combiner(step, data, resolve(step.right_source))
        applier = self._appliers.get(step.kind)
        if applier is None:
            raise NotImplementedError(
                f"étape {step.kind!r} non supportée par le backend {self.name}"
            )
        return applier(step, data)

    def code_for(self, step: Step, var: str = "df") -> str:
        return self._coders[step.kind](step, var)

    def imports(self, steps: list[Step] | None = None) -> list[str]:
        """Imports du script généré : pandas toujours, plus les imports
        déclarés par les étapes effectivement présentes (ex. numpy)."""
        extra: list[str] = []
        for step in steps or []:
            for line in self._extra_imports.get(step.kind, ()):
                if line not in extra:
                    extra.append(line)
        return sorted(extra) + ["import pandas as pd"]

    def preview(self, data: pd.DataFrame, max_rows: int = 1000) -> TablePreview:
        head = data.head(max_rows)
        # Normalise tous les marqueurs de null pandas (NaN, NaT, pd.NA)
        # en None : l'UI ne doit jamais dépendre des types pandas.
        head = head.astype(object).where(head.notna(), None)
        return TablePreview(
            columns=[str(c) for c in data.columns],
            dtypes=[str(t) for t in data.dtypes],
            rows=list(head.itertuples(index=False, name=None)),
            total_rows=len(data),
        )

    # ------------------------------------------------------------------
    # Exploration (lecture seule) — aucune mutation, aucune codegen.
    # ------------------------------------------------------------------
    @staticmethod
    def _py(value: Any) -> Any:
        """Scalaire numpy/pandas → scalaire Python natif (structure pure)."""
        if value is None or (not isinstance(value, str) and pd.isna(value)):
            return None
        return value.item() if hasattr(value, "item") else value

    def column_profile(self, data: pd.DataFrame, column: str, top: int = 10) -> ColumnProfile:
        series = data[column]
        total = len(series)
        missing = int(series.isna().sum())
        profile = ColumnProfile(
            name=str(column),
            dtype=str(series.dtype),
            kind="other",
            total=total,
            missing=missing,
            missing_pct=(missing / total * 100.0) if total else 0.0,
            distinct=int(series.nunique(dropna=True)),
        )
        non_null = series.dropna()
        if pd.api.types.is_datetime64_any_dtype(series):
            profile.kind = "datetime"
            if not non_null.empty:
                lo, hi = non_null.min(), non_null.max()
                profile.datetime = DatetimeStats(
                    min=lo.isoformat(), max=hi.isoformat(), span=str(hi - lo)
                )
        elif pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series):
            profile.kind = "numeric"
            if not non_null.empty:
                std = non_null.std()  # NaN si une seule valeur (ddof=1)
                profile.numeric = NumericStats(
                    min=float(non_null.min()),
                    max=float(non_null.max()),
                    mean=float(non_null.mean()),
                    median=float(non_null.median()),
                    std=0.0 if pd.isna(std) else float(std),
                    q1=float(non_null.quantile(0.25)),
                    q3=float(non_null.quantile(0.75)),
                )
        else:  # texte, catégoriel, booléen → valeurs les plus fréquentes
            profile.kind = "categorical"
            counts = series.value_counts(dropna=True).head(top)
            profile.top_values = [
                (self._py(value), int(count),
                 (int(count) / total * 100.0) if total else 0.0)
                for value, count in counts.items()
            ]
        return profile

    def dataset_overview(self, data: pd.DataFrame) -> DatasetOverview:
        rows, cols = data.shape
        return DatasetOverview(
            total_rows=int(rows),
            total_columns=int(cols),
            duplicate_rows=int(data.duplicated().sum()),
            total_cells=int(rows) * int(cols),
            missing_cells=int(data.isna().sum().sum()),
            memory_bytes=int(data.memory_usage(deep=True).sum()),
        )

    def duplicated_rows(self, data: pd.DataFrame) -> pd.DataFrame:
        # keep=False : TOUTES les occurrences des lignes en double, pour
        # que l'utilisateur voie les copies groupées. Index réinitialisé
        # (aperçu d'exploration, positions de lignes).
        return data[data.duplicated(keep=False)].reset_index(drop=True)

    def sheet_names(self, path: str) -> list[str]:
        with pd.ExcelFile(path) as file:
            return [str(name) for name in file.sheet_names]

    def write_excel(self, data: pd.DataFrame, path: str) -> None:
        data.to_excel(path, index=False, sheet_name="Résultat")

    def write_csv(
        self, data: pd.DataFrame, path: str, sep: str = ";", decimal: str = ","
    ) -> None:
        data.to_csv(path, index=False, sep=sep, decimal=decimal, encoding="utf-8-sig")

    # ------------------------------------------------------------------
    # Enregistrement des étapes
    # ------------------------------------------------------------------
    def register(
        self,
        kind: str,
        applier: Applier,
        coder: Coder,
        imports: tuple[str, ...] = (),
    ) -> None:
        """Branche un type d'étape sur ce backend. ``imports`` : lignes
        d'import à ajouter en tête du script généré quand une étape de
        ce type est présente dans le pipeline."""
        self._appliers[kind] = applier
        self._coders[kind] = coder
        if imports:
            self._extra_imports[kind] = imports

    def register_combiner(
        self,
        kind: str,
        combiner: Callable[[Step, Any, Any], Any],
        coder: Coder,
        imports: tuple[str, ...] = (),
    ) -> None:
        """Branche une étape COMBINANTE : son applier reçoit aussi la
        table de la source de droite (résolue par le projet via le
        paramètre ``resolve`` d'``apply_step``)."""
        self._combiners[kind] = combiner
        self._coders[kind] = coder
        if imports:
            self._extra_imports[kind] = imports

    def _register_builtin(self) -> None:
        self.register(LoadExcelStep.kind, self._apply_load_excel, self._code_load_excel)
        self.register(ChangeTypeStep.kind, self._apply_change_type, self._code_change_type)
        self.register(GroupByStep.kind, self._apply_group_by, self._code_group_by)
        self.register(DropColumnsStep.kind, self._apply_drop_columns, self._code_drop_columns)
        self.register(RenameColumnStep.kind, self._apply_rename_column, self._code_rename_column)
        self.register(SortRowsStep.kind, self._apply_sort_rows, self._code_sort_rows)
        self.register(FilterRowsStep.kind, self._apply_filter_rows, self._code_filter_rows)
        self.register(ReplaceValuesStep.kind, self._apply_replace_values, self._code_replace_values)
        self.register(HandleNullsStep.kind, self._apply_handle_nulls, self._code_handle_nulls)
        self.register(AddColumnStep.kind, self._apply_add_column, self._code_add_column)
        self.register(SplitColumnStep.kind, self._apply_split_column, self._code_split_column)
        self.register(MergeColumnsStep.kind, self._apply_merge_columns, self._code_merge_columns)
        self.register(ExtractTextStep.kind, self._apply_extract_text, self._code_extract_text)
        self.register(TextTransformStep.kind, self._apply_text_transform, self._code_text_transform)
        self.register(NumericTransformStep.kind, self._apply_numeric_transform, self._code_numeric_transform)
        self.register(DuplicateColumnStep.kind, self._apply_duplicate_column, self._code_duplicate_column)
        self.register(AddIndexColumnStep.kind, self._apply_add_index_column, self._code_add_index_column)
        self.register(ReorderColumnsStep.kind, self._apply_reorder_columns, self._code_reorder_columns)
        self.register(DropDuplicatesStep.kind, self._apply_drop_duplicates, self._code_drop_duplicates)
        self.register(KeepRowsStep.kind, self._apply_keep_rows, self._code_keep_rows)
        self.register(FilterConditionsStep.kind, self._apply_filter_conditions, self._code_filter_conditions)
        self.register(ConditionalColumnStep.kind, self._apply_conditional_column,
                      self._code_conditional_column, imports=("import numpy as np",))
        self.register_combiner(MergeSourcesStep.kind, self._apply_merge, self._code_merge)
        self.register_combiner(AppendSourceStep.kind, self._apply_append, self._code_append)
        self.register(LoadCsvStep.kind, self._apply_load_csv, self._code_load_csv)
        self.register(LoadParquetStep.kind, self._apply_load_parquet, self._code_load_parquet)

    # ------------------------------------------------------------------
    # load_excel
    # ------------------------------------------------------------------
    def _apply_load_excel(self, step: LoadExcelStep, data: Any) -> pd.DataFrame:
        return pd.read_excel(step.path, sheet_name=step.sheet)

    def _code_load_excel(self, step: LoadExcelStep, var: str) -> str:
        return f"{var} = pd.read_excel({step.path!r}, sheet_name={step.sheet!r})"

    # ------------------------------------------------------------------
    # load_csv / load_parquet (sources, lot 4)
    # ------------------------------------------------------------------
    def _apply_load_csv(self, step: LoadCsvStep, data: Any) -> pd.DataFrame:
        return pd.read_csv(step.path, sep=step.sep, decimal=step.decimal,
                           encoding=step.encoding)

    def _code_load_csv(self, step: LoadCsvStep, var: str) -> str:
        return (
            f"{var} = pd.read_csv({step.path!r}, sep={step.sep!r}, "
            f"decimal={step.decimal!r}, encoding={step.encoding!r})"
        )

    def _apply_load_parquet(self, step: LoadParquetStep, data: Any) -> pd.DataFrame:
        return pd.read_parquet(step.path)

    def _code_load_parquet(self, step: LoadParquetStep, var: str) -> str:
        return f"{var} = pd.read_parquet({step.path!r})"

    # ------------------------------------------------------------------
    # change_type
    # ------------------------------------------------------------------
    def _pandas_dtype(self, step: ChangeTypeStep) -> str:
        """Type logique → dtype pandas, selon `step.nullable` pour int/bool."""
        if step.dtype == "int":
            return "Int64" if step.nullable else "int64"
        if step.dtype == "bool":
            return "boolean" if step.nullable else "bool"
        return self._DTYPES[step.dtype]

    def _apply_change_type(self, step: ChangeTypeStep, df: pd.DataFrame) -> pd.DataFrame:
        # copy() : le pipeline met les résultats intermédiaires en cache,
        # une mutation en place corromprait l'état des étapes amont.
        df = df.copy()
        if step.dtype == "datetime":
            # Limite MVP : pas de format= → inférence ambiguë jour/mois sur
            # du texte FR (voir docstring de ChangeTypeStep).
            df[step.column] = pd.to_datetime(df[step.column])
        else:
            df[step.column] = df[step.column].astype(self._pandas_dtype(step))
        return df

    def _code_change_type(self, step: ChangeTypeStep, var: str) -> str:
        if step.dtype == "datetime":
            return f"{var}[{step.column!r}] = pd.to_datetime({var}[{step.column!r}])"
        dtype = self._pandas_dtype(step)
        line = f"{var}[{step.column!r}] = {var}[{step.column!r}].astype({dtype!r})"
        # 'Int64'/'boolean' (majuscule) sont des pièges à la relecture :
        # expliciter dans le script exporté.
        if step.dtype == "int" and step.nullable:
            line += "  # entier nullable (supporte les NA)"
        elif step.dtype == "bool" and step.nullable:
            line += "  # booléen nullable (supporte les NA)"
        return line

    # ------------------------------------------------------------------
    # group_by
    # ------------------------------------------------------------------
    def _apply_group_by(self, step: GroupByStep, df: pd.DataFrame) -> pd.DataFrame:
        # Agrégations nommées : sortie plate, une colonne par agrégation.
        # dropna=False : les groupes NA sont conservés (comme Power Query).
        named = {
            name: (col, func)
            for name, (col, func) in zip(step.output_names(), step.aggregations)
        }
        return df.groupby(step.by, as_index=False, dropna=False).agg(**named)

    def _code_group_by(self, step: GroupByStep, var: str) -> str:
        groupby = f"{var}.groupby({step.by!r}, as_index=False, dropna=False)"
        names = step.output_names()
        pairs = list(zip(names, step.aggregations))
        if all(name.isidentifier() for name in names):
            args = ",\n".join(
                f"    {name}=({col!r}, {func!r})" for name, (col, func) in pairs
            )
            return f"{var} = {groupby}.agg(\n{args},\n)"
        # Noms de sortie non-identifiants (espaces, tirets…) : la forme
        # mot-clé est un SyntaxError, on passe par un dict déballé.
        entries = ",\n".join(
            f"    {name!r}: ({col!r}, {func!r})" for name, (col, func) in pairs
        )
        return f"{var} = {groupby}.agg(**{{\n{entries},\n}})"

    # ------------------------------------------------------------------
    # drop_columns
    # ------------------------------------------------------------------
    def _apply_drop_columns(self, step: DropColumnsStep, df: pd.DataFrame) -> pd.DataFrame:
        return df.drop(columns=step.columns)

    def _code_drop_columns(self, step: DropColumnsStep, var: str) -> str:
        return f"{var} = {var}.drop(columns={step.columns!r})"

    # ------------------------------------------------------------------
    # rename_column
    # ------------------------------------------------------------------
    def _apply_rename_column(self, step: RenameColumnStep, df: pd.DataFrame) -> pd.DataFrame:
        # df.rename ignore silencieusement une clé absente : on valide
        # explicitement pour que l'étape fautive soit signalée dans l'UI.
        if step.old not in df.columns:
            raise KeyError(f"colonne absente : {step.old!r}")
        if step.new != step.old and step.new in df.columns:
            raise ValueError(f"la colonne {step.new!r} existe déjà")
        return df.rename(columns={step.old: step.new})

    def _code_rename_column(self, step: RenameColumnStep, var: str) -> str:
        return f"{var} = {var}.rename(columns={{{step.old!r}: {step.new!r}}})"

    # ------------------------------------------------------------------
    # sort_rows
    # ------------------------------------------------------------------
    def _apply_sort_rows(self, step: SortRowsStep, df: pd.DataFrame) -> pd.DataFrame:
        return df.sort_values(by=step.by, ascending=step.ascending, ignore_index=True)

    def _code_sort_rows(self, step: SortRowsStep, var: str) -> str:
        return (
            f"{var} = {var}.sort_values(by={step.by!r}, "
            f"ascending={step.ascending!r}, ignore_index=True)"
        )

    # ------------------------------------------------------------------
    # Brique condition partagée (filtres + colonne conditionnelle)
    # ------------------------------------------------------------------
    def _condition_mask(self, cond: Condition, df: pd.DataFrame) -> pd.Series:
        """Masque booléen d'une :class:`~core.condition.Condition`.

        SÉCURITÉ : ``cond.value`` est une donnée passée à une opération
        vectorisée — jamais évaluée comme du code. Les opérateurs texte
        sont littéraux (``regex=False``). Sémantique NA documentée dans
        ``core/condition.py``.
        """
        s = df[cond.column]
        op = cond.op
        if op == "==":
            return s == cond.value
        if op == "!=":
            return s != cond.value
        if op == ">":
            return s > cond.value
        if op == ">=":
            return s >= cond.value
        if op == "<":
            return s < cond.value
        if op == "<=":
            return s <= cond.value
        if op == "contains":
            return s.str.contains(cond.value, regex=False, na=False)
        if op == "not_contains":
            return ~s.str.contains(cond.value, regex=False, na=False)
        if op == "startswith":
            return s.str.startswith(cond.value, na=False)
        if op == "endswith":
            return s.str.endswith(cond.value, na=False)
        if op == "isna":
            return s.isna()
        if op == "notna":
            return s.notna()
        return s.isin(cond.value)  # isin (whitelist close : dernier cas)

    def _condition_mask_code(self, cond: Condition, var: str) -> str:
        """Expression source du masque, miroir de :meth:`_condition_mask`.

        La valeur est émise via ``repr()`` : toujours un LITTÉRAL Python
        (une chaîne hostile reste une chaîne). L'équivalence des deux
        traductions est garantie par les tests ``exec(code) == run()``.
        """
        col = f"{var}[{cond.column!r}]"
        op = cond.op
        if op in ("==", "!=", ">", ">=", "<", "<="):
            return f"{col} {op} {cond.value!r}"
        if op == "contains":
            return f"{col}.str.contains({cond.value!r}, regex=False, na=False)"
        if op == "not_contains":
            return f"~{col}.str.contains({cond.value!r}, regex=False, na=False)"
        if op == "startswith":
            return f"{col}.str.startswith({cond.value!r}, na=False)"
        if op == "endswith":
            return f"{col}.str.endswith({cond.value!r}, na=False)"
        if op == "isna":
            return f"{col}.isna()"
        if op == "notna":
            return f"{col}.notna()"
        return f"{col}.isin({cond.value!r})"

    # ------------------------------------------------------------------
    # filter_rows (mono-condition historique — délègue à la brique)
    # ------------------------------------------------------------------
    def _apply_filter_rows(self, step: FilterRowsStep, df: pd.DataFrame) -> pd.DataFrame:
        mask = self._condition_mask(Condition(step.column, step.op, step.value), df)
        return df[mask].reset_index(drop=True)

    def _code_filter_rows(self, step: FilterRowsStep, var: str) -> str:
        expr = self._condition_mask_code(Condition(step.column, step.op, step.value), var)
        return f"{var} = {var}[{expr}].reset_index(drop=True)"

    # ------------------------------------------------------------------
    # filter_conditions (multi-conditions ET/OU)
    # ------------------------------------------------------------------
    def _apply_filter_conditions(
        self, step: FilterConditionsStep, df: pd.DataFrame
    ) -> pd.DataFrame:
        mask = self._condition_mask(step.conditions[0], df)
        for cond in step.conditions[1:]:
            other = self._condition_mask(cond, df)
            mask = (mask & other) if step.combine == "and" else (mask | other)
        # Un masque NA (comparaison sur dtype nullable) est traité comme
        # Faux par l'indexation pandas — la ligne est exclue, comme v1.
        return df[mask].reset_index(drop=True)

    def _code_filter_conditions(self, step: FilterConditionsStep, var: str) -> str:
        exprs = [self._condition_mask_code(cond, var) for cond in step.conditions]
        if len(exprs) == 1:
            return f"{var} = {var}[{exprs[0]}].reset_index(drop=True)"
        joiner = " & " if step.combine == "and" else " | "
        if len(exprs) == 2:
            combined = joiner.join(f"({e})" for e in exprs)
            return f"{var} = {var}[{combined}].reset_index(drop=True)"
        # 3 conditions ou plus : une ligne par condition, lisible.
        augment = "&=" if step.combine == "and" else "|="
        lines = [f"_mask = ({exprs[0]})"]
        lines += [f"_mask {augment} ({e})" for e in exprs[1:]]
        lines.append(f"{var} = {var}[_mask].reset_index(drop=True)")
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # merge (jointure entre sources)
    # ------------------------------------------------------------------
    #: Types de jointure PyQuery → paramètre ``how`` de pd.merge.
    _HOW_MAP = {"inner": "inner", "left": "left", "right": "right", "full": "outer"}

    def _merge_rename_map(self, step: MergeSourcesStep) -> dict[str, str]:
        """Clés de droite à renommer au nom de gauche (paires hétéronymes)."""
        return {
            right: left
            for left, right in zip(step.left_on, step.right_on)
            if right != left
        }

    def _apply_merge(
        self, step: MergeSourcesStep, df: pd.DataFrame, right: pd.DataFrame
    ) -> pd.DataFrame:
        rename = self._merge_rename_map(step)
        # Renommage préalable : la fusion se fait toujours en ``on=`` →
        # UNE colonne-clé par paire (nom de gauche), coalescée par
        # pandas sur right/full. Refus explicite si le renommage créerait
        # un doublon dans la table de droite.
        for right_key, left_key in rename.items():
            if left_key in right.columns:
                raise ValueError(
                    f"jointure : la source « {step.right_source} » contient déjà "
                    f"une colonne « {left_key} » (en plus de sa clé "
                    f"« {right_key} ») — renommez-la avant la jointure"
                )
        right = right.rename(columns=rename) if rename else right
        keys = list(step.left_on)
        if step.how in self._HOW_MAP:
            return df.merge(
                right, on=keys, how=self._HOW_MAP[step.how],
                suffixes=tuple(step.suffixes),
            )
        # Anti-jointures : clés DÉDUPLIQUÉES du côté opposé (pas de
        # multiplication de lignes), indicator, colonnes d'UN seul côté.
        if step.how == "left_anti":
            probe = right[keys].drop_duplicates()
            merged = df.merge(probe, on=keys, how="left", indicator=True)
        else:  # right_anti
            probe = df[keys].drop_duplicates()
            merged = right.merge(probe, on=keys, how="left", indicator=True)
        merged = merged[merged["_merge"] == "left_only"]
        return merged.drop(columns=["_merge"]).reset_index(drop=True)

    def _code_merge(self, step: MergeSourcesStep, var: str) -> str:
        right_var = source_var(step.right_source)
        rename = self._merge_rename_map(step)
        keys = list(step.left_on)
        lines: list[str] = []
        right_expr = right_var
        if rename:
            lines.append(f"_droite = {right_var}.rename(columns={rename!r})")
            right_expr = "_droite"
        if step.how in self._HOW_MAP:
            lines.append(
                f"{var} = {var}.merge({right_expr}, on={keys!r}, "
                f"how={self._HOW_MAP[step.how]!r}, "
                f"suffixes=({step.suffixes[0]!r}, {step.suffixes[1]!r}))"
            )
        elif step.how == "left_anti":
            lines.append(f"_cles = {right_expr}[{keys!r}].drop_duplicates()")
            lines.append(
                f"{var} = {var}.merge(_cles, on={keys!r}, how='left', indicator=True)"
            )
            lines.append(
                f"{var} = {var}[{var}['_merge'] == 'left_only']"
                f".drop(columns=['_merge']).reset_index(drop=True)"
            )
        else:  # right_anti : lignes de droite sans correspondance à gauche
            lines.append(f"_cles = {var}[{keys!r}].drop_duplicates()")
            lines.append(
                f"{var} = {right_expr}.merge(_cles, on={keys!r}, "
                f"how='left', indicator=True)"
            )
            lines.append(
                f"{var} = {var}[{var}['_merge'] == 'left_only']"
                f".drop(columns=['_merge']).reset_index(drop=True)"
            )
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # append (empilement de sources)
    # ------------------------------------------------------------------
    def _apply_append(
        self, step: AppendSourceStep, df: pd.DataFrame, right: pd.DataFrame
    ) -> pd.DataFrame:
        # Union des colonnes (manquantes → NA), promotion de dtype par
        # pandas (Int64 + float64 → Float64 nullable) — documentée dans
        # la docstring du step. Même pd.concat côté code généré.
        return pd.concat([df, right], ignore_index=True)

    def _code_append(self, step: AppendSourceStep, var: str) -> str:
        right_var = source_var(step.right_source)
        return f"{var} = pd.concat([{var}, {right_var}], ignore_index=True)"

    # ------------------------------------------------------------------
    # conditional_column (si… alors… sinon…)
    # ------------------------------------------------------------------
    def _conditional_forces_string(self, step: ConditionalColumnStep) -> bool:
        """Vrai si au moins une issue CONSTANTE est du texte : la colonne
        résultat est alors forcée en dtype string nullable (discipline
        concat — sinon np.where/np.select produirait de l'object)."""
        constants = [b["value"] for b in step.branches if "value" in b]
        if step.else_value is not None:
            constants.append(step.else_value)
        return any(isinstance(v, str) for v in constants)

    def _apply_conditional_column(
        self, step: ConditionalColumnStep, df: pd.DataFrame
    ) -> pd.DataFrame:
        df = df.copy()
        # fillna(False) : une condition NA est NON vérifiée (requis par
        # np.where/np.select, cohérent avec le filtre).
        masks = [
            self._condition_mask(b["condition"], df).fillna(False)
            for b in step.branches
        ]
        outputs = [
            df[b["column"]] if "column" in b else b["value"] for b in step.branches
        ]
        default = (
            df[step.else_column] if step.else_column is not None else step.else_value
        )
        if len(step.branches) == 1:
            result = np.where(masks[0], outputs[0], default)
        else:
            result = np.select(masks, outputs, default=default)
        df[step.new_column] = result
        if self._conditional_forces_string(step):
            df[step.new_column] = df[step.new_column].astype("string")
        return df

    def _code_conditional_column(self, step: ConditionalColumnStep, var: str) -> str:
        def output_code(branch: dict) -> str:
            if "column" in branch:
                return f"{var}[{branch['column']!r}]"
            return repr(branch["value"])

        target = f"{var}[{step.new_column!r}]"
        masks = [
            f"({self._condition_mask_code(b['condition'], var)}).fillna(False)"
            for b in step.branches
        ]
        default = (
            f"{var}[{step.else_column!r}]"
            if step.else_column is not None
            else repr(step.else_value)
        )
        if len(step.branches) == 1:
            lines = [
                f"{target} = np.where({masks[0]}, "
                f"{output_code(step.branches[0])}, {default})"
            ]
        else:
            lines = ["_conditions = ["]
            lines += [f"    {mask}," for mask in masks]
            lines.append("]")
            lines.append("_valeurs = [")
            lines += [f"    {output_code(b)}," for b in step.branches]
            lines.append("]")
            lines.append(
                f"{target} = np.select(_conditions, _valeurs, default={default})"
            )
        if self._conditional_forces_string(step):
            lines.append(
                f"{target} = {target}.astype('string')"
                "  # issue(s) texte → dtype string nullable"
            )
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # replace_values
    # ------------------------------------------------------------------
    def _apply_replace_values(self, step: ReplaceValuesStep, df: pd.DataFrame) -> pd.DataFrame:
        df = df.copy()
        df[step.column] = df[step.column].replace(step.old_value, step.new_value)
        return df

    def _code_replace_values(self, step: ReplaceValuesStep, var: str) -> str:
        col = f"{var}[{step.column!r}]"
        return f"{col} = {col}.replace({step.old_value!r}, {step.new_value!r})"

    # ------------------------------------------------------------------
    # handle_nulls
    # ------------------------------------------------------------------
    def _apply_handle_nulls(self, step: HandleNullsStep, df: pd.DataFrame) -> pd.DataFrame:
        if step.mode == "drop_rows":
            if step.columns:
                return df.dropna(subset=step.columns).reset_index(drop=True)
            return df.dropna().reset_index(drop=True)
        df = df.copy()
        for col in step.columns:
            if step.mode == "fill_value":
                df[col] = df[col].fillna(step.value)
            elif step.mode == "fill_mean":
                df[col] = df[col].fillna(df[col].mean())
            elif step.mode == "fill_median":
                df[col] = df[col].fillna(df[col].median())
            elif step.mode == "ffill":
                df[col] = df[col].ffill()
            else:  # bfill
                df[col] = df[col].bfill()
        return df

    def _code_handle_nulls(self, step: HandleNullsStep, var: str) -> str:
        if step.mode == "drop_rows":
            subset = f"subset={step.columns!r}" if step.columns else ""
            return f"{var} = {var}.dropna({subset}).reset_index(drop=True)"
        # Une ligne par colonne : plus lisible qu'une affectation par bloc.
        lines = []
        for col in step.columns:
            c = f"{var}[{col!r}]"
            if step.mode == "fill_value":
                lines.append(f"{c} = {c}.fillna({step.value!r})")
            elif step.mode == "fill_mean":
                lines.append(f"{c} = {c}.fillna({c}.mean())")
            elif step.mode == "fill_median":
                lines.append(f"{c} = {c}.fillna({c}.median())")
            elif step.mode == "ffill":
                lines.append(f"{c} = {c}.ffill()")
            else:  # bfill
                lines.append(f"{c} = {c}.bfill()")
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # add_column
    # ------------------------------------------------------------------
    def _apply_add_column(self, step: AddColumnStep, df: pd.DataFrame) -> pd.DataFrame:
        df = df.copy()
        if step.op == "concat":
            # astype('string') et non astype(str) : les NA restent NA au
            # lieu de devenir la chaîne "nan" (et même sémantique en
            # pandas 2 comme en pandas 3).
            left = df[step.left].astype("string")
            if step.right_column is not None:
                df[step.new_column] = left + df[step.right_column].astype("string")
            else:
                df[step.new_column] = left + str(step.right_value)
            return df
        right = (
            df[step.right_column]
            if step.right_column is not None
            else step.right_value
        )
        left = df[step.left]
        if step.op == "+":
            df[step.new_column] = left + right
        elif step.op == "-":
            df[step.new_column] = left - right
        elif step.op == "*":
            df[step.new_column] = left * right
        elif step.op == "/":
            df[step.new_column] = left / right
        elif step.op == "//":
            df[step.new_column] = left // right
        elif step.op == "%":
            df[step.new_column] = left % right
        else:  # **
            df[step.new_column] = left ** right
        return df

    def _code_add_column(self, step: AddColumnStep, var: str) -> str:
        target = f"{var}[{step.new_column!r}]"
        if step.op == "concat":
            left = f"{var}[{step.left!r}].astype('string')"
            if step.right_column is not None:
                right = f"{var}[{step.right_column!r}].astype('string')"
            else:
                right = repr(str(step.right_value))
            return (
                f"{target} = {left} + {right}"
                "  # conversion explicite en texte ; les NA restent NA"
            )
        left = f"{var}[{step.left!r}]"
        right = (
            f"{var}[{step.right_column!r}]"
            if step.right_column is not None
            else repr(step.right_value)
        )
        return f"{target} = {left} {step.op} {right}"

    # ------------------------------------------------------------------
    # split_column
    # ------------------------------------------------------------------
    def _apply_split_column(self, step: SplitColumnStep, df: pd.DataFrame) -> pd.DataFrame:
        df = df.copy()
        for name in step.output_names():
            if name in df.columns:
                raise ValueError(f"la colonne {name!r} existe déjà")
        s = df[step.column].astype("string")
        if step.mode == "delimiter":
            # n=parts-1 : le surplus reste NON découpé dans la dernière
            # colonne ; reindex garantit EXACTEMENT `parts` colonnes
            # (NA si des lignes ont moins de parties).
            parts = s.str.split(step.delimiter, n=step.parts - 1, expand=True)
            parts = parts.reindex(columns=range(step.parts))
            for i, name in enumerate(step.output_names()):
                df[name] = parts[i].astype("string")
        else:
            df[f"{step.column}_1"] = s.str[: step.position]
            df[f"{step.column}_2"] = s.str[step.position:]
        return df.drop(columns=[step.column])

    def _code_split_column(self, step: SplitColumnStep, var: str) -> str:
        col = step.column
        if step.mode == "delimiter":
            lines = [
                f"_parts = {var}[{col!r}].astype('string')"
                f".str.split({step.delimiter!r}, n={step.parts - 1}, expand=True)"
                f".reindex(columns=range({step.parts}))"
            ]
            lines += [
                f"{var}[{name!r}] = _parts[{i}].astype('string')"
                for i, name in enumerate(step.output_names())
            ]
            lines.append(f"{var} = {var}.drop(columns=[{col!r}])")
            return "\n".join(lines)
        src = f"{var}[{col!r}].astype('string')"
        return "\n".join([
            f"{var}[{col + '_1'!r}] = {src}.str[:{step.position}]",
            f"{var}[{col + '_2'!r}] = {src}.str[{step.position}:]",
            f"{var} = {var}.drop(columns=[{col!r}])",
        ])

    # ------------------------------------------------------------------
    # merge_columns
    # ------------------------------------------------------------------
    def _apply_merge_columns(self, step: MergeColumnsStep, df: pd.DataFrame) -> pd.DataFrame:
        df = df.copy()
        if step.new_column in df.columns:
            raise ValueError(f"la colonne {step.new_column!r} existe déjà")
        merged = df[step.columns[0]].astype("string")
        for col in step.columns[1:]:
            merged = merged + step.separator + df[col].astype("string")
        df[step.new_column] = merged
        if not step.keep_originals:
            df = df.drop(columns=step.columns)
        return df

    def _code_merge_columns(self, step: MergeColumnsStep, var: str) -> str:
        sep = f" + {step.separator!r} + " if step.separator else " + "
        expr = sep.join(f"{var}[{c!r}].astype('string')" for c in step.columns)
        lines = [f"{var}[{step.new_column!r}] = {expr}  # les NA restent NA"]
        if not step.keep_originals:
            lines.append(f"{var} = {var}.drop(columns={step.columns!r})")
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # extract_text
    # ------------------------------------------------------------------
    def _extract_expr(self, step: ExtractTextStep, var: str) -> str:
        src = f"{var}[{step.column!r}].astype('string')"
        if step.mode == "length":
            return f"{src}.str.len()"
        if step.mode == "first":
            return f"{src}.str[:{step.n}]"
        if step.mode == "last":
            return f"{src}.str[-{step.n}:]"
        if step.mode == "before":
            return f"{src}.str.partition({step.delimiter!r})[0]"
        return f"{src}.str.partition({step.delimiter!r})[2]"  # after

    def _apply_extract_text(self, step: ExtractTextStep, df: pd.DataFrame) -> pd.DataFrame:
        df = df.copy()
        if step.target != step.column and step.target in df.columns:
            raise ValueError(f"la colonne {step.target!r} existe déjà")
        s = df[step.column].astype("string")
        if step.mode == "length":
            df[step.target] = s.str.len()
        elif step.mode == "first":
            df[step.target] = s.str[: step.n]
        elif step.mode == "last":
            df[step.target] = s.str[-step.n:]
        elif step.mode == "before":
            df[step.target] = s.str.partition(step.delimiter)[0]
        else:  # after
            df[step.target] = s.str.partition(step.delimiter)[2]
        return df

    def _code_extract_text(self, step: ExtractTextStep, var: str) -> str:
        return f"{var}[{step.target!r}] = {self._extract_expr(step, var)}"

    # ------------------------------------------------------------------
    # text_transform
    # ------------------------------------------------------------------
    def _apply_text_transform(self, step: TextTransformStep, df: pd.DataFrame) -> pd.DataFrame:
        df = df.copy()
        s = df[step.column].astype("string")
        if step.mode == "upper":
            df[step.column] = s.str.upper()
        elif step.mode == "lower":
            df[step.column] = s.str.lower()
        elif step.mode == "capitalize":
            df[step.column] = s.str.capitalize()
        elif step.mode == "trim":
            df[step.column] = s.str.strip()
        elif step.mode == "prefix":
            df[step.column] = step.value + s
        else:  # suffix
            df[step.column] = s + step.value
        return df

    def _code_text_transform(self, step: TextTransformStep, var: str) -> str:
        target = f"{var}[{step.column!r}]"
        src = f"{var}[{step.column!r}].astype('string')"
        if step.mode == "prefix":
            return f"{target} = {step.value!r} + {src}"
        if step.mode == "suffix":
            return f"{target} = {src} + {step.value!r}"
        method = {"upper": "upper", "lower": "lower",
                  "capitalize": "capitalize", "trim": "strip"}[step.mode]
        return f"{target} = {src}.str.{method}()"

    # ------------------------------------------------------------------
    # numeric_transform
    # ------------------------------------------------------------------
    def _apply_numeric_transform(self, step: NumericTransformStep, df: pd.DataFrame) -> pd.DataFrame:
        df = df.copy()
        c = df[step.column]
        if step.mode == "round":
            df[step.column] = c.round(step.value)
        elif step.mode == "abs":
            df[step.column] = c.abs()
        elif step.mode == "add":
            df[step.column] = c + step.value
        elif step.mode == "sub":
            df[step.column] = c - step.value
        elif step.mode == "mul":
            df[step.column] = c * step.value
        else:  # div
            df[step.column] = c / step.value
        return df

    def _code_numeric_transform(self, step: NumericTransformStep, var: str) -> str:
        target = f"{var}[{step.column!r}]"
        if step.mode == "round":
            return f"{target} = {target}.round({step.value})"
        if step.mode == "abs":
            return f"{target} = {target}.abs()"
        symbol = NumericTransformStep.OP_SYMBOLS[step.mode]
        return f"{target} = {target} {symbol} {step.value!r}"

    # ------------------------------------------------------------------
    # duplicate_column
    # ------------------------------------------------------------------
    def _apply_duplicate_column(self, step: DuplicateColumnStep, df: pd.DataFrame) -> pd.DataFrame:
        df = df.copy()
        if step.new_column in df.columns:
            raise ValueError(f"la colonne {step.new_column!r} existe déjà")
        df[step.new_column] = df[step.column]
        return df

    def _code_duplicate_column(self, step: DuplicateColumnStep, var: str) -> str:
        return f"{var}[{step.new_column!r}] = {var}[{step.column!r}]"

    # ------------------------------------------------------------------
    # add_index_column
    # ------------------------------------------------------------------
    def _apply_add_index_column(self, step: AddIndexColumnStep, df: pd.DataFrame) -> pd.DataFrame:
        df = df.copy()
        if step.new_column in df.columns:
            raise ValueError(f"la colonne {step.new_column!r} existe déjà")
        df[step.new_column] = range(step.start, len(df) + step.start)
        return df

    def _code_add_index_column(self, step: AddIndexColumnStep, var: str) -> str:
        return (
            f"{var}[{step.new_column!r}] = "
            f"range({step.start}, len({var}) + {step.start})"
        )

    # ------------------------------------------------------------------
    # reorder_columns
    # ------------------------------------------------------------------
    def _apply_reorder_columns(self, step: ReorderColumnsStep, df: pd.DataFrame) -> pd.DataFrame:
        if set(step.order) != set(df.columns) or len(step.order) != len(df.columns):
            raise ValueError(
                "l'ordre demandé ne correspond plus aux colonnes actuelles "
                f"(colonnes présentes : {', '.join(map(str, df.columns))})"
            )
        return df[step.order]

    def _code_reorder_columns(self, step: ReorderColumnsStep, var: str) -> str:
        return f"{var} = {var}[{step.order!r}]"

    # ------------------------------------------------------------------
    # drop_duplicates
    # ------------------------------------------------------------------
    def _apply_drop_duplicates(self, step: DropDuplicatesStep, df: pd.DataFrame) -> pd.DataFrame:
        return df.drop_duplicates(
            subset=step.columns or None, keep=step.keep
        ).reset_index(drop=True)

    def _code_drop_duplicates(self, step: DropDuplicatesStep, var: str) -> str:
        subset = f"subset={step.columns!r}, " if step.columns else ""
        return (
            f"{var} = {var}.drop_duplicates({subset}keep={step.keep!r})"
            ".reset_index(drop=True)"
        )

    # ------------------------------------------------------------------
    # keep_rows
    # ------------------------------------------------------------------
    def _apply_keep_rows(self, step: KeepRowsStep, df: pd.DataFrame) -> pd.DataFrame:
        if step.mode == "keep_first":
            out = df.head(step.n)
        elif step.mode == "keep_last":
            out = df.tail(step.n)
        elif step.mode == "drop_first":
            out = df.iloc[step.n:]
        else:  # drop_last
            out = df.iloc[: -step.n]
        return out.reset_index(drop=True)

    def _code_keep_rows(self, step: KeepRowsStep, var: str) -> str:
        expr = {
            "keep_first": f"{var}.head({step.n})",
            "keep_last": f"{var}.tail({step.n})",
            "drop_first": f"{var}.iloc[{step.n}:]",
            "drop_last": f"{var}.iloc[:-{step.n}]",
        }[step.mode]
        return f"{var} = {expr}.reset_index(drop=True)"
