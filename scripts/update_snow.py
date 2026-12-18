"""Atualiza snow.json com a neve acumulada (cm) de cada estação.

Fontes:
- Weathernews (spotobs/{id}.json, medição do dia; skiobslist.json como reserva) para 9 estações.
- Site oficial da Utopia Saioto (bloco "ゲレンデNOW!").
"""
import json, re, urllib.request, datetime, pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "snow.json"
UA = {"User-Agent": "Mozilla/5.0 (snow_izumo bot; +https://github.com/massakio-png/snow_izumo)"}

WN = {  # id da página -> id do Weathernews
    "kotobiki": "36804", "daisen": "36904", "masumizu": "36907",
    "mizuho": "36801", "osorakan": "36706", "megahira": "36720", "wakasa": "36805",
    "hachikita": "36301", "yawata": "36712",
}

def get(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", "replace")

def fmt(ts):  # 20261214 -> 2026-12-14
    s = str(ts)
    return f"{s[:4]}-{s[4:6]}-{s[6:8]}"

def main():
    old = {}
    if OUT.exists():
        try:
            old = json.loads(OUT.read_text("utf-8")).get("spots", {})
        except Exception:
            old = {}
    spots = {}

    try:
        data = json.loads(get("https://site.weathernews.jp/site/ski/json/skiobslist.json"))
        days = data["ts"]
        for key, wid in WN.items():
            vals = data["snow_depth"].get(wid, [])
            cm, date = None, None
            for v, d in zip(reversed(vals), reversed(days)):
                if isinstance(v, (int, float)) and v != 999:
                    cm, date = int(v), fmt(d)
                    break
            spots[key] = {"cm": cm, "date": date, "src": "Weathernews"}
    except Exception as e:
        print("Weathernews falhou:", e)
        for key in WN:
            spots[key] = old.get(key, {"cm": None, "date": None, "src": "Weathernews"})

    today = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).strftime("%Y-%m-%d")
    for key, wid in WN.items():
        try:
            f = json.loads(get(f"https://site.weathernews.jp/site/ski/json/fcst_v1/fcst{wid}.json"))
            fc = []
            for d in f.get("mrf", []):
                day = d["ts"][:10]
                if day < today:
                    continue
                fc.append({"d": day, "wx": d.get("WX"), "max": d.get("MAXT"), "min": d.get("MINT"),
                           "pop": d.get("POP"), "g": d.get("grade")})
            spots.setdefault(key, {})["fc"] = fc[:10]
        except Exception as e:
            print("Previsão falhou:", key, e)
            spots.setdefault(key, {})["fc"] = old.get(key, {}).get("fc", [])

    # Situação da temporada (オープン前, 全面滑走可, 一部滑走可...) e datas de abertura/fim
    def iso(txt):
        m = re.match(r"(\d{4})年(\d{1,2})月(\d{1,2})日", txt or "")
        return f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}" if m else None
    for key, wid in WN.items():
        try:
            o = json.loads(get(f"https://site.weathernews.jp/site/ski/json/spotobs/{wid}.json"))
            dep = o.get("depth")
            if isinstance(dep, (int, float)) and dep not in (999, -999) and dep >= 0 and o.get("rank_text") != "オープン前":
                spots.setdefault(key, {}).update({"cm": int(dep), "date": today, "src": "Weathernews"})
            spots.setdefault(key, {})["season"] = {
                "st": o.get("rank_text"), "open": iso(o.get("open_str")), "openTxt": o.get("open_str"),
                "close": iso(o.get("close_str")), "closeTxt": o.get("close_str")}
        except Exception as e:
            print("Situação falhou:", key, e)
            if old.get(key, {}).get("season"):
                spots.setdefault(key, {})["season"] = old[key]["season"]

    try:
        html = get("https://www.saioto.co.jp/")
        m = re.search(r"<dt>積雪</dt>\s*<dd>\s*(\d+)\s*cm", html)
        t = re.search(r'<time datetime="(\d{4})\.(\d{1,2})\.(\d{1,2})', html)
        date = f"{t.group(1)}-{int(t.group(2)):02d}-{int(t.group(3)):02d}" if t else None
        spots["saioto"] = {"cm": int(m.group(1)) if m else None, "date": date if m else None, "src": "site oficial"}
    except Exception as e:
        print("Saioto falhou:", e)
        spots["saioto"] = old.get("saioto", {"cm": None, "date": None, "src": "site oficial"})

    # Sites oficiais (quando o Weathernews não informa a neve, ex.: só neve artificial)
    def txt(html):
        html = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", html, flags=re.S)
        return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))
    def official(key, url, pats, datepat):
        try:
            t = txt(get(url))
            vals = []
            for pat in pats:
                m = re.search(pat, t)
                if m: vals.append(int(m.group(1)))
            d = re.search(datepat, t)
            date = f"{d.group(1)}-{int(d.group(2)):02d}-{int(d.group(3)):02d}" if d else \
                datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).strftime("%Y-%m-%d")
            if vals and max(vals) > 0:
                sp = spots.setdefault(key, {})
                if sp.get("cm") is None:
                    sp.update({"cm": max(vals), "date": date, "src": "site oficial"})
            print("Oficial", key, vals, date)
        except Exception as e:
            print("Oficial falhou:", key, e)
    official("kotobiki", "https://ski.kotobiki.co.jp/",
             [r"積雪量\s*(\d+)\s*cm"], r"今日\s*\(?\s*(\d{4})\.(\d{1,2})\.(\d{1,2})")
    official("megahira", "https://www.megahira.co.jp/ski/",
             [r"天然雪\s*\]?\s*(\d+)\s*cm", r"人工雪\s*\]?\s*(\d+)\s*cm"], r"(\d{4})\.(\d{1,2})\.(\d{1,2})\s+\d{1,2}:\d{2}\s*更新")

    now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9)))
    out = {"updated": now.strftime("%Y-%m-%d %H:%M"), "spots": spots}
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", "utf-8")
    print(json.dumps(out, ensure_ascii=False))

if __name__ == "__main__":
    main()
