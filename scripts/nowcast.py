"""Atualização noturna da neve da manhã (nowcast.json).

À noite e de madrugada aparecem nuvens de neve repentinas (faixas que vêm do Mar do Japão)
que a previsão do fim da tarde não pegou. Por isso, de hora em hora, o robô junta:
  1. o que JÁ caiu desde as 17h: precipitação medida na Amedas mais próxima (気象庁),
     convertida em neve na altitude do meio da pista (mesma conta das páginas);
  2. o que AINDA vai cair até as 9h: rodada mais nova do modelo japonês MSM (sai a cada 3 h);
  3. a estimativa = 1 + 2, e o histórico da noite (como a estimativa foi mudando).
Janela igual à das páginas: 17h do dia anterior até 9h (🌙).
"""
import json, os, sys, math, datetime, urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from log_forecast import stations, sr, fzf, melt, keep, AMT, AMP, _get, JST  # mesma conta das páginas

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "nowcast.json")
LAPSE = 0.0065  # °C por metro: a Amedas fica no vale, a pista mais alto


def amedas_near(st, maxkm=15):
    """Amedas mais próxima com chuva (e de preferência temperatura) para cada estação."""
    t = _get(AMT)
    pts = []
    for code, v in t.items():
        e = v.get("elems", "")
        if len(e) < 2 or e[1] != "1":
            continue
        try:
            la = v["lat"][0] + v["lat"][1] / 60; lo = v["lon"][0] + v["lon"][1] / 60
        except Exception:
            continue
        pts.append((code, la, lo, (v.get("kjName", ""), v.get("enName", "")), v.get("alt"), e[0] == "1"))
    out = {}
    for i, s in st.items():
        best = None
        for code, la, lo, nm, alt, hast in pts:
            dy = (la - s["lat"]) * 111.0; dx = (lo - s["lon"]) * 111.0 * math.cos(math.radians(s["lat"]))
            d = (dx * dx + dy * dy) ** .5 + (0 if hast else 3)   # prefere quem mede temperatura
            if d <= maxkm and (best is None or d < best[0]):
                best = (d, code, nm, alt)
        if best:
            out[i] = {"code": best[1], "name": best[2][0], "en": best[2][1], "alt": best[3], "km": round(best[0], 1)}
    return out


_C = {}


