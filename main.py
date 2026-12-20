import csv
import json
import os
# Suppress harmless Qt warnings as early as possible, before PySide6 loads.
os.environ.setdefault("QT_LOGGING_RULES", "*.warning=false")
import math
import sys
import subprocess
import shutil
import time
import urllib.request
import urllib.error
from dataclasses import dataclass, astuple as _dc_astuple, fields as _dc_fields
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Tuple

from PySide6.QtCore import QTimer, Qt, QPointF, QRectF, QUrl, qInstallMessageHandler, QThread, Signal, QObject
from PySide6.QtWidgets import (
    QAbstractItemView,  # 0.2.14: EditTrigger-Enum fuer den Sitzungs-Browser
    QApplication, QFileDialog, QGroupBox, QGridLayout, QHBoxLayout, QLabel,
    QLineEdit, QMainWindow, QMessageBox, QPushButton, QTableWidget, QComboBox,
    QTableWidgetItem, QTextEdit, QVBoxLayout, QWidget, QTabWidget, QFrame,
    QCheckBox, QSpinBox, QProgressDialog, QSizeGrip, QDialog, QDialogButtonBox, QScrollArea, QSlider, QMenu
)

import ctypes
from tts import SpeechEngine  # 0.4.7.2: Offline-Sprachausgabe
import updater  # 0.4.7.5: Update-Pruefung ueber GitHub Releases
import ai_providers  # 0.2.1: optionale KI-Anbieter fuer den Live-Coach
from raceroom_sm import R3EReader  # RaceRoom Shared Memory ($R3E)
import vr_overlay  # 0.4.0.0: VR-Tafel (PBVR-Shared-Memory, siehe vr_overlay.py)
import coach_strategy  # 0.5.10: Setup-Coach-Handoff (r3e-coach-pitstop.json)
from corner_db import CORNER_SECTIONS  # 0.2.38: echte Kurvennamen (Basis: SealHUD, MIT)
from PySide6.QtGui import QPainter, QPen, QColor, QBrush, QIcon, QPixmap, QDesktopServices, QShortcut, QKeySequence, QFont, QFontMetricsF, QPainterPath, QImage

APP_VERSION = "0.5.12.0"
AUTO_SWITCH_DEBOUNCE_SAMPLES = 20  # 0.5.9.24: ~2s bei 10 Hz, bevor ein Strecken-/Fahrzeugwechsel als real gilt
APP_DIR = Path(__file__).resolve().parent


def install_variant() -> str:
    """0.4.3.1: 'VOLL', wenn die App mit Piper ausgeliefert wurde, sonst 'LITE'.
    Erkennt das mitgelieferte Piper am Installationsort (piper.exe im piper-/
    _internal/piper-Ordner) - identisch zur Autodetect-Logik in tts.py."""
    try:
        if getattr(sys, "frozen", False):
            base = Path(sys.executable).resolve().parent
        else:
            base = APP_DIR
        for d in (base / "piper", base / "_internal" / "piper"):
            if (d / "piper.exe").is_file():
                return "VOLL"
    except Exception:
        pass
    return "LITE"


class KeepOpenMenu(QMenu):
    """0.4.0.6: Menue, das bei Haken-Eintraegen (checkable) offen bleibt,
    damit man mehrere Overlays hintereinander anwaehlen kann, ohne das
    Menue nach jedem Klick neu oeffnen zu muessen. Nicht abhakbare
    Eintraege (Dialoge, Untermenues, Trennlinien) verhalten sich normal
    und schliessen das Menue wie gewohnt. Escape oder Klick daneben
    schliesst das Menue jederzeit manuell."""

    def mouseReleaseEvent(self, e):
        try:
            a = self.actionAt(e.position().toPoint())
            if a is not None and a.isCheckable():
                a.trigger()
                e.accept()
                return
        except Exception:
            pass
        super().mouseReleaseEvent(e)

def _default_data_dir():
    """Nutzerdaten (Fahrer-Profil, Reports, Configs, Logs) unter
    Dokumente\\PitBoss R3E statt neben der EXE. Fallback: Home bzw. exports/."""
    try:
        home = Path.home()
        docs = home / "Documents"
        return (docs if docs.is_dir() else home) / "PitBoss R3E"
    except Exception:
        return APP_DIR / "exports"

EXPORT_DIR = _default_data_dir()
REPORT_DIR = EXPORT_DIR / "reports"
CSV_DIR = EXPORT_DIR / "csv"
REFERENCE_DIR = EXPORT_DIR / "references"
DRIVER_PROFILE_PATH = EXPORT_DIR / "driver_hardware_profiles.json"
DRIVER_PROFILE_STATE_PATH = EXPORT_DIR / "driver_hardware_profile_state.json"
PROFILE_ASSET_DIR = EXPORT_DIR / "profile_assets"
LOG_DIR = EXPORT_DIR / "logs"  # 0.4.8.8: automatische Log-Dateien
BRAKE_MODEL_PATH = EXPORT_DIR / "brake_model.json"  # 0.4.9.2
DAMAGE_MODEL_PATH = EXPORT_DIR / "damage_model.json"  # 0.4.9.4
COACH_TIMING_PATH = EXPORT_DIR / "coach_timing.json"  # 0.4.9.8: Ansage-Vorlauf
OVERLAY_SIZES_PATH = EXPORT_DIR / "overlay_sizes.json"  # 0.4.9.8: Overlay-Groessen
BLINDSPOT_CONFIG_PATH = EXPORT_DIR / "blindspot.json"  # 0.5.9.13: Toter-Winkel (Flip)
VR_CONFIG_PATH = EXPORT_DIR / "vr_overlay.json"  # 0.4.0.0: VR-Overlay (aktiv + Leinwand-Rahmen)
HOTKEY_CONFIG_PATH = EXPORT_DIR / "hotkeys.json"  # 0.2.5: frei belegbare Hotkeys (Stream Deck)
UI_LAYOUT_PATH = EXPORT_DIR / "ui_layout.json"  # 0.2.10: Einfache Ansicht vs. Experte
ANALYSIS_CONFIG_PATH = EXPORT_DIR / "analysis_config.json"  # 0.2.31: Auswertungs-Optionen
FEEDBACK_DIR = EXPORT_DIR / "feedback"  # 0.2.33: Beta-Tester-Feedback (offline gespeicherte Dateien)
FUEL_HISTORY_PATH = EXPORT_DIR / "fuel_history.json"  # 0.3.1.3: Verbrauch pro Strecke/Auto fuer den Sprit-Rechner


def _atomic_write_json(path, data, indent=2, ensure_ascii=False) -> bool:
    """0.4.4.3: JSON-Datei atomar schreiben - vor dem Ueberschreiben die
    letzte gueltige Fassung als .bak sichern, dann .tmp + os.replace.
    Ein unterbrochener Schreibvorgang (Update-Beenden, Absturz, Stromausfall)
    kann die Datei so nicht beschaedigen. Gilt fuer alle Nutzer-Configs
    (Hotkeys, VR, Ansicht, Analysen, Profile, Kurvennamen, ...)."""
    try:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        try:
            if p.exists():
                shutil.copy2(p, str(p) + ".bak")
        except Exception:
            pass
        tmp = str(p) + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=indent, ensure_ascii=ensure_ascii)
        os.replace(tmp, p)
        return True
    except Exception:
        return False


def _load_json_bak(path):
    """0.4.4.3: JSON lesen; ist die Datei beschaedigt oder fehlt sie, wird die
    .bak-Sicherung probiert. Rueckgabe None, wenn beides scheitert."""
    p = Path(path)
    for cand in (p, Path(str(p) + ".bak")):
        try:
            return json.loads(cand.read_text(encoding="utf-8"))
        except Exception:
            continue
    return None


def load_fuel_history() -> dict:
    """0.3.1.3: {\"Strecke|Auto\": {\"fuel_l\": [...], \"lap_s\": [...], ...}} laden."""
    try:
        raw = _load_json_bak(FUEL_HISTORY_PATH)
        return raw if isinstance(raw, dict) else {}
    except Exception:
        return {}


def save_fuel_history(data: dict) -> bool:
    """0.3.1.3: Verbrauchs-Historie in Dokumente\\\\PitBoss R3E\\\\fuel_history.json speichern."""
    try:
        EXPORT_DIR.mkdir(parents=True, exist_ok=True)
        return _atomic_write_json(FUEL_HISTORY_PATH, data)
    except Exception:
        return False

def load_analysis_config() -> dict:
    """0.2.31: {"include_invalid_laps": bool} laden; ungueltig -> Standard."""
    try:
        raw = _load_json_bak(ANALYSIS_CONFIG_PATH)
        if isinstance(raw, dict):
            return raw
    except Exception:
        pass
    return {"include_invalid_laps": False}

def save_analysis_config(cfg: dict) -> bool:
    """0.2.31: Auswertungs-Optionen in Dokumente\\PitBoss R3E\\analysis_config.json speichern."""
    try:
        return _atomic_write_json(ANALYSIS_CONFIG_PATH, cfg)
    except Exception:
        return False

# 0.2.10: Einfache Ansicht - nur diese Hauptansichten, der Rest bleibt
# ueber den Experte-Modus (Mehr > Einfache Ansicht) erreichbar. Nichts wird geloescht.
SIMPLE_VIEWS = ("Dashboard", "Coach")

