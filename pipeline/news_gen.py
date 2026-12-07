"""P3-1: 差分 → テンプレ記事生成（05 自動更新 / 差分検知→ニュース自動生成）。

    python3 -m pipeline.news_gen [--date YYYY-MM-DD]

`_meta/diff/{date}_{league}.json`（P1-8 pipeline.diffs.detect の出力）を読み、
LLM を使わずテンプレ穴埋めのみで `src/content/news/*.md` を生成する（原則2: 事実の創作禁止）。
本文はテンプレ文＋master の値＋関連選手ページへのリンクのみ。背景説明・感想・展望は書かない。

処理する差分イベント（05の表に対応）:
  - signings / transfers（team_id 変化） → 「{選手名}が{チーム名}に加入」
    （05の表は1行にまとめて同一テンプレを指定しているため、transfers は to_team_id で加入扱いにする）
  - departures（detect.py 側で既に「2回連続消失」確認済みのもののみ渡ってくる） →
    「{選手名}が{チーム名}を退団」
  - first_caps → 「{選手名}が{国}代表初キャップ」
  - caps_updates → 1件ずつは作らず、ISO週（YYYY-Www）単位で
    `_meta/news/caps_updates_{league}_{isoweek}.json` に累積し、週次まとめ記事を生成する
    （同じ週の間は同一 slug の記事を上書き更新＝冪等）
  - newly_finished_rounds → master の matches を引いてスコア表のみの「{リーグ}第{節}節 結果まとめ」

保守的な設計判断（00 の原則5「判断に迷ったら最も保守的」に従い明記）:
  - 選手名 / チーム名 / 代表国名など、テンプレの穴埋めに必要な値が欠けている場合は
    その記事を生成しない（空欄を残さない・捏造しない）。
  - 選手ページへのリンクは、対象 id が「現在の」master players に存在し slug が
    引けるときのみ張る。退団済みで master から消えた id は平文の氏名のみにする。
  - departures と transfers は detect.diff_players() 内で id 単位に排他的に分類される
    （同じ実行で同じ id が両方に載ることはない）ため、「移籍先検出時は移籍記事に統合」の
    ための追加の突合ロジックは実装しない。リーグをまたぐ移籍（退団後に別リーグで signings
    として出現）はソースごとに id 体系が異なり安全に突合できないため統合しない
    （誤って統合するより退団記事と加入記事が別々に出る方が保守的）。
"""
from __future__ import annotations

import argparse
import re
from dataclasses import dataclass, field
from datetime import date as date_cls, datetime
from pathlib import Path
from typing import Optional

from pipeline import io, news_verify, player_links

LEAGUE_LABEL_JA: dict[str, str] = {
    "league-one-d1": "リーグワン",
    "league-one-d2": "リーグワン",
    "league-one-d3": "リーグワン",
    "top14": "Top14",
    "super-rugby": "スーパーラグビー",
    "urc": "URC",
    "premiership": "プレミアシップ",
    "nrl": "NRL",
    "national": "代表",
    "sevens-national": "セブンズ代表",
    "age-grade": "年代別代表",
    "university": "大学",
    "highschool": "高校",
}

NEWS_DIR = io.REPO_ROOT / "src" / "content" / "news"
NEWS_META_DIR = io.META_DIR / "news"

# 海外リーグ: 1件ずつの加入/退団記事は薄すぎる（カタカナ表記も無い外国人選手が大半）ため、
# notable_overseas_players.json に載っていない選手はISO週単位のダイジェストにまとめる。
OVERSEAS_LEAGUES = {"top14", "super-rugby", "urc", "premiership", "nrl", "mlr"}


def league_label(league: str) -> str:
    return LEAGUE_LABEL_JA.get(league, league)


# --- チーム名 → チームページURL 解決（相互リンク用） -------------------------
# data/teams.json（サイトのURL生成元）を単一の真実として使う。日本語チーム名／
# エイリアスに一致したときだけ /teams/{league}/{slug}/ を返す。一致しなければ None
# （＝平文のまま。大学・海外下部リーグ等ページが無いチームはリンクしない）。
_TEAM_URL_CACHE: Optional[dict[str, str]] = None


def _build_team_url_map() -> dict[str, str]:
    global _TEAM_URL_CACHE
    if _TEAM_URL_CACHE is not None:
        return _TEAM_URL_CACHE
    m: dict[str, str] = {}
    teams = io.read_json(io.REPO_ROOT / "data" / "teams.json", default=[])
    for t in teams or []:
        slug, lg = t.get("slug"), t.get("league")
        if not slug or not lg or slug == "2025-26":
            continue
        url = f"/teams/{lg}/{slug}/"
        for key in (t.get("team_name"), t.get("team_en_name")):
            if key:
                m.setdefault(key.strip(), url)
    # team_names_jp.json のエイリアス／日本語名も引けるようにする
    names_jp = io.read_json(io.REPO_ROOT / "data" / "team_names_jp.json", default={})
    for lg_map in (names_jp or {}).values():
        if not isinstance(lg_map, dict):
            continue
        for data in lg_map.values():
            jp = (data or {}).get("jp")
            url = m.get(jp) if jp else None
            if not url:
                continue
            for alias in (data.get("aliases") or []):
                m.setdefault(alias.strip(), url)
    _TEAM_URL_CACHE = m
    return m


def team_url(name: Optional[str]) -> Optional[str]:
    if not name:
        return None
    return _build_team_url_map().get(name.strip())


def team_md(name: Optional[str]) -> Optional[str]:
    """チーム名（ページがあれば Markdown リンク、無ければ平文）。名称不明なら None。"""
    if not name:
        return None
    url = team_url(name)
    return f"[{name}]({url})" if url else name


