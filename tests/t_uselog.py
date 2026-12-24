exec(open("tests/t_selftest.py").read().split("e=m.Engine()")[0])
import json
cur={"d":"2026-12-19"}; m.today_s=lambda: cur["d"]
e=m.Engine(); e.s["al_start"]="2026-12-18"; e.s["settings"]["words_asked"]=[w[0] for w in m.WORD_SLOTS]; e.s["setup"]=None; e.s["onboarded"]=True
e.uselog_window()
e.handle("status"); e.handle("blah blah zzz"); e.handle("set gemini key AIzaSyFAKEFAKE")
e.award(5,"x","test"); e.penalize(2,"test pen")
m.log_error("t")
cur["d"]="2026-12-25"; e.handle("status")   # outside window: not logged
L=[json.loads(l) for l in open(m.APP_DIR+"/uselog.jsonl")]
print([ (r["k"],r.get("text","")[:30]) for r in L])
assert not any("AIza" in json.dumps(r) for r in L)
assert all(r["d"]=="2026-12-19" for r in L)
e.uselog_report("2026-12-25"); print(open(m.APP_DIR+"/week1_report.txt").read())
