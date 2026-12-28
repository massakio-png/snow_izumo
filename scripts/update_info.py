"""Gera info.json com os dados fixos de cada estação (página da Weathernews).

Usado pelos cards das páginas yoho/, hakuba/ e chubu/: altitude, pistas, lifts,
níveis, passes, estacionamento, temporada, horário, endereço, telefone e site.
Roda no máximo uma vez a cada 20 horas (os dados mudam pouco).
"""
import json, re, html as H, datetime, pathlib, urllib.request, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "info.json"
UA = {"User-Agent": "Mozilla/5.0 (snow_izumo bot; +https://github.com/massakio-png/snow_izumo)"}
sys.path.insert(0, str(ROOT / "scripts"))
from update_snow import WN  # noqa: E402

LABELS = ["標高","コース数","リフト数","ボード滑走割合","ボード滑走","コース難易度","スキーヤー/ボーダー割合","レンタル",
    "レンタル料金","スクール","リフト料金","初滑り情報","キャッシュレス決済","決済方法","スノーパーク","パイプ","キッズパーク",
    "ゲレンデグルメ","ペットの同伴","近場の温泉","住所","お問い合わせ","ホームページ","営業期間","営業時間","交通案内","施設",
    "駐車場","感染症対策","春スキー","パウダースノー","クロスコース","ナイター"]
INLINE = r"span|a|b|strong|em|i|small|sup|sub|font|abbr"

def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
        return r.read().decode("utf-8", "replace")

def lines(doc):
    doc = re.sub(r"<(script|style|header|footer|nav)\b[^>]*>.*?</\1>", " ", doc, flags=re.S | re.I)
    doc = re.sub(r"<br\s*/?>", "\n", doc, flags=re.I)
    doc = re.sub(rf"</?(?:{INLINE})\b[^>]*>", "", doc, flags=re.I)
    doc = re.sub(r"<[^>]+>", "\n", doc)
    out = []
    for x in H.unescape(doc).split("\n"):
        x = re.sub(r"[ \t\u3000\xa0]+", " ", x).strip()
        if x: out.append(x)
    return out

# Sites oficiais corrigidos (a Weathernews mostra um endereço antigo)
HP_FIX = {"wakasa": "https://hyounosen-ski.jp/", "arai": "https://www.lottehotel.com/arai-resort/ja"}

def parse(wid):
    doc = get(f"https://weathernews.jp/ski/spot/{wid}/")
    m = re.search(r'<a[^>]+href="([^"]+)"[^>]*>\s*ホームページ\s*</a>', doc)
    hp = H.unescape(m.group(1)) if m else None
    fac = [x.strip() for k, x in re.findall(r'facilityList__icon (maru|batu)[^>]*></span>\s*([^<]+)', doc) if k == "maru"]
    ll = re.search(r"maps\?q=([\d.]+),([\d.]+)", doc)
    L = lines(doc)
    def sect(k):
        if k not in L: return []
        i = L.index(k); out = []
        for x in L[i + 1:]:
            if x in LABELS: break
            out.append(x)
        return out
    el = re.search(r"(\d+)m\s*〜\s*(\d+)m", " ".join(sect("標高")[:1]))
    lv = re.search(r"初級者向け\s*(\d+)[%％].*?中級者向け\s*(\d+)[%％].*?上級者向け\s*(\d+)", " ".join(sect("コース難易度")))
    num = lambda k: int(re.sub(r"\D", "", (sect(k) or ["0"])[0]) or 0) or None
    flag = lambda k: (sect(k) or [""])[0] == "○"
    return {"wn": wid, "top": int(el.group(1)) if el else None, "base": int(el.group(2)) if el else None,
        "courses": num("コース数"), "lifts": num("リフト数"),
        "lv": [int(lv.group(1)), int(lv.group(2)), int(lv.group(3))] if lv else None,
        "price": [x for x in sect("リフト料金") if not x.startswith("{{")][:16],
        "park": [x for x in sect("駐車場") if not x.startswith("{{")][:4],
        "period": (sect("営業期間") or [None])[0],
        "hours": [x for x in sect("営業時間") if re.match(r"(平日|休日|ナイター)", x)],
        "addr": " ".join(x for x in sect("住所") if x != "地図を見る"),
        "tel": re.sub(r"^TEL[:：]\s*", "", (sect("お問い合わせ") or [""])[0]),
        "hp": hp, "kids": flag("キッズパーク"), "sp": flag("スノーパーク"), "fac": fac,
        "ll": [float(ll.group(1)), float(ll.group(2))] if ll else None}

def main(force=False):
    if OUT.exists() and not force:
        try:
            old = json.loads(OUT.read_text("utf-8"))
            t = datetime.datetime.fromisoformat(old.get("updated_iso", "2000-01-01T00:00:00+09:00"))
            if datetime.datetime.now(datetime.timezone.utc) - t < datetime.timedelta(hours=20):
                if all(k in old.get("spots", {}) for k in WN):
                    print("info.json recente; nada a fazer"); return
            prev = old.get("spots", {})
        except Exception:
            prev = {}
    else:
        prev = {}
    spots = {}
    for key, wid in WN.items():
        try:
            spots[key] = parse(wid)
            if key in HP_FIX: spots[key]["hp"] = HP_FIX[key]
        except Exception as e:
            print("info falhou:", key, e)
            if key in prev: spots[key] = prev[key]
    now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9)))
    OUT.write_text(json.dumps({"updated": now.strftime("%Y-%m-%d %H:%M"), "updated_iso": now.isoformat(),
        "src": "Weathernews", "spots": spots}, ensure_ascii=False, indent=1) + "\n", "utf-8")
    print("info.json:", len(spots), "estações")

if __name__ == "__main__":
    main(force="--force" in sys.argv)
