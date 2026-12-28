"""Sonda 6: propriedades (legenda) dos mapas de neve."""
import re, urllib.request
def get(u):
    return urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "snow_izumo probe"}), timeout=30).read().decode("utf-8", "replace")
c = get("https://www.jma.go.jp/bosai/snow/table/snow.properties__71cd34045781dcaa9026.xml")
print("LEN", len(c))
for kw in ["snowd", "snowf12h", "snowf01h"]:
    for m in list(re.finditer(r'id="%s"' % kw, c))[:1]:
        seg = c[m.start()-100:m.start()+5000]
        for k in range(0, len(seg), 300): print("X>", seg[k:k+300].replace("\n", " "))
