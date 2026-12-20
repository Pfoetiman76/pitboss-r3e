# -*- coding: utf-8 -*-
"""
PitBoss R3E - Adaptive KI: Grafiken (0.5.15.0)
==============================================

Unterpunkt "Grafiken" im Reiter "Adaptive KI" (wie beim Coach). Baut die
Auswertung aus ``adaptive_ai.py`` (Tabelle/Canvas "r3e-ai-adaptation") als
Qt-Grafiken nach:

  * 4 Statistik-Karten (Kombinationen, fair ableitbar, schneller als alle
    gemessenen KI-Werte, Ø empfohlene KI-Stärke)
  * horizontales Balkendiagramm "Empfohlene KI-Stärke pro Kombination
    (sortiert)" mit Farbcodierung und Spiel-Max-Linie bei 120
  * Detailansicht je Kombination (Dropdown): "KI-Stärke vs. Ø-Rundenzeit"
    (gemessene KI-Punkte + Verbindungslinie + Bestzeit-Linie) und
    "Deine Top-10-Rundenzeiten" (Streupunkte)

Bewusst OHNE PySide6.QtCharts (das ist im PyInstaller-Build per excludes
rausgefiltert) - alle Charts werden direkt mit QPainter gezeichnet. Das
Modul importiert nur GUI-Klassen und ist damit nicht Teil des Qt-freien
Selftests von adaptive_ai.py (dort nur py_compile pruefbar).
"""

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPainter, QPen, QFont, QBrush, QRectF
from PySide6.QtWidgets import (QComboBox, QFrame, QHBoxLayout, QLabel,
                                QScrollArea, QVBoxLayout, QWidget)

from adaptive_ai import fmt_lap

# Farbcodierung wie im Canvas "r3e-ai-adaptation"
KIND_COLORS = {
    "ok": "#22c55e",        # exakt zwischen zwei Messwerten interpoliert
    "est_fast": "#f59e0b",  # Schätzung ueber dem schnellsten Messpunkt
    "est_slow": "#ef4444",  # Schätzung unter dem langsamsten Messpunkt
    "faster": "#f59e0b",
    "slower": "#ef4444",
    "noplayer": "#64748b",
    "noai": "#64748b",
}
KIND_TEXT = {
    "ok": "Fair: KI-Stärke ablesbar",
    "est_fast": "Schätzung über gemessener KI",
    "est_slow": "Schätzung unter gemessener KI",
    "faster": "Du warst schneller als jede gemessene KI-Stärke",
    "slower": "Du warst langsamer als die schwächste gemessene KI-Stärke",
    "noplayer": "Nur KI-Rundenzeiten aufgezeichnet (keine eigene Bestzeit)",
    "noai": "Keine KI-Zeiten",
}
_PLAYER_COL = "#38bdf8"   # Spieler-Bestzeit (Blau)
_AI_COL = "#a78bfa"       # KI-Punkte (Violett)
_GRID_COL = QColor("#1e293b")
_AXIS_COL = QColor("#64748b")
_SKILL_MIN = 80.0
_SKILL_MAX = 125.0        # Anzeige-Bereich inkl. etwas Luft ueber Spiel-Max 120


def _hover_pt(points, pos, radius=14):
    """Naechster Punkt (Index) innerhalb von radius Pixeln oder None."""
    best, best_d = None, radius
    for i, (x, y) in enumerate(points):
        d = ((x - pos.x()) ** 2 + (y - pos.y()) ** 2) ** 0.5
        if d <= best_d:
            best, best_d = i, d
    return best


