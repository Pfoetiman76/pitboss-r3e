# -*- coding: utf-8 -*-
"""
PitBoss R3E - Setup-Coach-Handoff (0.5.10)
===========================================
Liest die Strategie-Empfehlung des R3E Setup-Coach (ab Coach 1.0.0.1)
aus der JSON-Handoff-Datei ``r3e-coach-pitstop.json``, die der Coach bei
jedem Live-Tick (1 Hz) NEBEN seine Konfiguration schreibt (Felder siehe
``handoff_dict()`` im Coach: lap, laps_total, session_type, fuel_left,
fuel_capacity, per_lap_*, wear, refuel_liters, change_tires,
tire_recommendation, reasons, announce, ts; ab Coach 1.1.0.2 zusaetzlich
``mandatory_pitstop``).

Aufgaben hier (rein, ohne PySide6, per Selftest pruefbar):
  * Kandidaten-Pfade finden: Der Coach schreibt neben seine Config
    (.r3e-coach.json im Coach-Exe-Ordner oder Home). PitBoss sucht deshalb
    in dieser Reihenfolge: eigener Override-Pfad, Home, Standard-Install
    des Coach (%LOCALAPPDATA%\\R3E-Setup-Coach), eigener App-Ordner.
  * ``CoachHandoff.poll()``: JSON lesen, Version/Alter pruefen (ts aelter
    als max_age_s Sekunden gilt als "Coach aus", Rueckgabe None). Der
    gefundene Pfad wird gemerkt (kein Verzeichnis-Scan im 1-Hz-Takt).
  * ``pending_announcements()``: das announce-Feld (z. B.
    ["Motor ausschalten"]) je Strategie-Update (ts) GENAU EINMAL als
    TTS-Text liefern - PitBoss liest das bei der Boxeneinfahrt vor.
  * ``summary()``: aufbereitete Anzeigezeilen fuer das Overlay-Fenster
    (CoachStrategyWindow in main.py); reine Daten, kein Qt.

Lektion aus dem Coach (PR #26): session_type 0 = Practice ist NICHT
falsy-behandeln - 0 ist ein gueltiger Wert.
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

HANDOFF_NAME = "r3e-coach-pitstop.json"
DEFAULT_MAX_AGE_S = 20.0     # Coach schreibt 1 Hz; >20 s ohne Update = Coach zu

# session_type im Coach (r3e_shared/strategy): 0=Practice, 1=Race, 2=Quali
SESSION_LABELS = {0: "Training", 1: "Rennen", 2: "Qualifying"}


def _app_dir() -> Path:
    """Verzeichnis der PitBoss-App (PyInstaller-frozen oder Skript)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def candidate_paths(app_dir=None, override=None):
    """Kandidaten fuer die Handoff-Datei in Prioritaetsordnung (dedupliziert).

    Der Coach schreibt die JSON neben seine *gefundene* Config - beim
    Standard-Install ist das der Coach-Exe-Ordner (%LOCALAPPDATA%\\
    R3E-Setup-Coach), sonst das Home-Verzeichnis. Beide stehen mit in
    der Liste; der erste Treffer gewinnt und wird gemerkt.
    """
    raw = []
    if override:
        raw.append(Path(override))
    raw.append(Path.home() / HANDOFF_NAME)
    local = os.environ.get("LOCALAPPDATA")
    if local:
        raw.append(Path(local) / "R3E-Setup-Coach" / HANDOFF_NAME)
    raw.append(Path(app_dir) if app_dir else _app_dir() / HANDOFF_NAME)
    out, seen = [], set()
    for p in raw:
        try:
            p = Path(p)
        except Exception:
            continue
        key = str(p).lower()
        if key not in seen:
            seen.add(key)
            out.append(p)
    return out


