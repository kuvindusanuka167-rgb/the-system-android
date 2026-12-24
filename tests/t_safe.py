import sys,importlib.util,tempfile,os,json,shutil,time,stat
from unittest.mock import MagicMock
for n in ("tkinter","tkinter.ttk","tkinter.messagebox","tkinter.filedialog","tkinter.simpledialog"): sys.modules[n]=MagicMock()
spec=importlib.util.spec_from_file_location("sa","engine.py"); m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
def fresh():
    m.APP_DIR=tempfile.mkdtemp(); m.STATE_FILE=os.path.join(m.APP_DIR,"state.json"); os.makedirs(m.APP_DIR+"/packs"); m._SECRETS_LAST[0]=None
    m.LOAD_NOTE[0]=""
    return m.APP_DIR
ok=lambda c,msg: (print(("PASS " if c else "FAIL ")+msg), c or sys.exit(1))
cur={"d":"2027-01-18"}; m.today_s=lambda: cur["d"]
# 1 restore from backup
d=fresh(); e=m.Engine(); e.s["xp"]=500; e.s["settings"]["words_asked"]=["x"]; e.save()
cur["d"]="2027-01-19"; e.s["xp"]=600; e.save()          # makes a backup of the 500 file
open(m.STATE_FILE,"w").write('{"xp": 12, "da')           # damaged by hand
e2=m.Engine()
ok(e2.s["xp"]==500,"damaged file restored from backup (xp=%s)"%e2.s["xp"])
ok(any("damaged" in n["body"] for n in e2.s["inbox"]),"urgent message about the restore")
ok(os.path.exists(m.STATE_FILE+".broken"),"damaged file kept as .broken")
# 1b no backup at all
d=fresh(); open(m.STATE_FILE,"w").write("garbage"); e3=m.Engine()
ok(e3.s["xp"]==0 and any("no backup" in n["body"] for n in e3.s["inbox"]),"no backup: blank start and a clear message")
# 2 blank saves never replace good backups
d=fresh(); e=m.Engine(); e.s["xp"]=300; e.s["days"]={"2027-01-10":{"q":{}}}; e.save()
for i in range(10):
    cur["d"]="2027-02-%02d"%(i+1)
    e.s["xp"]=0; e.s["days"]={}; e.s["mistakes"]=[]; e.save()
good=[f for f in os.listdir(d) if f.endswith(".bak") or f.endswith(".wkly")]
vals=[json.load(open(os.path.join(d,f)))["xp"] for f in good]
ok(300 in vals,"10 blank saves: a good backup (xp 300) survives; backups=%d"%len(good))
# weekly backups kept to 4
d=fresh(); e=m.Engine(); e.s["xp"]=5; e.s["days"]={"a":{}}; 
for i in range(40):
    cur["d"]=(m.dt.date(2027,3,1)+m.dt.timedelta(days=i)).isoformat(); e.save()
