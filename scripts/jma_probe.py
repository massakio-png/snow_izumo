"""Sonda 4."""
import re, urllib.request
def get(u):
    return urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "snow_izumo probe"}), timeout=30).read().decode("utf-8", "replace")
h = get("https://www.jma.go.jp/bosai/snow/")
for line in re.split(r"(?=<script)|(?=<link)", h): print("H>", line[:400])
print("U>", get("https://www.jma.go.jp/bosai/jmatile/js/jmatile.utility.bundle__d37717bbae2a31507f58.js"))
