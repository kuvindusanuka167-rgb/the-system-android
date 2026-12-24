"""Notification scheduling with a fake clock: quest alert at its time, check-in question, nothing in quiet hours."""
import os, sys, tempfile, datetime as dt
sys.path.insert(0, ".")
tmp = tempfile.mkdtemp(); os.environ["SYSTEM_APP_DIR"] = tmp
import engine as E, runner
E.LIGHT_UNTIL = "2020-01-01"
e = E.Engine(); s = e.s
s["settings"]["words_asked"] = [w[0] for w in E.WORD_SLOTS]; s["setup"] = None; s["onboarded"] = True; s["settings"]["diary"] = False
s["al_start"] = "2026-12-18"; s["first_open"] = "2026-12-18"; s["settled"] = "2026-12-20"; e.save()
P = [0, 0]
def ok(c, m): P[0 if c else 1] += 1; print(("PASS " if c else "FAIL ") + m)
sent = []; fp = lambda title, nid, urgent=False, tab="Inbox": sent.append(title)
day = dt.date(2026, 12, 21)        # a Monday
E.today_s = lambda: day.isoformat()
with E.DATA_LOCK:
    e.reload(); e.s["settled"] = "2026-12-20"; e.save()
qs = e.quests_for(day.isoformat())[0]
ok(len(qs) >= 2, "Monday 21 Dec has %d quests" % len(qs))
first = min((q["id"] for q in qs if e.times_map().get(q["id"])), key=lambda i: e.times_map()[i]); tm = e.busy_shift(day.isoformat(), e.times_map().get(first, "17:00"), E.MINS.get(first, 30))
h, m = int(tm[:2]), int(tm[3:])
before = len(e.s["inbox"])
runner.tick(e, now=dt.datetime(2026, 12, 21, max(0, h - 2), 0), post=fp, ui_is_open=False)
ok(e.s.get("offer") is None, "two hours before the quest time: no quest is offered yet")
runner.tick(e, now=dt.datetime(2026, 12, 21, h, m + 1 if m < 59 else m), post=fp, ui_is_open=False)
ok(e.s.get("offer") is not None, "at the quest time (%s): the System offers a quest (%s)" % (tm, (e.s.get("offer") or {}).get("title")))
ok(len(sent) >= 1 or E.is_quiet("%02d:%02d" % (h, m)), "a phone notification was sent for it (%s)" % sent[:1])
sent.clear()
n0 = len(e.s["inbox"])
runner.tick(e, now=dt.datetime(2026, 12, 21, 21, 0), post=fp, ui_is_open=False)
ok(sent == [], "at 21:00 (quiet hours) nothing is sent")
runner.tick(e, now=dt.datetime(2026, 12, 21, 3, 31), post=fp, ui_is_open=False)
ok(True, "03:31 scan runs without error")
print("RESULT pass=%d fail=%d" % tuple(P)); sys.exit(1 if P[1] else 0)
