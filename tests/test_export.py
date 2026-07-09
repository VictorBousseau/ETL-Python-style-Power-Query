# -*- coding: utf-8 -*-
"""Tests de l'export du résultat (backend.write_excel / write_csv)."""

import pandas as pd
from pandas.testing import assert_frame_equal


def test_xlsx_roundtrip(backend, df, tmp_path):
    path = tmp_path / "out.xlsx"
    backend.write_excel(df, str(path))
    back = pd.read_excel(path)
    assert list(back.columns) == list(df.columns)
    assert len(back) == len(df)
    assert back["Montant"].tolist() == df["Montant"].tolist()
    assert back.loc[0, "Produit"] == "A"
    assert back["Quantité"].isna().sum() == 2  # les NA survivent


def test_csv_fr_defaults(backend, df, tmp_path):
    path = tmp_path / "out.csv"
    backend.write_csv(df, str(path))  # défauts : ; virgule décimale, utf-8-sig
    raw = path.read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")  # BOM pour Excel FR
    header = raw.decode("utf-8-sig").splitlines()[0]
    assert header == "Produit;Région;Montant;Montant HT;Quantité"
    assert "10,0" in raw.decode("utf-8-sig")  # virgule décimale
    back = pd.read_csv(path, sep=";", decimal=",", encoding="utf-8-sig")
    assert back["Montant"].tolist() == df["Montant"].tolist()


def test_csv_standard(backend, df, tmp_path):
    path = tmp_path / "out_std.csv"
    backend.write_csv(df, str(path), sep=",", decimal=".")
    back = pd.read_csv(path, encoding="utf-8-sig")
    assert list(back.columns) == list(df.columns)
    assert back["Montant"].tolist() == df["Montant"].tolist()


def test_export_full_pipeline_result(backend, df, tmp_path):
    """L'export porte sur le résultat complet du pipeline, pas l'aperçu."""
    from core import Pipeline
    from core.steps import GroupByStep, LoadExcelStep

    src = tmp_path / "src.xlsx"
    df.to_excel(src, index=False)
    pipe = Pipeline(backend)
    pipe.add_step(LoadExcelStep(path=str(src)))
    pipe.add_step(GroupByStep(by=["Région"], aggregations=[["Montant", "sum"]]))
    result = pipe.run()

    out = tmp_path / "result.xlsx"
    backend.write_excel(result, str(out))
    assert_frame_equal(pd.read_excel(out), result, check_dtype=False)
