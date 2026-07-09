"""Point d'entrée unique des imports Qt.

Tout le code de `ui/` importe Qt depuis ce module, jamais depuis
PySide6 directement. Porter l'application vers PyQt6 se résume donc à
réécrire CE fichier :

    from PyQt6.QtCore import pyqtSignal as Signal
    from PyQt6.QtCore import pyqtSlot as Slot
    ...

Règles pour rester portable :
- n'utiliser que des APIs communes aux deux bindings ;
- toujours utiliser les alias `Signal` / `Slot` (noms PySide) ;
- utiliser les enums scopés Qt6 (ex. ``Qt.ItemDataRole.DisplayRole``).
"""

from PySide6.QtCore import (
    QAbstractTableModel,
    QLibraryInfo,
    QLocale,
    QModelIndex,
    QRect,
    Qt,
    QTimer,
    QTranslator,
    Signal,
    Slot,
)
from PySide6.QtGui import (
    QAction,
    QColor,
    QFont,
    QFontMetrics,
    QKeySequence,
    QPainter,
    QPalette,
)
from PySide6.QtWidgets import (
    QStyle,
    QStyleOptionHeader,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDockWidget,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QTableView,
    QToolBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

__all__ = [
    "QAbstractTableModel",
    "QLibraryInfo",
    "QLocale",
    "QModelIndex",
    "QRect",
    "Qt",
    "QTimer",
    "QTranslator",
    "Signal",
    "Slot",
    "QAction",
    "QColor",
    "QFont",
    "QFontMetrics",
    "QKeySequence",
    "QPainter",
    "QPalette",
    "QStyle",
    "QStyleOptionHeader",
    "QAbstractItemView",
    "QApplication",
    "QCheckBox",
    "QComboBox",
    "QDialog",
    "QDialogButtonBox",
    "QDockWidget",
    "QFileDialog",
    "QFormLayout",
    "QFrame",
    "QGridLayout",
    "QHBoxLayout",
    "QHeaderView",
    "QInputDialog",
    "QLabel",
    "QLineEdit",
    "QListWidget",
    "QListWidgetItem",
    "QMainWindow",
    "QMenu",
    "QMessageBox",
    "QPlainTextEdit",
    "QPushButton",
    "QRadioButton",
    "QScrollArea",
    "QSizePolicy",
    "QSpinBox",
    "QTableView",
    "QToolButton",
    "QToolBar",
    "QVBoxLayout",
    "QWidget",
]
