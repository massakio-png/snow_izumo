"""Guarda todo dia a previsão de neve da madrugada (🌙) para comparar depois com a neve real.

- Lê as estações (ST e LL) de chubu/index.html e yoho/index.html.
- Pede ao Open-Meteo a neve por hora nas 3 altitudes (山麓/中腹/山頂).
- 🌙 da manhã X = neve das 17h do dia anterior até as 8h do dia X (mesma conta da página).
- Salva em verify/forecast_log.json e gera verify/report.md (previsto × real).
"""
import json, re, datetime, urllib.request, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JST = datetime.timezone(datetime.timedelta(hours=9))
LEADS = [1, 2, 3]  # previsão feita hoje para a manhã de amanhã, depois de amanhã e em 3 dias


def stations():
    out = {}
    for page in ("chubu", "yoho"):
        s = open(os.path.join(ROOT, page, "index.html"), encoding="utf-8").read()
        ll = {k: (float(a), float(b)) for k, a, b in re.findall(r'(\w+):\[([\d.]+),([\d.]+)\]', re.search(r'const LL=\{(.*?)\};', s).group(1))}
        for m in re.finditer(r'\{id:"(\w+)",[^}]*?ja:"([^"]+)"[^}]*?base:(\d+),top:(\d+)', s):
            i, ja, base, top = m.group(1), m.group(2), int(m.group(3)), int(m.group(4))
            if i in ll and i not in out:
                out[i] = {"ja": ja, "page": page, "lat": ll[i][0], "lon": ll[i][1],
                          "alt": {"base": base, "mid": round((base + top) / 2), "top": top}}
    return out


def fetch(st, alt):
    ids = list(st)
    q = lambda f: ",".join(str(f(st[i])) for i in ids)
    u = ("https://api.open-meteo.com/v1/forecast?latitude=" + q(lambda s: s["lat"]) + "&longitude=" + q(lambda s: s["lon"])
         + "&elevation=" + q(lambda s: s["alt"][alt]) + "&hourly=snowfall,wind_speed_10m,wind_gusts_10m,wind_direction_10m,temperature_2m&wind_speed_unit=ms&timezone=Asia%2FTokyo&forecast_days=5")
    j = json.load(urllib.request.urlopen(u, timeout=60))
    if not isinstance(j, list):
        j = [j]
    return dict(zip(ids, j))


def night(h, target):
    """Neve (cm) das 17h do dia anterior até as 8h do dia target."""
    prev = (datetime.date.fromisoformat(target) - datetime.timedelta(1)).isoformat()
    tot, n = 0.0, 0
    for t, v in zip(h["time"], h["snowfall"]):
        d, hh = t[:10], int(t[11:13])
        if (d == prev and hh >= 17) or (d == target and hh < 8):
            if v is not None:
                tot += v; n += 1
    return round(tot, 1) if n >= 12 else None


def wind(h, target):
    """Vento da madrugada (17h do dia anterior até 8h): máximo, rajada, direção média e temperatura mínima."""
    import math
    prev = (datetime.date.fromisoformat(target) - datetime.timedelta(1)).isoformat()
    ws, gs, ts, u, v = [], [], [], 0.0, 0.0
    for k, t in enumerate(h["time"]):
        d, hh = t[:10], int(t[11:13])
        if not ((d == prev and hh >= 17) or (d == target and hh < 8)):
            continue
        w, g, dr, tp = (h.get(x, [None] * len(h["time"]))[k] for x in ("wind_speed_10m", "wind_gusts_10m", "wind_direction_10m", "temperature_2m"))
        if w is not None:
            ws.append(w)
            if dr is not None:
                u += w * math.sin(math.radians(dr)); v += w * math.cos(math.radians(dr))
        if g is not None: gs.append(g)
        if tp is not None: ts.append(tp)
    if len(ws) < 12:
        return None
    return {"max": round(max(ws), 1), "gust": round(max(gs), 1) if gs else None,
            "dir": round(math.degrees(math.atan2(u, v)) % 360) if (u or v) else None, "tmin": round(min(ts), 1) if ts else None}


DIR8 = ["北", "北東", "東", "南東", "南", "南西", "西", "北西"]


