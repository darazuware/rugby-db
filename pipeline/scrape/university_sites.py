"""汎用抽出（university._extract_records 系）で拾えない大学ラグビー部サイト向けの個別抽出。

各関数は (url, get_html) を受け取り、university._extract_records と同じ形の
raw record のリスト {kanji, kana, grade, position, school_raw, height_cm, weight_kg}
を返す。取得失敗・構造変更時は空リスト（呼び出し側が汎用抽出へフォールバック）。
スタッフ（監督・コーチ・顧問・教員）は含めない。学生スタッフ（マネージャー等）は
名簿に学年付きで載っていれば部員として含める（他校の汎用抽出と同じ扱い）。
2026-11-29 実ページで構造確認。
"""
from __future__ import annotations

import json
import re
import time
from typing import Callable, Optional
from urllib.parse import urljoin

from bs4 import BeautifulSoup

GetHtml = Callable[[str], Optional[str]]
_SLEEP = 1.0


def _rec(kanji, kana=None, grade=None, position=None, school=None, h=None, w=None) -> dict:
    kanji = re.sub(r"[ 　]+", " ", (kanji or "").strip())
    school = (school or "").strip() or None
    return {"kanji": kanji, "kana": (kana or "").strip(), "grade": grade, "position": position or None,
            "school_raw": school, "height_cm": h, "weight_kg": w}


def _num(s) -> Optional[int]:
    m = re.search(r"(\d{2,3})", s or "")
    return int(m.group(1)) if m else None


# --- 流通経済大学: profile1-4.html（学年ごとの1ページに「出身高校：」等のラベル行） ---
def rku(url: str, get_html: GetHtml) -> list[dict]:
    out = []
    base = "https://rku-rugby.jp/"
    for n in range(1, 5):
        html = get_html(f"{base}profile{n}.html")
        time.sleep(_SLEEP)
        if not html:
            continue
        m = re.search(r"\((\d{4})年入学", html)
        soup = BeautifulSoup(html, "html.parser")
        for p in soup.find_all("p"):
            t = p.get_text("\n")
            if "名前：" not in t:
                continue
            f = dict(re.findall(r"^\s*([^：\n]{1,20})：(.*)$", t, re.M))
            name = (f.get("名前") or "").split("/")[0].strip()
            if not name:
                continue
            out.append(_rec(name, grade=n, school=f.get("出身高校"),
                            h=_num(f.get("身長")), w=_num(f.get("体重"))))
        _ = m
    return out


# --- 日本大学: /member/?g=1..4（section.member-box、<p><span>出身校</span>値</p>） ---
def nurfc(url: str, get_html: GetHtml) -> list[dict]:
    out = []
    for g in range(1, 5):
        html = get_html(f"http://www.nurfc.net/member/?g={g}")
        time.sleep(_SLEEP)
        if not html:
            continue
        soup = BeautifulSoup(html, "html.parser")
        for sec in soup.select("section.member-box"):
            h2 = sec.select_one("h2.name-title")
            if not h2:
                continue
            kana_en = h2.find("span")
            kana_en_txt = kana_en.get_text(strip=True) if kana_en else ""
            if kana_en:
                kana_en.extract()
            name = h2.get_text(strip=True)
            school = None
            for p in sec.find_all("p"):
                sp = p.find("span")
                if sp and sp.get_text(strip=True) in ("出身校", "出身高校"):
                    school = p.get_text(strip=True)[len(sp.get_text(strip=True)):]
            pos = sec.select_one("p.position-box")
            out.append(_rec(name, grade=g, position=pos.get_text(strip=True) if pos else None, school=school))
            _ = kana_en_txt
    return out