def load_ui_layout() -> bool:
    """0.2.10: True = Einfache Ansicht (Standard), False = Experte mit allen Ansichten."""
    try:
        raw = _load_json_bak(UI_LAYOUT_PATH)
        if isinstance(raw, dict):
            return bool(raw.get("simple", True))
    except Exception:
        pass
    return True

def save_ui_layout(simple: bool) -> bool:
    """0.2.10: Ansichts-Modus in Dokumente\\PitBoss R3E\\ui_layout.json speichern."""
    try:
        return _atomic_write_json(UI_LAYOUT_PATH, {"simple": bool(simple)})
    except Exception:
        return False

# 0.2.13: Sitzungs-Index - Metadaten (Strecke/Fahrzeug/Runden/Bestzeit) und
# eigene Namen fuer gespeicherte Reports. Die Report-Dateien bleiben unangetastet.
SESSIONS_INDEX_PATH = EXPORT_DIR / "sessions.json"

def load_sessions_index() -> dict:
    """0.2.13: {"names": {...}, "meta": {...}} laden; ungueltig -> leere Struktur."""
    try:
        raw = _load_json_bak(SESSIONS_INDEX_PATH)
        if isinstance(raw, dict):
            return raw
    except Exception:
        pass
    return {"names": {}, "meta": {}}

def save_sessions_index(idx: dict) -> bool:
    """0.2.13: Sitzungs-Index in Dokumente\\PitBoss R3E\\sessions.json speichern."""
    try:
        return _atomic_write_json(SESSIONS_INDEX_PATH, idx)
    except Exception:
        return False

def parse_session_report_meta(path) -> dict:
    """0.2.15: Strecke/Fahrzeug/Runden/Bestzeit aus einem gespeicherten Report
    lesen. Fuellt aeltere Aufzeichnungen im Sitzungs-Browser nach, die noch
    keinen Eintrag in sessions.json hatten."""
    import re as _re
    try:
        txt = Path(path).read_text(encoding="utf-8", errors="replace")
    except Exception:
        return {}
    meta = {}
    m = _re.search(r"Track=([^|]+?)\s*\|", txt)
    if m:
        meta["track"] = m.group(1).strip()
    m = _re.search(r"Car=([^|]+?)\s*\|", txt)
    if m:
        meta["vehicle"] = m.group(1).strip()
    lap_rows = _re.findall(r"^\d+ \|\s*(?:REFERENZ|g\u00fcltig|ausgeschlossen|ung\u00fcltig \(einbezogen\))\s*\|", txt, _re.MULTILINE)
    if lap_rows:
        meta["runden"] = len(lap_rows)
    m = _re.search(r"Offizielle Bestzeit aus Scoring: ([\d:.]+)", txt)
    if m:
        meta["bestzeit"] = m.group(1).strip()
    else:
        times = _re.findall(r"^\d+ \|\s*(?:REFERENZ|g\u00fcltig)\s*\|.*?\|\s*(\d+:\d{2}\.\d{3})\s*\|", txt, _re.MULTILINE)
        if times:
            def _tsec(t):
                try:
                    mm, ss = t.split(":")
                    return int(mm) * 60 + float(ss)
                except Exception:
                    return 0.0
            meta["bestzeit"] = min(times, key=_tsec)
    return meta

def _csv_coerce_value(value, ftype):
    """0.2.17: CSV-Zellenwert passend zum Sample-Feldtyp umbauen."""
    raw = str(value if value is not None else "").strip()
    if ftype is bool:
        try:
            return float(raw) != 0.0
        except Exception:
            return False
    if ftype is int:
        try:
            return int(float(raw))
        except Exception:
            return 0
    if ftype is float:
        try:
            x = float(raw)
            return x if math.isfinite(x) else 0.0
        except Exception:
            return 0.0
    if ftype is tuple:
        return ()
    return raw  # str

def load_samples_from_csv(path):
    """0.2.17: gespeicherte PitBoss-CSV wieder in Sample-Objekte laden
    (Sitzungs-Browser: alte Aufzeichnung in die Ansicht laden).
    0.2.18: Ohne Return-Annotation - Sample ist erst weiter unten definiert."""
    hints = {f.name: f.type for f in _dc_fields(Sample)}
    out: List[Sample] = []
    with open(path, "r", newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            kwargs = {}
            for key, val in row.items():
                if key in hints:
                    kwargs[key] = _csv_coerce_value(val, hints[key])
            out.append(Sample(**kwargs))
    return out

# ---------------------------------------------------------------------------
class BetaFeedbackDialog(QDialog):
    """0.2.33/0.2.34: Beta-Tester-Formular fuer Bugs und Aenderungswuensche.

    Empfohlener Weg (0.2.34): 'Per E-Mail senden' - oeffnet das Mail-Programm
    mit einer fertig ausgefuellten E-Mail an den Entwickler (Betreff + Text
    inkl. Version und optionalem Log-Auszug). Nur noch 'Senden' klicken.
    Der komplette Text steht zusaetzlich in der Zwischenablage, falls das
    Mail-Programm den langen Text abschneidet.

    Alternative 1: 'In GitHub oeffnen' - vor-ausgefuelltes Issue im Browser.

    Alternative 2: 'Kopieren & speichern' - legt den Text in die
    Zwischenablage und als Datei unter Dokumente\\PitBoss R3E\\feedback\\ ab,
    der Ordner oeffnet sich direkt zum Weitergeben (Mail/Discord).
    """
    FEEDBACK_EMAIL = "pfoetiman76@hotmail.com"  # 0.2.34: Empfänger für Beta-Feedback

    CATEGORIES = (
        "Bug / Fehler",
        "Änderungswunsch",
        "Frage / Unklarheit",
    )

    def __init__(self, main, parent=None):
        super().__init__(parent or main)
        self.main = main
        self.setWindowTitle("Beta-Feedback: Bug oder Änderungswunsch")
        self.setMinimumWidth(560)
        lay = QVBoxLayout(self)

        lay.addWidget(QLabel("Kategorie:"))
        self.combo_cat = QComboBox()
        self.combo_cat.addItems(list(self.CATEGORIES))
        lay.addWidget(self.combo_cat)

        lay.addWidget(QLabel("Kurzer Titel (wird die Issue-Überschrift):"))
        self.edit_title = QLineEdit()
        self.edit_title.setPlaceholderText("z. B. 'Report wird nicht gespeichert' oder 'Wunsch: Tastenkürzel für X'")
        lay.addWidget(self.edit_title)

        lay.addWidget(QLabel("Beschreibung – was ist passiert, was hast du erwartet, wie kann man es nachstellen?"))
        self.edit_desc = QTextEdit()
        self.edit_desc.setPlaceholderText("Je mehr Details (Strecke, Fahrzeug, was du gerade getan hast), desto leichter lässt es sich fixen.")
        lay.addWidget(self.edit_desc)

        self.chk_log = QCheckBox("Version + Log-Auszug (letzte 30 Zeilen) automatisch anhängen")
        self.chk_log.setChecked(True)
        lay.addWidget(self.chk_log)

        hint = QLabel("Empfohlen: 'Per E-Mail senden' – es öffnet sich dein Mail-Programm mit fertig ausgefüllter E-Mail, nur noch 'Senden' klicken. Alternativ 'In GitHub öffnen' (braucht GitHub-Account) oder 'Kopieren & speichern' für eine Feedback-Datei.")
        hint.setWordWrap(True)
        lay.addWidget(hint)

        self.btn_email = QPushButton("Per E-Mail senden (empfohlen)")
        self.btn_email.clicked.connect(self._open_email)
        self.btn_github = QPushButton("In GitHub öffnen")
        self.btn_github.clicked.connect(self._open_github)
        self.btn_copy = QPushButton("Kopieren & als Datei speichern (offline)")
        self.btn_copy.clicked.connect(self._copy_and_save)
        self.btn_close = QPushButton("Schließen")
        self.btn_close.clicked.connect(self.reject)
        bb = QHBoxLayout()
        bb.addWidget(self.btn_email)
        bb.addWidget(self.btn_github)
        bb.addWidget(self.btn_copy)
        bb.addStretch(1)
        bb.addWidget(self.btn_close)
        lay.addLayout(bb)

    def feedback_text(self):
        from urllib.parse import quote as _quote  # noqa: F401 (siehe _open_github)
        cat = self.combo_cat.currentText()
        title = self.edit_title.text().strip()
        desc = self.edit_desc.toPlainText().strip()
        lines = [
            f"**Kategorie:** {cat}",
            f"**PitBoss R3E Version:** {APP_VERSION}",
        ]
        try:
            if getattr(self.main, "recording_signature", None):
                lines.append(f"**Zuletzt gefahren:** {self.main.sample_vehicle_label(self.main.recording_signature)}")
        except Exception:
            pass
        lines += ["", "**Beschreibung:**", desc or "(keine Beschreibung eingegeben)", ""]
        if self.chk_log.isChecked():
            try:
                log_txt = self.main.log.toPlainText().strip().splitlines()
                tail = "\n".join(log_txt[-30:]) if log_txt else "(Log leer)"
            except Exception:
                tail = "(Log nicht verfügbar)"
            lines += ["**Log-Auszug (letzte 30 Zeilen):**", "```", tail, "```", ""]
        return title, "\n".join(lines)

    def _open_email(self):
        """0.2.34: Standard-Mail-Programm mit fertig ausgefuellter Feedback-
        E-Mail oeffnen. Der Text liegt zusaetzlich in der Zwischenablage,
        falls mailto den langen Body (Log-Auszug) abschneidet."""
        from urllib.parse import quote as _quote
        title, body = self.feedback_text()
        if not title:
            QMessageBox.information(self, "Beta-Feedback", "Bitte vorher einen kurzen Titel eingeben.")
            return
        try:
            QApplication.clipboard().setText(body)
        except Exception:
            pass
        subject = f"[PitBoss R3E {APP_VERSION}] {self.combo_cat.currentText()}: {title}"
        # mailto-Bodies sind praktisch auf ~2000 Zeichen begrenzt: Log-Auszug
        # fuer die Mail kuerzen, voller Text steht ja in der Zwischenablage.
        mail_body = body
        if len(mail_body) > 1800:
            mail_body = mail_body[:1800] + "\n\n[... gekürzt – vollständiger Text liegt in der Zwischenablage und in der Log-Datei]"
        url = ("mailto:" + self.FEEDBACK_EMAIL
               + "?subject=" + _quote(subject)
               + "&body=" + _quote(mail_body))
        QDesktopServices.openUrl(QUrl(url))
        self.main.log.append("Beta-Feedback: E-Mail an " + self.FEEDBACK_EMAIL + " vorbereitet (Kategorie: " + self.combo_cat.currentText() + ", voller Text in der Zwischenablage).")

    def _open_github(self):
        from urllib.parse import quote as _quote
        title, body = self.feedback_text()
        if not title:
            QMessageBox.information(self, "Beta-Feedback", "Bitte vorher einen kurzen Titel eingeben.")
            return
        url = ("https://github.com/Pfoetiman76/pitboss-r3e/issues/new"
               "?title=" + _quote(title) + "&body=" + _quote(body) + "&labels=beta-feedback")
        QDesktopServices.openUrl(QUrl(url))
        self.main.log.append("Beta-Feedback: GitHub-Issue im Browser geöffnet (Kategorie: " + self.combo_cat.currentText() + ").")

    def _copy_and_save(self):
        from urllib.parse import quote as _quote  # noqa: F401
        title, body = self.feedback_text()
        try:
            QApplication.clipboard().setText(body)
        except Exception:
            pass
        try:
            FEEDBACK_DIR.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            path = FEEDBACK_DIR / f"feedback_{stamp}.txt"
            path.write_text(body, encoding="utf-8")
            self.main.log.append(f"Beta-Feedback gespeichert (auch in der Zwischenablage): {path.resolve()}")
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(FEEDBACK_DIR.resolve())))
            QMessageBox.information(self, "Beta-Feedback", "Feedback-Datei gespeichert und Text in die Zwischenablage kopiert.\n\nDatei liegt in:\n" + str(FEEDBACK_DIR.resolve()))
        except Exception as e:
            QMessageBox.warning(self, "Beta-Feedback", f"Speichern fehlgeschlagen ({type(e).__name__}: {e}).\nDer Text liegt aber in der Zwischenablage.")


