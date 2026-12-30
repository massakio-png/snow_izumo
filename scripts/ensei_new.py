"""Neve nova publicada nos sites oficiais das estações de Ensei (para conferir a previsão).

Cada site mede numa janela um pouco diferente; guardamos a janela junto ('win').
  nozawa   : "昨日15時～8時 までの積雪量 N cm" (área mais alta da lista)
  madarao  : "降雪(24H) N cm" (estação de medição de Iiyama em Madarao)
  iwatake  : "降雪 N cm (山頂) M cm (山麓)" → topo
  happo    : "新雪 N cm" do primeiro ponto (Kurobishi, 1.680 m)
  tsugaike : calendário de altura da neve do site → aumento de ontem para hoje (oficial)
  arai     : "新雪 N ㎝" do site da Lotte Arai — o número só aparece depois que a página roda os scripts, então o robô
             ainda não consegue ler (fica a função para quando o site mudar)
  charmant : coluna "パウダー" (neve fofa) da tabela do site
Estações que só publicam a altura da neve (DEPTH): o robô guarda a 1ª leitura de cada dia e a neve nova
é o aumento de ontem para hoje (aproximado: a neve assenta, então tende a dar um pouco menos).
  romance (Kijimadaira, 積雪量), goryu (Alps-daira, topo), meiho, takasu (meio),
  dyna, washigatake
"""
import re, datetime, urllib.request

JST = datetime.timezone(datetime.timedelta(hours=9))


def _get(u):
    r = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0 (snow_izumo bot)"}), timeout=25)
    b = r.read(); cs = r.headers.get_content_charset() or "utf-8"
    return b.decode(cs, "replace")


def _txt(h):
    h = re.sub(r"<script.*?</script>|<style.*?</style>", " ", h, flags=re.S | re.I)
    t = re.sub(r"<[^>]+>", " ", h)
    t = t.replace("&nbsp;", " ").replace("&deg;", "°").replace("&#8451;", "℃")
    return re.sub(r"\s+", " ", t)


def _today():
    return datetime.datetime.now(JST).date()


def nozawa(t):
    m = re.search(r"(\d{1,2})/(\d{1,2}) (\d{1,2}:\d\d) 更新.{0,120}?昨日15時～8時 までの積雪量 (\d+) cm", t)
    if not m:
        return None
    return {"cm": int(m.group(4)), "md": (int(m.group(1)), int(m.group(2))), "h": m.group(3), "win": "15h–8h"}


def madarao(t):
    m = re.search(r"降雪 ?\(?24H\)? (\d+) cm", t)
    if not m:
        return None
    hh = re.search(r"(\d{1,2}:\d\d) ?確認", t)
    return {"cm": int(m.group(1)), "h": hh.group(1) if hh else None, "win": "24h"}


def iwatake(t):
    m = re.search(r"(\d{4})\.(\d\d)\.(\d\d) (\d\d:\d\d) 山頂 山麓.{0,80}?降雪 (\d+) cm (\d+) cm", t)
    if not m:
        return None
    return {"cm": int(m.group(5)), "md": (int(m.group(2)), int(m.group(3))), "h": m.group(4), "win": "desde a manhã anterior", "base": int(m.group(6))}


def happo(t):
    m = re.search(r"新雪 (\d+) cm Update at (\d{4})\.(\d\d)\.(\d\d) (\d\d:\d\d)", t)
    if not m:
        return None
    return {"cm": int(m.group(1)), "md": (int(m.group(3)), int(m.group(4))), "h": m.group(5), "win": "desde a manhã anterior"}


def tsugaike(t):
    cal = {int(d): int(c) for d, c in re.findall(r"\b(\d{1,2}) 積雪 (\d+) ?cm", t)}
    td = _today()
    y = td - datetime.timedelta(1)
    if td.day in cal and y.day in cal and td.day != 1:
        return {"cm": max(0, cal[td.day] - cal[y.day]), "md": (td.month, td.day), "h": None, "win": "altura de ontem → hoje", "depth": cal[td.day]}
    return None


def arai(t):
    m = re.search(r"(\d{4})-(\d\d)-(\d\d) (\d\d:\d\d).{0,300}?新雪\s*(\d+)\s*(?:㎝|cm)", t)
    if not m:
        return None
    return {"cm": int(m.group(5)), "md": (int(m.group(2)), int(m.group(3))), "h": m.group(4), "win": "neve nova do dia"}


def charmant(t):
    m = re.search(r"天気\s*気温\s*積雪\s*雪質\s*パウダー\s*\S+\s*-?[\d.]+\s*℃\s*(\d+)\s*cm\s*\S+\s*(\d+)\s*cm", t)
    if not m:
        return None
    d = re.search(r"(\d{4})/(\d\d)/(\d\d) (\d\d:\d\d) 更新", t)   # data da atualização da tabela
    return {"cm": int(m.group(2)), "md": (int(d.group(2)), int(d.group(3))) if d else None, "h": d.group(4) if d else None,
            "win": "neve fofa (powder) informada", "depth": int(m.group(1))}


# só altura da neve: (chave, endereço, expressão com o número)
DEPTH = [("romance", "https://kijimadaira-ski.com/", r"積雪量\s*(\d+)\s*cm"),
         ("goryu", "https://www.hakubagoryu.jp/mountain-report-and-forecast/", r"アルプス平.{0,60}?積雪量\s*(\d+)\s*cm"),
         ("meiho", "https://www.meihoski.co.jp/winter/", r"積雪\s*(\d+)\s*cm"),
         ("takasu", "https://www.takasu.gr.jp/", r"滑走可\s*中腹\s*(\d+)\s*cm"),
         ("dyna", "https://www.dynaland.co.jp/", r"滑走可\s*(\d+)\s*cm"),
         ("washigatake", "https://ski.washigatake.jp/", r"滑走可\s*(\d+)\s*cm")]


def fetch_depths():
    out = {}
    for key, url, rx in DEPTH:
        try:
            m = re.search(rx, _txt(_get(url)))
        except Exception as e:
            print("Altura", key, "falhou:", e); continue
        if m:
            out[key] = {"cm": int(m.group(1)), "src": url}; print("Altura", key, out[key])
        else:
            print("Altura", key, ": não achei")
    return out


SITES = [("nozawa", "https://nozawaski.com/winter/course/", nozawa),
         ("madarao", "https://www.madarao.jp/ski/conditions", madarao),
         ("iwatake", "https://iwatake-mountain-resort.com/winter", iwatake),
         ("happo", "https://www.happo-one.jp/", happo),
         ("tsugaike", "https://www.tsugaike.gr.jp/", tsugaike),
         ("charmant", "https://charmant-hiuchi.jp/", charmant)]


def fetch_all():
    out = {}; td = _today()
    for key, url, fn in SITES:
        try:
            r = fn(_txt(_get(url)))
        except Exception as e:
            print("Neve nova", key, "falhou:", e); continue
        if not r:
            print("Neve nova", key, ": não achei"); continue
        md = r.pop("md", None)
        if md and md != (td.month, td.day):
            print("Neve nova", key, ": é de outro dia", md); continue
        r["d"] = td.isoformat(); r["src"] = url
        out[key] = r
        print("Neve nova", key, r)
    return out


if __name__ == "__main__":
    print(fetch_all()); print(fetch_depths())
