"""Panneau « Code pandas généré » : affichage, copie, export .py."""

from __future__ import annotations

from pathlib import Path

from .qt import (
    QApplication,
    QDialog,
    QFileDialog,
    QFont,
    QHBoxLayout,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QTimer,
    QVBoxLayout,
)


class CodeDialog(QDialog):
    """Affiche le code généré par le pipeline, prêt à copier-coller.

    Le mode principal est le bouton « Copier » (presse-papier) ;
    l'export ``.py`` est un bonus. Le dialogue ne génère rien lui-même :
    il reçoit le code déjà produit par ``Pipeline.generate_code()``.
    """

    def __init__(self, code: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Code pandas généré")
        self.resize(780, 520)
        self._code = code

        layout = QVBoxLayout(self)

        self._view = QPlainTextEdit()
        self._view.setPlainText(code)
        self._view.setReadOnly(True)
        font = QFont("Consolas")
        font.setStyleHint(QFont.StyleHint.Monospace)
        font.setPointSize(10)
        self._view.setFont(font)
        self._view.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        layout.addWidget(self._view)

        buttons = QHBoxLayout()
        self._copy_button = QPushButton("⎘ Copier")
        self._copy_button.setDefault(True)
        self._copy_button.clicked.connect(self._copy)
        export_button = QPushButton("Exporter en .py…")
        export_button.clicked.connect(self._export)
        # QPushButton plutôt que QDialogButtonBox.Close : les libellés
        # standard de Qt s'affichent en anglais sans QTranslator chargé.
        close_button = QPushButton("Fermer")
        close_button.clicked.connect(self.reject)
        buttons.addWidget(self._copy_button)
        buttons.addWidget(export_button)
        buttons.addStretch()
        buttons.addWidget(close_button)
        layout.addLayout(buttons)

    # ------------------------------------------------------------------
    def _copy(self) -> None:
        QApplication.clipboard().setText(self._code)
        self._copy_button.setText("✓ Copié !")
        QTimer.singleShot(1500, lambda: self._copy_button.setText("⎘ Copier"))

    def _export(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "Exporter le script", "pipeline.py", "Script Python (*.py)"
        )
        if not path:
            return
        try:
            Path(path).write_text(self._code, encoding="utf-8")
        except OSError as exc:
            QMessageBox.critical(self, "Export impossible", str(exc))
