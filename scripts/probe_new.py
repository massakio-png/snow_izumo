"""Rotas (OSRM) de Hiroshima e Yamaguchi até cada estação: tempo, distância e km de estrada com pedágio."""
import json, sys, os, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from log_forecast import stations
O = {"hiroshima": (34.3853, 132.4553), "yamaguchi": (34.1859, 131.4714)}
st = stations()
out = {}
for i, s in st.items():
    out[i] = {}
    for o, (la, lo) in O.items():
        u = f"https://router.project-osrm.org/route/v1/driving/{lo},{la};{s['lon']},{s['lat']}?overview=false&steps=true"
        try:
            j = json.load(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "snow_izumo"}), timeout=60))
            r = j["routes"][0]; toll = 0.0; mw = 0.0
            for leg in r["legs"]:
                for stp in leg["steps"]:
                    cl = set(c for it in stp.get("intersections", []) for c in it.get("classes", []))
                    if "toll" in cl: toll += stp["distance"]
                    if "motorway" in cl: mw += stp["distance"]
            out[i][o] = [round(r["duration"] / 60), round(r["distance"] / 1000), round(toll / 1000), round(mw / 1000)]
        except Exception as e:
            out[i][o] = str(e)
    print("R", i, json.dumps(out[i]))
print("ALL", json.dumps(out))
