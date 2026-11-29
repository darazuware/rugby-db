#!/usr/bin/env python3
"""現役大学部員の高校→大学集計（リーグ別）。
python3 scripts/hanazono_league_univ_map.py stats 早稲田大学,明治大学,...
python3 scripts/hanazono_league_univ_map.py svg 早稲田大学,... out.svg [高校数] [最小人数]
python3 scripts/hanazono_league_univ_map.py names   # 高校名の正規化結果一覧
"""
import json, collections as C, re, sys

d = json.load(open('data/master/players/university.json'))

ALIAS = {}
def al(canon, *names):
    for n in names: ALIAS[n] = canon
al('國學院久我山', '國學院大學久我山', '国学院久我山', '國學院大学久我山', '国学院大学久我山')
al('國學院栃木', '國學院大學栃木', '國學院大学栃木', '国学院栃木', '国学院大学栃木')
al('東海大仰星', '東海大学付属大阪仰星', '東海大大阪仰星', '東海大学大阪仰星', '東海大学付属仰星', '東海大学仰星')
al('東海大相模', '東海大学付属相模')
al('流経大柏', '流通経済大柏', '流通経済大学付属柏', '流通経済大学附属柏', '流通経済大学柏')
al('大阪朝鮮', '大阪朝鮮高級学校')
al('東京朝鮮', '東京朝鮮中高級学校', '東京朝鮮中')
al('愛知朝鮮', '愛知朝鮮中高級学校', '愛知朝鮮中')
al('茗溪学園', '茗渓学園')
al('早稲田本庄', '早大本庄', '早稲田大学本庄', '早稲田大学本庄高等学院')
al('早大学院', '早稲田大学高等学院')
al('仙台育英', '仙台育英学園')
al('佐野日大', '佐野日本大学')
al('中部大春日丘', '中部大学春日丘', '春日丘')
al('興國', '興国')
al('静岡聖光学院', '静岡聖光')
al('日体大柏', '日本体育大学柏')
al('日体大荏原', '日本体育大学荏原')
al('近大附属', '近畿大学附属')
al('近大和歌山', '近畿大学附属和歌山')
al('慶應志木', '慶應義塾志木')
al('慶應湘南藤沢', '慶應義塾湘南藤沢')
al('大東大一', '大東文化大学第一')
al('関大北陽', '関西大学北陽')
al('湘南工科大附属', '湘南工科大学附属')
al('明大中野', '明治大学付属中野', '明治大学中野')
al('早稲田実業', '早稲田実業学校')
al('関西学院', '関西学院高等部')
al('青山学院', '青山学院高等部')
al('駒場東邦', '駒場東邦中')
al('都立青山', '青山')
al('中部大春日丘', '中部大春日ヶ丘')
al('東海大浦安', '東海大学付属浦安', '東海大学附属浦安', '東海大学浦安')
al('東海大甲府', '東海大学付属甲府')
al('東海大静岡翔洋', '東海大学付属静岡翔洋', '東海大学静岡翔洋', '東海大翔洋')
al('東海大相模', '東海大学相模', '東海大学附属相模')
al('八千代松陰', '八千代松蔭')
al('長崎北陽台', '北陽台')
al('帝京', '帝京大学系属帝京')
al('名古屋', '名古屋学院名古屋中学校名古屋', '学校法人名古屋学院名古屋中学校名古屋')
al('公文国際学園', '公文国際学園高等部')
al('東海大福岡', '東海大学付属福岡')
al('法政大高', '法政大学')
al('九州学院', '九州学')
al('東海大仰星', '東海大付属仰星', '東海大学附属大阪仰星')
al('東海大相模', '東海大付属相模', '東海大附属相模')
al('東海大福岡', '東海大付属福岡', '東海大学附属福岡')
al('佐野日大', '佐野日本大学附属')
al('城西川越', '城西大学付属川越', '城西大学附属川越')
al('大東大一', '大東文化第一')
al('湘南工科大附属', '湘南工科大学付属')
al('神戸朝鮮', '兵庫朝鮮学園神戸朝鮮')
al('國學院久我山', '國學院大學久我山中学')
al('明大八王子', '明大中野八王子', '明治大学付属八王子')
al('函館ラ・サール', '函館ラ・サール')

