from pipeline.diffs import detect
from pipeline.scrape import all_rugby
from pipeline.transform import lo_ids

PREV_PLAYER = {"id": "lo_100", "slug": "taro-yamada-100", "name_en": "Taro YAMADA",
               "name_ja": "山田 太郎", "birthdate": "2000-01-01", "team_id": "lo_team_103"}


def resolver():
    return lo_ids.Resolver([{"id": "lo_team_103", "name_ja": "東芝ブレイブルーパス東京"}], [PREV_PLAYER])


def test_team_id_kept_across_rename():
    assert resolver().team("129", "東芝ブレイブルーパス武蔵") == "103"
    assert resolver().team("149", "丸和MOMOTARO’S成田") == "149"


def test_player_id_and_slug_kept():
    raw = {"name_en": "Taro Yamada", "name_ja": "山田 太郎", "birthdate": "2000-01-01"}
    assert resolver().player(raw) == ("100", "taro-yamada-100")
    assert resolver().player({**raw, "birthdate": "2001-01-01"}) is None


def test_national_carry_over_only_for_full_squads():
    prev = [{"id": "a", "team_id": "japan", "source": "all.rugby"},
            {"id": "b", "team_id": "fiji", "source": "all.rugby"}]
    assert [p["id"] for p in all_rugby._carry_over_national(prev, [], {"japan"})] == ["a"]


def test_promotion_is_not_signing_or_departure():
    p = {"id": "lo_1", "name_en": "A", "team_id": "lo_team_113"}
    diffs, pending = detect.run_all(
        {"league-one-d2": [], "league-one-d3": [p]},
        {"league-one-d2": [p], "league-one-d3": []},
    )
    assert diffs["league-one-d3"]["signings"] == []
    assert diffs["league-one-d2"]["pending_departures"] == [] and pending["league-one-d2"] == {}


def test_bulk_roster_change_makes_no_join_articles():
    from pipeline import news_gen
    diff = {"league": "league-one-d1", "signings": [{"id": str(i)} for i in range(11)],
            "transfers": [], "departures": [], "first_caps": [{"id": "x"}]}
    out = news_gen.drop_bulk_roster_events(diff)
    assert out["signings"] == [] and out["first_caps"] == [{"id": "x"}]
