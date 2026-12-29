import urllib.request,re,sys,os
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import pistas_extra as P
h=urllib.request.urlopen(urllib.request.Request("https://daisen-mountain.jp/snow-conditions",headers={"User-Agent":"Mozilla/5.0"}),timeout=30).read().decode("utf-8","replace")
t=P._txt(h); print("LEN",len(h),len(t)); i=t.find("リフト"); print("TXT",t[i-300:i+900] if i>=0 else t[:800]); print("RES",P.daisen(h))