# --- 検証済み Instagram 投稿リンク（手動キュレーション） -----------------------
# data/manual/instagram_embeds.json に「本人公式アカウントをブラウザで確認済み」の
# 投稿だけを player_id 単位で置く。捏造・未確認アカウントは載せない（03_VALIDATION）。
_IG_EMBEDS_CACHE: Optional[dict[str, dict]] = None


def _ig_embeds() -> dict[str, dict]:
    global _IG_EMBEDS_CACHE
    if _IG_EMBEDS_CACHE is None:
        raw = io.read_json(io.MANUAL_DIR / "instagram_embeds.json", default={})
        _IG_EMBEDS_CACHE = {k: v for k, v in (raw or {}).items()
                            if isinstance(v, dict) and v.get("permalink")}
    return _IG_EMBEDS_CACHE


def instagram_link(permalink: str, label: str) -> str:
    """埋め込みは掲載しない（アフィリエイト審査対応）。投稿への通常リンクだけを出す。"""
    return f"[{label} のInstagram投稿を見る]({permalink})"


def team_display_name(team: Optional[dict]) -> Optional[str]:
    """team_id → 表示名（name_ja優先、無ければname_en）。master.ts teamDisplayName と同じ規則。"""
    if not team:
        return None
    return team.get("name_ja") or team.get("name_en") or None


def player_display_name(entry: dict) -> Optional[str]:
    # JRFU 発表ページの注記記号（※1. 等）が氏名に混入している場合は除く
    return news_verify.strip_footnote(entry.get("name_ja") or entry.get("name_en")) or None


def player_link(entry: dict, players_by_id: dict[str, dict]) -> Optional[str]:
    """現master に存在する id のみリンクにする。個別ページがある選手は /players/{slug}/、
    それ以外はチーム名簿アンカー（行き先が無ければ None=平文）。規則は pipeline/player_links.py。"""
    p = players_by_id.get(entry.get("id"))
    if not p or not p.get("slug"):
        return None
    return player_links.player_href(p)


def _player_md(entry: dict, players_by_id: dict[str, dict]) -> Optional[str]:
    """氏名（リンクが張れれば Markdown リンク、無ければ平文）。氏名不明なら None。"""
    name = player_display_name(entry)
    if not name:
        return None
    link = player_link(entry, players_by_id)
    return f"[{name}]({link})" if link else name


# --- カタカナ表記の付記（外国人選手・name_ja未設定時のみ） -------------------
# data/manual/kana_overrides.json（03_VALIDATION手順で確定させたものだけ）を参照する。
_KANA_OVERRIDES_CACHE: Optional[dict[str, str]] = None


def _kana_overrides() -> dict[str, str]:
    global _KANA_OVERRIDES_CACHE
    if _KANA_OVERRIDES_CACHE is None:
        _KANA_OVERRIDES_CACHE = io.read_manual("kana_overrides.json", default={})
    return _KANA_OVERRIDES_CACHE


def _player_display_with_kana(entry: dict, players_by_id: dict[str, dict]) -> Optional[str]:
    """氏名（リンクが張れればMarkdownリンク）。name_ja未設定の外国人選手には
    kana_overrides.jsonの確定カタカナ表記があれば「英語表記（カタカナ）」で併記する。"""
    name = player_display_name(entry)
    if not name:
        return None
    kana = None if entry.get("name_ja") else _kana_overrides().get(entry.get("id"))
    display = f"{name}（{kana}）" if kana else name
    link = player_link(entry, players_by_id)
    return f"[{display}]({link})" if link else display


# --- 海外リーグ: 個別記事にする選手（notable）の判定 -------------------------
# data/manual/notable_overseas_players.json に id を明示登録した選手だけ個別記事化する。
# 登録基準（いずれかを満たし、人が事実確認したもののみ。自動判定はしない）:
#   1. 日本に縁がある: 学校またはクラブで日本でプレーした経験がある
#   2. 代表歴がある: 自国・出身国・縁のある国のいずれかでU19/U20/U23〜本代表の経歴がある
_NOTABLE_OVERSEAS_CACHE: Optional[set[str]] = None


def _notable_overseas_ids() -> set[str]:
    global _NOTABLE_OVERSEAS_CACHE
    if _NOTABLE_OVERSEAS_CACHE is None:
        raw = io.read_manual("notable_overseas_players.json", default={})
        _NOTABLE_OVERSEAS_CACHE = set(raw.keys()) if isinstance(raw, dict) else set(raw or [])
    return _NOTABLE_OVERSEAS_CACHE


@dataclass
class Article:
    slug: str
    title: str
    body: str
    tags: list[str] = field(default_factory=list)
    pub_date: str = ""
    source_diff: str = ""
    category: str = "NEWS"
    noindex: bool = False
    updated_date: str = ""
    draft: bool = False

    def filename(self) -> str:
        return f"{self.slug}.md"

    def to_markdown(self) -> str:
        tags_yaml = "[" + ", ".join(f'"{t}"' for t in self.tags) + "]"
        lines = [
            "---",
            f'title: "{self.title}"',
            f"pubDate: {self.pub_date}",
            *([f"updatedDate: {self.updated_date}"] if self.updated_date else []),
            f'category: "{self.category}"',
            f"tags: {tags_yaml}",
            f'source_diff: "{self.source_diff}"',
            f"draft: {'true' if self.draft else 'false'}",
            *(["noindex: true"] if self.noindex else []),
            "---",
            "",
            self.body.rstrip(),
            "",
        ]
        return "\n".join(lines)


# ---------------------------------------------------------------------------
# 記事ビルダー（すべて純関数。ファイルI/Oは行わない）
# ---------------------------------------------------------------------------