class CoachHandoff:
    """Poller fuer die Coach-Handoff-JSON (aufrufbar im 1-10-Hz-Takt)."""

    def __init__(self, max_age_s=DEFAULT_MAX_AGE_S, clock=time.time,
                 app_dir=None, override=None):
        self.max_age_s = float(max_age_s)
        self._clock = clock
        self._candidates = candidate_paths(app_dir=app_dir, override=override)
        self._path = None            # gemerkter Treffer
        self._announced_ts = None    # ts, dessen announce schon vorgelesen wurde
        self.misses = 0              # Diagnose: Anzahl Lesefehler seit Treffer

    # -- Lesen ---------------------------------------------------------------

    def _read(self, path, now):
        """Eine Datei lesen und plausibilisieren; None bei jedem Problem."""
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            return None
        if not isinstance(data, dict):
            return None
        ts = data.get("ts")
        try:
            ts = float(ts)
        except (TypeError, ValueError):
            return None                     # ohne Zeitstempel keine Altersprüfung
        if now - ts > self.max_age_s:
            return None                     # Coach geschrieben, aber nicht mehr aktiv
        data["ts"] = ts
        return data

    def poll(self, now=None):
        """Aktuelles Handoff-Dict oder None (kein/veraltetes/unlesbares File)."""
        if now is None:
            now = self._clock()
        data = None
        if self._path is not None:
            data = self._read(self._path, now)
            if data is None:
                self.misses += 1
        if data is None:
            # Kein Treffer (oder gemerkter Pfad still geworden): Kandidaten
            # probieren - nur im Misserfolgsfall, kein Scan im Normaltakt.
            for p in self._candidates:
                data = self._read(p, now)
                if data is not None:
                    self._path = p
                    self.misses = 0
                    break
            else:
                data = None
        return data

    # -- Ansagen -------------------------------------------------------------

    def pending_announcements(self, data):
        """Announce-Texte, die zu diesem Update noch nicht vorgelesen wurden.

        Gibt die Liste einmal je ts zurueck und merkt sich ts; danach leer,
        bis der Coach ein neues Strategie-Update mit announce schreibt.
        """
        if not isinstance(data, dict):
            return []
        ts = data.get("ts")
        announce = data.get("announce")
        if not isinstance(announce, list):
            announce = []
        announce = [str(a).strip() for a in announce if str(a).strip()]
        if not announce or ts == self._announced_ts:
            return []
        self._announced_ts = ts
        return announce

    # -- Aufbereitung fuer das Overlay ----------------------------------------

    def summary(self, data):
        """Anzeigezeilen fuer das CoachStrategyWindow.

        Rueckgabe: dict mit
          headline  - z. B. "Runde 3/8" oder "Training"
          rows      - Liste (label, wert, farbe) - farbe None = normal
          reasons   - Liste kurzer Hinweistexte (max. 3)
        """
        if not isinstance(data, dict):
            return {"headline": "", "rows": [], "reasons": []}
        stype = data.get("session_type")
        sess = SESSION_LABELS.get(stype, "")
        lap = data.get("lap")
        laps_total = data.get("laps_total")
        if isinstance(laps_total, (int, float)) and laps_total > 0:
            headline = f"Runde {max(0, int(lap or 0)) + 1}/{int(laps_total)}"
        else:
            headline = "Runde %s" % (lap if lap is not None else "-")
        if sess:
            headline += f" · {sess}"

        rows = []
        refuel = data.get("refuel_liters")
        try:
            refuel = float(refuel or 0.0)
        except (TypeError, ValueError):
            refuel = 0.0
        rows.append(("Tanken", f"{refuel:.1f} l" if refuel > 0.05 else "kein Tanken",
                     "#3fb950" if refuel > 0.05 else None))

        change = bool(data.get("change_tires"))
        rec = str(data.get("tire_recommendation") or "-")
        rows.append(("Reifen", rec, "#e3b341" if change else None))

        # 0.5.12.0: Pflichtboxenstop (Coach 1.1.0.2, mandatory_pitstop)
        if bool(data.get("mandatory_pitstop")):
            rows.append(("Pflichtbox", rec if change else "ja", "#e3b341"))

        wear = data.get("wear")
        if isinstance(wear, list) and len(wear) == 4:
            try:
                wp = [max(0, min(100, round(float(w) * 100))) for w in wear]
                rows.append(("Verschleiß FL/FR/RL/RR",
                             "%d/%d/%d/%d %%" % tuple(wp), None))
            except (TypeError, ValueError):
                pass

        fuel = data.get("fuel_left")
        cap = data.get("fuel_capacity")
        try:
            fuel = float(fuel or 0.0)
            try:
                cap = float(cap or 0.0)
            except (TypeError, ValueError):
                cap = 0.0
            # 0.5.12.0: wie der Coach-Pitstop-Reiter "Rest / Kapazitaet"
            rows.append(("Sprit",
                         f"{fuel:.1f} / {cap:.0f} l" if cap > 0 else f"{fuel:.1f} l",
                         None))
        except (TypeError, ValueError):
            pass

        per_lap = data.get("per_lap_measured") or data.get("per_lap_game")
        try:
            per_lap = float(per_lap or 0.0)
            if per_lap > 0:
                rows.append(("Verbrauch", f"{per_lap:.2f} l/Rd", None))
        except (TypeError, ValueError):
            pass

        reasons = [str(r) for r in (data.get("reasons") or [])][:3]
        return {"headline": headline, "rows": rows, "reasons": reasons}