# --- 専修大学: /member_list/page=N（RCMS表。名前セルに かな/氏名/出身校、学年列あり） ---
def senshu(url: str, get_html: GetHtml) -> list[dict]:
    out = []
    for n in range(1, 11):
        html = get_html(f"http://www.senshurugby.com/member_list/?pageID={n}")
        time.sleep(_SLEEP)
        if not html:
            break
        soup = BeautifulSoup(html, "html.parser")
        tbl = soup.select_one("table.list")
        if not tbl:
            break
        rows = tbl.find_all("tr")[1:]
        got = 0
        for tr in rows:
            td = tr.find_all("td")
            if len(td) < 6:
                continue
            lines = [x for x in td[1].get_text("\n").split("\n") if x.strip()]
            kana = lines[0].strip() if lines else ""
            name = lines[1].strip() if len(lines) > 1 else ""
            school = lines[-1].strip() if len(lines) > 2 else None
            gm = re.search(r"([1-4])", td[2].get_text())
            if not name or not gm:
                continue  # 学年の無い行は教員・スタッフ
            got += 1
            out.append(_rec(name, kana=kana, grade=int(gm.group(1)), position=td[3].get_text(strip=True),
                            school=school, h=_num(td[4].get_text()), w=_num(td[5].get_text())))
        if not rows or n > 1 and got == 0:
            break
    # ページ送りが同じ内容を返す場合の重複を除く
    seen, uniq = set(), []
    for r in out:
        if r["kanji"] not in seen:
            seen.add(r["kanji"]); uniq.append(r)
    return uniq


# --- 東海大学: /member/class1-4.html の個別ページ（「ラグビー歴 / 出身校」= 年齢/クラブ / 高校） ---
def seagales(url: str, get_html: GetHtml) -> list[dict]:
    out = []
    for g in range(1, 5):
        html = get_html(f"https://seagales.com/member/class{g}.html")
        time.sleep(_SLEEP)
        if not html:
            continue
        links = sorted(set(re.findall(r'(?:https://seagales\.com)?(/member/[a-z0-9]+/\d+\.html)', html)))
        for path in links:
            d = get_html(urljoin("https://seagales.com/", path))
            time.sleep(_SLEEP)
            if not d:
                continue
            soup = BeautifulSoup(d, "html.parser")
            txt = [re.sub(r"\s+", " ", x).strip() for x in soup.get_text("\n").split("\n")]
            txt = [x for x in txt if x]
            f = {}
            for i, x in enumerate(txt[:-1]):
                if x in ("名前", "ポジション", "身長 / 体重", "学科 / 学年") and x not in f:
                    f[x] = txt[i + 1]
                if x == "ラグビー歴 /" and txt[i + 1] == "出身校" and i + 2 < len(txt):
                    f["school"] = txt[i + 2]
            if not f.get("名前"):
                continue
            school = None
            if f.get("school"):
                segs = [s.strip() for s in re.split(r"[/／→➞]", f["school"]) if s.strip()]
                hs = [s for s in segs if re.search(r"(高等学校|高校|高等部|学園|学院|College|School)", s)]
                school = hs[-1] if hs else (segs[-1] if segs else None)
            hw = f.get("身長 / 体重", "")
            hm = re.search(r"(\d{3})\s*cm", hw); wm = re.search(r"(\d{2,3})\s*kg", hw)
            out.append(_rec(f["名前"], grade=g, position=f.get("ポジション"), school=school,
                            h=int(hm.group(1)) if hm else None, w=int(wm.group(1)) if wm else None))
    return out


# --- 立正大学: memberlist/rugby.json（Vue描画の元データ。staff=false・woman=false の部員） ---
def rissho(url: str, get_html: GetHtml) -> list[dict]:
    raw = get_html("https://www.ris.ac.jp/sports/rugby/memberlist/rugby.json")
    if not raw:
        return []
    try:
        data = json.loads(raw)
    except ValueError:
        return []
    out = []
    for x in data:
        if x.get("staff") or x.get("woman") or not x.get("grade"):
            continue
        out.append(_rec(x.get("name"), grade=int(x["grade"]), position=x.get("position"),
                        school=x.get("graduated"), h=x.get("height"), w=x.get("weight")))
    return out


