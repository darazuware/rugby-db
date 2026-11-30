#!/usr/bin/env python3
"""高校→大学進路マップの集計。表記ゆれを合算して出力。"""
import json, collections as C, re
import datetime
d = []
for dv in ['d1','d2','d3']: d += json.load(open(f'data/master/players/league-one-{dv}.json'))
def ed(x, t):
    v = [e['name_raw'] for e in (x.get('education') or []) if e.get('type') == t and e.get('name_raw')]
    return v[0] if v else None
for x in d:
    x['high_school'], x['university'] = ed(x, 'hs'), ed(x, 'univ')
    b = x.get('birthdate'); x['age'] = None
    if b:
        y, m, dd = map(int, b[:10].split('-')); t = datetime.date(2026, 11, 29)
        x['age'] = t.year - y - ((t.month, t.day) < (m, dd))
        x['birthdate'] = f'{y}.{m:02d}'
    x['league_one_caps'] = x.get('league_caps') or 0
ok = lambda v: v not in (None, '', 'nan')
UM = {'慶応義塾大学': '慶應義塾大学', '同志社大大学': '同志社大学', 'Otagouniversity': 'オタゴ大学', 'AucklandUniversity': 'オークランド大学'}
HM = {}
for a in ['東海大学付属大阪仰星高校','東海大学付属仰星高校','東海大大阪仰星高校','東海大学大阪仰星高校','東海大学仰星高校']: HM[a]='東海大仰星高校'
for a in ['日本航空高校石川']: HM[a]='日本航空石川高校'
for a in ['大阪朝鮮高級学校']: HM[a]='大阪朝鮮高校'
for a in ['流通経済大柏高校','流通経済大学柏高校','流通経済大学附属柏高校']: HM[a]='流通経済大学付属柏高校'
for a in ['東海大学付属相模高校']: HM[a]='東海大相模高校'
for a in ['国学院久我山高校','國學院大學久我山高校']: HM[a]='國學院久我山高校'
for a in ['國學院大學栃木高校','国学院栃木高校']: HM[a]='國學院栃木高校'
for a in ['関西学院高校']: HM[a]='関西学院高等部'
for a in ['春日丘高校']: HM[a]='中部大学春日丘高校'
for a in ['佐野日本大学高校']: HM[a]='佐野日大高校'
for a in ['KelstonBoysHighSchool']: HM[a]='ケルストンボーイズ'
HM.update({'東海大学附属大阪仰星高校': '東海大仰星高校', '奈良御所実業高校': '御所実業高校'})
def nh(h):
    h = re.sub(r'^.*（(.+?)）?$', r'\1', h) if '（' in h else h
    h = h.replace('高等学校', '高校').replace('県立', '').replace('市立尼崎', '尼崎')
    if h.startswith('福岡筑紫'): h = h[2:]
    if not re.search(r'(高校|高等部|高等科|学校|カレッジ|スクール|College|School)$', h): h += '高校'
    h = h.replace('日本航空高校石川', '日本航空石川高校')
    h = h.replace('高校高校', '高校')
    return HM.get(h, h)
def nu(u):
    u = re.sub(r'^.*（(.+?)）?$', r'\1', u) if '（' in u else u
    if not re.search(r'(大学|大学校|College)$', u) and re.match(r'[\u3040-\u9fff]', u): u += '大学'
    return UM.get(u, u)
HM.update({'流経大柏高校': '流通経済大学付属柏高校', '国学院大学栃木高校': '國學院栃木高校', '中部大春日丘高校': '中部大学春日丘高校', 'ケルストンボーイズ高校': 'ケルストンボーイズ', '仙台育英学園高校': '仙台育英高校', 'TongaCollege': 'トンガカレッジ', 'ハミルトンボーイズ高校': 'ハミルトンボーイズ', '荒尾高校': '岱志高校' if False else '荒尾高校'})
UM.update({'IPU環太平洋大学': 'IPU・環太平洋大学'})
p = []
for x in d:
    h, u = x.get('high_school'), x.get('university')
    if not (ok(h) and ok(u)) or u.endswith('高校'): continue
    p.append(dict(x, H=nh(h), U=nu(u)))
print('N', len(p)); print('Uall', [k+str(n) for k,n in C.Counter(x['U'] for x in p).most_common(80)]); print('Hall', [k+str(n) for k,n in C.Counter(x['H'] for x in p).most_common(110)])
U = C.Counter(x['U'] for x in p); H = C.Counter(x['H'] for x in p)
print('U', U.most_common(28)); print('H', H.most_common(26))
FW = {'PR','HO','LO','FL','No8','NO8','FW'}
def yr(x):
    y=int(x['birthdate'][:4]); m=int(x['birthdate'][5:7]); return y+22 if m<=3 else y+23
