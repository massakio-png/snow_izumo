"""Pistas e lifts abertos (sites oficiais) de Osorakan, Wakasa, Hachi Kita e Masumizu.

Cada função recebe o texto/JSON já baixado e devolve o dicionário "pistas" no mesmo
formato usado na página: {d, h, src, open, closed, lifts, note}. Devolve None se não achou nada.
Daisen não publica a situação das pistas em formato legível sem navegador.
"""
import re, json, datetime

JST = datetime.timezone(datetime.timedelta(hours=9))


def _now():
    return datetime.datetime.now(JST)


def _txt(html):
    html = re.sub(r"<script[\s\S]*?</script>|<style[\s\S]*?</style>", " ", html)
    t = re.sub(r"<[^>]+>", " ", html)
    t = t.replace("&nbsp;", " ").replace("&#8451;", "℃").replace("&frasl;", "/")
    return re.sub(r"\s+", " ", t)


# ---------- Osorakan (osorakan.co.jp/winter/course) ----------
OSO = {"ブナ坂第1": "Bunazaka 1", "ブナ坂第2": "Bunazaka 2", "林間": "Rinkan", "ヒエ畑第1": "Hiebata 1",
       "ポールパーク": "Pole Park", "ヒエ畑第2": "Hiebata 2", "二軒小屋": "Nikengoya", "古屋敷": "Furuyashiki",
       "立山尾根": "Tateyama One", "立山谷": "Tateyama Tani", "堀割": "Horiwari", "立山平": "Tateyama Taira",
       "牛小屋": "Ushigoya", "スノーパーク": "Snow Park", "エコロジー": "Ecology", "砥石郷": "Toishigō", "夏焼": "Natsuyake"}


def _oso_open(st):
    """True = funcionando, 'p' = parcial, False = parado."""
    if re.search(r"運休|準備中|待ち|中止|停止|クローズ|予定", st):
        return False
    if re.search(r"一部", st):
        return "p"
    return bool(re.search(r"運行中|運行|営業|滑走可|OPEN|オープン", st))


def osorakan(html):
    segs = re.split(r'<h6 class="lift-name">', html)[1:]
    if not segs:
        return None
    lifts, course, notes = {}, {}, set()
    for sg in segs:
        lift = re.sub(r"<[^>]+>.*", "", sg.split("</h6>")[0]).strip()
        m = re.search(r'operation-status">\s*<p[^>]*>\s*<span>(.*?)</span>\s*</p>\s*</td>\s*<td>(.*?)</td>', sg, re.S)
        if not m:
            continue
        st = (m.group(1) + " " + m.group(2)).strip()
        ok = _oso_open(st) if not re.search(r"運休|準備中|待ち|中止|停止", m.group(1)) else False   # "営業" + "運行中"
        # À noite o site mostra "準備中 / 8時以降準備出来次第OPEN" para os lifts que abrem na manhã seguinte:
        # contam como abertos (marcados "abre de manhã"); "運休 / 降雪待ち" continua fechado.
        if not ok and "準備中" in m.group(1) and re.search(r"準備.{0,4}出来次第|OPEN|運行予定", m.group(2)) and not re.search(r"待ち|中止", m.group(2)):
            ok = "m"
        mm = re.search(r"(\d+)/(\d+)\(.\)\s*(\d+)時より運行開始予定", m.group(2))
        if mm:
            notes.add(f"Lifts começam a funcionar em {mm.group(2)}/{mm.group(1)}, às {mm.group(3)}h")
        lifts[lift] = ok or lifts.get(lift, False)
        for n in re.findall(r'<p class="course-name">\s*□\s*(.*?)\s*</p>', sg):
            n = re.sub(r"(コース|ゲレンデ)$", "", n.strip())
            course[n] = ok or course.get(n, False)
    if not lifts:
        return None
    n = _now()
    return {"d": n.strftime("%Y-%m-%d"), "h": None, "src": "site oficial",
            "open": [OSO.get(k, k) + (" (parcial)" if v == "p" else " (abre de manhã)" if v == "m" else "") for k, v in course.items() if v],
            "closed": [OSO.get(k, k) for k, v in course.items() if not v],
            "lifts": [sum(1 for v in lifts.values() if v), len(lifts)],
            "note": sorted(notes)[0] if notes else None}


# ---------- Wakasa Hyōnosen (hyounosen-ski.jp/slope-condition) ----------
WAK = {"ロマンス": "Romance", "パノラマ": "Panorama", "チャレンジ": "Challenge", "いぬわし": "Inuwashi", "若桜観光": "Wakasa Kankō"}


