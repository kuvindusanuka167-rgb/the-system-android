import sys,importlib.util,datetime as dt,tempfile,os
from unittest.mock import MagicMock
for n in ("tkinter","tkinter.ttk","tkinter.messagebox","tkinter.filedialog","tkinter.simpledialog"): sys.modules[n]=MagicMock()
spec=importlib.util.spec_from_file_location("sa","engine.py"); m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
m.APP_DIR=tempfile.mkdtemp(); m.STATE_FILE=os.path.join(m.APP_DIR,"state.json")
cur={"d":"2026-12-27"}; m.today_s=lambda: cur["d"]   # last Sunday of Dec 2026
e=m.Engine(); e.s["al_start"]="2026-12-18"; e.s["first_open"]="2026-12-18"; e.s["settled"]="2026-12-26"; e.s["settings"]["diary"]=False
e.s["settings"]["words_asked"]=[w[0] for w in m.WORD_SLOTS]; e.s["setup"]=None; e.s["onboarded"]=True
e.scan(now=dt.datetime(2026,12,27,16,0))
print([x["title"]+": "+x["body"][:70] for x in e.s["inbox"] if "Test" in x["title"]])
for a in ("22","confirm","6","skip","1","5 km 27 min","90","hello there","75"):
    print(repr(a),"->",e.handle(a)[:140])
print("ask left:",e.s["phys"]["ask"])
print("commands gone:",e.handle("training plan"), "|", e.handle("test push ups 25"))
print(e.phys_text()[:90])
# later path
cur["d"]="2027-01-31"; e.s["phys"]["last"]={}
e.scan(now=dt.datetime(2027,1,31,16,0)); print(e.handle("later")[:80], e.s["phys"]["ask"])
