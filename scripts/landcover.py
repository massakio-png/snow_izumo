"""Cobertura do solo e altura das árvores para a página drift/ (roda só quando falta algo).
- ESA WorldCover 2021 (10 m): classes (10 árvores, 20 arbustos, 30 campo, 40 cultivo,
  50 construído, 60 solo nu, 70 neve, 80 água, 90 várzea, 95 mangue, 100 musgo/líquen).
- Altura das copas: High Resolution Canopy Height Maps (WRI e Meta, 2024; ~1 m), média por célula.
Grava drift_lc.json na mesma grade do relevo da página (tiles GSI z14, 3x3, células de ~16 m)."""
import json, math, base64, pathlib, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "drift_lc.json"
SPOTS = {"wakasa": [35.3527, 134.4887]}
Z, NT, S = 14, 3, 2


def need():
    try:
        j = json.loads(OUT.read_text())
        return any(k not in j or "lc" not in j[k] or "ch" not in j[k] for k in SPOTS)
    except Exception:
        return True


def grid(lat, lon):
    n2 = 2 ** Z
    tx = math.floor((lon + 180) / 360 * n2)
    ty = math.floor((1 - math.log(math.tan(math.radians(lat)) + 1 / math.cos(math.radians(lat))) / math.pi) / 2 * n2)
    x0, y0, N = tx - (NT - 1) // 2, ty - (NT - 1) // 2, 256 * NT // S
    def ll(px, py):
        X, Y = px / 256 / n2, py / 256 / n2
        return math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * Y)))), X * 360 - 180
    return x0, y0, N, ll


def quadkey(lat, lon, z):
    n = 2 ** z
    x = int((lon + 180) / 360 * n); y = int((1 - math.log(math.tan(math.radians(lat)) + 1 / math.cos(math.radians(lat))) / math.pi) / 2 * n)
    q = ""
    for i in range(z, 0, -1):
        d = 0; m = 1 << (i - 1)
        if x & m: d += 1
        if y & m: d += 2
        q += str(d)
    return q


def main():
    import numpy as np, rasterio
    from rasterio.windows import from_bounds
    from rasterio.warp import transform as wtrans
    old = {}
    try: old = json.loads(OUT.read_text())
    except Exception: pass
    out = dict(old)
    for k, (lat, lon) in SPOTS.items():
        x0, y0, N, ll = grid(lat, lon)
        cells = [ll(x0 * 256 + (j + .5) * S, y0 * 256 + (i + .5) * S) for i in range(N) for j in range(N)]
        lat_n, lon_w = ll(x0 * 256, y0 * 256); lat_s, lon_e = ll((x0 + NT) * 256, (y0 + NT) * 256)
        rec = dict(old.get(k) or {}); rec["n"] = N
        if "lc" not in rec:
            la, lo = math.floor(lat / 3) * 3, math.floor(lon / 3) * 3
            url = f"https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/ESA_WorldCover_10m_2021_v200_N{la:02d}E{lo:03d}_Map.tif"
            with rasterio.open(url) as ds:
                win = from_bounds(lon_w - .002, lat_s - .002, lon_e + .002, lat_n + .002, ds.transform)
                a = ds.read(1, window=win); inv = ~ds.window_transform(win)
            lc = np.zeros(N * N, dtype=np.uint8)
            for idx, (la_, lo_) in enumerate(cells):
                c, r = inv * (lo_, la_); r, c = int(r), int(c)
                if 0 <= r < a.shape[0] and 0 <= c < a.shape[1]: lc[idx] = a[r, c]
            rec["lc"] = base64.b64encode(lc.tobytes()).decode(); rec["src"] = "ESA WorldCover 2021"
        if "ch" not in rec:
            ch = np.zeros(N * N, dtype=np.float32); cnt = np.zeros(N * N, dtype=np.float32)
            qks = sorted({quadkey(la_, lo_, 9) for la_, lo_ in [(lat_n, lon_w), (lat_n, lon_e), (lat_s, lon_w), (lat_s, lon_e)]})
            for qk in qks:
                url = f"https://dataforgood-fb-data.s3.amazonaws.com/forests/v1/alsgedi_global_v6_float/chm/{qk}.tif"
                try:
                    with rasterio.open(url) as ds:
                        xs, ys = wtrans("EPSG:4326", ds.crs, [lon_w, lon_e], [lat_s, lat_n])
                        win = from_bounds(min(xs), min(ys), max(xs), max(ys), ds.transform).intersection(
                            rasterio.windows.Window(0, 0, ds.width, ds.height))
                        # lê reduzido (~4 m) para não baixar demais
                        f = max(1, int(round(4 / abs(ds.transform.a))))
                        a = ds.read(1, window=win, out_shape=(max(1, int(win.height // f)), max(1, int(win.width // f))),
                                    resampling=rasterio.enums.Resampling.average)
                        wt = ds.window_transform(win) * rasterio.Affine.scale(win.width / a.shape[1], win.height / a.shape[0])
                        inv = ~wt
                        cx, cy = wtrans("EPSG:4326", ds.crs, [c[1] for c in cells], [c[0] for c in cells])
                        for idx in range(N * N):
                            c, r = inv * (cx[idx], cy[idx]); r, c = int(r), int(c)
                            if 0 <= r < a.shape[0] and 0 <= c < a.shape[1]:
                                v = a[r, c]
                                if v == v and 0 <= v < 80: ch[idx] += v; cnt[idx] += 1
                    print("CHM", qk, "ok")
                except Exception as e:
                    print("CHM", qk, "falhou:", e)
            if cnt.sum() > 0:
                h = np.where(cnt > 0, ch / np.maximum(cnt, 1), 0)
                rec["ch"] = base64.b64encode(np.clip(np.round(h), 0, 255).astype(np.uint8).tobytes()).decode()
                rec["chsrc"] = "WRI/Meta High Resolution Canopy Height Maps (2024)"
                print(k, "altura média das copas (m):", float(h[h > 0].mean()) if (h > 0).any() else 0)
        out[k] = rec
    OUT.write_text(json.dumps(out, separators=(",", ":")))


if __name__ == "__main__":
    if "--check" in sys.argv:
        sys.exit(1 if need() else 0)
    main()
