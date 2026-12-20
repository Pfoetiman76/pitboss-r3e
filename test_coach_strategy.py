# -*- coding: utf-8 -*-
"""Tests fuer den Setup-Coach-Handoff (coach_strategy.py, PitBoss 0.5.10).

Lauffaehig als pytest (`pytest test_coach_strategy.py`) und direkt
(`python test_coach_strategy.py`) - gleiche Praxis wie test_vr_overlay.py.
"""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import coach_strategy as cs


def _write(root, data, name=cs.HANDOFF_NAME):
    (Path(root) / name).write_text(json.dumps(data), encoding="utf-8")


def _handoff(tmp, clock=None, **kw):
    return cs.CoachHandoff(clock=clock or (lambda: 1000.0),
                          app_dir=str(tmp), override=str(Path(tmp) / cs.HANDOFF_NAME),
                          **kw)


SAMPLE = {
    "lap": 2, "laps_total": 8, "session_type": 1,
    "fuel_left": 12.4, "fuel_capacity": 120.0,
    "per_lap_measured": 2.6, "per_lap_game": 3.19,
    "wear": [0.45, 0.38, 0.40, 0.35], "speed_kmh": 212.0,
    "refuel_liters": 42.3, "change_tires": True,
    "tire_recommendation": "Reifen wechseln",
    "reasons": ["Tanken: Restdistanz", "Reifenwechsel: Verschleiß"],
    "announce": ["Motor ausschalten"], "ts": 999.0,
}


def test_candidate_paths_override_first():
    with tempfile.TemporaryDirectory() as td:
        cands = cs.candidate_paths(app_dir=td, override=str(Path(td) / cs.HANDOFF_NAME))
        assert cands[0] == Path(td) / cs.HANDOFF_NAME
        assert len(cands) == len({str(c).lower() for c in cands})


def test_poll_none_without_file():
    with tempfile.TemporaryDirectory() as td:
        assert _handoff(td).poll() is None


def test_poll_reads_and_normalizes_ts():
    with tempfile.TemporaryDirectory() as td:
        _write(td, SAMPLE)
        d = _handoff(td).poll()
        assert d is not None
        assert d["ts"] == 999.0 and isinstance(d["ts"], float)


def test_poll_stale_returns_none():
    with tempfile.TemporaryDirectory() as td:
        _write(td, SAMPLE)
        h = _handoff(td, clock=lambda: 1000.0 + 60.0)
        assert h.poll() is None


def test_poll_broken_json_returns_none():
    with tempfile.TemporaryDirectory() as td:
        (Path(td) / cs.HANDOFF_NAME).write_text("{kaputt", encoding="utf-8")
        assert _handoff(td).poll() is None


def test_poll_missing_ts_returns_none():
    with tempfile.TemporaryDirectory() as td:
        _write(td, {k: v for k, v in SAMPLE.items() if k != "ts"})
        assert _handoff(td).poll() is None


def test_announce_once_per_ts():
    with tempfile.TemporaryDirectory() as td:
        _write(td, SAMPLE)
        h = _handoff(td)
        d = h.poll()
        assert h.pending_announcements(d) == ["Motor ausschalten"]
        assert h.pending_announcements(d) == []          # nicht wiederholen
        _write(td, dict(SAMPLE, ts=1000.5))
        d2 = h.poll()
        assert h.pending_announcements(d2) == ["Motor ausschalten"]  # neues Update


def test_announce_empty_and_nonlist_safe():
    with tempfile.TemporaryDirectory() as td:
        _write(td, dict(SAMPLE, announce=[], ts=999.5))
        h = _handoff(td)
        assert h.pending_announcements(h.poll()) == []
    with tempfile.TemporaryDirectory() as td:
        _write(td, dict(SAMPLE, announce=None, ts=999.5))
        h = _handoff(td)
        assert h.pending_announcements(h.poll()) == []


def test_summary_rows_and_reasons():
    with tempfile.TemporaryDirectory() as td:
        _write(td, SAMPLE)
        s = _handoff(td).summary(_handoff(td).poll())
        assert s["headline"] == "Runde 3/8 · Rennen"
        vals = {r[0]: r[1] for r in s["rows"]}
        assert vals["Tanken"] == "42.3 l"
        assert vals["Reifen"] == "Reifen wechseln"
        assert vals["Verschleiß FL/FR/RL/RR"] == "45/38/40/35 %"
        assert vals["Verbrauch"] == "2.60 l/Rd"
        assert len(s["reasons"]) == 2


def test_summary_no_refuel():
    with tempfile.TemporaryDirectory() as td:
        _write(td, dict(SAMPLE, refuel_liters=0.0, change_tires=False,
                        tire_recommendation="kein Wechsel (schnellster Stop)",
                        ts=999.5))
        s = _handoff(td).summary(_handoff(td).poll())
        vals = {r[0]: r[1] for r in s["rows"]}
        assert vals["Tanken"] == "kein Tanken"


def test_summary_practice_session_type_zero():
    """Lektion aus Coach PR #26: session_type 0 (Practice) ist gueltig."""
    with tempfile.TemporaryDirectory() as td:
        _write(td, dict(SAMPLE, session_type=0, laps_total=0, lap=None,
                        refuel_liters=0.0, change_tires=False,
                        tire_recommendation="-", announce=[], ts=999.5))
        s = _handoff(td).summary(_handoff(td).poll())
        assert "Training" in s["headline"]


def test_summary_bad_wear_is_skipped():
    with tempfile.TemporaryDirectory() as td:
        _write(td, dict(SAMPLE, wear=[0.5, 0.5, 0.5], ts=999.5))
        s = _handoff(td).summary(_handoff(td).poll())
        assert all(r[0] != "Verschleiß FL/FR/RL/RR" for r in s["rows"])


def _run_direct():
    import inspect
    mod = sys.modules[__name__]
    n, failed = 0, []
    for name, fn in sorted(vars(mod).items()):
        if name.startswith("test_") and inspect.isfunction(fn):
            n += 1
            try:
                fn()
                print("OK", name)
            except AssertionError as e:
                failed.append(name)
                print("FEHLER", name, e)
    print(f"{n - len(failed)}/{n} Tests OK")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    _run_direct()


def test_summary_mandatory_pitstop_row():
    # 0.5.12.0: Pflichtbox-Zeile nur wenn der Coach mandatory_pitstop sendet
    data = dict(SAMPLE)
    data["mandatory_pitstop"] = True
    s = cs.CoachHandoff().summary(data)
    labels = [r[0] for r in s["rows"]]
    assert "Pflichtbox" in labels
    row = next(r for r in s["rows"] if r[0] == "Pflichtbox")
    assert row[2] == "#e3b341"
    # ohne Flag keine Zeile
    s2 = cs.CoachHandoff().summary(dict(SAMPLE))
    assert "Pflichtbox" not in [r[0] for r in s2["rows"]]


def test_summary_fuel_with_capacity():
    # 0.5.12.0: Sprit-Zeile wie der Coach-Reiter "Rest / Kapazitaet"
    s = cs.CoachHandoff().summary(dict(SAMPLE))
    row = next(r for r in s["rows"] if r[0] == "Sprit")
    assert row[1] == "12.4 / 120 l"
    no_cap = dict(SAMPLE)
    no_cap["fuel_capacity"] = 0
    row2 = next(r for r in cs.CoachHandoff().summary(no_cap)["rows"] if r[0] == "Sprit")
    assert row2[1] == "12.4 l"
