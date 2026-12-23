# -*- coding: utf-8 -*-
"""
PitBoss R3E - Adaptive KI (0.5.14.0)
====================================
Wertet RaceRooms KI-Adaptation aus (``aiadaptation.xml`` im R3E-User-Ordner,
Standard: ``Dokumente\\My Games\\SimBin\\RaceRoom Racing Experience\\UserData\\
<Profil>``; der Ordner ist im Reiter "Adaptive KI" einstellbar und wird in
``adaptive_ai.json`` neben die anderen PitBoss-Configs gespeichert - leer =
automatische Suche). RaceRoom speichert dort pro Kombination aus
Streckenvariante (``layoutId``) und Fahrzeugklasse (``carClassId``):

  * ``playerBestLapTimes``: die 10 besten Rundenzeiten des Spielers
  * ``aiSkillVsLapTimes``: bei welchem KI-Stärke-Wert die KI welche
    Ø-Rundenzeit gefahren ist (gemittelt über die Rennen, n = Anzahl)

Daraus laesst sich ablesen, bei welcher KI-Stärke die KI ungefähr so schnell
ist wie der Spieler - also welcher Slider-Wert (Spielbereich 80-120) ein faires
Rennen ergibt.

Die aktuelle adaptive KI-Stärke je Kombination steht in ``aiadaptationskill.txt``
im selben Ordner (Format: ``layoutId classId skill [n]``, z. B.
``2011 14240 93.7255 10.9``).

Aufgaben hier (rein, ohne PySide6, per Selftest pruefbar):
  * ``find_user_dir()``: R3E-User-Ordner automatisch finden (oder Override).
  * ``load_settings()``/``save_settings()``: Pfad-Einstellung persistieren.
  * ``AdaptiveAI.refresh()``: beide Dateien lesen (XML per ElementTree,
    robust gegen Kaputt-/Fehl-Daten), Kombinationen mit echten Daten sammeln.
  * ``evaluate()``: Empfehlung je Kombination - interpoliert, wenn die
    Spieler-Bestzeit zwischen zwei KI-Messungen liegt, sonst lineare
    Schätzung begrenzt auf den Slider-Bereich 80-120.
  * ``rows()``: aufbereitete Tabellenzeilen fuer den GUI-Reiter
    ("Adaptive KI" in main.py); reine Daten, kein Qt.
  * ``current_summary()``: Zeilen fuer die aktuelle Kombination (live aus
    $R3E: layout_id + Klassenname), inkl. aktuell aktiver adaptiver
    KI-Stärke aus aiadaptationskill.txt.

ID-Quellen: Layout-Namen aus SectorTrainer.json des Spiels (mapLayoutId ==
layoutId der KI-Adaptation, 20.12.2026 verifiziert), Klassen-/Auto-Namen aus
assets/r3e_names.json (r3e-spectator-overlay-Daten), ergänzt um Clio Cup.
"""

from __future__ import annotations

import json
import os
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

SKILL_MIN = 80.0     # In-Game-Slider: 80-120
SKILL_MAX = 120.0

AI_FILE = "aiadaptation.xml"
SKILL_FILE = "aiadaptationskill.txt"
SETTINGS_NAME = "adaptive_ai.json"

# ---------------------------------------------------------------------------
# Namen (IDs -> Klartext)
# ---------------------------------------------------------------------------