# --- 法政大学: Studio CMS の公開検索API（サイトがJS描画時に叩くもの。選手タグ tcdIG2wq） ---
# フィールドIDはサイト側の定義（2026-11-29確認）: tQjKz2aJ=学年, sIMKYXAk=出身校,
# OaTHA3I_=ポジション, olrRIe8w=身長, BbIDIXxP=体重。
def hosei(url: str, get_html: GetHtml) -> list[dict]:
    import base64
    q = {"uid": "1", "project_id": "zsHp354A0VsqTPtdumUy", "schema_key": "posts",
         "filters": "tags:ref[equals]tcdIG2wq", "orders": "-publishedAt", "offset": 0, "limit": 200}
    enc = base64.b64encode(json.dumps(q, separators=(",", ":")).encode()).decode()
    raw = get_html(f"https://api.cms.studiodesignapp.com/v2/search?q={enc}")
    if not raw:
        return []
    try:
        docs = json.loads(raw)
    except ValueError:
        return []
    out = []
    for d in docs:
        f = d.get("document", {}).get("fields", {}).get("default", {}).get("mapValue", {}).get("fields", {})
        g = lambda k: (f.get(k) or {}).get("stringValue")
        gm = re.search(r"([1-4])", g("tQjKz2aJ") or "")
        if not g("title") or not gm:
            continue
        out.append(_rec(g("title"), grade=int(gm.group(1)), position=g("OaTHA3I_"), school=g("sIMKYXAk"),
                        h=_num(g("olrRIe8w")), w=_num(g("BbIDIXxP"))))
    return out


# --- 東洋大学: 部員紹介カテゴリ（学年別、氏名のみ）× 公式の入部予定者記事（氏名（出身校）） ---
# 部員紹介の個別記事は写真のみで出身校の記載が無い。公式サイトで出身校が分かるのは
# 入部予定者記事がある学年（2026年度入部=post 5156、2024年度入部=post 4410）だけなので、
# その学年は氏名一致で出身校を付け、記事の無い学年は出身校なしで部員として登録する。
_TOYO_GRADE_CATS = {1: 34, 2: 35, 3: 36, 4: 46}
_TOYO_INTAKE_POSTS = (5156, 4410)


def _nm(s: str) -> str:
    return re.sub(r"[\s\u3000]+", "", s or "")


def toyo(url: str, get_html: GetHtml) -> list[dict]:
    api = "https://toyorugby.com/wp-json/wp/v2/posts"
    schools: dict[str, str] = {}
    for pid in _TOYO_INTAKE_POSTS:
        raw = get_html(f"{api}/{pid}?_fields=content")
        time.sleep(_SLEEP)
        if not raw:
            continue
        try:
            html = json.loads(raw)["content"]["rendered"]
        except (ValueError, KeyError):
            continue
        html = re.sub(r"<br ?/?>", "\n", html)
        lines = [x.strip() for x in re.sub(r"<[^>]+>", "\n", html).split("\n") if x.strip()]
        prev = ""
        for ln in lines:
            m = re.search(r"^(.*?)[（(]([^）)]+)[）)]", ln)
            if m:
                name = m.group(1).strip() or prev
                inner = re.split(r"[/／]", m.group(2))[-1]
                school = inner.split("・")[-1].strip()
                if name and school:
                    schools[_nm(name)] = school
            prev = ln
    out = []
    for grade, cat in _TOYO_GRADE_CATS.items():
        raw = get_html(f"{api}?categories={cat}&per_page=100&_fields=title")
        time.sleep(_SLEEP)
        if not raw:
            continue
        try:
            posts = json.loads(raw)
        except ValueError:
            continue
        for p in posts:
            name = p.get("title", {}).get("rendered", "").split("/")[0].strip()
            if name:
                out.append(_rec(name, grade=grade, school=schools.get(_nm(name))))
    return out


CUSTOM: dict[str, Callable[[str, GetHtml], list[dict]]] = {
    "流通経済大学": rku,
    "日本大学": nurfc,
    "専修大学": senshu,
    "東海大学": seagales,
    "立正大学": rissho,
    "法政大学": hosei,
    "東洋大学": toyo,
}
