"""Text for each tab of the phone app. No screen code here, so it can be tested. Each function gives a list of (style, text)."""
import datetime as dt
import time
import engine as E
from engine import level_of, STEPS, CAP, LEVEL_NAMES, BRANCHES, all_skills, skill_need, add_days, today_s


def bar(v, mx, n=12):
    mx = max(1, mx)
    k = int(round(n * min(max(v, 0), mx) / float(mx)))
    return "#" * k + "-" * (n - k)


def status_lines(eng):
    s = eng.s
    lvl, rem, nd = level_of(s["xp"])
    st = eng.stats()
    rk = eng.rank_t(lvl)
    n, ok = eng.key_state()
    d = eng.day()
    L = [("m", "HUNTER  " + str(s["name"])), ("big", "LV %d    RANK %s" % (lvl, rk[0])),
         ("m", "MP to next level  %d / %d" % (rem, nd)), ("", bar(rem, nd)),
         ("m", "Today's MP  %d" % d["xp"]), ("", bar(min(d["xp"], CAP), CAP)),
         ("h", "MP total  %d" % s["xp"]),
         ("h", "AURA  %d" % st["aura"]),
         ("", "Intellect  %d" % st["intellect"]), ("", "Resolve  %d days" % st["resolve"]),
         ("", "Memory  %d" % st["memory"]), ("", "Calm  %d" % st["calm"]),
         ("h", "DUNGEON KEY  " + ("EARNED" if ok else "locked")), ("m", "%d of 5 active days this week." % n), ("", eng.gate_info()),
         ("h", "KEYS  %s" % s.get("keys", 0))]
    dr = s.get("drain")
    L.append(("bad" if dr else "m", "DRAIN  " + ("ACTIVE: 1 MP every hour until you say 'done' on the merged quest" if dr else "none")))
    L += [("m", "Mode: %s" % s["mode"]), ("", "I hunt for " + (s["reason"] or "[say: my reason is ...]"))]
    return L


def today_lines(eng):
    s = eng.s
    d = eng.day()
    qs, tuition = eng.quests_for()
    L = [("h", dt.date.today().strftime("%A %d %B") + ("  (tuition day)" if tuition else "")), ("m", "Mode: " + s["mode"])]
    ex = eng.next_exam()
    if ex:
        k = (dt.date.fromisoformat(ex["date"]) - dt.date.today()).days
        L.append(("warn" if k <= 2 else "", "Next: %s  (%s)" % (ex["name"], "today" if k == 0 else "in %d days" % k)))
    lk = eng.lesson_link()
    if lk:
        L.append(("h", "TODAY'S LESSON"))
        L.append(("", lk[0]))
        L.append(("m", "Say 'open lesson' (or press the Open lesson button) to watch it."))
    own = [x for x in s.get("syllabus", []) if not x["done"] and (not x["date"] or x["date"] <= today_s())]
    dgw = [x for x in s.get("syllabus", []) if x["done"] and not (x.get("dg") or {}).get("cleared")]
    if own or dgw:
        L.append(("h", "YOUR SYLLABUS"))
        for x in sorted(own, key=lambda x: (x["date"] or "9999", x["n"]))[:4]:
            L.append(("", "Learn: %s, %s" % (x["subject"], x["title"][:60])))
        for x in dgw[:3]:
            L.append(("warn", "Dungeon waiting: %s. Say 'start dungeon'." % x["title"][:60]))
        L.append(("m", "Say 'lesson done' when you finish a lesson. Say 'my syllabus' to see all."))
    L.append(("h", "QUESTS"))
    if s["mode"] in ("vacation", "emergency"):
        L.append(("m", "Paused. No penalties."))
    else:
        if not qs:
            L.append(("m", "Standby until %s. The O/L is yours." % s["al_start"]))
        for x in qs:
            done = d["q"].get(x["id"])
            L.append(("ok" if done else "", ("[x] " if done else "[ ] ") + x["title"] + (("   +%d MP" % x["xp"]) if x["xp"] else "")))
    tq, _ = eng.quests_for(add_days(today_s(), 1))
    if tq and s["mode"] not in ("vacation", "emergency"):
        L.append(("h", "TOMORROW, PREPARE"))
        L += [("m", x["title"]) for x in tq]
    if s["missed_open"]:
        L.append(("h", "MAKE-UP OWED  (%d)" % len(s["missed_open"])))
        L += [("warn", "%s: %s" % (m["d"], m["title"])) for m in s["missed_open"]]
    L += [("h", "WHAT NEXT"), ("", eng.advice()), ("h", "EXAMS")]
    for e in sorted(s["exams"], key=lambda e: e["date"]):
        k = (dt.date.fromisoformat(e["date"]) - dt.date.today()).days
        if k >= 0:
            L.append(("", "%s   %s   (%d d)" % (e["date"], e["name"], k)))
    return L


