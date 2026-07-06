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

import pandas as pd

from ..backend import Backend, TablePreview
from ..step import Step
from ..steps import (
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
        self._register_builtin()

    # ------------------------------------------------------------------
    # Interface Backend
    # ------------------------------------------------------------------
    def apply_step(self, step: Step, data: Any) -> Any:
        applier = self._appliers.get(step.kind)
        if applier is None:
            raise NotImplementedError(
                f"étape {step.kind!r} non supportée par le backend {self.name}"
            )
        return applier(step, data)

    def code_for(self, step: Step, var: str = "df") -> str:
        return self._coders[step.kind](step, var)

    def imports(self) -> list[str]:
        return ["import pandas as pd"]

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

    def sheet_names(self, path: str) -> list[str]:
        with pd.ExcelFile(path) as file:
            return [str(name) for name in file.sheet_names]

    # ------------------------------------------------------------------
    # Enregistrement des étapes
    # ------------------------------------------------------------------
    def register(self, kind: str, applier: Applier, coder: Coder) -> None:
        """Branche un type d'étape sur ce backend."""
        self._appliers[kind] = applier
        self._coders[kind] = coder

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

    # ------------------------------------------------------------------
    # load_excel
    # ------------------------------------------------------------------
    def _apply_load_excel(self, step: LoadExcelStep, data: Any) -> pd.DataFrame:
        return pd.read_excel(step.path, sheet_name=step.sheet)

    def _code_load_excel(self, step: LoadExcelStep, var: str) -> str:
        return f"{var} = pd.read_excel({step.path!r}, sheet_name={step.sheet!r})"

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
    # filter_rows
    # ------------------------------------------------------------------
    def _filter_mask_code(self, step: FilterRowsStep, var: str) -> str:
        """Expression source du masque booléen du filtre.

        Volontairement écrite en miroir de `_apply_filter_rows` (jamais
        d'exec côté applier) ; l'équivalence des deux est garantie par
        les tests `assert_frame_equal`.
        """
        col = f"{var}[{step.column!r}]"
        if step.op in ("==", "!=", ">", ">=", "<", "<="):
            return f"{col} {step.op} {step.value!r}"
        if step.op == "contains":
            return f"{col}.str.contains({step.value!r}, regex=False, na=False)"
        if step.op == "not_contains":
            return f"~{col}.str.contains({step.value!r}, regex=False, na=False)"
        if step.op == "startswith":
            return f"{col}.str.startswith({step.value!r}, na=False)"
        if step.op == "endswith":
            return f"{col}.str.endswith({step.value!r}, na=False)"
        if step.op == "isna":
            return f"{col}.isna()"
        return f"{col}.notna()"

    def _apply_filter_rows(self, step: FilterRowsStep, df: pd.DataFrame) -> pd.DataFrame:
        s = df[step.column]
        if step.op == "==":
            mask = s == step.value
        elif step.op == "!=":
            mask = s != step.value
        elif step.op == ">":
            mask = s > step.value
        elif step.op == ">=":
            mask = s >= step.value
        elif step.op == "<":
            mask = s < step.value
        elif step.op == "<=":
            mask = s <= step.value
        elif step.op == "contains":
            mask = s.str.contains(step.value, regex=False, na=False)
        elif step.op == "not_contains":
            mask = ~s.str.contains(step.value, regex=False, na=False)
        elif step.op == "startswith":
            mask = s.str.startswith(step.value, na=False)
        elif step.op == "endswith":
            mask = s.str.endswith(step.value, na=False)
        elif step.op == "isna":
            mask = s.isna()
        else:  # notna
            mask = s.notna()
        return df[mask].reset_index(drop=True)

    def _code_filter_rows(self, step: FilterRowsStep, var: str) -> str:
        return f"{var} = {var}[{self._filter_mask_code(step, var)}].reset_index(drop=True)"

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
