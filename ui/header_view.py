"""En-tête de grille à trois niveaux, façon Data Wrangler :

    nom de colonne (dominant) · dtype (discret) · mini-distribution

La mini-distribution est un indicateur visuel calculé sur l'ÉCHANTILLON
d'aperçu (≤ 1000 lignes) — instantané, approximatif. Le panneau
« Analyser » (dock gauche) reste la vérité exacte sur le dataset complet.

Performance (le point sensible) : les STATS ne sont JAMAIS calculées ici.
MainWindow les calcule une fois par changement d'aperçu (``column_profile``
sur l'échantillon) et les pousse via :meth:`set_profiles`. Le rendu du
mini-graphe est mis en cache en QPixmap — UN seul par colonne, régénéré
seulement si la largeur ou le thème change (pas d'accumulation). Au
scroll, ``paintSection`` ne fait que blitter ce pixmap.

Seule entorse au « tout QSS » (comme avant) : une feuille de style ne
peut pas différencier plusieurs lignes dans une même section d'en-tête,
on repeint donc à la main. Les couleurs viennent des tokens du thème
(``chart_palette`` / ``token``) — correct en clair comme en sombre.
"""

from __future__ import annotations

from core.backend import ColumnProfile

from .qt import (
    QColor,
    QEvent,
    QFontMetrics,
    QHeaderView,
    QPalette,
    QPixmap,
    QRect,
    QSize,
    QStyle,
    QStyleOptionHeader,
    Qt,
    QToolTip,
    Signal,
)
from .theme import active_theme, chart_palette

#: Hauteur (px) de la zone mini-distribution sous nom + dtype.
_MINI_ZONE = 22
#: Au-delà de ce ratio distinct/total, la barre segmentée n'apporte rien
#: (que des slivers) → aplat neutre + tooltip « haute cardinalité ».
_HIGH_CARDINALITY = 0.9
#: Taille de la zone cliquable du caret ▾ (coin haut-droit de la section).
_CARET = 16


def _is_high_cardinality(profile) -> bool:
    """Colonne dont les valeurs sont quasi toutes uniques (ex. identifiants,
    commentaires libres) : une barre segmentée n'y serait que des slivers."""
    return profile.total >= 20 and profile.distinct > _HIGH_CARDINALITY * profile.total