# ---------------------------------------------------------------------------
# Selftest (python coach_strategy.py)
# ---------------------------------------------------------------------------

def _selftest():
    import tempfile

    ok = [0]

    def check(name, cond, info=None):
        ok[0] += 1
        print(("OK " if cond else "FEHLER ") + name + (f" ({info})" if info else ""))
        if not cond:
            raise SystemExit(1)

    with tempfile.TemporaryDirectory() as td:
        tdp = Path(td)
        # Kandidaten: dedupliziert, Override zuerst
        cands = candidate_paths(app_dir=str(tdp), override=str(tdp / HANDOFF_NAME))
        check("Kandidaten: Override zuerst", cands[0] == tdp / HANDOFF_NAME, cands[:2])
        check("Kandidaten: dedupliziert", len(cands) == len(set(str(c).lower() for c in cands)))

        clock = [1000.0]

        def fake_clock():
            return clock[0]

        h = CoachHandoff(clock=fake_clock, app_dir=str(tdp),
                         override=str(tdp / HANDOFF_NAME))
        check("poll ohne Datei: None", h.poll() is None)

        sample = {
            "lap": 2, "laps_total": 8, "session_type": 1,
            "fuel_left": 12.4, "fuel_capacity": 120.0,
            "per_lap_measured": 2.6, "wear": [0.45, 0.38, 0.40, 0.35],
            "refuel_liters": 42.3, "change_tires": True,
            "tire_recommendation": "Reifen wechseln",
            "reasons": ["Tanken: Restdistanz", "Reifenwechsel: Verschleiß"],
            "announce": ["Motor ausschalten"], "ts": 999.0,
        }
        (tdp / HANDOFF_NAME).write_text(json.dumps(sample), encoding="utf-8")

        d = h.poll()
        check("poll liest Handoff", d is not None and d["refuel_liters"] == 42.3)
        check("ts normalisiert zu float", isinstance(d["ts"], float))
        ann = h.pending_announcements(d)
        check("announce einmal geliefert", ann == ["Motor ausschalten"], ann)
        check("announce nicht wiederholt", h.pending_announcements(d) == [])
        sample["ts"] = 1000.5
        (tdp / HANDOFF_NAME).write_text(json.dumps(sample), encoding="utf-8")
        d2 = h.poll()
        check("neues ts: announce wieder da",
              h.pending_announcements(d2) == ["Motor ausschalten"])

        # Alter: aelter als max_age_s gilt als aus
        clock[0] = 1000.0 + 30.0
        check("veraltet (30 s): None", h.poll() is None)
        # Beschädigte Datei: None, kein Crash
        (tdp / HANDOFF_NAME).write_text("{kaputt", encoding="utf-8")
        clock[0] = 1000.0
        check("kaputte JSON: None", h.poll() is None)

        # summary
        h2 = CoachHandoff(clock=fake_clock, app_dir=str(tdp),
                          override=str(tdp / HANDOFF_NAME))
        sample["ts"] = 999.5
        (tdp / HANDOFF_NAME).write_text(json.dumps(sample), encoding="utf-8")
        s = h2.summary(h2.poll())
        check("summary: Kopfzeile", s["headline"].startswith("Runde 3/8"), s["headline"])
        labels = [r[0] for r in s["rows"]]
        check("summary: Tanken/Reifen/Verschleiß-Zeilen",
              "Tanken" in labels and "Reifen" in labels
              and "Verschleiß FL/FR/RL/RR" in labels, labels)
        vals = {r[0]: r[1] for r in s["rows"]}
        check("summary: Verschleiß-Prozente", vals["Verschleiß FL/FR/RL/RR"] == "45/38/40/35 %",
              vals.get("Verschleiß FL/FR/RL/RR"))
        check("summary: Gruende begrenzt", len(s["reasons"]) == 2, s["reasons"])

        # Practice: session_type 0 darf nicht als "fehlt" gelten
        pr = dict(sample, session_type=0, laps_total=0, lap=None,
                  refuel_liters=0.0, change_tires=False,
                  tire_recommendation="-", announce=[], ts=999.9)
        (tdp / HANDOFF_NAME).write_text(json.dumps(pr), encoding="utf-8")
        sp = h2.summary(h2.poll())
        check("Practice: Session-Label erkannt", "Training" in sp["headline"], sp["headline"])
        check("Practice: kein Tanken", dict((r[0], r[1]) for r in sp["rows"])["Tanken"] == "kein Tanken")

    print(f"SELTEST OK ({ok[0]} Prüfungen)")


if __name__ == "__main__":
    _selftest()
