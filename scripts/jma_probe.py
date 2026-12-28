"""Sonda 2: URL e cores dos mapas de neve do JMA."""
import json, re, math, urllib.request, zlib, struct, io
def get(u, raw=False):
    r = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "snow_izumo probe"}), timeout=30)
    b = r.read(); return b if raw else b.decode("utf-8", "replace")
T = json.loads(get("https://www.jma.go.jp/bosai/jmatile/data/snow/targetTimes.json"))
an = [t for t in T if t["basetime"] == t["validtime"]]; fc = [t for t in T if t["basetime"] != t["validtime"]]
print("analises", len(an), an[0]["basetime"], an[-1]["basetime"], "previsoes", len(fc), sorted(t["validtime"] for t in fc))
for f in ["jmatile.bundle__f6a55066e3ab65a98221.js", "jmatile.utility.bundle__d37717bbae2a31507f58.js"]:
    try:
        c = get("https://www.jma.go.jp/bosai/jmatile/js/" + f); print("JS", f, len(c))
        for m in re.findall(r'.{100}surf.{150}', c)[:6]: print("  SURF>>", m)
        for kw in ["snowd", "snowf"]:
            for m in re.finditer(kw, c):
                print("  ", kw, ">>", c[max(0, m.start()-150):m.start()+250].replace("\n", " ")); break
        for m in re.findall(r'.{200}#[0-9a-fA-F]{6}.{300}', c)[:3]: print("  COLOR>>", m)
    except Exception as e:
        print("ERR", f, e)
def png_colors(b):
    # decodificador PNG simples (8 bits, RGBA/RGB/paleta)
    assert b[:8] == b"\x89PNG\r\n\x1a\n"; p = 8; idat = b""; pal = None; trns = None
    while p < len(b):
        n = struct.unpack(">I", b[p:p+4])[0]; t = b[p+4:p+8]; d = b[p+8:p+8+n]; p += 12 + n
        if t == b"IHDR": w, h, bd, ct = struct.unpack(">IIBB", d[:10])
        elif t == b"PLTE": pal = [tuple(d[i:i+3]) for i in range(0, len(d), 3)]
        elif t == b"tRNS": trns = d
        elif t == b"IDAT": idat += d
    return w, h, bd, ct, len(pal or []), (pal[:40] if pal else None), trns[:40] if trns else None
def tile(lat, lon, z):
    n = 2 ** z; x = int((lon + 180) / 360 * n); y = int((1 - math.log(math.tan(math.radians(lat)) + 1 / math.cos(math.radians(lat))) / math.pi) / 2 * n); return x, y
b = an[0]["basetime"]
for el in ["snowd", "snowf12h", "snowf24h", "snowf12h_nd", "amds_snowd"]:
    for z in (8, 9, 10):
        x, y = tile(34.5953, 132.1457, z)
        for pat in ["https://www.jma.go.jp/bosai/jmatile/data/snow/{b}/none/{v}/surf/{el}/{z}/{x}/{y}.png"]:
            u = pat.format(b=b, v=b, el=el, z=z, x=x, y=y)
            try:
                d = get(u, raw=True); print("TILE OK", el, z, len(d), png_colors(d))
            except Exception as e:
                print("TILE ERR", el, z, u, e)
