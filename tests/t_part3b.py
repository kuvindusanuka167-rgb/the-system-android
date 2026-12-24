import sys,importlib.util,datetime as dt,tempfile,os
from unittest.mock import MagicMock
for n in ("tkinter","tkinter.ttk","tkinter.messagebox","tkinter.filedialog","tkinter.simpledialog"): sys.modules[n]=MagicMock()
spec=importlib.util.spec_from_file_location("sa","engine.py"); m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
m.APP_DIR=tempfile.mkdtemp(); m.STATE_FILE=os.path.join(m.APP_DIR,"state.json")
cur={"d":"2026-12-21"}; m.today_s=lambda: cur["d"]
e=m.Engine(); e.s["al_start"]="2026-12-18"; e.s["first_open"]="2026-12-18"; e.s["settled"]="2026-12-20"; e.s["settings"]["diary"]=False
e.s["settings"]["words_asked"]=[w[0] for w in m.WORD_SLOTS]; e.s["setup"]=None; e.s["onboarded"]=True
e.s["xp"]=500; cur["d"]="2027-01-20"; e.s["mode"]="normal"; e.s["settings"]["light_until"]="2000-01-01"
print("light_on",e.light_on())
e.log_mistake("Physics","careless","wrote wrong sign in the vector equation")
x0=e.s["xp"]
e.log_mistake("Physics","careless","sign error again in a vector problem")  # same type
print("same type penalty:", x0-e.s["xp"])
x0=e.s["xp"]; e.log_mistake("Chemistry","fact","forgot the colour of copper sulfate"); print("different:", x0-e.s["xp"])
print(m.REWARDS.keys())
print([q["title"][:70] for q in e.quests_for("2027-01-22")[0] if q["id"]=="experiment"])
print(e.add_event("class","Physics tuition","2027-01-20","15:00","17:30",True)); print(e.add_event("class","bad","2027-01-20","17:00","16:00"))
print(e.add_event("competition","Robotics","2027-03-05"))
print("shift guitar 15:30 ->", e.busy_shift("2027-01-20","15:30",60), " learn 16:30 ->", e.busy_shift("2027-01-20","16:30",40), " 18:00 ->", e.busy_shift("2027-01-20","18:00",30), " next week same weekday", e.busy_shift("2027-01-27","15:30",60), " other day", e.busy_shift("2027-01-21","15:30",60))
e.scan(now=dt.datetime(2027,1,20,15,35)); print("offer after scan:", (e.s["offer"] or {}).get("title"))
print(e.remove_event(e.s["events"][0]["id"]), len(e.s["events"]))
# --- 3c
print("exp_day None ->", e.s["settings"].get("exp_day"))
e.s["settings"]["exp_day"]=None
e.scan(now=dt.datetime(2027,1,20,16,0)); print("asked:", e.s["expask"])
print(e.handle("Friday"))
print([q["id"] for q in e.quests_for("2027-01-22")[0] if q["id"]=="experiment"], [q["id"] for q in e.quests_for("2027-01-21")[0] if q["id"]=="experiment"])
e.s["mp_month"]={"2027-01":2000}; e.s["monthly"]={}; e.s["resolve_days"]=["2027-01-%02d"%i for i in range(1,25)]
e.s["al_start"]="2026-12-18"; xp0=e.s["xp"]
e.monthly_check("2027-02-01"); print([n["title"] for n in e.s["inbox"][:4]], "xp gain", e.s["xp"]-xp0)