def build_join_articles(diff: dict, *, players_by_id: dict[str, dict], teams_by_id: dict[str, dict],
                        pub_date: str, source_diff: str) -> tuple[list[Article], list[dict]]:
    """個別記事のリストと、海外リーグかつnotable未登録のため週次ダイジェストに回す
    エントリのリストを返す（後者は main() 側で状態ファイルに累積する）。"""
    league = diff["league"]
    label = league_label(league)
    overseas = league in OVERSEAS_LEAGUES
    notable_ids = _notable_overseas_ids() if overseas else set()
    events: list[tuple[dict, Optional[str]]] = [(e, e.get("team_id")) for e in diff.get("signings", [])]
    events += [(e, e.get("to_team_id")) for e in diff.get("transfers", [])]

    articles: list[Article] = []
    weekly_entries: list[dict] = []
    for entry, team_id in events:
        name = player_display_name(entry)
        team_name = team_display_name(teams_by_id.get(team_id))
        if not name or not team_name:
            continue
        pid = entry["id"]
        if overseas and pid not in notable_ids:
            weekly_entries.append({"id": pid, "name_en": entry.get("name_en"),
                                   "name_ja": entry.get("name_ja"), "team_id": team_id})
            continue
        who = _player_display_with_kana(entry, players_by_id) or name
        title = f"{name}が{team_name}に加入"
        body = f"{who}が{team_md(team_name)}（{label}）に加入した。"
        slug = f"{league}-join-{pid}-{pub_date}"
        articles.append(Article(slug=slug, title=title, body=body, tags=[label, "加入"],
                                pub_date=pub_date, source_diff=source_diff, draft=True))
    return articles, weekly_entries


def build_departure_articles(diff: dict, *, players_by_id: dict[str, dict], teams_by_id: dict[str, dict],
                             pub_date: str, source_diff: str) -> tuple[list[Article], list[dict]]:
    league = diff["league"]
    label = league_label(league)
    overseas = league in OVERSEAS_LEAGUES
    notable_ids = _notable_overseas_ids() if overseas else set()
    articles: list[Article] = []
    weekly_entries: list[dict] = []
    for entry in diff.get("departures", []):
        name = player_display_name(entry)
        team_id = entry.get("team_id")
        team_name = team_display_name(teams_by_id.get(team_id))
        if not name or not team_name:
            continue
        pid = entry["id"]
        if overseas and pid not in notable_ids:
            weekly_entries.append({"id": pid, "name_en": entry.get("name_en"),
                                   "name_ja": entry.get("name_ja"), "team_id": team_id})
            continue
        who = _player_display_with_kana(entry, players_by_id) or name
        title = f"{name}が{team_name}を退団"
        body = f"{who}が{team_md(team_name)}（{label}）を退団した。"
        slug = f"{league}-departure-{pid}-{pub_date}"
        articles.append(Article(slug=slug, title=title, body=body, tags=[label, "退団"],
                                pub_date=pub_date, source_diff=source_diff, draft=True))
    return articles, weekly_entries


def merge_weekly_entries(existing: list[dict], new_entries: list[dict]) -> list[dict]:
    """id単位でマージ。team_id/name等は最新の値で上書き（同一週内で複数回移籍することは想定しない）。"""
    by_id: dict[str, dict] = {e["id"]: dict(e) for e in existing}
    for e in new_entries:
        by_id[e["id"]] = {**by_id.get(e["id"], {}), **e}
    return [by_id[k] for k in sorted(by_id)]


def build_join_weekly_article(league: str, iso_week: str, entries: list[dict], *,
                              players_by_id: dict[str, dict], teams_by_id: dict[str, dict],
                              pub_date: str, source_diff: str) -> Optional[Article]:
    if not entries:
        return None
    label = league_label(league)
    lines: list[str] = []
    for entry in sorted(entries, key=lambda e: e["id"]):
        name = player_display_name(entry)
        team_name = team_display_name(teams_by_id.get(entry.get("team_id")))
        if not name or not team_name:
            continue
        # 名簿の読み込み直し・所属誤判定を「加入」と書かないよう、master で裏付けが取れる行だけ載せる
        if not news_verify.join_verified(league, entry["id"], entry.get("team_id")):
            continue
        who = _player_display_with_kana(entry, players_by_id) or name
        prev = news_verify.previous_team(league, entry["id"])
        lines.append(f"- {who}が{team_md(team_name)}に加入" + (f"（前所属: {prev}）" if prev else ""))
    if not lines:
        return None
    title = f"{label}週間加入まとめ（{iso_week}）"
    lead = (f"{iso_week}に{label}の所属選手データで、新たな所属先が確認された選手は{len(lines)}名。"
            "前所属は各選手の経歴データに基づく。")
    body = "\n".join([lead, "", *lines])
    slug = f"{league}-join-weekly-{iso_week}"
    return Article(slug=slug, title=title, body=body, tags=[label, "加入"],
                   pub_date=pub_date, source_diff=source_diff)


def build_departure_weekly_article(league: str, iso_week: str, entries: list[dict], *,
                                   players_by_id: dict[str, dict], teams_by_id: dict[str, dict],
                                   pub_date: str, source_diff: str) -> Optional[Article]:
    if not entries:
        return None
    label = league_label(league)
    lines: list[str] = []
    for entry in sorted(entries, key=lambda e: e["id"]):
        name = player_display_name(entry)
        team_name = team_display_name(teams_by_id.get(entry.get("team_id")))
        if not name or not team_name:
            continue
        who = _player_display_with_kana(entry, players_by_id) or name
        lines.append(f"- {who}が{team_md(team_name)}を退団")
    if not lines:
        return None
    title = f"{label}週間退団まとめ（{iso_week}）"
    body = "\n".join(lines)
    slug = f"{league}-departure-weekly-{iso_week}"
    return Article(slug=slug, title=title, body=body, tags=[label, "退団"],
                   pub_date=pub_date, source_diff=source_diff)