class TwoLineHeaderView(QHeaderView):
    """En-tête « nom / dtype / mini-distribution » pour la grille d'aperçu.

    S'appuie sur ``column_name`` / ``column_dtype`` du modèle ; retombe
    sur le rendu standard si le modèle est vide.
    """

    #: Demande d'ouverture du menu d'en-tête : (nom de colonne, position
    #: globale). MainWindow y branche les actions (filtrer, trier, …).
    menu_requested = Signal(str, object)

    def __init__(self, parent=None):
        super().__init__(Qt.Orientation.Horizontal, parent)
        self.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.setDefaultSectionSize(120)
        self.setResizeContentsPrecision(200)
        #: nom de colonne → ColumnProfile (échantillon), posé par MainWindow.
        self._profiles: dict[str, ColumnProfile] = {}
        #: nom de colonne → (largeur, thème, QPixmap) : UN rendu courant par
        #: colonne, remplacé si la largeur ou le thème change.
        self._pix_cache: dict[str, tuple[int, str, QPixmap]] = {}
        # Régénérer les pixmaps quand une colonne est redimensionnée.
        self.sectionResized.connect(self._on_section_resized)
        # Clic DROIT n'importe où sur l'en-tête → menu (en plus du caret).
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._on_context_menu)
        self.setMouseTracking(True)

    # ------------------------------------------------------------------
    # API : stats poussées par MainWindow (une fois par aperçu)
    # ------------------------------------------------------------------
    def set_profiles(self, profiles: dict[str, ColumnProfile]) -> None:
        """Remplace les profils d'échantillon et invalide le cache de rendu."""
        self._profiles = profiles or {}
        self._pix_cache.clear()
        self.viewport().update()

    def clear_profiles(self) -> None:
        self.set_profiles({})

    def _on_section_resized(self, index: int, old: int, new: int) -> None:
        # Le pixmap sera régénéré au prochain paint (largeur différente) :
        # on invalide juste l'entrée concernée.
        model = self.model()
        if getattr(model, "preview", None) is not None:
            name = model.column_name(index)
            self._pix_cache.pop(name, None)

    # ------------------------------------------------------------------
    # Hauteur : loger la zone mini-distribution sous les deux lignes
    # ------------------------------------------------------------------
    def sizeHint(self) -> QSize:
        base = super().sizeHint()
        return QSize(base.width(), base.height() + _MINI_ZONE)

    # ------------------------------------------------------------------
    # Interaction : caret ▾ (clic gauche) + clic droit → menu
    # ------------------------------------------------------------------
    def _caret_rect(self, section_rect) -> QRect:
        """Zone cliquable du caret ▾ (coin haut-droit de la section)."""
        return QRect(section_rect.right() - _CARET, section_rect.top() + 1,
                     _CARET, _CARET)

    def _section_name(self, logical: int) -> str | None:
        model = self.model()
        if logical < 0 or getattr(model, "preview", None) is None:
            return None
        return model.column_name(logical)

    def mousePressEvent(self, event) -> None:
        # Clic gauche DANS le caret → menu (sans déclencher la sélection
        # de colonne) ; ailleurs → comportement normal (sélection).
        if event.button() == Qt.MouseButton.LeftButton:
            logical = self.logicalIndexAt(event.position().toPoint())
            name = self._section_name(logical)
            if name is not None:
                x = self.sectionViewportPosition(logical)
                sect = QRect(x, 0, self.sectionSize(logical), self.height())
                if self._caret_rect(sect).contains(event.position().toPoint()):
                    self.menu_requested.emit(
                        name, self.viewport().mapToGlobal(event.position().toPoint()))
                    return  # ne pas propager → pas de sélection de colonne
        super().mousePressEvent(event)

    def _on_context_menu(self, pos) -> None:
        name = self._section_name(self.logicalIndexAt(pos.x()))
        if name is not None:
            self.menu_requested.emit(name, self.viewport().mapToGlobal(pos))

    # ------------------------------------------------------------------
    # Tooltip : distinction ÉCHANTILLON vs analyse exacte + haute cardinalité
    # ------------------------------------------------------------------
    def viewportEvent(self, event) -> bool:
        if event.type() == QEvent.Type.ToolTip:
            name = self._section_name(self.logicalIndexAt(event.pos().x()))
            profile = self._profiles.get(name) if name else None
            if profile is not None:
                QToolTip.showText(event.globalPos(), self._tooltip(profile), self)
                return True
        return super().viewportEvent(event)

    @staticmethod
    def _tooltip(profile: ColumnProfile) -> str:
        lines = [f"<b>{profile.name}</b> — {profile.dtype}",
                 f"~ mini-distribution sur l'échantillon de {profile.total} lignes",
                 f"manquantes : {profile.missing} "
                 f"({profile.missing_pct:.0f} %) · distinctes : {profile.distinct}"]
        if _is_high_cardinality(profile):
            lines.append("haute cardinalité (valeurs quasi toutes uniques)")
        lines.append("« Analyser » (panneau) pour le dataset complet exact.")
        return "<br>".join(lines)

    # ------------------------------------------------------------------
    # Peinture
    # ------------------------------------------------------------------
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

        # 2. Nom (police par défaut) puis dtype (85 %, gris du thème).
        palette = chart_palette()
        painter.save()
        name_font = self.font()
        dtype_font = self.font()
        dtype_font.setPointSizeF(max(6.0, name_font.pointSizeF() * 0.85))
        name_metrics = QFontMetrics(name_font)
        dtype_metrics = QFontMetrics(dtype_font)

        text_area = rect.adjusted(4, 2, -4, -(_MINI_ZONE + 2))
        name_rect = QRect(text_area.x(), text_area.y(),
                          text_area.width(), name_metrics.height())
        dtype_rect = QRect(text_area.x(), text_area.y() + name_metrics.height(),
                           text_area.width(), dtype_metrics.height())
        center = Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter

        painter.setFont(name_font)
        painter.setPen(self.palette().color(QPalette.ColorRole.ButtonText))
        painter.drawText(
            name_rect, center,
            name_metrics.elidedText(name, Qt.TextElideMode.ElideRight, text_area.width()),
        )
        painter.setFont(dtype_font)
        painter.setPen(QColor(palette["text_muted"]))  # token (correct en sombre)
        painter.drawText(
            dtype_rect, center,
            dtype_metrics.elidedText(dtype, Qt.TextElideMode.ElideRight, text_area.width()),
        )
        painter.restore()

        # 3. Mini-distribution : blit du pixmap en cache (aucune stat ici).
        profile = self._profiles.get(name)
        if profile is not None:
            zone_w = max(1, rect.width() - 8)
            pixmap = self._mini_pixmap(name, zone_w, _MINI_ZONE - 4, profile)
            painter.drawPixmap(rect.x() + 4, rect.bottom() - _MINI_ZONE + 2, pixmap)

        # 4. Marqueur « ~ » (échantillon) + caret ▾ (affordance du menu).
        painter.save()
        painter.setPen(QColor(palette["text_muted"]))
        if profile is not None:
            painter.drawText(
                QRect(rect.x() + 2, rect.bottom() - _MINI_ZONE - 1, 12, 12),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, "~")
        painter.drawText(self._caret_rect(rect),
                         Qt.AlignmentFlag.AlignCenter, "▾")
        painter.restore()

    # ------------------------------------------------------------------
    # Cache de rendu : un pixmap courant par colonne (largeur, thème)
    # ------------------------------------------------------------------
    def _mini_pixmap(self, name: str, width: int, height: int,
                     profile: ColumnProfile) -> QPixmap:
        theme = active_theme()
        cached = self._pix_cache.get(name)
        if cached is not None and cached[0] == width and cached[1] == theme:
            return cached[2]
        pixmap = self._render_mini(width, height, profile)
        self._pix_cache[name] = (width, theme, pixmap)  # remplace l'ancien
        return pixmap

    def _render_mini(self, width: int, height: int,
                     profile: ColumnProfile) -> QPixmap:
        from .qt import QPainter

        c = chart_palette()
        dpr = self.devicePixelRatioF() if hasattr(self, "devicePixelRatioF") else 1.0
        pixmap = QPixmap(int(width * dpr), int(height * dpr))
        pixmap.setDevicePixelRatio(dpr)
        pixmap.fill(QColor(0, 0, 0, 0))  # transparent
        p = QPainter(pixmap)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        graph_h = height - 5  # laisse 5 px pour la barre valide/manquant
        if profile.kind == "numeric" and profile.numeric is not None:
            self._draw_boxplot(p, width, graph_h, profile.numeric, c)
        elif profile.kind == "categorical" and profile.top_values:
            self._draw_segments(p, width, graph_h, profile, c)
        # datetime / other : pas de graphe principal, seulement valide/manquant.

        self._draw_valid_bar(p, width, height, profile, c)
        p.end()
        return pixmap

    @staticmethod
    def _draw_boxplot(p, w, h, num, c) -> None:
        span = num.max - num.min
        m = 2
        avail = w - 2 * m
        y = h // 2

        def x(v):
            return m if span == 0 else int(m + avail * (v - num.min) / span)

        p.setPen(QColor(c["line"]))
        p.drawLine(x(num.min), y, x(num.max), y)          # moustache
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(c["bar_soft"]))
        p.drawRect(x(num.q1), 1, max(1, x(num.q3) - x(num.q1)), h - 2)  # boîte
        p.setPen(QColor(c["bar"]))
        p.drawLine(x(num.median), 0, x(num.median), h)     # médiane

    @staticmethod
    def _draw_segments(p, w, h, profile, c) -> None:
        # Haute cardinalité (valeurs quasi uniques) : la segmentation ne
        # donnerait que des slivers illisibles → aplat neutre discret.
        if _is_high_cardinality(profile):
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(c["track"]))
            p.drawRect(0, 1, w, h - 2)
            return
        # Barre segmentée des top-valeurs (proportions sur l'échantillon).
        total = profile.total or 1
        x = 0
        shades = [1.0, 0.75, 0.55, 0.4]
        base = QColor(c["bar"])
        p.setPen(Qt.PenStyle.NoPen)
        for i, (_value, count, _pct) in enumerate(profile.top_values[:4]):
            seg = max(1, int(w * count / total))
            col = QColor(base)
            col.setAlphaF(shades[i] if i < len(shades) else 0.3)
            p.setBrush(col)
            p.drawRect(x, 1, seg, h - 2)
            x += seg + 1
            if x >= w:
                break
        # Reste éventuel en couleur de piste.
        if x < w:
            p.setBrush(QColor(c["track"]))
            p.drawRect(x, 1, w - x, h - 2)

    @staticmethod
    def _draw_valid_bar(p, w, h, profile, c) -> None:
        # Barre fine « valide / manquant » : portion pleine = valeurs
        # présentes, creux à droite = proportion de NA (échantillon).
        bar_h = 3
        y = h - bar_h
        valid = (profile.total - profile.missing) / profile.total if profile.total else 1.0
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(c["track"]))
        p.drawRect(0, y, w, bar_h)                          # fond (= manquant)
        p.setBrush(QColor(c["line"]))
        p.drawRect(0, y, int(w * valid), bar_h)             # valide
