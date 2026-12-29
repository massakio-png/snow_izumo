"""Sonda: onde cada site oficial de Ensei publica a 'neve nova' (新雪/降雪)."""
import json, re, sys, urllib.request, urllib.parse
I = json.load(open("info.json"))["spots"]
IDS = sys.argv[1:] or ["nozawa","romance","togari","madarao","tangram","goryu","iwatake","cortina","happo","tsugaike","arai","charmant","akakura","shiga","meiho","takasu","dyna","whitepia","washigatake"]
KW = re.compile(r"(snow|gelande|condition|info|weather|today|report|course|slope|ゲレンデ|積雪|天気|コンディション|状況)", re.I)
PAT = re.compile(r"(新雪|降雪|積雪|new ?snow|snow ?depth)[^0-9]{0,25}(\d{1,3})\s*(cm|ｃｍ|センチ)", re.I)
def get(u):
    r = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0 (snow_izumo bot)"}), timeout=20)
    b = r.read(); cs = (r.headers.get_content_charset() or "utf-8")
    try: return b.decode(cs, "replace")
    except Exception: return b.decode("utf-8", "replace")
def txt(h):
    h = re.sub(r"<script.*?</script>|<style.*?</style>", " ", h, flags=re.S | re.I)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", h))
for i in IDS:
    hp = (I.get(i) or {}).get("hp")
    print("=" * 10, i, hp)
    if not hp: continue
    seen = set(); q = [hp]; n = 0
    try:
        h0 = get(hp)
    except Exception as e:
        print("  ERR", e); continue
    links = []
    for m in re.finditer(r'href="([^"#]+)"[^>]*>(.*?)</a>', h0, re.S | re.I):
        u = urllib.parse.urljoin(hp, m.group(1)); t = re.sub(r"<[^>]+>", "", m.group(2)).strip()[:30]
        if urllib.parse.urlparse(u).netloc == urllib.parse.urlparse(hp).netloc and (KW.search(u) or KW.search(t)) and u not in links:
            links.append(u)
    for u in [hp] + links[:10]:
        try:
            h = h0 if u == hp else get(u)
        except Exception as e:
            print("  ERR", u, e); continue
        t = txt(h); hits = [t[max(0, m.start() - 40):m.end() + 40] for m in PAT.finditer(t)][:4]
        js = re.findall(r'(https?://[^"\']+\.json[^"\']*|/[^"\']+\.json)', h)[:3]
        if hits or js: print("  URL", u); [print("    >", x) for x in hits]; [print("    JSON", x) for x in js]