# Layout-Namen: mapLayoutId aus SectorTrainer.json des Spiels (Stand 20.12.2026)
LAYOUT_NAMES = {
    263: "RaceRoom Raceway Full", 264: "RaceRoom Raceway S2", 265: "RaceRoom Raceway S2 Short",
    266: "RaceRoom Raceway Bridge", 267: "RaceRoom Raceway Short", 1671: "Monza Full",
    1672: "Monza Junior", 1674: "Mid-Ohio Full", 1675: "Mid-Ohio Short", 1676: "Mid-Ohio Chicane",
    1678: "Zandvoort Full", 1679: "Zandvoort Club", 1680: "Zandvoort National",
    1682: "Dell Hillclimb Full", 1684: "Zolder Full", 1691: "Nürburgring GP",
    1693: "Hockenheim GP", 1709: "RaceRoom Hillclimb Full", 1763: "Hockenheim National",
    1764: "Hockenheim Short", 1778: "Portimão Full", 1783: "Portimão Layout 2", 1784: "Portimão Layout 3",
    1785: "Portimão Layout 4", 1841: "Suzuka Full", 1846: "Bathurst Full", 1850: "Imola Full",
    1852: "Indianapolis Full", 1854: "Sonoma WTCC", 1856: "Laguna Seca Full", 1866: "Hungaroring Full",
    2010: "Nürburgring Fast", 2011: "Nürburgring Sprint", 2012: "Suzuka East", 2013: "Suzuka West",
    2014: "Indianapolis Moto", 2016: "Sonoma Sprint", 2024: "Estoril Full", 2026: "Salzburgring Full",
    2027: "Shanghai Full", 2064: "Slovakia Ring Full", 2123: "Macau Full", 2181: "Dell Hillclimb Reverse",
    2214: "RaceRoom Hillclimb Reverse", 2384: "Oschersleben DTM", 2468: "Lausitzring DTM",
    2473: "Moscow Raceway DTM", 2518: "Norisring DTM", 2520: "Brands Hatch DTM",
    2556: "Red Bull Ring DTM", 2813: "Nordschleife Full", 2867: "Paul Ricard 3C",
    3291: "Lausitzring ADAC", 3377: "Nürburgring DTM", 3383: "Moscow Raceway DTM Full",
    3464: "Zhuhai Full", 3538: "Sachsenring Full", 3683: "Moscow Raceway FIM", 3870: "Spa GP",
    3912: "Sonoma S2000", 3913: "Sonoma IRL14", 4039: "Silverstone Full", 4041: "Shanghai Intermediate",
    4042: "Shanghai West Long", 4246: "Paul Ricard GT", 4247: "Paul Ricard GP", 4248: "Paul Ricard 2A",
    4253: "Chang Full", 4542: "Spa Classic", 4543: "Spa Combined", 4944: "Chang D",
    4975: "Nordschleife VLN", 5093: "Nordschleife Tourist", 5095: "Nordschleife 24h",
    5276: "Road America Full", 5298: "Brno Full", 5301: "Anderstorp Full", 5794: "Red Bull Ring Sprint",
    5816: "Silverstone International", 5817: "Silverstone National", 5862: "Silverstone Historic",
    5925: "Karlskoga Full", 6010: "Mantorp GP", 6055: "Stowe Long", 6056: "Stowe Short",
    6137: "Knutstorp GP", 6138: "Karlskoga Short", 6140: "Falkenberg Full", 6164: "Anderstorp South",
    6166: "Lausitzring Long", 6167: "Mantorp Short", 6341: "Sepang Full", 6578: "Sepang North",
    6579: "Sepang South", 6587: "Dubai GP", 6658: "Motegi Full", 7026: "Motegi West", 7027: "Motegi East",
    7112: "Most Full", 7273: "Ningbo Full", 7753: "Oschersleben Club DTM", 7754: "Oschersleben Fast DTM",
    7755: "Oschersleben Fast Club DTM", 7819: "Bilster Berg Full", 7976: "Dubai Club", 7977: "Dubai National",
    7978: "Dubai Inter", 8069: "Bilster Berg Chicane", 8070: "Bilster Berg Short",
    8071: "Bilster Berg Short Chicane", 8075: "Zhejiang Full", 8095: "Bilster Berg West",
    8309: "Ningbo No Chicane", 8310: "Ningbo Inter", 8311: "Ningbo Inter NoC", 8314: "Ningbo Short",
    8327: "Zhejiang East", 8367: "Daytona Full", 8648: "Daytona Oval", 8655: "Daytona Moto",
    8704: "Aragón Full", 9040: "Aragón Moto", 9041: "Aragón National", 9042: "Aragón National Moto",
    9043: "Aragón Fast", 9055: "Lausitzring DTM Long", 9177: "Watkins Glen Short",
    9321: "Pahang Hillclimb Full", 9324: "Watkins Glen Full", 9343: "Watkins Glen Short Fast",
    9344: "Watkins Glen Full Fast", 9360: "Pahang Hillclimb Circuit", 9465: "Vålerbanen Full",
    9473: "Brands Hatch GP", 9483: "Aragón WTCR", 9659: "Nogaro Full", 9796: "Brno Short Pit",
    9839: "Twin Forest Full", 9847: "Nürburgring Müllenbach", 9943: "Indianapolis 2021 Full",
    9957: "Indianapolis 2021 Historic", 9958: "Indianapolis 2021 Oval", 9985: "Assen Full",
    10258: "Nogaro Short", 10328: "Lausitzring Long T1", 10351: "Assen North", 10355: "Assen Moto",
    10392: "Nogaro Caupenne", 10394: "Donington GP", 10414: "RaceRoom Raceway Drift",
    10463: "Interlagos Full", 10725: "Donington National", 10782: "Zandvoort 2022 Full",
    10904: "Charade Full", 11090: "Zandvoort 2022 Short", 11296: "Red Bull Ring Moto",
    11859: "Pahang Hillclimb Dual", 11861: "Pahang Hillclimb Short", 11905: "Pau Full",
    11908: "Charade School", 11909: "Paul Ricard 1A", 12112: "Hockenheim Classic GP",
    12236: "Hockenheim Classic Short", 12268: "Silverstone Classic GP", 12318: "Estoril Tanque",
    12389: "Silverstone Classic National", 12390: "Silverstone Classic International",
    12395: "Diepholz Full", 12420: "AVUS 98", 12500: "AVUS 94", 12506: "Oschersleben 2023 Full",
    12571: "Oschersleben 2023 DTM", 12572: "Oschersleben 2023 Short", 12573: "Nogaro Moto",
    12938: "Alemannenring Full", 13187: "Vallelunga Full", 13256: "Spa GP 2025",
    13338: "Vallelunga Short", 13339: "Vallelunga Chicane", 13340: "Vallelunga Classic",
    13352: "Adria 2003 Full", 13368: "Spa Classic 2025", 13369: "Spa Combined 2025",
    13425: "Adria 2021 Full", 13428: "Spa 1995 GP", 13432: "Wunstorf Full",
    13467: "Spa Moto 2025", 13533: "Laguna Seca Classic", 13632: "Glasbach Full",
    13652: "Spa Combined 1995", 13948: "Dijon GP", 14256: "Dijon Short",
}

