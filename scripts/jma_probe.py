"""Sonda 3: legenda dos mapas de neve do JMA."""
import re, urllib.request
def get(u, raw=False):
    r = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "snow_izumo probe"}), timeout=30)
    b = r.read(); return b if raw else b.decode("utf-8", "replace")
h = get("https://www.jma.go.jp/bosai/snow/"); print(h)
c = get("https://www.jma.go.jp/bosai/jmatile/js/jmatile.bundle__f6a55066e3ab65a98221.js")
for kw in ["legend", "Legend", "凡例", "snow", "cm", "255,153,0", "ff9900", "FF9900", "fa f5 00", "faf500", "FAF500"]:
    idx = [m.start() for m in re.finditer(re.escape(kw), c)][:4]
    print("KW", kw, len(idx))
    for i in idx[:3]: print("   ", c[max(0, i-200):i+300].replace("\n", " "))
for u in ["https://www.jma.go.jp/bosai/snow/js/snow.js", "https://www.jma.go.jp/bosai/jmatile/js/jmatile.config.json",
          "https://www.jma.go.jp/bosai/snow/const/legend.json"]:
    try: print("OK", u, get(u)[:500])
    except Exception as e: print("ERR", u, e)
