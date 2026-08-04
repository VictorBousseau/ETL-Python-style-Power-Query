"""Panneau « Résumé & exploration » — le premier morceau d'UI en LECTURE
SEULE de l'application.

Distinction fondamentale du lot : ce panneau INFORME, il n'agit pas. Il
n'ajoute jamais d'étape et ne génère pas de code — il affiche des stats
calculées à la demande sur le dataset complet de la source active. La
séparation visuelle avec « Étapes appliquées » est explicite : bandeau
« lecture seule », et les seuls boutons qui créent une étape sont
regroupés sous un séparateur « → Agir » clairement distinct.

Le panneau ne reçoit que des structures PURES (`ColumnProfile`,
`DatasetOverview` — jamais un DataFrame) : tout le calcul vit dans le
backend, orchestré par MainWindow (qui gère aussi le cache : un seul
run() de la source active, N profils dessus).
"""

from __future__ import annotations

from core.backend import ColumnProfile, DatasetOverview

from .qt import (
    QColor,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPainter,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    Qt,
    QVBoxLayout,
    QWidget,
    Signal,
)
from .theme import chart_palette


def _fmt(x: float) -> str:
    """Formate un flottant de stat : entier propre ou 3 décimales max."""
    if x == int(x):
        return str(int(x))
    return f"{x:.3f}".rstrip("0").rstrip(".")


class _BarChart(QWidget):
    """Bar chart horizontal des valeurs les plus fréquentes (catégoriel).

    Rendu QPainter pur : aucune dépendance graphique à bundler.
    """

    def __init__(self, top_values: list[tuple], parent=None):
        super().__init__(parent)
        self._rows = top_values[:8]
        self.setMinimumHeight(max(1, len(self._rows)) * 24 + 4)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def paintEvent(self, event) -> None:
        if not self._rows:
            return
        # Couleurs LUES sur le thème actif à chaque peinture (suit clair/sombre).
        c = chart_palette()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        fm = p.fontMetrics()
        top = max(count for _, count, _ in self._rows) or 1
        label_w = min(120, max((fm.horizontalAdvance(str(v)) for v, _, _ in self._rows),
                               default=40) + 8)
        count_w = 64
        x0 = label_w + 6
        bar_max = max(10, self.width() - x0 - count_w)
        row_h = 24
        for i, (value, count, pct) in enumerate(self._rows):
            y = i * row_h
            text = fm.elidedText(str(value), Qt.TextElideMode.ElideRight, label_w)
            p.setPen(QColor(c["text"]))
            p.drawText(0, y, label_w, row_h,
                       Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, text)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(c["track"]))
            p.drawRect(x0, y + 5, bar_max, row_h - 12)
            width = int(bar_max * count / top)
            p.setBrush(QColor(c["bar"]))
            p.drawRect(x0, y + 5, width, row_h - 12)
            p.setPen(QColor(c["text_muted"]))
            p.drawText(x0 + bar_max + 4, y, count_w, row_h,
                       Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                       f"{count}  ({pct:.0f}%)")
        p.end()


class _BoxPlot(QWidget):
    """Mini box-plot (min · Q1 · médiane · Q3 · max) d'une colonne numérique.

    Se dessine à partir des SEULES stats déjà calculées (aucune donnée
    supplémentaire, aucun binning) — pur QPainter.
    """

    def __init__(self, lo: float, q1: float, med: float, q3: float, hi: float, parent=None):
        super().__init__(parent)
        self._lo, self._q1, self._med, self._q3, self._hi = lo, q1, med, q3, hi
        self.setMinimumHeight(46)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def paintEvent(self, event) -> None:
        c = chart_palette()  # couleurs du thème actif (clair/sombre)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        span = self._hi - self._lo
        m = 8
        w = self.width() - 2 * m
        y = 14
        h = 14

        def x(v: float) -> int:
            if span == 0:
                return m + w // 2
            return int(m + w * (v - self._lo) / span)

        p.setPen(QColor(c["line"]))
        p.drawLine(x(self._lo), y + h // 2, x(self._hi), y + h // 2)  # moustache
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(c["bar_soft"]))
        p.drawRect(x(self._q1), y, max(1, x(self._q3) - x(self._q1)), h)  # boîte
        p.setPen(QColor(c["bar"]))
        p.drawLine(x(self._med), y - 2, x(self._med), y + h + 2)          # médiane
        p.setPen(QColor(c["text_muted"]))
        p.drawText(m, y + h + 2, w // 2, 16,
                   Qt.AlignmentFlag.AlignLeft, _fmt(self._lo))
        p.drawText(m + w // 2, y + h + 2, w // 2, 16,
                   Qt.AlignmentFlag.AlignRight, _fmt(self._hi))
        p.end()


