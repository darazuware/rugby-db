"""薄い選手ページ（noindex対象）を data/manual/thin_pages.json の players に反映する（T6修正）。
選手: 独自本文が少ない（エピソード事実<3 かつ 公式IG無し）→ noindex。本文が増えた選手は外す。
teams と noindexNationalTeams は手で管理しているので書き換えない。
"""
import json, os
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = f"{R}/data/manual/thin_pages.json"
players = json.load(open(f"{R}/data/manual/player_pages.json"))["players"]
ig = json.load(open(f"{R}/data/manual/instagram_embeds.json"))
pn = []
for p in players:
    f = f"{R}/data/master/players/episodes/{p['id']}.json"
    k = len(json.load(open(f)).get("facts", [])) if os.path.exists(f) else 0
    if k < 3 and p["slug"] not in ig:
        pn.append(p["slug"])
data = json.load(open(OUT))
rich = {p["slug"] for p in players} - set(pn)
data["players"] = sorted((set(data["players"]) | set(pn)) - rich)
with open(OUT, "w") as f:
    json.dump(data, f, ensure_ascii=False, indent=1)
    f.write("\n")
print(len(data["players"]))
