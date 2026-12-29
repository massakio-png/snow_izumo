"""Confere o modelo MSM nas últimas manhãs, comparando no MESMO lugar:
previsão do MSM feita na véspera (rodada de ~24 h antes) no ponto e altitude da Amedas que mede neve
× neve medida por essa Amedas das 17h às 9h. Também a mistura automática (best_match) e a 'neve nova' oficial."""
import json, os, sys, datetime, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from log_forecast import stations, sr, fzf, melt, amedas_pick, amedas_night, JST, _get

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DAYS = sys.argv[1:] or [(datetime.date.today() - datetime.timedelta(k)).isoformat() for k in range(4, -1, -1)]


def night(h, key, target, el):
    prev = (datetime.date.fromisoformat(target) - datetime.timedelta(1)).isoformat()
    P, T, FZ = h.get(key) or [], h.get(key.replace("precipitation", "temperature_2m")) or [], h.get(key.replace("precipitation", "freezing_level_height")) or []
    S = 0.0; n = 0
    for k, t in enumerate(h["time"]):
        d, hh = t[:10], int(t[11:13])
        if not ((d == prev and hh >= 17) or (d == target and hh <= 9)):
            continue
        p = P[k] if k < len(P) else None
        if p is None:
            continue
        tp = T[k] if k < len(T) else None; fz = FZ[k] if k < len(FZ) else None
        fr = (0.0 if (tp is not None and tp > 2) else 0.5 if (tp is not None and tp > 1) else 1.0) * fzf(fz, el)
        S = melt(S + p * sr(tp) * fzf(fz, el), p * (1 - fr), tp); n += 1
    return round(S, 1) if n >= 12 else None


def main():
    st = stations()
    am = amedas_pick(st)
    tab = json.load(urllib.request.urlopen(urllib.request.Request("https://www.jma.go.jp/bosai/amedas/const/amedastable.json", headers={"User-Agent": "snow_izumo"}), timeout=30))
    pts = {}
    for i, a in am.items():
        v = tab[a["code"]]
        pts.setdefault(a["code"], {"lat": v["lat"][0] + v["lat"][1] / 60, "lon": v["lon"][0] + v["lon"][1] / 60, "alt": v.get("alt") or 0,
                                   "name": a["name"], "en": v.get("enName"), "st": []})["st"].append(i)
    codes = list(pts)
    d0, d1 = (datetime.date.fromisoformat(DAYS[0]) - datetime.timedelta(1)).isoformat(), DAYS[-1]
    F = {}
    for k in range(0, len(codes), 15):
        cs = codes[k:k + 15]; q = lambda f: ",".join(str(f(pts[c])) for c in cs)
        u = ("https://previous-runs-api.open-meteo.com/v1/forecast?latitude=" + q(lambda p: round(p["lat"], 4)) + "&longitude=" + q(lambda p: round(p["lon"], 4))
             + "&elevation=" + q(lambda p: p["alt"])
             + "&hourly=precipitation_previous_day1,temperature_2m_previous_day1,freezing_level_height_previous_day1,precipitation,temperature_2m,freezing_level_height"
             + f"&models=jma_msm,best_match&start_date={d0}&end_date={d1}&timezone=Asia%2FTokyo")
        try:
            j = json.load(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "snow_izumo"}), timeout=90))
        except Exception as e:
            print("Open-Meteo falhou:", e); continue
        for c, x in zip(cs, j if isinstance(j, list) else [j]):
            F[c] = x["hourly"]
    snow = json.load(open(os.path.join(ROOT, "snow.json"), encoding="utf-8"))["spots"]
    out = {"gen": datetime.datetime.now(JST).strftime("%Y-%m-%d %H:%M"), "days": DAYS, "points": {}}
    for c, p in pts.items():
        h = F.get(c)
        rec = {"name": p["name"], "en": p["en"], "alt": p["alt"], "st": p["st"], "d": {}}
        for d in DAYS:
            ob = amedas_night(c, d)
            r = {"obs": (ob or {}).get("new"), "obs_diff": (ob or {}).get("diff")}
            if h:
                r["msm_v"] = night(h, "precipitation_previous_day1_jma_msm", d, p["alt"])   # feito na véspera
                r["msm_0"] = night(h, "precipitation_jma_msm", d, p["alt"])                 # rodada mais recente
                r["bm_v"] = night(h, "precipitation_previous_day1_best_match", d, p["alt"])
            rec["d"][d] = r
        out["points"][c] = rec
    out["official"] = {i: (snow.get(i) or {}).get("newh") for i in st if (snow.get(i) or {}).get("newh")}
    # previsão do MSM no ponto e altitude (meio da pista) de cada estação, feita na véspera
    out["resorts"] = {}
    ids = list(st)
    for k in range(0, len(ids), 15):
        cs = ids[k:k + 15]; q = lambda f: ",".join(str(f(st[c])) for c in cs)
        u = ("https://previous-runs-api.open-meteo.com/v1/forecast?latitude=" + q(lambda p: p["lat"]) + "&longitude=" + q(lambda p: p["lon"])
             + "&elevation=" + q(lambda p: p["alt"]["mid"])
             + "&hourly=precipitation_previous_day1,temperature_2m_previous_day1,freezing_level_height_previous_day1,precipitation,temperature_2m,freezing_level_height"
             + f"&models=jma_msm&start_date={d0}&end_date={d1}&timezone=Asia%2FTokyo")
        try:
            j = json.load(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "snow_izumo"}), timeout=90))
        except Exception as e:
            print("Open-Meteo (estações) falhou:", e); continue
        for c, x in zip(cs, j if isinstance(j, list) else [j]):
            h = x["hourly"]; el = st[c]["alt"]["mid"]
            out["resorts"][c] = {d: {"msm_v": night(h, "precipitation_previous_day1", d, el), "msm_0": night(h, "precipitation", d, el)} for d in DAYS}
    os.makedirs(os.path.join(ROOT, "verify"), exist_ok=True)
    json.dump(out, open(os.path.join(ROOT, "verify", "msm_check.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("ok", len(pts), "Amedas")


if __name__ == "__main__":
    main()
