"""Sonda: descobrir como o site do JMA ('Kongo no yuki') serve os mapas de neve."""
import json, re, urllib.request
def get(u, raw=False):
    r = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "snow_izumo probe"}), timeout=30)
    b = r.read(); return b if raw else b.decode("utf-8", "replace")
for u in ["https://www.jma.go.jp/bosai/jmatile/data/snow/targetTimes.json",
          "https://www.jma.go.jp/bosai/jmatile/data/snow/targetTimes_N1.json",
          "https://www.jma.go.jp/bosai/jmatile/data/snow/targetTimes_N2.json"]:
    try:
        t = get(u); j = json.loads(t); print("OK", u, len(j)); print(json.dumps(j[:6], ensure_ascii=False)); print(json.dumps(j[-3:], ensure_ascii=False))
    except Exception as e:
        print("ERR", u, e)
try:
    h = get("https://www.jma.go.jp/bosai/snow/")
    print("HTML", len(h)); js = re.findall(r'src="([^"]+\.js[^"]*)"', h); print(js)
    for s in js:
        u = s if s.startswith("http") else "https://www.jma.go.jp/bosai/snow/" + s.lstrip("./")
        try:
            c = get(u); print("JS", u, len(c))
            for m in sorted(set(re.findall(r'snow[a-zA-Z0-9_]{0,12}', c)))[:80]: print("  ", m)
            for m in re.findall(r'.{60}jmatile.{120}', c)[:10]: print("  >>", m)
        except Exception as e: print("ERR", u, e)
except Exception as e:
    print("ERR html", e)