class SummaryPanel(QWidget):
    """Panneau d'exploration lecture seule + raccourcis d'action.

    Signaux d'EXPLORATION (MainWindow calcule sur le dataset complet en
    cache, puis rappelle ``show_profile`` / ``show_overview``) :
    - ``analyze_requested()`` : analyser la colonne sélectionnée ;
    - ``overview_requested()`` : vue d'ensemble du dataset.

    Signaux d'ACTION (le pont explicite vers une vraie étape — MainWindow
    ouvre le dialogue d'étape EXISTANT, pré-rempli) :
    - ``filter_column(str)`` / ``filter_value(str, object)`` ;
    - ``nulls_column(str)`` ; ``view_duplicates()`` ; ``drop_duplicates()``.
    """

    analyze_requested = Signal()
    overview_requested = Signal()
    filter_column = Signal(str)
    filter_value = Signal(str, object)
    nulls_column = Signal(str)
    view_duplicates = Signal()
    drop_duplicates = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        banner = QLabel("🔍  Exploration — lecture seule")
        banner.setObjectName("exploreBanner")  # stylé par ui/theme.py
        layout.addWidget(banner)

        buttons = QHBoxLayout()
        self._analyze = QPushButton("Analyser la colonne")
        self._analyze.setObjectName("primaryButton")  # accent (bouton d'action principal)
        self._analyze.setToolTip("Statistiques de la colonne sélectionnée, "
                                 "calculées sur le dataset complet")
        self._analyze.clicked.connect(self.analyze_requested.emit)
        self._overview = QPushButton("Vue d'ensemble")
        self._overview.setToolTip("Lignes, colonnes, doublons et cellules "
                                  "vides du dataset complet")
        self._overview.clicked.connect(self.overview_requested.emit)
        buttons.addWidget(self._analyze)
        buttons.addWidget(self._overview)
        layout.addLayout(buttons)

        # Zone de contenu défilante, reconstruite à chaque affichage.
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._content = QWidget()
        self._content_layout = QVBoxLayout(self._content)
        self._content_layout.setContentsMargins(2, 2, 2, 2)
        self._content_layout.addStretch()
        self._scroll.setWidget(self._content)
        layout.addWidget(self._scroll, 1)

        self._placeholder("Sélectionnez une colonne puis « Analyser », "
                          "ou « Vue d'ensemble » pour le dataset.")

    # ------------------------------------------------------------------
    # Reconstruction du contenu
    # ------------------------------------------------------------------
    def _reset_content(self) -> QVBoxLayout:
        while self._content_layout.count():
            item = self._content_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                # setParent(None) retire IMMÉDIATEMENT le widget de
                # l'affichage (deleteLater seul est asynchrone : l'ancien
                # contenu resterait peint jusqu'au prochain tour de boucle).
                w.setParent(None)
                w.deleteLater()
        return self._content_layout

    def _placeholder(self, text: str) -> None:
        self._reset_content()
        label = QLabel(text)
        label.setObjectName("hint")
        label.setWordWrap(True)
        self._content_layout.addWidget(label)
        self._content_layout.addStretch()

    def _add_divider(self, text: str) -> None:
        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        line.setFrameShadow(QFrame.Shadow.Sunken)
        self._content_layout.addWidget(line)
        caption = QLabel(text)
        caption.setObjectName("actLabel")  # stylé (vert « action »)
        self._content_layout.addWidget(caption)

    def _grid(self, pairs: list[tuple[str, str]]) -> None:
        holder = QWidget()
        grid = QGridLayout(holder)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(2)
        for row, (key, value) in enumerate(pairs):
            k = QLabel(key)
            k.setObjectName("hint")
            v = QLabel(value)
            v.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            grid.addWidget(k, row, 0, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignTop)
            grid.addWidget(v, row, 1)
        grid.setColumnStretch(1, 1)
        self._content_layout.addWidget(holder)

    # ------------------------------------------------------------------
    # Affichage d'un profil de colonne (exploration)
    # ------------------------------------------------------------------
    def show_profile(self, profile: ColumnProfile) -> None:
        self._reset_content()
        title = QLabel(f"<b>{profile.name}</b>")
        title.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._content_layout.addWidget(title)

        kind_label = {
            "numeric": "numérique", "categorical": "texte / catégoriel",
            "datetime": "date", "other": "autre",
        }.get(profile.kind, profile.kind)
        self._grid([
            ("type", f"{profile.dtype}  ({kind_label})"),
            ("valeurs", str(profile.total)),
            ("manquantes", f"{profile.missing}  ({profile.missing_pct:.1f} %)"),
            ("distinctes", str(profile.distinct)),
        ])

        if profile.kind == "numeric" and profile.numeric is not None:
            n = profile.numeric
            self._grid([
                ("min", _fmt(n.min)), ("max", _fmt(n.max)),
                ("moyenne", _fmt(n.mean)), ("médiane", _fmt(n.median)),
                ("écart-type", _fmt(n.std)),
                ("Q1 / Q3", f"{_fmt(n.q1)}  /  {_fmt(n.q3)}"),
            ])
            self._content_layout.addWidget(
                _BoxPlot(n.min, n.q1, n.median, n.q3, n.max))
        elif profile.kind == "datetime" and profile.datetime is not None:
            d = profile.datetime
            self._grid([("plus ancienne", d.min), ("plus récente", d.max),
                        ("étendue", d.span)])
        elif profile.kind == "categorical" and profile.top_values:
            cap = QLabel("valeurs les plus fréquentes")
            cap.setObjectName("hint")
            self._content_layout.addWidget(cap)
            self._content_layout.addWidget(_BarChart(profile.top_values))
            # Clic sur une valeur → filtre « colonne == valeur ».
            for value, count, pct in profile.top_values[:8]:
                btn = QPushButton(f"= {value}")
                btn.setObjectName("valuePick")
                btn.setToolTip(f"Filtrer : {profile.name} égal à {value!r}")
                btn.clicked.connect(
                    lambda _=False, v=value: self.filter_value.emit(profile.name, v))
                self._content_layout.addWidget(btn)

        # --- Pont explicite vers l'ACTION (crée une étape) -------------
        self._add_divider("→ Agir (ajoute une étape au pipeline)")
        act_filter = QPushButton("Filtrer sur cette colonne…")
        act_filter.clicked.connect(
            lambda: self.filter_column.emit(profile.name))
        act_nulls = QPushButton("Gérer les nulls sur cette colonne…")
        act_nulls.clicked.connect(
            lambda: self.nulls_column.emit(profile.name))
        self._content_layout.addWidget(act_filter)
        self._content_layout.addWidget(act_nulls)
        self._content_layout.addStretch()

    # ------------------------------------------------------------------
    # Vue d'ensemble du dataset (exploration)
    # ------------------------------------------------------------------
    def show_overview(self, overview: DatasetOverview) -> None:
        self._reset_content()
        title = QLabel("<b>Vue d'ensemble du dataset</b>")
        self._content_layout.addWidget(title)
        mb = overview.memory_bytes / (1024 * 1024)
        self._grid([
            ("lignes", str(overview.total_rows)),
            ("colonnes", str(overview.total_columns)),
            ("cellules vides", f"{overview.missing_cells}  "
                               f"/ {overview.total_cells}"),
            ("mémoire", f"{mb:.2f} Mo" if mb >= 0.01
                        else f"{overview.memory_bytes} o"),
            ("lignes en double", str(overview.duplicate_rows)),
        ])

        if overview.duplicate_rows > 0:
            view = QPushButton(f"Voir les {overview.duplicate_rows} doublons")
            view.setToolTip("Affiche les lignes en double dans la grille "
                            "(exploration temporaire — ne modifie pas le pipeline)")
            view.clicked.connect(self.view_duplicates.emit)
            self._content_layout.addWidget(view)
            self._add_divider("→ Agir (ajoute une étape au pipeline)")
            drop = QPushButton("Supprimer les doublons…")
            drop.clicked.connect(self.drop_duplicates.emit)
            self._content_layout.addWidget(drop)
        else:
            ok = QLabel("Aucune ligne en double.")
            ok.setObjectName("hint")
            self._content_layout.addWidget(ok)
        self._content_layout.addStretch()

    def show_message(self, text: str) -> None:
        """Message d'exploration (ex. source en erreur) — pas un crash."""
        self._placeholder(text)