def memory_lines(eng):
    s = eng.s
    due = eng.due_reviews()
    L = [("h", "DUE TODAY  (%d)" % len(due))]
    for m in due:
        L.append(("warn", "%s [%s] review %d of %d: %s" % (m["sub"], m["cat"], m["step"] + 1, len(STEPS), m["txt"])))
    if not due:
        L.append(("ok", "Nothing due."))
    L.append(("h", "ALL MISTAKES  (%d)" % len(s["mistakes"])))
    cnt = {"careless": 0, "fact": 0, "concept": 0}
    for m in s["mistakes"]:
        cnt[m["cat"]] = cnt.get(m["cat"], 0) + 1
    L.append(("m", "Careless %d   Missing fact %d   Concept %d" % (cnt["careless"], cnt["fact"], cnt["concept"])))
    L.append(("m", "Say 'review done' to finish a review. Say 'mistake ...' to add one."))
    L += [("h", "COURSES AND GATES")] + [("m" if not ln.startswith("==") else "h", ln) for ln in eng.courses_text()]
    return L


def skills_lines(eng):
    s = eng.s
    sk = all_skills(s)
    L = [("h", "TRAINING")] + [("m", ln) for ln in eng.phys_text().split("\n")]
    if s["focus"]:
        L.append(("h", "FOCUS"))
        for x in sk:
            if x["id"] in s["focus"]:
                v = s["skills"].get(x["id"], 0)
                L.append(("warn", "* %s   %s (%d)" % (x["name"], LEVEL_NAMES[v], v)))
    for b in BRANCHES:
        items = [x for x in sk if x["branch"] == b]
        tot = sum(s["skills"].get(x["id"], 0) for x in items)
        L.append(("h", "%s   %d / %d" % (b.upper(), tot, len(items) * 5)))
        for x in items:
            v = s["skills"].get(x["id"], 0)
            nn = s.get("skillq", {}).get("n", {}).get(x["id"], 0)
            L.append(("" if v else "m", "%s  %s   %s%s" % ("#" * v + "-" * (5 - v), x["name"], LEVEL_NAMES[v], ("  (%d/%d)" % (nn, skill_need(v))) if v < 5 else "")))
    return L


def inbox_lines(eng):
    L = [("h", "SYSTEM INBOX")]
    for i, n in enumerate(eng.notices_newest_first()[:30]):
        L.append(("warn" if not n["read"] else "m", "%d. %s  (%s)" % (i + 1, n["title"], time.strftime("%d %b %H:%M", time.localtime(n["t"])))))
        L.append(("", n["body"]))
    if len(L) == 1:
        L.append(("m", "Nothing yet. The System speaks when it has something for you."))
    return L


def log_lines(eng):
    return [("h", "RECENT MP")] + [("", "%s   %+d   %s" % (time.strftime("%d %b %H:%M", time.localtime(l["t"])), l["xp"], l["label"])) for l in eng.s["log"][:60]]


TABS = {"Today": today_lines, "Skills": skills_lines, "Memory": memory_lines, "Status": status_lines, "Inbox": inbox_lines}
EXTRA = {"Log": log_lines, "Shop": lambda e: e.shop_lines(), "Commands": lambda e: E.command_lines()}


def lines_for(eng, name):
    fn = TABS.get(name) or EXTRA.get(name)
    return fn(eng) if fn else [("m", "Nothing here.")]


def roadmap_lines(eng):
    s = eng.s
    r = s["research"]
    verdict = {"on_track": ("ok", "ON TRACK"), "at_risk": ("warn", "AT RISK"), "off_track": ("bad", "OFF TRACK")}.get(r["verdict"], ("m", "NOT CHECKED YET"))
    L = [("h", "THE ROAD TO YOUR GOAL"), ("m", "Physical science stream, then university by Z-score."),
         (verdict[0], "State check: %s    last: %s" % (verdict[1], r["last"] or "never")), ("", r["summary"])]
    L += [("warn", "Warning: " + w) for w in r["warnings"]] + [("ok", "Next: " + x) for x in r["next_steps"]]
    for p in s["roadmap"]:
        L += [("h", "%s  [%s]" % (p["title"], p["status"])), ("m", "%s to %s   verified: %s" % (p["start"], p["end"], p["verified"])), ("", p["note"])]
    return L


EXTRA["Roadmap"] = roadmap_lines
