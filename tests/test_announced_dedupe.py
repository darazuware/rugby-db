from pipeline import run
from pipeline.diffs import detect

OFFICIAL = {"id": "lo_1", "team_id": "lo_team_105", "name_en": "Tanielu Tele'a",
            "name_ja": "タニエル ・テレア", "birthdate": "1998-06-16", "slug": "tanielu-tele-a-1"}
ANNOUNCED = {"id": "lo_announced_x", "league": "league-one-d1", "team_id": "lo_team_105",
             "name_en": "Taniel'u Terea", "name_ja": "タニエル・テレア",
             "birthdate": "1998-06-16", "slug": "tanielu-terea"}


def test_announced_entry_matched_by_ja_name_keeps_published_url(monkeypatch):
    monkeypatch.setattr(run.io, "read_manual", lambda *a, **k: [ANNOUNCED])
    merged, added = run._merge_announced_transfers("league-one-d1", [dict(OFFICIAL)])
    assert added == [] and [p["id"] for p in merged] == ["lo_1"]
    assert merged[0]["slug"] == "tanielu-terea"


def test_replaced_announced_entry_is_not_a_departure():
    section, pending = detect.diff_players([OFFICIAL], [OFFICIAL, ANNOUNCED], {})
    assert section["departures"] == [] and pending == {}