# ---------------------------------------------------------------------------
# 0.2.5: Frei belegbare Hotkey-Liste. Standard ist F6-F12 wie bisher; jede Aktion
# kann im Dialog "Hotkeys belegen ..." auf F1-F24 oder 0-9 geändert werden.
# Unter Windows laufen die Hotkeys weiterhin ueber das globale Tastatur-Polling
# (GetAsyncKeyState), damit sie auch funktionieren, waehrend RaceRoom im Fokus ist.
# ---------------------------------------------------------------------------
HOTKEY_ACTIONS = [
    ("tire_overlay", "Reifen-Overlay"),
    ("auto_bestlap", "Auto-Bestlap AN/AUS"),
    ("record", "Recording Start/Stop"),
    ("record_pause", "Recording Pause/Weiter"),
    ("snapshot", "Snapshot"),
    ("overlay", "Coach-Overlay"),
    ("live_coach", "Live-Coach"),
    ("brake_coach", "Kurven-Coach"),
    ("corner_overlay", "Kurven-Namen-Overlay"),
    ("vr_arrange", "VR: Overlays anordnen"),
    ("vr_recenter", "VR: Overlays zur Blickrichtung"),
]
DEFAULT_HOTKEYS = {
    "tire_overlay": "F6", "auto_bestlap": "F7", "record": "F8", "snapshot": "F9",
    "record_pause": "F3",
    "overlay": "F10", "live_coach": "F11", "brake_coach": "F12",
    "corner_overlay": "F5",
    "vr_arrange": "F4",
    "vr_recenter": "F2",
}
HOTKEY_ACTION_KEYS = [a for a, _label in HOTKEY_ACTIONS]
SUPPORTED_HOTKEY_KEYS = [f"F{i}" for i in range(1, 25)] + [str(d) for d in range(10)]


def hotkey_vk(key: str) -> Optional[int]:
    """0.2.5: Windows-Virtual-Key-Code fuer eine unterstuetzte Hotkey-Taste."""
    key = str(key or "").strip().upper()
    if key.startswith("F") and key[1:].isdigit():
        n = int(key[1:])
        if 1 <= n <= 24:
            return 0x70 + (n - 1)  # VK_F1..VK_F24
    if key.isdigit():
        return 0x30 + int(key)  # VK_0..VK_9
    return None


def load_hotkey_config() -> dict:
    """0.2.5: Hotkey-Belegung laden (ungueltige/fehlende Eintraege -> Standard)."""
    cfg = dict(DEFAULT_HOTKEYS)
    try:
        raw = _load_json_bak(HOTKEY_CONFIG_PATH)
    except Exception:
        raw = None
    if isinstance(raw, dict):
        for action in HOTKEY_ACTION_KEYS:
            key = str(raw.get(action, "")).strip().upper()
            if key in SUPPORTED_HOTKEY_KEYS:
                cfg[action] = key
    used = set()
    for action in HOTKEY_ACTION_KEYS:  # Doppelbelegungen aus alter Config entfernen
        if cfg[action] in used:
            cfg[action] = DEFAULT_HOTKEYS[action]
        used.add(cfg[action])
    return cfg


def save_hotkey_config(cfg: dict):
    """0.2.5: Hotkey-Belegung in Dokumente\\PitBoss R3E\\hotkeys.json speichern."""
    try:
        return _atomic_write_json(HOTKEY_CONFIG_PATH, cfg)
    except Exception:
        return False


def hotkey_summary(cfg: dict) -> str:
    """0.2.5: 'Aktion Taste'-Liste fuer Report/Log."""
    return " | ".join(f"{cfg.get(a, DEFAULT_HOTKEYS[a])} {label}" for a, label in HOTKEY_ACTIONS)


for _d in (EXPORT_DIR, REPORT_DIR, CSV_DIR, REFERENCE_DIR, PROFILE_ASSET_DIR, LOG_DIR):
    _d.mkdir(parents=True, exist_ok=True)
ASSET_DIR = APP_DIR / "assets"

# ---------------------------------------------------------------------------
# 0.2.0: Design im RaceRoom-Stil. Anthrazit/Schwarz, eckige Kanten, rote Akzente.
# Ein Template, zwei Paletten. Pfade zu den Pfeil-Icons werden absolut eingesetzt
# (relative url() hing vom Arbeitsverzeichnis ab).
# ---------------------------------------------------------------------------
RR_RED = "#e8212b"
_QSS_PALETTES = {
    "dark": {
        "BG": "#0c0c0e", "PANEL": "#131316", "PANEL2": "#1a1a1f", "INPUT": "#15151a",
        "LINE": "#26262c", "LINE2": "#34343c", "TEXT": "#f1f1f3", "MUTED": "#8f8f99",
        "BAR": "#101013", "HOVER": "#1c1c21", "ACC": RR_RED, "ACC_H": "#ff3a45", "ACC_D": "#a81119",
        "SCROLL": "#34343c", "ARROW": "arrow_down_light.svg", "ACC_TXT": "#ff5a63",
        "SEL": "rgba(232,33,43,0.85)",
        "BG1": "#3a1c21", "BG2": "#1d1c20", "BG3": "#111113", "TOPBAR": "rgba(8,8,10,0.55)",
        "CARD": "rgba(12,12,15,0.74)", "TILE_A": "rgba(44,44,49,0.90)", "TILE_B": "rgba(12,12,15,0.94)",
        "NAV": "rgba(52,51,56,0.92)", "NAV_TXT": "#d9d9de", "NAV_H": "rgba(80,79,86,0.96)",
        "NAV_ON": "#ffffff", "NAV_ON_TXT": "#101013",
        "BTN": "rgba(52,51,56,0.92)", "BTN_H": "rgba(80,79,86,0.96)", "BTN_B": "rgba(255,255,255,0.07)",
        "HERO_A": "#8a1219", "HERO_B": "#1b0f12",
    },
    "light": {
        "BG": "#ececef", "PANEL": "#ffffff", "PANEL2": "#f3f3f6", "INPUT": "#ffffff",
        "LINE": "#d4d4da", "LINE2": "#b9b9c2", "TEXT": "#16161a", "MUTED": "#666671",
        "BAR": "#ffffff", "HOVER": "#f0f0f4", "ACC": RR_RED, "ACC_H": "#ff3a45", "ACC_D": "#a81119",
        "SCROLL": "#c2c2cb", "ARROW": "arrow_down_dark.svg", "ACC_TXT": "#c4151f",
        "SEL": "rgba(232,33,43,0.85)",
        "BG1": "#f6f1f2", "BG2": "#e9e9ee", "BG3": "#dcdce2", "TOPBAR": "rgba(255,255,255,0.80)",
        "CARD": "rgba(255,255,255,0.88)", "TILE_A": "rgba(255,255,255,0.96)", "TILE_B": "rgba(238,238,243,0.96)",
        "NAV": "rgba(214,214,221,0.95)", "NAV_TXT": "#2a2a30", "NAV_H": "#c4c4cd",
        "NAV_ON": "#16161a", "NAV_ON_TXT": "#ffffff",
        "BTN": "#e4e4ea", "BTN_H": "#d4d4dc", "BTN_B": "#c9c9d2",
        "HERO_A": "#8a1219", "HERO_B": "#1b0f12",
    },
}

