import json, urllib.request, urllib.parse
q='[out:json][timeout:60];(way["piste:type"](35.03,132.74,35.08,132.80);node["aerialway:station"](35.03,132.74,35.08,132.80);way["aerialway"](35.03,132.74,35.08,132.80););out geom;'
r=urllib.request.urlopen(urllib.request.Request("https://overpass-api.de/api/interpreter",data=("data="+urllib.parse.quote(q)).encode(),headers={"User-Agent":"snow_izumo"}),timeout=90)
j=json.load(r)
for e in j["elements"]:
    g=e.get("geometry") or []
    print("E",e["type"],e["id"],json.dumps(e.get("tags",{}),ensure_ascii=False)[:160], len(g), (round(g[0]["lat"],5),round(g[0]["lon"],5),round(g[-1]["lat"],5),round(g[-1]["lon"],5)) if g else (e.get("lat"),e.get("lon")))
