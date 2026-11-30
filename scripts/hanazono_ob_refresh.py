#!/usr/bin/env python3
"""学校別OB記事の表・図・一覧を data/master の最新リーグワン選手で作り直し、集計を表示する。
使い方: python3 scripts/hanazono_ob_refresh.py（本文の文章は書き換えない）
"""
import json, re, datetime, collections as C

TODAY = datetime.date(2026, 11, 30)
players, teams = [], {}
for i in '123':
    players += json.load(open(f'data/master/players/league-one-d{i}.json'))
    for t in json.load(open(f'data/master/teams/league-one-d{i}.json')):
        teams[t['id']] = t['name_ja']
SCHOOLS = {
    '東福岡': ('higashifukuoka', ['東福岡']),
    '桐蔭学園': ('toin', ['桐蔭学園']),
    '京都成章': ('kyoto-seisho', ['京都成章']),
    '常翔学園': ('josho', ['常翔学園']),
    '御所実業': ('gose', ['御所実業', '奈良県立御所実業']),
    '大阪桐蔭': ('osaka-toin', ['大阪桐蔭']),
    '石見智翠館': ('iwami-chisuikan', ['石見智翠館']),
    '天理': ('tenri', ['天理']),
    '報徳学園': ('hotoku', ['報徳学園']),
    '東海大仰星': ('tokai-gyosei', ['東海大仰星', '東海大大阪仰星', '東海大学仰星', '東海大学大阪仰星',
                                 '東海大学付属仰星', '東海大学付属大阪仰星', '東海大学附属大阪仰星']),
}
UNIV = {'慶応義塾大学': '慶應義塾大学', '帝京': '帝京大学', '明治': '明治大学', '東海': '東海大学', '立命館': '立命館大学',
        '京都産業': '京都産業大学', '関西学院': '関西学院大学', '関西学院大': '関西学院大学', '大阪体育': '大阪体育大学',
        '日本体育': '日本体育大学', '福岡': '福岡大学'}


def edu(x, kind):
    return next((e['name_raw'].strip() for e in x.get('education') or [] if e['type'] == kind and e.get('name_raw')), None)


def clean_name(n):
    n = re.sub(r'(サキ|ザキ)[（(]山に竒[）)]', '﨑', n)
    n = re.sub(r'高[（(]中が目[）)]', '髙', n)
    return re.sub(r'\s*・\s*', '・', n).strip()


def members(name):
    al = SCHOOLS[name][1]
    out = []
    for x in players:
        h = edu(x, 'hs')
        if h and re.sub(r'(高等学校|高校)$', '', h) in al:
            u = edu(x, 'univ')
            b = datetime.date.fromisoformat(x['birthdate'][:10])
            out.append(dict(
                name=clean_name(x['name_ja']),
                pos={'NO8': 'No8'}.get(x['position'], x['position']),
                univ=UNIV.get(u, u),
                team=teams[x['team_id']].replace('三重ホンダヒート', '栃木ホンダヒート'),
                caps=x.get('league_caps') or 0,
                birth=b,
                age=TODAY.year - b.year - ((TODAY.month, TODAY.day) < (b.month, b.day)),
                grad=b.year + (18 if (b.month, b.day) < (4, 2) else 19)))
    return out


def ranked(counter):
    return sorted(counter.items(), key=lambda t: (-t[1], t[0]))


def bars(items, cls=''):
    m = max(n for _, n in items)
    return '<div class="ob-bars">\n' + '\n'.join(
        f'<div class="ob-bar {cls}"><span>{k}</span><i style="width:{n/m*100:.0f}%"></i><b>{n}</b></div>' for k, n in items) + '\n</div>'