_QSS_TEMPLATE = """
QWidget { font-family: "Montserrat", "Segoe UI", "Inter", sans-serif; font-size: 13px; color: @TEXT@; }
QMainWindow, QWidget { background: @BG@; }
QWidget#rootBg { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 @BG1@, stop:0.5 @BG2@, stop:1 @BG3@); }
QWidget[plain="true"], QTabWidget, QStackedWidget, QTabBar { background: transparent; }
QLabel { background: transparent; color: @TEXT@; }
QFrame#topBar { background: @TOPBAR@; border: none; border-radius: 0; }
QFrame#navBar { background: transparent; border: none; }
QLabel#brandTitle { font-size: 19px; font-weight: 800; color: @TEXT@; background: transparent; }
QLabel#brandSub { font-size: 11px; color: @MUTED@; background: transparent; }
QLabel#connPill { background: @PANEL2@; border: 1px solid @LINE2@; border-radius: 2px; padding: 5px 12px; font-weight: 700; font-size: 12px; }
QLabel#connPill[state="on"] { border-color: #3fb950; color: #3fb950; }
QLabel#connPill[state="rec"] { border-color: @ACC@; color: @ACC_TXT@; }
QLabel#statusLine { color: @MUTED@; font-size: 12px; padding: 2px 2px 6px 2px; background: transparent; }
QLabel#sectionTitle { font-size: 11px; font-weight: 800; color: @MUTED@; background: transparent; padding-top: 6px; }
QLabel#hint { color: @MUTED@; font-size: 12px; background: transparent; }
QLabel#verLabel { color: @MUTED@; font-size: 11px; background: transparent; padding: 0 4px; }
QPushButton#navBtn { padding: 0 22px; min-height: 44px; max-height: 44px; border: none; border-radius: 0; background: @NAV@; color: @NAV_TXT@; font-weight: 600; font-size: 12px; }
QPushButton#navBtn:hover { background: @NAV_H@; color: @NAV_TXT@; }
QPushButton#navBtn:checked { background: @NAV_ON@; color: @NAV_ON_TXT@; }
QPushButton#navArrow { padding: 0; min-width: 40px; max-width: 40px; min-height: 44px; max-height: 44px; border: none; border-radius: 0; background: @NAV@; color: @NAV_TXT@; font-size: 20px; font-weight: 400; }
QPushButton#navArrow:hover { background: @NAV_H@; }
QPushButton#navArrow:disabled { background: transparent; color: @MUTED@; }
QTabWidget::pane { border: none; border-top: 1px solid @LINE@; background: transparent; top: -1px; }
QTabBar::tab { background: transparent; color: @MUTED@; padding: 9px 18px; margin-right: 2px; border: none; border-bottom: 2px solid transparent; font-weight: 700; }
QTabBar::tab:hover { color: @TEXT@; }
QTabBar::tab:selected { color: @TEXT@; border-bottom: 2px solid @ACC@; }
QGroupBox { border: 1px solid @BTN_B@; border-radius: 2px; margin-top: 14px; padding: 12px; font-weight: 700; background: @CARD@; }
QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 6px; color: @MUTED@; }
QPushButton { background: @BTN@; color: @TEXT@; border: 1px solid @BTN_B@; padding: 8px 16px; border-radius: 0; font-weight: 700; }
QPushButton:hover { border-color: @ACC@; background: @BTN_H@; }
QPushButton:pressed { background: @BG@; }
QPushButton:disabled { color: @MUTED@; background: @PANEL@; border-color: @LINE@; }
QPushButton#primary { background: @ACC@; color: #ffffff; border: 1px solid @ACC@; padding: 9px 20px; }
QPushButton#primary:hover { background: @ACC_H@; border-color: @ACC_H@; }
QPushButton#primary:pressed { background: @ACC_D@; }
QPushButton#recBtn { background: @ACC@; color: #ffffff; border: 1px solid @ACC@; padding: 9px 22px; font-size: 13px; font-weight: 800; }
QPushButton#recBtn:hover { background: @ACC_H@; border-color: @ACC_H@; }
QPushButton#recBtn[rec="true"] { background: @BG@; color: @ACC_TXT@; border: 2px solid @ACC@; padding: 8px 21px; }
QTextEdit, QLineEdit, QTableWidget, QComboBox, QSpinBox { background: @INPUT@; color: @TEXT@; border: 1px solid @LINE@; border-radius: 2px; selection-background-color: @ACC@; selection-color: #ffffff; }
QLineEdit:focus, QComboBox:focus, QTextEdit:focus, QSpinBox:focus { border: 1px solid @ACC@; }
QComboBox { padding: 3px 30px 3px 10px; min-height: 30px; }
QComboBox::drop-down { subcontrol-origin: padding; subcontrol-position: right center; width: 26px; border: none; border-left: 1px solid @LINE@; background: @PANEL2@; }
QComboBox::drop-down:hover { background: @ACC@; }
QComboBox::down-arrow { image: url(@ASSETS@/@ARROW@); width: 12px; height: 12px; }
QComboBox QAbstractItemView { background: @PANEL@; color: @TEXT@; selection-background-color: @ACC@; selection-color: #ffffff; outline: 0; border: 1px solid @LINE2@; padding: 2px; }
QSpinBox { min-height: 28px; padding: 2px 6px; }
QCheckBox::indicator { width: 16px; height: 16px; border: 1px solid @LINE2@; background: @INPUT@; border-radius: 2px; }
QCheckBox::indicator:checked { background: @ACC@; border-color: @ACC@; }
QTableWidget { gridline-color: @LINE@; alternate-background-color: @PANEL@; border-radius: 2px; }
QHeaderView::section { background: @PANEL2@; color: @MUTED@; padding: 7px 8px; border: none; border-bottom: 1px solid @LINE2@; font-weight: 700; }
QTableWidget::item:selected { background: @SEL@; color: #ffffff; }
QScrollBar:vertical { background: transparent; width: 9px; margin: 2px; }
QScrollBar::handle:vertical { background: @SCROLL@; border-radius: 2px; min-height: 30px; }
QScrollBar::handle:vertical:hover { background: @ACC@; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar:horizontal { background: transparent; height: 9px; margin: 2px; }
QScrollBar::handle:horizontal { background: @SCROLL@; border-radius: 2px; min-width: 30px; }
QScrollBar::handle:horizontal:hover { background: @ACC@; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }
QMenu { background: @PANEL@; color: @TEXT@; border: 1px solid @LINE2@; padding: 4px; }
QMenu::item { padding: 8px 24px; border-radius: 0; }
QMenu::item:selected { background: @ACC@; color: #ffffff; }
QMenu::separator { height: 1px; background: @LINE@; margin: 4px 8px; }
QToolButton { background: @BTN@; color: @TEXT@; border: 1px solid @BTN_B@; padding: 8px 14px; border-radius: 0; font-weight: 700; }
QToolButton:hover { border-color: @ACC@; background: @BTN_H@; }
QToolButton::menu-indicator { image: none; }
QToolTip { background: @PANEL@; color: @TEXT@; border: 1px solid @LINE2@; padding: 5px; }
QFrame#dashCard { background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 @TILE_A@, stop:1 @TILE_B@); border: 1px solid @BTN_B@; border-bottom: 2px solid @ACC@; border-radius: 0; }
QLabel#dashCardKey { color: @MUTED@; font-size: 11px; font-weight: 700; background: transparent; }
QLabel#dashCardVal { color: @TEXT@; font-size: 18px; font-weight: 800; background: transparent; }
QFrame#linkCard { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 @HERO_A@, stop:0.55 @HERO_B@, stop:1 @HERO_B@); border: 1px solid @BTN_B@; border-radius: 0; }
QFrame#linkCard:hover { border: 1px solid @ACC@; }
QLabel#linkCardTitle { color: #ffffff; font-size: 22px; font-weight: 800; background: transparent; }
QLabel#linkCardSub { color: #e6c9cc; font-size: 11px; font-weight: 700; background: transparent; }
QLabel#linkCardArrow { color: #ffffff; font-size: 26px; font-weight: 400; background: transparent; }
QLabel#accentValue { color: @ACC_TXT@; font-size: 15px; font-weight: 800; background: transparent; }
"""


def _build_qss(mode: str) -> str:
    pal = _QSS_PALETTES["light" if mode == "light" else "dark"]
    q = _QSS_TEMPLATE
    for k, v in pal.items():
        q = q.replace("@%s@" % k, v)
    return q.replace("@ASSETS@", ASSET_DIR.as_posix())


