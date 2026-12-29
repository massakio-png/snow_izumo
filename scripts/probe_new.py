import urllib.request,json
raw=urllib.request.urlopen(urllib.request.Request("https://www.hachi-hachikita.co.jp/sys/ajaxconnections/index/",headers={"User-Agent":"Mozilla/5.0"}),timeout=30).read().decode("utf-8","replace")
c=json.loads(raw)["Conditions"]["2"]["Condition"]
for i in range(1,31):
    n=c.get(f"couse_name{i}")
    if n: print("C",i,n,c.get(f"couse_condition{i}"))