def nh(h):
    h = h.strip().replace('出身：', '').replace('出身:', '')
    h = h.replace('日本航空高等学校石川', '日本航空石川').replace('日本航空高校石川', '日本航空石川')
    h = re.sub(r'高等高校$', '高校', h)
    h = h.replace('"', '').strip()
    h = re.split(r'[➝➞→]', h)[-1].strip()
    h = re.sub(r'^学校法人\s*\S+\s+', '', h)
    if '・' in h and 'ラ・サール' not in h:
        x, y = h.rsplit('・', 1)
        y0 = re.sub(r'(高等学校|高校|中学校|中学)$', '', y.strip())
        x0 = re.sub(r'(中学校|中学|高等学校|高校)$', '', x.strip())
        h = x0 if (y0 == '' or x0.endswith(y0)) else y
    h = re.sub(r'[（(][^）)]*[）)]$', '', h).strip()
    h = h.split(' / ')[0]
    if h.startswith('徳島県立'): h = '徳島' + h[4:]
    h = re.sub(r'^(東京都立|名古屋市立|京都市立|尼崎市立|大阪府立|.{2,3}県立|宮城県|県立|都立|府立|道立|市立)', '', h)
    for _ in range(2): h = re.sub(r'(中学高等学校|中高等学校|高等学校|高校|高等部|中高級学校|高級学校|高級|高)$', '', h)
    return ALIAS.get(h, h)

P = []
for x in d:
    e = x.get('education') or []
    us = [a['name_raw'] for a in e if a.get('type') == 'univ' and a.get('name_raw')]
    hs = [a['name_raw'] for a in e if a.get('type') == 'hs' and a.get('name_raw')]
    if not us: continue
    gy = next((a.get('grad_year') for a in e if a.get('type') == 'univ'), None)
    P.append(dict(U=us[0], H=nh(hs[0]) if hs else None, pos=x.get('position'), gy=gy))

su = lambda u: u.replace('大学校', '大').replace('大学', '大')

cmd = sys.argv[1]
if cmd == 'names':
    c = C.Counter(p['H'] for p in P if p['H'])
    print(len(c)); print(' '.join(f'{k}{v}' for k, v in sorted(c.items())))
    sys.exit()

UL = sys.argv[2].split(',')
allu = [p for p in P if p['U'] in UL]
p = [x for x in allu if x['H']]
U = C.Counter(x['U'] for x in p); H = C.Counter(x['H'] for x in p)

if cmd == 'stats':
    print('部員(大学記載)', len(allu), '高校記載', len(p))
    for u in UL:
        a = sum(1 for x in allu if x['U'] == u)
        v = [x for x in p if x['U'] == u]; hs = C.Counter(x['H'] for x in v)
        top = hs.most_common(1)[0][1] if hs else 0
        print(f'{su(u)} 全{a} 高校記載{len(v)} 高校数{len(hs)} 1人のみ{sum(1 for n in hs.values() if n==1)} 最多{top}', hs.most_common(6))
    print('H', [f'{k}{n}' for k, n in H.most_common(25)])
    for h, n in H.most_common(15):
        c = C.Counter(x['U'] for x in p if x['H'] == h)
        print(h, n, '大学数', len(c), [f'{su(k)}{m}' for k, m in c.most_common(5)])
    print('高校数計', len(H), '1人だけの高校', sum(1 for n in H.values() if n == 1))
    for g in sorted({x['gy'] for x in p if x['gy']}):
        v = [x for x in p if x['gy'] == g]
        print('卒業予定', g, len(v), C.Counter(x['H'] for x in v).most_common(5))
    sys.exit()

if cmd == 'md':
    def bars(items):
        mx = max(n for _, n in items)
        return '<div class="ob-bars">\n' + ''.join(f'<div class="ob-bar "><span>{k}</span><i style="width:{max(1, round(n * 100 / mx))}%"></i><b>{n}</b></div>\n' for k, n in items) + '</div>'
    nb = int(sys.argv[3]) if len(sys.argv) > 3 else 12
    print('### UBARS'); print(bars([(su(u), n) for u, n in U.most_common()]))
    print('### HBARS'); print(bars(H.most_common(nb)))
    print('### UTABLE'); print('| 大学 | 人数 | 出身高校の数 | 多い出身高校 |\n|---|---|---|---|')
    for u, n in U.most_common():
        hs = C.Counter(x['H'] for x in p if x['U'] == u)
        top = [f'{k}{m}' for k, m in hs.most_common(6) if m >= 2][:6] or [f'{k}{m}' for k, m in hs.most_common(2)]
        print(f'| {su(u)} | {n} | {len(hs)} | {"、".join(top)} |')
    print('### HTABLE'); print('| 高校 | 人数 | 進学先の数 | 多い進学先 |\n|---|---|---|---|')
    for h, n in H.most_common(nb):
        c = C.Counter(x['U'] for x in p if x['H'] == h)
        top = [f'{su(k)}{m}' for k, m in c.most_common(5) if m >= 2] or [f'{su(k)}{m}' for k, m in c.most_common(2)]
        print(f'| {h} | {n} | {len(c)} | {"、".join(top)} |')
    print('### GTABLE'); print('| 卒業予定 | 人数 | 多い出身高校 |\n|---|---|---|')
    for g in sorted({x['gy'] for x in p if x['gy']}):
        v = [x for x in p if x['gy'] == g]
        print(f'| {g}年 | {len(v)} | {"、".join(f"{k}{m}" for k, m in C.Counter(x["H"] for x in v).most_common(5))} |')
    sys.exit()