class AIBarChart(QWidget):
    """Horizontale Balken: empfohlene KI-Stärke je Kombination, sortiert."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._rows = []           # [(label, rec, kind)] sortiert nach rec
        self._bar_rects = []       # QRectF je Zeile (für Tooltips)
        self.setMinimumHeight(120)
        self.setMouseTracking(True)
        self._left = 340           # Platz für Zeilenbeschriftung

    def set_rows(self, rows):
        """rows: Liste (track · klasse, empfohlene Stärke, kind)."""
        self._rows = sorted(
            (r for r in rows if r[1] is not None), key=lambda r: r[1])
        row_h = 28
        self.setMinimumHeight(max(150, len(self._rows) * row_h + 46))
        self.update()

    def leaveEvent(self, ev):
        self.setToolTip("")
        super().leaveEvent(ev)

    def mouseMoveEvent(self, ev):
        tip = ""
        for i, rc in enumerate(self._bar_rects):
            if rc.contains(ev.position()):
                label, rec, kind = self._rows[i]
                tip = f"{label}\nKI-Stärke {rec:g} ({KIND_TEXT.get(kind, kind)})"
                break
        self.setToolTip(tip)

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        w, h = self.width(), self.height()
        left, top, bottom = self._left, 8, 26
        plot_w = max(10, w - left - 18)
        x_of = lambda v: left + (v - _SKILL_MIN) / (_SKILL_MAX - _SKILL_MIN) * plot_w
        # Gitter + X-Achse
        p.setPen(QPen(_GRID_COL, 1))
        fnt = QFont(p.font().family(), 8)
        p.setFont(fnt)
        for v in range(80, 126, 5):
            x = x_of(v)
            p.setPen(QPen(_GRID_COL, 1))
            p.drawLine(int(x), top, int(x), h - bottom)
            p.setPen(QPen(_AXIS_COL, 1))
            p.drawText(int(x) - 8, h - bottom + 4, 20, 14,
                       Qt.AlignCenter, str(v))
        # Balken
        n = len(self._rows)
        row_h = (h - top - bottom) / max(1, n)
        self._bar_rects = []
        for i, (label, rec, kind) in enumerate(self._rows):
            y = top + i * row_h
            p.setPen(Qt.NoPen)
            p.setBrush(QBrush(QColor(KIND_COLORS.get(kind, "#64748b"))))
            x0, x1 = x_of(_SKILL_MIN), x_of(rec)
            rc = QRectF(x0, y + 3, max(2.0, x1 - x0), max(2.0, row_h - 6))
            p.drawRoundedRect(rc, 3, 3)
            self._bar_rects.append(rc)
            p.setPen(QPen(QColor("#c9d3e2"), 1))
            p.drawText(6, int(y), left - 12, int(row_h),
                       Qt.AlignVCenter | Qt.AlignRight, _elide(p, label, left - 16))
            p.setPen(QPen(QColor("#e2e8f0"), 1))
            p.drawText(int(x1) + 4, int(y), 40, int(row_h),
                       Qt.AlignVCenter | Qt.AlignLeft, f"{rec:g}")
        # Spiel-Max-Linie bei 120
        x120 = x_of(120)
        pen = QPen(QColor("#ef4444"), 1, Qt.DashLine)
        p.setPen(pen)
        p.drawLine(int(x120), top, int(x120), h - bottom)
        p.setPen(QPen(QColor("#ef4444"), 1))
        p.drawText(int(x120) - 40, 2, 100, 12,
                   Qt.AlignHCenter, "Spiel-Max 120")
        p.end()


def _elide(p, text, width):
    fm = p.fontMetrics()
    if fm.horizontalAdvance(text) <= width:
        return text
    while text and fm.horizontalAdvance(text + "…") > width:
        text = text[:-1]
    return text + "…"


class AIDetailChart(QWidget):
    """Punkt-/Liniendiagramm: X/Y-Punkte, optionale Verbindungslinie und
    optionale horizontale Referenzlinie (Spieler-Bestzeit)."""

    def __init__(self, x_label="", y_is_laptime=True, connect=False,
                 x_domain=None, parent=None):
        super().__init__(parent)
        self.setMouseTracking(True)
        self._pts = []             # [(x, y, extra-text)]
        self._connect = connect
        self._x_label = x_label
        self._x_domain = x_domain  # (min, max) oder None = auto
        self._y_ref = None         # (wert, label)
        self._x_is_skill = False
        self._colors = _AI_COL
        self._screen = []          # Pixel-Koordinaten für Tooltips
        self.setMinimumHeight(240)
        self.setMouseTracking(True)

    # -- Daten ---------------------------------------------------------------
    def set_points(self, pts, color=None, y_ref=None, x_is_skill=False):
        """pts: [(x, y, extra)] - extra ist ein Tooltip-Zusatztext oder None.
        y_ref: (wert, label) für die gestrichelte Referenzlinie."""
        self._pts = list(pts or [])
        if color:
            self._colors = color
        self._y_ref = y_ref
        self._x_is_skill = x_is_skill
        self.update()

    def _domains(self):
        xs = [x for x, _y, _e in self._pts]
        ys = [y for _x, y, _e in self._pts]
        if self._y_ref:
            ys.append(self._y_ref[0])
        if self._x_domain:
            xmin, xmax = self._x_domain
        elif xs:
            xmin, xmax = min(xs), max(xs)
            pad = max(1.0, (xmax - xmin) * 0.15)
            xmin, xmax = xmin - pad, xmax + pad
        else:
            xmin, xmax = 0.0, 1.0
        if not ys:
            ymin, ymax = 0.0, 1.0
        else:
            ymin, ymax = min(ys), max(ys)
            pad = (ymax - ymin) or max(1.0, ymax * 0.05)
            ymin, ymax = ymin - pad * 0.25, ymax + pad * 0.25
        return xmin, xmax, ymin, ymax

    # -- Interaktion -----------------------------------------------------------
    def leaveEvent(self, ev):
        self.setToolTip("")
        super().leaveEvent(ev)

    def mouseMoveEvent(self, ev):
        tip = ""
        i = _hover_pt(self._screen, ev.position())
        if i is not None and i < len(self._pts):
            x, y, extra = self._pts[i]
            ytxt = fmt_lap(y)
            xtxt = f"KI {x:g}" if self._x_is_skill else str(x)
            tip = f"{xtxt} → {ytxt}"
            if extra:
                tip += f"  ({extra})"
        self.setToolTip(tip)

    # -- Zeichnen ---------------------------------------------------------------
    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        w, h = self.width(), self.height()
        left, right, top, bottom = 64, 14, 14, 30
        plot_w, plot_h = max(10, w - left - right), max(10, h - top - bottom)
        xmin, xmax, ymin, ymax = self._domains()
        x_of = lambda v: left + (v - xmin) / ((xmax - xmin) or 1.0) * plot_w
        y_of = lambda v: top + plot_h - (v - ymin) / ((ymax - ymin) or 1.0) * plot_h
        p.setFont(QFont(p.font().family(), 8))
        # Gitter + Achsen
        p.setPen(QPen(_GRID_COL, 1))
        import math
        ystep = _nice_step((ymax - ymin) / 4.0)
        v = math.ceil(ymin / ystep) * ystep
        while v <= ymax:
            y = y_of(v)
            p.setPen(QPen(_GRID_COL, 1))
            p.drawLine(left, int(y), left + plot_w, int(y))
            p.setPen(QPen(_AXIS_COL, 1))
            p.drawText(4, int(y) - 7, left - 8, 14,
                       Qt.AlignVCenter | Qt.AlignRight, fmt_lap(v))
            v += ystep
        xstep = max(1, int(_nice_step((xmax - xmin) / 6.0)))
        u = math.ceil(xmin / xstep) * xstep
        while u <= xmax:
            x = x_of(u)
            p.setPen(QPen(_GRID_COL, 1))
            p.drawLine(int(x), top, int(x), top + plot_h)
            p.setPen(QPen(_AXIS_COL, 1))
            p.drawText(int(x) - 14, top + plot_h + 4, 30, 14,
                       Qt.AlignCenter, f"{u:g}")
            u += xstep
        # Referenzlinie (Spieler-Bestzeit)
        if self._y_ref:
            y = y_of(self._y_ref[0])
            pen = QPen(QColor(_PLAYER_COL), 1, Qt.DashLine)
            p.setPen(pen)
            p.drawLine(left, int(y), left + plot_w, int(y))
            p.setPen(QPen(QColor(_PLAYER_COL), 1))
            p.drawText(left + 4, int(y) - 14, 260, 14, Qt.AlignLeft,
                       self._y_ref[1])
        # Punkte + Verbindungslinie
        self._screen = []
        if self._pts:
            pts_px = []
            for x, y, _e in self._pts:
                pts_px.append((x_of(x), y_of(y)))
                self._screen.append((x_of(x), y_of(y)))
            if self._connect and len(pts_px) > 1:
                pen = QPen(QColor(self._colors), 2)
                p.setPen(pen)
                for i in range(len(pts_px) - 1):
                    x0, y0 = pts_px[i]
                    x1, y1 = pts_px[i + 1]
                    p.drawLine(int(x0), int(y0), int(x1), int(y1))
            p.setPen(QPen(QColor(self._colors)))
            p.setBrush(QBrush(QColor(self._colors)))
            for x, y in pts_px:
                p.drawEllipse(int(x) - 4, int(y) - 4, 8, 8)
        # Achsen-Beschriftung
        p.setPen(QPen(_AXIS_COL, 1))
        p.drawText(left, h - 12, plot_w, 12,
                   Qt.AlignHCenter, self._x_label)
        p.end()


def _nice_step(raw):
    """Feine Achsen-Schrittweite (1/2/5er-Schritte)."""
    if raw <= 0:
        return 1.0
    import math
    exp = math.floor(math.log10(raw))
    base = 10.0 ** exp
    for m in (1.0, 2.0, 5.0, 10.0):
        if raw <= m * base:
            return m * base
    return 10.0 * base


class AdaptiveChartsTab(QWidget):
    """Unterpunkt 'Grafiken' im Reiter 'Adaptive KI'."""

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 6, 6, 6)

        # Statistik-Karten
        stats = QHBoxLayout()
        self._stat_labels = {}
        for key, title in (
                ("n", "Kombinationen mit Daten"),
                ("fair", "Fair ableitbar"),
                ("faster", "Schneller als alle gemessenen KI-Werte"),
                ("avg", "Ø empfohlene KI-Stärke (fair/geschätzt)")):
            box = QVBoxLayout()
            t = QLabel(title)
            t.setStyleSheet("font-size:11px; color:#8b98ab;")
            v = QLabel("-")
            v.setStyleSheet("font-size:20px; font-weight:bold; color:#00e5ff;")
            box.addWidget(t)
            box.addWidget(v)
            stats.addLayout(box, stretch=1)
            self._stat_labels[key] = v
        lay.addLayout(stats)

        # Balkendiagramm ( scrollbar, wenn viele Kombinationen)
        self.bar = AIBarChart()
        scroll = QScrollArea()
        scroll.setWidget(self.bar)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setMinimumHeight(260)
        lay.addWidget(scroll, stretch=2)

        # Detailansicht
        detail = QWidget()
        dlay = QHBoxLayout(detail)
        dlay.setContentsMargins(0, 4, 0, 0)

        left_col = QVBoxLayout()
        head = QHBoxLayout()
        head.addWidget(QLabel("<b>Detailansicht</b>"))
        self.combo = QComboBox()
        self.combo.setMinimumWidth(320)
        self.combo.currentIndexChanged.connect(self._detail_changed)
        head.addWidget(self.combo, stretch=1)
        head.addStretch(0)
        left_col.addLayout(head)

        info = QHBoxLayout()
        self.info_ids = QLabel("-")
        self.info_best = QLabel("-")
        self.info_rec = QLabel("-")
        for lab in (self.info_ids, self.info_best, self.info_rec):
            lab.setStyleSheet("font-size:12px;")
            info.addWidget(lab)
        info.addStretch(0)
        left_col.addLayout(info)

        t1 = QLabel("KI-Stärke vs. Ø-Rundenzeit")
        t1.setStyleSheet("font-size:12px; color:#8b98ab;")
        self.chart_skill = AIDetailChart(x_label="KI-Stärke", connect=True)
        left_col.addWidget(t1)
        left_col.addWidget(self.chart_skill, stretch=1)
        dlay.addLayout(left_col, stretch=1)

        right_col = QVBoxLayout()
        t2 = QLabel("Deine Top-10-Rundenzeiten")
        t2.setStyleSheet("font-size:12px; color:#8b98ab;")
        self.chart_top10 = AIDetailChart(x_label="Rang", x_domain=(0.5, 10.5))
        right_col.addWidget(t2)
        right_col.addWidget(self.chart_top10, stretch=1)
        dlay.addLayout(right_col, stretch=1)

        lay.addWidget(detail, stretch=3)

        self._combos = []

    # -- Daten -----------------------------------------------------------------
    def set_data(self, combos):
        """combos: Liste der Kombinations-Dicts aus adaptive_ai.AdaptiveAI."""
        self._combos = list(combos or [])
        # Statistiken
        recs = [c["res"]["rec"] for c in self._combos if c["res"].get("rec") is not None]
        self._stat_labels["n"].setText(str(len(self._combos)))
        self._stat_labels["fair"].setText(
            str(sum(1 for c in self._combos if c["res"]["kind"] == "ok")))
        self._stat_labels["faster"].setText(
            str(sum(1 for c in self._combos
                    if c["res"]["kind"] in ("faster", "est_fast"))))
        self._stat_labels["avg"].setText(
            f"{sum(recs) / len(recs):.1f}" if recs else "-")
        # Balken
        rows = [(f"{c['track']} · {c['class']}", c["res"].get("rec"),
                 c["res"]["kind"]) for c in self._combos]
        self.bar.set_rows(rows)
        # Dropdown (Auswahl erhalten)
        cur = self.current_combo()
        self.combo.blockSignals(True)
        self.combo.clear()
        for c in self._combos:
            self.combo.addItem(f"{c['track']} · {c['class']}")
        self.combo.blockSignals(False)
        if cur is not None:
            for i, c in enumerate(self._combos):
                if (c["layout_id"], c["class_id"]) == (cur["layout_id"], cur["class_id"]):
                    self.combo.setCurrentIndex(i)
                    break
        elif self._combos:
            self.combo.setCurrentIndex(0)
        self._detail_changed()

    def current_combo(self):
        i = self.combo.currentIndex()
        return self._combos[i] if 0 <= i < len(self._combos) else None

    def _detail_changed(self, *_args):
        c = self.current_combo()
        if c is None:
            self.chart_skill.set_points([])
            self.chart_top10.set_points([])
            self.info_ids.setText("IDs: -")
            self.info_best.setText("Bestzeit: -")
            self.info_rec.setText("Empfehlung: -")
            self.info_rec.setStyleSheet("font-size:12px;")
            return
        self.info_ids.setText(f"IDs: {c['layout_id']}/{c['class_id']}")
        self.info_best.setText(f"Bestzeit: {fmt_lap(c.get('player_best'))}")
        res = c["res"]
        self.info_rec.setText(f"Empfehlung: {res['label']}")
        self.info_rec.setStyleSheet(
            f"font-size:12px; font-weight:bold; color:{KIND_COLORS.get(res['kind'], '#c9d3e2')};")
        # KI-Punkte
        pts = [(s, t, (f"{n:g}x" if isinstance(n, (int, float)) else None))
               for s, t, n in sorted(c.get("ai_points") or [], key=lambda q: q[0])]
        pb = c.get("player_best")
        self.chart_skill.set_points(
            pts, color=_AI_COL, x_is_skill=True,
            y_ref=(pb, f"Deine Bestzeit {fmt_lap(pb)}") if pb else None)
        # Top-10
        laps = sorted(c.get("player_laps") or [])[:10]
        top = [(i + 1, t, None) for i, t in enumerate(laps)]
        self.chart_top10.set_points(top, color=_PLAYER_COL)