def build_first_cap_articles(diff: dict, *, players_by_id: dict[str, dict],
                             pub_date: str, source_diff: str) -> list[Article]:
    league = diff["league"]
    label = league_label(league)
    articles: list[Article] = []
    for entry in diff.get("first_caps", []):
        name = player_display_name(entry)
        team = entry.get("team")
        if not name or not team:
            continue
        who = _player_md(entry, players_by_id) or name
        title = f"{name}が{team}代表初キャップ"
        body = f"{who}が{team}代表で初キャップを記録した。"
        slug = f"{league}-first-cap-{entry['id']}-{pub_date}"
        articles.append(Article(slug=slug, title=title, body=body, tags=[label, "初キャップ"],
                                pub_date=pub_date, source_diff=source_diff))
    return articles


def build_round_result_articles(diff: dict, *, matches_by_id: dict[str, dict], teams_by_id: dict[str, dict],
                                pub_date: str, source_diff: str) -> list[Article]:
    league = diff["league"]
    label = league_label(league)
    articles: list[Article] = []
    for rnd in diff.get("newly_finished_rounds", []):
        round_no = rnd.get("round")
        season = rnd.get("season")
        if round_no is None:
            continue
        rows: list[tuple[str, int, int, str]] = []
        for mid in rnd.get("match_ids", []):
            m = matches_by_id.get(mid)
            if not m:
                continue
            home = team_display_name(teams_by_id.get(m.get("home_team_id")))
            away = team_display_name(teams_by_id.get(m.get("away_team_id")))
            hs, aws = m.get("home_score"), m.get("away_score")
            if not home or not away or hs is None or aws is None:
                continue
            rows.append((home, hs, aws, away))
        if not rows:
            continue
        title = f"{label}第{round_no}節 結果まとめ"
        lines = ["| ホーム | スコア | アウェイ |", "| :--- | :---: | :--- |"]
        for home, hs, aws, away in rows:
            lines.append(f"| {team_md(home)} | {hs} - {aws} | {team_md(away)} |")
        body = "\n".join(lines)
        slug = f"{league}-round-{round_no}-{season or pub_date}"
        articles.append(Article(slug=slug, title=title, body=body, tags=[label, "結果"],
                                pub_date=pub_date, source_diff=source_diff))
    return articles


def _call_up_title(ev: dict, label: str) -> tuple[str, int]:
    raw_title = (ev.get("title") or "").strip()
    base = raw_title.replace("のお知らせ", "").strip() or f"{label} 招集メンバー"
    return base, ev.get("member_count") or len(ev.get("members", []))


def _call_up_body(ev: dict, players_by_id: dict[str, dict], *, compact: bool = False,
                  photo_heading: str = "##") -> list[str]:
    """招集イベント1件の本文行（期間・会場・構成・メンバー・新規選出）。
    compact=True はメンバーを氏名のみ1行に並べ、写真を載せない（年間まとめの過去分用）。"""
    members = ev.get("members", [])
    lines: list[str] = []
    if ev.get("start_date"):
        lines.append(f"- 期間: {ev['start_date']}〜")
    if ev.get("venue"):
        lines.append(f"- 会場: {ev['venue']}")
    lines.append("")

    stats_lines = _call_up_stats_lines(members, players_by_id)
    if stats_lines:
        lines.append("**メンバー構成**")
        lines.extend(stats_lines)
        lines.append("")

    group_label = {"FW": "FW（フォワード）", "BK": "BK（バックス）"}
    seen_groups = [g for g in ("FW", "BK") if any(m.get("position_group") == g for m in members)]
    other = [m for m in members if m.get("position_group") not in ("FW", "BK")]
    groups = [(group_label[g], [m for m in members if m.get("position_group") == g]) for g in seen_groups]
    if other:
        groups.append(("その他", other))
    for head, ms in groups:
        if compact:
            names = [_player_md(m, players_by_id) or player_display_name(m) for m in ms]
            lines.append(f"**{head}**: " + "、".join(x for x in names if x))
        else:
            lines.append(f"**{head}**")
            lines.extend(_call_up_member_line(m, players_by_id) for m in ms)
        lines.append("")

    # 検証済みInstagram投稿（本人公式アカウントのみ）へのリンクをメンバー順に並べる。
    # キーは選手ページのslug（選手ページ側と共有）。
    embeds = {} if compact else _ig_embeds()
    def _emb_for(m: dict) -> Optional[dict]:
        p = players_by_id.get(m.get("id"))
        return embeds.get(p.get("slug")) if p and p.get("slug") else None
    photo_members = [m for m in members if _emb_for(m)]
    if photo_members:
        lines.append(f"{photo_heading} 選手のInstagram")
        lines.append("")
        for m in photo_members:
            emb = _emb_for(m)
            name = _player_md(m, players_by_id) or player_display_name(m) or ""
            acct = emb.get("account")
            label = f"@{acct}" if acct else player_display_name(m)
            lines.append(f"- {name}：{instagram_link(emb['permalink'], label)}")
        lines.append("")

    new_members = ev.get("new_members", [])
    if ev.get("has_previous") and new_members:
        names = [_player_md(m, players_by_id) or player_display_name(m) for m in new_members]
        names = [x for x in names if x]
        if names:
            lines.append("**前回招集から新たに選出**")
            lines.append("、".join(names))
            lines.append("")
    return lines


