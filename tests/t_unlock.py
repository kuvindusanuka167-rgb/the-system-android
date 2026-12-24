"""MP only from gates: a learn quest gives 0 MP; gate pass = 100 + 20 per lesson; you unlock any course/lesson yourself."""
import os, sys, tempfile, shutil
tmp = tempfile.mkdtemp(); os.environ["SYSTEM_APP_DIR"] = tmp; sys.path.insert(0, ".")
import engine as E
os.makedirs(tmp + "/packs"); [shutil.copy("packs/" + f, tmp + "/packs/") for f in os.listdir("packs")]; E.load_packs()
E.LIGHT_UNTIL = "2020-01-01"
e = E.Engine(); s = e.s
s["settings"]["words_asked"] = [w[0] for w in E.WORD_SLOTS]; s["setup"] = None; s["onboarded"] = True; s["settings"]["diary"] = False
s["al_start"] = "2026-12-18"; s["first_open"] = "2026-12-18"
P = [0, 0]
def ok(c, m): P[0 if c else 1] += 1; print(("PASS " if c else "FAIL ") + m)
E.today_s = lambda: "2026-12-21"            # Monday = Pure Maths
x0 = s["xp"]
e.lesson_done("")
ok(s["xp"] == x0, "finishing a lesson gives 0 MP")
ok(e.handle("unlock course pure maths 12").startswith("Unlocked: Combined Maths unit 12"), "unlock course pure maths 12")
ok(e.active_course("Pure Maths")["number"] == 12, "course 12 is now the active Pure Maths course")
ok(e.handle("unlock course pure maths 1").startswith("Unlocked"), "and any other course, any time")
ok("lesson 2" in e.handle("go to lesson 2") or "lessons 1 to" in e.handle("go to lesson 2"), "go to lesson N answers")
e.handle("unlock course pure maths 8"); r = e.handle("go to lesson 2")
ok(r.startswith("Now on lesson 2") and e.cstate("cm-u08")["lesson"] == 1, "go to lesson 2 sets the lesson: %s" % r[:50])
ok("lessons 1 to 3" in e.handle("go to lesson 9"), "a lesson that does not exist is refused")
ok(e.s["xp"] == x0, "unlocking gives no MP")
ok(e.handle("unlock course nonsense").startswith("I did not find"), "unknown course: clear message")
E.today_s = lambda: "2026-12-22"
e.handle("unlock course physics 5")
ok(e.active_course("Physics")["id"] == "physics-gravitational-field", "unlock course physics 5")
ok(e.handle("open lesson").startswith("__url__:https://e-thaksalawa.moe.gov.lk/lcms/course/section.php?id=9401"), "open lesson now opens the unlocked course")
print("RESULT pass=%d fail=%d" % tuple(P)); sys.exit(1 if P[1] else 0)
