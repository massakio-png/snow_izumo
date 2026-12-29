import urllib.request,re
h=urllib.request.urlopen(urllib.request.Request("https://osorakan.co.jp/winter/course",headers={"User-Agent":"Mozilla/5.0"}),timeout=30).read().decode("utf-8","replace")
segs=re.split(r'<h6 class="lift-name">',h)
print("N",len(segs))
for sg in segs[1:4]:
    i=sg.find("operation-status"); print("SEG", re.sub(r"\s+"," ",sg[:80]), "||", re.sub(r"\s+"," ",sg[i-50:i+700]))
