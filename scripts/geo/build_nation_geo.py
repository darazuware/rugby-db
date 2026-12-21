"""出場24か国の首都（弧の起点）の座標を Nominatim で引き、data/manual/club_geo.json の nations に追記する。"""
import json, time, urllib.parse, urllib.request, pathlib
N = {"argentina":"Buenos Aires, Argentina","australia":"Canberra, Australia","canada":"Ottawa, Canada","chile":"Santiago, Chile",
"england":"London, England","fiji":"Suva, Fiji","france":"Paris, France","georgia":"Tbilisi, Georgia","hong-kong":"Hong Kong",
"ireland":"Dublin, Ireland","italy":"Rome, Italy","japan":"Tokyo, Japan","new-zealand":"Wellington, New Zealand","portugal":"Lisbon, Portugal",
"romania":"Bucharest, Romania","samoa":"Apia, Samoa","scotland":"Edinburgh, Scotland","south-africa":"Pretoria, South Africa","spain":"Madrid, Spain",
"tonga":"Nuku'alofa, Tonga","uruguay":"Montevideo, Uruguay","usa":"Washington, D.C., United States","wales":"Cardiff, Wales","zimbabwe":"Harare, Zimbabwe"}
p = pathlib.Path("data/manual/club_geo.json"); j = json.loads(p.read_text())
out = {}
for k, q in N.items():
    r = json.load(urllib.request.urlopen(urllib.request.Request("https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode({"q": q, "format": "json", "limit": 1}), headers={"User-Agent": "club-geo-builder/1.0"}), timeout=20))
    if r: out[k] = {"lat": round(float(r[0]["lat"]), 4), "lng": round(float(r[0]["lon"]), 4), "query": q, "display": r[0]["display_name"][:60]}
    else: print("NOHIT", k, q)
    time.sleep(1.2)
j["nations"] = out; p.write_text(json.dumps(j, ensure_ascii=False, indent=1)); print(len(out))
