import re,requests,json
import game_api as G
g=lambda p:requests.get(G.BASE_URL+p,headers=G.HEADERS,timeout=30)
print("PV robots",json.dumps(g("/robots.txt").text))
t=re.sub(r"<(script|style).*?</\1>","",g("/yesterday-top-1000").text,flags=re.S); print("PV page",json.dumps(re.sub(r"\s+"," ",re.sub(r"<[^>]+>"," ",t))[:900],ensure_ascii=False))
js=g("/static/semantle.js").text
print("PV js",len(js),json.dumps([js[max(0,m.start()-150):m.end()+150] for m in re.finditer(r"yesterday|top-1000|/api/",js)][:8],ensure_ascii=False))
