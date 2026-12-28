"""Sonda 7: limites de cor de cada elemento."""
import re, urllib.request
c = urllib.request.urlopen(urllib.request.Request("https://www.jma.go.jp/bosai/snow/table/snow.properties__71cd34045781dcaa9026.xml", headers={"User-Agent": "x"}), timeout=30).read().decode()
for el in re.findall(r'<element id="(\w+)"', c):
    seg = c[c.index('<element id="%s"' % el):]; seg = seg[:seg.index("</element>")]
    col = seg[seg.find("color: function"):seg.find("bgColor")]
    print("T>", el, re.findall(r">= *(\d+)\) *return '#(\w+)'", col), re.findall(r"else +return '#(\w+)'", col))
