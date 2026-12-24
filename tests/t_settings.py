import sys,importlib.util,datetime as dt,tempfile,os,json
from unittest.mock import MagicMock
for n in ("tkinter","tkinter.ttk","tkinter.messagebox","tkinter.filedialog","tkinter.simpledialog"): sys.modules[n]=MagicMock()
spec=importlib.util.spec_from_file_location("sa","engine.py"); m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
m.APP_DIR=tempfile.mkdtemp(); m.STATE_FILE=os.path.join(m.APP_DIR,"state.json")
cur={"d":"2027-01-20"}; m.today_s=lambda: cur["d"]
e=m.Engine(); e.s["al_start"]="2026-12-18"; e.s["first_open"]="2026-12-18"; e.s["settled"]="2027-01-19"; e.s["settings"]["diary"]=False
e.s["settings"]["words_asked"]=[w[0] for w in m.WORD_SLOTS]; e.s["setup"]=None; e.s["onboarded"]=True
v=e.settings_view(); print(json.dumps(v)[:300])
print(e.settings_apply({"mode":"vacation","al_start":"2027-13-01","tuition_days":[3,4,6],"times":{"learn":"17:00","guitar":"25:00","castle":"10:00"},"quiet_from":"21:00","quiet_to":"04:00",
  "checkin":{"awake":"04:00","eaten":"13:30"},"checkin_on":True,"exp_day":4,"movie_mp":"1200","wake":"Zeno!","gemini_key":"abc123","ask_words":True}))
print(e.s["mode"],e.s["tuition_days"],e.s["times"],m.QUIET_FROM,m.QUIET_TO,e.s["settings"].get("checkin_times"),e.s["settings"]["exp_day"],e.s["settings"]["movie_mp"],e.s["settings"]["gemini_key"],e.s["settings"]["words_asked"])
print(m.is_quiet("20:45"), m.is_quiet("21:10"), m.is_quiet("03:45"))
print(e.settings_apply({"mode":"normal"}), e.settings_apply({"mode":"normal"}))
# checkin at new time
e.s["settings"]["words_asked"]=[w[0] for w in m.WORD_SLOTS]
e.scan(now=dt.datetime(2027,1,20,3,35)); print("pending at 03:35:", e.s.get("checkin",{}).get("pending"))
e.scan(now=dt.datetime(2027,1,20,4,5)); print("pending at 04:05:", e.s["checkin"]["pending"])
e.settings_apply({"checkin_on":False}); e.s["checkin"]["pending"]=None; e.s["checkin"]["done"]={}; e.scan(now=dt.datetime(2027,1,20,13,40)); print("off:", e.s["checkin"]["pending"])
m.save_state(e.s); s2=m.load_state(); e2=m.Engine(s2); print("quiet reload", m.QUIET_FROM, "words", e2.s["settings"]["words_asked"])
