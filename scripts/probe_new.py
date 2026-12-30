import re, ensei_new as e
for u,k in [("https://www.lottehotel.com/arai-resort/ja","新雪"),("https://www.princehotels.co.jp/ski/shiga/winter/","積雪量"),("https://charmant-hiuchi.jp/","パウダー")]:
    try:
        h=e._get(u); t=e._txt(h)
        print(u,len(h),len(t)); 
        for m in list(re.finditer(k,t))[:3]: print("  T:",t[max(0,m.start()-200):m.start()+120])
        for m in list(re.finditer(k,h))[:2]: print("  H:",h[max(0,m.start()-300):m.start()+200].replace("\n"," "))
    except Exception as x: print(u,"ERR",x)