def build_call_up_articles(diff: dict, *, players_by_id: dict[str, dict],
                           pub_date: str, source_diff: str) -> list[Article]:
    """gap B: 招集・合宿メンバー発表イベント（diff["call_ups"]）→ ロースター記事。

    本文はイベントの事実（期間・会場・メンバー一覧＋選手ページリンク）と、前回招集からの
    「新たに選出された選手」（機械的差分）のみ。「復帰」等の含意や展望は書かない
    （03_VALIDATION 原則2）。slug は news_id 由来で冪等（再実行で同一記事を上書き）。
    公開記事は main() で年間まとめ（build_call_up_rollup_article）に集約する。
    """
    league = diff["league"]
    label = league_label(league)
    articles: list[Article] = []
    for ev in diff.get("call_ups", []):
        news_id = ev.get("news_id")
        if not news_id or not ev.get("members"):
            continue
        base, n = _call_up_title(ev, label)
        lines = [f"{base}（{n}名）が発表された。", "", *_call_up_body(ev, players_by_id)]
        tags = [label, "招集"]
        if ev.get("kind") == "camp":
            tags.append("合宿")
        articles.append(Article(slug=f"{league}-callup-{news_id}", title=f"{base}（{n}名）",
                                body="\n".join(lines).rstrip(), tags=tags,
                                pub_date=pub_date, source_diff=source_diff))
    return articles


CALLUP_TEAM_NAME = {"national": "男子日本代表"}
_CALLUP_MARK = re.compile(r"^<!-- callup:(\d+) (\d{4}-\d{2}-\d{2}) -->$", re.M)
_CALLUP_GROUP = re.compile(r"^\*\*(FW（フォワード）|BK（バックス）|その他)\*\*$")


def call_up_section(news_id: str, pub_date: str, title: str, body: str) -> str:
    """招集記事1件の本文（冒頭の「…が発表された。」を除いたもの）を年間まとめの節にする。"""
    lines = body.strip().split("\n")
    if lines and lines[0].endswith("が発表された。"):
        lines = lines[1:]
    text = re.sub(r"^## 選手のInstagram$", "### 選手のInstagram", "\n".join(lines).strip(), flags=re.M)
    return f"<!-- callup:{news_id} {pub_date} -->\n## {title}\n\n{text}\n"


def compact_call_up_section(sec: str) -> str:
    """過去の発表の節を、メンバーは氏名のみ1行・写真なしに畳む（文言・リンクは保持。冪等）。"""
    out: list[str] = []
    names: list[str] = []
    group: Optional[str] = None
    photo = False

    def flush() -> None:
        nonlocal group
        if group:
            out.extend([f"**{group}**: " + "、".join(names), ""])
            names.clear()
            group = None

    for line in sec.split("\n"):
        if re.match(r"^#{2,3} (選手フォト|選手のInstagram)$", line):
            flush()
            photo = True
            continue
        if photo and not line.startswith("**"):
            continue
        photo = False
        g = _CALLUP_GROUP.match(line)
        if g:
            flush()
            group = g.group(1)
            continue
        if group and line.startswith("- "):
            names.append(re.match(r"^- (.*?)(（.*）)?$", line).group(1))
            continue
        if group and not line.strip():
            continue
        flush()
        out.append(line)
    flush()
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip() + "\n"


def build_call_up_rollup_article(league: str, year: str, existing_md: Optional[str],
                                 new_sections: list[str], *, today: str = "") -> Optional[Article]:
    """招集・合宿メンバー発表を年単位の1記事にまとめる（発表ごとの記事はメンバーの大半が重なり
    似た記事が量産されるため作らない。docs/adsense/11_THIN_CONTENT_PLAN.md）。
    既存記事の節は手修正を保つためそのまま使い（追記方式）、同じ発表は二重に載せない。
    新しい順に並べ、最新の節だけ全メンバー詳細と写真、それ以前は compact_call_up_section で畳む。"""
    label = league_label(league)
    team = CALLUP_TEAM_NAME.get(league, label)
    body = ""
    tags = [label, "招集"]
    if existing_md:
        m = re.match(r"\A---\n(.*?)\n---\n(.*)\Z", existing_md, re.S)
        body = m.group(2) if m else ""
        t = re.search(r"^tags:\s*\[(.*)\]$", m.group(1), re.M) if m else None
        if t:
            tags = [x.strip().strip('"') for x in t.group(1).split(",") if x.strip()]
    starts = [mm.start() for mm in _CALLUP_MARK.finditer(body)]
    secs = {}
    for i, st in enumerate(starts):
        sec = body[st:starts[i + 1] if i + 1 < len(starts) else len(body)].strip() + "\n"
        mm = _CALLUP_MARK.match(sec)
        secs[mm.group(1)] = (mm.group(2), sec)
    for sec in new_sections:
        mm = _CALLUP_MARK.match(sec)
        secs.setdefault(mm.group(1), (mm.group(2), sec))
        if "合宿" in sec.split("\n", 2)[1] and "合宿" not in tags:
            tags.append("合宿")
    if not secs:
        return None
    order = sorted(secs.items(), key=lambda kv: (kv[1][0], kv[0]), reverse=True)
    parts = [sec if i == 0 else compact_call_up_section(sec) for i, (_, (_, sec)) in enumerate(order)]
    lead = (f"{year}年に発表された{team}の招集・合宿メンバーを、新しい発表から順にまとめた（{len(order)}件）。"
            "最新の発表は所属・キャップ数付きで全メンバーを、それ以前の発表はメンバー名を載せている。"
            "各選手名のリンクから選手ページに進める。")
    return Article(slug=f"{league}-callups-{year}", title=f"{team} 招集・合宿メンバーまとめ（{year}年）",
                   body=lead + "\n\n" + "\n".join(parts), tags=tags, pub_date=order[0][1][0],
                   source_diff="", updated_date=today)


