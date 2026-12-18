import re, urllib.request
UA={"User-Agent":"Mozilla/5.0 (snow_izumo bot)"}
def get(u):
    with urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=30) as r: return r.read().decode("utf-8","replace")
def txt(h):
    h=re.sub(r"<(script|style)[^>]*>.*?</\1>"," ",h,flags=re.S)
    return re.sub(r"\s+"," ",re.sub(r"<[^>]+>"," ",h))
for u,keys in [("https://ski.kotobiki.co.jp/condition/",["リフト","コース","現在"]),("https://www.megahira.co.jp/ski/",["ゲレンデ","リフト","積雪","更新","コース"])]:
    h=get(u); t=txt(h)
    print("=====",u,len(t))
    i=t.find(keys[0]); print("TEXT:",t[max(0,i-300):i+2500])
    j=h.find("チェリー") if "kotobiki" in u else h.find("ボトム")
    print("HTML:",h[max(0,j-1500):j+1500])
