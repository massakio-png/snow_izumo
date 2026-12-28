"""Neve analisada e prevista pelo JMA ("Kongo no yuki"), lida dos mapas do site.

O JMA calcula a neve a cada hora numa grade de ~5 km (radar + modelo + medidores de neve da Amedas)
e prevê até 6 horas à frente. O site mostra isso como mapas coloridos; aqui lemos a cor do quadrado
de cada estação e transformamos em faixa de centímetros (os limites de cada cor são os da legenda do JMA).
"""
import json, math, struct, zlib, urllib.request, datetime

BASE = "https://www.jma.go.jp/bosai/jmatile/data/snow"
JST = datetime.timezone(datetime.timedelta(hours=9))
Z = 10  # maior zoom com imagem real (cada pixel ~150 m; a grade do JMA tem ~5 km)

# limites da legenda do JMA (cm): cor -> faixa. Transparente = 0; #f2f2ff = acima de 0 e abaixo do 1º limite
LEG = {
    "snowd":    [1, 5, 20, 50, 100, 150, 200],
    "snowf03h": [3, 5, 10, 15, 20, 25, 30],
    "snowf06h": [5, 10, 15, 20, 25, 30, 40],
    "snowf12h": [7, 15, 20, 25, 30, 40, 50],
    "snowf24h": [10, 20, 30, 40, 50, 60, 70],
}
COLS = [(160, 210, 255), (33, 140, 255), (0, 65, 255), (250, 245, 0), (255, 153, 0), (255, 40, 0), (180, 0, 104)]
FAINT = (242, 242, 255)
HOURS = {"snowf03h": 3, "snowf06h": 6, "snowf12h": 12, "snowf24h": 24}


def _get(u, raw=False):
    req = urllib.request.Request(u, headers={"User-Agent": "snow_izumo (github.com/massakio-png/snow_izumo)"})
    b = urllib.request.urlopen(req, timeout=30).read()
    return b if raw else json.loads(b)


