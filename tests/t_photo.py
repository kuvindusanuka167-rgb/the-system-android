"""Photo check, smarter reviews, weekly report, lesson-order warning."""
import os, sys, tempfile, shutil, json
tmp = tempfile.mkdtemp(); os.environ["SYSTEM_APP_DIR"] = tmp; sys.path.insert(0, ".")
import engine as E
os.makedirs(tmp + "/packs"); [shutil.copy("packs/" + f, tmp + "/packs/") for f in os.listdir("packs")]; E.load_packs()
E.LIGHT_UNTIL = "2020-01-01"
e = E.Engine(); s = e.s
s["settings"]["words_asked"] = [w[0] for w in E.WORD_SLOTS]; s["setup"] = None; s["onboarded"] = True; s["settings"]["diary"] = False
s["al_start"] = "2026-12-18"; s["first_open"] = "2026-12-18"
P = [0, 0]
def ok(c, m): P[0 if c else 1] += 1; print(("PASS " if c else "FAIL ") + m)
cur = {"d": "2026-12-21"}; E.today_s = lambda: cur["d"]
# ---- reviews
e.log_mistake("Physics", "fact", "alpha beta gamma one"); cur["d"] = "2026-12-22"
m = s["mistakes"][0]; ok(len(e.due_reviews()) == 1, "review due after 1 day")
r = e.handle("review forgot"); ok("forgot" in r and m["step"] == 0 and not e.due_reviews(), "forgot: back a step, not due today")
cur["d"] = "2026-12-23"; ok(len(e.due_reviews()) == 1, "forgot: due again tomorrow")
x0 = s["xp"]; r = e.handle("review easy"); ok(m["step"] == 2 and s["xp"] > x0 and "due" not in m, "easy: skips one step, MP given")
cur["d"] = "2026-12-24"; ok(not e.due_reviews(), "after easy: not due on the next day (step 2 = 4 days)")
cur["d"] = "2026-12-27"; ok(len(e.due_reviews()) == 1, "due on day 4 after creation... ")
r = e.handle("reviews done"); ok(m["step"] == 3, "normal review still +1 step")
# ---- weekly report
cur["d"] = "2027-03-01"; ok("nothing to analyse" in e.handle("weekly report"), "empty week: honest")
cur["d"] = "2026-12-27"
for i in range(4): e.log_mistake("Physics", "careless", "unique%d words%d beta%d" % (i, i * 9, i * 5))
e.day()["q"]["practice"] = True
rep = e.handle("weekly report"); ok("WEEKLY REPORT" in rep and "Physics" in rep and "careless" in rep.lower() and "SYSTEM NOTES" in rep, "report uses real data")
# ---- order warning
e.handle("add lesson physics: one"); e.handle("add lesson physics: two")
r = e.lesson_done("2"); ok("earlier Physics lesson" in r and "1" in r.split("not done yet:")[1][:6], "own lesson order warning (warns only)")
r = e.handle("unlock course pure maths 12"); ok(r.startswith("Unlocked") and "earlier course" in r, "pack course order warning")
# ---- photo
img = tmp + "/w.jpg"; open(img, "wb").write(b"\xff\xd8\xff fake")
E.api_key = lambda st: "fake"; E.online = lambda timeout=3: True
ok("AI key" in (lambda: (setattr(E, "api_key", lambda st: ""), E.photo_review(e, [img]))[1])(), "no key: clear message")
E.api_key = lambda st: "fake"
ok(e.handle("check photo") == "__photo__", "command gives photo token")
r = E.photo_review(e, []); ok("No photo" in r, "no photo chosen")
E.llm = lambda st, p, **k: (True, json.dumps({"readable": True, "summary": "Line 3 is wrong.", "first_error": "line 3: sign", "unreadable": []}), False)
r = E.photo_review(e, [img]); ok("PHOTO CHECK" in r and "line 3" in r and s["xp"] >= 0, "free check text")
# dungeon
qs = E.ldg_parse(json.dumps({"questions": [{"q": "Question number %d about forces?" % i, "scheme": "Step 1, step 2, answer %d" % i} for i in range(5)]}))
s["syllabus"] = []; e.add_lesson("physics: Gen 2026-12-23"); w = s["syllabus"][0]; w["done"] = True
w["dg"] = {"qs": qs, "tries": 0, "cleared": False, "scores": []}
e.handle("start dungeon"); xp1 = s["xp"]
E.llm = lambda st, p, **k: (True, json.dumps({"readable": True, "awarded": 14, "out_of": 20, "reason": "Good method, final answer missing.", "missing": []}), False)
r = E.photo_review(e, [img]); ok("AI SUGGESTS 14 of 20" in r and s["ldg"]["phase"] == "mark" and s["xp"] == xp1, "dungeon: suggests only, phase mark, no marks saved")
ok(s["ldg"]["marks"] == [], "AI did not record the marks")
e.handle("15"); ok(s["ldg"]["marks"] == [15.0], "my own marks are recorded")
E.llm = lambda st, p, **k: (True, json.dumps({"readable": True, "awarded": 99, "out_of": 20, "reason": "x", "missing": []}), False)
ok("outside" in E.photo_review(e, [img]), "AI marks above the maximum are ignored")
E.llm = lambda st, p, **k: (True, json.dumps({"readable": False}), False)
ok("could not read your writing" in E.photo_review(e, [img]), "unreadable photo: no guess")
E.llm = lambda st, p, **k: (False, "quota", False)
ok("mark yourself" in E.photo_review(e, [img]).lower(), "AI down: friendly")
big = tmp + "/big.jpg"; open(big, "wb").write(b"0" * (8 * 1024 * 1024))
ok("7 MB" in E.photo_review(e, [big]), "too-big photo refused clearly")
ok(e.handle("check photo") == "__photo__" and s["ldg"]["phase"] == "answer", "check photo is not taken as an answer inside the dungeon")
print("RESULT pass=%d fail=%d" % tuple(P)); sys.exit(1 if P[1] else 0)
