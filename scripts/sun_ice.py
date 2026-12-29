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

Duas partes: `--geo` (só quando entrar estação nova ou uma pista mudar; lenta) guarda pistas, relevo e horizonte de cada ponto em cache/sunice_geo.json;
sem argumento (toda rodada, segundos) só baixa a previsão do tempo e faz a conta.
"""
import json, math, os, sys, datetime, urllib.request, urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from jma_snow import _png

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "sunice.json")
JST = datetime.timezone(datetime.timedelta(hours=9))
Z = 14

# Estações: centro (lat, lon), base e topo (m) — os mesmos das páginas. As pistas do OSM num raio em volta
# vão para a estação de centro mais perto (Hachi/Hachi Kita, Happo/Goryu/Iwatake, Takasu/Dyna são vizinhas).
ST = {
 "kotobiki": (35.0549, 132.7682, 540, 720), "daisen": (35.397, 133.5341, 655, 1120), "masumizu": (35.3688, 133.5163, 740, 950),
 "mizuho": (34.8159, 132.3999, 491, 1212), "yawata": (34.6945, 132.1598, 770, 960), "saioto": (34.7859, 132.3173, 736, 1150),
 "osorakan": (34.5953, 132.1457, 845, 1346), "megahira": (34.4983, 132.1438, 592, 1066), "wakasa": (35.3527, 134.4887, 770, 1200),
 "hachikita": (35.4076, 134.5539, 560, 1221), "osa": (34.7478, 132.22, 720, 1030), "hachi": (35.385, 134.5353, 550, 1221),
 "nozawa": (36.9208, 138.4526, 565, 1650), "romance": (36.8199, 138.4032, 469, 1271), "togari": (36.9322, 138.3879, 400, 1050),
 "madarao": (36.8525, 138.2909, 916, 1346), "tangram": (36.8539, 138.2627, 800, 1320), "goryu": (36.6632, 137.8366, 750, 1676),
 "iwatake": (36.7157, 137.8573, 750, 1289), "cortina": (36.777, 137.8885, 872, 1402), "happo": (36.7022, 137.8333, 760, 1831),
 "tsugaike": (36.7492, 137.8663, 800, 1704), "arai": (36.9897, 138.1812, 329, 1280), "charmant": (37.0033, 138.0707, 501, 1009),
 "akakura": (36.8909, 138.1764, 750, 1250), "shiga": (36.7534, 138.5173, 1555, 2000), "meiho": (35.9419, 137.0428, 900, 1600),
 "takasu": (35.9983, 136.8776, 950, 1550), "dyna": (35.9907, 136.8678, 983, 1430), "whitepia": (35.9559, 136.9349, 1050, 1405),
 "washigatake": (35.9432, 136.9197, 910, 1350),
}
RAD = {"shiga": 0.07, "happo": 0.04, "nozawa": 0.04, "tsugaike": 0.04, "arai": 0.04}   # graus; o resto 0,03
# Kotobiki: o OSM não tem nomes. Casei pelo site oficial (lift 1 = Cherry; lift 2 = Pine, Elm, Maple, Rinkan;
# lift 3 = Oak, Hickory) e pelo traçado: o lift do leste tem 4 pistas (lift 2), o do sul 2 (lift 3);
# Elm termina junto da Cherry, Maple entra no meio da Elm, Rinkan vai para o lado da Oak, Pine desce do topo à base.
NAMES = {"kotobiki": {451889536: "Cherry", 451889531: "Pine", 451889534: "Elm", 451889532: "Maple",
                      451889529: "Rinkan", 451889530: "Oak", 451889528: "Hickory"}}
GEO = os.path.join(ROOT, "cache", "sunice_geo.json")
NAZ = 24          # horizonte guardado em 24 direções (de 15 em 15°)
STEP = 40.0       # um ponto a cada ~40 m de pista


def get(u, data=None, raw=False):
    req = urllib.request.Request(u, data=data, headers={"User-Agent": "snow_izumo (github.com/massakio-png/snow_izumo)"})
    b = urllib.request.urlopen(req, timeout=90).read()
    return b if raw else json.loads(b)


import socket, time
_gai = socket.getaddrinfo
socket.getaddrinfo = lambda *a, **k: [x for x in _gai(*a, **k) if x[0] == socket.AF_INET] or _gai(*a, **k)   # só IPv4 (o IPv6 do robô às vezes não sai)
OVP = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter",
       "https://overpass.private.coffee/api/interpreter"]


def overpass(bb):
    q = f'[out:json][timeout:60];(way["piste:type"="downhill"]({bb[0]},{bb[1]},{bb[2]},{bb[3]});way["aerialway"]({bb[0]},{bb[1]},{bb[2]},{bb[3]}););out geom;'
    err = None
    for k in range(6):
        try:
            return get(OVP[k % len(OVP)], data=("data=" + urllib.parse.quote(q)).encode())["elements"]
        except Exception as e:
            err = e; time.sleep(5)
    raise err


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


def points(geom, step=STEP):
    """Pontos a cada ~40 m ao longo da linha."""
    out = []
    for a, b in zip(geom, geom[1:]):
        dy = (b["lat"] - a["lat"]) * 111320; dx = (b["lon"] - a["lon"]) * 111320 * math.cos(math.radians(a["lat"]))
        L = math.hypot(dx, dy); k = max(1, int(L // step))
        for s in range(k):
            out.append((a["lat"] + (b["lat"] - a["lat"]) * s / k, a["lon"] + (b["lon"] - a["lon"]) * s / k))
    out.append((geom[-1]["lat"], geom[-1]["lon"]))
    return out


def romaji(t):
    try:
        import pykakasi
        k = pykakasi.kakasi()
        r = " ".join(x["hepburn"] for x in k.convert(t)).replace("  ", " ").strip()
        return r[:1].upper() + r[1:]
    except Exception:
        return None


def tidy(en, ja):
    """Romaji automático mais legível: koosu → course, gerende → gelände, vogais longas com acento."""
    if not en or not ja or ja.isascii():
        return en
    import re
    t = en
    for a, b in (("koosu", " #C# "), ("gerende", " #G# "), ("Koosu", "#C# "), ("Gerende", "#G# ")):
        t = t.replace(a, b)
    for a, b in (("ou", "ō"), ("oo", "ō"), ("uu", "ū"), ("aa", "ā"), ("ee", "ē")):
        t = t.replace(a, b)
    t = t.replace("#C#", "course").replace("#G#", "gelände")
    t = re.sub(r"\s+", " ", t).replace("( ", "(").replace(" )", ")").replace(" .", ".").strip()
    return t[:1].upper() + t[1:]


def build_geo():
    """Parte lenta (só à mão, quando algo mudar): pistas do OSM + relevo + horizonte de cada ponto."""
    geo = {"gen": datetime.datetime.now(JST).strftime("%Y-%m-%d"), "st": {}}
    allp = {}
    for key, (la, lo, b, t) in ST.items():
        r = RAD.get(key, 0.03); bb = (la - r, lo - r, la + r, lo + r)
        try:
            els = overpass(bb)
        except Exception as e:
            print("Overpass", key, e); continue
        for e in els:
            if e.get("tags", {}).get("piste:type") == "downhill" and e.get("geometry"):
                allp.setdefault(e["id"], (e, set()))[1].add(key)
    by = {}
    for pid, (e, keys) in allp.items():
        g = e["geometry"][len(e["geometry"]) // 2]
        k = min(keys, key=lambda kk: (g["lat"] - ST[kk][0]) ** 2 + ((g["lon"] - ST[kk][1]) * 0.8) ** 2)
        by.setdefault(k, []).append(e)
    for key, ps in by.items():
        la, lo, b, t = ST[key]; r = RAD.get(key, 0.03)
        dem = DEM((la - r, lo - r, la + r, lo + r))
        groups = {}
        for e in ps:
            tg = e["tags"]; man = NAMES.get(key, {}).get(e["id"])
            ja = man or tg.get("piste:name") or tg.get("name")
            en = man or tg.get("piste:name:en") or tg.get("name:en") or tg.get("name:ja-Latn") or tg.get("name:ja_rm") or (romaji(ja) if ja else None)
            gk = ja or f"#{e['id']}"
            G = groups.setdefault(gk, {"ja": ja, "en": en, "lv": tg.get("piste:difficulty"), "osm": [], "pts": []})
            G["osm"].append(e["id"])
            for pla, plo in points(e["geometry"], STEP):
                i, j = dem.ij(pla, plo); z0 = dem.z(i, j)
                if math.isnan(z0):
                    continue
                s_, a_ = dem.slope_asp(i, j)
                hz = []
                for q in range(NAZ):
                    az = 2 * math.pi * q / NAZ; dx = math.sin(az); dy = -math.cos(az); d = dem.cell * 2; m = 0.0
                    while d < 4000:
                        x = round(i + dx * d / dem.cell); y = round(j + dy * d / dem.cell)
                        if not (0 <= x < dem.W and 0 <= y < dem.H):
                            break
                        zz = dem.E[y][x]
                        if not math.isnan(zz):
                            m = max(m, (zz - z0) / d)
                        d += dem.cell * 2
                    hz.append(round(math.degrees(math.atan(m)) * 10))
                G["pts"].append([round(z0), round(math.degrees(s_), 1), round(math.degrees(a_)), hz])
        geo["st"][key] = [G for G in groups.values() if G["pts"]]
        print(key, len(ps), "trechos,", len(geo["st"][key]), "pistas,", sum(len(G["pts"]) for G in geo["st"][key]), "pontos")
    if len(geo["st"]) < len(ST) // 2:
        sys.exit(f"Só {len(geo['st'])} estações: não salvei (mantém o mapa anterior)")
    os.makedirs(os.path.dirname(GEO), exist_ok=True)
    json.dump(geo, open(GEO, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))


def main():
    """Parte rápida (toda rodada): só a previsão do tempo + a conta, usando o mapa guardado."""
    if not os.path.exists(GEO):
        print("sem cache/sunice_geo.json: rode com --geo"); return
    geo = json.load(open(GEO, encoding="utf-8"))["st"]
    now = datetime.datetime.now(JST)
    target = now.date() + datetime.timedelta(1) if now.hour >= 17 else now.date()
    prev = target - datetime.timedelta(1)
    out = {"gen": now.strftime("%Y-%m-%d %H:%M"), "target": target.isoformat(), "spots": {}}
    keys = [k for k in ST if k in geo]
    W8 = {}
    for c in range(0, len(keys), 10):   # 10 estações por pedido ao Open-Meteo
        ks = keys[c:c + 10]
        u = ("https://api.open-meteo.com/v1/forecast?latitude=" + ",".join(str(ST[k][0]) for k in ks)
             + "&longitude=" + ",".join(str(ST[k][1]) for k in ks)
             + "&elevation=" + ",".join(str((ST[k][2] + ST[k][3]) // 2) for k in ks)
             + "&hourly=temperature_2m,precipitation,direct_radiation,diffuse_radiation"
             "&past_days=2&forecast_days=2&timezone=Asia%2FTokyo")
        try:
            r = get(u)
        except Exception as e:
            print("Open-Meteo", e); continue
        for k, x in zip(ks, r if isinstance(r, list) else [r]):
            W8[k] = x["hourly"]
    for key in keys:
        if key not in W8:
            continue
        la, lo, b, t = ST[key]; mid = (b + t) // 2; h = W8[key]; hrs = []
        for k, tt in enumerate(h["time"]):
            d = tt[:10]; hh = int(tt[11:13])
            day = d == prev.isoformat() and 6 <= hh <= 19
            night = (d == prev.isoformat() and hh >= 20) or (d == target.isoformat() and hh <= 8)
            if not (day or night) or h["temperature_2m"][k] is None:
                continue
            ms = datetime.datetime.fromisoformat(tt).replace(tzinfo=JST).timestamp() * 1000 - 18e5
            el, az = sun_pos(ms, la, lo)
            hrs.append({"day": day, "hh": hh, "el": el, "az": az, "T": h["temperature_2m"][k],
                        "dir": h["direct_radiation"][k] or 0, "dif": h["diffuse_radiation"][k] or 0, "pr": h["precipitation"][k] or 0})
        res = []
        for G in geo[key]:
            n2 = n1 = c = 0; ss = sc = 0.0; zs = []
            for z0, sd, ad, hz in G["pts"]:
                s = math.radians(sd); a = math.radians(ad); dT = -0.0065 * (z0 - mid); W = RN = 0.0; NF = 0; TN = 99
                for x in hrs:
                    T = x["T"] + dT
                    if x["day"]:
                        I = x["dif"] * (1 + math.cos(s)) / 2
                        q = x["az"] / (2 * math.pi) * NAZ; q0 = int(q) % NAZ; f = q - int(q)
                        hor = math.radians((hz[q0] * (1 - f) + hz[(q0 + 1) % NAZ] * f) / 10)
                        if x["el"] > 0.05 and x["dir"] > 0 and x["el"] > hor:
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
            res.append({"name": G["ja"], "en": tidy(G["en"], G["ja"]), "lv": G["lv"], "p2": round(100 * n2 / c), "p1": round(100 * n1 / c),
                        "asp": round(math.degrees(math.atan2(ss, sc)) % 360), "slp": round(math.degrees(math.atan(math.hypot(ss, sc) / c))),
                        "zmin": min(zs), "zmax": max(zs)})
        sunh = [x["hh"] for x in hrs if x["day"] and x["dir"] > 150]
        out["spots"][key] = {"courses": res, "sunH": sunh, "prev": prev.isoformat()}
    print(len(out["spots"]), "estações")
    if not out["spots"]:
        return   # sem dados: mantém o arquivo anterior
    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))


if __name__ == "__main__":
    build_geo() if "--geo" in sys.argv else main()
