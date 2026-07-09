"""Point d'entrée de PyQuery : `python main.py`.

Mode diagnostic (vérification du packaging PyInstaller) :
    PyQuery.exe --selftest entree.xlsx rapport.txt
charge le fichier Excel, écrit un rapport texte + une capture PNG à
côté, puis quitte (code 0 si tout va bien). Aucune interaction requise.
"""

import sys
import traceback
from pathlib import Path

from ui.main_window import MainWindow
from ui.qt import QApplication, QLibraryInfo, QLocale, QTranslator
from ui.theme import apply_theme


def _install_translator(app: QApplication) -> bool:
    """Boutons standard Qt (Ok, Annuler…) dans la langue du système.

    Retourne False si le fichier qtbase n'a pas été trouvé — dans l'exe
    PyInstaller, cela signale que les traductions n'ont pas été bundlées
    (voir `datas` dans pyquery.spec).
    """
    translator = QTranslator(app)
    loaded = translator.load(
        QLocale.system(),
        "qtbase",
        "_",
        QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath),
    )
    if loaded:
        app.installTranslator(translator)
    return loaded


def _check_parquet() -> bool:
    """Aller-retour Parquet en mémoire : vrai si pyarrow est disponible."""
    try:
        import io

        import pandas as pd

        buffer = io.BytesIO()
        pd.DataFrame({"x": [1, 2]}).to_parquet(buffer)
        buffer.seek(0)
        return len(pd.read_parquet(buffer)) == 2
    except Exception:
        return False


def _selftest(xlsx_path: str, report_path: str) -> int:
    """Autotest sans interaction : import Excel réel + rapport + capture."""
    report = Path(report_path)
    try:
        app = QApplication(sys.argv)
        translator_ok = _install_translator(app)
        apply_theme(app)
        window = MainWindow()
        window.show()
        window.load_file(xlsx_path)
        app.processEvents()
        preview = window.model.preview
        window.grab().save(str(report.with_suffix(".png")))
        # Preuve que le moteur Parquet (pyarrow) est bien embarqué dans
        # l'exe : un aller-retour read/write en mémoire. Échoue si
        # pyarrow n'a pas été bundlé (voir collect_all dans pyquery.spec).
        parquet_ok = _check_parquet()
        report.write_text(
            "\n".join(
                [
                    "status=OK",
                    f"translator={translator_ok}",
                    f"parquet={parquet_ok}",
                    f"total_rows={preview.total_rows}",
                    f"columns={preview.columns}",
                    f"steps={[s.label() for s in window.pipeline.steps]}",
                    f"code_chars={len(window.project.generate_code())}",
                ]
            ),
            encoding="utf-8",
        )
        return 0
    except Exception:
        report.write_text("status=FAIL\n" + traceback.format_exc(), encoding="utf-8")
        return 1


def main() -> int:
    if len(sys.argv) >= 4 and sys.argv[1] == "--selftest":
        return _selftest(sys.argv[2], sys.argv[3])
    app = QApplication(sys.argv)
    app.setApplicationName("PyQuery")
    _install_translator(app)
    apply_theme(app)
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
