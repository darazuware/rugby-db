"""クラブ所在地の座標を OpenStreetMap Nominatim で引き、data/manual/club_geo.json に保存する。
queryはデータの home_stadiums / home_area を元にした検索語。MLR・ムアナ・パシフィカは Wikipedia 冒頭の所在記述（都市名）に基づく。"""
import json, time, urllib.parse, urllib.request, pathlib
Q = {
 # リーグワン（home_stadiums / home_area）
 "lo_team_105": ("三重県", "pref"), "lo_team_98": ("ヤマハスタジアム 磐田", "stadium"),
 "lo_team_103": ("府中市 東京都", "city"), "lo_team_99": ("味の素スタジアム", "stadium"),
 "lo_team_100": ("浦安市", "city"), "lo_team_102": ("熊谷ラグビー場", "stadium"),
 "lo_team_97": ("江戸川区 東京都", "city"), "lo_team_101": ("神戸市 兵庫県", "city"),
 "lo_team_107": ("日産スタジアム", "stadium"), "lo_team_106": ("相模原ギオンスタジアム", "stadium"),
 "lo_team_108": ("秩父宮ラグビー場", "stadium"), "lo_team_104": ("豊田スタジアム", "stadium"),
 "lo_team_109": ("柏市", "city"), "lo_team_112": ("瑞穂公園 名古屋市", "stadium"),
 "lo_team_114": ("東大阪市花園ラグビー場", "stadium"), "lo_team_116": ("ヤンマースタジアム長居", "stadium"),
 "lo_team_118": ("狭山市 埼玉県", "city"), "lo_team_117": ("昭島市", "city"),
 # MLR（Wikipedia冒頭の所在記述）
 "ca-legion": ("Los Angeles, California", "region"), "chicago": ("Chicago, Illinois", "city"),
 "new-england-free-jacks": ("Boston, Massachusetts", "region"), "old-glory": ("Washington, D.C.", "region"),
 "seattle-seawolves": ("Seattle, Washington", "city"), "anthem-rc": ("Charlotte, North Carolina", "city"),
 # プレミアシップ
 "harlequins": ("Twickenham Stoop", "stadium"), "bristol": ("Ashton Gate Stadium, Bristol", "stadium"),
 "bath": ("Bath, Somerset, England", "city"), "saracens": ("StoneX Stadium, Hendon", "stadium"),
 "newcastle": ("Kingston Park, Newcastle upon Tyne", "stadium"), "leicester": ("Welford Road Stadium, Leicester", "stadium"),
 "exeter": ("Sandy Park, Exeter", "stadium"), "sale": ("Salford Community Stadium", "stadium"),
 "northampton": ("Franklin's Gardens, Northampton", "stadium"), "gloucester": ("Kingsholm Stadium, Gloucester", "stadium"),
 # スーパーラグビー
 "highlanders": ("Forsyth Barr Stadium, Dunedin", "stadium"), "western-force": ("HBF Park, Perth", "stadium"),
 "brumbies": ("Canberra Stadium", "stadium"), "reds": ("Lang Park, Brisbane", "stadium"),
 "waratahs": ("Sydney Football Stadium", "stadium"), "fijian-drua": ("Nadi, Fiji", "city"),
 "hurricanes": ("Wellington Regional Stadium", "stadium"), "blues": ("Eden Park, Auckland", "stadium"),
 "crusaders": ("Apollo Projects Stadium, Christchurch", "stadium"), "chiefs": ("FMG Stadium Waikato, Hamilton", "stadium"),
 "moana-pasifika": ("North Harbour Stadium, Auckland", "stadium"),
 # トップ14
 "pau": ("Stade du Hameau, Pau", "stadium"), "vannes": ("Stade de la Rabine, Vannes", "stadium"),
 "clermont": ("Stade Marcel-Michelin, Clermont-Ferrand", "stadium"), "toulouse": ("Stade Ernest-Wallon, Toulouse", "stadium"),
 "lyon": ("Stade de Gerland, Lyon", "stadium"), "perpignan": ("Stade Aimé Giral, Perpignan", "stadium"),
 "bayonne": ("Stade Jean-Dauger, Bayonne", "stadium"), "toulon": ("Stade Mayol, Toulon", "stadium"),
 "montpellier": ("Montpellier, France", "city"), "racing-92": ("Nanterre, France", "city"),
 "paris": ("Stade Jean-Bouin, Paris", "stadium"), "bordeaux": ("Stade Chaban-Delmas, Bordeaux", "stadium"),
 "castres": ("Stade Pierre-Fabre, Castres", "stadium"), "la-rochelle": ("Stade Marcel-Deflandre, La Rochelle", "stadium"),
 # URC
 "benetton": ("Treviso, Italy", "city"), "dragons": ("Rodney Parade, Newport", "stadium"),
 "edinburgh": ("Edinburgh, Scotland", "city"), "leinster": ("RDS Arena, Dublin", "stadium"),
 "connacht": ("Galway, Ireland", "city"), "munster": ("Thomond Park, Limerick", "stadium"),
 "ulster": ("Ravenhill Stadium, Belfast", "stadium"), "sharks": ("Kings Park Stadium, Durban", "stadium"),
 "stormers": ("DHL Stadium, Cape Town", "stadium"), "bulls": ("Loftus Versfeld Stadium, Pretoria", "stadium"),
 "zebre": ("Parma, Italy", "city"), "cardiff": ("Cardiff Arms Park", "stadium"),
 "glasgow": ("Scotstoun Stadium, Glasgow", "stadium"), "lions": ("Ellis Park Stadium, Johannesburg", "stadium"),
 "scarlets": ("Parc y Scarlets, Llanelli", "stadium"), "ospreys": ("Swansea, Wales", "city"),
}
out = {}
for k, (q, prec) in Q.items():
    url = "https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode({"q": q, "format": "json", "limit": 1})
    req = urllib.request.Request(url, headers={"User-Agent": "club-geo-builder/1.0"})
    r = json.load(urllib.request.urlopen(req, timeout=20))
    if r:
        out[k] = {"lat": round(float(r[0]["lat"]), 4), "lng": round(float(r[0]["lon"]), 4), "query": q, "precision": prec, "display": r[0]["display_name"][:90]}
    else:
        print("NOHIT", k, q)
    time.sleep(1.2)
pathlib.Path("data/manual/club_geo.json").write_text(json.dumps({"source": "OpenStreetMap Nominatim (© OpenStreetMap contributors, ODbL)", "fetched": "2026-12-14", "clubs": out}, ensure_ascii=False, indent=1))
print(len(out))
