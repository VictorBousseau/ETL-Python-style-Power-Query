# -*- coding: utf-8 -*-
"""Tests de l'édition d'étape : chaque dialogue s'initialise depuis une
Step existante (`step=`) et la restitue à l'identique sans modification
de l'utilisateur (roundtrip dialogue)."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from core.steps import (
    AddColumnStep,
    ChangeTypeStep,
    DropColumnsStep,
    FilterRowsStep,
    GroupByStep,
    HandleNullsStep,
    RenameColumnStep,
    ReplaceValuesStep,
    SortRowsStep,
)
from ui.qt import QApplication
from ui.step_dialogs import (
    AddColumnDialog,
    ChangeTypeDialog,
    DropColumnsDialog,
    FilterRowsDialog,
    GroupByDialog,
    HandleNullsDialog,
    RenameColumnDialog,
    ReplaceValuesDialog,
    SortRowsDialog,
)

COLUMNS = ["Produit", "Région", "Quantité", "Montant"]
DTYPES = ["str", "str", "Int64", "float64"]


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def _roundtrip(dialog) -> dict:
    """Valide le dialogue tel quel et retourne l'étape reconstruite."""
    # Les dialogues « validants » posent _step dans _validate_and_accept.
    if hasattr(dialog, "_validate_and_accept"):
        dialog._validate_and_accept()
    return dialog.make_step().to_dict()


def test_change_type_prefill_preserves_nullable(qapp):
    step = ChangeTypeStep(column="Quantité", dtype="int", nullable=False)
    dlg = ChangeTypeDialog(COLUMNS, step=step)
    assert dlg._column.currentText() == "Quantité"
    assert dlg._dtype.currentText() == "int"
    assert _roundtrip(dlg) == step.to_dict()  # nullable=False préservé


def test_group_by_prefill(qapp):
    step = GroupByStep(
        by=["Produit", "Région"],
        aggregations=[["Montant", "sum"], ["Quantité", "mean"]],
    )
    dlg = GroupByDialog(COLUMNS, step=step)
    assert dlg.checked_by() == ["Produit", "Région"]
    assert _roundtrip(dlg) == step.to_dict()


def test_filter_prefill(qapp):
    step = FilterRowsStep(column="Montant", op=">=", value=100.5)
    dlg = FilterRowsDialog(COLUMNS, DTYPES, step=step)
    assert dlg._op.currentData() == ">="
    assert dlg._value.text() == "100.5"
    assert _roundtrip(dlg) == step.to_dict()


def test_filter_prefill_no_value_op(qapp):
    step = FilterRowsStep(column="Quantité", op="isna")
    dlg = FilterRowsDialog(COLUMNS, DTYPES, step=step)
    assert not dlg._value.isEnabled()
    assert _roundtrip(dlg) == step.to_dict()


def test_sort_prefill(qapp):
    step = SortRowsStep(by=["Montant", "Produit"], ascending=[False, True])
    dlg = SortRowsDialog(COLUMNS, step=step)
    assert _roundtrip(dlg) == step.to_dict()


def test_drop_prefill(qapp):
    step = DropColumnsStep(columns=["Quantité", "Montant"])
    dlg = DropColumnsDialog(COLUMNS, step=step)
    assert _roundtrip(dlg) == step.to_dict()


def test_rename_prefill(qapp):
    step = RenameColumnStep(old="Montant", new="CA")
    dlg = RenameColumnDialog(COLUMNS, step=step)
    assert _roundtrip(dlg) == step.to_dict()


def test_replace_prefill(qapp):
    step = ReplaceValuesStep(column="Région", old_value="Nord", new_value="N")
    dlg = ReplaceValuesDialog(COLUMNS, DTYPES, step=step)
    assert _roundtrip(dlg) == step.to_dict()


def test_nulls_prefill(qapp):
    step = HandleNullsStep(mode="fill_value", columns=["Quantité"], value=0)
    dlg = HandleNullsDialog(COLUMNS, DTYPES, step=step)
    assert dlg._mode.currentData() == "fill_value"
    assert _roundtrip(dlg) == step.to_dict()


def test_add_column_prefill_constant(qapp):
    step = AddColumnStep(new_column="Double", left="Montant", op="*", right_value=2)
    dlg = AddColumnDialog(COLUMNS, DTYPES, step=step)
    assert dlg._right_is_constant.isChecked()
    assert _roundtrip(dlg) == step.to_dict()


def test_add_column_prefill_concat_column(qapp):
    step = AddColumnStep(new_column="Clé", left="Produit", op="concat",
                         right_column="Région")
    dlg = AddColumnDialog(COLUMNS, DTYPES, step=step)
    assert dlg._right_is_column.isChecked()
    assert _roundtrip(dlg) == step.to_dict()


