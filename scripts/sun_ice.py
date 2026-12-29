"""Sol nas encostas e gelo da manhã (aisu-bān), pista por pista — mesma conta da página de Wakasa (drift/).

Para cada pista (traçado do OpenStreetMap):
  - inclinação e orientação de pontos ao longo da pista (mapa de altitude GSI, dem_png z14, ~16 m);
  - posição do sol hora a hora e sombra dos morros (o sol de inverno é baixo);
  - radiação prevista (direta + difusa, já com as nuvens) e temperatura (Open-Meteo, altitude de cada ponto);
  - derretimento (Pellicciotti 2005): água mm/h = 0,05·T + 0,0094·(1−0,8)·radiação na encosta, se T > 1 ℃;
    água total = derretimento + chuva (mm): 2–5 mm crosta, 5 mm ou mais gelo duro, se a noite congelar
    (1 mm de chuva ou um dia a +1 ℃ só fazem uma casca fina que quebra)
    (3 h a −1 ℃ ou menos e mínima −2 ℃ ou menos).
Manhã-alvo: hoje até as 17h; amanhã depois das 17h (igual às páginas). Saída: sunice.json.
"""
import json, math, os, sys, datetime, urllib.request, urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from jma_snow import _png

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "sunice.json")
JST = datetime.timezone(datetime.timedelta(hours=9))
Z = 14

# Estações: caixa para buscar as pistas e nomes oficiais por pista do OSM (id do caminho → nome)
RESORTS = {
    # Kotobiki: o OSM não tem nomes. Casei pelo site oficial (lift 1 = Cherry; lift 2 = Pine, Elm, Maple, Rinkan;
    # lift 3 = Oak, Hickory) e pelo traçado: o lift do leste tem 4 pistas (lift 2), o do sul 2 (lift 3);
    # Elm termina junto da Cherry, Maple entra no meio da Elm, Rinkan vai para o lado da Oak, Pine desce do topo à base.
    "kotobiki": {"bbox": (35.03, 132.74, 35.08, 132.80), "mid": 620,
                 "names": {451889536: "Cherry", 451889531: "Pine", 451889534: "Elm", 451889532: "Maple",
                           451889529: "Rinkan", 451889530: "Oak", 451889528: "Hickory"}},
}


def get(u, data=None, raw=False):
    req = urllib.request.Request(u, data=data, headers={"User-Agent": "snow_izumo (github.com/massakio-png/snow_izumo)"})
    b = urllib.request.urlopen(req, timeout=90).read()
    return b if raw else json.loads(b)


def overpass(bb):
    q = f'[out:json][timeout:60];(way["piste:type"="downhill"]({bb[0]},{bb[1]},{bb[2]},{bb[3]});way["aerialway"]({bb[0]},{bb[1]},{bb[2]},{bb[3]}););out geom;'
    return get("https://overpass-api.de/api/interpreter", data=("data=" + urllib.parse.quote(q)).encode())["elements"]


