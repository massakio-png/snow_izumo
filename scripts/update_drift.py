"""Dados para a página de acúmulo de neve pelo vento (drift/index.html).
Guarda o vento, a temperatura e a neve hora a hora (3 dias para trás e 2 para a frente)
e as pistas do OpenStreetMap, para o celular não consultar a Open-Meteo direto (erro 429 no 4G)."""
import json, urllib.request, urllib.parse, datetime, pathlib, time

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "drift.json"
JST = datetime.timezone(datetime.timedelta(hours=9))
SPOTS = {"wakasa": {"ll": [35.3527, 134.4887], "mid": 985, "r": 0.03}}   # r: meia-largura da caixa das pistas (graus)
VARS = "snowfall,precipitation,freezing_level_height,temperature_2m,wind_speed_80m,wind_direction_80m,wind_speed_10m,direct_radiation,diffuse_radiation,cloud_cover"


def get(url, data=None):
    for k in range(3):
        try:
            req = urllib.request.Request(url, data=data, headers={"User-Agent": "snow_izumo-bot"})
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except Exception as e:
            print("erro", e); time.sleep(20 * (k + 1))
    raise RuntimeError("falhou: " + url)


def main():
    old = {}
    if OUT.exists():
        try: old = json.loads(OUT.read_text())
        except Exception: old = {}
    out = {"gen": datetime.datetime.now(JST).isoformat(timespec="minutes"), "spots": {}}
    for k, s in SPOTS.items():
        la, lo = s["ll"]
        try:
            j = get(f"https://api.open-meteo.com/v1/forecast?latitude={la}&longitude={lo}&elevation={s['mid']}"
                    f"&hourly={VARS}&wind_speed_unit=ms&past_days=3&forecast_days=2&timezone=Asia%2FTokyo")
            h = j["hourly"]
            try:   # vento do modelo japonês MSM (5 km): 10 m e 850 hPa (~1500 m, vento livre acima das cristas)
                m = get(f"https://api.open-meteo.com/v1/forecast?latitude={la}&longitude={lo}&models=jma_msm"
                        f"&hourly=wind_speed_10m,wind_direction_10m,wind_speed_850hPa,wind_direction_850hPa"
                        f"&wind_speed_unit=ms&past_days=3&forecast_days=2&timezone=Asia%2FTokyo")["hourly"]
                if m.get("time") == h.get("time"):
                    for a, b in [("wind_speed_10m", "msm_ws10"), ("wind_direction_10m", "msm_wd10"),
                                 ("wind_speed_850hPa", "msm_ws850"), ("wind_direction_850hPa", "msm_wd850")]:
                        h[b] = m.get(a)
            except Exception as e:
                print("MSM falhou:", e)
        except Exception as e:
            print("Open-Meteo falhou:", e); h = (old.get("spots", {}).get(k) or {}).get("hourly")
        pis = (old.get("spots", {}).get(k) or {}).get("pistes")
        if not pis:   # pistas mudam pouco: busca só uma vez
            try:
                r = s["r"]; bb = f"{la-r},{lo-r*1.2},{la+r},{lo+r*1.2}"
                q = f'[out:json][timeout:25];(way["piste:type"="downhill"]({bb});way["aerialway"]({bb}););out geom;'
                e = get("https://overpass-api.de/api/interpreter", urllib.parse.urlencode({"data": q}).encode())
                pis = [{"t": {x: el.get("tags", {}).get(x) for x in ("name", "piste:name", "piste:difficulty", "aerialway") if el.get("tags", {}).get(x)},
                        "g": [[round(p["lat"], 6), round(p["lon"], 6)] for p in el.get("geometry", [])]}
                       for el in e.get("elements", []) if el.get("geometry")]
            except Exception as ex:
                print("Overpass falhou:", ex); pis = None
        out["spots"][k] = {"hourly": h, "pistes": pis}
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")))
    print("drift.json gravado")


if __name__ == "__main__":
    main()
