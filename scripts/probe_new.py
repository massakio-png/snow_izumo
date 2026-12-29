import urllib.request,json
raw=urllib.request.urlopen(urllib.request.Request("https://www.hachi-hachikita.co.jp/sys/ajaxconnections/index/",headers={"User-Agent":"Mozilla/5.0"}),timeout=30).read().decode("utf-8","replace")
j=json.loads(raw); print("TOP",list(j))
for k in j:
    v=j[k]; print("K",k,type(v).__name__, json.dumps(v,ensure_ascii=False)[:1800])