def _call_up_stats_lines(members: list[dict], players_by_id: dict[str, dict]) -> list[str]:
    """メンバー一覧から機械的に集計できる構成情報のみを箇条書きにする（原則2: 事実の創作禁止）。
    caps / club_raw が揃っている件数だけを対象にする（欠損は集計から除外し、捏造しない）。"""
    lines: list[str] = []

    uncapped = [m for m in members if m.get("caps") == 0]
    if uncapped:
        names = [_player_md(m, players_by_id) or player_display_name(m) for m in uncapped]
        names = [x for x in names if x]
        if names:
            lines.append(f"- 初選出（0キャップ）: {len(names)}名 — " + "、".join(names))

    clubs = {m["club_raw"] for m in members if m.get("club_raw")}
    if clubs:
        lines.append(f"- 所属クラブ・大学: {len(clubs)}")

    capped = [m for m in members if isinstance(m.get("caps"), int) and m["caps"] > 0]
    if capped:
        top = max(capped, key=lambda m: m["caps"])
        who = _player_md(top, players_by_id) or player_display_name(top)
        if who:
            lines.append(f"- 最多キャップ: {who}（{top['caps']}キャップ）")

    return lines


def _call_up_member_line(m: dict, players_by_id: dict[str, dict]) -> str:
    who = _player_md(m, players_by_id) or player_display_name(m) or "（氏名不明）"
    parts: list[str] = []
    if m.get("club_raw"):
        parts.append(team_md(m["club_raw"]) or m["club_raw"])
    caps = m.get("caps")
    if isinstance(caps, int):
        parts.append(f"{caps}キャップ")
    suffix = f"（{' / '.join(parts)}）" if parts else ""
    return f"- {who}{suffix}"


# 1回の差分で移籍系がこれを超えたら、シーズン切替などの名簿一括入れ替えとみなし記事にしない。
BULK_ROSTER_LIMIT = 10


def drop_bulk_roster_events(diff: dict) -> dict:
    keys = ("signings", "transfers", "departures")
    n = sum(len(diff.get(k, [])) for k in keys)
    if n <= BULK_ROSTER_LIMIT:
        return diff
    print(f"[news] {diff.get('league')}: 加入・退団 {n} 件は名簿の一括入れ替えとみなし記事化しない")
    return {**diff, **{k: [] for k in keys}}


def build_articles_for_diff(diff: dict, *, players_by_id: dict[str, dict], teams_by_id: dict[str, dict],
                            matches_by_id: dict[str, dict], pub_date: str,
                            source_diff: str) -> tuple[list[Article], list[dict], list[dict]]:
    """caps_updates（週次まとめ）・call_ups（年間まとめ）を除く、1回の diff から作れる記事すべて。
    戻り値は (個別記事, 海外join週次エントリ, 海外departure週次エントリ)。"""
    articles: list[Article] = []
    join_articles, join_weekly = build_join_articles(diff, players_by_id=players_by_id, teams_by_id=teams_by_id,
                                                      pub_date=pub_date, source_diff=source_diff)
    dep_articles, dep_weekly = build_departure_articles(diff, players_by_id=players_by_id, teams_by_id=teams_by_id,
                                                         pub_date=pub_date, source_diff=source_diff)
    articles += join_articles
    articles += dep_articles
    articles += build_first_cap_articles(diff, players_by_id=players_by_id,
                                         pub_date=pub_date, source_diff=source_diff)
    articles += build_round_result_articles(diff, matches_by_id=matches_by_id, teams_by_id=teams_by_id,
                                            pub_date=pub_date, source_diff=source_diff)
    # 招集（call_ups）は main() で年間まとめに集約する（build_call_up_rollup_article）
    return articles, join_weekly, dep_weekly


# ---------------------------------------------------------------------------
# caps_updates 週次まとめ（ISO週単位で累積 → 記事）
# ---------------------------------------------------------------------------

def iso_week_str(d: date_cls) -> str:
    y, w, _ = d.isocalendar()
    return f"{y}-W{w:02d}"


def merge_caps_updates(existing: list[dict], new_entries: list[dict]) -> list[dict]:
    """id単位でマージ。from_countは週内最初の値を保持、to_countは最新（最大）を保持する。"""
    by_id: dict[str, dict] = {e["id"]: dict(e) for e in existing}
    for e in new_entries:
        pid = e["id"]
        if pid in by_id:
            prev = by_id[pid]
            prev["to_count"] = max(prev.get("to_count") or 0, e.get("to_count") or 0)
            prev["team"] = e.get("team") or prev.get("team")
            prev["name_en"] = e.get("name_en") or prev.get("name_en")
            prev["name_ja"] = e.get("name_ja") or prev.get("name_ja")
        else:
            by_id[pid] = dict(e)
    return [by_id[k] for k in sorted(by_id)]


def build_caps_weekly_article(league: str, iso_week: str, entries: list[dict], *,
                              players_by_id: dict[str, dict], pub_date: str,
                              source_diff: str) -> Optional[Article]:
    if not entries:
        return None
    label = league_label(league)
    lines: list[str] = []
    for entry in sorted(entries, key=lambda e: e["id"]):
        name = player_display_name(entry)
        team = entry.get("team")
        frm, to = entry.get("from_count"), entry.get("to_count")
        if not name or not team or frm is None or to is None:
            continue
        # 1週間で MAX_WEEKLY_CAPS_DELTA 超の増加はソース側の数え直しとみなし載せない
        if not news_verify.caps_delta_plausible(frm, to):
            continue
        who = _player_md(entry, players_by_id) or name
        lines.append(f"- {who}: {news_verify.country_ja(team)}代表 {frm}→{to}キャップ")
    if not lines:
        return None
    title = (f"代表キャップ週間更新まとめ（{iso_week}）" if league == "national"
             else f"{label}所属選手の代表キャップ更新まとめ（{iso_week}）")
    lead = f"{iso_week}に代表キャップ数の更新が確認された選手は{len(lines)}名（{label}の選手データに基づく）。"
    body = "\n".join([lead, "", *lines])
    slug = f"{league}-caps-weekly-{iso_week}"
    # キャップ数のソースが Wikipedia より古い値を返す問題が未解決のため、自動公開せず下書きで出力する
    # （docs/adsense/10_FACT_AUDIT.md 追補）。人の確認後に draft を外す。
    return Article(slug=slug, title=title, body=body, tags=[label, "キャップ更新"],
                   pub_date=pub_date, source_diff=source_diff, draft=True)


