"""Atualiza snow.json com a neve acumulada (cm) de cada estação.

Fontes:
- Weathernews (spotobs/{id}.json, medição do dia; skiobslist.json como reserva) para 10 estações (inclui Osa, usada na página yoho).
- Site oficial da Utopia Saioto (bloco "ゲレンデNOW!").
"""
import json, re, urllib.request, datetime, pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "snow.json"
UA = {"User-Agent": "Mozilla/5.0 (snow_izumo bot; +https://github.com/massakio-png/snow_izumo)"}

WN = {  # id da página -> id do Weathernews
    "kotobiki": "36804", "daisen": "36904", "masumizu": "36907",
    "mizuho": "36801", "osorakan": "36706", "megahira": "36720", "wakasa": "36805",
    "hachikita": "36301", "hachi": "36310", "yawata": "36712",
    "osa": "36703",  # Geihoku Kōgen Osa (só na página 16日間予報 / yoho)
    # Hakuba (só na página hakuba/)
    "happo": "34810", "tsugaike": "34808", "goryu": "34811", "h47": "34859",
    "iwatake": "34809", "cortina": "34846", "norikura": "34841", "kashimayari": "34851",
    # Página chubu/ (北信州・妙高・奥美濃)
    "shiga": "34803", "nozawa": "34801", "romance": "34858", "togari": "34832", "madarao": "34805", "tangram": "35508",
    "arai": "35494", "charmant": "35486", "akakura": "35493",
    "meiho": "35206", "takasu": "35241", "dyna": "35203", "whitepia": "35220", "washigatake": "35205",
}

def get(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", "replace")

def fmt(ts):  # 20261214 -> 2026-12-14
    s = str(ts)
    return f"{s[:4]}-{s[4:6]}-{s[6:8]}"

def yawata_parse(t, spots, YN):
    t = t.replace("〇", "○").replace("✕", "×")
    cs = re.findall(r"([A-G])コース(?:（[^）]*）)?\s*([○△×])\s*(\d+)\s*cm", t)
    kd = re.search(r"キッズスノーランド\s*([○△×])\s*(\d+)\s*cm", t)
    ls = re.findall(r"第(\d)リフト\s*([○△×])", t)
    if not cs: return
    now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9)))
    allc = [(YN.get(n, n), m, int(c)) for n, m, c in cs] + ([("Kids Snowland", kd.group(1), int(kd.group(2)))] if kd else [])
    sp = spots.setdefault("yawata", {})
    sp["pistas"] = {"d": now.strftime("%Y-%m-%d"), "h": None, "src": "site oficial",
        "open": [n + (" (parcial)" if m == "△" else "") for n, m, c in allc if m in "○△"],
        "closed": [n for n, m, c in allc if m == "×"],
        "lifts": [sum(1 for _, v in ls if v in "○△"), len(ls)] if ls else None}
    oc = [c for n, m, c in allc if m in "○△" and c > 0]
    if oc and sp.get("cm") is None:
        sp.update({"cm": max(oc), "date": now.strftime("%Y-%m-%d"), "src": "site oficial"})

SN = {"ファミリー": "Family", "センター": "Center", "イエティ": "Yeti", "チャレンジ": "Challenge",
      "テクノ": "Techno", "メダリスト": "Medalist", "SAIOTO SNOW PARK": "Snow Park", "デビューパーク": "Debut Park"}