DARK_QSS = _build_qss("dark")
LIGHT_QSS = _build_qss("light")




def qt_message_filter(mode, context, message):
    """Suppress harmless Qt font warning seen on some Windows systems.
    Keeps all other Qt messages visible.
    """
    try:
        msg = str(message)
        if "QFont::setPointSize: Point size <= 0" in msg:
            return
        print(msg, file=sys.stderr)
    except Exception:
        pass


def dec(b) -> str:
    try:
        return bytes(b).split(b"\x00", 1)[0].decode("utf-8", errors="ignore").strip()
    except Exception:
        try:
            return bytes(b).split(b"\x00", 1)[0].decode("latin1", errors="ignore").strip()
        except Exception:
            return ""


def fnum(v, default=0.0) -> float:
    try:
        x = float(v)
        return x if math.isfinite(x) else default
    except Exception:
        return default



def fmt_lap_time(seconds: float, signed: bool = False) -> str:
    """Format absolute lap/sector times as [m]:ss.000, e.g. 1:54.321.
    For signed=True, keeps +/- in front of the formatted absolute value.
    """
    try:
        x = float(seconds)
    except Exception:
        return "-"
    if not math.isfinite(x) or x < -900:
        return "-"
    sign = ""
    if signed:
        if x > 0:
            sign = "+"
        elif x < 0:
            sign = "-"
        x = abs(x)
    elif x < 0:
        return "-"
    minutes = int(x // 60)
    rest = x - minutes * 60
    return f"{sign}{minutes}:{rest:06.3f}"




def parse_lap_time_to_seconds(text) -> float:
    """Accepts 3:33.177, 213.177, 03:33,177 or strings containing a lap time."""
    if text is None:
        return 0.0
    raw = str(text).strip().replace(',', '.')
    if not raw:
        return 0.0
    import re
    m = re.search(r'(\d{1,2})\s*[:;]\s*(\d{1,2}(?:\.\d{1,3})?)', raw)
    if m:
        return int(m.group(1)) * 60.0 + float(m.group(2))
    m = re.search(r'\b(\d{2,4}(?:\.\d{1,3})?)\b', raw)
    if m:
        val = float(m.group(1))
        return val if 20.0 <= val <= 1800.0 else 0.0
    return 0.0


def normalize_match_text(text: str) -> str:
    txt = (text or '').lower()
    keep = []
    for ch in txt:
        keep.append(ch if ch.isalnum() else ' ')
    return ' '.join(''.join(keep).split())

def grip_label_from_score(score: float) -> str:
    try:
        x = float(score)
    except Exception:
        x = 0.0
    if x >= 92:
        return "perfekt"
    if x >= 80:
        return "hoch"
    if x >= 60:
        return "mittel"
    return "niedrig"


# Vom Spiel (RaceRoom) gelieferte Temperaturfenster der Reifen; 0 = unbekannt -> feste Schwellen.
_TIRE_TEMP_WINDOW = {"cold": 0.0, "opt": 0.0, "hot": 0.0}


def set_tire_temp_window(cold: float, opt: float, hot: float) -> None:
    """Wird pro Live-Tick aus dem Sample gesetzt, damit alle Reifenfarben das echte Fenster des Autos nutzen."""
    try:
        cold, opt, hot = float(cold), float(opt), float(hot)
    except Exception:
        return
    if 0.0 < cold < hot:
        _TIRE_TEMP_WINDOW["cold"], _TIRE_TEMP_WINDOW["opt"], _TIRE_TEMP_WINDOW["hot"] = cold, opt, hot


def temp_color_for_tire(temp_c: float) -> QColor:
    try:
        t = float(temp_c)
    except Exception:
        t = 0.0
    if t <= 0:
        return QColor(70, 95, 120)
    cold, hot = _TIRE_TEMP_WINDOW["cold"], _TIRE_TEMP_WINDOW["hot"]
    if 0.0 < cold < hot:
        span = hot - cold
        if t < cold - 0.25 * span:
            return QColor(60, 160, 255)      # kalt / blau (wie RaceRoom-HUD)
        if t < cold:
            return QColor(90, 215, 215)      # Uebergang / tuerkis
        if t <= hot:
            return QColor(60, 215, 90)       # im Fenster / gruen
        if t <= hot + 0.25 * span:
            return QColor(255, 165, 40)      # warm / orange
        return QColor(240, 55, 45)           # heiss / rot
    if t < 55:
        return QColor(60, 160, 255)      # kalt / blau
    if t < 70:
        return QColor(90, 215, 215)      # Übergang / türkis
    if t <= 95:
        return QColor(60, 215, 90)       # optimal / grün
    if t <= 110:
        return QColor(255, 165, 40)      # warm / orange
    return QColor(240, 55, 45)           # heiß / rot

def infer_vehicle_class(vehicle_class: str, vehicle_name: str = "", vehicle_model: str = "") -> str:
    """RaceRoom liefert die Klasse als Klartext (z. B. "GTR 3", "DTM 2023", "Group C") -
    wird unveraendert uebernommen. ABS/Non-ABS entscheidet NICHT die Klasse, sondern Sample.abs_on."""
    return (vehicle_class or "Unbekannt").strip() or "Unbekannt"


# 0.5.9.21: Breites Tier-Format der "Ohne Speed's - RaceRoom laptimes"-Tabelle
# (eine Zeile pro Strecke/Klasse mit 8 Skill-Tier-Zeitspalten: Alien, Competitive,
# Good x2, Midpack x2, Tail-ender, Offline). Ergaenzt den bestehenden flachen
# Personal-Reference-Parser additiv, ersetzt ihn nicht.


def safe_filename_part(text: str) -> str:
    cleaned = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in (text or "").strip())
    return cleaned.strip("_") or "unknown"


