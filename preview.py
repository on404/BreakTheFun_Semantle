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
for w in ("מוכן","נסיגה","לנוע","נטישה","לכתוב","הליכה","מאבק","כתיבה","להתחיל","נגינה"):
    b=H.base_form(w,s); print("RAW",w,b, round(H.related(" ".join(b.get("defs",[])),w,j(w)),2))