def saioto_pistas(html, sp):
    t = re.sub(r"<[^>]+>", " ", html).replace("〇", "◯").replace("○", "◯").replace("✕", "×")
    t = re.sub(r"[ \t\u3000\xa0]+", " ", t)
    cs = re.findall(r"(ファミリー|センター|イエティ|チャレンジ|テクノ|メダリスト)コース\s*([◯△×])", t)
    pk = re.findall(r"(SAIOTO SNOW PARK|デビューパーク)\s*([◯△×])", t)
    ls = re.findall(r"第(\d)リフト\s*(?:\d{1,2}[:：]\d{2}\s*[～~\-]\s*\d{1,2}[:：]\d{2}\s*)?([◯△×])", t)
    if not cs: return
    tm = re.search(r"(\d{4})[./年](\d{1,2})[./月](\d{1,2})日?(?:\s*\([^)]*\))?\s*(\d{1,2}:\d{2})?", t)
    allc = [(SN[n], m) for n, m in cs + pk]
    hoje = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).strftime("%Y-%m-%d")
    d_ = f"{tm.group(1)}-{int(tm.group(2)):02d}-{int(tm.group(3)):02d}" if tm else hoje   # sem data na página: é o de hoje
    if d_[5:] == hoje[5:] and d_[:4] != hoje[:4]: d_ = hoje   # o site às vezes esquece de trocar o ano em janeiro (2026.01.01)
    sp["pistas"] = {"d": d_, "h": tm.group(4) if tm else None,
        "src": "site oficial",
        "open": [n + (" (parcial)" if m == "△" else "") for n, m in allc if m in "◯△"],
        "closed": [n for n, m in allc if m == "×"],
        "lifts": [sum(1 for _, v in ls if v in "◯△"), len(ls)] if ls else None}