def wakasa(html):
    t = _txt(html)
    ls = re.findall(r"第?[0-9１-９]*\s*(ロマンス|パノラマ|チャレンジ|いぬわし|若桜観光)リフト\s*([○◯△✕×])", t)
    if not ls:
        return None
    tm = re.search(r"(\d{1,2})\.(\d{1,2})\s*(AM|PM)\s*(\d{1,2}):(\d{2})\s*更新", t)
    n = _now()
    d, h = n.strftime("%Y-%m-%d"), None
    if tm:
        hh = int(tm.group(4)) % 12 + (12 if tm.group(3) == "PM" else 0)
        d, h = f"{n.year}-{int(tm.group(1)):02d}-{int(tm.group(2)):02d}", f"{hh}:{tm.group(5)}"
    on = lambda m: m in "○◯△"
    cm = re.search(r"積雪[^0-9]{0,12}(\d+)\s*cm", t)
    nw = re.search(r"積雪（＋降雪）\s*\d+\s*cm\s*[⁄/／]\s*(\d+)\s*cm", t)   # "積雪（＋降雪） 50cm ⁄ 30cm"
    return {"d": d, "h": h, "src": "site oficial", "liftsOnly": True, "cm": int(cm.group(1)) if cm else None,
            "nw": int(nw.group(1)) if nw else None,
            "open": [WAK[n_] + (" (parcial)" if m == "△" else "") for n_, m in ls if on(m)],
            "closed": [WAK[n_] for n_, m in ls if not on(m)],
            "lifts": [sum(1 for _, m in ls if on(m)), len(ls)],
            "note": None}


# ---------- Hachi Kita (hachi-hachikita.co.jp/sys/ajaxconnections/index/) ----------
HKN = {"パノラマゲレンデ": "Panorama", "中央ゲレンデ": "Chūō", "ファミリーゲレンデ": "Family", "野間ゲレンデ": "Noma",
       "スカイロード（上部）": "Sky Road (alto)", "スカイロード（下部）": "Sky Road (baixo)", "樹氷コース": "Juhyō",
       "北壁": "Hokuheki", "アルペンコース": "Alpen", "チャレンジコース": "Challenge", "チャレンジ迂回コース": "Challenge (desvio)",
       "アルペン林間コース": "Alpen Rinkan", "山麓林間コース": "Sanroku Rinkan", "ネイチャーゾーン": "Nature Zone",
       "ミニスノーパーク": "Mini Snow Park", "クッションキッカー　トンデミー": "Kicker Tondemii", "タイムチャレンジ": "Time Challenge",
       "パノラマこぶコース": "Panorama (bumps)", "上級者向けトレーニングこぶコース": "Bumps (avançado)", "ハチ北キッズパーク": "Kids Park",
       "ハチキッズパーク": "Kids Park", "ハチスノーランド": "Snow Land", "林間コース": "Rinkan", "ジャイアントコース": "Giant",
       "中央ゲレンデクワッドコース": "Chūō Quad", "中央ゲレンデトリプルコース": "Chūō Triple", "中央ゲレンデペアコース": "Chūō Pair",
       "ハイランドビューコース": "Highland View", "スーパースターコース": "Super Star", "千石平コース": "Sengokudaira",
       "ハチハイランドコース": "Hachi Highland", "ハチ林間コース": "Hachi Rinkan", "ダウンヒルコース": "Downhill",
       "大久保ゲレンデ": "Ōkubo", "THE PARKS": "The Parks", "ミニデュアルスラローム": "Mini Dual Slalom", "スノーランド": "Snow Land"}


def hachi(raw):
    return hachikita(raw, 1)


def hachikita(raw, idx=2):
    j = json.loads(raw)
    c = j["Conditions"]
    c = c[str(idx)] if isinstance(c, dict) and str(idx) in c else (c[idx] if isinstance(c, list) else None)
    if not c:
        return None
    c = c["Condition"]
    day = c.get("today")
    if not day or day < _now().strftime("%Y-%m-%d"):
        return None  # relatório antigo (fora da temporada)
    cs, ls = [], []
    for i in range(1, 31):
        n, v = c.get(f"couse_name{i}"), str(c.get(f"couse_condition{i}") or "0")
        if not n:
            continue
        # 3 = aberto, 2 = parcial, 1 = fechado, 0 = sem operação hoje (também fechado)
        (ls if "リフト" in n else cs).append((n, v))
    if not cs and not ls:
        return None
    return {"d": day, "h": None, "src": "site oficial",
            "open": [HKN.get(n, n) + (" (parcial)" if v == "2" else "") for n, v in cs if v in ("2", "3")],
            "closed": [HKN.get(n, n) for n, v in cs if v in ("0", "1")],
            "lifts": [sum(1 for _, v in ls if v in ("2", "3")), len(ls)] if ls else None}


# ---------- Masumizu (masumizu.net/ski/api/today.php) ----------
MSZ = {"lift": "Lift 2", "beginner": "Main", "kids": "Área de neve (kids)", "rinkan": "Rinkan", "item": "Itens (park)"}