def report(log, snow):
    spots = snow.get("spots", {})
    rows, per, windy = [], {}, {}
    for target in sorted(log):
        prev = (datetime.date.fromisoformat(target) - datetime.timedelta(1)).isoformat()
        for i, e in log[target].items():
            hist = (spots.get(i) or {}).get("hist") or {}
            if target in hist and prev in hist:
                e["real"] = hist[target] - hist[prev]  # snow.json guarda só 7 dias: grava aqui para não perder
                e["depth"] = hist[target]
            if e.get("real") is None:
                continue
            real = e["real"]
            f = (e.get("lead1") or {})
            if not f:
                continue
            wd = f.get("wind") or {}
            rows.append((target, i, e["ja"], f.get("base"), f.get("mid"), f.get("top"), real, wd))
            for a in ("base", "mid", "top"):
                if f.get(a) is not None:
                    per.setdefault((i, e["ja"], a), []).append(f[a] - real)
            if f.get("mid") is not None and wd.get("max") is not None:
                windy.setdefault("強風（7m/s以上）" if wd["max"] >= 7 else "弱い風（7m/s未満）", []).append(abs(f["mid"] - real))
    L = ["# 🌙 予報 × 実際（積雪の増え方）", "",
         f"更新：{datetime.datetime.now(JST):%Y-%m-%d %H:%M}（日本時間）", "",
         "- 予報＝前日16:30ごろの『朝の新雪』予報（前日17時〜当日8時）。",
         "- 実際＝スキー場発表の積雪の、前日からの増加（cm）。雪は沈むので、実際の新雪より少なめに出ます。", ""]
    if per:
        L += ["## スキー場ごとの平均のずれ（予報 − 実際）", "", "| スキー場 | 日数 | 山麓 | 中腹 | 山頂 |", "|---|---|---|---|---|"]
        for i, ja in sorted({(k[0], k[1]) for k in per}):
            c = [per.get((i, ja, a)) for a in ("base", "mid", "top")]
            n = max(len(x) for x in c if x)
            L.append(f"| {ja} | {n} | " + " | ".join(f"{sum(x)/len(x):+.1f}" if x else "—" for x in c) + " |")
        L += ["", "＋は予報が多すぎ、−は少なすぎ。0に近い標高がいちばん当たっています。", ""]
    if windy:
        L += ["## 風とずれの関係（中腹、ずれの大きさの平均）", "", "| 夜の風 | 回数 | 平均のずれ |", "|---|---|---|"]
        for k in sorted(windy):
            x = windy[k]; L.append(f"| {k} | {len(x)} | {sum(x)/len(x):.1f} cm |")
        L += ["", "強風の夜のずれが大きければ、風で雪が運ばれている可能性があります。", ""]
    L += ["## 日ごとの記録", "", "| 日付 | スキー場 | 予報 山麓 | 中腹 | 山頂 | 実際 | 夜の風 |", "|---|---|---|---|---|---|---|"]
    fm = lambda v: "—" if v is None else f"{v:g}"
    for r in sorted(rows, reverse=True)[:400]:
        w = r[7]
        wt = "—" if w.get("max") is None else (("🌬️ " if w["max"] >= 7 else "") + (DIR8[round(w["dir"] / 45) % 8] if w.get("dir") is not None else "") + f" {w['max']:g}m/s")
        L.append(f"| {r[0]} | {r[2]} | {fm(r[3])} | {fm(r[4])} | {fm(r[5])} | {r[6]:+g} | {wt} |")
    if not rows:
        L.append("| （まだデータがありません。数日たつと表示されます） | | | | | | |")
    return "\n".join(L) + "\n"


def main():
    st = stations()
    today = datetime.datetime.now(JST).date()
    path = os.path.join(ROOT, "verify", "forecast_log.json")
    log = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {}
    data = {a: fetch(st, a) for a in ("base", "mid", "top")}
    made = datetime.datetime.now(JST).strftime("%Y-%m-%d %H:%M")
    for k in LEADS:
        target = (today + datetime.timedelta(k)).isoformat()
        day = log.setdefault(target, {})
        for i, s in st.items():
            v = {a: night(data[a][i]["hourly"], target) for a in data if data[a].get(i)}
            wd = wind(data["mid"][i]["hourly"], target) if data["mid"].get(i) else None
            day.setdefault(i, {"ja": s["ja"]})[f"lead{k}"] = dict(v, made=made, wind=wd)
    keep = (today - datetime.timedelta(120)).isoformat()
    log = {d: v for d, v in sorted(log.items()) if d >= keep}
    os.makedirs(os.path.dirname(path), exist_ok=True)
    json.dump(log, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    snow = json.load(open(os.path.join(ROOT, "snow.json"), encoding="utf-8"))
    rep = report(log, snow)
    json.dump(log, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    open(os.path.join(ROOT, "verify", "report.md"), "w", encoding="utf-8").write(rep)
    print(len(st), "estações registradas para", [(today + datetime.timedelta(k)).isoformat() for k in LEADS])


if __name__ == "__main__":
    main()
