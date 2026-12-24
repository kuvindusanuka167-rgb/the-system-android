import sys,importlib.util,datetime as dt,tempfile,os
from unittest.mock import MagicMock
for n in ("tkinter","tkinter.ttk","tkinter.messagebox","tkinter.filedialog","tkinter.simpledialog"): sys.modules[n]=MagicMock()
spec=importlib.util.spec_from_file_location("sa","engine.py"); m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
m.APP_DIR=tempfile.mkdtemp(); m.STATE_FILE=os.path.join(m.APP_DIR,"state.json")
cur={"d":"2026-12-21"}; m.today_s=lambda: cur["d"]
e=m.Engine(); e.s["al_start"]="2026-12-18"; e.s["first_open"]="2026-12-18"; e.s["settled"]="2026-12-20"; e.s["settings"]["diary"]=False
e.s["settings"]["words_asked"]=[w[0] for w in m.WORD_SLOTS]; e.s["setup"]=None; e.s["onboarded"]=True
e.scan(now=dt.datetime(2026,12,21,6,0))
qs=e.quests_for()[0]
print([ (q["id"],q["title"],q["xp"]) for q in qs if q["id"].startswith("sk")])
t=[q for q in qs if q["id"].startswith("sk")]
print("skill word:", e.handle("done skill")[:90] if hasattr(e,"handle") else "")
name=t[1]["title"].split(": ")[1].split(" (")[0]
print("by name:", e.handle("done "+name)[:100])
print("accept flow offer:", e.s["offer"])
print("skill up cmd:", e.handle("skill up deep work")[:60])
print("focus cmd:", e.handle("focus deep work")[:60])
print("skills text:", e.handle("skills")[:80])
# save/load roundtrip
m.save_state(e.s); s2=m.load_state(); print("roundtrip picks equal:", s2["skillq"]["picks"]==e.s["skillq"]["picks"])
# gate_cleared path
e.s["resolve_days"]=["2026-12-19","2026-12-20","2026-12-21","2026-12-22","2026-12-23"]; cur["d"]="2026-12-23"
print(e.gate_cleared()[:120])
print(e.skill_change("zzzz", +1), "|", e.skill_change("meditation", +1))