# Ergänzung zu assets/r3e_names.json (dort fehlende Klassen)
CLASS_NAMES_EXTRA = {
    14240: "Renault Clio Cup",
}


def _app_dir() -> Path:
    """Verzeichnis der PitBoss-App (PyInstaller-frozen oder Skript)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def _class_names_files(path=None):
    """Kandidaten-Pfade für assets/r3e_names.json, in Lade-Reihenfolge.

    0.5.14.1-Fix: Im PyInstaller-One-Folder-Build liegen die Datendateien
    unter ``_internal`` (``sys._MEIPASS``), nicht neben der EXE. Vorher wurde
    nur neben der EXE gesucht, deshalb zeigten gefrorene Builds nur
    'Klasse <id>' statt der Klarnamen ('Mazda MX-5 Cup' usw.).
    """
    out = []
    if path:
        out.append(Path(path))
    if getattr(sys, "frozen", False):
        out.append(_app_dir() / "assets" / "r3e_names.json")
        mep = getattr(sys, "_MEIPASS", None)
        if mep:
            out.append(Path(mep) / "assets" / "r3e_names.json")
    out.append(Path(__file__).resolve().parent / "assets" / "r3e_names.json")
    return out


def load_class_names(path=None):
    """Klassen-Namen (ID -> Name) aus assets/r3e_names.json + EXTRA-Map."""
    names = dict(CLASS_NAMES_EXTRA)
    for p in _class_names_files(path):
        try:
            with open(p, "r", encoding="utf-8") as fh:
                d = json.load(fh)
            for k, v in (d.get("classes") or {}).items():
                names[int(k)] = str(v)
            break  # erste lesbare Datei gewinnt
        except Exception:
            continue
    return names


def layout_name(layout_id):
    """Klartext für eine Layout-ID, sonst 'Layout <id>'."""
    lid = int(layout_id or 0)
    if not lid:
        return ""
    return LAYOUT_NAMES.get(lid) or f"Layout {lid}"


def class_name(class_id, names=None):
    """Klartext für eine Klassen-ID, sonst 'Klasse <id>'."""
    cid = int(class_id or 0)
    if not cid:
        return ""
    table = names if names is not None else load_class_names()
    return table.get(cid) or f"Klasse {cid}"


def resolve_class_id(label, names=None):
    """Klassen-ID aus einem Live-Namen (Sample.vehicle_class) bestimmen.

    'DTM 1992' -> Rückwärtssuche in der Namenstabelle; 'R3E Class 14240'
    -> 14240. 0, wenn nicht auflösbar.
    """
    if not label:
        return 0
    label = str(label).strip()
    m = re.match(r"^(?:R3E )?Class (\d+)$", label, re.IGNORECASE)
    if m:
        return int(m.group(1))
    table = names if names is not None else load_class_names()
    low = label.lower()
    for cid, name in table.items():
        if str(name).strip().lower() == low:
            return int(cid)
    return 0


# ---------------------------------------------------------------------------
# Dateien finden und lesen
# ---------------------------------------------------------------------------

def _personal_dirs(home=None):
    """Windows-'Documents'-Ordner aus der Registry (User Shell Folders).

    Deckt auch OneDrive-Umleitung und verschobene Documents-Ordner ab -
    0.5.16.2: Kollege-PC fand den R3E-Ordner nicht, weil Documents nicht
    unter %USERPROFILE%\\Documents lag. Reine Datenfunktion, kein Qt.
    """
    out = []
    if os.name != "nt":
        return out
    try:
        import winreg
    except ImportError:
        return out
    for sub in (r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders",
                r"Software\Microsoft\Windows\CurrentVersion\Explorer\Shell Folders"):
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, sub) as k:
                raw, _typ = winreg.QueryValueEx(k, "Personal")
            p = Path(os.path.expandvars(raw))
            if p.is_dir() and p not in out:
                out.append(p)
        except (OSError, ValueError):
            continue
    return out


def default_user_dirs(home=None):
    """Standard-Kandidaten für den R3E-User-Ordner.

    0.5.16.2: Registry-Documents zuerst (OneDrive/verschoben), dann die
    festen Pfade inkl. deutscher/OneDrive-Varianten als Fallback.
    """
    home = Path(home) if home else Path.home()
    rel = ("My Games", "SimBin", "RaceRoom Racing Experience", "UserData")
    roots = _personal_dirs(home) + [
        home / "Documents", home / "Dokumente", home / "Eigene Dateien",
        home / "OneDrive" / "Documents", home / "OneDrive" / "Dokumente",
        home / "OneDrive" / "Eigene Dateien",
    ]
    bases, seen = [], set()
    for r in roots:
        b = r.joinpath(*rel)
        if b not in seen:
            seen.add(b)
            bases.append(b)
    return bases


def searched_dirs(home=None):
    """Durchsuchte Basis-Ordner als Strings (fuer Diagnose-Meldungen)."""
    return [str(b) for b in default_user_dirs(home)]


def find_user_dir(home=None):
    """R3E-User-Ordner (enthält aiadaptation.xml) automatisch finden oder None.

    Sucht in den Standard-Kandidaten das erste Profil-Verzeichnis mit
    aiadaptation.xml (Standard 'Player1').
    """
    for base in default_user_dirs(home):
        if not base.is_dir():
            continue
        try:
            for prof in sorted(base.iterdir()):
                if prof.is_dir() and find_ai_file(prof) is not None:
                    return prof
        except OSError:
            continue
    return None


def load_settings(path=None):
    """Pfad-Einstellung lesen: {'user_dir': str|''}; leer = automatisch."""
    p = Path(path) if path else _app_dir() / SETTINGS_NAME
    try:
        with open(p, "r", encoding="utf-8") as fh:
            d = json.load(fh)
        if isinstance(d, dict):
            return {"user_dir": str(d.get("user_dir") or "").strip()}
    except Exception:
        pass
    return {"user_dir": ""}


def save_settings(user_dir, path=None):
    """Pfad-Einstellung schreiben (atomic-ish; Fehler still ignorieren)."""
    p = Path(path) if path else _app_dir() / SETTINGS_NAME
    try:
        p.write_text(json.dumps({"user_dir": str(user_dir or "").strip()}, ensure_ascii=False, indent=2),
                     encoding="utf-8")
        return True
    except Exception:
        return False


def parse_aiadaptation(xml_text):
    """aiadaptation.xml parsen -> Liste von Kombinations-Dicts mit echten Daten.

    Struktur (flach, siehe Datei):
      aiAdaptationData > layoutId, value > (carClassId, sampledData)*
      sampledData > playerBestLapTimes > lapTime*
                    aiSkillVsLapTimes > (aiSkill, aiData)*
    """
    combos = []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return combos
    ad = root.find("aiAdaptationData")
    if ad is None:
        return combos
    lid = None
    for child in ad:
        if child.tag == "layoutId":
            try:
                lid = int(child.text)
            except (TypeError, ValueError):
                lid = None
        elif child.tag == "value" and lid is not None:
            cid = None
            for c in child:
                if c.tag == "carClassId":
                    try:
                        cid = int(c.text)
                    except (TypeError, ValueError):
                        cid = None
                elif c.tag == "sampledData" and cid is not None:
                    laps, skills, skill = [], [], None
                    pbl = c.find("playerBestLapTimes")
                    if pbl is not None:
                        for e in pbl.findall("lapTime"):
                            try:
                                laps.append(float(e.text))
                            except (TypeError, ValueError):
                                pass
                    av = c.find("aiSkillVsLapTimes")
                    if av is not None:
                        for s in av:
                            if s.tag == "aiSkill":
                                try:
                                    skill = int(s.text)
                                except (TypeError, ValueError):
                                    skill = None
                            elif s.tag == "aiData" and skill is not None:
                                try:
                                    avg = float(s.findtext("averagedLapTime"))
                                    n = int(s.findtext("numberOfSampledRaces"))
                                    skills.append((skill, avg, n))
                                except (TypeError, ValueError):
                                    pass
                    if laps or skills:
                        combos.append({
                            "layout_id": lid, "class_id": cid,
                            "player_laps": laps, "ai_points": skills,
                        })
    return combos


def parse_skill_txt(text):
    """aiadaptationskill.txt -> {(layout_id, class_id): (skill, n)}.

    Zeilenformat: 'layoutId classId skill [n]' (n optional, z. B. Samplezahl).
    """
    out = {}
    for line in (text or "").splitlines():
        parts = line.split()
        if len(parts) < 3:
            continue
        try:
            lid, cid, skill = int(parts[0]), int(parts[1]), float(parts[2])
        except ValueError:
            continue
        n = None
        if len(parts) >= 4:
            try:
                n = float(parts[3])
            except ValueError:
                pass
        out[(lid, cid)] = (skill, n)
    return out


# ---------------------------------------------------------------------------
# Empfehlung
# ---------------------------------------------------------------------------

def fmt_lap(t):
    """Sekunden -> 'm:ss.mmm' (RaceRoom-Stil)."""
    if t is None:
        return "-"
    t = float(t)
    m = int(t // 60)
    return f"{m}:{t - m * 60:06.3f}"


def evaluate(combo):
    """Empfehlung für eine Kombination (siehe parse_aiadaptation).

    Rückgabe: dict mit
      kind  - 'ok' (interpoliert), 'est_fast'/'est_slow' (lineare Schätzung
              außerhalb der Messpunkte, begrenzt auf 80-120), 'faster'/
              'slower' (Richtung klar, keine sinnvolle Zahl), 'noplayer'
              (nur KI-Zeiten), 'noai' (keine KI-Messung)
      rec   - empfohlene KI-Stärke (float) oder None
      label - kurzer Text für die Tabelle
    """
    pts = sorted((p for p in (combo.get("ai_points") or [])), key=lambda p: p[0])
    pb = combo.get("player_laps") or None
    pb = min(pb) if pb else None
    if not pts:
        return {"kind": "noai", "rec": None, "label": "keine KI-Messung"}
    if pb is None:
        return {"kind": "noplayer", "rec": None, "label": "nur KI-Zeiten"}
    if len(pts) == 1:
        s, t = pts[0][0], pts[0][1]
        if pb < t:
            return {"kind": "faster", "rec": None, "label": f"schneller als KI {s} (> {s})"}
        return {"kind": "slower", "rec": None, "label": f"langsamer als KI {s} (< {s})"}
    slowest, fastest = pts[0], pts[-1]
    if pb > slowest[1]:
        span_s = (fastest[0] - slowest[0]) or 1
        slope = (slowest[1] - fastest[1]) / span_s  # s pro Stärke-Punkt (>0)
        est = slowest[0] - (pb - slowest[1]) / (slope if slope > 0.01 else 1.0)
        if est < SKILL_MIN:
            return {"kind": "slower", "rec": None, "label": f"deutlich unter KI {slowest[0]}"}
        return {"kind": "est_slow", "rec": round(max(SKILL_MIN, est), 1),
                "label": f"Schätzung ≈ {max(SKILL_MIN, est):.1f} (unter KI {slowest[0]})"}
    if pb < fastest[1]:
        span_s = (fastest[0] - slowest[0]) or 1
        slope = (slowest[1] - fastest[1]) / span_s
        est = fastest[0] + (fastest[1] - pb) / (slope if slope > 0.01 else 1.0)
        if est > SKILL_MAX:
            return {"kind": "faster", "rec": None, "label": "schneller als KI 120 (geschätzt)"}
        return {"kind": "est_fast", "rec": round(min(SKILL_MAX, est), 1),
                "label": f"Schätzung ≈ {min(SKILL_MAX, est):.1f} (über KI {fastest[0]})"}
    for i in range(len(pts) - 1):
        (s0, t0) = pts[i][0], pts[i][1]
        (s1, t1) = pts[i + 1][0], pts[i + 1][1]
        if (t0 >= pb >= t1) or (t1 >= pb >= t0):
            rec = s0 if t0 == t1 else s0 + (s1 - s0) * (t0 - pb) / (t0 - t1)
            rec = round(rec, 1)
            return {"kind": "ok", "rec": rec, "label": f"KI-Stärke ≈ {rec:.1f}"}
    return {"kind": "noai", "rec": None, "label": "keine Interpolation"}


# ---------------------------------------------------------------------------
# AdaptiveAI: Container fuer den GUI-Reiter
# ---------------------------------------------------------------------------

def find_ai_file(folder):
    """0.5.16.4: Pfad der KI-Adaptationsdatei - 'aiadaptation.xml' ODER
    'aiadaptation' ohne Endung (kommt auf manchen R3E-Installationen vor,
    z. B. beim Kollege-PC). None, wenn keine der beiden existiert."""
    folder = Path(folder)
    try:
        for name in (AI_FILE, "aiadaptation"):
            p = folder / name
            if p.is_file():
                return p
    except OSError:
        return None
    return None


def _resolve_dir(ud):
    """aiadaptation.xml unter ``ud`` finden (direkt oder bis Tiefe 3).

    Rückgabe: Profil-Ordner mit aiadaptation.xml oder None. Erlaubt als
    Eingabe sowohl das Profil selbst als auch UserData oder dessen Eltern.
    """
    ud = Path(ud)
    try:
        if find_ai_file(ud) is not None:
            return ud
        if not ud.is_dir():
            return None
        hits = []
        for depth in (1, 2, 3):
            for fname in (AI_FILE, "aiadaptation"):
                for p in ud.glob("/".join(["*"] * depth) + "/" + fname):
                    hits.append(p.parent)
            if hits:
                return sorted(hits)[0]
    except OSError:
        return None
    return None


class AdaptiveAI:
    """Liest R3E-KI-Adaptation und liefert aufbereitete Zeilen (kein Qt).

    user_dir: None = Einstellung aus load_settings() (leer = automatisch
    suchen); ein Pfad nutzt genau diesen Ordner (AI_FILE muss drinliegen,
    sonst wird er um UserData-Profil-Ordner ergänzt).
    """

    def __init__(self, user_dir=None, class_names_path=None, settings_path=None):
        self._settings_path = settings_path
        self._class_names = load_class_names(class_names_path)
        self._user_dir = None
        if user_dir:
            self._user_dir = Path(user_dir)
        self.combos = []           # kombinierte Dicts (mit Namen + Empfehlung)
        self.active = {}           # (layout_id, class_id) -> (skill, n)
        self.source = ""           # zuletzt gelesener Ordner (für Anzeige)

    # -- Lesen --------------------------------------------------------------

    def user_dir(self):
        """Effektiver R3E-User-Ordner (Einstellung > automatisch > None).

        Ein angegebener Ordner darf direkt das Profil sein, das UserData-
        Verzeichnis ODER jedes beliebige Eltern-Verzeichnis davon
        (Suche bis Tiefe 3 nach aiadaptation.xml).
        """
        if self._user_dir is not None:
            found = _resolve_dir(self._user_dir)
            return found if found is not None else self._user_dir
        cfg = load_settings(self._settings_path)
        configured = (cfg.get("user_dir") or "").strip()
        if configured:
            found = _resolve_dir(Path(configured))
            return found if found is not None else Path(configured)
        return find_user_dir()

    def refresh(self):
        """Dateien neu lesen; True, wenn Kombinationen vorhanden sind."""
        self.combos, self.active = [], {}
        ud = self.user_dir()
        self.source = str(ud) if ud is not None else ""
        if ud is None:
            return False
        af = find_ai_file(ud)
        if af is None:
            return False
        try:
            xml_text = af.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return False
        for c in parse_aiadaptation(xml_text):
            c["track"] = layout_name(c["layout_id"])
            c["class"] = class_name(c["class_id"], self._class_names)
            c["player_best"] = min(c["player_laps"]) if c["player_laps"] else None
            c["res"] = evaluate(c)
            self.combos.append(c)
        try:
            self.active = parse_skill_txt((ud / SKILL_FILE).read_text(encoding="utf-8", errors="replace"))
        except OSError:
            pass
        self.combos.sort(key=lambda c: (c["track"].lower(), c["class"].lower()))
        return bool(self.combos)

    # -- Aufbereitung ---------------------------------------------------------

    def current(self, layout_id, class_id):
        """Kombination für (layout_id, class_id) oder None."""
        for c in self.combos:
            if c["layout_id"] == int(layout_id or 0) and c["class_id"] == int(class_id or 0):
                return c
        return None

    def rows(self, layout_id=0, class_id=0):
        """Tabellenzeilen: (track, class, ids, best, ai_text, label, is_current)."""
        cur = None
        if layout_id and class_id:
            cur = self.current(layout_id, class_id)
        out = []
        for c in self.combos:
            ai_txt = " · ".join(
                f"{s} ({fmt_lap(t)}{', ' + str(n) + 'x' if isinstance(n, int) and n > 1 else ''})"
                for s, t, n in sorted(c["ai_points"]))
            out.append((
                c["track"], c["class"], f"{c['layout_id']}/{c['class_id']}",
                fmt_lap(c["player_best"]), ai_txt or "-", c["res"]["label"],
                c is cur,
            ))
        return out

    def current_summary(self, layout_id, class_id):
        """Zeilen für die aktuelle Kombination (leere Liste, wenn unbekannt).

        Rückgabe: dict mit headline, rows (label, wert, farbe),
        active (aktuell adaptive KI-Stärke oder None).
        """
        c = self.current(layout_id, class_id) if (layout_id and class_id) else None
        if c is None:
            return {"headline": "", "rows": [], "active": None}
        best = c["player_best"]
        rows = [("Strecke", c["track"], None),
                ("Klasse", c["class"], None),
                ("Deine Bestzeit", fmt_lap(best), "#00e5ff" if best else None),
                ("Empfehlung", c["res"]["label"], "#3fb950" if c["res"]["kind"] == "ok" else "#e3b341")]
        act = self.active.get((c["layout_id"], c["class_id"]))
        if act is not None:
            rows.append(("Aktuell adaptive KI", f"{act[0]:.1f}", None))
        return {"headline": f"{c['track']} · {c['class']}", "rows": rows, "active": act}


# ---------------------------------------------------------------------------
# Selftest (python adaptive_ai.py)
# ---------------------------------------------------------------------------

_SAMPLE_XML = """<AiAdaptation ID="/aiadaptation">
  <latestVersion type="uint32">0</latestVersion>
  <aiAdaptationData>
    <layoutId type="int32">2011</layoutId>
    <value>
      <carClassId type="int32">3499</carClassId>
      <sampledData>
        <playerBestLapTimes>
          <lapTime type="float32">97.506</lapTime>
          <lapTime type="float32">91.950</lapTime>
        </playerBestLapTimes>
        <aiSkillVsLapTimes>
          <aiSkill type="uint32">95</aiSkill>
          <aiData>
            <averagedLapTime type="float32">92.099</averagedLapTime>
            <numberOfSampledRaces type="uint32">1</numberOfSampledRaces>
          </aiData>
          <aiSkill type="uint32">96</aiSkill>
          <aiData>
            <averagedLapTime type="float32">91.851</averagedLapTime>
            <numberOfSampledRaces type="uint32">2</numberOfSampledRaces>
          </aiData>
        </aiSkillVsLapTimes>
      </sampledData>
      <carClassId type="int32">1703</carClassId>
      <sampledData>
        <playerBestLapTimes>
        </playerBestLapTimes>
        <aiSkillVsLapTimes>
          <aiSkill type="uint32">89</aiSkill>
          <aiData>
            <averagedLapTime type="float32">89.986</averagedLapTime>
            <numberOfSampledRaces type="uint32">1</numberOfSampledRaces>
          </aiData>
        </aiSkillVsLapTimes>
      </sampledData>
      <carClassId type="int32">1710</carClassId>
      <sampledData>
        <playerBestLapTimes>
          <lapTime type="float32">55.394</lapTime>
        </playerBestLapTimes>
        <aiSkillVsLapTimes>
        </aiSkillVsLapTimes>
      </sampledData>
    </value>
    <layoutId type="int32">1764</layoutId>
    <value>
      <carClassId type="int32">10977</carClassId>
      <sampledData>
        <playerBestLapTimes>
          <lapTime type="float32">73.016</lapTime>
        </playerBestLapTimes>
        <aiSkillVsLapTimes>
          <aiSkill type="uint32">96</aiSkill>
          <aiData>
            <averagedLapTime type="float32">76.411</averagedLapTime>
            <numberOfSampledRaces type="uint32">1</numberOfSampledRaces>
          </aiData>
          <aiSkill type="uint32">97</aiSkill>
          <aiData>
            <averagedLapTime type="float32">76.039</averagedLapTime>
            <numberOfSampledRaces type="uint32">1</numberOfSampledRaces>
          </aiData>
        </aiSkillVsLapTimes>
      </sampledData>
    </value>
  </aiAdaptationData>
