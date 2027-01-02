"""Guarda todo dia a previsão de neve da madrugada (🌙) para comparar depois com a neve real.

- Lê as estações (ST e LL) de chubu/index.html e yoho/index.html.
- Pede ao Open-Meteo a neve por hora nas 3 altitudes (山麓/中腹/山頂).
- 🌙 da manhã X = neve das 16h do dia anterior até as 9h do dia X (mesma conta da página).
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
         + "&elevation=" + q(lambda s: s["alt"][alt]) + "&hourly=snowfall,precipitation,freezing_level_height,wind_speed_10m,wind_gusts_10m,wind_direction_10m,temperature_2m,temperature_850hPa,wind_speed_850hPa,wind_direction_850hPa&wind_speed_unit=ms&timezone=Asia%2FTokyo&forecast_days=5")
    j = json.load(urllib.request.urlopen(u, timeout=60))
    if not isinstance(j, list):
        j = [j]
    for x in j:
        sea850(x.get("hourly"))
    return dict(zip(ids, j))


def slr(t):
    """Método antigo: neve da Open-Meteo × (0,7 até −1 °C, sobe até 1,5 em −8 °C). Guardado só para comparação."""
    return 0.7 if (t is None or t >= -1) else min(1.5, 0.7 + 0.12 * (-1 - t))


def sr(t):
    """Método atual (igual à página): cm de neve por mm de precipitação, pela temperatura."""
    if t is None:
        return 0.7
    return 0.0 if t > 2 else 0.5 if t > 1 else 1.0 if t >= 0 else min(1.6, 1.0 + 0.15 * (-t))


def keep(w, t):
    """Parte da neve que fica com o vento (lugar exposto), igual à página."""
    if w is None or t is None or t > -1 or w < 5:
        return 1.0
    dry = t <= -3
    return (0.9 if dry else 0.95) if w < 7 else (0.75 if dry else 0.88) if w < 10 else (0.55 if dry else 0.78) if w < 13 else (0.4 if dry else 0.7)


def sef850(t8, d8, w8, t2):
    """Ar frio em 850 hPa (≤ −6 ℃) com vento de oeste a norte: faixas de neve do Mar do Japão que os modelos
    subestimam nas montanhas. Fator na precipitação: ×1,1 em −6 ℃ até ×1,4 (igual às páginas)."""
    if t8 is None or t8 > -6 or w8 is None or w8 < 5 or d8 is None or (t2 is not None and t2 > 2):
        return 1.0
    if not (d8 >= 240 or d8 <= 30):
        return 1.0
    return min(1.4, 1.1 + 0.05 * (-6 - t8))


def sea850(h):
    """Aplica o fator acima à precipitação hora a hora (uma vez)."""
    if not h or h.get("_sea") or not h.get("temperature_850hPa") or not h.get("precipitation"):
        return
    n = len(h["time"]); g = lambda k: h.get(k) or [None] * n
    T8, D8, W8, T2 = g("temperature_850hPa"), g("wind_direction_850hPa"), g("wind_speed_850hPa"), g("temperature_2m")
    h["sef"] = [sef850(T8[k], D8[k], W8[k], T2[k]) for k in range(n)]
    # só alerta: não multiplica mais a precipitação (testado em 27–28/12)
    h["_sea"] = True


def fzf(fz, el):
    """Se o nível de congelamento está bem acima da estação (ar quente em cima), é chuva: igual à página."""
    if fz is None or el is None:
        return 1.0
    dz = fz - el
    return 1.0 if dz <= 500 else 0.0 if dz >= 1200 else (1200 - dz) / 700


def melt(S, r, t):
    """Neve nova que derrete/assenta com chuva ou calor depois de cair: igual à página."""
    if r and r > 0:
        S *= max(0.0, 1 - 0.15 * r)
    if t is not None and t > 0:
        S = max(0.0, S - 0.3 * t)
    return S


def night(h, target, wind_loss=False, old=False, el=None):
    """Neve (cm) das 16h do dia anterior até as 9h do dia target (convertida pela temperatura)."""
    prev = (datetime.date.fromisoformat(target) - datetime.timedelta(1)).isoformat()
    tot, n = 0.0, 0
    temps = h.get("temperature_2m") or [None] * len(h["time"])
    winds = h.get("wind_speed_10m") or [None] * len(h["time"])
    precs = h.get("precipitation") or [None] * len(h["time"])
    fzs = h.get("freezing_level_height") or [None] * len(h["time"])
    for t, v, tp, w, pr, fz in zip(h["time"], h["snowfall"], temps, winds, precs, fzs):
        d, hh = t[:10], int(t[11:13])
        if not ((d == prev and hh >= 17) or (d == target and hh <= 9)):
            continue
        rain = 0.0
        if not old and pr is not None:
            frac = (0.0 if (tp is not None and tp > 2) else 0.5 if (tp is not None and tp > 1) else 1.0) * fzf(fz, el)
            v = pr * sr(tp) * fzf(fz, el)
            rain = pr * (1 - frac)
        elif v is not None:
            v = v / 0.7 * slr(tp)
        if v is None:
            continue
        v = v * (keep(w, tp) if wind_loss else 1.0)
        tot = tot + v if old else melt(tot + v, rain, tp)
        n += 1
    return round(tot, 1) if n >= 12 else None


def wind(h, target):
    """Vento da madrugada (17h do dia anterior até 8h): máximo, rajada, direção média e temperatura mínima."""
    import math
    prev = (datetime.date.fromisoformat(target) - datetime.timedelta(1)).isoformat()
    ws, gs, ts, u, v = [], [], [], 0.0, 0.0
    for k, t in enumerate(h["time"]):
        d, hh = t[:10], int(t[11:13])
        if not ((d == prev and hh >= 17) or (d == target and hh <= 9)):
            continue
        w, g, dr, tp = (h.get(x, [None] * len(h["time"]))[k] for x in ("wind_speed_10m", "wind_gusts_10m", "wind_direction_10m", "temperature_2m"))
        if w is not None:
            ws.append(w)
            if dr is not None:
                u += w * math.sin(math.radians(dr)); v += w * math.cos(math.radians(dr))
        if g is not None: gs.append(g)
        if tp is not None: ts.append(tp)
    if len(ws) < 14:
        return None
    return {"max": round(max(ws), 1), "gust": round(max(gs), 1) if gs else None,
            "dir": round(math.degrees(math.atan2(u, v)) % 360) if (u or v) else None, "tmin": round(min(ts), 1) if ts else None}


# ===== Amedas (気象庁) : neve real medida =====
AMT = "https://www.jma.go.jp/bosai/amedas/const/amedastable.json"
AMP = "https://www.jma.go.jp/bosai/amedas/data/point/{code}/{ymd}_{hh:02d}.json"


def _get(u):
    req = urllib.request.Request(u, headers={"User-Agent": "snow_izumo verify (github.com/massakio-png/snow_izumo)"})
    return json.load(urllib.request.urlopen(req, timeout=30))


_AMC = {}


def amedas_pick(st, maxkm=20):
    """Para cada estação de esqui, a estação Amedas mais próxima que mede neve (até maxkm)."""
    import math
    try:
        t = _get(AMT)
    except Exception as e:
        print("Amedas: tabela indisponível", e); return {}
    pts = []
    for code, v in t.items():
        try:
            la = v["lat"][0] + v["lat"][1] / 60; lo = v["lon"][0] + v["lon"][1] / 60
        except Exception:
            continue
        pts.append((code, la, lo, v.get("kjName", ""), v.get("alt")))
    today = datetime.datetime.now(JST).date()
    def has_snow(code):  # confere nos dados se a estação mede profundidade de neve
        for back in (0, 1):
            d = today - datetime.timedelta(back)
            for hh in (6, 3, 0):
                u = AMP.format(code=code, ymd=d.strftime("%Y%m%d"), hh=hh)
                if u not in _AMC:
                    try:
                        _AMC[u] = _get(u)
                    except Exception:
                        _AMC[u] = {}
                if any("snow" in r for r in _AMC[u].values()):
                    return True
                if _AMC[u]:
                    return False
        return False
    out, ok = {}, {}
    for i, s in st.items():
        cand = []
        for code, la, lo, nm, alt in pts:
            dy = (la - s["lat"]) * 111.0; dx = (lo - s["lon"]) * 111.0 * math.cos(math.radians(s["lat"]))
            d = (dx * dx + dy * dy) ** .5
            if d <= maxkm:
                cand.append((d, code, nm, alt))
        for d, code, nm, alt in sorted(cand)[:6]:
            if code not in ok:
                ok[code] = has_snow(code)
            if ok[code]:
                out[i] = {"code": code, "km": round(d, 1), "name": nm, "alt": alt}
                break
    return out


def amedas_night(code, target):
    """Neve medida da noite (17h do dia anterior até 8h): soma de snow1h e diferença de profundidade."""
    prev = datetime.date.fromisoformat(target) - datetime.timedelta(1)
    tg = datetime.date.fromisoformat(target)
    rec = {}
    for day, hh in ((prev, 15), (prev, 18), (prev, 21), (tg, 0), (tg, 3), (tg, 6), (tg, 9)):
        u = AMP.format(code=code, ymd=day.strftime("%Y%m%d"), hh=hh)
        if u not in _AMC:
            try:
                _AMC[u] = _get(u)
            except Exception:
                _AMC[u] = {}
        rec.update(_AMC[u])
    def val(key, ts):
        x = rec.get(ts, {}).get(key)
        return x[0] if isinstance(x, list) and x and x[0] is not None and (len(x) < 2 or x[1] in (0, None)) else None
    p = prev.strftime("%Y%m%d"); t = tg.strftime("%Y%m%d")
    hours = [f"{p}{h:02d}0000" for h in range(17, 24)] + [f"{t}{h:02d}0000" for h in range(0, 10)]
    s1 = [val("snow1h", ts) for ts in hours]
    d17, d08 = val("snow", f"{p}160000"), val("snow", f"{t}090000")
    got = [x for x in s1 if x is not None]
    if len(got) < 12 and (d17 is None or d08 is None):
        return None
    return {"new": round(sum(got), 1) if len(got) >= 12 else None,
            "diff": (d08 - d17) if (d17 is not None and d08 is not None) else None, "depth": d08}


DIR8 = ["北", "北東", "東", "南東", "南", "南西", "西", "北西"]


def report(log, snow):
    spots = snow.get("spots", {})
    try:
        NH = json.load(open(os.path.join(ROOT, "verify", "nowcast_hist.json"), encoding="utf-8"))
    except Exception:
        NH = {}
    rows, per, windy = [], {}, {}
    for target in sorted(log):
        prev = (datetime.date.fromisoformat(target) - datetime.timedelta(1)).isoformat()
        for i, e in log[target].items():
            am = e.get("amedas") or {}
            jm = (NH.get(target, {}).get(i) or {}).get("jma")
            nw = ((spots.get(i) or {}).get("newh") or {}).get(target)
            if nw and "aumento da altura" in (nw.get("win") or ""): nw = None   # diferença de altura não é medição de neve nova
            # "real" (por ordem): neve nova publicada pelo site oficial > neve analisada pelo JMA > medidor da Amedas.
            # A diferença de altura (Weathernews/site) não é mais usada: a neve assenta e a atualização atrasa.
            if nw and nw.get("cm") is not None:
                e["real"] = nw["cm"]; e["real_src"] = "公式（新雪）"
            elif jm:
                e["real"] = round((jm[0] + jm[1]) / 2, 1); e["real_rng"] = jm; e["real_src"] = "気象庁解析"
            elif am.get("new") is not None:
                e["real"] = am["new"]; e["real_src"] = "アメダス"
            elif e.get("real_src") == "スキー場":
                e.pop("real", None); e.pop("real_src", None)
            if e.get("real") is None:
                continue
            real = e["real"]
            f = (e.get("lead1") or {})
            if not f:
                continue
            wd = f.get("wind") or {}
            rows.append((target, i, e["ja"], f.get("base"), f.get("mid"), f.get("top"), real, wd, e.get("real_src", ""), (e.get("amedas") or {}).get("name", ""), f.get("mid_w")))
            for a in ("base", "mid", "top", "mid_w", "mid_old"):
                if f.get(a) is not None:
                    per.setdefault((i, e["ja"], a), []).append(f[a] - real)
            if f.get("mid") is not None and wd.get("max") is not None:
                windy.setdefault("強風（7m/s以上）" if wd["max"] >= 7 else "弱い風（7m/s未満）", []).append(abs(f["mid"] - real))
    L = ["# 🌙 予報 × 実際（積雪の増え方）", "",
         f"更新：{datetime.datetime.now(JST):%Y-%m-%d %H:%M}（日本時間）", "",
         "- 予報＝前日16:30ごろの『朝の新雪』予報（前日16時〜当日9時）。",
         "- 実際＝スキー場公式の「新雪」発表 ＞ 気象庁の解析降雪量（レーダー＋積雪計、5km四方、17時〜8時）＞ 近くのアメダスの降雪量。積雪の前日差（ウェザーニュース等）は使わない（雪が沈む・更新が遅れるため）。", ""]
    if per:
        L += ["## スキー場ごとの平均のずれ（予報 − 実際）", "", "| スキー場 | 日数 | 山麓 | 中腹 | 山頂 | 中腹（風で減らした） | 中腹（前の計算方法） |", "|---|---|---|---|---|---|---|"]
        for i, ja in sorted({(k[0], k[1]) for k in per}):
            c = [per.get((i, ja, a)) for a in ("base", "mid", "top", "mid_w", "mid_old")]
            n = max(len(x) for x in c if x)
            L.append(f"| {ja} | {n} | " + " | ".join(f"{sum(x)/len(x):+.1f}" if x else "—" for x in c) + " |")
        L += ["", "＋は予報が多すぎ、−は少なすぎ。0に近い列がいちばん当たっています。「風で減らした」は、風で飛ばされるぶんを引いた予報。「前の計算方法」は12/24まで使っていた、Open-Meteoの雪の量を気温で増やす方法です。", ""]
    if windy:
        L += ["## 風とずれの関係（中腹、ずれの大きさの平均）", "", "| 夜の風 | 回数 | 平均のずれ |", "|---|---|---|"]
        for k in sorted(windy):
            x = windy[k]; L.append(f"| {k} | {len(x)} | {sum(x)/len(x):.1f} cm |")
        L += ["", "強風の夜のずれが大きければ、風で雪が運ばれている可能性があります。", ""]
    L += ["## 日ごとの記録", "", "| 日付 | スキー場 | 予報 山麓 | 中腹 | 山頂 | 中腹（風で減らした） | 実際 | 実際の出どころ | 夜の風 |", "|---|---|---|---|---|---|---|---|---|"]
    fm = lambda v: "—" if v is None else f"{v:g}"
    for r in sorted(rows, reverse=True)[:400]:
        w = r[7]
        wt = "—" if w.get("max") is None else (("🌬️ " if w["max"] >= 7 else "") + (DIR8[round(w["dir"] / 45) % 8] if w.get("dir") is not None else "") + f" {w['max']:g}m/s")
        src = f"アメダス {r[9]}" if r[8] == "アメダス" else r[8]
        L.append(f"| {r[0]} | {r[2]} | {fm(r[3])} | {fm(r[4])} | {fm(r[5])} | {fm(r[10])} | {r[6]:g} | {src} | {wt} |")
    if not rows:
        L.append("| （まだデータがありません。数日たつと表示されます） | | | | | | | | |")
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
            v = {a: night(data[a][i]["hourly"], target, el=data[a][i].get("elevation")) for a in data if data[a].get(i)}
            if data["mid"].get(i):
                v["mid_w"] = night(data["mid"][i]["hourly"], target, wind_loss=True, el=data["mid"][i].get("elevation"))
            wd = wind(data["mid"][i]["hourly"], target) if data["mid"].get(i) else None
            day.setdefault(i, {"ja": s["ja"]})[f"lead{k}"] = dict(v, made=made, wind=wd)
    am = amedas_pick(st)
    print("Amedas:", {i: (a["name"], a["km"]) for i, a in am.items()})
    for back in (0, 1, 2):  # manhã de hoje e, se faltou, as anteriores
        target = (today - datetime.timedelta(back)).isoformat()
        if target not in log:
            continue
        for i, a in am.items():
            e = log[target].get(i)
            if not e or (e.get("amedas") or {}).get("new") is not None:
                continue
            ob = amedas_night(a["code"], target)
            if ob:
                e["amedas"] = dict(ob, code=a["code"], name=a["name"], km=a["km"], alt=a["alt"])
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
    if "--se-faltar" in sys.argv:
        # Chamado pelo robô de toda hora: o horário fixo das 16:33 às vezes atrasa até de madrugada no GitHub,
        # e aí a previsão da véspera não fica guardada. Aqui: entre 16h e 23h59, se a de amanhã ainda não foi guardada, guarda.
        now = datetime.datetime.now(JST)
        p = os.path.join(ROOT, "verify", "forecast_log.json")
        lg = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}
        tm = (now.date() + datetime.timedelta(1)).isoformat()
        feito = any((v.get("lead1") or {}).get("made", "")[:10] == now.date().isoformat() and (v.get("lead1") or {}).get("made", "")[11:13] >= "16"
                    for v in lg.get(tm, {}).values() if isinstance(v, dict))   # a feita de madrugada (horário atrasado) não conta
        if not (16 <= now.hour <= 23) or feito:
            print("previsão da véspera: nada a fazer"); sys.exit(0)
    main()
