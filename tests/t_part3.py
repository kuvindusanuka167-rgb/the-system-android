import sys,importlib.util,datetime as dt,tempfile,os
from unittest.mock import MagicMock
for n in ("tkinter","tkinter.ttk","tkinter.messagebox","tkinter.filedialog","tkinter.simpledialog"): sys.modules[n]=MagicMock()
spec=importlib.util.spec_from_file_location("sa","engine.py"); m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
m.APP_DIR=tempfile.mkdtemp(); m.STATE_FILE=os.path.join(m.APP_DIR,"state.json")
cur={"d":"2026-12-21"}; m.today_s=lambda: cur["d"]
e=m.Engine(); e.s["al_start"]="2026-12-18"; e.s["first_open"]="2026-12-18"; e.s["settled"]="2026-12-20"; e.s["settings"]["diary"]=False
e.s["settings"]["words_asked"]=[w[0] for w in m.WORD_SLOTS]; e.s["setup"]=None; e.s["onboarded"]=True
# quests list
print([q["id"] for q in e.quests_for()[0]])
# checkins
xp0=e.s["xp"]=500
for hm in ((3,30),(13,0),(20,0)):
    e.scan(now=dt.datetime(2026,12,21,*hm))
    print(hm,"pending",e.s["checkin"]["pending"], e.handle("no") if hm[0]==13 else e.handle("yes"))
print("xp change", e.s["xp"]-xp0)
e.handle("yes"); print("yes with nothing pending:", e.handle("yes")[:40])
# light mode no penalty vs normal
cur["d"]="2026-12-22"; 
# castle on last day
for d in ("2026-12-30","2026-12-31","2027-01-31","2027-02-28","2027-02-27"):
    print(d,"castle",e.castle_due(d))
# cap removed
e.s["days"]={}; g=e.award(150,"intellect","t"); print("award 150 ->",g)
# monthly lessons
for d in ("2027-01-02","2027-01-16"):
    print(d,[q["id"] for q in e.quests_for(d)[0] if q["id"] in("psych","ailesson")])
