"""Own syllabus + AI lesson dungeon: add/remove lessons, no Learn quest, parse AI answer, pass/fail/3rd fail/void/pause."""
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
E.today_s = lambda: "2026-12-21"
ok(not any(q["id"] in ("learn", "learn2") for q in e.quests_for()[0]), "no Learn quest")
ok("empty" in e.handle("my syllabus"), "empty syllabus")
r = e.handle("add lesson physics: Newton's laws 2026-12-21 https://x.lk/a"); ok(r.startswith("Lesson 1 added: Physics"), r)
r = e.handle("add lesson Quadratics tomorrow"); ok("Lesson 2 added" in r, r)
ok("Newton" in e.handle("my syllabus"), "list shows lessons")
ok(e.handle("add lesson physics: x 2026-13-45").startswith("That date"), "bad date refused")
ok(e.handle("open lesson").startswith("__url__:https://x.lk/a"), "open lesson uses own link")
x0 = s["xp"]
r = e.handle("lesson done"); ok(r.startswith("__ldgen__:") and s["xp"] == x0, "lesson done -> AI asked, no MP")
lid = r.split(":")[1].split("|")[0]
ok(E.ldg_parse("nonsense") is None, "bad AI text refused")
ok(E.ldg_parse(json.dumps({"questions": [{"q": "short", "scheme": "x"}] * 5})) is None, "too-short questions refused")
good = json.dumps({"questions": [{"q": "Question number %d about forces?" % i, "scheme": "Step 1, step 2, answer %d" % i} for i in range(5)]})
qs = E.ldg_parse("text " + good + " end"); ok(qs and len(qs) == 5 and sum(q["marks"] for q in qs) == 100, "5 questions x 20 marks")
w = s["syllabus"][0]; w["dg"] = {"qs": qs, "tries": 0, "cleared": False, "scores": []}
def run(marks, void=()):
    print(e.handle("start dungeon")[:60])
    for i, m in enumerate(marks):
        e.handle("my answer")
        if i in void: e.handle("bad question")
        else: e.handle(str(m))
# pause + resume
e.handle("start dungeon"); e.handle("pause dungeon"); ok(s["ldg"]["paused"], "paused")
ok(e.handle("my syllabus").startswith("YOUR SYLLABUS"), "other commands work while paused")
ok("continues" in e.accept(), "accept resumes")
s["ldg"] = None
ok(e.handle("abc") != "", "free text outside dungeon is fine")
run([20, 20, 20, 20, 20]); ok(w["dg"]["cleared"] and s["xp"] == x0 + E.LESSON_DUNGEON_MP, "100/100 clears, +%d MP" % E.LESSON_DUNGEON_MP)
# fail path
w["dg"] = {"qs": qs, "tries": 0, "cleared": False, "scores": []}; x1 = s["xp"]
run([10, 10, 10, 10, 10]); ok(w["dg"]["tries"] == 1 and s["xp"] == x1 and not w["dg"]["cleared"], "50/100 fails, no MP, tries 1")
ok(len([m for m in s["mistakes"] if "Dungeon" in m["txt"]]) >= 1, "lost marks become mistakes")
# void: 4 perfect + 1 voided = 100%
run([20, 20, 20, 20, 0], void=(4,)); ok(w["dg"]["cleared"], "voided question does not count")
# third fail
w["dg"] = {"qs": qs, "tries": 2, "cleared": False, "scores": []}; w["done"] = True
run([0, 0, 0, 0, 0]); ok(w["dg"] is None and not w["done"], "third fail: lesson must be learned again")
# marks above max refused
w["done"] = True; w["dg"] = {"qs": qs, "tries": 0, "cleared": False, "scores": []}; e.handle("start dungeon"); e.handle("ans")
ok("0 to 20" in e.handle("35"), "marks over 20 refused")
ok(any(c[0] == "lessondone" for c in E.COMMANDS), "commands in table")
s["ldg"] = None; e.handle("add lesson pure maths: Surds 2026-12-21")
ok(any("Surds" in q["title"] for q in e.quests_for()[0] if q["id"] == "practice"), "Practice names your own lesson")
e.handle("remove lesson 2"); ok(len(s["syllabus"]) == 2, "remove lesson")
# generation path with a fake AI (no network)
s["syllabus"] = []; s["ldg"] = None
e.add_lesson("physics: Gen lesson 2026-12-21"); gl = s["syllabus"][0]; gl["done"] = True
good2 = good
E.api_key = lambda st: "fake"; E.online = lambda timeout=3: True
calls = []
def fake(st, prompt, **k):
    calls.append(prompt); return (True, "Here: " + good2, False) if len(calls) > 1 else (True, "garbage", False)
E.llm = fake
r = E.ldg_generate(e, gl["id"])
ok(r.startswith("DUNGEON:") and len(calls) == 2 and len(gl["dg"]["qs"]) == 5 and s["ldg"], "generate: retries once on a bad AI answer, then starts the dungeon")
s["ldg"] = None; E.llm = lambda *a, **k: (False, "quota", False); gl["dg"] = None
r = E.ldg_generate(e, gl["id"]); ok("could not make" in r and gl["done"] and gl["dg"] is None, "AI down: lesson stays done, no crash")
E.api_key = lambda st: ""
ok("AI key" in E.ldg_generate(e, gl["id"]), "no key: clear message")
print("RESULT pass=%d fail=%d" % tuple(P)); sys.exit(1 if P[1] else 0)
