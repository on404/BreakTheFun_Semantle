import json,requests,hints as H
import semantle_solver as S; S.load_site_model('.',requests.Session())
j=H.model_judge('.'); d=sorted(json.load(open("site/data/answers.json")),key=lambda e:e["date"]); s=requests.Session()
for e in d:
    w=e["word"]; new=H.clues_for(w,s,j(w)); old=e.get("clues") or []
    a=[(c["kind"],c["he"]) for c in old]; b=[(c["kind"],c["he"]) for c in new]
    print("PV", e["puzzle"], w, "same" if a==b else "CHANGED")
    if a!=b:
        for x in a: 
            if x not in b: print("PV    -",x)
        for x in b:
            if x not in a: print("PV    +",x)
        print("PV    src", {c["src"].rsplit("/",1)[1][:60] for c in new})
wt=H._wikt_page("נע",s); print("RAW",wt[:700].replace("\n","⏎"))
for t in ("הכין","הסיג","נסוג","הוכן"): print("RAW",t,sorted(H._derived(H._wikt_page(t,s))))