def masumizu(raw):
    j = json.loads(raw)
    t = j.get("today") or {}
    up = t.get("updated")
    if not up or up[:10] != _now().strftime("%Y-%m-%d"):
        return None  # só vale o relatório de hoje
    a = t.get("areas") or {}
    items = [(k, a.get(k)) for k in ("beginner", "rinkan", "kids", "item")]
    raw = t.get("note") or ""
    parts = []
    m1 = re.search(r"キッズ\S*\s*(\d{1,2}:\d{2})", raw)
    m2 = re.search(r"第?2?リフト\s*(\d{1,2}:\d{2})", raw)
    if m1: parts.append(f"área infantil a partir das {m1.group(1)}")
    if m2: parts.append(f"lift a partir das {m2.group(1)}")
    note = ("Hoje: " + " · ".join(parts)) if parts else None
    return {"d": up[:10], "h": up[11:16], "src": "site oficial", "cm": t.get("snow"),
            "open": [MSZ[k] + (" (parcial)" if v == "d" else "") for k, v in items if v in ("o", "d")],
            "closed": [MSZ[k] for k, v in items if v == "x"],
            "lifts": [1 if a.get("lift") in ("o", "d") else 0, 1],
            "note": note, "openSt": t.get("open")}


def osorakan_snow(html):
    """Neve acumulada da página /winter/ de Osorakan: (cm, 'YYYY-MM-DD') ou None."""
    t = _txt(html)
    m = re.search(r"(\d{4})年(\d{1,2})月(\d{1,2})日\s*[AP]M\s*\d{1,2}:\d{2}\s*現在.*?積\s*雪\s*(\d+)\s*(?:㎝|cm)", t)
    if not m:
        return None
    return int(m.group(4)), f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"


def hachi_snow(raw):
    """Neve acumulada oficial de ハチ (course 1) e ハチ北 (course 2), só se for de hoje."""
    j = json.loads(raw); out = {}
    today = _now().strftime("%Y.%m.%d")
    for a in j.get("Account") or []:
        try:
            if a.get("date") == today and a.get("snow_cover") not in (None, ""):
                out[{"1": "hachi", "2": "hachikita"}.get(str(a.get("course")))] = int(float(a["snow_cover"]))
        except Exception:
            pass
    out.pop(None, None)
    return out


def hachi_new(raw):
    """Neve nova oficial (new_snow) de ハチ e ハチ北, só se for de hoje: {chave: cm}."""
    j = json.loads(raw); out = {}
    today = _now().strftime("%Y.%m.%d")
    for a in j.get("Account") or []:
        try:
            if a.get("date") == today and a.get("new_snow") not in (None, ""):
                out[{"1": "hachi", "2": "hachikita"}.get(str(a.get("course")))] = int(round(float(a["new_snow"])))
        except Exception:
            pass
    out.pop(None, None)
    return out


# ---------- Mizuho (mizuhohighland.com/weather?id=1739, painel "スキー場情報") ----------
MZC = {"ビーチ": "Beach", "スカイライン": "Skyline", "ナスター": "Naster", "チェスナット": "Chestnut", "ラビット": "Rabbit"}


def _cells(row):
    return [re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", c).replace("&nbsp;", " ").replace("&minus;", "-")).strip()
            for c in re.findall(r"<t[dh][^>]*>([\s\S]*?)</t[dh]>", row)]


def mizuho(html):
    i = html.find('class="weather-include"')
    if i < 0:
        return None
    blk = html[i:html.find('class="sp-weather-include', i) if 'sp-weather-include' in html[i:] else None]
    rows = [_cells(r) for r in re.findall(r"<tr[^>]*>([\s\S]*?)</tr>", blk)]
    cm = None
    for c in rows:
        if c and c[0] == "積雪":
            vals = [int(x) for x in c if re.fullmatch(r"\d{1,3}", x)]
            if vals:
                cm = max(vals)
    opn, cls, wait, lu, lt = [], [], [], 0, 0
    k = next((n for n, c in enumerate(rows) if "リフト情報" in c), None)
    if k is None:
        return None
    for c in rows[k + 1:]:
        if len(c) != 4:
            continue
        if c[0] and c[0] not in ("リフト情報",) and ("リフト" in c[0] or "クワッド" in c[0] or "ゴンドラ" in c[0]):
            lt += 1
            if re.search(r"\d{1,2}:\d{2}", c[1]):
                lu += 1
        name, st = c[2], c[3]
        if name and name != "コース状況" and st:
            n = MZC.get(name, name)
            if re.search(r"オープン|OPEN$|^OPEN|滑走可", st) and "安全確認" not in st:
                opn.append(n)
            elif "安全確認" in st:
                cls.append(n); wait.append(n)
            else:
                cls.append(n)
    if not opn and not cls:
        return None
    note = (" · ".join(wait) + ": abre depois da checagem de segurança") if wait else None
    return {"d": _now().strftime("%Y-%m-%d"), "h": None, "src": "site oficial", "open": opn, "closed": cls,
            "lifts": [lu, lt] if lt else None, "note": note, "cm": cm}