for u,n in U.most_common(12):
    v=[x for x in p if x['U']==u]
    fw=sum(x['position'] in FW for x in v)
    ages=sorted(x['age'] for x in v if x.get('age'))
    hs=C.Counter(x['H'] for x in v)
    print(u,n,'FW',fw,'medAge',ages[len(ages)//2],'高校数',len(hs),'top',hs.most_common(5),'caps',sum(x['league_one_caps'] or 0 for x in v))
for h,n in H.most_common(24):
    v=[x for x in p if x['H']==h]; c=C.Counter(x['U'] for x in v)
    print(h,n,'大学数',len(c),c.most_common(4))
# 年代別 上位
for lo,hi in [(0,25),(25,29),(29,99)]:
    v=[x for x in p if x.get('age') and lo<=x['age']<hi]
    print('age',lo,hi,len(v),C.Counter(x['U'] for x in v).most_common(6))
print('pos', C.Counter(x['position'] for x in p).most_common())

# --- 進路の流れ図(SVG) ---
import sys
if len(sys.argv) > 1 and sys.argv[1] == 'svg':
    HS = [h for h, _ in H.most_common(11)]
    US = [u for u, _ in U.most_common(10)]
    fl = C.Counter((x['H'], x['U']) for x in p if x['H'] in HS and x['U'] in US)
    fl = C.Counter({kk: n for kk, n in fl.items() if n >= 3})
    W, Ht, top, gap, k = 720, 600, 30, 8, 1.6
    def lay(keys, side):
        tot = {key: sum(n for (h, u), n in fl.items() if (h if side == 0 else u) == key) for key in keys}
        y, pos = top, {}
        for key in keys: pos[key] = [y, tot[key] * k]; y += tot[key] * k + gap
        return pos, y
    L, yl = lay(HS, 0); R, yr = lay(US, 1)
    Ht = max(yl, yr) + 10
    lo = {h: L[h][0] for h in HS}; ro = {u: R[u][0] for u in US}
    x1, x2 = 190, 530
    out = [f'<svg viewBox="0 0 {W} {Ht:.0f}" xmlns="http://www.w3.org/2000/svg" style="width:100%;height:auto;font-family:sans-serif" role="img" aria-label="出身高校上位10校から出身大学上位10校への人数の流れ">']
    for (h, u), n in sorted(fl.items(), key=lambda t: (HS.index(t[0][0]), US.index(t[0][1]))):
        w = n * k; ya = lo[h] + w / 2; yb = ro[u] + w / 2; lo[h] += w; ro[u] += w
        op = 0.55 if n >= 7 else 0.25
        hi, ui = HS.index(h), US.index(u)
        out.append(f'<path class="fl h{hi} u{ui}" d="M{x1},{ya:.1f} C{(x1+x2)/2},{ya:.1f} {(x1+x2)/2},{yb:.1f} {x2},{yb:.1f}" stroke="#036bc2" stroke-opacity="{op}" stroke-width="{w:.1f}" fill="none"><title>{h.replace("高校","")}→{u.replace("大学","大")} {n}人</title></path>')
    for h in HS:
        y, hgt = L[h]; out.append(f'<g class="nd n-h{HS.index(h)}" tabindex="0"><rect x="0" y="{y-4:.1f}" width="{x1}" height="{hgt+8:.1f}" fill="transparent"/><rect x="{x1-8}" y="{y:.1f}" width="8" height="{hgt:.1f}" fill="#111"/><text x="{x1-14}" y="{y+hgt/2+5:.1f}" text-anchor="end" font-size="15">{h.replace("高校","")}</text></g>')
    for u in US:
        y, hgt = R[u]; out.append(f'<g class="nd n-u{US.index(u)}" tabindex="0"><rect x="{x2}" y="{y-4:.1f}" width="{W-x2}" height="{hgt+8:.1f}" fill="transparent"/><rect x="{x2}" y="{y:.1f}" width="8" height="{hgt:.1f}" fill="#111"/><text x="{x2+14}" y="{y+hgt/2+5:.1f}" font-size="15">{u.replace("大学","大")}</text></g>')
    ids = [f'h{i}' for i in range(len(HS))] + [f'u{i}' for i in range(len(US))]
    css = '.fl{transition:stroke .15s,stroke-opacity .15s}.nd{cursor:pointer;outline:none}.nd text{transition:fill .15s}'
    css += ''.join(f'svg:has(.n-{i}:is(:hover,:focus)) .fl{{stroke-opacity:.08}}svg:has(.n-{i}:is(:hover,:focus)) .fl.{i}{{stroke:#e60012;stroke-opacity:.85}}svg:has(.n-{i}:is(:hover,:focus)) .n-{i} text{{fill:#e60012;font-weight:700}}' for i in ids)
    out.insert(1, f'<style>{css}</style>')
    out.append('</svg>')
    open(sys.argv[2], 'w').write(''.join(out))
    print('flows', sum(fl.values()), fl.most_common(5))