if cmd == 'svg':
    out_path = sys.argv[3]
    nh_ = int(sys.argv[4]) if len(sys.argv) > 4 else 12
    mn = int(sys.argv[5]) if len(sys.argv) > 5 else 2
    HS = [h for h, _ in H.most_common(nh_)]
    US = [u for u, _ in U.most_common() if u in UL]
    fl = C.Counter((x['H'], x['U']) for x in p if x['H'] in HS)
    fl = C.Counter({kk: n for kk, n in fl.items() if n >= mn})
    US = [u for u in US if any(uu == u for (_, uu) in fl)]
    HS = [h for h in HS if any(hh == h for (hh, _) in fl)]
    tot = sum(fl.values())
    W, top, gap = 720, 30, 8
    k = min(4.0, 420 / tot)
    def lay(keys, side):
        t = {key: sum(n for (h, u), n in fl.items() if (h if side == 0 else u) == key) for key in keys}
        y, pos = top, {}
        for key in keys:
            hh = max(t[key] * k, 14); pos[key] = [y, t[key] * k, hh]; y += hh + gap
        return pos, y
    L, yl = lay(HS, 0); R, yr = lay(US, 1)
    Ht = max(yl, yr) + 10
    lo = {h: L[h][0] + (L[h][2] - L[h][1]) / 2 for h in HS}
    ro = {u: R[u][0] + (R[u][2] - R[u][1]) / 2 for u in US}
    x1, x2 = 190, 530
    out = [f'<svg viewBox="0 0 {W} {Ht:.0f}" xmlns="http://www.w3.org/2000/svg" style="width:100%;height:auto;font-family:sans-serif" role="img" aria-label="出身高校から大学への人数の流れ">']
    for (h, u), n in sorted(fl.items(), key=lambda t: (HS.index(t[0][0]), US.index(t[0][1]))):
        w = n * k; ya = lo[h] + w / 2; yb = ro[u] + w / 2; lo[h] += w; ro[u] += w
        op = 0.55 if n >= 4 else 0.25
        hi, ui = HS.index(h), US.index(u)
        out.append(f'<path class="fl h{hi} u{ui}" d="M{x1},{ya:.1f} C{(x1+x2)/2},{ya:.1f} {(x1+x2)/2},{yb:.1f} {x2},{yb:.1f}" stroke="#036bc2" stroke-opacity="{op}" stroke-width="{w:.1f}" fill="none"><title>{h}→{su(u)} {n}人</title></path>')
    for h in HS:
        y, bh, hgt = L[h]; yb_ = y + (hgt - bh) / 2
        out.append(f'<g class="nd n-h{HS.index(h)}" tabindex="0"><rect x="0" y="{y-4:.1f}" width="{x1}" height="{hgt+8:.1f}" fill="transparent"/><rect x="{x1-8}" y="{yb_:.1f}" width="8" height="{bh:.1f}" fill="#111"/><text x="{x1-14}" y="{y+hgt/2+5:.1f}" text-anchor="end" font-size="15">{h}</text></g>')
    for u in US:
        y, bh, hgt = R[u]; yb_ = y + (hgt - bh) / 2
        out.append(f'<g class="nd n-u{US.index(u)}" tabindex="0"><rect x="{x2}" y="{y-4:.1f}" width="{W-x2}" height="{hgt+8:.1f}" fill="transparent"/><rect x="{x2}" y="{yb_:.1f}" width="8" height="{bh:.1f}" fill="#111"/><text x="{x2+14}" y="{y+hgt/2+5:.1f}" font-size="15">{su(u)}</text></g>')
    ids = [f'h{i}' for i in range(len(HS))] + [f'u{i}' for i in range(len(US))]
    css = '.fl{transition:stroke .15s,stroke-opacity .15s}.nd{cursor:pointer;outline:none}.nd text{transition:fill .15s}'
    css += ''.join(f'svg:has(.n-{i}:is(:hover,:focus)) .fl{{stroke-opacity:.08}}svg:has(.n-{i}:is(:hover,:focus)) .fl.{i}{{stroke:#e60012;stroke-opacity:.85}}svg:has(.n-{i}:is(:hover,:focus)) .n-{i} text{{fill:#e60012;font-weight:700}}' for i in ids)
    out.insert(1, f'<style>{css}</style>')
    out.append('</svg>')
    open(out_path, 'w').write(''.join(out))
    print('flows', tot, 'HS', len(HS), 'US', len(US), fl.most_common(8))