# ---------------------------------------------------------------------------
# I/O（main からのみ呼ぶ）
# ---------------------------------------------------------------------------

def write_articles(articles: list[Article], out_dir: Path = NEWS_DIR) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths: list[Path] = []
    for a in articles:
        p = out_dir / a.filename()
        p.write_text(a.to_markdown(), encoding="utf-8")
        paths.append(p)
    return paths


def _diff_files_for_date(target_date: str) -> list[Path]:
    diff_dir = io.META_DIR / "diff"
    if not diff_dir.exists():
        return []
    return sorted(diff_dir.glob(f"{target_date}_*.json"))



# ---------------------------------------------------------------------------
# 公開済み自動記事の再生成（検証ロジック変更時に使う）
# ---------------------------------------------------------------------------

_WITHDRAWN = ("この週に検出された加入・キャップ更新は、選手データとの照合で事実の裏付けが取れなかったため"
              "掲載を取り下げた。最新の所属・キャップ数は各チームの選手名簿を参照のこと。")


def _front(path: Path) -> dict[str, str]:
    import re
    m = re.match(r"\A---\n(.*?)\n---\n", path.read_text(encoding="utf-8"), re.S)
    out: dict[str, str] = {}
    for line in (m.group(1).splitlines() if m else []):
        k, _, v = line.partition(":")
        out[k.strip()] = v.strip().strip('"')
    return out


def _callup_event(news_id: str, source_diff: str) -> Optional[dict]:
    """招集イベント: メンバーは現 master（最新の追加・辞退を反映）、期間・会場・前回差分は初出 diff の値。
    master の start_date は更新注記の年（例: 2027）を誤読することがあるため使わない。"""
    master = {c.get("news_id"): c for c in io.read_records(io.MASTER_DIR / "callups" / "national.json")}
    ev = None
    for path in [io.META_DIR / "diff" / source_diff, *sorted((io.META_DIR / "diff").glob("*_national.json"))]:
        for e in (io.read_json(path, default={}) or {}).get("call_ups", []):
            if e.get("news_id") == news_id:
                ev = dict(e)
                break
        if ev:
            break
    m = master.get(news_id)
    if not ev or not m:
        return ev
    import re
    ev["title"] = re.sub(r"^（[^）]*更新）", "", ev.get("title") or m.get("title") or "")
    ev["members"] = [{**x, "id": x.get("player_id") or x.get("id")} for x in m["members"]]
    ev["member_count"] = len(ev["members"])
    if not ev.get("venue"):
        ev["venue"] = m.get("venue")
    return ev


def update_call_up_rollup(league: str, year: str, new_sections: list[str], *, today: str) -> Optional[Article]:
    path = NEWS_DIR / f"{league}-callups-{year}.md"
    existing = path.read_text(encoding="utf-8") if path.exists() else None
    return build_call_up_rollup_article(league, year, existing, new_sections, today=today)


def migrate_call_ups(today: str) -> int:
    """公開中の発表ごとの招集記事（{league}-callup-{id}）を年間まとめへ統合し、旧URLを301する。
    本文は再生成せず既存記事の文面をそのまま移す（手修正を保つ）。"""
    from . import news_rollup
    found: dict[tuple[str, str], list[tuple[Path, str]]] = {}
    for path in sorted(NEWS_DIR.glob("*.md")):
        c = re.match(r"(.+)-callup-(\d+)$", path.stem)
        if not c:
            continue
        fm = _front(path)
        if fm.get("draft") == "true":
            continue
        pub = fm.get("pubDate", today)
        body = re.match(r"\A---\n.*?\n---\n(.*)\Z", path.read_text(encoding="utf-8"), re.S).group(1)
        found.setdefault((c.group(1), pub[:4]), []).append(
            (path, call_up_section(c.group(2), pub, fm.get("title", path.stem), body)))
    for (league, year), items in found.items():
        art = update_call_up_rollup(league, year, [sec for _, sec in items], today=today)
        if not art:
            continue
        write_articles([art])
        news_rollup.add_redirects({f"/news/{p.stem}": f"/news/{art.slug}/" for p, _ in items})
        for p, _ in items:
            p.unlink()
        print(f"[news] callups {league} {year}: {len(items)} 件を {art.slug} に統合")
    return sum(len(v) for v in found.values())


