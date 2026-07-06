"""En-tête de grille à deux niveaux : nom de colonne dominant, dtype discret.

Seule entorse au « tout QSS » de la passe visuelle : une feuille de
style ne peut pas différencier deux lignes DANS une même cellule
d'en-tête (``QHeaderView::section`` s'applique à la section entière).
On repeint donc les deux lignes à la main : le fond reste dessiné par
le style natif (``CE_Header`` sans texte), le nom garde la police par
défaut, le dtype passe en plus petit et gris.
"""

from __future__ import annotations

from .qt import (
    QColor,
    QFontMetrics,
    QHeaderView,
    QPalette,
    QRect,
    QStyle,
    QStyleOptionHeader,
    Qt,
)

#: Gris du dtype — volontairement neutre, lisible sur le fond natif clair.
_DTYPE_COLOR = QColor(115, 115, 115)


class TwoLineHeaderView(QHeaderView):
    """En-tête horizontal « nom / dtype » pour la grille d'aperçu.

    S'appuie sur les méthodes ``column_name`` / ``column_dtype`` du
    ``PreviewTableModel`` ; retombe sur le rendu standard si le modèle
    ne les fournit pas (ou est vide).
    """

    def __init__(self, parent=None):
        super().__init__(Qt.Orientation.Horizontal, parent)
        self.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.setDefaultSectionSize(120)
        # resizeColumnsToContents : mesurer un échantillon de lignes
        # suffit et reste fluide sur l'aperçu de 1000 lignes.
        self.setResizeContentsPrecision(200)

    def paintSection(self, painter, rect, logicalIndex) -> None:
        model = self.model()
        if getattr(model, "preview", None) is None:
            super().paintSection(painter, rect, logicalIndex)
            return
        name = model.column_name(logicalIndex)
        dtype = model.column_dtype(logicalIndex)

        # 1. Fond natif de la section, sans texte.
        painter.save()
        option = QStyleOptionHeader()
        self.initStyleOption(option)
        option.rect = rect
        option.section = logicalIndex
        option.text = ""
        self.style().drawControl(QStyle.ControlElement.CE_Header, option, painter, self)
        painter.restore()

        # 2. Les deux lignes : nom (police par défaut) puis dtype (85 %, gris).
        painter.save()
        name_font = self.font()
        dtype_font = self.font()
        dtype_font.setPointSizeF(max(6.0, name_font.pointSizeF() * 0.85))
        name_metrics = QFontMetrics(name_font)
        dtype_metrics = QFontMetrics(dtype_font)

        inner = rect.adjusted(4, 2, -4, -2)
        name_rect = QRect(inner.x(), inner.y(), inner.width(), name_metrics.height())
        dtype_rect = QRect(
            inner.x(),
            inner.y() + name_metrics.height(),
            inner.width(),
            dtype_metrics.height(),
        )
        center = Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter

        painter.setFont(name_font)
        painter.setPen(self.palette().color(QPalette.ColorRole.ButtonText))
        painter.drawText(
            name_rect, center,
            name_metrics.elidedText(name, Qt.TextElideMode.ElideRight, inner.width()),
        )
        painter.setFont(dtype_font)
        painter.setPen(_DTYPE_COLOR)
        painter.drawText(
            dtype_rect, center,
            dtype_metrics.elidedText(dtype, Qt.TextElideMode.ElideRight, inner.width()),
        )
        painter.restore()