def cohort(p):
    cut = sorted(x['grad'] for x in p)
    a, b = cut[len(p) // 3], cut[2 * len(p) // 3]
    groups = [(f'{a-1}年以前卒', lambda v: v < a), (f'{a}〜{b-1}年卒' if b - 1 > a else f'{a}年卒', lambda v: a <= v < b), (f'{b}年以降卒', lambda v: v >= b)]
    rows, data = ['| 卒業年（推定） | 人数 | 進学先の多い大学 |', '|---|---|---|'], []
    for label, f in groups:
        v = [x for x in p if f(x['grad'])]
        c = ranked(C.Counter(x['univ'] for x in v if x['univ']))
        # 2人以上の大学を同数も含めて載せる。多すぎる場合は同数の組ごと落とす
        top = [t for t in c if t[1] >= 2]
        if len(top) > 6:
            top = [t for t in top if t[1] > top[6][1]]
        top = top or c[:4]
        rows.append(f'| {label} | {len(v)} | ' + '、'.join(f'{u}{n}' for u, n in top) + ' |')
        data.append((label, len(v), c[:6]))
    return '\n'.join(rows), data


def sub_section(text, head_re, block_re, new):
    m = re.search(head_re, text, re.M)
    assert m, head_re
    i = m.end()
    nxt = text.find('\n## ', i)
    sec = text[i:nxt]
    sec2, n = re.subn(block_re, lambda _: new, sec, count=1, flags=re.S)
    assert n == 1, (head_re, block_re[:30])
    return text[:i] + sec2 + text[nxt:]


for name, (slug, _) in SCHOOLS.items():
    p = members(name)
    N = len(p)
    f = f'src/content/news/hanazono-school-{slug}-ob-2026.md'
    s = open(f).read()
    tm = ranked(C.Counter(x['team'] for x in p))
    topteams = [t for t in tm if t[1] >= tm[min(8, len(tm) - 1)][1]]
    if len(topteams) > 10:
        topteams = [t for t in tm if t[1] > tm[8][1]]
    ps = ranked(C.Counter(x['pos'] for x in p))
    table, data = cohort(p)
    top = sorted(p, key=lambda x: (-x['caps'], x['birth']))[:7]
    rank = '<div class="ob-rank">\n' + ''.join(
        f'<div class="ob-row"><em>{i}</em><div><b>{x["name"]}</b><small><span class="ob-pos">{x["pos"]}</span>{x["age"]}歳・{x["grad"]}年卒・{x["team"]}・{x["univ"] or "大学の記載なし"}</small></div><strong>{x["caps"]}<small>試合</small></strong></div>\n'
        for i, x in enumerate(top, 1)) + '</div>'
    s = sub_section(s, r'^## .*所属チーム.*$', r'<div class="ob-bars">.*?\n</div>', bars(topteams))
    s = sub_section(s, r'^## .*進学先の大学.*$', r'\| 卒業年.*?\|(?=\n\n|\n?\Z)', table)
    s = sub_section(s, r'^## .*ポジション$', r'<div class="ob-bars">.*?\n</div>', bars(ps, 'ob-q'))
    s = sub_section(s, r'^## .*主なラグビー選手.*$', r'<div class="ob-rank">.*?\n</div>', rank)
    # 年代の重複節は削除
    s = re.sub(r'\n## [^\n]*出身選手の年代\n.*?(?=\n## )', '', s, flags=re.S)
    # 404だった一覧リンクを、本文内の全選手一覧に置き換える
    rows = '\n'.join(
        f'<div><b>{x["name"]}</b><small>{x["pos"]}・{x["univ"] or "大学の記載なし"}・{x["team"]}</small><strong>{x["grad"]}</strong></div>'
        for x in sorted(p, key=lambda x: (x['birth'], x['name'])))
    full = (f'## {name}ラグビー部OB一覧（{N}人）\n\n卒業が早い順です。右の数字は高校卒業年（生年月日からの推定）です。\n\n'
            f'<div class="ob-nat">\n{rows}\n</div>\n')
    s, n = re.subn(r'## [^\n]*OB一覧[^\n]*\n.*?(?=\n## |\n\[高校ラグビー強豪|\Z)', lambda _: full, s, count=1, flags=re.S)
    assert n == 1, (name, 'list')
    open(f, 'w').write(s)
    uni = ranked(C.Counter(x['univ'] for x in p if x['univ']))
    fw = sum(x['pos'] in ('PR', 'HO', 'LO', 'FL', 'No8') for x in p)
    bk = sum(x['pos'] in ('SH', 'SO', 'CTB', 'WTB', 'FB') for x in p)
    print(f'\n### {name} N={N} 大学記載{sum(bool(x["univ"]) for x in p)} 大学数{len(uni)} FW{fw} BK{bk} 他{N-fw-bk}')
    print('univ', uni[:7]); print('team', tm[:12], 'チーム数', len(tm), '表示外人数', N - sum(n for _, n in topteams))
    print('pos', ps); print('cohort', data)
    print('top', [(x['name'], x['age'], x['grad'], x['caps']) for x in top])