</AiAdaptation>
"""

_SAMPLE_SKILL = "2011 3499 94.2126 2\r\n2011 1703 92.2126 1\r\n"


def _selftest():
    import tempfile

    ok = [0]

    def check(name, cond, info=None):
        ok[0] += 1
        print(("OK " if cond else "FEHLER ") + name + (f" ({info})" if info else ""))
        if not cond:
            raise SystemExit(1)

    # Parser
    combos = parse_aiadaptation(_SAMPLE_XML)
    check("Parser: 4 Kombis mit Daten", len(combos) == 4, len(combos))
    by_key = {(c["layout_id"], c["class_id"]): c for c in combos}
    check("Parser: Spielerzeiten", by_key[(2011, 3499)]["player_laps"] == [97.506, 91.950])
    check("Parser: KI-Punkte", by_key[(2011, 3499)]["ai_points"] == [(95, 92.099, 1), (96, 91.851, 2)])
    check("Parser: leere KI ignoriert Inhalt", by_key[(2011, 1710)]["ai_points"] == [])
    check("Parser: kaputtes XML -> []", parse_aiadaptation("<xyz") == [])

    # Skill-Datei
    act = parse_skill_txt(_SAMPLE_SKILL)
    check("Skill-txt: 2 Zeilen", len(act) == 2 and act[(2011, 3499)] == (94.2126, 2.0))
    check("Skill-txt: Müll ignoriert", parse_skill_txt("a b c\n1 2\n\n") == {})

    # Namen
    check("Layout-Name", layout_name(2011) == "Nürburgring Sprint", layout_name(2011))
    check("Layout-Name fallback", layout_name(999999) == "Layout 999999")
    names = load_class_names()
    check("Klassen-Name json", names.get(3499) == "DTM 1992", names.get(3499))
    check("Klassen-Name extra", names.get(14240) == "Renault Clio Cup", names.get(14240))
    check("resolve: echter Name -> ID", resolve_class_id("DTM 1992", names) == 3499)
    check("resolve: R3E-Class-Fallback -> ID", resolve_class_id("R3E Class 14240", names) == 14240)
    check("resolve: unbekannt -> 0", resolve_class_id("Gibtsnich", names) == 0)

    # Empfehlung: Interpolation
    res = evaluate(by_key[(2011, 3499)])
    check("Empfehlung interpoliert", res["kind"] == "ok" and abs(res["rec"] - 95.6) < 0.15, res)
    # Empfehlung: schneller als alle Messpunkte -> Schätzung begrenzt auf 120
    res = evaluate(by_key[(1764, 10977)])
    check("Empfehlung Schätzung ~100-110", res["kind"] == "est_fast" and 99.0 <= res["rec"] <= 110.0, res)
    # Empfehlung: nur KI, keine Spielerzeit
    res = evaluate(by_key[(2011, 1703)])
    check("Empfehlung nur KI", res["kind"] == "noplayer", res)
    # Empfehlung: nur Spieler, keine KI
    res = evaluate(by_key[(2011, 1710)])
    check("Empfehlung keine KI", res["kind"] == "noai", res)

    # fmt_lap
    check("fmt_lap", fmt_lap(92.8071) == "1:32.807" and fmt_lap(None) == "-", fmt_lap(92.8071))

    # AdaptiveAI gegen ein temporäres User-Verzeichnis
    with tempfile.TemporaryDirectory() as td:
        ud = Path(td)
        (ud / AI_FILE).write_text(_SAMPLE_XML, encoding="utf-8")
        (ud / SKILL_FILE).write_text(_SAMPLE_SKILL, encoding="utf-8")
        a = AdaptiveAI(user_dir=str(ud))
        check("refresh: True", a.refresh() is True)
        rows = a.rows(layout_id=2011, class_id=3499)
        check("rows: 4 Zeilen, aktuelle markiert",
              len(rows) == 4 and [r[6] for r in rows] == [False, True, False, False])
        cur = a.current_summary(2011, 3499)
        check("summary: Kopf", cur["headline"] == "Nürburgring Sprint · DTM 1992", cur["headline"])
        labels = dict((r[0], r[1]) for r in cur["rows"])
        check("summary: Bestzeit", labels.get("Deine Bestzeit") == "1:31.950", labels)
        check("summary: aktive KI", abs(cur["active"][0] - 94.2126) < 1e-6, cur["active"])
        check("summary: unbekannte Kombi leer", a.current_summary(0, 0)["rows"] == [])
        check("user_dir gesetzt", a.user_dir() == ud)

        # Einstellungen: leer = automatisch (Standard), Pfad = Override
        cfg_path = ud / SETTINGS_NAME
        save_settings(str(ud), path=cfg_path)
        check("save/load_settings", load_settings(path=cfg_path) == {"user_dir": str(ud)})
        a2 = AdaptiveAI(settings_path=cfg_path)
        check("Einstellung wird genutzt", a2.user_dir() == ud, str(a2.user_dir()))
        check("refresh über Einstellung", a2.refresh() is True)
        save_settings("", path=cfg_path)
        check("leere Einstellung = Standard", load_settings(path=cfg_path) == {"user_dir": ""})
        check("refresh ohne Ordner: False", AdaptiveAI(user_dir=str(ud / "gibtsnich")).refresh() is False)
        # Profil-Unterordner: user_dir darf auch das UserData-Verzeichnis sein
        profiles = ud / "UserData"
        (profiles / "Player7").mkdir(parents=True)
        (profiles / "Player7" / AI_FILE).write_text(_SAMPLE_XML, encoding="utf-8")
        a3 = AdaptiveAI(user_dir=str(profiles))
        check("Profil-Unterordner erkannt", a3.user_dir() == profiles / "Player7", str(a3.user_dir()))

    print(f"SELFTEST OK ({ok[0]} Prüfungen)")


if __name__ == "__main__":
    _selftest()
