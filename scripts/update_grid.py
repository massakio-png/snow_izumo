"""Previsão em grade para o mapa (mapa/index.html).
Busca na Open-Meteo a cada ~3 h e grava grid.json, para o celular não precisar
consultar a Open-Meteo (evita o erro 429 de excesso de pedidos)."""
import json, urllib.request, datetime, pathlib, time

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "grid.json"
JST = datetime.timezone(datetime.timedelta(hours=9))
# regiões: [sul, oeste, norte, leste, passo]
REG = {"west": [33.7, 130.8, 36.1, 135.2, 0.15],   # Chugoku + Hyogo
       "chubu": [35.3, 136.3, 37.4, 139.1, 0.15]}  # Gifu, Nagano, Niigata
HOURS = 30

def get(url):
    for k in range(4):
        try:
            with urllib.request.urlopen(url, timeout=60) as r:
                return json.load(r)
        except Exception as e:
            print("erro", e); time.sleep(30 * (k + 1))
    raise RuntimeError("falhou")

def main():
    now = datetime.datetime.now(JST)
    if OUT.exists():
        try:
            old = json.loads(OUT.read_text())
            gen = datetime.datetime.fromisoformat(old["gen"])
            if (now - gen).total_seconds() < 2.6 * 3600:
                print("grid.json recente, nada a fazer"); return
        except Exception:
            pass
    out = {"gen": now.isoformat(timespec="minutes"), "t0": None, "reg": {}}
    sent = 0
    for name, (s, w, n, e, st) in REG.items():
        ny = int(round((n - s) / st)) + 1; nx = int(round((e - w) / st)) + 1
        pts = [(round(s + y * st, 3), round(w + x * st, 3)) for y in range(ny) for x in range(nx)]
        P, S, T = [], [], []
        for i in range(0, len(pts), 150):
            ch = pts[i:i + 150]
            if sent + len(ch) > 550:          # limite por minuto da Open-Meteo
                time.sleep(65); sent = 0
            url = ("https://api.open-meteo.com/v1/forecast?latitude=" + ",".join(str(a) for a, _ in ch)
                   + "&longitude=" + ",".join(str(b) for _, b in ch)
                   + f"&hourly=precipitation,snowfall,temperature_2m&forecast_hours={HOURS}&timezone=Asia%2FTokyo")
            js = get(url); sent += len(ch)
            js = js if isinstance(js, list) else [js]
            for d in js:
                h = d["hourly"]
                if out["t0"] is None: out["t0"] = h["time"][0]
                P.append([round(v or 0, 1) for v in h["precipitation"]])
                S.append([round(v or 0, 2) for v in h["snowfall"]])
                T.append([round(v) if v is not None else None for v in h["temperature_2m"]])
        out["reg"][name] = {"la0": s, "lo0": w, "st": st, "ny": ny, "nx": nx, "p": P, "s": S, "t": T}
    # estações: neve por hora na altitude média da pista (para o ranking 明朝の新雪)
    html = (ROOT / "mapa" / "index.html").read_text()
    i = html.index("const ST=") + 9; j = html.index(";\n", i)
    ST = json.loads(html[i:j]); ids = list(ST)
    if sent + len(ids) * 4 > 550: time.sleep(65)
    url = ("https://api.open-meteo.com/v1/forecast?latitude=" + ",".join(str(ST[k]["ll"][0]) for k in ids)
           + "&longitude=" + ",".join(str(ST[k]["ll"][1]) for k in ids)
           + "&elevation=" + ",".join(str(round((ST[k]["b"] + ST[k]["t"]) / 2)) for k in ids)
           + "&hourly=snowfall&past_days=1&forecast_days=3&timezone=Asia%2FTokyo")
    js = get(url); js = js if isinstance(js, list) else [js]
    out["stn"] = {"t0": js[0]["hourly"]["time"][0],
                  "s": {k: [round(v or 0, 2) for v in d["hourly"]["snowfall"]] for k, d in zip(ids, js)}}
    OUT.write_text(json.dumps(out, separators=(",", ":")))
    print("grid.json gravado", sum(len(r["p"]) for r in out["reg"].values()), "pontos")

if __name__ == "__main__":
    main()