def _png(b):
    """Decodifica PNG (paleta 1/2/4/8 bits ou RGB/RGBA 8 bits) -> função pixel(x, y) = (r, g, b, a)."""
    assert b[:8] == b"\x89PNG\r\n\x1a\n"
    p = 8; idat = b""; pal = None; trns = b""
    while p < len(b):
        n = struct.unpack(">I", b[p:p + 4])[0]; t = b[p + 4:p + 8]; d = b[p + 8:p + 8 + n]; p += 12 + n
        if t == b"IHDR":
            w, h, bd, ct = struct.unpack(">IIBB", d[:10])
        elif t == b"PLTE":
            pal = [tuple(d[i:i + 3]) for i in range(0, len(d), 3)]
        elif t == b"tRNS":
            trns = d
        elif t == b"IDAT":
            idat += d
    raw = zlib.decompress(idat)
    ch = {3: 1, 2: 3, 6: 4, 0: 1, 4: 2}[ct]
    bpp = max(1, ch * bd // 8)
    stride = (w * ch * bd + 7) // 8
    rows = []; prev = bytearray(stride); i = 0
    for _ in range(h):
        f = raw[i]; line = bytearray(raw[i + 1:i + 1 + stride]); i += 1 + stride
        for x in range(stride):
            a = line[x - bpp] if x >= bpp else 0; up = prev[x]; c = prev[x - bpp] if x >= bpp else 0
            if f == 1: line[x] = (line[x] + a) & 255
            elif f == 2: line[x] = (line[x] + up) & 255
            elif f == 3: line[x] = (line[x] + ((a + up) >> 1)) & 255
            elif f == 4:
                pa, pb, pc = abs(up - c), abs(a - c), abs(a + up - 2 * c)
                pr = a if (pa <= pb and pa <= pc) else (up if pb <= pc else c)
                line[x] = (line[x] + pr) & 255
        rows.append(line); prev = line

    def px(x, y):
        line = rows[y]
        if ct == 3:
            per = 8 // bd; byte = line[x // per]; sh = (per - 1 - x % per) * bd
            k = (byte >> sh) & ((1 << bd) - 1)
            al = trns[k] if k < len(trns) else 255
            r, g, bb = pal[k]
            return r, g, bb, al
        if ct == 6:
            return tuple(line[x * 4:x * 4 + 4])
        if ct == 2:
            return tuple(line[x * 3:x * 3 + 3]) + (255,)
        return (line[x], line[x], line[x], 255)
    return px


_T = {}


def _tile(el, bt, vt, x, y):
    k = (el, bt, vt, x, y)
    if k not in _T:
        u = f"{BASE}/{bt}/none/{vt}/surf/{el}/{Z}/{x}/{y}.png"
        try:
            _T[k] = _png(_get(u, raw=True))
        except Exception:
            _T[k] = None
    return _T[k]


def value(el, bt, vt, lat, lon):
    """Faixa (lo, hi) em cm no quadrado do JMA que contém o ponto; None se não há dado."""
    n = 2 ** Z * 256
    gx = (lon + 180) / 360 * n
    gy = (1 - math.log(math.tan(math.radians(lat)) + 1 / math.cos(math.radians(lat))) / math.pi) / 2 * n
    px = _tile(el, bt, vt, int(gx // 256), int(gy // 256))
    if px is None:
        return None
    r, g, b, a = px(int(gx) % 256, int(gy) % 256)
    lim = LEG[el]
    if a == 0:
        return (0.0, 0.0)
    if (r, g, b) == FAINT:
        return (0.0, float(lim[0]))
    for i, c in enumerate(COLS):
        if sum(abs(u - v) for u, v in zip((r, g, b), c)) < 30:
            return (float(lim[i]), float(lim[i + 1]) if i + 1 < len(lim) else lim[i] * 1.3)
    if (r, g, b) == (255, 255, 255):
        return (0.0, 0.0)
    return None


def mid(v):
    return None if v is None else round((v[0] + v[1]) / 2, 1)


def times():
    """(análises, previsões): análises = [hora 'YYYYmmddHHMMSS' UTC]; previsões = {validtime: basetime}."""
    T = _get(f"{BASE}/targetTimes.json")
    an = sorted({t["basetime"] for t in T if t["basetime"] == t["validtime"]})
    fc = {t["validtime"]: t["basetime"] for t in T if t["basetime"] != t["validtime"]}
    return an, fc


def ts(dt):
    return dt.astimezone(datetime.timezone.utc).strftime("%Y%m%d%H%M%S")


def cover(start, end, available):
    """Cobre [start, end] (horários JST, horas cheias) com janelas de 12/6/3 h que terminam em análises existentes.
    Retorna lista de (elemento, horário final) e as horas que ficaram de fora."""
    out = []; t = end
    while (t - start).total_seconds() >= 3 * 3600:
        left = (t - start).total_seconds() / 3600
        for el, hh in (("snowf12h", 12), ("snowf06h", 6), ("snowf03h", 3)):
            if hh <= left and ts(t) in available:
                out.append((el, t)); t -= datetime.timedelta(hours=hh); break
        else:
            t -= datetime.timedelta(hours=1)   # sem análise nesse horário: anda 1 h (fica um buraco)
    return out, round((t - start).total_seconds() / 3600)


def window(lat, lon, start, end, an):
    """Neve analisada (lo, hi) entre start e end (JST)."""
    parts, gap = cover(start, end, set(an))
    lo = hi = 0.0; ok = True
    for el, t in parts:
        v = value(el, ts(t), ts(t), lat, lon)
        if v is None:
            ok = False; break
        lo += v[0]; hi += v[1]
    return ((round(lo, 1), round(hi, 1)), gap) if ok and parts else (None, None)


def forecast(lat, lon, start, end, fc):
    """Neve prevista pelo JMA (lo, hi) entre start e end, se as janelas de 3/6 h da previsão cobrirem."""
    parts = []; t = end
    while (t - start).total_seconds() >= 3 * 3600:
        left = (t - start).total_seconds() / 3600
        for el, hh in (("snowf06h", 6), ("snowf03h", 3)):
            if hh <= left and ts(t) in fc:
                parts.append((el, t)); t -= datetime.timedelta(hours=hh); break
        else:
            break
    if not parts:
        return None, None
    lo = hi = 0.0
    for el, tt in parts:
        v = value(el, fc[ts(tt)], ts(tt), lat, lon)
        if v is None:
            return None, None
        lo += v[0]; hi += v[1]
    return (round(lo, 1), round(hi, 1)), t