w=[f for f in os.listdir(d) if f.endswith(".wkly")]; b=[f for f in os.listdir(d) if f.endswith(".bak")]
ok(len(w)==4 and len(b)==7,"weekly=%d (4), daily=%d (7)"%(len(w),len(b)))
# 3 secrets apart
d=fresh(); e=m.Engine(); e.s["settings"]["gemini_key"]="AIza-SECRET"; e.s["settings"]["phone_pin"]="123456"; e.s["xp"]=9; e.save()
txt=open(m.STATE_FILE).read()
ok("AIza-SECRET" not in txt and "123456" not in txt,"state.json has no key or PIN")
ok(json.load(open(d+"/secrets.json"))["gemini_key"]=="AIza-SECRET","secrets.json holds the key")
ok(oct(os.stat(d+"/secrets.json").st_mode)[-3:]=="600","secrets.json private (600)")
e4=m.Engine(); ok(e4.s["settings"]["gemini_key"]=="AIza-SECRET" and e4.s["settings"]["phone_pin"]=="123456","keys come back after reload")
e4.s["settings"]["gemini_key"]=""; e4.save(); ok("gemini_key" not in json.load(open(d+"/secrets.json")),"forgetting a key removes it")
# 3b migration of an old state with keys + scrub of old backups
d=fresh(); base=m.default_state(); base["xp"]=77; base["settings"]["api_key"]="sk-OLD"; base["days"]={"x":{}}
json.dump(base,open(m.STATE_FILE,"w")); json.dump(base,open(m.STATE_FILE+".2027-01-01.bak","w"))
e5=m.Engine()
ok(json.load(open(d+"/secrets.json"))["api_key"]=="sk-OLD","old key moved to secrets.json")
ok("sk-OLD" not in open(m.STATE_FILE+".2027-01-01.bak").read(),"old backup scrubbed")
e5.save(); ok("sk-OLD" not in open(m.STATE_FILE).read(),"state.json clean after first save")
# 2b save failure -> log + urgent message after 3
d=fresh(); e=m.Engine(); orig=m.save_state
def boom(s): raise OSError("read-only")
m.save_state=boom
for i in range(3): e.save()
m.save_state=orig
ok(any("Saving is failing" in n["title"] for n in e.s["inbox"]),"3 failed saves -> urgent message")
ok("read-only" in open(d+"/crash.log").read(),"error written to crash.log")
# 15 gate pause
d=fresh()
def gate(i): return {"id":"g%d"%i,"minutes":60,"questions":[{"lesson":1,"q":"Q1","marks":40,"scheme":"S1"},{"lesson":2,"q":"Q2","marks":60,"scheme":"S2"}]}
course={"id":"phy1","subject":"Physics","number":1,"title":"Measurement","lessons":[{"n":1,"title":"Units","notes":"n"},{"n":2,"title":"Errors","notes":"n"}],"gates":[gate(1),gate(2),gate(3)]}
json.dump({"pack":"course","courses":[course]},open(d+"/packs/c.json","w"))
e=m.Engine(); e.s["settings"]["words_asked"]=[w[0] for w in m.WORD_SLOTS]; e.s["setup"]=None; e.s["onboarded"]=True; e.s["keys"]=1
e.s["offer"]={"id":"gate_phy1","title":"gate","mins":60,"ts":time.time()}; e.s["course_state"]={"phy1":{"lesson":2,"tries":0,"next":"","scores":[],"done":False,"gate":True}}
print(e.accept()[:60].replace("\n"," "))
r=e.handle("my answer"); ok("Marking scheme" in r,"answer then scheme")
r=e.handle("status"); ok("Marking scheme" not in r and "number" not in r,"'status' still works during a gate")
r=e.handle("what next"); ok("Say a number" not in r,"a real command in the mark phase is not eaten"); r=e.handle("blah blah"); ok("Say a number" in r,"gibberish in the mark phase gets the hint")
r=e.handle("pause gate"); ok("paused" in r,"pause gate")
r=e.handle("what next"); ok("Question" not in r and "Marking" not in r,"while paused commands work normally")
r=e.accept(); ok("Gate continues" in r,"accept resumes the paused gate")
r=e.handle("7"); ok("Saved 7" in r,"gate continues after resume")
# 17 pack with backslashes in valid JSON survives; duplicate id kept first
d=fresh(); c2=dict(course,id="pm1",subject="Pure Maths",lessons=[{"n":1,"title":"T","notes":"Use \\( x^2 \\) and \\[ y \\]"},{"n":2,"title":"U","notes":"n"}])
json.dump({"pack":"course","courses":[c2,dict(c2,title="Other")]},open(d+"/packs/m.json","w"))
rep=m.load_packs()
ok(m.COURSE_PACK["pm1"]["lessons"][0]["notes"]=="Use \\( x^2 \\) and \\[ y \\]","maths backslashes survive loading")
ok(m.COURSE_PACK["pm1"]["title"]!="Other" and any("same id" in x or "already uses" in x for x in rep),"duplicate id: first kept and warned")
# an invalid-escape file still loads through the cleaner
open(d+"/packs/z.json","w").write('{"skills":[{"name":"X","tiers":[' + ",".join(['{"task":"a\\:b","check":"c"}']*5) + ']}]}')
rep=m.load_packs(); ok("x" in m.SKILL_PACK,"an escaped Gemini-style file still loads")
# 19 deep merge
d=fresh(); s=m.default_state(); del s["research"]["verdict"]; del s["settings"]["orb"]; json.dump(s,open(m.STATE_FILE,"w"))
l=m.load_state(); ok("verdict" in l["research"] and "orb" in l["settings"],"deep merge fills nested missing keys")
print("ALL PASS")