def test_dialog_by_kind_covers_all_transforms(qapp):
    """Toute étape éditable a son dialogue dans la table de la fenêtre.

    (DIALOG_BY_KIND peut contenir des clés en plus qui ne sont pas des
    kinds — ex. « fill_direction », entrée de menu pure.)
    """
    from core.step import STEP_REGISTRY
    from ui.main_window import DIALOG_BY_KIND
    from ui.step_dialogs import HandleNullsDialog

    # Les étapes SOURCES s'éditent via l'import / la re-sélection de
    # fichier, pas depuis le panneau (comme load_excel depuis la v1).
    sources = {"load_excel", "load_csv", "load_parquet"}
    editable = set(STEP_REGISTRY) - sources
    assert editable <= set(DIALOG_BY_KIND)
    # L'édition d'un handle_nulls (y compris créé via « Remplir vers le
    # bas/haut ») rouvre bien le dialogue général, pas FillDirectionDialog.
    assert DIALOG_BY_KIND["handle_nulls"][0] is HandleNullsDialog


# ---------------------------------------------------------------------------
# Dialogues du lot 2
# ---------------------------------------------------------------------------
def test_split_prefill_both_modes(qapp):
    from core.steps import SplitColumnStep
    from ui.step_dialogs import SplitColumnDialog

    step = SplitColumnStep(column="Produit", mode="delimiter", delimiter="|", parts=4)
    dlg = SplitColumnDialog(COLUMNS, step=step)
    assert _roundtrip(dlg) == step.to_dict()

    step = SplitColumnStep(column="Région", mode="position", position=3)
    dlg = SplitColumnDialog(COLUMNS, step=step)
    assert not dlg._delimiter.isEnabled()
    assert _roundtrip(dlg) == step.to_dict()


def test_merge_prefill(qapp):
    from core.steps import MergeColumnsStep
    from ui.step_dialogs import MergeColumnsDialog

    step = MergeColumnsStep(columns=["Produit", "Région"], new_column="Clé",
                            separator="|", keep_originals=True)
    dlg = MergeColumnsDialog(COLUMNS, step=step)
    assert dlg._columns_list() == ["Produit", "Région"]
    assert _roundtrip(dlg) == step.to_dict()


def test_extract_prefill(qapp):
    from core.steps import ExtractTextStep
    from ui.step_dialogs import ExtractTextDialog

    step = ExtractTextStep(column="Produit", mode="after", delimiter="-",
                           new_column="Suite")
    dlg = ExtractTextDialog(COLUMNS, step=step)
    assert _roundtrip(dlg) == step.to_dict()

    step = ExtractTextStep(column="Produit", mode="first", n=3)  # remplace
    dlg = ExtractTextDialog(COLUMNS, step=step)
    assert _roundtrip(dlg) == step.to_dict()


def test_text_transform_prefill_and_initial_mode(qapp):
    from core.steps import TextTransformStep
    from ui.step_dialogs import TextTransformDialog

    step = TextTransformStep(column="Région", mode="suffix", value=" (zone)")
    dlg = TextTransformDialog(COLUMNS, step=step)
    assert _roundtrip(dlg) == step.to_dict()

    dlg = TextTransformDialog(COLUMNS, initial_mode="trim")  # entrée de menu
    assert dlg._mode.currentData() == "trim"


def test_numeric_transform_prefill(qapp):
    from core.steps import NumericTransformStep
    from ui.step_dialogs import NumericTransformDialog

    for step in (
        NumericTransformStep(column="Montant", mode="round", value=2),
        NumericTransformStep(column="Montant", mode="abs"),
        NumericTransformStep(column="Montant", mode="div", value=1.5),
    ):
        dlg = NumericTransformDialog(COLUMNS, step=step)
        assert _roundtrip(dlg) == step.to_dict()


def test_duplicate_index_reorder_prefill(qapp):
    from core.steps import (
        AddIndexColumnStep,
        DuplicateColumnStep,
        ReorderColumnsStep,
    )
    from ui.step_dialogs import (
        AddIndexColumnDialog,
        DuplicateColumnDialog,
        ReorderColumnsDialog,
    )

    step = DuplicateColumnStep(column="Montant", new_column="Copie")
    assert _roundtrip(DuplicateColumnDialog(COLUMNS, step=step)) == step.to_dict()

    step = AddIndexColumnStep(new_column="Idx", start=0)
    assert _roundtrip(AddIndexColumnDialog(COLUMNS, step=step)) == step.to_dict()

    step = ReorderColumnsStep(order=["Montant", "Produit", "Région", "Quantité"])
    assert _roundtrip(ReorderColumnsDialog(COLUMNS, step=step)) == step.to_dict()


# ---------------------------------------------------------------------------
# Dialogues du lot 3 (brique condition partagée)
# ---------------------------------------------------------------------------
def test_filter_conditions_prefill(qapp):
    from core.condition import Condition
    from core.steps import FilterConditionsStep
    from ui.step_dialogs import FilterConditionsDialog

    step = FilterConditionsStep(
        conditions=[
            Condition("Montant", ">=", 100.5),
            Condition("Région", "isin", ["Nord", "Sud"]),
            Condition("Produit", "notna"),
        ],
        combine="or",
    )
    dlg = FilterConditionsDialog(COLUMNS, DTYPES, step=step)
    assert dlg._any.isChecked()
    assert len(dlg._rows) == 3
    assert _roundtrip(dlg) == step.to_dict()