@dataclass
class Sample:
    timestamp: str
    game_version: int
    track: str
    player_name: str
    active_vehicles: int
    player_idx: int
    player_has_vehicle: bool
    telem_id: int
    scoring_id: int
    vehicle_name: str
    vehicle_model: str
    vehicle_class: str
    speed_kmh: float
    gear: int
    rpm: float
    fuel_l: float
    fuel_capacity_l: float
    throttle: float
    brake: float
    steering: float
    pos_x: float
    pos_y: float
    pos_z: float
    lap_number: int
    completed_laps: int
    lap_dist_m: float
    current_lap_time: float
    last_lap_time: float
    best_lap_time: float
    lap_invalidated: bool
    in_pits: bool
    place: int
    tire_fl_pressure_kpa: float = 0.0
    tire_fr_pressure_kpa: float = 0.0
    tire_rl_pressure_kpa: float = 0.0
    tire_rr_pressure_kpa: float = 0.0
    tire_fl_temp_l_c: float = 0.0
    tire_fl_temp_c_c: float = 0.0
    tire_fl_temp_r_c: float = 0.0
    tire_fr_temp_l_c: float = 0.0
    tire_fr_temp_c_c: float = 0.0
    tire_fr_temp_r_c: float = 0.0
    tire_rl_temp_l_c: float = 0.0
    tire_rl_temp_c_c: float = 0.0
    tire_rl_temp_r_c: float = 0.0
    tire_rr_temp_l_c: float = 0.0
    tire_rr_temp_c_c: float = 0.0
    tire_rr_temp_r_c: float = 0.0
    tire_fl_carcass_c: float = 0.0
    tire_fr_carcass_c: float = 0.0
    tire_rl_carcass_c: float = 0.0
    tire_rr_carcass_c: float = 0.0
    tire_fl_wear_pct: float = 0.0
    tire_fr_wear_pct: float = 0.0
    tire_rl_wear_pct: float = 0.0
    tire_rr_wear_pct: float = 0.0
    tire_fl_flat: bool = False
    tire_fr_flat: bool = False
    tire_rl_flat: bool = False
    tire_rr_flat: bool = False
    tire_fl_grip_fract: float = 0.0
    tire_fr_grip_fract: float = 0.0
    tire_rl_grip_fract: float = 0.0
    tire_rr_grip_fract: float = 0.0
    accel_lat_ms2: float = 0.0
    accel_long_ms2: float = 0.0
    session_type: int = 0  # 0.4.8.8: mSession (0 testday,1-4 practice,5-8 qual,9 warmup,10-13 race)
    path_lateral_m: float = 0.0  # 0.4.8.9: seitlicher Abstand zur (groben) Mittellinie
    track_edge_m: float = 0.0    # 0.4.8.9: Streckenrand auf der Fahrzeugseite
    session_remaining_s: float = 0.0
    session_current_et: float = 0.0     # 0.4.9.5
    session_end_et: float = 0.0
    sector_index: int = 0            # 0.4.9.0: mSector (0=S3, 1=S1, 2=S2)
    cur_sector1_s: float = 0.0
    cur_sector2_s: float = 0.0
    last_sector1_s: float = 0.0
    last_sector2_s: float = 0.0
    best_sector1_s: float = 0.0
    best_sector2_s: float = 0.0
    brake_fl_temp_raw: float = 0.0   # 0.4.9.0: brake_temp roh (K oder C, Erkennung im Overlay)
    brake_fr_temp_raw: float = 0.0
    brake_rl_temp_raw: float = 0.0
    brake_rr_temp_raw: float = 0.0
    max_rpm: float = 0.0             # 0.4.9.0
    virtual_energy: float = 0.0
    ffb_torque: float = 0.0          # 0.4.9.0: generic.FFBTorque
    steering_shaft_torque: float = 0.0
    pit_state: int = 0               # 0.4.9.1: 0 keine,1 angefordert,2 Einfahrt,3 steht,4 Ausfahrt
    speed_limiter: bool = False
    num_pitstops: int = 0
    gap_ahead_s: float = 0.0         # 0.4.9.1: Abstand nach vorn
    gap_behind_s: float = 0.0
    gap_leader_s: float = 0.0
    laps_behind_next: int = 0
    laps_behind_leader: int = 0
    rear_brake_bias: float = 0.0     # 0.4.9.1
    brake_fl_pressure: float = 0.0
    brake_fr_pressure: float = 0.0
    brake_rl_pressure: float = 0.0
    brake_rr_pressure: float = 0.0
    tire_fl_slip_ms: float = 0.0
    tire_fr_slip_ms: float = 0.0
    tire_rl_slip_ms: float = 0.0
    tire_rr_slip_ms: float = 0.0
    # 0.4.7.1: Roh-Fahrereingabe (unfiltered) fuer das Pedal-Input-Overlay
    input_throttle: float = 0.0
    input_brake: float = 0.0
    input_clutch: float = 0.0
    input_steering: float = 0.0  # 0.4.7.1: Roh-Lenkeingabe (-1..1) fuer Pedal-/Lenk-Trace
    opponents: tuple = ()  # 0.4.9.9 Spotter: ((mID, x, z, in_pits), ...) Weltkoordinaten
    opponents_behind: tuple = ()  # 0.5.1.0 Ueberholalarm: ((place, driver, vclass, dist_m), ...)
    game_phase: int = 0            # 0.5.1.0 Flaggen
    yellow_flag_state: int = 0
    player_flag: int = 0
    abs_on: bool = False              # RaceRoom: aid_settings.abs >= 1 (ABS an bzw. aktiv)
    dmg_engine_pct: float = -1.0      # RaceRoom car_damage als Schaden in % (-1 = nicht verfuegbar)
    dmg_transmission_pct: float = -1.0
    dmg_aero_pct: float = -1.0
    dmg_suspension_pct: float = -1.0
    tire_temp_cold_c: float = 0.0     # vom Spiel gelieferte Reifen-Temperaturfenster (0 = unbekannt)
    tire_temp_opt_c: float = 0.0
    tire_temp_hot_c: float = 0.0
    pit_window_status: int = -1       # RaceRoom: 0 aus, 1 zu, 2 offen, 3 Stopp laeuft, 4 erledigt
    pit_elapsed_s: float = -1.0
    pit_total_s: float = -1.0
    track_length_m: float = 0.0       # 0.2.9: layout_length aus dem Spiel (0 = unbekannt)
    layout_id: int = 0                   # 0.2.38: Layout-ID aus dem Spiel fuer echte Kurvennamen
    sector_bounds_m: tuple = ()       # 0.2.9: offizielle innere Sektorgrenzen in m (S1-Ende, S2-Ende); leer = unbekannt
    # 0.2.20: zusaetzliche Telemetrie-Kanaele (Reader -> Sample -> CSV)
    g_force_lat: float = 0.0          # 0.2.20: Quer-G-Kraft (mLocalGForce.x)
    g_force_long: float = 0.0          # 0.2.20: Laengs-G-Kraft (mLocalGForce.z)
    heading_deg: float = 0.0           # 0.2.20: Fahrtrichtung in Grad (Gierrate-Yaw)
    velocity_lat_ms: float = 0.0       # 0.2.20: seitliche Geschwindigkeit m/s
    velocity_long_ms: float = 0.0      # 0.2.20: laengs Geschwindigkeit m/s (Vorzeichen)
    engine_torque_nm: float = 0.0      # 0.2.20: Motordrehmoment Nm
    tc_on: bool = False                # 0.2.20: Traktionskontrolle aktiv (aid_settings.tc >= 1)
    esp_on: bool = False               # 0.2.20: ESP aktiv (aid_settings.esp >= 1)




@dataclass
class LapSummary:
    lap_number: int
    samples: int
    valid_samples: int
    start_m: float
    end_m: float
    coverage_m: float
    duration_s: float
    min_speed: float
    max_speed: float
    avg_speed: float
    max_brake: float
    avg_throttle: float
    fuel_start_l: float
    fuel_end_l: float
    fuel_used_l: float
    invalidated: bool
    in_pits: bool
    has_standstill: bool
    is_complete: bool
    is_clean: bool
    reason: str


@dataclass
class SegmentSummary:
    lap_number: int
    start_m: int
    end_m: int
    samples: int
    seg_time_s: float
    avg_speed: float
    min_speed: float
    max_speed: float
    max_brake: float
    avg_throttle: float
    gear_common: str


@dataclass
class SegmentDelta:
    start_m: int
    end_m: int
    compare_lap: int
    reference_lap: int
    cmp_time_s: float
    ref_time_s: float
    delta_s: float
    cmp_avg_speed: float
    ref_avg_speed: float
    speed_delta: float
    cmp_max_brake: float
    ref_max_brake: float
    brake_delta: float
    cmp_avg_throttle: float
    ref_avg_throttle: float
    throttle_delta: float
    hint: str


