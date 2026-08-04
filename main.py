"""Point d'entrée de PyQuery : `python main.py`.

Mode diagnostic (vérification du packaging PyInstaller) :
    PyQuery.exe --selftest entree.xlsx rapport.txt
charge le fichier Excel, écrit un rapport texte + une capture PNG à
côté, puis quitte (code 0 si tout va bien). Aucune interaction requise.
"""

import sys
import traceback
from pathlib import Path

from ui.fonts import load_application_font
from ui.main_window import MainWindow
from ui.qt import QApplication, QFontDatabase, QLibraryInfo, QLocale, QTranslator
from ui.theme import DEFAULT_THEME, apply_theme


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


def _silence_modals() -> None:
    """Neutralise les boîtes de dialogue modales pour le mode diagnostic.

    Le ``--selftest`` tourne SANS utilisateur : un ``QMessageBox`` (ex.
    fichier d'entrée introuvable) bloquerait le process indéfiniment au
    lieu de reporter l'échec. On les remplace par des no-op → l'autotest
    écrit ``status=FAIL`` et rend la main."""
    from ui.qt import QMessageBox

    for name in ("warning", "information", "critical", "question", "about"):
        setattr(QMessageBox, name, staticmethod(lambda *a, **k: None))


def _selftest(xlsx_path: str, report_path: str) -> int:
    """Autotest sans interaction : import Excel réel + rapport + capture."""
    report = Path(report_path)
    try:
        app = QApplication(sys.argv)
        _silence_modals()  # le diagnostic ne doit jamais se figer sur un modal
        if not Path(xlsx_path).exists():
            report.write_text(
                f"status=FAIL\nfichier d'entrée introuvable : {xlsx_path}",
                encoding="utf-8",
            )
            return 1
        # Police AVANT la fenêtre (les deux chemins) ; font_ok prouve que
        # la famille « Inter » est bien chargée depuis l'asset bundlé.
        font_ok = load_application_font(app)
        translator_ok = _install_translator(app)
        apply_theme(app, DEFAULT_THEME)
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
                    f"font_loaded={font_ok}",
                    f"font_family={app.font().family()}",
                    f"inter_registered={'Inter' in QFontDatabase.families()}",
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
    app.setOrganizationName("PyQuery")  # pour QSettings (thème mémorisé)
    load_application_font(app)
    _install_translator(app)
    # Thème mémorisé entre sessions (QSettings) ; défaut : clair.
    from ui.qt import QSettings
    saved = QSettings().value("theme", DEFAULT_THEME)
    apply_theme(app, saved if isinstance(saved, str) else DEFAULT_THEME)
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
