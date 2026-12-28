"""Sonda 5."""
import re, urllib.request
def get(u):
    return urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "snow_izumo probe"}), timeout=30).read().decode("utf-8", "replace")
h = get("https://www.jma.go.jp/bosai/snow/")
s = h[h.rfind("<script>"):]
for k in range(0, len(s), 380): print("S>", s[k:k+380])
for u in re.findall(r'["`](\.{0,2}/?[\w./-]+\.json)', s):
    full = "https://www.jma.go.jp/bosai/snow/" + u if not u.startswith("..") else "https://www.jma.go.jp/bosai/" + u[3:]
    try:
        c = get(full); print("J>", full, len(c))
        for k in range(0, min(len(c), 6000), 380): print("JJ>", c[k:k+380])
    except Exception as e: print("ERR", full, e)
