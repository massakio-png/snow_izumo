"""Cobertura do solo (floresta, campo, etc.) para a página drift/, a partir do
ESA WorldCover 2021 (10 m). Roda uma vez: grava drift_lc.json na mesma grade do relevo
da página (tiles GSI z14, 3x3, células de 2 px = ~16 m).
Classes WorldCover: 10 árvores, 20 arbustos, 30 campo, 40 cultivo, 50 construído,
60 solo nu, 70 neve, 80 água, 90 várzea, 95 mangue, 100 musgo/líquen."""
import json, math, base64, pathlib
import numpy as np, rasterio
from rasterio.windows import from_bounds

ROOT = pathlib.Path(__file__).resolve().parent.parent
SPOTS = {"wakasa": [35.3527, 134.4887]}
Z, NT, S = 14, 3, 2


def tile_url(lat, lon):
    la, lo = math.floor(lat / 3) * 3, math.floor(lon / 3) * 3
    return f"https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/ESA_WorldCover_10m_2021_v200_N{la:02d}E{lo:03d}_Map.tif"


def main():
    out = {}
    for k, (lat, lon) in SPOTS.items():
        n2 = 2 ** Z
        tx = math.floor((lon + 180) / 360 * n2)
        ty = math.floor((1 - math.log(math.tan(math.radians(lat)) + 1 / math.cos(math.radians(lat))) / math.pi) / 2 * n2)
        x0, y0, N = tx - (NT - 1) // 2, ty - (NT - 1) // 2, 256 * NT // S
        def ll(px, py):   # pixel global (z14, 256 px/tile) -> lat/lon
            X, Y = px / 256 / n2, py / 256 / n2
            return math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * Y)))), X * 360 - 180
        lat_n, lon_w = ll(x0 * 256, y0 * 256); lat_s, lon_e = ll((x0 + NT) * 256, (y0 + NT) * 256)
        with rasterio.open(tile_url(lat, lon)) as ds:
            win = from_bounds(lon_w - .002, lat_s - .002, lon_e + .002, lat_n + .002, ds.transform)
            a = ds.read(1, window=win); tr = ds.window_transform(win)
        inv = ~tr
        lc = np.zeros((N, N), dtype=np.uint8)
        for i in range(N):
            for j in range(N):
                la_, lo_ = ll(x0 * 256 + (j + .5) * S, y0 * 256 + (i + .5) * S)
                c, r = inv * (lo_, la_)
                r, c = int(r), int(c)
                lc[i, j] = a[r, c] if 0 <= r < a.shape[0] and 0 <= c < a.shape[1] else 0
        vals, cnt = np.unique(lc, return_counts=True)
        print(k, dict(zip(vals.tolist(), cnt.tolist())))
        out[k] = {"n": N, "src": "ESA WorldCover 2021", "lc": base64.b64encode(lc.tobytes()).decode()}
    (ROOT / "drift_lc.json").write_text(json.dumps(out, separators=(",", ":")))


if __name__ == "__main__":
    main()