def main():
    old = {}
    if OUT.exists():
        try:
            old = json.loads(OUT.read_text("utf-8")).get("spots", {})
        except Exception:
            old = {}
    spots = {}

    try:
        data = json.loads(get("https://site.weathernews.jp/site/ski/json/skiobslist.json"))
        days = data["ts"]
        for key, wid in WN.items():
            vals = data["snow_depth"].get(wid, [])
            cm, date = None, None
            for v, d in zip(reversed(vals), reversed(days)):
                if isinstance(v, (int, float)) and v != 999:
                    cm, date = int(v), fmt(d)
                    break
            spots[key] = {"cm": cm, "date": date, "src": "Weathernews"}
    except Exception as e:
        print("Weathernews falhou:", e)
        for key in WN:
            spots[key] = old.get(key, {"cm": None, "date": None, "src": "Weathernews"})

    today = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).strftime("%Y-%m-%d")
    for key, wid in WN.items():
        try:
            f = json.loads(get(f"https://site.weathernews.jp/site/ski/json/fcst_v1/fcst{wid}.json"))
            fc = []
            for d in f.get("mrf", []):
                day = d["ts"][:10]
                if day < today:
                    continue
                fc.append({"d": day, "wx": d.get("WX"), "max": d.get("MAXT"), "min": d.get("MINT"),
                           "pop": d.get("POP"), "g": d.get("grade")})
            spots.setdefault(key, {})["fc"] = fc[:10]
        except Exception as e:
            print("Previsão falhou:", key, e)
            spots.setdefault(key, {})["fc"] = old.get(key, {}).get("fc", [])

    # Situação da temporada (オープン前, 全面滑走可, 一部滑走可...) e datas de abertura/fim
    def iso(txt):
        m = re.match(r"(\d{4})年(\d{1,2})月(\d{1,2})日", txt or "")
        return f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}" if m else None
    for key, wid in WN.items():
        try:
            o = json.loads(get(f"https://site.weathernews.jp/site/ski/json/spotobs/{wid}.json"))
            dep = o.get("depth")
            if isinstance(dep, (int, float)) and dep not in (999, -999) and dep >= 0 and o.get("rank_text") != "オープン前":
                spots.setdefault(key, {}).update({"cm": int(dep), "date": today, "src": "Weathernews"})
            spots.setdefault(key, {})["season"] = {
                "st": o.get("rank_text"), "open": iso(o.get("open_str")), "openTxt": o.get("open_str"),
                "close": iso(o.get("close_str")), "closeTxt": o.get("close_str")}
        except Exception as e:
            print("Situação falhou:", key, e)
            if old.get(key, {}).get("season"):
                spots.setdefault(key, {})["season"] = old[key]["season"]
    # Daisen: abertura prevista para 28/12/2026 se nevar (TSK さんいん中央テレビ, 24/12). Vale enquanto ainda "オープン前".
    # Datas de abertura anunciadas nos sites oficiais (valem só enquanto a estação ainda está "オープン前")
    for key, ymd in [("daisen", "2026-12-28"), ("hachikita", "2026-12-28"), ("hachi", "2026-12-28"), ("mizuho", "2026-12-27"),
                     ("masumizu", "2026-12-27"), ("wakasa", "2026-12-27"), ("osorakan", "2026-12-27"),
                     ("takasu", "2026-12-29")]:
        se_ = spots.get(key, {}).get("season")
        if se_ and se_.get("st") == "オープン前" and today <= ymd:
            se_.update({"open": ymd, "openTxt": f"{ymd[:4]}年{int(ymd[5:7])}月{int(ymd[8:])}日"})
    # Aberturas confirmadas nos sites oficiais (o Weathernews às vezes demora a atualizar)
    for key, ymd in [("mizuho", "2026-12-27"), ("osorakan", "2026-12-27"), ("romance", "2026-12-27"),
                     ("togari", "2026-12-27"), ("meiho", "2026-12-27")]:
        se_ = spots.setdefault(key, {}).setdefault("season", {})
        if today >= ymd and se_.get("st") in (None, "オープン前", "滑走不可"):
            se_.update({"st": "一部滑走可", "open": ymd, "openTxt": f"{ymd[:4]}年{int(ymd[5:7])}月{int(ymd[8:])}日"})

    try:
        html = get("https://www.saioto.co.jp/")
        m = re.search(r"<dt>積雪</dt>\s*<dd>\s*(\d+)\s*cm", html)
        t = re.search(r'<time datetime="(\d{4})\.(\d{1,2})\.(\d{1,2})', html)
        date = f"{t.group(1)}-{int(t.group(2)):02d}-{int(t.group(3)):02d}" if t else None
        spots["saioto"] = {"cm": int(m.group(1)) if m else None, "date": date if m else None, "src": "site oficial"}
        # situação de abertura (bloco "ゲレンデNOW!": 滑走不可 / 一部滑走可 / 全面滑走可 ...)
        st = re.search(r"(全面滑走可|一部滑走可|滑走不可|営業終了|オープン前|滑走可)", re.sub(r"<[^>]+>", " ", html))
        if st:
            spots["saioto"]["season"] = {"st": st.group(1), "open": None, "openTxt": None, "close": None, "closeTxt": None}
        # Abertura anunciada no site oficial para 25/12/2026 (informada pelo usuário em 24/12). Antes disso, "ainda fechada".
        if st and st.group(1) == "滑走不可" and today < "2026-12-25":
            spots["saioto"]["season"] = {"st": "オープン前", "open": "2026-12-25", "openTxt": "2026年12月25日", "close": None, "closeTxt": None}
        # pistas e lifts (página 最新ゲレンデ情報)
        try:
            saioto_pistas(get("https://www.saioto.co.jp/information/"), spots["saioto"])
        except Exception as e:
            print("Saioto pistas falhou:", e)
    except Exception as e:
        print("Saioto falhou:", e)
        spots["saioto"] = old.get("saioto", {"cm": None, "date": None, "src": "site oficial"})

    # Sites oficiais (quando o Weathernews não informa a neve, ex.: só neve artificial)
    def txt(html):
        html = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", html, flags=re.S)
        return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))
    def official(key, url, pats, datepat):
        try:
            t = txt(get(url))
            vals = []
            for pat in pats:
                m = re.search(pat, t)
                if m: vals.append(int(m.group(1)))
            d = re.search(datepat, t)
            date = f"{d.group(1)}-{int(d.group(2)):02d}-{int(d.group(3)):02d}" if d else \
                datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).strftime("%Y-%m-%d")
            if vals and max(vals) > 0:
                sp = spots.setdefault(key, {})
                if sp.get("cm") is None:
                    sp.update({"cm": max(vals), "date": date, "src": "site oficial"})
            print("Oficial", key, vals, date)
        except Exception as e:
            print("Oficial falhou:", key, e)
    official("kotobiki", "https://ski.kotobiki.co.jp/",
             [r"積雪量\s*(\d+)\s*cm"], r"今日\s*\(?\s*(\d{4})\.(\d{1,2})\.(\d{1,2})")
    official("megahira", "https://www.megahira.co.jp/ski/",
             [r"天然雪\s*\]?\s*(\d+)\s*cm", r"人工雪\s*\]?\s*(\d+)\s*cm"], r"(\d{4})\.(\d{1,2})\.(\d{1,2})\s+\d{1,2}:\d{2}\s*更新")

    # Pistas abertas do dia (relatório oficial)
    KN = {"チェリー":"Cherry","パイン":"Pine","エルム":"Elm","メイプル":"Maple","オーク":"Oak","ヒッコリー":"Hickory","林間":"Rinkan","ファミリー":"Family"}
    try:
        t = txt(get("https://ski.kotobiki.co.jp/condition/"))
        cs = re.findall(r"(\S+?)コース\s*([○△×])", t)
        ls = re.findall(r"第(\d)リフト\s*(運行|停止)", t)
        tm = re.search(r"(\d{4})年(\d{1,2})月(\d{1,2})日\s*(\d{1,2})時(\d{2})分現在", t)
        if cs and tm:
            spots.setdefault("kotobiki", {})["pistas"] = {
                "d": f"{tm.group(1)}-{int(tm.group(2)):02d}-{int(tm.group(3)):02d}", "h": f"{int(tm.group(4))}:{tm.group(5)}",
                "src": "site oficial",
                "open": [KN.get(n, n) + (" (parcial)" if m == "△" else "") for n, m in cs if m in "○△"],
                "closed": [KN.get(n, n) for n, m in cs if m == "×"],
                "lifts": [sum(1 for _, v in ls if v == "運行"), len(ls)] if ls else None}
        print("Pistas kotobiki:", spots.get("kotobiki", {}).get("pistas"))
    except Exception as e:
        print("Pistas kotobiki falhou:", e)
    MN = {"センターコース（トップ＆ボトム）":"Center (alto e baixo)","センターコース(トップ&ボトム)":"Center (alto e baixo)","センターコースボトムゲレンデ":"Center (parte baixa)","センターコーストップゲレンデ":"Center (parte alta)","センターコーストップ":"Center (parte alta)",
          "ファミリーゲレンデ":"Family","そりゲレンデ":"Pista de trenó","700林間コース":"700 Rinkan","チャレンジリフト":"Challenge","ファミリーリフト":"Family"}
    try:
        t = txt(get("https://www.megahira.co.jp/ski/"))
        tm = re.search(r"(\d{4})\.(\d{2})\.(\d{2})\s+(\d{1,2}):(\d{2})\s*更新", t)
        mo = re.search(r"滑走可能コース\s*(.*?)\s*(?:コース幅|※|チャレンジリフト|ファミリーリフト|WEATHER)", t)
        mc = re.search(r"※\s*(.*?)はクローズ", t)
        wd = re.search(r"コース幅は?\s*([\d～~\-ｍm]+)", t)
        if mo and tm:
            op = [MN.get(x, x) for x in mo.group(1).split() if x]
            cl, other = [], False
            if mc:
                for x in re.split(r"[、,，]", mc.group(1)):
                    x = x.strip()
                    if not x or len(x) > 20 or "。" in x: continue  # ignora frases (não são nomes de pista)
                    if x.startswith("他"): other = True
                    else: cl.append(MN.get(x, x))
            note = []
            if other: note.append("Demais pistas fechadas")
            if wd: note.append("largura de " + wd.group(1).replace("～", " a ").replace("ｍ", " m"))
            spots.setdefault("megahira", {})["pistas"] = {
                "d": f"{tm.group(1)}-{tm.group(2)}-{tm.group(3)}", "h": f"{int(tm.group(4))}:{tm.group(5)}",
                "src": "site oficial", "open": op, "closed": cl, "noTot": True, "note": " · ".join(note) or None}
        print("Pistas megahira:", spots.get("megahira", {}).get("pistas"))
    except Exception as e:
        print("Pistas megahira falhou:", e)

    YN = {"A":"A","B":"B","C":"C","D":"D","E":"E (Ipponmatsu)","F":"F","G":"G (neve artificial)"}
    try:
        t = txt(get("https://yawata191.com/"))
        yawata_parse(t, spots, YN)
        print("Pistas yawata:", spots.get("yawata", {}).get("pistas"), spots.get("yawata", {}).get("cm"))
    except Exception as e:
        print("Pistas yawata falhou:", e)

    # Pistas/lifts de Osorakan, Wakasa, Hachi Kita e Masumizu (sites oficiais)
    import pistas_extra as PX
    for key, url, fn in [("osorakan", "https://osorakan.co.jp/winter/course", PX.osorakan),
                         ("wakasa", "https://hyounosen-ski.jp/slope-condition", PX.wakasa),
                         ("hachikita", "https://www.hachi-hachikita.co.jp/sys/ajaxconnections/index/", PX.hachikita),
                         ("hachi", "https://www.hachi-hachikita.co.jp/sys/ajaxconnections/index/", PX.hachi),
                         ("masumizu", "https://www.masumizu.net/ski/api/today.php", PX.masumizu),
                         ("mizuho", "https://www.mizuhohighland.com/weather?id=1739", PX.mizuho)]:
        try:
            p = fn(get(url))
            if p:
                sp_ = spots.setdefault(key, {})
                cm_ = p.pop("cm", None); nw_ = p.pop("nw", None)
                if nw_ is not None and p.get("d") == today:   # neve nova oficial (24 h até a hora do aviso)
                    sp_["new"] = {"cm": nw_, "d": p["d"], "h": p.get("h")}
                    sp_.setdefault("newh", {})[p["d"]] = {"cm": nw_, "h": p.get("h")}   # histórico (calibração do modelo drift)
                if cm_ is not None and p.get("d") == today:   # neve medida no site oficial (hoje)
                    sp_.update({"cm": cm_, "date": p["d"], "src": "site oficial"})
                    sp_.setdefault("hist", {})[p["d"]] = cm_
                se_ = sp_.get("season") or {}
                if p.get("d") == today and p.get("lifts") and p["lifts"][0] > 0 and se_.get("st") in (None, "オープン前", "滑走不可"):
                    se_["st"] = "全面滑走可" if p["lifts"][0] == p["lifts"][1] else "一部滑走可"
                    sp_["season"] = se_
                sp_["pistas"] = p
            print("Pistas", key + ":", p)
        except Exception as e:
            print("Pistas", key, "falhou:", e)

    try:
        r_ = PX.osorakan_snow(get("https://osorakan.co.jp/winter/"))
        print("Neve Osorakan (site):", r_)
        if r_ and r_[1] >= (datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))) - datetime.timedelta(days=1)).strftime("%Y-%m-%d"):
            spots.setdefault("osorakan", {}).update({"cm": r_[0], "date": r_[1], "src": "site oficial"})
            spots["osorakan"].setdefault("hist", {})[r_[1]] = r_[0]
    except Exception as e:
        print("Neve Osorakan falhou:", e)
    try:
        hs = PX.hachi_snow(get("https://www.hachi-hachikita.co.jp/sys/ajaxconnections/index/"))
        for key_, cm_ in hs.items():
            spots.setdefault(key_, {}).update({"cm": cm_, "date": today, "src": "site oficial"})
            spots[key_].setdefault("hist", {})[today] = cm_
        print("Neve ハチ/ハチ北:", hs)
        for key_, nw_ in PX.hachi_new(get("https://www.hachi-hachikita.co.jp/sys/ajaxconnections/index/")).items():
            spots.setdefault(key_, {})["new"] = {"cm": nw_, "d": today, "h": None}
            spots[key_].setdefault("newh", {})[today] = {"cm": nw_, "h": None}
            print("Neve nova", key_, nw_)
    except Exception as e:
        print("Neve ハチ falhou:", e)

    # Neve nova publicada nos sites oficiais de Ensei (só para conferir a previsão)
    try:
        import ensei_new
        for key_, r_ in ensei_new.fetch_all().items():
            sp_ = spots.setdefault(key_, {})
            sp_["new"] = {"cm": r_["cm"], "d": r_["d"], "h": r_.get("h"), "win": r_.get("win")}
            sp_.setdefault("newh", {})[r_["d"]] = {"cm": r_["cm"], "h": r_.get("h"), "win": r_.get("win")}
    except Exception as e:
        print("Neve nova Ensei falhou:", e)
    # Estações que só publicam a altura: guarda a 1ª leitura do dia; neve nova = aumento de ontem para hoje
    try:
        import ensei_new
        hoje_ = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).date(); ont_ = (hoje_ - datetime.timedelta(1)).isoformat(); hoje_ = hoje_.isoformat()
        for key_, r_ in ensei_new.fetch_depths().items():
            sp_ = spots.setdefault(key_, {})
            od = dict(old.get(key_, {}).get("odepth", {})); od.setdefault(hoje_, r_["cm"])
            sp_["odepth"] = {k: od[k] for k in sorted(od)[-8:]}
            # A altura oficial destas estações fica dias sem mudar (70, 130, 100 cm…), então a diferença NÃO serve como
            # neve nova: só guardamos a altura (odepth) e não criamos "new"/"newh" (teste de 31/12 a 2/1)
            if False and ont_ in od and not sp_.get("new", {}).get("d") == hoje_:
                cm_ = max(0, od[hoje_] - od[ont_]); w_ = "aumento da altura, ontem → hoje (aprox.)"
                sp_["new"] = {"cm": cm_, "d": hoje_, "h": None, "win": w_}
                sp_.setdefault("newh", {})[hoje_] = {"cm": cm_, "h": None, "win": w_}
    except Exception as e:
        print("Altura oficial Ensei falhou:", e)

    # Relatório posto à mão (manual_pistas.json): vale só no dia dele e só se o site ainda não publicou o desse dia
    try:
        man = json.loads((OUT.parent / "manual_pistas.json").read_text("utf-8"))
        hj = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).strftime("%Y-%m-%d")
        for key_, p_ in man.items():
            if key_.startswith("_") or p_.get("d") != hj: continue
            sp_ = spots.setdefault(key_, {})
            if (sp_.get("pistas") or {}).get("d") != hj:
                sp_["pistas"] = p_; print("Pistas à mão:", key_)
    except Exception as e:
        print("manual_pistas:", e)

    # Se o site de pistas falhar, mantém o último relatório
    for key, sp in spots.items():
        if "pistas" not in sp and old.get(key, {}).get("pistas"):
            sp["pistas"] = old[key]["pistas"]

    # Histórico diário da neve medida (últimos 7 dias)
    for key, sp in spots.items():
        h = dict(old.get(key, {}).get("hist", {}))
        if sp.get("cm") is not None and sp.get("date"):
            h[sp["date"]] = sp["cm"]
        sp["hist"] = {d: h[d] for d in sorted(h)[-7:]}
        nh = dict(old.get(key, {}).get("newh", {})); nh.update(sp.get("newh", {}))   # neve nova oficial: não perder o histórico
        if nh: sp["newh"] = {d: nh[d] for d in sorted(nh)[-10:]}
        if not sp.get("new") and old.get(key, {}).get("new"): sp["new"] = old[key]["new"]
        if not sp.get("odepth") and old.get(key, {}).get("odepth"): sp["odepth"] = old[key]["odepth"]   # altura oficial (Ensei)

    now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9)))
    out = {"updated": now.strftime("%Y-%m-%d %H:%M"), "spots": spots}
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", "utf-8")
    print(json.dumps(out, ensure_ascii=False))

if __name__ == "__main__":
    main()
    try:
        import update_info
        update_info.main()
    except Exception as e:
        print("update_info falhou:", e)
