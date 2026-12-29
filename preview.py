import re,requests,json
import game_api as G
r=requests.get(G.BASE_URL+"/yesterday-top-1000",headers=G.HEADERS,timeout=30)
print("PV status",r.status_code,len(r.text),r.headers.get("content-type"))
t=r.text; i=t.find("<table"); print("PV head",json.dumps(t[i:i+900] if i>=0 else t[:1500],ensure_ascii=False))
rows=re.findall(r"<tr[^>]*>(.*?)</tr>",t,re.S)
cells=[[re.sub(r"<[^>]+>","",c).strip() for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>",x,re.S)] for x in rows]
print("PV rows",len(cells)); [print("PV",json.dumps(c,ensure_ascii=False)) for c in cells]
r=requests.get(G.BASE_URL+"/robots.txt",headers=G.HEADERS,timeout=30); print("PV robots",r.status_code,json.dumps(r.text[:300]))
