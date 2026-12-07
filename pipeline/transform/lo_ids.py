"""リーグワンのチームID・選手IDをシーズンをまたいで固定する。

league-one.jp は新シーズンごとに /team/{id} と /player/{id} を全部振り直す
（2026-27 で確認）。サイトの URL・data/manual の参照・差分検知は ID が頼りなので、
前回 master と突合できたものは従来の ID を引き継ぐ。
"""
from __future__ import annotations

import re
from typing import Optional

from pipeline import io
from pipeline.schemas import normalize_name_en

LEAGUES = ("league-one-d1", "league-one-d2", "league-one-d3")

# 同じチームの別名（改称の新旧と、順位表の略称）。次に改称があればここに足す。
TEAM_ALIASES = (
    ("静岡ブルーレヴズ", "ヤマハ静岡ブルーレヴズ"),
    ("東芝ブレイブルーパス東京", "東芝ブレイブルーパス武蔵"),
    ("三重ホンダヒート", "栃木ホンダヒート"),
    ("NECグリーンロケッツ東葛", "JR東日本グリーンウォリアーズ東葛", "グリーンウォリアーズ東葛"),
    ("狭山セコムラガッツ", "川越狭山セコムラガッツ"),
    ("埼玉パナソニックワイルドナイツ", "埼玉ワイルドナイツ"),
    ("東京サントリーサンゴリアス", "東京サンゴリアス"),
    ("リコーブラックラムズ東京", "ブラックラムズ東京"),
    ("マツダスカイアクティブズ広島", "スカイアクティブズ広島"),
)


def _ja_key(name: str) -> str:
    return re.sub(r"[\s・･=＝]", "", name)


class Resolver:
    def __init__(self, teams: list[dict], players: list[dict]):
        self._teams = {t["name_ja"]: t["id"] for t in teams if t.get("name_ja")}
        index: dict[tuple, set[tuple[str, str]]] = {}
        for p in players:
            if not re.fullmatch(r"lo_\d+", p["id"]):
                continue
            for key in self._keys(p.get("name_en"), p.get("name_ja"), p.get("birthdate")):
                index.setdefault(key, set()).add((p["id"][3:], p.get("slug")))
        # 同じキーに別IDが複数ある場合は同定できないので使わない
        self._players = {k: next(iter(v)) for k, v in index.items() if len(v) == 1}

    @classmethod
    def from_master(cls) -> "Resolver":
        teams = [t for lg in LEAGUES for t in io.read_records(io.teams_path(lg))]
        players = [p for lg in LEAGUES for p in io.read_records(io.players_path(lg))]
        return cls(teams, players)

    @staticmethod
    def _keys(name_en: Optional[str], name_ja: Optional[str], birthdate: Optional[str]):
        if not birthdate:
            return []
        keys = []
        if name_en:
            keys.append(("en", normalize_name_en(name_en), birthdate))
        if name_ja:
            keys.append(("ja", _ja_key(name_ja), birthdate))
        return keys

    def team(self, site_tid: str, name_ja: Optional[str]) -> str:
        """サイトのチーム番号 → 固定する番号。未知のチームはサイトの番号のまま。"""
        group = next((g for g in TEAM_ALIASES if name_ja in g), ())
        for name in (name_ja, *group):
            if name in self._teams:
                return self._teams[name].removeprefix("lo_team_")
        return site_tid

    def player(self, raw: dict) -> Optional[tuple[str, str]]:
        """前回 master の (番号, slug)。同定できなければ None。"""
        for key in self._keys(raw.get("name_en"), raw.get("name_ja"), raw.get("birthdate")):
            if key in self._players:
                return self._players[key]
        return None