def _load_overlay_sizes():
    """0.4.9.8: gemerkte Overlay-Groessen (pro Klasse) laden.
    0.4.4.2: Ist die Datei beschaedigt (z. B. Absturz/Update-Beenden mitten im
    Schreibvorgang), wird die automatisch gepflegte Sicherungskopie
    overlay_sizes.json.bak verwendet - Positionen/Modi gehen nicht verloren."""
    try:
        with open(OVERLAY_SIZES_PATH, "r", encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        pass
    try:
        with open(str(OVERLAY_SIZES_PATH) + ".bak", "r", encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


_OVERLAY_SIZES = None


def _persist_overlay_sizes():
    """0.4.4.2: overlay_sizes.json ATOMAR schreiben (tmp + os.replace) und
    vorher die letzte gueltige Fassung als .bak sichern. Die Datei wird sehr
    haeufig geschrieben (Autosave alle 5 s, Umschaltungen, Groessen); ein
    unterbrochener Schreibvorgang durch Update/Absturz/Stromausfall kann sie
    sonst beschaedigen und alle Overlay-Positionen vernichten."""
    global _OVERLAY_SIZES
    if _OVERLAY_SIZES is None:
        return
    try:
        EXPORT_DIR.mkdir(parents=True, exist_ok=True)
        try:
            if OVERLAY_SIZES_PATH.exists():
                import shutil
                shutil.copy2(OVERLAY_SIZES_PATH, str(OVERLAY_SIZES_PATH) + ".bak")
        except Exception:
            pass
        tmp = str(OVERLAY_SIZES_PATH) + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(_OVERLAY_SIZES, f, indent=2)
        os.replace(tmp, OVERLAY_SIZES_PATH)
    except Exception:
        pass


def _remember_overlay_size(widget):
    global _OVERLAY_SIZES
    # 0.4.9.8: Erst speichern, wenn die gemerkte Groesse angewendet wurde - sonst
    # ueberschreibt das resizeEvent beim Anzeigen die Datei mit der Standardgroesse.
    if not getattr(widget, "_size_restored", False):
        return
    if _OVERLAY_SIZES is None:
        _OVERLAY_SIZES = _load_overlay_sizes()
    try:
        _OVERLAY_SIZES[type(widget).__name__] = [int(widget.width()), int(widget.height())]
        # 0.2.42: Skalierung + Deckkraft pro Overlay mit merken
        _OVERLAY_SIZES[type(widget).__name__ + ":scale"] = round(float(getattr(widget, "ov_scale", 1.0)), 3)
        _OVERLAY_SIZES[type(widget).__name__ + ":opacity"] = round(float(getattr(widget, "ov_opacity", 1.0)), 3)
        _persist_overlay_sizes()  # 0.4.4.2: atomar + .bak
    except Exception:
        pass


def _remember_overlay_state(widget):
    """0.2.42: Deckkraft/Skalierung sofort speichern (auch ohne resize)."""
    global _OVERLAY_SIZES
    try:
        if _OVERLAY_SIZES is None:
            _OVERLAY_SIZES = _load_overlay_sizes()
        _OVERLAY_SIZES[type(widget).__name__ + ":scale"] = round(float(getattr(widget, "ov_scale", 1.0)), 3)
        _OVERLAY_SIZES[type(widget).__name__ + ":opacity"] = round(float(getattr(widget, "ov_opacity", 1.0)), 3)
        _persist_overlay_sizes()  # 0.4.4.2: atomar + .bak
    except Exception:
        pass


def _save_open_overlays(widgets):
    """0.3.1.0: Beim Schliessen der App merken, welche Overlays offen waren
    und wo sie standen. Groesse/Skalierung/Deckkraft werden bereits laufend
    ueber _remember_overlay_size/_remember_overlay_state gespeichert.
    0.4.3.3: 'Nur VR'-Overlays sind am Monitor versteckt, aber trotzdem offen -
    sie werden jetzt genauso gesichert (Marcels Meldung: Overlays nach Neustart
    weg, obwohl der Modus VR/beides gespeichert ist)."""
    global _OVERLAY_SIZES
    try:
        if _OVERLAY_SIZES is None:
            _OVERLAY_SIZES = _load_overlay_sizes()
        try:
            _vronly = vr_overlay.vronly_classes(vr_overlay.load_config(VR_CONFIG_PATH))
        except Exception:
            _vronly = set()
        names = []
        for w in widgets:
            try:
                # 0.4.3.3: offen = am Monitor sichtbar ODER 'Nur VR'
                # (verstecktes Fenster wird trotzdem in die VR gespiegelt).
                # Pit-Tafel, die nur gerade automatisch versteckt wurde,
                # bleibt ebenfalls offen.
                _open = w.isVisible() or (
                    type(w).__name__ in _vronly
                    and not getattr(w, "_pit_auto_hidden", False))
                if not _open:
                    continue
                names.append(type(w).__name__)
                # 0.4.4.1: Position nur merken, wenn das Overlay seine
                # gespeicherte Position schon wiederhergestellt hat
                # (_pos_restored, gesetzt in _restore_overlay_size). Sonst
                # wuerde z. B. das Sitzungs-Sichern beim App-Start die
                # gespeicherte Position mit der Fenster-Standardposition
                # ueberschreiben (Marcels Meldung: Positionen weg).
                if getattr(w, "_pos_restored", False):
                    _OVERLAY_SIZES[type(w).__name__ + ":pos"] = [int(w.x()), int(w.y())]
            except Exception:
                pass
        _OVERLAY_SIZES["open"] = names
        _persist_overlay_sizes()  # 0.4.4.2: atomar + .bak
    except Exception:
        pass


def _restore_overlay_size(widget):
    global _OVERLAY_SIZES
    if getattr(widget, "_size_restored", False):
        return
    widget._size_restored = True
    if _OVERLAY_SIZES is None:
        _OVERLAY_SIZES = _load_overlay_sizes()
    try:
        wh = _OVERLAY_SIZES.get(type(widget).__name__)
        if wh and len(wh) == 2:
            w = max(int(wh[0]), widget.minimumWidth())
            h = max(int(wh[1]), widget.minimumHeight())
            widget.resize(w, h)
        # 0.2.42: gemerkte Skalierung/Deckkraft wiederherstellen (Reihenfolge:
        # erst Groesse, dann ov_scale - die gemerkte Groesse enthaelt bereits den Faktor)
        try:
            sc = _OVERLAY_SIZES.get(type(widget).__name__ + ":scale")
            sc = max(0.5, min(2.5, float(sc))) if sc else 1.0
        except Exception:
            sc = 1.0
        widget.ov_scale = sc
        if sc != 1.0:
            widget._ov_base_size = (max(10.0, widget.width() / sc), max(10.0, widget.height() / sc))
        # 0.3.1.0: Deckkraft-Standard fuer neue Overlays = 0 % (komplett
        # transparenter Hintergrund); gespeicherte Werte haben Vorrang.
        op = _OVERLAY_SIZES.get(type(widget).__name__ + ":opacity")
        try:
            widget.ov_opacity = max(0.0, min(1.0, float(op))) if op is not None else 0.0
        except Exception:
            widget.ov_opacity = 0.0
        # 0.3.1.0: Das Reifen-Overlay hat eine eigene Skalierungs-Logik
        # (ui_scale steuert die Reifen-Bausteine mit) - den gemerkten Faktor
        # dort anwenden statt des generischen resize oben.
        if type(widget).__name__ == "TireOverlayWindow":
            try:
                widget.set_ui_scale(sc)
            except Exception:
                pass
        # 0.3.1.0: gemerkte Fensterposition wiederherstellen (mit Plausibilitaets-
        # Pruefung gegen den Bildschirm, damit ein Overlay nicht ausserhalb der
        # sichtbaren Flaeche landet, wenn z. B. ein zweiter Monitor fehlt).
        pos = _OVERLAY_SIZES.get(type(widget).__name__ + ":pos")
        if pos and len(pos) == 2:
            try:
                # 0.4.4.1: Mehr-Monitor-faehig - befindet sich die gespeicherte
                # Position auf IRGENDEINEM angeschlossenen Bildschirm, wird sie
                # unangetastet uebernommen (vorher wurde alles auf den
                # Hauptbildschirm gezwungen). Nur bei Positionen ausserhalb
                # aller Bildschirme (z. B. abgezogener Zweitmonitor) wird auf
                # den Hauptbildschirm zurueckgeklammert.
                _x, _y = int(pos[0]), int(pos[1])
                _ok = False
                for _scr in QApplication.screens():
                    _g = _scr.availableGeometry()
                    if _g.left() <= _x and _x <= _g.right() - widget.width() \
                       and _g.top() <= _y and _y <= _g.bottom() - 40:
                        _ok = True
                        break
                if _ok:
                    widget.move(_x, _y)
                else:
                    screen = QApplication.primaryScreen().availableGeometry()
                    x = max(screen.left(), min(_x, screen.right() - widget.width()))
                    y = max(screen.top(), min(_y, screen.bottom() - 40))
                    widget.move(x, y)
            except Exception:
                pass
        # 0.2.47: Die gemerkte Deckkraft wirkt im Hintergrund (Alpha), nicht mehr
        # als Fenster-Deckkraft - ein setWindowOpacity entfaellt hier. Beim naechsten
        # paintEvent fliesst ov_opacity automatisch in _bg()/_panel() ein.
    except Exception:
        pass
    finally:
        # 0.4.4.1: Signal an _save_open_overlays - das Overlay ist platziert,
        # ab jetzt darf seine Position gesichert werden.
        widget._pos_restored = True



_FIT_CACHE = {}


def _fit_font(text, max_w, max_h, start_pt, bold=True, family="Segoe UI", min_pt=7.0):
    """0.2.0: groesste Schrift <= start_pt, die in max_w x max_h passt. Gecacht nach
    (Breite, Hoehe, Start, Textlaenge), damit Overlays mit 20 Hz nicht jedes Mal suchen."""
    key = (int(max_w), int(max_h), float(start_pt), len(text), bold, family)
    f = _FIT_CACHE.get(key)
    if f is not None:
        return QFont(f)
    f = QFont(family); f.setBold(bold)
    pt = float(start_pt)
    while pt > min_pt:
        f.setPointSizeF(pt)
        fm = QFontMetricsF(f)
        if fm.horizontalAdvance(text) <= max_w and fm.height() <= max_h:
            break
        pt -= 0.5
    f.setPointSizeF(max(min_pt, pt))
    if len(_FIT_CACHE) > 256:
        _FIT_CACHE.clear()
    _FIT_CACHE[key] = QFont(f)
    return f


class OverlayStyleMixin:
    """0.4.9.1: gemeinsames Erscheinungsbild aller Overlays.
    Drei Modi: 'transparent' (durchscheinend wie bisher das Reifen-Overlay),
    'dark' und 'light' (deckend, passend zum App-Theme). Die Fensterflagge
    WA_TranslucentBackground bleibt immer gesetzt - deckend wird ueber den
    Alpha-Wert gemalt, damit das Fenster nie neu erzeugt werden muss.
    Semantische Farben (gruen/gelb/rot) bleiben in allen Modi gleich."""

    def apply_overlay_style(self, mode):
        self.overlay_style = mode if mode in ("transparent", "dark", "light") else "transparent"
        try:
            self._restyle()
        except Exception:
            pass
        # 0.4.9.6: an Kind-Widgets weiterreichen (z.B. die Reifengrafiken)
        try:
            for child in self.findChildren(QWidget):
                if child is not self and hasattr(child, "apply_overlay_style"):
                    child.overlay_style = self.overlay_style
                    try:
                        child._restyle()
                    except Exception:
                        pass
                    child.update()
        except Exception:
            pass
        self.update()

    def _restyle(self):
        """Von QSS-basierten Overlays ueberschrieben."""
        return None

    def _st(self):
        return getattr(self, "overlay_style", "transparent")

    def _ovop(self):
        """0.2.47/0.3.1.0: Deckkraft-Faktor NUR fuer Hintergrund-Flaechen. Die Schrift und
        die Graphiken bleiben immer voll deckend und lesbar. Seit 0.3.1.0 gilt das
        auch fuer das Reifen-Overlay (kein setWindowOpacity mehr), und 0.0 ist
        erlaubt: komplett durchscheinender Hintergrund als Standard."""
        try:
            # 0.3.1.0: Default 0.0 (komplett transparent) fuer neue Overlays;
            # gespeicherte Werte stellen ueber _restore_overlay_size die
            # zuletzt gewaehlte Deckkraft wieder her.
            return max(0.0, min(1.0, float(getattr(self, "ov_opacity", 0.0))))
        except Exception:
            return 1.0

    def _bg(self):
        s = self._st()
        if s == "light":
            return QColor(250, 250, 252, int(255 * self._ovop()))
        if s == "dark":
            return QColor(12, 12, 14, int(255 * self._ovop()))
        return QColor(12, 12, 14, int(222 * self._ovop()))

    def _panel(self):
        s = self._st()
        if s == "light":
            return QColor(255, 255, 255, int(255 * self._ovop()))
        if s == "dark":
            return QColor(24, 24, 28, int(255 * self._ovop()))
        return QColor(24, 24, 28, int(225 * self._ovop()))

    def _fg(self):
        return QColor("#16161a") if self._st() == "light" else QColor("#ffffff")

    def _muted(self):
        # 0.3.1.0: Sekundaer-Text nicht mehr grau, sondern weiss (Nutzer-Wunsch);
        # Akzent-/Statusfarben bleiben unveraendert. Der helle Stil behaltet sein
        # dunkles Grau, weiss waere auf weissem Grund unlesbar.
        return QColor("#666671") if self._st() == "light" else QColor("#ffffff")

    def _border(self):
        return QColor("#d4d4da") if self._st() == "light" else QColor("#2c2c33")

    def _trackcol(self):
        return QColor(226, 226, 231) if self._st() == "light" else QColor(38, 38, 44)

    def _paint_frame(self, p, w, h, accent=True):
        """0.2.3: Rahmen im Stil des RaceRoom-HUDs: keine Kontur, kein Akzentbalken, nur eine
        dezente dunkle Flaeche. 'transparent' (Standard) = weicher Verlauf links->rechts, damit
        die Strecke durchscheint; 'dark'/'light' = deckend mit feiner Kontur. (accent bleibt
        aus Kompatibilitaet in der Signatur, wird nicht mehr gezeichnet.)"""
        p.save()
        p.setRenderHint(QPainter.Antialiasing, True)
        st = self._st()
        if st == "transparent":
            # 0.2.47: Der Deckkraft-Regler steuert jetzt den Hintergrund (Alpha
            # der Flaeche), nicht mehr die komplette Fenster-Deckkraft. Bei
            # niedrigem Wert bleibt der vollstaendig durchscheinende Look aus
            # 0.2.43 erhalten, bei 100 % gibt es den gut lesbaren dunklen
            # Hintergrund zurueck. Die Schrift bleibt in jedem Fall voll deckend.
            p.setPen(Qt.NoPen); p.setBrush(self._bg())
            p.drawRect(QRectF(0, 0, w, h))
        else:
            p.setPen(QPen(self._border(), 1)); p.setBrush(self._bg())
            p.drawRect(QRectF(0.5, 0.5, w - 1.0, h - 1.0))
        p.restore()

    def _draw_title(self, p, rect, text):
        """0.2.3: Titel wie im Spiel: weiss, fett, Versalien, leicht gesperrt."""
        p.save()
        f = QFont(); f.setPointSizeF(9.5); f.setBold(True); f.setLetterSpacing(QFont.AbsoluteSpacing, 1.2)
        p.setFont(f); p.setPen(self._fg())
        p.drawText(rect, Qt.AlignLeft | Qt.AlignVCenter, str(text).upper())
        p.restore()

    def _kv_row(self, p, w, y, key, val, color=None, left=10, right=12, h=16):
        """0.2.3: Zeile wie im Boxenstopp-Menue des Spiels: Beschriftung links (Versalien, grau),
        Wert rechts (weiss, fett)."""
        p.save()
        fk = QFont(); fk.setPointSizeF(8); fk.setBold(True); fk.setLetterSpacing(QFont.AbsoluteSpacing, 0.9)
        p.setFont(fk); p.setPen(self._muted())
        p.drawText(QRectF(left, y, w - left - right, h), Qt.AlignVCenter | Qt.AlignLeft, str(key).upper())
        fx = QFont(); fx.setPointSizeF(10); fx.setBold(True); p.setFont(fx)
        p.setPen(color or self._fg())
        p.drawText(QRectF(left, y, w - left - right, h), Qt.AlignVCenter | Qt.AlignRight, str(val))
        p.restore()

    def _faint(self, alpha=50):
        """0.4.9.6: dezente Linien - im hellen Design dunkel statt weiss."""
        c = self._fg()
        return QColor(c.red(), c.green(), c.blue(), alpha)

    # ---- 0.2.42: Skalierung + Deckkraft fuer ALLE Overlays (Vorbild: Reifen-Overlay) ----
    def set_ui_scale(self, scale):
        # 0.4.2.10: Bereich erweitert 0.5..2.5 -> 0.3..3.0 (Marcels Wunsch:
        # manche Overlays waren zu eng begrenzt, Verkleinerung bis 30 % erlaubt).
        new = max(0.3, min(3.0, float(scale) or 1.0))
        self.ov_scale = new
        if not getattr(self, "_ov_base_size", None):
            self._ov_base_size = (self.width(), self.height())
        bw, bh = self._ov_base_size
        self.resize(int(bw * new), int(bh * new))
        try:
            _remember_overlay_state(self)
        except Exception:
            pass
        self.update()

    def set_ui_opacity(self, op):
        # 0.2.47: KEIN setWindowOpacity mehr - das blendete bisher Schrift und
        # Grafik mit ab. Die Deckkraft wirkt jetzt nur noch auf den Hintergrund
        # (siehe _bg/_panel/_paint_frame); der Inhalt bleibt voll lesbar.
        # 0.3.1.0: 0 % ist erlaubt (komplett durchscheinender Hintergrund)
        # und Werte liegen auf einem 5-%-Raster.
        v = max(0.0, min(1.0, float(op)))
        self.ov_opacity = round(v / 0.05) * 0.05
        try:
            _remember_overlay_state(self)
        except Exception:
            pass
        self.update()

    def _begin_paint(self):
        """QPainter mit Skalierung: Der Fensterinhalt (inkl. Schrift) waechst
        mit dem Faktor ov_scale mit, statt nur den Rahmen zu vergroessern."""
        p = QPainter(self)
        s = float(getattr(self, "ov_scale", 1.0) or 1.0)
        if abs(s - 1.0) > 1e-6:
            p.scale(s, s)
        return p

    def _lw(self):
        return self.width() / max(0.05, float(getattr(self, "ov_scale", 1.0) or 1.0))

    def _lh(self):
        return self.height() / max(0.05, float(getattr(self, "ov_scale", 1.0) or 1.0))

    def wheelEvent(self, event):
        d = event.angleDelta().y()
        if d == 0:
            return
        if event.modifiers() & Qt.AltModifier:
            # 0.2.44/0.2.47/0.3.1.0: Alt+Mausrad regelt die Deckkraft in 5-%-Schritten
            # (0 bis 100 %). Seit 0.2.47 steuert sie die Staerke des Hintergrunds;
            # die Schrift bleibt immer voll deckend.
            self.set_ui_opacity(float(getattr(self, "ov_opacity", 1.0)) + (0.05 if d > 0 else -0.05))
        else:
            self.set_ui_scale(float(getattr(self, "ov_scale", 1.0) or 1.0) + (0.1 if d > 0 else -0.1))
        event.accept()

    def _opacity_dialog(self):
        """0.2.44: feiner Deckkraft-Regler (Schieberegler) mit Live-Vorschau."""
        from PySide6.QtWidgets import QDialog, QVBoxLayout, QLabel, QSlider, QDialogButtonBox
        dlg = QDialog(self)
        dlg.setWindowTitle("Deckkraft")
        dlg.setModal(False)
        lay = QVBoxLayout(dlg)
        val = QLabel()
        lay.addWidget(val)
        sl = QSlider(Qt.Horizontal)
        # 0.3.1.0: 0 bis 100 % in 5-%-Schritten (Standard: komplett transparent).
        sl.setRange(0, 100)
        sl.setSingleStep(5)
        sl.setPageStep(25)
        sl.setValue(int(round(float(getattr(self, "ov_opacity", 1.0)) * 100)))
        def _apply(v):
            v = int(round(v / 5.0)) * 5  # 0.3.1.0: auf 5-%-Raster rasten
            val.setText(f"{v} %")
            self.set_ui_opacity(float(v) / 100.0)
        sl.valueChanged.connect(_apply)
        _apply(sl.value())
        lay.addWidget(sl)
        hint = QLabel("Regelt die Staerke des Hintergrunds. Die Schrift bleibt voll lesbar.\nWirkt sofort und wird für dieses Overlay gespeichert.")
        hint.setStyleSheet("color: #888;")
        lay.addWidget(hint)
        bb = QDialogButtonBox(QDialogButtonBox.Ok)
        bb.accepted.connect(dlg.accept)
        lay.addWidget(bb)
        dlg.exec()

    def contextMenuEvent(self, event):
        from PySide6.QtWidgets import QMenu
        menu = QMenu(self)
        sm = menu.addMenu("Skalierung")
        for label, val in [("75 %", 0.75), ("100 %", 1.0), ("125 %", 1.25), ("150 %", 1.5), ("175 %", 1.75), ("200 %", 2.0)]:
            sm.addAction(label, lambda v=val: self.set_ui_scale(v))
        om = menu.addMenu("Deckkraft")
        # 0.3.1.0: Stufen 0/25/50/75/100 % plus feiner Regler im 5-%-Raster -
        # 0 % = komplett durchscheinender Hintergrund (Standard), die Schrift
        # bleibt in jeder Stufe voll lesbar.
        for label, val in [("0 %", 0.0), ("25 %", 0.25), ("50 %", 0.5), ("75 %", 0.75), ("100 %", 1.0)]:
            om.addAction(label, lambda v=val: self.set_ui_opacity(v))
        om.addSeparator()
        om.addAction("Regler … (Alt+Mausrad: 5-%-Schritte)", self._opacity_dialog)
        # 0.4.2.0: Pro Overlay einstellen, WO es sichtbar ist: am Monitor,
