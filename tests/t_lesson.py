"""Lesson links: the pack gives a web address, 'open lesson' returns it, the app opens it."""
import os, sys, tempfile, shutil
tmp = tempfile.mkdtemp(); os.environ["SYSTEM_APP_DIR"] = tmp; sys.path.insert(0, ".")
import engine as E
os.makedirs(tmp + "/packs"); [shutil.copy("packs/" + f, tmp + "/packs/") for f in os.listdir("packs")]; E.load_packs()
e = E.Engine(); s = e.s
s["settings"]["words_asked"] = [w[0] for w in E.WORD_SLOTS]; s["setup"] = None; s["onboarded"] = True; s["settings"]["diary"] = False
P = [0, 0]
def ok(c, m): P[0 if c else 1] += 1; print(("PASS " if c else "FAIL ") + m)
ok(len([c for c in E.COURSE_PACK.values() if c["id"].startswith("cm-u")]) == 32, "32 Combined Maths units loaded")
E.today_s = lambda: "2026-12-21"      # Monday = Pure Maths
lk = e.lesson_link(); ok(bool(lk) and lk[1].startswith("https://e-thaksalawa"), "Monday: lesson link found")
r = e.handle("open lesson"); ok(r.startswith("__url__:https://") and "|" in r, "'open lesson' gives the address")
for ph in ("watch lesson", "lesson link", "open the lesson"): ok(e.handle(ph).startswith("__url__:"), "'%s' works" % ph)
E.today_s = lambda: "2026-12-22"      # Tuesday = Physics (pack has no links)
ok(e.handle("open lesson").startswith("__url__:https://e-thaksalawa.moe.gov.lk/lcms/course/section.php?id=8051"), "Tuesday Physics: opens the first Physics unit (Measurement)")
E.today_s = lambda: "2026-12-23"
ok(e.handle("open lesson").startswith("__url__:https://e-thaksalawa.moe.gov.lk/lcms/course/view.php?id=501"), "Wednesday Chemistry: opens the Chemistry course page")
ok(any(c[0] == "openlesson" for c in E.COMMANDS), "command is in the COMMANDS table")
print("RESULT pass=%d fail=%d" % tuple(P)); sys.exit(1 if P[1] else 0)