class DEM:
    def __init__(self, bb, pad=0.03):
        la0, lo0, la1, lo1 = bb[0] - pad, bb[1] - pad, bb[2] + pad, bb[3] + pad
        n = 2 ** Z
        self.x0 = int((lo0 + 180) / 360 * n); self.x1 = int((lo1 + 180) / 360 * n)
        ty = lambda la: int((1 - math.log(math.tan(math.radians(la)) + 1 / math.cos(math.radians(la))) / math.pi) / 2 * n)
        self.y0 = ty(la1); self.y1 = ty(la0)
        self.W = (self.x1 - self.x0 + 1) * 256; self.H = (self.y1 - self.y0 + 1) * 256
        self.E = [[float("nan")] * self.W for _ in range(self.H)]
        for tx in range(self.x0, self.x1 + 1):
            for tyy in range(self.y0, self.y1 + 1):
                try:
                    px = _png(get(f"https://cyberjapandata.gsi.go.jp/xyz/dem_png/{Z}/{tx}/{tyy}.png", raw=True))
                except Exception:
                    continue
                for yy in range(256):
                    row = self.E[(tyy - self.y0) * 256 + yy]
                    for xx in range(256):
                        r, g, b, a = px(xx, yy)
                        if (r, g, b) == (128, 0, 0):
                            continue
                        v = r * 65536 + g * 256 + b
                        if v >= 2 ** 23:
                            v -= 2 ** 24
                        row[(tx - self.x0) * 256 + xx] = v * 0.01
        lat_c = (la0 + la1) / 2
        self.cell = 40075016.686 * math.cos(math.radians(lat_c)) / (n * 256)

    def ij(self, lat, lon):
        n = 2 ** Z * 256
        gx = (lon + 180) / 360 * n
        gy = (1 - math.log(math.tan(math.radians(lat)) + 1 / math.cos(math.radians(lat))) / math.pi) / 2 * n
        return int(gx) - self.x0 * 256, int(gy) - self.y0 * 256

    def z(self, i, j):
        if 0 <= j < self.H and 0 <= i < self.W:
            return self.E[j][i]
        return float("nan")

    def slope_asp(self, i, j):
        z0 = self.z(i, j)
        g = lambda a, b: (lambda v: z0 if math.isnan(v) else v)(self.z(a, b))
        dzx = (g(i + 1, j) - g(i - 1, j)) / (2 * self.cell)
        dzs = (g(i, j + 1) - g(i, j - 1)) / (2 * self.cell)
        return math.atan(math.hypot(dzx, dzs)), (math.atan2(-dzx, dzs) + 2 * math.pi) % (2 * math.pi)

    def shaded(self, i, j, el, az):
        if el <= 0:
            return True
        z0 = self.z(i, j); t = math.tan(el); dx = math.sin(az); dy = -math.cos(az)
        d = self.cell * 2
        while d < 4000:
            x = round(i + dx * d / self.cell); y = round(j + dy * d / self.cell)
            if not (0 <= x < self.W and 0 <= y < self.H):
                return False
            zz = self.E[y][x]
            if not math.isnan(zz) and zz > z0 + d * t:
                return True
            d += self.cell * 2
        return False


def sun_pos(ms, lat, lon):
    d = ms / 864e5 - 10957.5
    g = math.radians(357.529 + 0.98560028 * d); q = 280.459 + 0.98564736 * d
    L = math.radians(q + 1.915 * math.sin(g) + 0.020 * math.sin(2 * g)); e = math.radians(23.439 - 0.00000036 * d)
    ra = math.atan2(math.cos(e) * math.sin(L), math.cos(L)); dec = math.asin(math.sin(e) * math.sin(L))
    gmst = (18.697374558 + 24.06570982441908 * d) % 24; H = math.radians(gmst * 15 + lon) - ra; la = math.radians(lat)
    el = math.asin(math.sin(la) * math.sin(dec) + math.cos(la) * math.cos(dec) * math.cos(H))
    az = math.atan2(-math.sin(H), math.tan(dec) * math.cos(la) - math.sin(la) * math.cos(H))
    return el, (az + 2 * math.pi) % (2 * math.pi)


