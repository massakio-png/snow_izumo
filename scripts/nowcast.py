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
import jma_snow as J

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from log_forecast import stations, sr, fzf, melt, keep, sef850, AMT, AMP, _get, JST  # mesma conta das páginas

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "nowcast.json")
LAPSE = 0.0065  # °C por metro: a Amedas fica no vale, a pista mais alto


def amedas_near(st, maxkm=20):
    """Amedas para cada estação: perto E numa altitude parecida com a da pista.
    Uma Amedas no fundo do vale (ex.: Wakasa, 232 m) quase não vê a neve da montanha.
    Nota = km + 2 km a cada 100 m de diferença de altitude; quem mede neve ganha 4 km, quem não mede temperatura perde 3."""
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
        pts.append((code, la, lo, (v.get("kjName", ""), v.get("enName", "")), v.get("alt") or 0, e[0] == "1", len(e) > 5 and e[5] == "1"))
    out = {}
    for i, s in st.items():
        best = None; mid = s["alt"]["mid"]
        for code, la, lo, nm, alt, hast, hass in pts:
            dy = (la - s["lat"]) * 111.0; dx = (lo - s["lon"]) * 111.0 * math.cos(math.radians(s["lat"]))
            km = (dx * dx + dy * dy) ** .5
            if km > maxkm:
                continue
            sc = km + 2.0 * abs(mid - alt) / 100 - (4 if hass else 0) + (0 if hast else 3)
            if best is None or sc < best[0]:
                best = (sc, code, nm, alt, km)
        if best:
            out[i] = {"code": best[1], "name": best[2][0], "en": best[2][1], "alt": best[3], "km": round(best[4], 1)}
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
        out[k] = {"p": v("precipitation1h"), "t": v("temp"), "w": v("wind"), "d": (wd % 16) * 22.5 if wd else None, "s": v("snow1h")}
    return out


def model(st, ids):
    q = lambda f: ",".join(str(f(st[i])) for i in ids)
    u = ("https://api.open-meteo.com/v1/forecast?latitude=" + q(lambda s: s["lat"]) + "&longitude=" + q(lambda s: s["lon"])
         + "&elevation=" + q(lambda s: s["alt"]["mid"])
         + "&hourly=precipitation,temperature_2m,freezing_level_height,wind_speed_10m,wind_direction_10m,wind_gusts_10m,temperature_850hPa,wind_speed_850hPa,wind_direction_850hPa&wind_speed_unit=ms&models=jma_msm,best_match"
         + "&past_days=4&forecast_days=2&timezone=Asia%2FTokyo")
    req = urllib.request.Request(u, headers={"User-Agent": "snow_izumo-bot"})
    j = json.load(urllib.request.urlopen(req, timeout=90))
    return dict(zip(ids, j if isinstance(j, list) else [j]))


HIST = os.path.join(ROOT, "verify", "nowcast_hist.json")   # neve medida da noite (sem fator) por manhã
FACF = os.path.join(ROOT, "verify", "nowcast_fac.json")    # fator montanha × vale por estação
FAC = {}


def real_new(sp, d):
    """Neve nova real da manhã d: só a 'neve nova' publicada pelo site oficial.
    (A diferença de altura de um dia para o outro não serve: a neve assenta e a Weathernews atualiza com atraso.)"""
    if not sp:
        return None
    nh = (sp.get("newh") or {}).get(d)
    if nh and "aumento da altura" in (nh.get("win") or ""): nh = None   # diferença de altura não é medição de neve nova
    if nh and nh.get("cm") is not None:
        return nh["cm"]
    return None