def test_filter_conditions_edits_legacy_filter_rows(qapp):
    """Éditer un filtre v1 : le dialogue s'ouvre pré-rempli d'UNE
    condition et produit un filter_conditions équivalent."""
    from core.steps import FilterConditionsStep, FilterRowsStep
    from ui.step_dialogs import FilterConditionsDialog

    legacy = FilterRowsStep(column="Montant", op=">", value=100.0)
    dlg = FilterConditionsDialog(COLUMNS, DTYPES, step=legacy)
    result = _roundtrip(dlg)
    assert result == FilterConditionsStep(
        conditions=[{"column": "Montant", "op": ">", "value": 100.0}],
        combine="and",
    ).to_dict()


def test_filter_rows_kind_maps_to_filter_conditions_dialog(qapp):
    from ui.main_window import DIALOG_BY_KIND
    from ui.step_dialogs import FilterConditionsDialog

    assert DIALOG_BY_KIND["filter_rows"][0] is FilterConditionsDialog
    assert DIALOG_BY_KIND["filter_conditions"][0] is FilterConditionsDialog


def test_conditional_column_prefill(qapp):
    from core.condition import Condition
    from core.steps import ConditionalColumnStep
    from ui.step_dialogs import ConditionalColumnDialog

    step = ConditionalColumnStep(
        new_column="Catégorie",
        branches=[
            {"condition": Condition("Montant", ">=", 40.0), "value": "haut"},
            {"condition": Condition("Quantité", "isna"), "column": "Produit"},
            {"condition": Condition("Montant", ">", 1.5), "value": 2},
        ],
        else_value="bas",
    )
    dlg = ConditionalColumnDialog(COLUMNS, DTYPES, step=step)
    assert len(dlg._branches) == 3
    assert _roundtrip(dlg) == step.to_dict()

    step = ConditionalColumnStep(
        new_column="Retenu",
        branches=[{"condition": Condition("Produit", "isna"), "value": 0}],
        else_column="Montant",
    )
    dlg = ConditionalColumnDialog(COLUMNS, DTYPES, step=step)
    assert _roundtrip(dlg) == step.to_dict()


# ---------------------------------------------------------------------------
# Dialogue du lot 4 (jointure — dialogue de projet)
# ---------------------------------------------------------------------------
def test_merge_dialog_prefill_and_roundtrip(qapp):
    from core.steps import MergeSourcesStep
    from ui.step_dialogs import MergeSourcesDialog

    candidates = {"clients": ["ID", "Ville"], "tarifs": ["Code", "Prix"]}
    step = MergeSourcesStep(
        right_source="clients", how="left_anti",
        left_on=["Produit", "Région"], right_on=["ID", "Ville"],
        suffixes=["_commandes", "_clients"],
    )
    dlg = MergeSourcesDialog(COLUMNS, candidates, left_name="commandes", step=step)
    assert dlg._right.currentText() == "clients"
    assert dlg._how.currentData() == "left_anti"
    assert len(dlg._rows) == 2
    assert _roundtrip(dlg) == step.to_dict()  # suffixes préservés


def test_merge_dialog_prefills_homonym_keys(qapp):
    from ui.step_dialogs import MergeSourcesDialog

    candidates = {"autre": ["Montant", "Région", "Extra"]}
    dlg = MergeSourcesDialog(COLUMNS, candidates, left_name="main")
    pairs = [(r._left_combo.currentText(), r._right_combo.currentText())
             for r in dlg._rows]
    assert pairs == [("Région", "Région"), ("Montant", "Montant")]
    step_dict = _roundtrip(dlg)
    assert step_dict["params"]["suffixes"] == ["_main", "_autre"]


def test_row_ops_prefill(qapp):
    from core.steps import DropDuplicatesStep, HandleNullsStep, KeepRowsStep
    from ui.step_dialogs import (
        DropDuplicatesDialog,
        FillDirectionDialog,
        KeepRowsDialog,
    )

    step = DropDuplicatesStep(columns=["Produit"], keep="last")
    assert _roundtrip(DropDuplicatesDialog(COLUMNS, step=step)) == step.to_dict()

    step = KeepRowsStep(mode="drop_last", n=7)
    assert _roundtrip(KeepRowsDialog(COLUMNS, step=step)) == step.to_dict()

    # FillDirection construit un HandleNullsStep ffill/bfill.
    step = HandleNullsStep(mode="bfill", columns=["Quantité"])
    dlg = FillDirectionDialog(COLUMNS, step=step)
    assert dlg._up.isChecked()
    assert _roundtrip(dlg) == step.to_dict()