def amedas_hours(code, start, end):
    """precipitação e temperatura hora a hora (chave 'YYYY-MM-DDTHH:00'), de start até end."""
    rec = {}
    t = start.replace(minute=0, second=0, microsecond=0)
    blocks = set()
    while t <= end:
        b = t.replace(hour=t.hour // 3 * 3)
        blocks.add(b)
        t += datetime.timedelta(hours=1)
    for b in sorted(blocks):
        u = AMP.format(code=code, ymd=b.strftime("%Y%m%d"), hh=b.hour)
        if u not in _C:
            try:
                _C[u] = _get(u)
            except Exception:
                _C[u] = {}
        rec.update(_C[u])
    out = {}
    for ts, r in rec.items():
        if ts[10:12] != "00" and False:
            pass
        if not ts.endswith("0000"):
            continue
        k = f"{ts[:4]}-{ts[4:6]}-{ts[6:8]}T{ts[8:10]}:00"
        def v(key):
            x = r.get(key)
            return x[0] if isinstance(x, list) and x and x[0] is not None and (len(x) < 2 or x[1] in (0, None)) else None
        wd = v("windDirection")   # 1..16 (1 = NNE, 16 = N), 0 = calmo
        out[k] = {"p": v("precipitation1h"), "t": v("temp"), "w": v("wind"), "d": (wd % 16) * 22.5 if wd else None}
    return out


def model(st, ids):
    q = lambda f: ",".join(str(f(st[i])) for i in ids)
    u = ("https://api.open-meteo.com/v1/forecast?latitude=" + q(lambda s: s["lat"]) + "&longitude=" + q(lambda s: s["lon"])
         + "&elevation=" + q(lambda s: s["alt"]["mid"])
         + "&hourly=precipitation,temperature_2m,freezing_level_height,wind_speed_10m,wind_direction_10m,wind_gusts_10m&wind_speed_unit=ms&models=jma_msm,best_match"
         + "&past_days=4&forecast_days=2&timezone=Asia%2FTokyo")
    req = urllib.request.Request(u, headers={"User-Agent": "snow_izumo-bot"})
    j = json.load(urllib.request.urlopen(req, timeout=90))
    return dict(zip(ids, j if isinstance(j, list) else [j]))


def hours_of(target):
    prev = target - datetime.timedelta(1)
    return [f"{prev.isoformat()}T{h:02d}:00" for h in range(17, 24)] + [f"{target.isoformat()}T{h:02d}:00" for h in range(0, 10)]


def main():
    now = datetime.datetime.now(JST)
    target = now.date() + datetime.timedelta(1) if now.hour >= 16 else now.date()
    out_path = OUT
    if len(sys.argv) > 1:   # conferência de manhãs passadas: python nowcast.py 2026-12-27 verify/x.json
        target = datetime.date.fromisoformat(sys.argv[1]); now = datetime.datetime.combine(target, datetime.time(9, 59), JST)
        out_path = os.path.join(ROOT, sys.argv[2])
    H = hours_of(target)
    st = stations()
    ids = list(st)
    old = {}
    if os.path.exists(out_path):
        try:
            old = json.load(open(out_path, encoding="utf-8"))
        except Exception:
            old = {}
    if old.get("target") != target.isoformat():
        old = {}
    try:
        am = amedas_near(st)
    except Exception as e:
        print("Amedas indisponível:", e); am = {}
    M = {}
    for k in range(0, len(ids), 20):
        try:
            M.update(model(st, ids[k:k + 20]))
        except Exception as e:
            print("Open-Meteo falhou:", e)
    start = datetime.datetime.fromisoformat(H[0]).replace(tzinfo=JST)
    end = min(now, datetime.datetime.fromisoformat(H[-1]).replace(tzinfo=JST))
    out = {"gen": now.strftime("%Y-%m-%d %H:%M"), "target": target.isoformat(), "spots": {}}
    stamp = now.strftime("%H:%M")
    for i in ids:
        s = st[i]; el = s["alt"]["mid"]
        m = M.get(i)
        if not m:
            continue
        h = m["hourly"]; tm = h["time"]
        def col(name):
            for key in (name + "_jma_msm", name + "_best_match", name):
                if h.get(key) and any(x is not None for x in h[key]):
                    return h[key]
            return [None] * len(tm)
        def bm(name):
            return h.get(name + "_best_match") or h.get(name) or [None] * len(tm)
        P, T, FZ = col("precipitation"), col("temperature_2m"), col("freezing_level_height")
        W, WD, G = col("wind_speed_10m"), col("wind_direction_10m"), col("wind_gusts_10m")
        FZb = bm("freezing_level_height")
        idx = {t: k for k, t in enumerate(tm)}
        ob = {}
        a = am.get(i)
        if a and end >= start:
            try:
                ob = amedas_hours(a["code"], start, end)
            except Exception as e:
                print("Amedas", i, e)
        S = 0.0; S_obs = 0.0; last_obs = None; n_obs = 0; S_mdl = 0.0; rem = 0.0; Sw = 0.0
        tt, ww, gg, uu, vv = [], [], [], 0.0, 0.0          # temperatura e vento da noite (medido + modelo)
        def addw(w, d):
            nonlocal uu, vv
            if w is not None:
                ww.append(w)
                if d is not None:
                    uu += w * math.sin(math.radians(d)); vv += w * math.cos(math.radians(d))
        for hh in H:
            k = idx.get(hh)
            fz = (FZ[k] if k is not None and FZ[k] is not None else (FZb[k] if k is not None else None))
            # modelo (noite inteira)
            if k is not None and P[k] is not None:
                p, t = P[k], T[k]
                fr = (0.0 if (t is not None and t > 2) else 0.5 if (t is not None and t > 1) else 1.0) * fzf(fz, el)
                S_mdl = melt(S_mdl + p * sr(t) * fzf(fz, el), p * (1 - fr), t)
            o = ob.get(hh)
            if o and o["p"] is not None:     # já medido
                t = o["t"] - LAPSE * (el - (a["alt"] or el)) if o["t"] is not None else (T[k] if k is not None else None)
                p = o["p"]; n_obs += 1; last_obs = hh
                fr = (0.0 if (t is not None and t > 2) else 0.5 if (t is not None and t > 1) else 1.0) * fzf(fz, el)
                sn = p * sr(t) * fzf(fz, el)
                S = melt(S + sn, p * (1 - fr), t)
                wm = W[k] if k is not None else None
                Sw = melt(Sw + sn * keep(wm, t), p * (1 - fr), t)
                S_obs = S
                if t is not None: tt.append(t)
                # vento: a Amedas fica no vale (sopra mais fraco); usa o modelo da montanha, corrigido se a Amedas
                # mostra vento bem mais forte que o previsto para ela
                if k is not None and W[k] is not None:
                    boost = 1.0
                    if o.get("w") is not None and o["w"] > 1.5 * (W[k] * 0.6):
                        boost = min(1.6, o["w"] / max(0.5, W[k] * 0.6))
                    addw(W[k] * boost, WD[k] if WD[k] is not None else o.get("d"))
                    if G[k] is not None: gg.append(G[k] * boost)
            elif k is not None and P[k] is not None:   # ainda vai cair: modelo mais novo
                p, t = P[k], T[k]
                fr = (0.0 if (t is not None and t > 2) else 0.5 if (t is not None and t > 1) else 1.0) * fzf(fz, el)
                before = S
                sn = p * sr(t) * fzf(fz, el)
                S = melt(S + sn, p * (1 - fr), t)
                Sw = melt(Sw + sn * keep(W[k], t), p * (1 - fr), t)
                rem += max(0.0, S - before)
                if t is not None: tt.append(t)
                addw(W[k], WD[k])
                if G[k] is not None: gg.append(G[k])
        e = {"est": round(S, 1), "obs": round(S_obs, 1) if n_obs else None, "rem": round(rem, 1),
             "mdl": round(S_mdl, 1), "upto": last_obs[11:16] if last_obs else None,
             "estw": round(Sw, 1),                                   # o que fica nos lugares expostos ao vento
             "tmin": round(min(tt), 1) if tt else None, "tlast": round(tt[-1], 1) if tt else None,
             "wmax": round(max(ww), 1) if ww else None, "gust": round(max(gg), 1) if gg else None,
             "wdir": round(math.degrees(math.atan2(uu, vv)) % 360) if (uu or vv) else None}
        if ob:
            lo = [o for hh, o in sorted(ob.items()) if hh in H and o.get("t") is not None]
            if lo:
                e["now"] = {"t": lo[-1]["t"], "w": lo[-1].get("w"), "d": lo[-1].get("d"), "h": sorted(x for x in ob if x in H and ob[x].get("t") is not None)[-1][11:16]}
        if a:
            e["am"] = {"name": a["name"], "en": a.get("en"), "km": a["km"], "alt": a["alt"]}
        hist = list((old.get("spots", {}).get(i) or {}).get("hist", []))
        if not hist or hist[-1].get("t") != stamp:
            hist.append({"t": stamp, "est": e["est"], "mdl": e["mdl"], "tmin": e["tmin"], "wmax": e["wmax"], "wdir": e["wdir"]})
        e["hist"] = hist[-24:]
        out["spots"][i] = e
    json.dump(out, open(out_path, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print("nowcast.json:", target, len(out["spots"]), "estações")


if __name__ == "__main__":
    main()