def learn():
    """Fator = mediana de (neve nova oficial ÷ neve analisada pelo JMA, ou medida na Amedas) nas últimas manhãs com neve; começa em 1 e fica entre 0,5 e 4."""
    global FAC
    try:
        H = json.load(open(HIST, encoding="utf-8"))
        S = json.load(open(os.path.join(ROOT, "snow.json"), encoding="utf-8"))["spots"]
    except Exception:
        return
    fac, info = {}, {}
    for i in {k for d in H.values() for k in d}:
        rs = []
        for d in sorted(H)[-14:]:
            e = H[d].get(i)
            r = real_new(S.get(i), d)
            ob = J.mid(e.get("jma")) if e and e.get("jma") else (e or {}).get("raw")
            if not e or r is None or ob is None:
                continue
            if ob >= 2 and r >= 2:
                rs.append((d, r, ob, min(4.0, max(0.5, r / ob))))
        if rs:
            v = sorted(x[3] for x in rs)
            m = v[len(v) // 2] if len(v) % 2 else (v[len(v) // 2 - 1] + v[len(v) // 2]) / 2
            m = 1 + (m - 1) * min(1.0, len(rs) / 3)          # com poucas manhãs, puxa para 1
            fac[i] = round(m, 2)
            info[i] = [{"d": d, "real": r, "medido": round(o, 1)} for d, r, o, _ in rs]
    FAC = fac
    json.dump({"fac": fac, "base": info}, open(FACF, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def hours_of(target):
    prev = target - datetime.timedelta(1)
    return [f"{prev.isoformat()}T{h:02d}:00" for h in range(17, 24)] + [f"{target.isoformat()}T{h:02d}:00" for h in range(0, 10)]


def main():
    now = datetime.datetime.now(JST)
    target = now.date() + datetime.timedelta(1) if now.hour >= 17 else now.date()   # igual às páginas: amanhã só depois das 17h
    out_path = OUT
    if len(sys.argv) > 1:   # conferência de manhãs passadas: python nowcast.py 2026-12-27 verify/x.json
        target = datetime.date.fromisoformat(sys.argv[1]); now = datetime.datetime.combine(target, datetime.time(9, 59), JST)
        out_path = os.path.join(ROOT, sys.argv[2])
    H = hours_of(target)
    learn()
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
    try:
        AN, FC = J.times()
    except Exception as ex:
        print("JMA indisponível:", ex); AN, FC = [], {}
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
        T8, D8, W8 = col("temperature_850hPa"), col("wind_direction_850hPa"), col("wind_speed_850hPa")
        SEF = [sef850(T8[k], D8[k], W8[k], T[k]) for k in range(len(tm))]   # só alerta de faixas de neve do mar (850 hPa)
        t8s, sefm, u8, v8 = [], 1.0, 0.0, 0.0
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
            if k is not None and T8[k] is not None:
                t8s.append(T8[k]); sefm = max(sefm, SEF[k])
                if D8[k] is not None and W8[k] is not None:
                    u8 += W8[k] * math.sin(math.radians(D8[k])); v8 += W8[k] * math.cos(math.radians(D8[k]))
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
                if o.get("s") is not None and o["s"] > sn:   # a Amedas mede a neve direto: pluviômetro perde neve com vento
                    sn = o["s"]
                sn *= FAC.get(i, 1.0)                        # fator montanha × vale aprendido com os sites oficiais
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
             "estw": round(Sw, 1), "fac": FAC.get(i),                                   # o que fica nos lugares expostos ao vento
             "tmin": round(min(tt), 1) if tt else None, "tlast": round(tt[-1], 1) if tt else None,
             "wmax": round(max(ww), 1) if ww else None, "gust": round(max(gg), 1) if gg else None,
             "wdir": round(math.degrees(math.atan2(uu, vv)) % 360) if (uu or vv) else None,
             "t850": round(min(t8s), 1) if t8s else None, "sef": round(sefm, 2),
             "d850": round(math.degrees(math.atan2(u8, v8)) % 360) if (u8 or v8) else None}
        # ---- neve analisada e prevista pelo JMA (radar + modelo + medidores de neve), quadrado de 5 km ----
        if AN:
            try:
                t9 = datetime.datetime.fromisoformat(H[-1]).replace(tzinfo=JST)
                nowh = now.replace(minute=0, second=0, microsecond=0)
                last_an = max(datetime.datetime.strptime(x, "%Y%m%d%H%M%S").replace(tzinfo=datetime.timezone.utc).astimezone(JST) for x in AN)
                eo = min(nowh, t9, last_an)
                jo, gap = J.window(s["lat"], s["lon"], start, eo, AN) if eo > start else (None, None)
                if jo is not None:
                    fac = FAC.get(i, 1.0); jm = J.mid(jo) * fac
                    rj = 0.0; fcj = None
                    if eo < t9:
                        fcj, fst = J.forecast(s["lat"], s["lon"], eo, t9, FC)
                        msm_until = fst if fcj is not None else t9
                        for hh in H:   # horas que a previsão do JMA não cobre: modelo MSM
                            ht = datetime.datetime.fromisoformat(hh).replace(tzinfo=JST); k = idx.get(hh)
                            if eo < ht <= msm_until and k is not None and P[k] is not None:
                                fz = FZ[k] if FZ[k] is not None else FZb[k]
                                rj += P[k] * sr(T[k]) * fzf(fz, el)
                        if fcj is not None:
                            rj += J.mid(fcj) * fac
                    ratio = (Sw / S) if S > 0 else 1.0
                    e["amd_est"] = e["est"] if n_obs else None          # o que a conta pela Amedas daria (para comparar)
                    e.update({"src": "jma", "jma": {"obs": jo, "fc": fcj, "gap": gap, "upto": eo.strftime("%H:%M")},
                              "obs": round(jm, 1), "rem": round(rj, 1), "est": round(jm + rj, 1),
                              "estw": round((jm + rj) * ratio, 1), "upto": eo.strftime("%H:%M")})
            except Exception as ex:
                print("JMA", i, ex)
        if ob:
            lo = [o for hh, o in sorted(ob.items()) if hh in H and o.get("t") is not None]
            if lo:
                e["now"] = {"t": lo[-1]["t"], "w": lo[-1].get("w"), "d": lo[-1].get("d"), "h": sorted(x for x in ob if x in H and ob[x].get("t") is not None)[-1][11:16]}
        if a:
            e["am"] = {"name": a["name"], "en": a.get("en"), "km": a["km"], "alt": a["alt"]}
        hist = list((old.get("spots", {}).get(i) or {}).get("hist", []))
        if not hist or hist[-1].get("t") != stamp:
            hist.append({"t": stamp, "est": e["est"], "mdl": e["mdl"], "tmin": e["tmin"], "wmax": e["wmax"], "wdir": e["wdir"], "t850": e["t850"]})
        e["hist"] = hist[-24:]
        e["raw"] = round(S_obs / FAC.get(i, 1.0), 1) if n_obs else None   # medido sem o fator (para aprender)
        out["spots"][i] = e
    json.dump(out, open(out_path, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    # guarda a noite completa (depois das 9h) para aprender o fator
    if now.hour >= 9 and now.date() == target:
        try:
            Hh = json.load(open(HIST, encoding="utf-8"))
        except Exception:
            Hh = {}
        Hh[target.isoformat()] = {i: {"raw": e.get("raw"), "msm": e.get("mdl"), "am": (e.get("am") or {}).get("en"),
                                     "jma": (e.get("jma") or {}).get("obs")} for i, e in out["spots"].items()}
        Hh = {d: Hh[d] for d in sorted(Hh)[-30:]}
        os.makedirs(os.path.dirname(HIST), exist_ok=True)
        json.dump(Hh, open(HIST, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("nowcast.json:", target, len(out["spots"]), "estações")


if __name__ == "__main__":
    main()
