import sys,importlib.util,datetime as dt,tempfile,os,json
from unittest.mock import MagicMock
for n in ("tkinter","tkinter.ttk","tkinter.messagebox","tkinter.filedialog","tkinter.simpledialog"): sys.modules[n]=MagicMock()
spec=importlib.util.spec_from_file_location("sa","engine.py"); m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
m.APP_DIR=tempfile.mkdtemp(); m.STATE_FILE=os.path.join(m.APP_DIR,"state.json"); os.makedirs(m.APP_DIR+"/packs")
def gate(i): return {"id":"g%d"%i,"minutes":60,"questions":[{"lesson":1,"q":"Q1 L1 set%d"%i,"marks":40,"scheme":"S1"},{"lesson":2,"q":"Q2 L2 set%d"%i,"marks":60,"scheme":"S2"}]}
course={"id":"phy1","subject":"Physics","number":1,"title":"Measurement","lessons":[{"n":1,"title":"Units","notes":"n"},{"n":2,"title":"Errors","notes":"n"}],"gates":[gate(1),gate(2),gate(3)]}
bad=dict(course,id="bad",gates=[gate(1),gate(2)])
bad2=dict(course,id="bad2",gates=[gate(1),gate(2),dict(gate(3),questions=[{"lesson":1,"q":"x","marks":50,"scheme":"s"}])])
json.dump({"pack":"course","courses":[course,bad,bad2]},open(m.APP_DIR+"/packs/phy1.json","w"))
cur={"d":"2027-01-18"}; m.today_s=lambda: cur["d"]   # Monday
e=m.Engine(); print(m.PACK_REPORT)
e.s["al_start"]="2026-12-18"; e.s["first_open"]="2026-12-18"; e.s["settled"]="2027-01-17"; e.s["settings"]["diary"]=False; e.s["settings"]["light"]=False
e.s["settings"]["words_asked"]=[w[0] for w in m.WORD_SLOTS]; e.s["setup"]=None; e.s["onboarded"]=True; e.s["settings"]["checkin_on"]=False
print(e.courses_text())
def day(d):
    cur["d"]=d; subj=e.day_subject(d); return subj
# find physics days
d0=dt.date(2027,1,18); days=[(d0+dt.timedelta(days=i)).isoformat() for i in range(1,30)]
phys=[d for d in days if m.DAY_SUBJECT[dt.date.fromisoformat(d).weekday()]=="Physics"]
print("physics days", phys[:3], [q["title"][:50] for q in e.quests_for(phys[0])[0] if q["id"]=="learn"])
for d in phys[:2]:
    cur["d"]=d; print(d, e.lesson_done("")[-120:])
print(e.courses_text()[:3], "keys", e.s["keys"])
cur["d"]=days[days.index(phys[1])+1]
print([q["id"] for q in e.quests_for()[0] if q["id"].startswith("gate")])
e.s["offer"]={"id":"gate_phy1","title":"gate","mins":60}; r=e.accept(); print(r[:300]); print("keys",e.s["keys"])
print(e.handle("my answer")[:120])
print(e.handle("40")[:80]); print(e.handle("skip")[:80])   # q2 skipped
print("state:", e.cstate("phy1")["tries"], e.cstate("phy1")["next"], e.s["gate_run"])
# next day second gate
cur["d"]=m.add_days(cur["d"],1); print([q["id"] for q in e.quests_for()[0] if q["id"].startswith("gate")])
e.s["offer"]={"id":"gate_phy1","title":"gate","mins":60}; print(e.accept()[-110:])
e.handle("a"); e.handle("30"); e.handle("b"); print(e.handle("55")[:170])
cur["d"]=m.add_days(cur["d"],1); e.s["offer"]={"id":"gate_phy1","title":"gate","mins":60}; e.accept(); e.handle("a"); e.handle("5"); e.handle("b"); print(e.handle("5")[:200])
print(e.cstate("phy1")); print("relearn lesson", e.course_lesson("Physics")[1]["title"])
# finish again and pass
e.cstate("phy1").update({"lesson":2,"gate":True,"next":cur["d"],"key_used":False}); e.s["keys"]=1
cur["d"]=m.add_days(cur["d"],1); e.s["offer"]={"id":"gate_phy1","title":"gate","mins":60}; e.accept(); e.handle("a"); e.handle("40"); e.handle("b"); print(e.handle("58")[:300])
print(e.courses_text()[:3])
# memory
print(e.add_memory("F = ma")); print([x["txt"] for x in e.s["mistakes"] if x["sub"]=="Memory box"])
