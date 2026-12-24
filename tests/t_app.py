import traceback, faulthandler; faulthandler.enable()
import os, sys, tempfile, shutil, json, time, datetime as dt, glob
tmp = tempfile.mkdtemp()
os.environ["ANDROID_PRIVATE"] = tmp
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["KIVY_NO_ARGS"] = "1"; os.environ["KIVY_NO_CONSOLELOG"] = "1"
import main as M
import engine as E, droid, runner, views
from kivy.clock import Clock
P=[0,0]
def ok(c,msg):
    P[0 if c else 1]+=1; print(("PASS " if c else "FAIL ")+msg)
def pump(n=5):
    for _ in range(n): Clock.tick()
E_pre = E.Engine(); E_pre.s["settings"]["words_asked"]=[w[0] for w in E.WORD_SLOTS]; E_pre.s["setup"]=None; E_pre.s["onboarded"]=True; E_pre.s["settings"]["diary"]=False; E_pre.s["al_start"]="2026-12-18"; E_pre.save()
try:
    app = M.SystemApp(); root = app.build()
    # data dir is under tmp
    ok(E.APP_DIR == os.path.join(tmp, "system_data"), "data folder is the private folder: %s" % E.APP_DIR)
    app.on_start(); pump()
    ok(app.eng is not None and app.sm.current == "Chat", "app starts on the chat screen")
    # every tab renders with real engine text
    for t in M.TABS[1:6]:
        app.show_tab(t); pump()
        ln = app.views[t].box.children
        ok(len(ln) > 1, "tab %s shows %d lines" % (t, len(ln)))
    app.show_tab("Settings"); pump(); ok(app.fields["quiet_from"].text == "20:30", "Settings shows quiet hours 20:30 to %s" % app.fields["quiet_to"].text)
    app.show_tab("Chat"); pump()
    # typed commands
    app.send_text("status"); pump()
    ok(any("Level" in t for m, t in app.msgs if not m), "typed 'status' answered")
    app.send_text("what next"); pump()
    app.send_text("show skills"); pump(); ok(app.sm.current == "Skills", "'show skills' opens the Skills tab")
    app.show_tab("Chat")
    app.send_text("zzzz qqqq xxxx"); pump()
    ok(any("did not understand" in t for m, t in app.msgs if not m), "unknown text gets a clear reply (no key)")
    # offer -> accept/refuse buttons
    with E.DATA_LOCK:
        app.eng.reload()
        app.eng.s["offer"] = {"id": "practice", "title": "Practice test", "mins": 1, "ts": time.time()}
        app.eng.save()
    app.refresh(); pump()
    ok(app.offer_box.height > 0 and app.offer_box.opacity == 1, "Accept/Refuse buttons show when a quest is offered")
    app.send_text("accept"); pump()
    ok(app.act_box.height > 0, "countdown bar shows while a quest is active")
    with E.DATA_LOCK:
        app.eng.reload(); app.eng.s["active"]["start"] -= 3600; app.eng.save()
    app.tick(); pump()
    ok(app.eng.s["active"] is None and app.act_box.height == 0, "timed-out quest ends, bar hides")
    # gate flow
    c = {"id":"app-c","subject":"Physics","number":1,"title":"Test course","lessons":[{"n":i,"title":"L%d"%i,"notes":"n"} for i in (1,2,3)],
         "gates":[{"id":"g%d"%k,"minutes":10,"questions":[{"lesson":1,"q":"Q%d.%d"%(k,i),"marks":50,"scheme":"S"} for i in (1,2)]} for k in (1,2,3)]}
    os.makedirs(E.APP_DIR+"/packs", exist_ok=True); json.dump({"pack":"course","courses":[c]}, open(E.APP_DIR+"/packs/c.json","w")); E.load_packs()
    with E.DATA_LOCK:
        app.eng.reload(); app.eng.s["keys"]=1
        app.eng.s.setdefault("course_state",{})["app-c"]={"lesson":2,"tries":0,"next":"","scores":[],"done":False,"gate":True,"key_used":False}
        app.eng.s["offer"]={"id":"gate_app-c","title":"Gate","mins":10,"ts":time.time()}; app.eng.save()
    app.send_text("accept"); pump()
    ok(app.gate_box.height > 0 and "Question 1" in app.gate_scroll.box.children[0].text, "gate shows the question")
    ok(app.mark_in.disabled, "marks box waits until you have answered")
    app.send_text("my answer"); pump()
    ok(not app.mark_in.disabled and "Marking scheme" in app.gate_scroll.box.children[0].text, "marking step shows scheme and the marks box")
    app.mark_in.text = "50"; app.send_mark(); pump()
    app.send_text("pause gate"); pump()
    ok(app.gate_box.height == 0, "pause gate hides the gate and frees commands")
    app.send_text("status"); pump()
    app.send_text("accept"); pump(); ok(app.gate_box.height > 0, "accept resumes the gate")
    # settings save
    app.show_tab("Settings"); pump()
    app.fields["mode"].text = "light"; app.fields["quiet_from"].text = "21:00"; app.save_settings()
    ok("Quiet hours 21:00" in app.set_msg.text and app.eng.s["mode"] == "light", "settings save: %s" % app.set_msg.text)
    app.fields["quiet_from"].text = "25:99"; app.save_settings(); ok("not changed" in app.set_msg.text, "bad quiet time refused")
    app.fields["quiet_from"].text = "20:30"; app.fields["mode"].text="normal"; app.save_settings()
    app.key_in.text = "AIzaFAKEKEY"; app.save_key()
    ok(app.eng.s["settings"]["gemini_key"] == "AIzaFAKEKEY" and not any("AIzaFAKEKEY" in open(f, errors="ignore").read() for f in glob.glob(E.APP_DIR+"/state.json*")), "key saved, not inside state.json")
    ok(os.path.exists(E.APP_DIR + "/secrets.json"), "secrets.json exists")
    # backup export / import
    app.do_export(); z = glob.glob(droid.export_dir() + "/*.zip"); ok(len(z) == 1, "export made a zip")
    import zipfile
    names = zipfile.ZipFile(z[0]).namelist(); ok("state.json" in names and not any("secret" in n for n in names) and "AIzaFAKEKEY" not in zipfile.ZipFile(z[0]).read("state.json").decode(), "zip has state, no key/secret file: %s" % names)
    xp0 = app.eng.s["xp"]
    with E.DATA_LOCK:
        app.eng.reload(); app.eng.s["xp"] = xp0 + 777; app.eng.save()
    app.apply_import(z[0]); pump()
    ok(app.eng.s["xp"] == xp0 and os.path.exists(E.STATE_FILE + ".before-import"), "import restores the backup and keeps the old file (xp %s -> %s)" % (xp0 + 777, app.eng.s["xp"]))
    ok(app.eng.s["settings"]["gemini_key"] == "AIzaFAKEKEY", "key survives an import (it is in secrets.json)")
    bad = os.path.join(tmp, "x.zip"); open(bad, "w").write("nope"); ok(not E.import_backup(bad)[0], "a bad zip is refused")
    # pack add
    pk = os.path.join(tmp, "newpack.json"); json.dump({"pack":"course","courses":[dict(c, id="app-c2", number=2)]}, open(pk, "w"))
    ok("Pack added" in E.add_pack_file(pk) and "app-c2" in E.COURSE_PACK, "a pack file can be added")
    # runner: quiet hours, notifications, catch-up
    posted = []
    fp = lambda title, nid, urgent=False, tab="Inbox": posted.append((title, urgent))
    eng = app.eng
    def add_notice(title, urgent=False, key=None):
        with E.DATA_LOCK:
            eng.reload(); eng.notify(title, "body", urgent=urgent, key=key); eng.save()
    add_notice("[SYSTEM] A", True)
    r = runner.tick(eng, now=dt.datetime(2026,12,21,22,0), post=fp, ui_is_open=False)
    ok(r == [] and posted == [], "quiet hours (22:00): no notification is sent, the message waits")
    r = runner.tick(eng, now=dt.datetime(2026,12,22,4,0), post=fp, ui_is_open=False)
    ok(any(t == "[SYSTEM] A" for t, u in posted), "after quiet hours (04:00): the waiting message is sent")
    posted.clear(); add_notice("[SYSTEM] B")
    runner.tick(eng, now=dt.datetime(2026,12,22,10,0), post=fp, ui_is_open=True)
    ok(posted == [], "while the screen is open the service stays quiet (the chat shows it)")
    for i in range(8): add_notice("[SYSTEM] M%d" % i, urgent=(i == 7))
    runner.tick(eng, now=dt.datetime(2026,12,22,10,1), post=fp, ui_is_open=False)
    ok(len(posted) == 5 and posted[0][1], "a flood sends at most 5 notifications, urgent first (%d)" % len(posted))
    # catch-up after 2 closed days
    E.LIGHT_UNTIL = "2020-01-01"
    d0 = dt.date.today()
    with E.DATA_LOCK:
        eng.reload(); eng.s["al_start"] = (d0 - dt.timedelta(days=10)).isoformat(); eng.s["first_open"] = (d0 - dt.timedelta(days=10)).isoformat()
        eng.s["settings"]["diary"] = False; eng.s["settled"] = (d0 - dt.timedelta(days=3)).isoformat(); eng.s["mode"]="normal"; eng.s["xp"]=300; eng.save()
    app.catch_up(); pump()
    ok(eng.s["settled"] == (d0 - dt.timedelta(days=1)).isoformat(), "reopening settles the missed days up to yesterday (settled=%s)" % eng.s["settled"])
    ok(eng.s["xp"] < 300, "missed days were counted (MP 300 -> %d)" % eng.s["xp"])
    # lock file / health / selftest from the app
    app.send_text("pause gate"); pump(); app.send_text("system health"); pump()
    st_before = open(E.STATE_FILE, "rb").read(); ad, td = E.APP_DIR, E.today_s
    summ, pth = E.run_selftest_inprocess()
    ok(E.APP_DIR == ad and E.today_s is td and not E.SELFTEST_BUSY.is_set(), "self test inside the app puts every setting back")
    ok(open(E.STATE_FILE, "rb").read() == st_before, "self test did not change the real state file")
    print("SELFTEST SUMMARY:", summ.replace("\n", " | ")[:400])
    ok("PASS" in summ and os.path.exists(pth), "self test report written")
    print("RESULT pass=%d fail=%d" % tuple(P)); sys.exit(1 if P[1] else 0)

except SystemExit: raise
except BaseException:
    traceback.print_exc(file=open('/tmp/app_tb.txt','w')); sys.exit(2)