def rebuild_published(today: str) -> int:
    """公開中（draft:false）の週次まとめを現行の検証ロジックで再生成する（招集の年間まとめは手修正を保つため対象外）。
    pubDate/source_diff は維持。載せられる行が0件の週次記事は下書きにして月次まとめへ301する。"""
    import re
    n = 0
    for path in sorted(NEWS_DIR.glob("*.md")):
        m = re.match(r"(.+)-(caps|join)-weekly-(\d{4}-W\d{2})$", path.stem)
        if not m:
            continue
        if m and m.group(2) == "caps":  # 公開中のキャップ週次は Wikipedia で手修正済み。再生成で古い値に戻さない
            continue
        fm = _front(path)
        if fm.get("draft") == "true":
            continue
        pub, src = fm.get("pubDate", today), fm.get("source_diff", "")
        if m:
            league, kind, wk = m.groups()
            players_by_id = {p["id"]: p for p in io.read_records(io.players_path(league))}
            teams_by_id = {t["id"]: t for t in io.read_records(io.teams_path(league))}
            if kind == "caps":
                state = io.read_json(NEWS_META_DIR / f"caps_updates_{league}_{wk}.json", default=[])
                art = build_caps_weekly_article(league, wk, state, players_by_id=players_by_id,
                                                pub_date=pub, source_diff=src)
            else:
                state = io.read_json(NEWS_META_DIR / f"join_weekly_{league}_{wk}.json", default=[])
                art = build_join_weekly_article(league, wk, state, players_by_id=players_by_id,
                                                teams_by_id=teams_by_id, pub_date=pub, source_diff=src)
            if art is None:
                # 載せる行が無い週次は取り下げページを残さず下書きにし、月次まとめへ301
                # （本文の無いページを公開し続けない。docs/adsense/11_THIN_CONTENT_PLAN.md）
                from . import news_rollup
                art = Article(slug=path.stem, title=fm.get("title", path.stem), body=_WITHDRAWN,
                              tags=[league_label(league), "加入" if kind == "join" else "キャップ更新"],
                              pub_date=pub, source_diff=src, draft=True)
                news_rollup.add_redirects({f"/news/{path.stem}": news_rollup.month_url(pub[:7])})
        old = re.sub(r"^updatedDate:.*\n", "", path.read_text(encoding="utf-8"), flags=re.M)
        new = art.to_markdown()
        if old == new:
            continue
        art.updated_date = today
        path.write_text(art.to_markdown(), encoding="utf-8")
        n += 1
        print(f"[news] rebuilt {path.name}{' (draft)' if art.draft else ''}")
    return n


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="pipeline.news_gen")
    ap.add_argument("--date", default=None, help="対象diffの日付 YYYY-MM-DD（省略時は本日 JST）")
    ap.add_argument("--rebuild-published", action="store_true",
                    help="公開中の週次まとめ・招集記事を現行の検証ロジックで再生成する")
    ap.add_argument("--migrate-callups", action="store_true",
                    help="発表ごとの招集記事を年間まとめへ統合し旧URLを301する")
    args = ap.parse_args(argv)
    target_date = args.date or datetime.now(io.JST).strftime("%Y-%m-%d")
    if args.migrate_callups:
        print(f"[news] 招集記事 {migrate_call_ups(target_date)} 件を統合")
        return 0
    if args.rebuild_published:
        print(f"[news] 再生成 {rebuild_published(target_date)} 件")
        return 0

    files = _diff_files_for_date(target_date)
    if not files:
        print(f"[news] {target_date} の diff ファイルなし。生成対象なし。")
        return 0

    total = 0
    for path in files:
        diff = io.read_json(path, default=None)
        if not diff:
            continue
        diff = drop_bulk_roster_events(diff)
        league = diff["league"]
        source_diff = path.name

        players = io.read_records(io.players_path(league))
        players_by_id = {p["id"]: p for p in players}
        teams = io.read_records(io.teams_path(league))
        teams_by_id = {t["id"]: t for t in teams}

        seasons = {r.get("season") for r in diff.get("newly_finished_rounds", []) if r.get("season")}
        matches_by_id: dict[str, dict] = {}
        for season in seasons:
            for m in io.read_records(io.matches_path(league, season)):
                matches_by_id[m["id"]] = m

        articles, join_weekly, dep_weekly = build_articles_for_diff(
            diff, players_by_id=players_by_id, teams_by_id=teams_by_id,
            matches_by_id=matches_by_id, pub_date=target_date, source_diff=source_diff,
        )

        iso_week = iso_week_str(date_cls.fromisoformat(target_date))
        state_path = NEWS_META_DIR / f"caps_updates_{league}_{iso_week}.json"
        existing = io.read_json(state_path, default=[])
        merged = merge_caps_updates(existing, diff.get("caps_updates", []))
        if merged:
            io.write_json(state_path, merged)
            weekly = build_caps_weekly_article(
                league, iso_week, merged, players_by_id=players_by_id,
                pub_date=target_date, source_diff=source_diff,
            )
            if weekly:
                articles.append(weekly)

        if join_weekly:
            join_state_path = NEWS_META_DIR / f"join_weekly_{league}_{iso_week}.json"
            join_merged = merge_weekly_entries(io.read_json(join_state_path, default=[]), join_weekly)
            io.write_json(join_state_path, join_merged)
            join_article = build_join_weekly_article(
                league, iso_week, join_merged, players_by_id=players_by_id, teams_by_id=teams_by_id,
                pub_date=target_date, source_diff=source_diff,
            )
            if join_article:
                articles.append(join_article)

        if dep_weekly:
            dep_state_path = NEWS_META_DIR / f"departure_weekly_{league}_{iso_week}.json"
            dep_merged = merge_weekly_entries(io.read_json(dep_state_path, default=[]), dep_weekly)
            io.write_json(dep_state_path, dep_merged)
            dep_article = build_departure_weekly_article(
                league, iso_week, dep_merged, players_by_id=players_by_id, teams_by_id=teams_by_id,
                pub_date=target_date, source_diff=source_diff,
            )
            if dep_article:
                articles.append(dep_article)

        call_ups = build_call_up_articles(diff, players_by_id=players_by_id,
                                          pub_date=target_date, source_diff=source_diff)
        if call_ups:
            secs = [call_up_section(a.slug.rsplit("-", 1)[1], target_date, a.title, a.body) for a in call_ups]
            rollup = update_call_up_rollup(league, target_date[:4], secs, today=target_date)
            if rollup:
                articles.append(rollup)

        write_articles(articles, NEWS_DIR)
        total += len(articles)
        print(f"[news] {league}: {len(articles)} 記事生成 ({source_diff})")

    if total:
        from . import news_rollup
        news_rollup.run()
    print(f"[news] 合計 {total} 記事")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