def points(geom, step=25.0):
    """Pontos a cada ~25 m ao longo da linha."""
    out = []
    for a, b in zip(geom, geom[1:]):
        dy = (b["lat"] - a["lat"]) * 111320; dx = (b["lon"] - a["lon"]) * 111320 * math.cos(math.radians(a["lat"]))
        L = math.hypot(dx, dy); k = max(1, int(L // step))
        for s in range(k):
            out.append((a["lat"] + (b["lat"] - a["lat"]) * s / k, a["lon"] + (b["lon"] - a["lon"]) * s / k))
    out.append((geom[-1]["lat"], geom[-1]["lon"]))
    return out


def main():
    now = datetime.datetime.now(JST)
    target = now.date() + datetime.timedelta(1) if now.hour >= 17 else now.date()
    prev = target - datetime.timedelta(1)
    out = {"gen": now.strftime("%Y-%m-%d %H:%M"), "target": target.isoformat(), "spots": {}}
    for key, R in RESORTS.items():
        try:
            els = overpass(R["bbox"])
        except Exception as e:
            print("Overpass", key, e); continue
        pist = [e for e in els if e.get("tags", {}).get("piste:type") == "downhill" and e.get("geometry")]
        lifts = [e for e in els if e.get("tags", {}).get("aerialway") and e.get("geometry")]
        dem = DEM(R["bbox"])
        lat_c = (R["bbox"][0] + R["bbox"][2]) / 2; lon_c = (R["bbox"][1] + R["bbox"][3]) / 2
        u = (f"https://api.open-meteo.com/v1/forecast?latitude={lat_c}&longitude={lon_c}&elevation={R['mid']}"
             "&hourly=temperature_2m,precipitation,direct_radiation,diffuse_radiation,cloud_cover"
             "&past_days=2&forecast_days=2&timezone=Asia%2FTokyo")
        h = get(u)["hourly"]
        hrs = []
        for k, t in enumerate(h["time"]):
            d = t[:10]; hh = int(t[11:13])
            day = d == prev.isoformat() and 6 <= hh <= 19
            night = (d == prev.isoformat() and hh >= 20) or (d == target.isoformat() and hh <= 8)
            if not (day or night) or h["temperature_2m"][k] is None:
                continue
            ms = datetime.datetime.fromisoformat(t).replace(tzinfo=JST).timestamp() * 1000 - 18e5
            el, az = sun_pos(ms, lat_c, lon_c)
            hrs.append({"day": day, "hh": hh, "el": el, "az": az, "T": h["temperature_2m"][k],
                        "dir": h["direct_radiation"][k] or 0, "dif": h["diffuse_radiation"][k] or 0, "pr": h["precipitation"][k] or 0})
        res = []
        for p in pist:
            pts = points(p["geometry"]); n2 = n1 = c = 0; ss = sc = 0.0; zs = []
            for la, lo in pts:
                i, j = dem.ij(la, lo); z0 = dem.z(i, j)
                if math.isnan(z0):
                    continue
                s, a = dem.slope_asp(i, j); dT = -0.0065 * (z0 - R["mid"]); W = RN = 0.0; NF = 0; TN = 99
                for x in hrs:
                    T = x["T"] + dT
                    if x["day"]:
                        I = x["dif"] * (1 + math.cos(s)) / 2
                        if x["el"] > 0.05 and x["dir"] > 0 and not dem.shaded(i, j, x["el"], x["az"]):
                            dni = x["dir"] / max(0.1, math.sin(x["el"]))
                            ci = math.cos(s) * math.sin(x["el"]) + math.sin(s) * math.cos(x["el"]) * math.cos(x["az"] - a)
                            I += dni * max(0, ci)
                        if T > 1:   # limiar do modelo (Pellicciotti): abaixo de ~1 ℃ o sol quase não derrete neve
                            W += max(0, 0.05 * T + 0.0094 * 0.2 * I)   # neve de inverno reflete ~80% do sol
                        if T > 0.5:
                            RN += x["pr"]
                    else:
                        if T <= -1: NF += 1
                        TN = min(TN, T)
                wat = W + RN; frz = NF >= 3 and TN <= -2   # água (mm) que entrou na neve: derretimento + chuva
                c += 1; n2 += frz and wat >= 5; n1 += frz and 2 <= wat < 5
                ss += math.sin(a) * math.sin(s); sc += math.cos(a) * math.sin(s); zs.append(z0)
            if not c:
                continue
            g0, g1 = p["geometry"][0], p["geometry"][-1]
            res.append({"osm": p["id"], "name": R["names"].get(p["id"]), "lv": p["tags"].get("piste:difficulty"),
                        "p2": round(100 * n2 / c), "p1": round(100 * n1 / c),
                        "asp": round(math.degrees(math.atan2(ss, sc)) % 360), "slp": round(math.degrees(math.atan(math.hypot(ss, sc) / c))),
                        "zmin": round(min(zs)), "zmax": round(max(zs)), "a": [round(g0["lat"], 5), round(g0["lon"], 5)], "b": [round(g1["lat"], 5), round(g1["lon"], 5)]})
        sunh = [x["hh"] for x in hrs if x["day"] and x["dir"] > 150]
        out["spots"][key] = {"courses": res, "sunH": sunh, "prev": prev.isoformat(),
                             "lifts": [{"osm": l["id"], "a": [l["geometry"][0]["lat"], l["geometry"][0]["lon"]], "b": [l["geometry"][-1]["lat"], l["geometry"][-1]["lon"]]} for l in lifts]}
        print(key, json.dumps(out["spots"][key], ensure_ascii=False))
    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
