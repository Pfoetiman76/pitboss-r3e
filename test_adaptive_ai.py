# -*- coding: utf-8 -*-
"""Tests fuer die KI-Adaptation-Auswertung (adaptive_ai.py, PitBoss 0.5.14.0).

Lauffaehig als pytest (`pytest test_adaptive_ai.py`) und direkt
(`python test_adaptive_ai.py`) - gleiche Praxis wie test_coach_strategy.py.
"""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import adaptive_ai as aai


SAMPLE_XML = aai._SAMPLE_XML
SAMPLE_SKILL = aai._SAMPLE_SKILL


def _tmp_userdata(td):
    ud = Path(td) / "UserData" / "Player1"
    ud.mkdir(parents=True)
    (ud / aai.AI_FILE).write_text(SAMPLE_XML, encoding="utf-8")
    (ud / aai.SKILL_FILE).write_text(SAMPLE_SKILL, encoding="utf-8")
    return ud


def _parse():
    return {(c["layout_id"], c["class_id"]): c for c in aai.parse_aiadaptation(SAMPLE_XML)}


def test_parse_combos_and_fields():
    combos = aai.parse_aiadaptation(SAMPLE_XML)
    assert len(combos) == 4
    by = _parse()
    assert by[(2011, 3499)]["player_laps"] == [97.506, 91.950]
    assert by[(2011, 3499)]["ai_points"] == [(95, 92.099, 1), (96, 91.851, 2)]
    assert by[(2011, 1710)]["ai_points"] == []       # nur Spielerzeit
    assert by[(2011, 1703)]["player_laps"] == []     # nur KI


def test_parse_broken_xml_returns_empty():
    assert aai.parse_aiadaptation("<kaputt") == []
    assert aai.parse_aiadaptation("<AiAdaptation><latestVersion/></AiAdaptation>") == []


def test_parse_skill_txt():
    act = aai.parse_skill_txt(SAMPLE_SKILL)
    assert act[(2011, 3499)] == (94.2126, 2.0)
    assert aai.parse_skill_txt("a b\n\n1 2 x\n1 2 3") == {(1, 2): (3.0, None)}


def test_names_and_resolution():
    assert aai.layout_name(2011) == "Nürburgring Sprint"
    assert aai.layout_name(0) == ""
    assert aii_layout_fallback()
    names = aai.load_class_names()
    assert names[3499] == "DTM 1992"
    assert names[14240] == "Renault Clio Cup"
    assert aai.resolve_class_id("DTM 1992", names) == 3499
    assert aai.resolve_class_id("R3E Class 14240", names) == 14240
    assert aai.resolve_class_id("Gibtsnicht", names) == 0
    assert aai.class_name(999999, names).startswith("Klasse")


def aii_layout_fallback():
    return aai.layout_name(999999) == "Layout 999999"


def test_evaluate_interpolation():
    res = aai.evaluate(_parse()[(2011, 3499)])
    assert res["kind"] == "ok"
    assert abs(res["rec"] - 95.6) < 0.15


def test_evaluate_extrapolation_clamped():
    res = aai.evaluate(_parse()[(1764, 10977)])
    assert res["kind"] == "est_fast" and 99.0 <= res["rec"] <= aai.SKILL_MAX
    # weit jenseits -> keine Zahl mehr, Richtung reicht
    fast = {"player_laps": [40.0], "ai_points": [(96, 76.411, 1), (97, 76.039, 1)]}
    assert aai.evaluate(fast)["kind"] == "faster"


def test_evaluate_missing_data():
    assert aai.evaluate(_parse()[(2011, 1703)])["kind"] == "noplayer"
    assert aai.evaluate(_parse()[(2011, 1710)])["kind"] == "noai"


def test_fmt_lap():
    assert aai.fmt_lap(92.8071) == "1:32.807"
    assert aai.fmt_lap(61.5) == "1:01.500"
    assert aai.fmt_lap(None) == "-"


def test_adaptive_ai_end_to_end():
    with tempfile.TemporaryDirectory() as td:
        ud = _tmp_userdata(td)
        a = aai.AdaptiveAI(user_dir=str(ud))
        assert a.refresh() is True
        rows = a.rows(layout_id=2011, class_id=3499)
        assert len(rows) == 4
        assert [r[6] for r in rows] == [False, True, False, False]
        assert rows[0][0] == "Hockenheim Short"      # sortiert nach Strecke
        cur = a.current_summary(2011, 3499)
        assert cur["headline"] == "Nürburgring Sprint · DTM 1992"
        labels = dict((r[0], r[1]) for r in cur["rows"])
        assert labels["Deine Bestzeit"] == "1:31.950"
        assert abs(cur["active"][0] - 94.2126) < 1e-6
        assert a.current_summary(0, 0)["rows"] == []
        assert a.current_summary(12345, 6789)["rows"] == []


def test_adaptive_ai_dir_fallback_and_settings():
    with tempfile.TemporaryDirectory() as td:
        ud = _tmp_userdata(td)
        # user_dir darf auch das UserData-Elter sein -> Profil wird gefunden
        a = aai.AdaptiveAI(user_dir=str(ud))
        a.refresh()
        assert a.source == str(ud)
        # Einstellungen: leer = automatisch, Pfad = Override
        cfg = Path(td) / "adaptive_ai.json"
        aai.save_settings(str(ud), path=cfg)
        assert aai.load_settings(path=cfg) == {"user_dir": str(ud)}
        a2 = aai.AdaptiveAI(settings_path=cfg)
        assert a2.user_dir() == ud
        assert a2.refresh() is True
        aai.save_settings("", path=cfg)
        assert aai.load_settings(path=cfg) == {"user_dir": ""}
        # fehlender Ordner: refresh False, kein Crash
        assert aai.AdaptiveAI(user_dir=str(Path(td) / "gibtsnicht")).refresh() is False


if __name__ == "__main__":
    fails = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("OK", name)
            except AssertionError as e:
                fails += 1
                print("FEHLER", name, e)
    print("TESTS OK" if not fails else f"{fails} FEHLER")
    sys.exit(1 if fails else 0)
