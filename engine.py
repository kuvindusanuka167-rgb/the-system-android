#!/usr/bin/env python3
"""
THE SYSTEM - engine (no screen code, no Tkinter). Used by the Android app (main.py).
Data folder: set the environment variable SYSTEM_APP_DIR before importing (the app does this); otherwise ~/.system_app
"""
import datetime as dt
import difflib
import json
import os
import re
import socket
import sys
import traceback
import threading
import time
import queue
import http.server
import secrets
import hmac

if sys.stdout is None:     # a windowed exe has no console: libraries that print would crash
    sys.stdout = open(os.devnull, "w")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w")

APP_DIR = os.environ.get("SYSTEM_APP_DIR") or os.path.join(os.path.expanduser("~"), ".system_app")
STATE_FILE = os.path.join(APP_DIR, "state.json")
MODEL = os.environ.get("SYSTEM_MODEL", "claude-sonnet-5-5")
_SAVE_LOCK = threading.RLock()
QUIET_FROM, QUIET_TO = "20:30", "03:30"   # no quest alerts, popups or beeps in this window; they wait until morning


def is_quiet(hm):
    return hm >= QUIET_FROM or hm < QUIET_TO
CAP = 100
STEPS = [1, 2, 4, 8, 16, 32]      # your rule: repeat after 1, 2, 4, 8, 16, 32 days
AL_START_DEFAULT = "2026-12-18"   # day after the last O/L paper; change with: al start 2027-01-04
# Teaching order and periods from the NIE syllabi (effective 2017). Pure/Applied/Physics/Chemistry unit lists:
# see the syllabus map; Chemistry from the NIE Chemistry syllabus (unit 12 header says 74 periods, table says 88).
SYLLABUS = {
    "Pure Maths": [("Real numbers", 2), ("Functions", 4), ("Angular measurements", 2),
                   ("Rectangular Cartesian system and straight line (first part)", 3), ("Circular functions", 12),
                   ("Sine rule and cosine rule", 7), ("Polynomials", 7), ("Trigonometric identities", 14),
                   ("Rational functions (partial fractions)", 6), ("Index and logarithmic laws", 1), ("Inequalities", 14),
                   ("Solving trigonometric equations", 4), ("Quadratic functions and equations", 25),
                   ("Inverse trigonometric functions", 8), ("Limits", 18), ("Derivatives", 30),
                   ("Applications of derivatives", 15), ("Straight line", 16), ("Integration", 28), ("Circle", 15),
                   ("Permutations and combinations", 15), ("Principle of mathematical induction", 5), ("Series", 18),
                   ("Binomial expansion", 12), ("Complex numbers", 18), ("Matrices", 14)],
    "Applied Maths": [("Vectors", 14), ("Systems of coplanar forces acting at a point", 10),
                      ("Systems of coplanar forces acting on a rigid body", 23), ("Motion in a straight line", 23),
                      ("Projectiles", 8), ("Equilibrium of three coplanar forces", 8), ("Friction", 10),
                      ("Newton's laws of motion", 10), ("Work, power and energy", 14), ("Impulse and collision", 15),
                      ("Jointed rods", 10), ("Frameworks", 10), ("Relative motion", 30), ("Circular motion", 16),
                      ("Centre of mass", 20), ("Probability", 28), ("Simple harmonic motion", 18), ("Statistics", 18)],
    "Physics": [("Measurement", 30), ("Mechanics", 110), ("Oscillations and Waves", 100), ("Thermal Physics", 60),
                ("Gravitational Field", 20), ("Electric Field (Electrostatic)", 60), ("Magnetic Fields", 40),
                ("Current Electricity", 70), ("Electronics", 40), ("Mechanical Properties of Matter", 40),
                ("Matter and Radiation", 30)],
    "Chemistry": [("Atomic Structure", 33), ("Structure and Bonding", 35), ("Chemical Calculations", 37),
                  ("Gaseous State of Matter", 32), ("Energetics", 37), ("Chemistry of s, p and d Block Elements", 65),
                  ("Basic Concepts of Organic Chemistry", 18), ("Hydrocarbons and Halohydrocarbons", 46),
                  ("Oxygen Containing Organic Compounds", 45), ("Nitrogen Containing Organic Compounds", 13),
                  ("Chemical Kinetics", 44), ("Equilibrium", 88), ("Electrochemistry", 40),
                  ("Industrial Chemistry and Environmental Pollution", 67)],
}
# which subject is the "learn" subject on each weekday (Mon=0 ... Sun=6): Maths 3 days, Physics 2, Chemistry 2
DAY_SUBJECT = ["Pure Maths", "Physics", "Chemistry", "Applied Maths", "Physics", "Chemistry", "Pure Maths"]
STREAM_TEXT = "Physical science: Combined Maths (Pure and Applied), Physics, Chemistry"
DIARY_START, DIARY_END, LIGHT_UNTIL = "2026-11-23", "2026-12-07", "2026-12-17"
PRIORITY_SUBJECTS = ("literature", "tamil")      # the A passes are in the other subjects, so these two come first
DIARY_FILE_HEAD = """# The diary plan (trial, 23 Nov to 7 Dec). One task per line:
#   DAY | SUBJECT | TASK | REPEAT | M | MINUTES
# DAY is the numeric day only (23, or 24-25, or 29,30,1). Weekday names are ignored. 23-30 means November, 1-8 means December.
# REPEAT: ++i-1 = every day until the end, ++i-2 = every second day (25, 27, 29, 1, 3 ...), - = once.
# M = you must memorize it (the System will quiz you again after 1, 3, 7 and 14 days). MINUTES is optional.
# Edit this file in Notepad to correct any name, then say: reload diary
"""
DIARY_DEFAULT = """23 | Buddhism | Lessons 1-4 | - | - | 50
23 | Sinhala | Literature list from your 23rd page (poems and prose) - review | - | M | 60
23 | Sinhala | Poems 3 and lessons 1,2 introduction review | - | M | 45
23 | History | Lessons 1,2,3,4 | - | M | 60
23 | Literature | 33 content | ++i-1 | - | 30
23 | Literature | 3 essays: Poetry 1, Prose 1, Drama 1 | ++i-1 | - | 90
24 | Buddhism | Lessons 5-7 | - | - | 45
24-25 | Tamil | Grammar and translation | - | - | 40
24 | Sinhala | Lesson 3, day by day | ++i-1 | M | 30
24 | History | Lesson 5 | ++i-1 | M | 30
25 | Buddhism | Lessons 8-10 | - | - | 45
25 | Maths | Provincial paper | - | - | 90
25 | Science | Biology | ++i-2 | - | 30
25 | Science | Chemistry and Physics | ++i-1 | - | 45
26 | Buddhism | Lessons 11-13 | - | - | 45
26 | Sinhala | Baddegama (the novel) | - | - | 40
26-28 | Tamil | Letter writing | - | - | 40
27 | Buddhism | Lessons 14-16 | - | - | 45
28 | Buddhism | Lessons 17-19 | - | - | 45
28 | Sinhala | Topic written on your 28th page | - | - | 40
29 | Buddhism | Lessons 20-22 | - | - | 45
29 | Sinhala | Paper 1 | - | - | 90
29,30,1 | Tamil | Poems | - | - | 40
30 | Buddhism | Lessons 23-25 | - | - | 45
30 | Sinhala | Angulimala Damanaya | - | - | 40
1 | Buddhism | Lessons 26-28 | - | - | 45
1 | Sinhala | Paper 2 | - | - | 90
1 | ICT | Provincial paper | - | - | 90
2 | Buddhism | Lessons 29-31 | - | - | 45
2 | Sinhala | Tute 01 and the topic on your 2nd page | - | - | 60
2,3,4 | Tamil | Topic written on your 2nd page | - | - | 40
3 | Buddhism | Lessons 32-34 | - | - | 45
3 | Sinhala | Tute 01 and Paper 3 | - | - | 90
4 | Buddhism | Lessons 35-37 | - | - | 45
4 | Sinhala | Tute 02 and the topic on your 4th page | - | - | 60
5 | Buddhism | Lessons 38-40 | - | - | 45
5 | Sinhala | Tute 02 and Paper 4 | - | - | 90
5,6,7 | Tamil | MCQ practice | - | - | 40
6 | Buddhism | Lessons 41-43 | - | - | 45
6 | Sinhala | Tute 03 and the topic on your 6th page | - | - | 60
6 | Maths | Topic written on your 6th page | - | - | 45
7 | Buddhism | Lessons 44-46 | - | - | 45
7 | Buddhism | Provincial paper | - | - | 90
7 | Sinhala | Tute 03 and Paper 5 (circled) | - | - | 90
"""
_DIARY = {"mt": None, "tasks": []}


def diary_path():
    return os.path.join(APP_DIR, "diary_plan.txt")


def _diary_dates(tok):
    """'23' or '24-25' or '29,30,1' -> list of ISO dates inside the diary window, by numeric day only."""
    days = []
    for part in tok.replace(" ", "").split(","):
        m = re.match(r"^(\d{1,2})-(\d{1,2})$", part)
        if m:
            a, b = int(m.group(1)), int(m.group(2))
            days += list(range(a, b + 1)) if a <= b else [a] + list(range(1, b + 1))
        elif part.isdigit():
            days.append(int(part))
    out, d = [], DIARY_START
    while d <= DIARY_END:
        if int(d[8:]) in days:
            out.append(d)
        d = add_days(d, 1)
    return out


def diary_tasks(reload=False):
    """The diary plan as a list of tasks. It lives in diary_plan.txt so you can correct any line."""
    path = diary_path()
    try:
        if not os.path.exists(path):
            os.makedirs(APP_DIR, exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(DIARY_FILE_HEAD + DIARY_DEFAULT)
        mt = os.path.getmtime(path)
        text = open(path, encoding="utf-8").read()
    except OSError:
        mt, text = 0, DIARY_FILE_HEAD + DIARY_DEFAULT
    if not reload and _DIARY["mt"] == mt and _DIARY["tasks"]:
        return _DIARY["tasks"]
    tasks = []
    for ln, line in enumerate(text.splitlines()):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        p = [x.strip() for x in line.split("|")]
        if len(p) < 3:
            continue
        p += ["-"] * (6 - len(p))
        dates = _diary_dates(p[0])
        if not dates:
            continue
        m = re.match(r"^\+\+i(?:-(\d+))?$", p[3])
        step = int(m.group(1) or 1) if m else 0
        occ = []
        for d0 in dates:
            occ.append(d0)
            if step:
                d = add_days(d0, step)
                while d <= DIARY_END:
                    occ.append(d)
                    d = add_days(d, step)
        title = p[2]
        mins = int(p[5]) if p[5].isdigit() else (90 if "paper" in title.lower() else 45)
        tasks.append({"id": "t%02d" % ln, "subj": p[1], "title": title, "m": p[4].upper() == "M", "mins": mins,
                      "days": sorted(set(occ)), "step": step})
    _DIARY["mt"], _DIARY["tasks"] = mt, tasks
    return tasks


def parse_clock(h, m, ap):
    h = int(h)
    m = int(m or 0)
    if ap == "pm" and h < 12:
        h += 12
    elif ap == "am" and h == 12:
        h = 0
    elif not ap and 1 <= h <= 7:
        h += 12
    return "%02d:%02d" % (h % 24, m % 60)


def parse_time_range(text):
    text = re.sub(r"\b(\d{1,2}) (\d{2})\b", r"\1:\2", text)      # "14 00" (spoken or cleaned) -> "14:00"
    f = re.findall(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", text)
    f = [x for x in f if x[0]]
    if len(f) < 2:
        return None
    a = parse_clock(*f[0])
    b = parse_clock(*f[1])
    if f[0][2] == "" and f[1][2] in ("am", "pm") and a > b:
        a = parse_clock(f[0][0], f[0][1], f[1][2])
    return (a, b) if a < b else None


MOVIE_MP = 1500      # a month with this many MP counts as dedicated (my guess; change here)
PSYCH_TOPICS = ["Why people believe things (biases)", "How habits form and break", "Reading people: tone, timing, listening", "Influence and fair persuasion",
                "Stress, sleep and decisions", "Teamwork and trust", "Negotiation with respect", "Fear and courage", "Motivation without hype",
                "Spotting manipulation", "Memory and forgetting", "Leadership by example"]
AI_TOPICS = ["What a model is: inputs, weights, outputs", "Straight-line fitting and the cost (error) idea", "Gradient descent: walking downhill",
             "Vectors and dot products", "Probability for classifying", "Neurons and the sigmoid curve", "Training, testing and overfitting",
             "Matrices and how layers multiply", "Derivatives and the chain rule", "Building a tiny model in Python", "Data cleaning basics", "Measuring a model: accuracy and mistakes"]
LESSON_DUNGEON_MP = 20   # MP for clearing a lesson dungeon (your decision: change this number)
LESSON_DUNGEON_Q = 5     # questions in a lesson dungeon, 20 marks each
LESSON_MP = 20          # the MP a lesson used to give; now it is added to the MP of clearing that course's gate
MINS = {"castle": 180, "learn": 40, "learn2": 40, "practice": 30, "recall": 20, "paper": 150, "makeup": 30, "after": 15, "speak": 10, "career": 60}
DEFAULT_TIMES = {"castle": "09:00", "learn": "16:30", "learn2": "09:00", "practice": "18:00", "recall": "20:00", "paper": "09:00",
                 "makeup": "19:00", "speak": "19:30", "career": "10:00", "after": "19:00",
                 "guitar": "15:30", "compsearch": "15:00", "experiment": "16:00", "psych": "10:00", "ailesson": "10:00"}
QUEST_TIME_IDS = ["practice", "recall", "speak", "guitar", "compsearch", "experiment", "career", "psych", "ailesson", "paper", "castle", "makeup"]
NONCORE = ("sk", "guitar", "compsearch", "gate_")      # these never make a day count on their own: academics first
REPEAT_TYPES = ("practice", "paper")   # missed work of these kinds is re-spread over later days
GATES = {
    "E": ("The Quiet Gate", "Finish one full past-paper section in one sitting, phone in another room, then write down every lost mark.", "Single-tasking"),
    "D": ("The Memory Gate", "Write 20 of your old mistakes and their right methods from memory, no notes. Then check.", "Active recall and self-testing"),
    "C": ("The Speed Gate", "Do a full timed paper and finish 10 minutes early, then use the time to check your answers.", "Decision making under pressure"),
    "B": ("The Teacher Gate", "Teach one hard unit aloud for 10 minutes from memory. Mark where you stumbled.", "Mentoring others once you've leveled up"),
    "A": ("The Marathon Gate", "Two full papers in one day with a one-hour break between them: exam stamina.", "Tolerance for discomfort"),
    "S": ("The Final Gate", "A full mock of the real exam days: both Maths papers, then Physics and Chemistry, in real time.", "Confidence built from evidence"),
}
TIPS = [
    "Test yourself before you re-read. Trying to recall an answer builds memory better than reading it again.",
    "Space it out. Seeing a topic on day 1, 3, 7 and 14 keeps it far longer than one long session. The System does this for your mistakes.",
    "Mix problem types in one session. It feels harder, but you learn to choose the right method, which is what A/L Maths tests.",
    "Sleep is part of studying. Memory is stored during sleep, so a full night before a paper beats a late-night cram.",
    "Copy every lost mark into the mistake log with the right method. Most marks are lost in the same few ways.",
    "Study a solved example, cover it, then solve it again from a blank page.",
    "Explain a unit aloud as if teaching a younger student. Where you stumble is what you do not know yet.",
    "In past papers, first collect the questions you can finish fast, then spend the time on the hard ones. Practise timing, not only correctness.",
    "Start the hardest subject of the day when your mind is fresh.",
    "When stuck for 10 minutes, look at only the first line of the method, then close it and finish alone.",
    "In Physics write the units and signs on every line. Many careless marks hide there.",
    "In Chemistry, learn reactions by their reagents and conditions. A tidy reagent table saves time in organic chemistry.",
]
RARE_TIPS = [
    "Plan the last six months backwards from the exam date: one paper a week, and a weak-unit list that only shrinks.",
    "Keep a one-page formula sheet per subject that you rewrite from memory each month. The rewrite is the study.",
    "After every paper, spend twice as long on the mistakes as on the paper itself.",
]
EXPERIMENTS = {
    "Mechanics": "Home experiment: roll a ball down a tilted board and time it over 3 different distances. Plot distance against time squared.",
    "Oscillations and Waves": "Home experiment: hang a coin on a string and time 20 swings for 3 different lengths. See how the length changes the period.",
    "Thermal Physics": "Home experiment: let a cup of hot water cool and write the temperature every 2 minutes. Plot the graph.",
    "Current Electricity": "Home experiment: use a battery, a bulb and wires. Compare the brightness with 2 bulbs in series and in parallel.",
    "Magnetic Fields": "Home experiment: sprinkle iron filings or pin dust on paper over a magnet and watch the field lines.",
    "Chemical Kinetics": "Home experiment: drop an effervescent tablet into warm and cold water and time how long each takes.",
    "Equilibrium": "Home experiment: stir a pinch of salt into water until no more dissolves, then warm it and see what changes.",
    "Structure and Bonding": "Home experiment: bring a charged comb near a thin stream of tap water and think about polar molecules.",
}
DAYS3 = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}
LEVEL_NAMES = ["Untested", "Learning", "Steady", "Strong", "Mastered", "Can teach it"]
# Rank themes (your logic): rank = level / pro level (100). E 0-10% plain, D 10-30% neon blue, C 30-50% sapphire,
# B 50-70% crystal blue, A 70-90% French violet, S 90%+ wisteria.
PRO_LEVEL = 100
RANKS = [("S", 90, "#C9A0DC"), ("A", 70, "#A23CE0"), ("B", 50, "#A5F2F3"),
         ("C", 30, "#2F5FD8"), ("D", 10, "#18B7FF"), ("E", 0, "#DCE6F5")]
# A rank needs both the level and enough aura (aura = intellect x2 + memory + calm + resolve + skills/5).
AURA_NEED = {"E": 0, "D": 30, "C": 110, "B": 270, "A": 520, "S": 900}

BRANCHES = {
    "Physical": ["Push ups", "Pull ups", "Squats", "Running and cardio endurance", "Core training", "Flexibility and mobility", "Proper sleep hygiene", "Posture correction", "Basic nutrition literacy", "Meal prepping", "Grip strength", "Balance training", "Breath control", "Cold exposure tolerance", "Injury prevention and recovery", "A martial art or combat sport", "Fast walking pace", "Hydration habits", "Basic first aid", "Reading your own body's signals"],
    "Mental": ["Meditation", "Journaling", "Single-tasking", "Deep work", "Emotional regulation", "Delayed gratification", "Visualization techniques", "Self-talk awareness", "Handling boredom without a phone", "Reframing failure as data", "Tolerance for discomfort", "Reducing phone and social media dependency", "Memory techniques", "Speed reading", "Critical thinking", "Decision making under pressure", "Detachment from what you cannot control", "Gratitude practice", "Confidence built from evidence", "Active recall and self-testing"],
    "Discipline": ["Morning routine design", "Night routine design", "Habit stacking", "Time blocking", "Prioritization", "Saying no without guilt", "Tracking progress", "Consistency over intensity", "Environment design", "Accountability system", "Weekly review and planning", "Budgeting time like money", "Identity-based habits", "Recovering fast after missing a day", "Long-term goal setting", "Breaking big goals into small ones", "Avoiding burnout, knowing when to rest", "Discipline without needing motivation", "Self audit", "Delayed reaction"],
    "Social": ["Eye contact", "Active listening", "Speaking clearly and slowly", "Reading body language", "Assertiveness without aggression", "Setting boundaries", "Small talk", "Public speaking", "Conflict resolution", "Giving and receiving feedback", "Networking", "Empathy", "Negotiation basics", "Humor and lightness in conversation", "Knowing when to stay quiet"],
    "Practical life": ["Cooking basics", "Basic finance", "Time management with a calendar", "Cleaning and organizing your space", "Basic tech literacy", "Driving confidently", "Reading contracts and important documents", "Problem solving under real-world constraints", "Basic self-defence awareness", "Resume and interview skills", "Email etiquette", "Learning how to learn", "Research skills", "Basic coding and logical thinking", "Public transport and navigation", "Arduino and electronics (optional)"],
    "Career (Shadow Army)": ["Reading a company's annual report", "Compound interest and a monthly budget", "One small paid freelance job", "Python tools for real problems", "Presenting your work to others", "Writing a CV and a portfolio", "Entering a competition or exhibition", "Explaining money to a family member"],
    "Identity": ["Building a personal code", "Handling criticism without losing focus", "Detaching self-worth from others' opinions", "Choosing long-term respect over short-term approval", "Being consistent when no one is watching", "Handling isolation", "Recognizing your growth", "Mentoring others once you've leveled up", "Adapting your goals as you change", "Patience"],
}

# ===== PART 1 OF 4: SKILLS (skill tree, 3 daily skill quests, skill levels) =====
SKILL_MINS = 10
SKILL_STAT = {"Physical": "resolve", "Mental": "calm", "Discipline": "resolve", "Social": "calm",
              "Practical life": "intellect", "Career (Shadow Army)": "intellect", "Identity": "calm"}


# --- physical plan (Toji-style strength): a daily Training quest plus level tests for six Physical skills
PHYS_DAYS = {0: "A", 1: "R", 2: "B", 3: "M", 4: "A2", 5: "L"}      # Mon..Sat, Sunday is rest
PHYS_TEXT = {
    1: {"A": "Strength A. Push ups, squats, plank: 3 sets each, stop 2 reps before you fail",
        "R": "Run 20 to 30 minutes at an easy pace, then breathing practice",
        "B": "Strength B. Pull ups or inverted rows, dead hang, one-leg balance: 3 sets each",
        "M": "Martial art class or practice (boxing, judo, karate or wrestling)",
        "A2": "Strength A again, shorter: 2 sets each",
        "L": "Long easy run or a sport, then meal prep"},
    2: {"A": "Strength A. Diamond or decline push ups, split squats, hollow hold: 3 sets each",
        "R": "Interval run: 6 rounds of 1 minute fast, 2 minutes easy",
        "B": "Strength B. Pull ups 3 sets of 8, hanging leg raises, L-sit hold, one-leg balance",
        "M": "Martial art class or practice",
        "A2": "Strength A again, shorter",
        "L": "Long run or a sport, then meal prep"},
    3: {"A": "Power A. Clapping or archer push ups, jump squats, box jumps, hollow hold",
        "R": "Run 5 to 10 km, then 4 short sprints",
        "B": "Power B. Pull ups with a pause, hanging leg raises, L-sit, balance",
        "M": "Martial art class, light sparring only with a coach",
        "A2": "Power A again, shorter",
        "L": "Long run or a sport, then meal prep"},
}
PHYS_LEVELS = {"Push ups": [10, 20, 35, 50, 70], "Pull ups": [1, 5, 10, 15, 20], "Core training": [60, 120, 180, 240, 300],
               "Grip strength": [30, 60, 90, 120, 180]}
PHYS_WORDS = {"push ups": "Push ups", "pushups": "Push ups", "pull ups": "Pull ups", "pullups": "Pull ups", "plank": "Core training",
              "dead hang": "Grip strength", "hang": "Grip strength", "squats": "Squats", "pistols": "Squats", "running": "Running and cardio endurance",
              "run": "Running and cardio endurance"}


def skill_need(v):
    """Skill quests needed to move a skill from level v to v+1 (3, 5, 7, 9, 11)."""
    return 3 + 2 * v


def skill_mp(v):
    return 5 + v


SUBJECT_WORDS = {
    "Pure Maths": ["pure maths", "pure", "combined maths", "maths", "math", "mathematics"],
    "Applied Maths": ["applied maths", "applied", "mechanics"],
    "Physics": ["physics"], "Chemistry": ["chemistry", "chem"],
    "English": ["english"], "General Paper": ["general paper", "common general"],
}
MONTHS = {m: i + 1 for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july", "august",
     "september", "october", "november", "december"])}


# ----------------------------------------------------------------- state
def default_roadmap():
    return [
        {"id": "ol", "title": "O/L exams (yours)", "start": "2026-12-08", "end": "2026-12-17",
         "status": "active", "verified": "from you",
         "note": "You handle this yourself. The System stays in standby until your last paper."},
        {"id": "results", "title": "O/L results and A/L class start", "start": "TBC", "end": "TBC",
         "status": "upcoming", "verified": "no",
         "note": "The System starts on 18 Dec. Tell it the real class start date: al start 2027-01-04."},
        {"id": "al1", "title": "A/L Grade 12 (Terms 1 to 3)", "start": "2026-12-18", "end": "TBC",
         "status": "upcoming", "verified": "no",
         "note": "Combined Maths, Physics, Chemistry. Heavy early units: Quadratic functions, Derivatives, Limits, Mechanics, Atomic structure."},
        {"id": "al2", "title": "A/L Grade 13 (Terms 4 to 6)", "start": "TBC", "end": "TBC",
         "status": "upcoming", "verified": "no",
         "note": "Integration, Circle, Series, Complex numbers, Electricity, Magnetism, Kinetics, Equilibrium, Organic chemistry."},
        {"id": "papers", "title": "Past-paper era", "start": "2028-02", "end": "2028-08",
         "status": "upcoming", "verified": "my estimate",
         "note": "Your rule: syllabus finished about 6 months before the exam. Then only past papers (dungeons) and weak units."},
        {"id": "exam", "title": "The A/L exam", "start": "2028-08", "end": "2028-08",
         "status": "upcoming", "verified": "my estimate",
         "note": "Usually held in August. The research skill will check the real date."},
        {"id": "uni", "title": "University admission by Z-score (Colombo district)", "start": "TBC", "end": "TBC",
         "status": "upcoming", "verified": "no",
         "note": "Admission uses the Z-score and district quotas. Targets will be set from your marks."},
        {"id": "degree", "title": "Degree path", "start": "TBC", "end": "TBC",
         "status": "upcoming", "verified": "no",
         "note": "Options that fit investing plus serving people: engineering, IT, physical science or financial mathematics. Decide with real information at A/L time."},
        {"id": "invest", "title": "Learn investing and serve people (runs alongside)", "start": "2026-11", "end": "ongoing",
         "status": "active", "verified": "from you",
         "note": "Grow the Basic finance skill. Report progress and thanks to the scholarship donors until about November 2027."},
    ]


def default_exams():
    return []   # add real A/L tests with: add exam chemistry test on 20 February


def default_state():
    return {
        "name": "Hunter", "reason": "", "mode": "normal", "xp": 0,
        "stat_xp": {"intellect": 0, "memory": 0, "calm": 0, "resolve": 0},
        "days": {}, "resolve_days": [], "log": [], "mistakes": [], "preds": [], "paper_marks": [], "challenges": [], "gold": 0, "bought": [],
        "skills": {}, "focus": [], "custom": [], "exams": default_exams(),
        "last_gate": "", "gates": 0,
        "stream": STREAM_TEXT, "al_start": AL_START_DEFAULT, "tuition_days": [], "no_school": [],
        "units": {}, "al_rebased": True,
        "inbox": [], "sent": [], "settled": "", "first_open": "", "mode_log": {}, "missed_open": [],
        "offer": None, "active": None, "tips": [], "monthly": {}, "times": {}, "opps_last": "",
        "syllabus": [], "ldg": None,
        "roadmap": default_roadmap(),
        "research": {"last": "", "verdict": "not yet run", "summary": "", "changes": [], "next_steps": [], "warnings": []},
        "settings": {"voice_lang": "en-IN", "speak": False, "api_key": "", "gemini_key": "", "wakefree": True, "auto_research": False, "orb": True, "stt": "auto", "auto_try": ""},
        "next_id": 1, "onboarded": False,
    }


SECRET_KEYS = ("gemini_key", "api_key", "phone_pin")      # kept in secrets.json, never in state.json or its backups
LOAD_NOTE = [""]                                           # a message from load_state for the person (restore or damage)
_SECRETS_LAST = [None]
_ERR_LAST = {}


def secrets_path():
    return os.path.join(APP_DIR, "secrets.json")


USELOG_WIN = ["", ""]      # first and last date of the 7-day real-use log (A/L start to A/L start + 6)


def _uselog_write(rec):
    """Add one line to uselog.jsonl, only inside the 7-day window. It never changes what the System does."""
    try:
        d = today_s()
        if not USELOG_WIN[0] or not (USELOG_WIN[0] <= d <= USELOG_WIN[1]):
            return
        rec = dict(rec)
        rec["d"], rec["t"] = d, time.strftime("%H:%M:%S")
        os.makedirs(APP_DIR, exist_ok=True)
        with open(os.path.join(APP_DIR, "uselog.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except Exception:
        pass


def log_error(where):
    """Write the full error to crash.log (1 MB, 3 files). The same error is written at most once a minute."""
    try:
        tb = traceback.format_exc()
        key = where + tb[-200:]
        now = time.time()
        if now - _ERR_LAST.get(key, 0) < 60:
            return
        _ERR_LAST[key] = now
        os.makedirs(APP_DIR, exist_ok=True)
        path = os.path.join(APP_DIR, "crash.log")
        if os.path.exists(path) and os.path.getsize(path) > 1000000:
            for n in (2, 1):
                src = path if n == 1 else path + ".1"
                if os.path.exists(src):
                    os.replace(src, path + "." + str(n))
        with open(path, "a", encoding="utf-8") as f:
            f.write("%s [%s]\n%s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), where, tb))
        _uselog_write({"k": "error", "where": where, "msg": tb.strip().splitlines()[-1][:160] if tb.strip() else ""})
    except Exception:
        pass


def _state_ok(d):
    """A progress file is usable only if it is a dictionary with the main keys of the right kind."""
    return (isinstance(d, dict) and isinstance(d.get("xp"), (int, float)) and isinstance(d.get("days"), dict)
            and isinstance(d.get("mistakes"), list) and isinstance(d.get("skills"), dict) and isinstance(d.get("settings"), dict))


def _state_blank(d):
    return not d.get("days") and not d.get("xp") and not d.get("mistakes")


def _read_state(path):
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        return d if _state_ok(d) else None
    except Exception:
        return None


def _backup_files():
    """Newest first: the daily backups (.bak) and the weekly ones (.wkly)."""
    try:
        names = [f for f in os.listdir(APP_DIR) if f.startswith("state.json.") and (f.endswith(".bak") or f.endswith(".wkly"))]
    except OSError:
        return []
    paths = [os.path.join(APP_DIR, f) for f in names]
    return sorted(paths, key=lambda p: (os.path.getmtime(p), p), reverse=True)


def _deep_fill(target, defaults):
    """Add every missing key from defaults, also inside nested dictionaries. Existing values are never changed."""
    for k, v in defaults.items():
        if k not in target:
            target[k] = v
        elif isinstance(v, dict) and isinstance(target[k], dict):
            _deep_fill(target[k], v)


def _write_json_atomic(path, data, private=False):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    if private:
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
    for attempt in range(6):      # antivirus or a sync tool can hold the file for a moment
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if attempt == 5:
                raise
            time.sleep(0.2)


def _write_secrets(settings):
    sec = {k: settings.get(k, "") for k in SECRET_KEYS if settings.get(k)}
    if sec != _SECRETS_LAST[0]:
        _write_json_atomic(secrets_path(), sec, private=True)
        _SECRETS_LAST[0] = dict(sec)


def _scrub_backups():
    """One time: remove keys and the phone PIN from backups made before they were moved to secrets.json."""
    for p in _backup_files() + [os.path.join(APP_DIR, f) for f in os.listdir(APP_DIR) if f.startswith("state.json.broken")]:
        try:
            with open(p, encoding="utf-8") as f:
                d = json.load(f)
            st = d.get("settings") if isinstance(d, dict) else None
            if isinstance(st, dict) and any(k in st for k in SECRET_KEYS):
                for k in SECRET_KEYS:
                    st.pop(k, None)
                _write_json_atomic(p, d)
        except Exception:
            pass


def load_state():
    os.makedirs(APP_DIR, exist_ok=True)
    s = default_state()
    loaded = None
    if os.path.exists(STATE_FILE):
        loaded = _read_state(STATE_FILE)
        if loaded is None:                   # damaged: keep it, then try the backups from newest to oldest
            bro = STATE_FILE + ".broken"
            n = 1
            while os.path.exists(bro):
                n += 1
                bro = STATE_FILE + ".broken%d" % n
            try:
                os.replace(STATE_FILE, bro)
            except OSError:
                pass
            for bp in _backup_files():
                loaded = _read_state(bp)
                if loaded is not None:
                    LOAD_NOTE[0] = ("Your progress file was damaged. I restored the backup %s. "
                                    "The damaged file is kept as %s." % (os.path.basename(bp), os.path.basename(bro)))
                    break
            if loaded is None:
                LOAD_NOTE[0] = ("Your progress file was damaged and no backup could be read. I started blank. "
                                "The damaged file is kept as %s." % os.path.basename(bro))
    if loaded is not None:
        for k, v in loaded.items():
            s[k] = v
        _deep_fill(s, default_state())
        if s["settings"].get("voice_lang") == "en-US":
            s["settings"]["voice_lang"] = "en-IN"      # Indian English suits a Sri Lankan accent better
    # keys and the phone PIN live in secrets.json; an older state.json that still holds them is moved over once
    sec = {}
    try:
        with open(secrets_path(), encoding="utf-8") as f:
            sec = json.load(f)
        if not isinstance(sec, dict):
            sec = {}
    except Exception:
        sec = {}
    migrate = False
    for k in SECRET_KEYS:
        if sec.get(k):
            s["settings"][k] = sec[k]
        elif s["settings"].get(k):
            migrate = True
    _SECRETS_LAST[0] = {k: sec[k] for k in SECRET_KEYS if sec.get(k)}
    if migrate:
        try:
            _write_secrets(s["settings"])
            _scrub_backups()
        except OSError:
            pass
    if not s.get("al_rebased"):   # old O/L-era file: drop the O/L trial exams, start fresh A/L roadmap
        s["exams"] = [e for e in s.get("exams", []) if not re.match(r"(term test|o/l)", e["name"], re.I)]
        s["roadmap"] = default_roadmap()
        s["stream"] = STREAM_TEXT
        s["al_rebased"] = True
    return s


def save_state(s):
    with _SAVE_LOCK:
        os.makedirs(APP_DIR, exist_ok=True)
        try:   # a daily and a weekly backup, but only of a good file (never of a damaged or empty one)
            cur = _read_state(STATE_FILE) if os.path.exists(STATE_FILE) else None
            if cur is not None and not _state_blank(cur):
                import shutil
                bak = STATE_FILE + "." + today_s() + ".bak"
                if not os.path.exists(bak):
                    shutil.copyfile(STATE_FILE, bak)
                    old = sorted(f for f in os.listdir(APP_DIR) if f.startswith("state.json.") and f.endswith(".bak"))[:-7]
                    for f in old:
                        os.remove(os.path.join(APP_DIR, f))
                iso = dt.date.fromisoformat(today_s()).isocalendar()
                wk = STATE_FILE + ".%d-W%02d.wkly" % (iso[0], iso[1])
                if not os.path.exists(wk):
                    shutil.copyfile(STATE_FILE, wk)
                    oldw = sorted(f for f in os.listdir(APP_DIR) if f.startswith("state.json.") and f.endswith(".wkly"))[:-4]
                    for f in oldw:
                        os.remove(os.path.join(APP_DIR, f))
        except OSError:
            pass
        out = dict(s)
        out["settings"] = {k: v for k, v in s.get("settings", {}).items() if k not in SECRET_KEYS}
        _write_secrets(s.get("settings", {}))
        _write_json_atomic(STATE_FILE, out)


# ----------------------------------------------------------------- helpers
def today_s():
    return dt.date.today().isoformat()


def add_days(s, n):
    return (dt.date.fromisoformat(s) + dt.timedelta(days=n)).isoformat()


def need(level):
    return 100 + 10 * (level - 1)


REWARDS = {10: "Rank D, Power: Clear Sight. A good desk lamp and a quiet rest evening, so your eyes and mind recover.",
           30: "Rank C, Power: Iron Body. A pull-up bar for home, the tool your training plan needs.",
           50: "Rank B, Power: Sharp Mind. A scientific calculator (fx-991) and an A/L past-paper book set.",
           70: "Rank A, Power: Open Door. A visit to a university campus you want (Moratuwa or Colombo) to see your goal.",
           90: "Rank S, Power: Monarch's Gift. A Python or AI course fund, the start of your career skill.",
           100: "Level 100: your own celebration, with the people who helped you."}


def level_of(total):
    lvl, rem = 1, max(0, int(total or 0))
    while rem >= need(lvl) and lvl < PRO_LEVEL:
        rem -= need(lvl)
        lvl += 1
    return lvl, rem, need(lvl)


SHOP = [("treat", "Favourite treat", 100, ("treat", "snack")), ("sleep", "Sleep-in morning", 200, ("sleep", "sleep-in", "sleep in")),
        ("game", "One hour of games", 300, ("game", "games", "gaming")), ("movie", "Movie night", 500, ("movie", "film")),
        ("outing", "Day out with friends", 900, ("outing", "friends", "day out")),
        ("pass", "Rest pass: one day with no quests and no penalty", 1200, ("pass", "rest pass", "rest"))]

S_SUBJECTS = ("Pure Maths", "Applied Maths", "Physics", "Chemistry")
S_PAPERS, S_AVG, S_MIN = 3, 90, 80      # S rank proof: last 3 marked papers per subject average 90%+, none under 80%


def rank_of(lvl, aura=None, proof=True):
    """Rank from level only (level out of the pro level 100)."""
    for r in RANKS:
        if lvl >= r[1]:
            return r
    return RANKS[-1]


def all_skills(state):
    out = []
    for b, names in BRANCHES.items():
        for i, n in enumerate(names):
            out.append({"id": "%s_%d" % (b, i), "branch": b, "name": n})
    for c in state["custom"]:
        out.append(c)
    return out


def parse_date(text, today=None):
    today = today or dt.date.today()
    t = text.lower()
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", t)
    if m:
        try:
            return dt.date(int(m[1]), int(m[2]), int(m[3])).isoformat()
        except ValueError:
            return None
    if "tomorrow" in t:
        return (today + dt.timedelta(days=1)).isoformat()
    if "today" in t:
        return today.isoformat()
    m = re.search(r"in (\d+) days?", t)
    if m:
        return (today + dt.timedelta(days=int(m[1]))).isoformat()
    for name, num in MONTHS.items():
        m = re.search(r"(\d{1,2})(?:st|nd|rd|th)?(?: of)? " + name, t) or \
            re.search(name + r" (\d{1,2})(?:st|nd|rd|th)?", t)
        if m:
            year = today.year
            try:
                d = dt.date(year, num, int(m[1]))
                if d < today:
                    d = dt.date(year + 1, num, int(m[1]))
                return d.isoformat()
            except ValueError:
                return None
    return None


def exam_subject(name):
    return re.sub(r"^(term test:\s*|o/l\s*)", "", name, flags=re.I).split("(")[0].strip()


def find_subject(text):
    t = text.lower()
    best = None
    for subj, words in SUBJECT_WORDS.items():
        for w in sorted(words, key=len, reverse=True):
            if re.search(r"\b" + re.escape(w) + r"\b", t):
                if best is None or len(w) > best[1]:
                    best = (subj, len(w))
    return best[0] if best else None


# ----------------------------------------------------------------- engine
# ----------------------------------------------------------------- command router (one clean, accurate command system)
SLOT_VALUES = {
    "tab": {"status": ["status"], "today": ["today", "quests", "quest", "daily quest"], "mistakes": ["mistakes", "mistake"],
            "skills": ["skills", "skill"], "roadmap": ["roadmap", "road map"], "log": ["log", "history", "xp log"],
            "inbox": ["inbox", "messages", "message"], "shop": ["shop", "store"], "commands": ["commands", "command list", "help"]},
    "dir": {"down": ["down", "downwards"], "up": ["up", "upwards"]},
    "onoff": {"on": ["on", "enable", "start", "activate"], "off": ["off", "disable", "stop", "deactivate"]},
    "quest": {"learn": ["learn", "lesson", "learned"], "practice": ["practice", "practise", "questions"], "recall": ["recall", "revision"],
              "paper": ["paper", "past paper", "dungeon"], "makeup": ["makeup", "make up", "make-up"], "speak": ["speak", "speaking"],
              "career": ["career"], "after": ["after"]},
    "subject": {"pure maths": ["pure maths", "pure"], "applied maths": ["applied maths", "applied"], "physics": ["physics"],
                "chemistry": ["chemistry"]},
    "accent": {"indian": ["indian", "india", "sri lankan"], "american": ["american", "us"], "british": ["british", "uk"], "sinhala": ["sinhala"]},
    "engine": {"auto": ["auto"], "offline": ["offline", "vosk", "whisper"], "google": ["google", "online"]},
}

# (id, group, what it does, phrases you can say, what the System understands, needs exact words)
COMMANDS = [
    ("tab", "Windows", "Show only that part", ["navigate to {tab}", "display the {tab} window", "bring up the {tab} window", "take me to {tab}"], "open {tab} tab", False),
    ("scroll", "Windows", "Scroll the open window", ["scroll the page {dir}", "move the page {dir}", "scroll the window {dir}"], "scroll {dir}", False),
    ("close", "Windows", "Close the open window or message", ["dismiss this window", "dismiss this message", "dismiss this notification", "dismiss this panel", "dismiss the popup", "hide this notification", "hide this message", "terminate this window"], "cancel", False),
    ("show_app", "The app", "Show the full app window", ["show the application", "restore the application", "maximize the application", "show the application window", "bring back the application"], "show the app", False),
    ("minimize", "The app", "Hide the full app window", ["minimize the application", "minimise the application", "hide the application", "hide the application window"], "minimize", False),
    ("window_mode", "The app", "Keep the window always open", ["window mode", "keep the window visible"], "window mode", False),
    ("hidden_mode", "The app", "Only floating messages", ["hidden mode", "floating messages mode"], "hidden mode", False),
    ("quit", "The app", "Close the whole app", ["terminate the application", "shut down the application", "close the application", "shut down completely", "end the application"], "close the app", True),
    ("accept", "Quests", "Accept the quest offered", ["i accept the quest", "accept the quest", "accept the challenge", "quest accepted"], "accept", True),
    ("refuse", "Quests", "Refuse it (costs MP)", ["i refuse the quest", "refuse the quest", "decline the quest", "reject the quest"], "refuse", True),
    ("next", "Quests", "What to do now", ["what should i do next", "what do i do now", "what should i do now", "tell me what to do"], "what next", False),
    ("status", "Quests", "Your level, rank and MP", ["show my status", "what is my status", "what is my level", "what is my rank", "how am i doing"], "status", False),
    ("done", "Quests", "Mark a quest finished", ["i have finished {quest}", "i have completed {quest}", "mark {quest} as completed", "{quest} is completed", "finished with {quest}"], "done {quest}", True),
    ("slept", "Body and mind", "You slept on time", ["i slept on time", "i slept well last night", "slept on time", "i slept early"], "slept on time", False),
    ("rest", "Body and mind", "Ask for a rest", ["i need a rest", "take a break", "i am tired", "i would like a rest"], "rest", False),
    ("review", "Study", "Mistake reviews done", ["i did my reviews", "all reviews completed", "reviews are complete", "reviews done"], "review done", False),
    ("reviewforgot", "Study", "A review: I forgot it. It comes back tomorrow and goes one step back", ["review forgot", "i forgot the review", "forgot the review", "forgot review"], "review forgot", False),
    ("revieweasy", "Study", "A review: I remembered it very well. It skips one step", ["review easy", "review was easy", "easy review", "remembered it very well"], "review easy", False),
    ("weeklyreport", "Checks", "A report of the last 7 days from your real data", ["weekly report", "show weekly report", "my week", "week report"], "weekly report", False),
    ("photo", "Study", "Photo of your whiteboard working: the AI suggests marks, you decide", ["check photo", "check my photo", "check my working", "mark my photo", "photo answer"], "check photo", False),
    ("unit_any", "Study", "Finished the current unit", ["i finished the unit", "finished the unit", "current unit completed", "unit completed"], "unit done", True),
    ("unit", "Study", "Finished a unit of a subject", ["unit done {subject}", "finished the unit {subject}", "i finished the unit {subject}", "unit completed {subject}"], "unit done {subject}", True),
    ("mark", "Study", "Mark my answer photos", ["mark my answers", "mark my papers", "check my answer sheets", "mark the answer photos"], "mark my answers", False),
    ("markfolder", "Study", "Open the folder for photos", ["show the mark folder", "display the mark folder", "bring up the mark folder", "mark folder"], "open mark folder", False),
    ("ready", "Study", "How ready am I", ["readiness {subject}", "am i ready for {subject}", "how ready am i in {subject}", "check my readiness in {subject}"], "readiness {subject}", False),
    ("mistake", "Study", "Save a mistake", ["log mistake {rest}", "log a mistake {rest}", "record a mistake {rest}", "save a mistake {rest}"], "log mistake {rest}", False),
    ("gate", "Gates and S rank", "Which gate and key", ["show my gate", "gate information", "what is my gate", "which gate and key"], "gate", False),
    ("gate_clear", "Gates and S rank", "I cleared the gate", ["gate cleared", "i cleared the gate", "i have cleared the gate", "cleared the gate"], "gate cleared", True),
    ("trial", "Gates and S rank", "What S rank needs", ["professor trial", "show the professor trial", "show the s rank trial", "what does s rank need"], "trial", False),
    ("challenge", "Gates and S rank", "Log a challenge to a paper", ["log challenge {rest}", "log a challenge {rest}", "record a challenge {rest}"], "challenge {rest}", False),
    ("check_ch", "Gates and S rank", "AI checks my challenges", ["check challenges", "check my challenges"], "check challenges", False),
    ("gold", "Shop", "How much gold", ["how much gold", "how much gold do i have", "show my gold balance", "what is my gold"], "gold", False),
    ("shop", "Shop", "Open the Shop window", ["visit the shop", "visit the store", "display the shop window", "show the shop window"], "open shop tab", False),
    ("buy", "Shop", "Buy a reward", ["purchase {rest}", "purchase the reward {rest}", "buy the reward {rest}"], "buy {rest}", True),
    ("diary", "Diary plan", "Today's diary plan", ["diary plan", "show the diary plan", "show today's diary", "diary status"], "diary", False),
    ("d_add", "Diary plan", "Add a new task (date, every N days, memorize)", ["add task {rest}", "add a task {rest}", "add a job {rest}", "new task {rest}"], "add task {rest}", False),
    ("d_rm", "Diary plan", "Remove a task you added", ["remove task {rest}", "delete task {rest}"], "remove task {rest}", True),
    ("d_jobs", "Diary plan", "List the tasks you added", ["my jobs", "show my jobs", "extra tasks"], "my jobs", False),
    ("d_done", "Diary plan", "Finish a task (say its subject)", ["done {rest}"], "done {rest}", True),
    ("d_tom", "Diary plan", "Tomorrow's tasks", ["show tomorrow", "plan for tomorrow", "tomorrow plan"], "tomorrow", False),
    ("d_xp", "Diary plan", "MP today", ["xp today", "how much xp today", "my progress"], "xp today", False),
    ("d_skip", "Diary plan", "Skip a task today", ["skip {rest}"], "skip {rest}", True),
    ("d_post", "Diary plan", "Move a task to tomorrow", ["postpone {rest}"], "postpone {rest}", True),
    ("d_undo", "Diary plan", "Undo a wrong done", ["undo {rest}", "undo the last one"], "undo {rest}", True),
    ("d_start", "Diary plan", "Start a task with a timer", ["start {rest}"], "start {rest}", True),
    ("diary_edit", "Diary plan", "Where the plan file is (edit it)", ["edit the diary plan", "edit the diary", "open the diary file"], "edit the diary", False),
    ("diary_reload", "Diary plan", "Reload the plan after editing", ["reload the diary", "reload the diary plan"], "reload the diary", False),
    ("classh", "Diary plan", "Set class hours", ["set class hours {rest}", "class hours {rest}"], "class hours {rest}", False),
    ("recs", "Diary plan", "Missed recordings left", ["recording status", "how many recordings left", "show the recordings"], "recordings", False),
    ("recdone", "Diary plan", "I watched one recording", ["recording done", "i watched a recording"], "recording done", False),
    ("music", "Diary plan", "Play relaxing music", ["play music", "play relaxing music", "play some music"], "play music", False),
    ("bug", "Diary plan", "Note a problem for fixing", ["report bug {rest}", "note a bug {rest}"], "bug {rest}", False),
    ("tips", "Information", "Read the tips", ["secret tips", "show the tips", "show me the tips", "read the secret tips"], "tips", False),
    ("inbox_txt", "Information", "Read the inbox as text", ["read the inbox", "read my messages", "read the notification inbox", "read inbox messages"], "inbox", False),
    ("guide", "Information", "The A/L guide (first message)", ["show the guide", "display the guide", "read the introduction", "show the introduction", "show the a l guide", "display the a l guide", "show the al guide", "open the a l guide"], "guide", False),
    ("sysguide", "Information", "How to use the System", ["show the system guide", "display the system guide", "open the system guide", "read the system guide", "show the user guide", "show the app guide"], "how to use the system", False),
    ("research", "Information", "Check my roadmap with the AI", ["check my roadmap", "update my roadmap", "research my roadmap"], "research", False),
    ("opps", "Information", "Find competitions", ["find competitions", "search competitions", "find opportunities"], "find competitions", False),
    ("help", "Information", "Show this command list", ["what can i say", "what can i do", "show the commands", "list the commands", "show the command list"], "open commands tab", False),
    ("mode_light", "Modes", "A lighter day", ["light day mode", "activate light day mode", "lighter day mode"], "light day mode", False),
    ("mode_vac", "Modes", "No quests, no penalty", ["vacation mode", "activate vacation mode", "start vacation mode"], "vacation mode", False),
    ("mode_emg", "Modes", "No quests, no penalty", ["emergency mode", "activate emergency mode", "start emergency mode"], "emergency mode", False),
    ("mode_norm", "Modes", "Back to normal", ["normal mode", "back to normal mode", "return to normal mode"], "normal mode", False),
    ("accent", "Voice and settings", "Voice accent", ["voice accent {accent}", "change voice accent to {accent}"], "voice accent {accent}", False),
    ("engine", "Voice and settings", "Voice engine (auto, offline, google)", ["voice engine {engine}", "change voice engine to {engine}"], "voice engine {engine}", False),
    ("handsfree", "Voice and settings", "No need to say System (nearest voice only)", ["handsfree {onoff}", "hands free {onoff}", "hands-free {onoff}", "no wake word {onoff}"], "hands free {onoff}", False),
    ("dlvosk", "Voice and settings", "Download the offline voice model (36 MB)", ["download voice", "download offline voice", "install offline voice", "download vosk model"], "download offline voice", True),
    ("voice_only", "Voice and settings", "Start listening by itself", ["voice only {onoff}", "automatic listening {onoff}", "listen automatically {onoff}"], "voice only {onoff}", False),
    ("anim", "Voice and settings", "Background animation", ["animation {onoff}", "animations {onoff}", "background animation {onoff}"], "animation {onoff}", False),
    ("orb", "Voice and settings", "Sound circle", ["sound circle {onoff}", "side circle {onoff}"], "circle {onoff}", False),
    ("timer", "Voice and settings", "Big countdown panel", ["timer panel {onoff}", "timer window {onoff}", "countdown panel {onoff}"], "timer panel {onoff}", False),
    ("autores", "Voice and settings", "Daily automatic research", ["auto research {onoff}", "automatic research {onoff}", "daily research {onoff}"], "auto research {onoff}", False),
    ("stoplisten", "Voice and settings", "Stop the microphone", ["stop listening", "stop the microphone", "turn off the microphone"], "stop listening", False),
    ("wake", "Voice and settings", "Change my name", ["call yourself {rest}", "wake word {rest}", "change your name to {rest}"], "call yourself {rest}", False),
    ("addlesson", "Syllabus", "Add your own lesson to the calendar: subject: title, date, link", ["add lesson", "new lesson"], "add lesson", False),
    ("mysyllabus", "Syllabus", "Show your own syllabus calendar", ["my syllabus", "my lessons", "my lesson list"], "my syllabus", False),
    ("removelesson", "Syllabus", "Remove one of your lessons by its number", ["remove lesson", "delete lesson"], "remove lesson", False),
    ("lessondone", "Syllabus", "You finished a lesson. The AI then makes its dungeon", ["lesson done", "lesson finished", "i learned", "finished lesson"], "lesson done", False),
    ("startdungeon", "Syllabus", "Start (or resume) the AI dungeon of a finished lesson", ["start dungeon", "lesson dungeon", "enter dungeon", "continue dungeon"], "start dungeon", False),
    ("unlockcourse", "Study", "Choose any course to learn now (no MP for choosing)", ["unlock course {rest}", "open course {rest}", "change course {rest}"], "unlock course {rest}", False),
    ("gotolesson", "Study", "Jump to a lesson of the current course", ["go to lesson {rest}", "jump to lesson {rest}", "unlock lesson {rest}"], "go to lesson {rest}", False),
    ("openlesson", "Study", "Open today's lesson link (video or notes) to watch it", ["open lesson", "open the lesson", "watch lesson", "lesson link"], "open lesson", False),
    ("selftest", "Checks", "Test every rule in a safe copy of your state", ["run self test", "run the self test", "start self test"], "run self test", False),
    ("health", "Checks", "One screen: saves, backups, errors, quests, MP, keys, voice, phone", ["system health", "show system health", "health check"], "system health", False),
]
_SLOT_RE = re.compile(r"\{(\w+)\}")
_PREFIX = re.compile(r"^(?:(?:hey|ok|okay|hi|please|zeno|xeno|zino|system|can you|could you|would you|i want to|i would like to|i'd like to|go ahead and|let me|lets|let's)\s+)+")
_SUFFIX = re.compile(r"\s+(?:please|for me|right now)$")


# Your own command words: confirm = accept, decline = refuse, exercised = done, gamble = skip
_MY = {"confirm": "accept", "confirmed": "accept", "decline": "refuse", "declined": "refuse",
       "exercised": "done", "exercise": "done", "gamble": "skip", "gambled": "skip"}


def _MYWORDS(t):
    w = t.split(" ", 1)
    if w and w[0] in _MY:
        return _MY[w[0]] + ((" " + w[1]) if len(w) > 1 else "")
    return t


# The System asks YOU for these words (your logic: "ask me commanding words"). Saved in settings["words"].
WORD_SLOTS = [("show", "show", "open a notification and read it"),
              ("cancel", "cancel", "hide or cancel a notification"),
              ("inbox", "inbox", "see all your messages (the inbox)"),
              ("status", "status", "see your status"),
              ("next", "what next", "ask what to do next"),
              ("vacation", "vacation mode", "start vacation mode"),
              ("emergency", "emergency mode", "start emergency mode"),
              ("classes", "class hours", "add your class hours (you say the word, then the times)")]
USER_WORDS = {}
OPEN_MIC = {"on": False}     # while the System is asking you for a word, it listens to any phrase


def apply_user_words(text):
    low = re.sub(r"^\s*(?:hey |ok |okay )?(?:system|sistem)[, ]+", "", text, flags=re.I).strip()
    ll = low.lower().strip(" .,!?")
    for ph, canon in sorted(USER_WORDS.items(), key=lambda kv: -len(kv[0])):
        if ph and (ll == ph or ll.startswith(ph + " ")):
            return canon + ll[len(ph):]
    return text


def _mytext(text):
    m = re.match(r"^(\s*(?:hey |ok |okay )?(?:system|sistem)[, ]+)?(confirm(?:ed)?|declined?|exercised?|gambled?)\b(.*)$", text, re.I | re.S)
    if m:
        return (m.group(1) or "") + _MY[m.group(2).lower()] + m.group(3)
    return text


def norm_cmd(text):
    t = re.sub(r"[^a-z0-9' /-]", " ", text.lower().replace("&", " and "))
    t = re.sub(r"\s+", " ", t).strip()
    t = _PREFIX.sub("", t)
    t = _SUFFIX.sub("", t)
    t = _MYWORDS(t)
    t = re.sub(r"\b(the|my) (?=(status|today|mistakes|skills|roadmap|log|inbox|shop|commands)\b)", "", t)
    return t.strip()


def _slot_pattern(kind):
    alts = sorted({a for v in SLOT_VALUES[kind].values() for a in v}, key=len, reverse=True)
    return "(?:" + "|".join(re.escape(a) for a in alts) + ")"


def _slot_canon(kind, said):
    for canon, alts in SLOT_VALUES[kind].items():
        if said in alts:
            return canon
    return said


def _expand(phrase, canon):
    """All concrete phrases of a template (slots replaced by every allowed value) with their canonical text."""
    names = [n for n in _SLOT_RE.findall(phrase) if n != "rest"]
    out = [(phrase, canon)]
    for n in names:
        nxt = []
        for ph, cn in out:
            for c, alts in SLOT_VALUES[n].items():
                for a in alts:
                    nxt.append((ph.replace("{" + n + "}", a, 1), cn.replace("{" + n + "}", c, 1)))
        out = nxt
    return out


_EXACT, _FUZZY, _RESTS = [], [], []
for _id, _grp, _desc, _phr, _canon, _sens in COMMANDS:
    for _p in _phr:
        if "{rest}" in _p:
            _RESTS.append((_p.replace("{rest}", "").strip(), _canon, _sens, _id))
            continue
        for _ph, _cn in _expand(_p, _canon):
            _EXACT.append((_ph, _cn, _sens, _id))
_EXACT_MAP = {}
for _ph, _cn, _sens, _id in _EXACT:
    _EXACT_MAP.setdefault(_ph, (_cn, _sens, _id))
    _EXACT_MAP.setdefault(norm_cmd(_ph), (_cn, _sens, _id))
_RESTS.sort(key=lambda x: -len(x[0]))


def _word_ratio(a, b):
    return difflib.SequenceMatcher(None, a, b).ratio()


def _fuzzy_score(n, ph):
    nw, pw = n.split(), ph.split()
    if not nw or not pw:
        return 0.0
    s1 = difflib.SequenceMatcher(None, n, ph).ratio()
    s2 = sum(max(_word_ratio(p, w) for w in nw) for p in pw) / len(pw)
    pen = min(len(nw), len(pw)) / float(max(len(nw), len(pw)))
    return (0.5 * s1 + 0.5 * s2) * (0.55 + 0.45 * pen)


def route_command(text):
    """Turn what was said or typed into ONE exact command the System knows.
    Returns None (not a known command: free text goes on to the older rules and the AI),
    ('run', canonical) when it is certain, or ('ask', canonical) when it is close but not certain."""
    n = norm_cmd(text)
    if not n or " key " in " " + n + " ":
        return None
    hit = _EXACT_MAP.get(n)
    if hit:
        return ("run", hit[0])
    for lead, canon, sens, _id in _RESTS:        # commands that carry free text: "buy game hour"
        k = len(lead.split())
        w = n.split()
        if len(w) > k and " ".join(w[:k]) == lead:
            return ("run", canon.replace("{rest}", " ".join(w[k:])))
    if len(n.split()) > 6:
        return None
    best, best_s = None, 0.0
    for ph, cn, sens, _id in _EXACT:
        if abs(len(ph) - len(n)) > 8:
            continue
        sc = _fuzzy_score(n, ph)
        if sc > best_s:
            best, best_s = (cn, sens), sc
    for lead, canon, sens, _id in _RESTS:
        k = len(lead.split())
        w = n.split()
        if len(w) > k:
            sc = _word_ratio(" ".join(w[:k]), lead) * 0.95
            if sc > best_s and sc >= 0.8:
                best, best_s = (canon.replace("{rest}", " ".join(w[k:])), sens), sc
    if best is None:
        return None
    if best_s >= 0.9 and not best[1]:
        return ("run", best[0])
    if best_s >= 0.72:
        return ("ask", best[0])
    return None


def command_lines():
    """The Commands window: every command, in groups, with the words to say."""
    out, last = [("h", "JUST SAY ONE OF THESE  (the word System first is optional)")], None
    for _id, grp, desc, phr, canon, sens in COMMANDS:
        if grp != last:
            out.append(("h", grp.upper()))
            last = grp
        say = phr[0].replace("{rest}", "...")
        say = _SLOT_RE.sub(lambda m: "<" + m.group(1) + ">", say)
        out.append(("", "%s   -   %s" % (say, desc)))
    out.append(("m", "Close enough is fine: if I am almost sure I will ask 'Did you mean ...?'. Say yes or no."))
    out.append(("m", "Anything else you say or type goes to the AI, if you added a key."))
    return out


# ---- skills teaching pack (files in ~/.system_app/packs) ----
SKILL_PACK = {}
PACK_REPORT = []


def _pack_clean(txt):
    txt = txt.replace("&#x20;", " ")
    txt = "\n".join(l.rstrip()[:-1] if l.rstrip().endswith("\\") else l for l in txt.split("\n"))
    txt = re.sub(r"\\([:.\[\]_#*()<>!-])", r"\1", txt)
    return re.sub(r'"task":\s*\d+,\s*"task"', '"task"', txt)


def _pack_valid(sk):
    if not isinstance(sk, dict) or not isinstance(sk.get("name"), str):
        return False
    t = sk.get("tiers")
    if not isinstance(t, list) or len(t) != 5:
        return False
    return all(isinstance(x, dict) and isinstance(x.get("task"), str) and isinstance(x.get("check"), str) for x in t)


def load_packs():
    """Read every .json in packs/. Bad skills or files are skipped and reported; nothing half-loaded."""
    global SKILL_PACK
    new, rep, newc = {}, [], {}
    folder = os.path.join(APP_DIR, "packs")
    try:
        files = sorted(f for f in os.listdir(folder) if f.lower().endswith(".json"))
    except OSError:
        files = []
    for f in files:
        try:
            with open(os.path.join(folder, f), encoding="utf-8") as fh:
                raw = fh.read()
                try:
                    data = json.loads(raw)               # a valid file is never touched (keeps \\( x^2 \\) in Maths notes)
                except ValueError:
                    data = json.loads(_pack_clean(raw))
            if isinstance(data, dict) and isinstance(data.get("courses"), list):
                ok = 0
                for c in data["courses"]:
                    err = _course_check(c) if isinstance(c, dict) else "not an object"
                    if err:
                        rep.append("%s: course '%s' skipped: %s" % (f, c.get("title") if isinstance(c, dict) else "?", err))
                    elif c["id"] in newc:
                        rep.append("%s: course '%s' skipped: another course already uses the id %s (the first one is kept)" % (f, c.get("title"), c["id"]))
                    else:
                        newc[c["id"]] = c
                        ok += 1
                rep.append("%s: %d courses loaded" % (f, ok))
                continue
            items = data.get("skills") if isinstance(data, dict) else None
            if not isinstance(items, list):
                raise ValueError("no skills or courses list")
        except Exception as e:
            rep.append("%s skipped: %s" % (f, e))
            continue
        ok = 0
        for sk in items:
            if _pack_valid(sk):
                new[sk["name"].lower()] = sk
                ok += 1
            else:
                rep.append("%s: skill '%s' skipped (needs name and 5 tiers with task and check)" % (f, sk.get("name") if isinstance(sk, dict) else "?"))
        rep.append("%s: %d skills loaded" % (f, ok))
    SKILL_PACK = new
    COURSE_PACK.clear()
    COURSE_PACK.update(newc)
    PACK_REPORT[:] = rep
    return rep


COURSE_PACK = {}


def _course_check(c):
    """Return an error text, or '' when the course file is usable."""
    try:
        if not all(isinstance(c.get(k), str) and c[k] for k in ("id", "subject", "title")) or not isinstance(c.get("number"), int):
            return "needs id, subject, title and a whole number"
        if c["subject"] not in SYLLABUS:
            return "subject must be one of: " + ", ".join(SYLLABUS)
        ls = c.get("lessons")
        if not isinstance(ls, list) or not ls:
            return "needs lessons"
        for i, l in enumerate(ls, 1):
            if l.get("n") != i or not l.get("title") or not isinstance(l.get("notes"), str):
                return "lesson %d needs n=%d, title and notes" % (i, i)
        gs = c.get("gates")
        if isinstance(gs, list) and not gs:
            return ""  # lessons only: the gate comes later when past papers with marking schemes are added
        if not isinstance(gs, list) or len(gs) < 3:
            return "needs at least 3 gates"
        for g in gs:
            qs = g.get("questions")
            if not isinstance(qs, list) or not qs:
                return "gate %s has no questions" % g.get("id")
            tot = 0
            for q in qs:
                if not (isinstance(q.get("q"), str) and isinstance(q.get("marks"), (int, float)) and q["marks"] > 0 and q.get("lesson") in range(1, len(ls) + 1)
                        and isinstance(q.get("scheme"), str)):
                    return "gate %s has a bad question (needs q, marks, lesson, scheme)" % g.get("id")
                tot += q["marks"]
            if abs(tot - 100) > 1e-6:
                return "gate %s marks add up to %g, not 100" % (g.get("id"), tot)
    except (AttributeError, TypeError) as e:
        return "bad shape: %s" % e
    return ""


def pack_skill(name):
    return SKILL_PACK.get((name or "").lower())


def pack_tier(name, level):
    sk = pack_skill(name)
    if not sk:
        return None
    return sk["tiers"][max(0, min(4, level))]


class Engine:
    def __init__(self, state=None):
        self.sfxq = []
        self.s = state or load_state()
        self.apply_quiet()
        self.pack_rep = load_packs()
        self.pack_sig = None
        if self.s["settings"].get("wake", "") == "zeno":
            self.s["settings"]["wake"] = "system"      # Vosk cannot recognise "Zeno"; "System" it knows
        self.pending_research = None
        self.pending_cmd = None
        self.lock = threading.RLock()
        self.save_fails = 0
        self._depth = 0                       # >0 while the System is answering something you said or typed
        self.uselog_window()
        if LOAD_NOTE[0]:
            self.notify("[SYSTEM] Progress file", LOAD_NOTE[0], urgent=True, key="load-%s-%d" % (today_s(), int(time.time())))
            LOAD_NOTE[0] = ""

    # --- persistence
    def save(self):
        try:
            save_state(self.s)
            self.save_fails = 0
            SAVE_INFO.update({"t": time.time(), "ok": True, "err": ""})
        except Exception as ex_:
            SAVE_INFO.update({"t": time.time(), "ok": False, "err": str(ex_)[:120]})
            log_error("save")
            self.save_fails += 1
            if self.save_fails == 3:
                self.notify("[SYSTEM] Saving is failing", "Saving is failing. Do not close the app. Check that the folder %s is not full or read-only." % APP_DIR,
                            urgent=True, key="savefail-%d" % int(time.time() // 3600))

    def new_id(self):
        self.s["next_id"] += 1
        return "i%d" % self.s["next_id"]

    # --- day record
    def day(self, d=None):
        d = d or today_s()
        return self.s["days"].setdefault(d, {"q": {}, "sleep": 0, "xp": 0, "ci": 0})

    def exams_on(self, d):
        return [e for e in self.s["exams"] if e["date"] == d]

    def exam_day(self, d=None):
        d = d or today_s()
        return bool(self.exams_on(d) or self.exams_on(add_days(d, 1)))

    def weak_subject(self, d):
        """Subject with the most open mistakes in the last 21 days, else today's learn subject."""
        since = add_days(d, -21)
        cnt = {}
        for m in self.s["mistakes"]:
            if m["step"] < len(STEPS) and m["created"] >= since and m["sub"] in SYLLABUS:
                cnt[m["sub"]] = cnt.get(m["sub"], 0) + 1
        if cnt:
            return max(cnt, key=cnt.get)
        return self.day_subject(d)

    def day_subject(self, d):
        return DAY_SUBJECT[dt.date.fromisoformat(d).weekday()]

    def current_unit(self, subj):
        units = SYLLABUS[subj]
        i = self.s["units"].get(subj, 0)
        if i >= len(units):
            return "all units done: revise and hunt papers", i, len(units)
        return units[i][0], i, len(units)

    def quests_for(self, d=None, makeup=True):
        d = d or today_s()
        q, tuition = self._base_quests(d)
        if q and makeup and d >= today_s() and self.s["mode"] == "normal" and self.s["missed_open"] and not self.exam_day(d):
            q = q + [{"id": "makeup", "title": "Make-up work (missed earlier): " + self.s["missed_open"][0]["title"],
                      "xp": 15, "stat": "resolve"}]
        if q and self.s["mode"] == "normal" and not self.exam_day(d):
            q = q + self.gate_quests(d)
        for x in q:
            x["mins"] = x.get("mins") or MINS.get(x["id"], 20)
        return q, tuition

    # --- the diary plan (trial): your own handwritten schedule, light, until 7 December
    def diary_on(self, d=None):
        d = d or today_s()
        return self.s["settings"].get("diary", True) and DIARY_START <= d <= DIARY_END

    def light_on(self, d=None):
        d = d or today_s()
        return self.s["settings"].get("light", True) and d <= LIGHT_UNTIL

    def start_eff(self):
        return min(self.s["al_start"], DIARY_START) if self.s["settings"].get("diary", True) else self.s["al_start"]

    def rec_today(self, d):
        r = self.s["settings"].get("rec")
        if not r or r["done"] >= r["total"] or d > r["deadline"] or d < DIARY_START:
            return 0
        left = r["total"] - r["done"]
        days = max(1, (dt.date.fromisoformat(r["deadline"]) - dt.date.fromisoformat(max(d, today_s()))).days + 1)
        return min(3, -(-left // days))

    def diary_quests(self, d):
        q = []
        for t in diary_tasks():
            if d in t["days"]:
                pri = t["subj"].lower() in PRIORITY_SUBJECTS
                q.append({"id": t["id"], "title": "%s: %s%s" % (t["subj"], t["title"], " (memorize)" if t["m"] else ""),
                          "xp": 15 + (5 if pri else 0) + (5 if t["m"] else 0), "stat": "memory" if t["m"] else "intellect",
                          "mins": t["mins"], "m": t["m"], "pri": pri})
        for c in self.s["settings"].get("carry", []):          # tasks you moved to this day
            if c["d"] == d:
                q.append({"id": c["id"], "title": c["title"], "xp": c["xp"], "stat": c["stat"], "mins": c["mins"], "m": c["m"], "pri": c["pri"]})
        q.sort(key=lambda x: (not x["pri"], not x["m"]))        # Literature and Tamil first, then the ones to memorize
        n = self.rec_today(d)
        if n:
            r = self.s["settings"]["rec"]
            q.append({"id": "rec", "title": "Watch %d missed class recording%s (%s, %d hours). %d of %d left" % (
                n, "s" if n > 1 else "", r.get("subjects", "Tamil, History and Science"), n * r["mins"] // 60, r["total"] - r["done"], r["total"]),
                "xp": 20 + 10 * (n - 1), "stat": "intellect", "mins": n * r["mins"], "n": n})
        return q

    def slot_times(self, d, qs):
        """A clock time for each quest of the day, placed around your class hours."""
        ch = self.s["settings"].get("class_hours", {})
        blocks = sorted(ch.get("all", []) + ch.get(str(dt.date.fromisoformat(d).weekday()), []))
        out, cur = {}, 8 * 60 + 30
        for x in qs:
            dur = int(x.get("mins") or MINS.get(x["id"], 30))
            moved = True
            while moved:
                moved = False
                for a, b in blocks:
                    a, b = int(a[:2]) * 60 + int(a[3:]), int(b[:2]) * 60 + int(b[3:])
                    if cur < b and cur + dur > a:
                        cur, moved = b, True
            out[x["id"]] = "%02d:%02d" % (min(cur // 60, 23), cur % 60)
            cur += dur + 10
        return out

    def rec_text(self):
        r = self.s["settings"].get("rec")
        if not r:
            return "No recordings set. Say: recordings 20"
        left = r["total"] - r["done"]
        n = self.rec_today(today_s())
        return "Recordings (%s): %d of %d watched, %d left (2 hours each). Deadline %s. About %d a day (%d hours)." % (
            r.get("subjects", "Tamil, History and Science"), r["done"], r["total"], left, r["deadline"], n, n * r["mins"] // 60)

    def _diary_find(self, words, qs):
        syn = {"lit": "literature", "religion": "buddhism", "bio": "biology", "recordings": "recording", "videos": "recording",
               "video": "recording", "essays": "essay", "poems": "poetry", "maths": "math", "mathematics": "math"}
        wset = set()
        for w in words:
            w = syn.get(w, w)
            wset.add(w[:-1] if w.endswith("s") and len(w) > 4 else w)
        best, best_sc = [], 0
        for x in qs:
            toks = set(re.findall(r"[a-z0-9]+", x["title"].lower()))
            toks = {syn.get(t, t) for t in toks} | {(t[:-1] if t.endswith("s") and len(t) > 4 else t) for t in toks}
            sc = sum(1 for w in wset if w in toks)
            if sc > best_sc:
                best, best_sc = [x], sc
            elif sc == best_sc and sc > 0:
                best.append(x)
        return best

    def diary_cmd(self, text):
        """Everyday phrases for the diary plan: list, tomorrow, xp, skip, postpone, undo, start, stop. None = not for me."""
        if not self.diary_on():
            return None
        n = norm_cmd(text).replace("'", "")
        m = re.match(r"^(?:add|new|create|put) (?:a |an |the )?(?:new )?(?:task|job|quest|work|to ?do)s? (.+)$", n)
        if m:
            return self.add_job(m.group(1))
        m = re.match(r"^(?:remove|delete|cancel|drop) (?:the )?(?:task|job|quest) (.+)$", n)
        if m:
            return self.remove_job(m.group(1))
        if re.match(r"^(?:my |show |list )(?:added )?(?:jobs|extra tasks|added tasks)$|^(?:jobs|extra tasks)$", n):
            return self.jobs_text()
        if re.match(r"^(show |see |read )?(me )?(my |todays |the )?(diary|tasks?|quests?|to ?do( list)?|task list)( today| list)?$"
                    r"|^(what is|whats|what are) (left|remaining)( today)?$|^(how many|what) (tasks? |quests? )?(are )?(left|remaining)( today)?$|^(tasks?|quests?) left$|^remaining$|^next tasks?$|^today( plan| list)?$|^todays (plan|list)$", n):
            return self.diary_text()
        if re.match(r"^(show |what is |whats |read |see )?(me )?(the |my )?(diary |plan |tasks? |quests? )?(for )?tomorrows?( plan| tasks?| diary| quests?)?$|^plan for tomorrow$", n):
            return self.diary_text(add_days(today_s(), 1))
        if re.match(r"^(how much )?(xp|mp|progress)( today| do i have)?$|^my (xp|mp|progress)$|^how much (xp|mp)( did i get)?( today)?$", n):
            d = self.day()
            return "MP today %d. Level %d, total %d MP. Resolve %d days. Keys %d." % (
                d["xp"], level_of(self.s["xp"])[0], self.s["xp"], len(self.s["resolve_days"]), self.s.get("keys", 0))
        qs = self.quests_for()[0]
        rec = self.day()
        m = re.match(r"^(skip|ignore|drop)\s+(.+)$", n)
        if m:
            hit = self._diary_find(m.group(2).split(), qs)
            hit = [x for x in hit if not rec["q"].get(x["id"])]
            if not hit:
                return None
            rec.setdefault("ref", {})[hit[0]["id"]] = 1
            self.sfx("error")
            if self.s["active"] and self.s["active"]["id"] == hit[0]["id"]:
                self.s["active"] = None
            return "Skipped: %s. Nothing is taken away. Say 'postpone' instead if you want it tomorrow." % hit[0]["title"]
        m = re.match(r"^(postpone|delay|push|move|reschedule)\s+(.+?)(?: to tomorrow| for tomorrow)?$", n)
        if m:
            hit = self._diary_find(m.group(2).split(), qs)
            hit = [x for x in hit if not rec["q"].get(x["id"])]
            if not hit:
                return None
            tom = add_days(today_s(), 1)
            if tom > DIARY_END:
                return "The diary plan ends on %s, so there is no tomorrow to move it to." % DIARY_END
            x = hit[0]
            cid = "c%s_%s" % (x["id"], tom[8:])
            carry = self.s["settings"].setdefault("carry", [])
            if not any(c["id"] == cid for c in carry):
                carry.append({"id": cid, "d": tom, "title": x["title"] if "(moved)" in x["title"] else x["title"] + " (moved)", "xp": x["xp"],
                              "stat": x["stat"], "mins": x["mins"], "m": x.get("m", False), "pri": x.get("pri", False)})
            rec.setdefault("ref", {})[x["id"]] = 1
            if self.s["active"] and self.s["active"]["id"] == x["id"]:
                self.s["active"] = None
            return "Moved to tomorrow: %s." % x["title"]
        if re.match(r"^(undo|untick|unmark|take back)( .+)?$|^(i did |that was )?the wrong one$|^wrong one$|^not done$", n):
            words = [w for w in n.split()[1:] if w not in ("done", "the", "my", "task", "quest", "last", "one")] if n.startswith(("undo", "untick", "unmark", "take back")) else []
            tgt = None
            if words:
                hit = [x for x in self._diary_find(words, qs) if rec["q"].get(x["id"])]
                tgt = hit[0] if hit else None
            else:
                ld = self.s.get("last_done")
                if ld and ld["d"] == today_s() and rec["q"].get(ld["id"]):
                    tgt = next((x for x in qs if x["id"] == ld["id"]), None)
            if not tgt:
                return "I could not find a finished task to undo. Say: undo and the subject."
            rec["q"][tgt["id"]] = 0
            ld = self.s.get("last_done")
            g = ld["xp"] if ld and ld["id"] == tgt["id"] else 0
            if g:
                rec["xp"] = max(0, rec["xp"] - g)
                self.penalize(g, "Undo: " + tgt["title"])
            return "Undone: %s.%s" % (tgt["title"], " %d MP taken back." % g if g else "")
        m = re.match(r"^(start|begin)\s+(.+)$", n)
        if m:
            hit = [x for x in self._diary_find(m.group(2).split(), qs) if not rec["q"].get(x["id"])]
            if not hit:
                return None
            if self.s["active"]:
                return "You are already in a quest: %s. Say stop first." % self.s["active"]["title"]
            x = hit[0]
            self.s["active"] = {"id": x["id"], "title": x["title"], "mins": x["mins"], "start": time.time()}
            self.s["offer"] = None
            return "Started: %s. %d minutes. I will tell you when time is up. Say 'done %s' when you finish." % (
                x["title"], x["mins"], x["title"].split(":")[0].lower())
        if re.match(r"^(stop|pause)( the)?( quest| timer| task)?$", n) and self.s["active"]:
            t = self.s["active"]["title"]
            self.s["active"] = None
            return "Stopped: %s. Nothing is taken away." % t
        return None

    def diary_done(self, text):
        """'done tamil', 'i finished the essays', 'tamil done', 'done 3', 'done' -> tick the matching task of today's diary plan.
        Returns None when this is not about a diary task (the older rules then try)."""
        if not self.diary_on():
            return None
        n = norm_cmd(text)
        if not re.search(r"\b(done|finished|completed|finish|complete|did)\b", n):
            return None
        qs = self.quests_for()[0]
        if not qs:
            return None
        rec = self.day()
        undone = [x for x in qs if not rec["q"].get(x["id"])]
        stop = {"done", "finished", "completed", "finish", "complete", "did", "i", "have", "has", "the", "my", "with", "task", "quest",
                "is", "are", "a", "an", "all", "already", "just", "now", "it", "this", "that", "of", "and"}
        words = [w for w in n.split() if w not in stop]
        if not words:
            if not undone:
                return "Everything on today's list is already done. Well done."
            if len(undone) == 1:
                return self.do_quest(undone[0]["id"])
            return "Which one? Say done and the subject, or a number. Left: " + "; ".join(
                "%d %s" % (qs.index(x) + 1, x["title"].split(":")[0]) for x in undone)
        if len(words) == 1 and words[0].isdigit():
            k = int(words[0])
            if 1 <= k <= len(qs):
                return self.do_quest(qs[k - 1]["id"])
            return "There is no number %d today. Say diary plan to see the list." % k
        syn = {"lit": "literature", "religion": "buddhism", "bio": "biology", "recordings": "recording", "videos": "recording",
               "video": "recording", "essays": "essay", "poems": "poetry", "maths": "math", "mathematics": "math",
               "history": "history", "science": "science"}
        best = self._diary_find(words, qs)
        if not best:
            return None
        pick = [x for x in best if not rec["q"].get(x["id"])]
        if not pick:
            return "%s is already done." % best[0]["title"].split(":")[0]
        return self.do_quest(pick[0]["id"])

    def class_text(self):
        ch = self.s["settings"].get("class_hours", {})
        if not any(ch.values()):
            return "No class hours saved. Say: class hours 2 pm to 5 pm   (or: class hours monday 14:00 to 17:00)."
        names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
        out = []
        for k in ["all"] + [str(i) for i in range(7)]:
            if ch.get(k):
                out.append("%s %s" % ("Every day" if k == "all" else names[int(k)], ", ".join("%s to %s" % tuple(b) for b in ch[k])))
        return "Class hours: " + "; ".join(out) + ". The System plans your quests around them."

    def diary_text(self, d=None):
        d = d or today_s()
        if not self.s["settings"].get("diary", True):
            return "The diary plan is off. Say: diary on."
        if d > DIARY_END:
            return "The diary plan ends on %s. After that the System waits until the O/L is over." % DIARY_END
        if d < DIARY_START:
            return "The diary plan starts on %s." % DIARY_START
        qs = self.quests_for(d)[0]
        rec = self.day(d)
        done = sum(1 for x in qs if rec["q"].get(x["id"]))
        tm = self.slot_times(d, qs)
        lines = ["%d. %s  %s %s" % (i + 1, tm.get(x["id"], ""), "[x]" if rec["q"].get(x["id"]) else "[-]" if rec.get("ref", {}).get(x["id"]) else "[ ]", x["title"])
                 for i, x in enumerate(qs)]
        r = self.s["settings"].get("rec")
        head = "Diary plan, %s (%d of %d done, %d left)." % ("today" if d == today_s() else d, done, len(qs), len(qs) - done)
        return "%s Light mode: one task keeps the day.\n%s\n%s" % (
            head, "\n".join(lines), ("Recordings: %d of %d watched, deadline %s." % (r["done"], r["total"], r["deadline"])) if r else "")

    def _base_quests(self, d):
        q, tuition = self._base_quests0(d)
        if not self.diary_on(d):
            for c in self.s["settings"].get("carry", []):      # split or merged work of missed days
                if c["d"] == d and not any(x["id"] == c["id"] for x in q):
                    q.append({"id": c["id"], "title": c["title"], "xp": c["xp"], "stat": c["stat"], "mins": c["mins"],
                              "m": c.get("m", False), "pri": c.get("pri", False)})
        for j in self.s["settings"].get("jobs", []):
            if j["d0"] <= d <= j.get("until", j["d0"]) and (d == j["d0"] or (j["step"] and (dt.date.fromisoformat(d) - dt.date.fromisoformat(j["d0"])).days % j["step"] == 0)):
                q.append({"id": j["id"], "title": j["title"], "xp": j["xp"], "stat": "memory" if j["m"] else "intellect",
                          "mins": j["mins"], "m": j["m"], "pri": False})
        q += self.skill_quests(d)
        q += self.phys_quest(d)
        return q, tuition

    def add_job(self, text):
        t = text.lower().strip()
        step = 0
        m = re.search(r"\bevery (\d+) days?\b", t)
        if m:
            step = int(m.group(1))
            t = t.replace(m.group(0), " ")
        elif re.search(r"\b(daily|every day|each day)\b", t):
            step = 1
            t = re.sub(r"\b(daily|every day|each day)\b", " ", t)
        mins = 45
        m = re.search(r"\b(\d+)\s*(min|mins|minutes|hour|hours|h)\b", t)
        if m:
            mins = int(m.group(1)) * (60 if m.group(2).startswith("h") else 1)
            t = t.replace(m.group(0), " ")
        memo = bool(re.search(r"\b(memorize|memorise|memorize it)\b", t))
        t = re.sub(r"\b(memorize|memorise)\b", " ", t)
        d0 = parse_date(t) or today_s()
        for pat in (r"\b(on |from |starting |for )?(\d{4}-\d{2}-\d{2})\b", r"\b(on |from |starting |for )?(today|tomorrow)\b",
                    r"\b(on |from |starting )?\d{1,2}(st|nd|rd|th)?( of)? (" + "|".join(MONTHS) + r")\b",
                    r"\b(on |from |starting )?(" + "|".join(MONTHS) + r") \d{1,2}(st|nd|rd|th)?\b", r"\bin \d+ days?\b"):
            t = re.sub(pat, " ", t)
        title = re.sub(r"\s+", " ", t).strip(" ,.-")
        if len(title) < 3:
            return "Say what the task is, for example: add task physics revision on 28 november, or add task tamil poems every 2 days."
        if d0 < today_s():
            return "That date has passed. Use today or a later date."
        jobs = self.s["settings"].setdefault("jobs", [])
        jid = "j%d" % (max([int(j["id"][1:]) for j in jobs] or [0]) + 1)
        jobs.append({"id": jid, "title": title[:1].upper() + title[1:], "d0": d0, "step": step, "m": memo, "mins": mins, "xp": 15 + (5 if memo else 0),
                     "until": add_days(d0, 180) if step else d0})
        return "Added: %s on %s%s%s. Say 'tomorrow' or 'today' to see your list." % (
            title, d0, (", repeating every %d day%s" % (step, "s" if step > 1 else "")) if step else "", " (memorize)" if memo else "")

    def remove_job(self, words):
        jobs = self.s["settings"].get("jobs", [])
        ws = [w for w in words.split() if len(w) > 2]
        hit = [j for j in jobs if ws and all(w in j["title"].lower() for w in ws)]
        if not hit:
            return "I could not find a task you added with those words. Say: my jobs."
        self.s["settings"]["jobs"] = [j for j in jobs if j is not hit[0]]
        return "Removed: %s." % hit[0]["title"]

    def jobs_text(self):
        jobs = self.s["settings"].get("jobs", [])
        if not jobs:
            return "You have not added any tasks. Say: add task physics revision on 28 november."
        return "Tasks you added:\n" + "\n".join("- %s, from %s%s" % (j["title"], j["d0"], (", every %d day%s" % (j["step"], "s" if j["step"] > 1 else "")) if j["step"] else "") for j in jobs)

    def _base_quests0(self, d):
        date = dt.date.fromisoformat(d)
        if self.diary_on(d):
            return self.diary_quests(d), False
        if d < self.s["al_start"]:
            return [], False          # standby: the O/L is yours
        tuition = date.weekday() in self.s["tuition_days"]
        tomorrow = self.exams_on(add_days(d, 1))
        today_ex = self.exams_on(d)
        if tomorrow or today_ex:
            q = []
            if tomorrow:
                subj = " and ".join(exam_subject(e["name"]) for e in tomorrow)
                q.append({"id": "recall", "title": "Light recall for tomorrow: %s (closed book, 20 minutes)" % subj,
                          "xp": 20, "stat": "memory"})
            if today_ex:
                q.append({"id": "after", "title": "After today's paper: write what you got wrong and log it",
                          "xp": 20, "stat": "intellect"})
            return q, tuition
        subj = self.day_subject(d)
        unit = self.current_unit(subj)[0]
        cl = self.course_lesson(subj)
        if cl:
            unit = "Course %d, lesson %d: %s" % (cl[0]["number"], cl[1]["n"], cl[1]["title"])
        own = self.own_next(subj, d)
        if own:
            unit = own["title"]
        q = []
        if tuition:
            q.append({"id": "practice", "title": "Practice what tuition taught today: 10 questions (30 min)",
                      "xp": 25, "stat": "intellect"})
        else:
            q.append({"id": "practice", "title": "Practice: 10 questions on %s, mark them yourself (30 min)" % unit,
                      "xp": 25, "stat": "intellect"})
        q.append({"id": "recall", "title": "Recall and mistake review (20 min). Weakest now: %s" % self.weak_subject(d),
                  "xp": 20, "stat": "memory"})
        pend = self.s.get("dungeons", [])
        if pend and self.s.get("keys", 0) >= 1:
            g = pend[0]
            q.append({"id": g["id"], "title": "Dungeon (uses 1 key): %s, %s. Past-paper questions on this unit, timed (90 min)" % (g["sub"], g["unit"]),
                      "xp": 40, "stat": "intellect", "mins": 90})
        elif date.weekday() == 6 and d >= add_days(self.s["al_start"], 60) and self.s.get("keys", 0) >= 1:
            q.append({"id": "paper", "title": "Dungeon (uses 1 key): one past paper, timed. Choose your weakest subject (2 to 3 hours)",
                      "xp": 40, "stat": "intellect"})
        if self.castle_due(d):
            q.append({"id": "castle", "title": "Demon Castle: knowledge, accuracy and speed (3 hours).",
                      "xp": 80, "stat": "intellect", "mins": 180})
        q.append({"id": "speak", "title": "English speaking: explain today's unit aloud in English for 20 minutes",
                  "xp": 15, "stat": "calm", "mins": 20})
        q.append({"id": "guitar", "title": "Guitar: practise your song of these 2 weeks (1 hour)",
                  "xp": 20, "stat": "resolve", "mins": 60})
        if date.toordinal() % 2 == 0:
            q.append({"id": "compsearch", "title": "Competition search: find one in Sri Lanka, registration at most Rs 1000, non-verbal and good for your CV (15 min)",
                      "xp": 10, "stat": "intellect", "mins": 15})
        if date.weekday() == self.s["settings"].get("exp_day", -1):
            es = "Physics" if (date.toordinal() // 7) % 2 == 0 else "Chemistry"
            eu = self.current_unit(es)[0]
            q.append({"id": "experiment", "title": "Weekly experiment (%s, %s): %s (45 min)" % (es, eu, EXPERIMENTS.get(eu, "Pick one practical from this week's units in your notes and do it at home, then write what you saw and why.")),
                      "xp": 25, "stat": "intellect", "mins": 45})
        if date.weekday() == 5 and 1 <= date.day <= 7:
            q.append({"id": "psych", "title": "Monthly lesson: human logic, psychology and social tactics. Topic: %s (30 min)" % PSYCH_TOPICS[(date.year * 12 + date.month) % len(PSYCH_TOPICS)],
                      "xp": 25, "stat": "calm", "mins": 30})
        if date.weekday() == 5 and 15 <= date.day <= 21:
            q.append({"id": "ailesson", "title": "Monthly lesson: how to program an AI model and the maths behind it. Topic: %s (45 min)" % AI_TOPICS[(date.year * 12 + date.month) % len(AI_TOPICS)],
                      "xp": 30, "stat": "intellect", "mins": 45})
        if date.weekday() == 5 and d >= add_days(self.s["al_start"], 30):
            sk = BRANCHES["Career (Shadow Army)"]
            q.append({"id": "career", "title": "Career task: %s (60 min, real work)" % sk[date.toordinal() // 7 % len(sk)],
                      "xp": 20, "stat": "resolve"})
        return q, tuition

    def castle_due(self, d):
        """The Demon Castle opens once a month: the last day of the month, a month after the A/L classes start (or when you open it yourself)."""
        if d in self.s.get("castle_open", []):
            return d[:7] not in self.s.get("castles", [])
        date = dt.date.fromisoformat(d)
        return ((date + dt.timedelta(days=1)).month != date.month and d >= add_days(self.s["al_start"], 30)
                and d[:7] not in self.s.get("castles", []))

    def castle_text(self):
        return ("DEMON CASTLE: once a month, three parts, 3 hours in all.\n"
                "1. Knowledge: structured questions from every unit you finished this month, and from the lessons where you lost the most marks. New facts, nothing you can guess.\n"
                "2. Accuracy: 10 questions, no mark may be lost to a careless slip. Check each answer twice.\n"
                "3. Speed: 20 quick calculations in 20 minutes.\n"
                "Clearing it gives +1 level and 80 MP. It opens by itself on the last day of the month. To go early, say: open demon castle.")

    def dungeons_text(self):
        keys, pend = self.s.get("keys", 0), self.s.get("dungeons", [])
        out = ["Course keys: %d. Every finished course gives one key. A dungeon uses one key." % keys]
        if pend:
            out.append("Waiting dungeons: " + "; ".join("%s, %s" % (g["sub"], g["unit"]) for g in pend))
        else:
            out.append("No dungeon waiting. Finish a course (unit done physics) to open one.")
        out.append("")
        return "\n".join(out)

    def open_dungeon(self):
        if self.s.get("keys", 0) < 1:
            self.sfx("error")
            return "The dungeon is locked. You need a key. Finish a course to earn one (say: unit done physics)."
        if not self.s.get("dungeons"):
            self.s["dg_n"] = self.s.get("dg_n", 0) + 1
            wk = self.weak_subject(today_s())
            self.s.setdefault("dungeons", []).append({"id": "dg%d" % self.s["dg_n"], "sub": wk, "unit": "your weak units"})
        self.sfx("dungeon")
        g = self.s["dungeons"][0]
        return "The dungeon is open: %s, %s. It is on your quest list now. Say 'what next'." % (g["sub"], g["unit"])

    def open_castle(self):
        t = today_s()
        if t[:7] in self.s.get("castles", []):
            return "You already cleared this month's Demon Castle."
        if t < self.s["al_start"]:
            return "The System is in standby until %s." % self.s["al_start"]
        self.s.setdefault("castle_open", []).append(t)
        del self.s["castle_open"][:-12]
        self.sfx("dungeon")
        return "The Demon Castle is open. It is on your quest list. " + self.castle_text()

    def need_quests(self, d=None):
        n = len([x for x in self.quests_for(d)[0] if not x["id"].startswith(NONCORE)])      # skill quests never make a day count on their own
        if self.s["mode"] == "light" or self.exam_day(d) or self.light_on(d):
            return min(1, n)
        return min(2, n)

    def plan_text(self, days=7):
        out = []
        for i in range(days):
            d = add_days(today_s(), i)
            date = dt.date.fromisoformat(d)
            qs, tuition = self.quests_for(d)
            if not qs and d < self.s["al_start"]:
                out.append("%s %d %s: standby (the O/L is yours)." % (date.strftime("%a"), date.day, date.strftime("%b")))
                continue
            ex = self.exams_on(d)
            tag = ("EXAM " + exam_subject(ex[0]["name"]) + ". ") if ex else ""
            out.append("%s %d %s: %s%s%s" % (date.strftime("%a"), date.day, date.strftime("%b"), tag,
                                             "tuition day. " if tuition else "",
                                             "; ".join(x["title"] for x in qs)))
        return "\n".join(out)

    def award(self, xp, stat, label, free=False):
        d = self.day()
        g = xp
        if g <= 0:
            return 0
        mm = self.s.setdefault("mp_month", {})
        mm[today_s()[:7]] = mm.get(today_s()[:7], 0) + g
        lv0 = level_of(self.s["xp"])[0]
        if not free:
            d["xp"] += g
        self.s["xp"] += g
        self.s["gold"] = self.s.get("gold", 0) + g
        if stat in self.s["stat_xp"]:
            self.s["stat_xp"][stat] += g
        self.s["log"].insert(0, {"t": int(time.time()), "xp": g, "label": label})
        del self.s["log"][200:]
        _uselog_write({"k": "mp", "xp": g, "label": label[:80], "free": bool(free), "by": "you" if getattr(self, "_depth", 0) else "system"})
        lv1 = level_of(self.s["xp"])[0]
        if lv1 > lv0:
            self.level_up(lv1, lv0)
        return g

    def add_levels(self, n, label):
        """Dungeon results give whole levels (your rule). Returns how many were really added."""
        lvl, rem, nd = level_of(self.s["xp"])
        n = min(int(n), PRO_LEVEL - lvl)
        if n <= 0:
            return 0
        amt = (nd - rem) + sum(need(lvl + k) for k in range(1, n))
        self.award(amt, "intellect", label, free=True)
        return n

    def sfx(self, name):
        self.sfxq.append(name)
        del self.sfxq[:-8]

    def take_sfx(self):
        out, self.sfxq[:] = list(self.sfxq), []
        return out

    def penalize(self, n, label):
        n = min(n, self.s["xp"])
        if n <= 0:
            return 0
        self.s["xp"] -= n
        self.s["gold"] = max(0, self.s.get("gold", 0) - n)
        self.s["log"].insert(0, {"t": int(time.time()), "xp": -n, "label": label})
        del self.s["log"][200:]
        _uselog_write({"k": "penalty", "n": n, "label": label[:80], "by": "you" if getattr(self, "_depth", 0) else "system"})
        return n

    def rewards_text(self):
        lvl = level_of(self.s["xp"])[0]
        out = ["Rewards come at set levels. You are level %d." % lvl]
        for l, r in sorted(REWARDS.items()):
            out.append("%s level %d: %s" % ("[x]" if lvl >= l else "[ ]", l, r))
        return "\n".join(out)

    def shop_lines(self):
        out = [("h", "REWARDS  (level %d)" % level_of(self.s["xp"])[0])]
        lvl = level_of(self.s["xp"])[0]
        for l, r in sorted(REWARDS.items()):
            out.append(("ok" if lvl >= l else "m", "Level %d:  %s" % (l, r)))
        out.append(("m", "The shop is closed. Rewards are given at these levels."))
        return out

    def buy(self, what):
        return "The shop is closed. Rewards come at set levels."

    def s_trial(self):
        """The Professor Trial. S rank is not given for MP. You must show you can face the person who sets the paper."""
        lines, ok = [], True
        for sub in S_SUBJECTS:
            ms = [x["p"] for x in self.s["paper_marks"] if x["s"] == sub][-S_PAPERS:]
            good = len(ms) >= S_PAPERS and sum(ms) / len(ms) >= S_AVG and min(ms) >= S_MIN
            ch = any(c["s"] == sub and c.get("ok") for c in self.s["challenges"])
            ok = ok and good and ch
            lines.append("%s%s: last %d papers %s   challenge %s" % (
                "[x] " if (good and ch) else "[ ] ", sub, S_PAPERS, ("avg %.0f%%" % (sum(ms) / len(ms))) if ms else "none marked yet", "done" if ch else "not yet"))
        return ok, lines

    def rank_t(self, lvl=None):
        lvl = lvl if lvl is not None else level_of(self.s["xp"])[0]
        return rank_of(lvl)

    def trial_text(self):
        ok, lines = self.s_trial()
        return ("PROFESSOR TRIAL (needed for S rank)\nS rank means you could face the person who sets the paper. Levels and aura are not enough. "
                "In every subject: your last %d marked papers must average %d%% or more with none under %d%%, and you must log one challenge: "
                "a real error or unclear question you found in a paper, or a harder question you made yourself and solved. "
                "Say: challenge physics: what you found or made.\n" % (S_PAPERS, S_AVG, S_MIN)) + "\n".join(lines) + (
                "\nTRIAL PASSED. S rank is yours once level and aura agree." if ok else "")

    def level_up(self, lvl, old=None):
        rk = self.rank_t(lvl)[0]
        body = "You reached level %d, rank %s." % (lvl, rk)
        for l in range((old if old is not None else lvl - 1) + 1, lvl + 1):
            if l in REWARDS:
                body += " Reward at level %d: %s. You earned it." % (l, REWARDS[l])
        pool = [i for i in range(len(TIPS)) if i not in self.s["tips"]]
        if pool:
            self.s["tips"].append(pool[0])
            body += " Secret tip unlocked. Say 'tips' to read it."
        self.notify("[SYSTEM] Level up", body, key="lv-%d" % lvl)

    # --- notifications (inbox)
    def notify(self, title, body, urgent=False, key=None):
        if key:
            if key in self.s["sent"]:
                return None
            self.s["sent"].append(key)
            del self.s["sent"][:-400]
        nid = self.new_id()
        self.s["inbox"].append({"id": nid, "t": int(time.time()), "title": title, "body": body,
                                "urgent": urgent, "read": False, "announced": False})
        del self.s["inbox"][:-100]
        _uselog_write({"k": "msg", "title": title[:80], "urgent": bool(urgent), "by": "you" if getattr(self, "_depth", 0) else "system"})
        return nid

    def delete_notice(self, nid):
        self.s["inbox"] = [n for n in self.s["inbox"] if n["id"] != nid]

    def notices_newest_first(self):
        return list(reversed(self.s["inbox"]))

    def inbox_text(self):
        items = self.notices_newest_first()
        if not items:
            return "Your inbox is empty."
        lines = ["%d. %s%s: %s" % (i + 1, "" if n["read"] else "(new) ", n["title"], n["body"][:70])
                 for i, n in enumerate(items[:15])]
        return "System inbox:\n" + "\n".join(lines) + "\nSay 'open 2' to open one."

    def check_resolve_day(self):
        t = today_s()
        done = sum(1 for k, v in self.day()["q"].items() if v and not k.startswith(NONCORE))
        if self.need_quests() and done >= self.need_quests() and t not in self.s["resolve_days"]:
            self.s["resolve_days"].append(t)
            self.s["stat_xp"]["resolve"] += 10
            return " Resolve +1. Today counts."
        return ""

    def stats(self):
        sx = self.s["stat_xp"]
        i, m, c = sx["intellect"] // 100, sx["memory"] // 100, sx["calm"] // 100
        r = len(self.s["resolve_days"])
        skill_sum = sum(self.s["skills"].values())
        return {"intellect": i, "memory": m, "calm": c, "resolve": r,
                "aura": i * 2 + m + c + r + skill_sum // 5}

    def key_state(self):
        since = add_days(today_s(), -6)
        frm = self.s["last_gate"] or "0000-00-00"
        n = sum(1 for d in self.s["resolve_days"] if d >= since and d > frm)
        return n, n >= 5

    def due_reviews(self):
        t = today_s()
        return [m for m in self.s["mistakes"]
                if m["step"] < len(STEPS) and (m.get("due") or add_days(m["created"], STEPS[m["step"]])) <= t]

    def weekly_report(self):
        """The last 7 days from your own records only. Nothing is guessed. The advice lines follow fixed rules, not the AI."""
        since = add_days(today_s(), -6)
        days = [add_days(today_s(), -i) for i in range(6, -1, -1)]
        done_days = [d for d in days if any(self.s["days"].get(d, {}).get("q", {}).values())]
        qdone = sum(sum(1 for v in self.s["days"].get(d, {}).get("q", {}).values() if v) for d in days)
        mp = sum(self.s["days"].get(d, {}).get("xp", 0) for d in days)
        ms = [m for m in self.s["mistakes"] if m["created"] >= since]
        ld = [x for x in self.s.get("ldg_log", []) if x["d"] >= since]
        learned = [x for x in self.s.get("syllabus", []) if x.get("done_on", "") >= since and x["done"]]
        gates = [(cid, s_) for cid, st in self.s.get("course_state", {}).items() for s_ in st.get("scores", []) if isinstance(s_, dict) and s_.get("d", "") >= since]
        if not (done_days or ms or ld or learned or gates):
            return "WEEKLY REPORT (%s to %s)\nNo activity is recorded in the last 7 days, so there is nothing to analyse." % (since, today_s())
        L = ["WEEKLY REPORT (%s to %s)" % (since, today_s()),
             "Days with at least one quest done: %d of 7. Quests done: %d. MP earned: %d." % (len(done_days), qdone, mp),
             "Lessons you finished: %d." % len(learned)]
        if ld:
            L.append("Lesson dungeons: %d tried, %d cleared (90+). Scores: %s." % (len(ld), sum(1 for x in ld if x["score"] >= 90), ", ".join("%g" % x["score"] for x in ld[-6:])))
        if gates:
            L.append("Course gates: " + ", ".join("%g" % s_["s"] for _c, s_ in gates[-5:]) + ".")
        subj = {}
        cats = {}
        for m in ms:
            subj[m["sub"]] = subj.get(m["sub"], 0) + 1
            cats[m["cat"]] = cats.get(m["cat"], 0) + 1
        if ms:
            L.append("Mistakes logged: %d. By subject: %s. By type: %s." % (len(ms), ", ".join("%s %d" % kv for kv in sorted(subj.items(), key=lambda kv: -kv[1])),
                                                                              ", ".join("%s %d" % kv for kv in sorted(cats.items(), key=lambda kv: -kv[1]))))
        due = len(self.due_reviews())
        L.append("Reviews due now: %d." % due)
        adv = []
        if subj:
            top = max(subj.items(), key=lambda kv: kv[1])
            if top[1] >= 3:
                adv.append("Most mistakes are in %s (%d). Give it extra practice and reviews." % top)
        if len(ld) >= 2 and sum(x["score"] for x in ld[-3:]) / len(ld[-3:]) < 90:
            adv.append("Your last dungeon scores are below 90. Revise those lessons before new ones.")
        if due >= 5:
            adv.append("%d reviews are waiting. Do them first." % due)
        if len(done_days) < 4:
            adv.append("You worked on only %d of 7 days. Try to keep a small quest every day." % len(done_days))
        if cats.get("careless", 0) >= 3:
            adv.append("Many careless mistakes. Check signs and arithmetic at the end of each answer.")
        L.append("SYSTEM NOTES (fixed rules, not your rules): " + (" ".join(adv) if adv else "Nothing stands out this week."))
        return "\n".join(L)

    def photo_context(self):
        """What a whiteboard photo belongs to: the question of a running lesson dungeon, or nothing (free check)."""
        run = self.s.get("ldg")
        if run and not run.get("paused"):
            w = next((x for x in self.s["syllabus"] if x["id"] == run["lid"]), None)
            if w and w.get("dg"):
                q = w["dg"]["qs"][run["i"]]
                return {"mode": "dungeon", "lid": run["lid"], "i": run["i"], "q": q["q"], "scheme": q["scheme"], "marks": q["marks"], "title": w["title"], "subject": w["subject"]}
        return {"mode": "free"}

    def next_exam(self):
        t = today_s()
        ex = sorted([e for e in self.s["exams"] if e["date"] >= t], key=lambda e: e["date"])
        return ex[0] if ex else None

    # --- actions (each returns a reply string)
    def day_has(self, qid):
        return any(x["id"] == qid for x in self.quests_for()[0])

    def do_quest(self, qid):
        if self.s["mode"] in ("vacation", "emergency"):
            return "Quests are paused in %s mode. Nothing is lost." % self.s["mode"]
        qs, _ = self.quests_for()
        if not qs and today_s() < self.s["al_start"]:
            return "The System is in standby until %s. The O/L is yours." % self.s["al_start"]
        q = next((x for x in qs if x["id"] == qid), None)
        if not q:
            return "That quest is not on today's list. Today: " + "; ".join(x["title"] for x in qs) + "."
        d = self.day()
        if d["q"].get(qid):
            return "Already done."
        if qid.startswith("gate_"):
            return "A gate is cleared by answering its questions. Accept the gate quest and I will ask them."
        if qid == "paper" or re.match(r"dg\d+$", qid):
            if self.s.get("keys", 0) < 1:
                self.sfx("error")
                return "The dungeon is locked. You need a key. Finish a course to earn one."
            self.s["keys"] -= 1
            self.s["dungeons"] = [g for g in self.s.get("dungeons", []) if g["id"] != qid]
        if qid == "castle":
            self.s.setdefault("castles", []).append(today_s()[:7])
            lv = self.add_levels(1, "Demon Castle cleared")
        d["q"][qid] = 1
        if qid.startswith("merged"):
            self.s["drain"] = None
            self.s["incident"] = None          # the case is closed, a later 3-day miss can open a new one
            self.s["miss"] = {"run": []}
        if qid == "makeup" and self.s["missed_open"]:
            self.s["missed_open"].pop(0)
        act = self.s["active"]
        if act and act["id"] == qid:
            self.s["active"] = None
        g = self.award(q["xp"], q["stat"], q["title"])
        self.s["last_done"] = {"d": today_s(), "id": qid, "xp": g, "title": q["title"]}
        _uselog_write({"k": "quest_done", "id": qid, "mp": g})
        extra = self.check_resolve_day()
        extra += self.skill_why(qid) + self.skill_done(qid)
        if qid == "rec":
            r = self.s["settings"].get("rec")
            if r:
                r["done"] = min(r["total"], r["done"] + q.get("n", 1))
        if q.get("m"):          # memorize items come back after 1, 3, 7 and 14 days as quick recall checks
            self.s["mistakes"].append({"id": self.new_id(), "sub": "Memorize", "cat": "fact", "txt": "Say it from memory: " + q["title"],
                                       "created": today_s(), "step": 0})
            extra += " I will quiz you on it again."
        if self.light_on():
            extra += " Take a short break. Say 'play music' if you want."
        return "%s done. Plus %d MP.%s" % (q["title"], g, extra)

    def do_sleep(self):
        d = self.day()
        if d["sleep"]:
            return "Already logged."
        d["sleep"] = 1
        g = self.award(10, "calm", "Regular sleep")
        return "Good. Plus %d Calm." % g

    @staticmethod
    def _hm_ok(v):
        return bool(re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", v or ""))

    def apply_quiet(self):
        global QUIET_FROM, QUIET_TO
        st = self.s["settings"]
        if self._hm_ok(st.get("quiet_from")) and self._hm_ok(st.get("quiet_to")):
            QUIET_FROM, QUIET_TO = st["quiet_from"], st["quiet_to"]

    def checkin_start(self, k):
        return self.s["settings"].get("checkin_times", {}).get(k) or next(c[1] for c in self.CHECKINS if c[0] == k)

    def settings_view(self):
        st, tm = self.s["settings"], self.times_map()
        return {"al_start": self.s["al_start"], "mode": self.s["mode"], "tuition_days": list(self.s["tuition_days"]),
                "times": {k: tm.get(k, "") for k in QUEST_TIME_IDS}, "quiet_from": QUIET_FROM, "quiet_to": QUIET_TO,
                "checkin": {c[0]: self.checkin_start(c[0]) for c in self.CHECKINS}, "checkin_on": st.get("checkin_on", True),
                "exp_day": st.get("exp_day"), "light": st.get("light", True), "movie_mp": st.get("movie_mp", MOVIE_MP),
                "wake": st.get("wake", "system"), "speak": bool(st.get("speak")), "orb": st.get("orb", True),
                "auto_research": bool(st.get("auto_research")), "gemini_key_set": bool(st.get("gemini_key")), "api_key_set": bool(st.get("api_key"))}

    def settings_apply(self, v):
        """Apply a dict of settings from the Settings window. Bad values are skipped and reported; good ones are kept."""
        st, out = self.s["settings"], []

        def bad(name, why):
            out.append("%s not changed: %s" % (name, why))
        if "al_start" in v and v["al_start"] != self.s["al_start"]:
            try:
                dt.date.fromisoformat(v["al_start"])
                out.append(self.set_start(v["al_start"]))
            except ValueError:
                bad("A/L start", "use a date like 2027-01-04")
        if v.get("mode") in ("normal", "light", "vacation", "emergency") and v["mode"] != self.s["mode"]:
            out.append(self.set_mode(v["mode"]))
        if "tuition_days" in v:
            days = sorted({int(x) for x in v["tuition_days"] if str(x).isdigit() and 0 <= int(x) <= 6})
            if days != self.s["tuition_days"]:
                self.s["tuition_days"] = days
                out.append("Tuition days saved.")
        for k, hm in (v.get("times") or {}).items():
            if k in QUEST_TIME_IDS and hm:
                if self._hm_ok(hm):
                    if hm != self.times_map().get(k):
                        self.s["times"][k] = hm
                        out.append("%s time %s." % (k, hm))
                else:
                    bad(k + " time", "use HH:MM like 16:30")
        qf, qt = v.get("quiet_from", QUIET_FROM), v.get("quiet_to", QUIET_TO)
        if (qf, qt) != (QUIET_FROM, QUIET_TO):
            if self._hm_ok(qf) and self._hm_ok(qt):
                st["quiet_from"], st["quiet_to"] = qf, qt
                self.apply_quiet()
                out.append("Quiet hours %s to %s." % (qf, qt))
            else:
                bad("Quiet hours", "use HH:MM like 20:30")
        for k, hm in (v.get("checkin") or {}).items():
            if k in [c[0] for c in self.CHECKINS] and hm != self.checkin_start(k):
                if self._hm_ok(hm):
                    st.setdefault("checkin_times", {})[k] = hm
                    out.append("Check-in %s at %s." % (k, hm))
                else:
                    bad("Check-in " + k, "use HH:MM")
        for k in ("checkin_on", "light", "speak", "orb", "auto_research"):
            if k in v and bool(v[k]) != bool(st.get(k, k in ("checkin_on", "light", "orb"))):
                st[k] = bool(v[k])
                out.append("%s %s." % (k.replace("_", " ").title(), "on" if v[k] else "off"))
        if "exp_day" in v and v["exp_day"] != st.get("exp_day"):
            if v["exp_day"] is None or (isinstance(v["exp_day"], int) and 0 <= v["exp_day"] <= 6):
                st["exp_day"] = v["exp_day"]
                out.append("Experiment day saved.")
            else:
                bad("Experiment day", "pick a weekday")
        if "movie_mp" in v and v["movie_mp"] != st.get("movie_mp", MOVIE_MP):
            try:
                n = int(v["movie_mp"])
                if n < 0:
                    raise ValueError
                st["movie_mp"] = n
                out.append("Movie goal %d MP a month." % n)
            except (TypeError, ValueError):
                bad("Movie goal", "use a whole number")
        w = (v.get("wake") or "").strip().lower()
        if w and w != st.get("wake", "system"):
            if re.fullmatch(r"[a-z]{3,12}", w):
                st["wake"] = w
                out.append("I now answer to %s." % w.title())
            else:
                bad("Name", "3 to 12 letters")
        for k, key in (("gemini_key", "gemini_key"), ("api_key", "api_key")):
            if (v.get(k) or "").strip():
                st[key] = v[k].strip()
                out.append("%s saved on this phone only." % ("Gemini key" if k == "gemini_key" else "Anthropic key"))
        if v.get("ask_words"):
            st["words_asked"], st["words_later"] = [], ""
            out.append("I will ask you for your command words again.")
        return out or ["Nothing changed."]

    # ---- courses, lessons and gates (your logic: a course ends with a gate, 90% to clear, 3 gates, else learn it again)
    def cstate(self, cid):
        return self.s.setdefault("course_state", {}).setdefault(cid, {"lesson": 0, "tries": 0, "next": "", "scores": [], "done": False, "gate": False})

    def active_course(self, subj):
        pick = COURSE_PACK.get((self.s.get("course_pick") or {}).get(subj, ""))
        if pick and pick["subject"] == subj:
            ps = self.cstate(pick["id"])
            if not ps["done"] and not ps.get("learned"):
                return pick
        cs = sorted([c for c in COURSE_PACK.values() if c["subject"] == subj], key=lambda c: c["number"])
        for c in cs:
            st_ = self.cstate(c["id"])
            if not st_["done"] and not st_.get("learned"):
                return c
        return None

    def course_lesson(self, subj):
        """(course, lesson dict) for the lesson to learn now, or None when there is no course or its gate is open."""
        c = self.active_course(subj)
        if not c:
            return None
        st = self.cstate(c["id"])
        if st["gate"] or st["lesson"] >= len(c["lessons"]):
            return None
        return c, c["lessons"][st["lesson"]]

    # ------------------------------------------------------------ your own syllabus and the AI lesson dungeons
    def own_next(self, subj=None, d=None):
        """Your earliest lesson that is not done and is due (dated today or earlier, or without a date)."""
        d = d or today_s()
        items = [x for x in self.s.get("syllabus", []) if not x["done"] and (not x["date"] or x["date"] <= d) and (subj is None or x["subject"] == subj)]
        items.sort(key=lambda x: (x["date"] or "9999-99-99", x["n"]))
        return items[0] if items else None

    def add_lesson(self, rest):
        """add lesson physics: Newton's laws 2026-12-22 https://link   (date, link and subject are optional)"""
        rest = rest.strip()
        url = ""
        mu = re.search(r"https?://\S+", rest)
        if mu:
            url = mu.group(0)
            rest = (rest[:mu.start()] + " " + rest[mu.end():]).strip()
        date = ""
        md = re.search(r"\b(\d{4}-\d{2}-\d{2})\b", rest)
        if md:
            try:
                dt.date.fromisoformat(md.group(1))
                date = md.group(1)
                rest = (rest[:md.start()] + " " + rest[md.end():]).strip()
            except ValueError:
                return "That date is not real. Use YYYY-MM-DD, for example 2026-12-22."
        else:
            mw = re.search(r"\b(today|tomorrow)\b", rest, re.I)
            if mw:
                date = today_s() if mw.group(1).lower() == "today" else add_days(today_s(), 1)
                rest = (rest[:mw.start()] + " " + rest[mw.end():]).strip()
        rest = re.sub(r"\s+(on|at|for)\s*$", "", rest).strip(" ,;")
        subj = None
        if ":" in rest[:40]:
            head, tail = rest.split(":", 1)
            subj = find_subject(head)
            if subj:
                rest = tail.strip()
        if not subj:
            fw = rest.split(" ", 1)
            sj = find_subject(fw[0]) if fw else None
            if sj and len(fw) > 1:
                subj, rest = sj, fw[1].strip()
        subj = subj or self.day_subject(date or today_s())
        title = rest.strip(" ,;")
        if len(title) < 2:
            return "Tell me the lesson. For example: add lesson physics: Newton's laws 2026-12-22"
        syl = self.s.setdefault("syllabus", [])
        n = max([x["n"] for x in syl] + [0]) + 1
        syl.append({"id": self.new_id(), "n": n, "subject": subj, "title": title[:120], "date": date, "url": url, "done": False, "dg": None})
        return "Lesson %d added: %s, %s%s%s. Say 'my syllabus' to see them all." % (n, subj, title[:60], (", " + date) if date else "", ", with a link" if url else "")

    def remove_lesson(self, rest):
        m = re.search(r"\d+", rest)
        if not m:
            return "Say the number, for example: remove lesson 3. Say 'my syllabus' to see the numbers."
        n = int(m.group(0))
        syl = self.s.get("syllabus", [])
        for x in syl:
            if x["n"] == n:
                syl.remove(x)
                if self.s.get("ldg") and self.s["ldg"].get("lid") == x["id"]:
                    self.s["ldg"] = None
                return "Removed lesson %d: %s." % (n, x["title"][:60])
        return "I have no lesson %d. Say 'my syllabus'." % n

    def own_syllabus_text(self):
        syl = self.s.get("syllabus", [])
        if not syl:
            return "Your syllabus is empty. Add a lesson: add lesson physics: Newton's laws 2026-12-22 (a link is optional)."
        L = ["YOUR SYLLABUS"]
        for x in sorted(syl, key=lambda x: (x["done"], x["date"] or "9999", x["n"]))[:40]:
            dg = x.get("dg")
            st = "DONE, dungeon cleared" if dg and dg.get("cleared") else "done, dungeon waiting" if x["done"] else "to learn"
            L.append("%d. %s | %s | %s | %s" % (x["n"], x["date"] or "no date", x["subject"], x["title"][:60], st))
        return "\n".join(L)

    def ldg_q(self, run):
        lesson = next((x for x in self.s["syllabus"] if x["id"] == run["lid"]), None)
        return lesson["dg"]["qs"][run["i"]]

    def lesson_done(self, arg=""):
        """You finished learning a lesson. Your own lesson: the AI makes its dungeon. A course-pack lesson: the course moves on."""
        subj = self.day_subject(today_s())
        own = None
        m = re.search(r"\d+", arg or "")
        if m:
            own = next((x for x in self.s.get("syllabus", []) if x["n"] == int(m.group(0)) and not x["done"]), None)
            if not own:
                return "I have no open lesson %s. Say 'my syllabus'." % m.group(0)
        else:
            own = self.own_next(subj) or self.own_next(None)
        if own:
            own["done"] = True
            own["done_on"] = today_s()
            early = [x["n"] for x in self.s["syllabus"] if x["subject"] == own["subject"] and not x["done"] and x["n"] < own["n"]]
            warn = (" Note: earlier %s lesson(s) are not done yet: %s. You can go on, but the basics may be missing." % (own["subject"], ", ".join(str(n) for n in early[:6]))) if early else ""
            return "__ldgen__:%s|Lesson done: %s. No MP for learning.%s Making its dungeon now..." % (own["id"], own["title"][:70], warn)
        extra = self.course_lesson_done(subj)
        if extra:
            return "Lesson done. No MP for learning." + extra
        return "I have no lesson to finish. Add one: add lesson physics: Newton's laws"

    def ldg_waiting(self):
        """The oldest finished lesson whose dungeon is not cleared."""
        items = [x for x in self.s.get("syllabus", []) if x["done"] and not (x.get("dg") or {}).get("cleared")]
        items.sort(key=lambda x: (x.get("done_on", ""), x["n"]))
        return items[0] if items else None

    def ldg_command(self):
        """start dungeon: resume a paused one, or start the next waiting one (the AI makes the questions first if it has not yet)."""
        run = self.s.get("ldg")
        if run:
            run["paused"] = False
            return "Dungeon continues. " + self.ldg_ask()
        if self.s.get("gate_run") and not self.s["gate_run"].get("paused"):
            return "A course gate is running. Finish it or say 'pause gate' first."
        w = self.ldg_waiting()
        if not w:
            return "No lesson dungeon is waiting. Finish a lesson first: say 'lesson done'."
        if w.get("dg") and w["dg"].get("qs"):
            return self.ldg_start(w["id"])
        return "__ldgen__:%s|Making the dungeon for: %s ..." % (w["id"], w["title"][:70])

    def ldg_start(self, lid):
        w = next((x for x in self.s["syllabus"] if x["id"] == lid), None)
        if not w or not w.get("dg") or not w["dg"].get("qs"):
            return "That dungeon has no questions yet."
        if self.s.get("gate_run") and not self.s["gate_run"].get("paused"):
            return "The questions are ready, but a course gate is running. Finish it or say 'pause gate', then say 'start dungeon'."
        self.s["ldg"] = {"lid": lid, "i": 0, "phase": "answer", "marks": [], "paused": False}
        self.sfx("dungeon")
        return "DUNGEON: %s (no key needed). Questions are made by AI and can be wrong; say 'bad question' to void one.\n%s" % (w["title"][:70], self.ldg_ask())

    def ldg_ask(self):
        run = self.s["ldg"]
        w = next(x for x in self.s["syllabus"] if x["id"] == run["lid"])
        qs = w["dg"]["qs"]
        q = qs[run["i"]]
        if run["phase"] == "mark":
            return "Marking scheme (AI-written, check it):\n%s\nHow many marks did you earn? (0 to %g). Say 'bad question' if it is wrong." % (q["scheme"], q["marks"])
        return "Question %d of %d (%g marks):\n%s\nWrite your answer, or say 'skip'. Say 'pause dungeon' to leave." % (run["i"] + 1, len(qs), q["marks"], q["q"])

    def ldg_handle(self, text):
        run = self.s["ldg"]
        w = next((x for x in self.s["syllabus"] if x["id"] == run["lid"]), None)
        if not w or not w.get("dg"):
            self.s["ldg"] = None
            return None
        qs = w["dg"]["qs"]
        q = qs[run["i"]]
        low = text.strip().lower()
        if low in ("later", "pause", "pause dungeon", "stop dungeon", "pause gate"):
            run["paused"] = True
            return "The dungeon is paused. Other commands work now. Say 'start dungeon' or 'accept' to continue."
        if low in ("status",):
            return None
        if low in ("check photo", "check my photo", "check my working", "mark my photo", "photo answer"):
            return "__photo__"
        if low in ("bad question", "wrong question", "void question", "void"):
            run["marks"].append(None)
            return self.ldg_next(w, "Question voided: it will not count for or against you.")
        if run["phase"] == "answer":
            if low == "skip":
                run["marks"].append(0.0)
                return self.ldg_next(w, "Skipped. 0 marks.")
            run["phase"] = "mark"
            return self.ldg_ask()
        m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*(?:marks?)?\s*", low)
        if not m:
            return None
        if float(m.group(1)) > q["marks"]:
            return "Say a number from 0 to %g. Say 'pause dungeon' to leave." % q["marks"]
        run["marks"].append(float(m.group(1)))
        return self.ldg_next(w, "Saved %s." % m.group(1))

    def ldg_next(self, w, note):
        run = self.s["ldg"]
        run["i"] += 1
        run["phase"] = "answer"
        if run["i"] < len(w["dg"]["qs"]):
            return note + "\n" + self.ldg_ask()
        return note + "\n" + self.ldg_finish(w)

    def ldg_finish(self, w):
        run = self.s["ldg"]
        self.s["ldg"] = None
        qs, got = w["dg"]["qs"], run["marks"]
        valid = [(a, q) for a, q in zip(got, qs) if a is not None]
        total = sum(q["marks"] for _, q in valid)
        if total <= 0:
            w["dg"] = None
            return "Every question was voided. Nothing counts. Say 'start dungeon' and the AI makes new questions."
        score = sum(a for a, _ in valid) / total * 100.0
        dg = w["dg"]
        dg.setdefault("scores", []).append(round(score, 1))
        self.s.setdefault("ldg_log", []).append({"d": today_s(), "subject": w["subject"], "title": w["title"][:60], "score": round(score, 1)})
        del self.s["ldg_log"][:-200]
        if score >= 90:
            dg["cleared"] = True
            g = self.award(LESSON_DUNGEON_MP, "intellect", "Lesson dungeon cleared: " + w["title"][:60], free=True)
            self.sfx("gate")
            return "DUNGEON CLEARED. %g out of 100. Plus %d MP." % (round(score, 1), g)
        dg["tries"] = dg.get("tries", 0) + 1
        for a, q in valid:
            if a < q["marks"] and sum(1 for m in self.s["mistakes"] if m["created"] == today_s() and m["sub"] == w["subject"]) < 8:
                self.s["mistakes"].append({"id": self.new_id(), "sub": w["subject"], "cat": "concept",
                                           "txt": "Dungeon question lost marks (%s): %s" % (w["title"][:40], q["q"][:90]), "created": today_s(), "step": 0})
        if dg["tries"] >= 3:
            w["done"] = False
            w["dg"] = None
            return "%g out of 100. That is the third fail. Learn the lesson again ('%s'), then say 'lesson done'. New questions will be made." % (round(score, 1), w["title"][:50])
        return "%g out of 100. You need 90. Fail %d of 3. Say 'start dungeon' to try the same questions again." % (round(score, 1), dg["tries"])

    def find_course(self, words):
        """A course from what you typed: 'physics 5', 'pure maths 12', 'applied 2', a part of its title, or its id."""
        w = words.lower().strip()
        subj = find_subject(w)
        mnum = re.search(r"(\d+)", w)
        cs = list(COURSE_PACK.values())
        for c in cs:
            if c["id"].lower() == w:
                return c
        if subj and mnum:
            for c in cs:
                if c["subject"] == subj and c["number"] == int(mnum.group(1)):
                    return c
        if len(w) >= 4:
            hits = [c for c in cs if w in c["title"].lower() and (not subj or c["subject"] == subj)]
            if len(hits) == 1:
                return hits[0]
        return None

    def unlock_course(self, words):
        """You choose which course to learn now. No MP is given for choosing; MP comes when you clear its gate."""
        c = self.find_course(words)
        if not c:
            return "I did not find that course. Say for example: unlock course physics 5, or unlock course pure maths 12. Say 'courses' to see the list."
        st = self.cstate(c["id"])
        if st["done"]:
            return "%s is already cleared." % c["title"]
        self.s.setdefault("course_pick", {})[c["subject"]] = c["id"]
        self.s["course_pick"] = dict(self.s["course_pick"])
        lk = ("" if st["gate"] else " Next lesson: %d of %d, %s." % (min(st["lesson"] + 1, len(c["lessons"])), len(c["lessons"]), c["lessons"][min(st["lesson"], len(c["lessons"]) - 1)]["title"]))
        before = [x for x in sorted((x for x in COURSE_PACK.values() if x["subject"] == c["subject"] and x["number"] < c["number"]), key=lambda x: x["number"])
                  if not (self.cstate(x["id"])["done"] or self.cstate(x["id"]).get("learned"))]
        warn = (" Note: %d earlier course(s) are not finished yet (%s). I only warn you. You decide." % (len(before), ", ".join("%d" % x["number"] for x in before[:6]) + ("..." if len(before) > 6 else ""))) if before else ""
        return "Unlocked: %s (%s). Learning it now gives no MP; clearing its gate gives 100 + %d MP.%s Say 'go to lesson N' to jump to a lesson.%s" % (
            c["title"], c["subject"], LESSON_MP * len(c["lessons"]), lk, warn)

    def goto_lesson(self, n):
        """Jump to lesson N of the course you are on for today's subject. No MP is given."""
        c = self.active_course(self.day_subject(today_s()))
        if not c:
            return "No course is active for today's subject. Say: unlock course physics 5."
        st = self.cstate(c["id"])
        if st["gate"]:
            return "That course's gate is open. Clear the gate first, or say 'pause gate'."
        if not 1 <= n <= len(c["lessons"]):
            return "%s has lessons 1 to %d." % (c["title"], len(c["lessons"]))
        st["lesson"] = n - 1
        return "Now on lesson %d of %d: %s. Say 'open lesson' to watch it." % (n, len(c["lessons"]), c["lessons"][n - 1]["title"])

    def lesson_link(self):
        """(lesson title, web address) of today's lesson from the course pack, or None when the pack gives no link."""
        own = self.own_next(self.day_subject(today_s())) or self.own_next(None)
        if own and own.get("url", "").startswith("http"):
            return "Lesson %d: %s" % (own["n"], own["title"]), own["url"]
        cl = self.course_lesson(self.day_subject(today_s()))
        if not cl:
            return None
        c, l = cl
        url = l.get("url") or c.get("url")
        if not (isinstance(url, str) and url.startswith("http")):
            return None
        return "Course %d, lesson %d: %s" % (c["number"], l["n"], l["title"]), url

    def course_lesson_done(self, subj):
        r = self.course_lesson(subj)
        if not r:
            return ""
        c, l = r
        st = self.cstate(c["id"])
        st["lesson"] += 1
        if st["lesson"] < len(c["lessons"]):
            return " Lesson %d of %d done. Next: %s." % (st["lesson"], len(c["lessons"]), c["lessons"][st["lesson"]]["title"])
        if not c.get("gates"):
            st["learned"] = True
            self.notify("[SYSTEM] Course learned", "You finished all lessons of %s. Its gate is not ready: no past-paper questions with marking schemes are loaded yet." % c["title"], key="learned-" + c["id"])
            return " That was the last lesson. The gate for this course is not ready yet."
        st["gate"], st["next"] = True, today_s()
        self.s["keys"] = self.s.get("keys", 0) + 1
        self.sfx("gate")
        self.sfx("key")
        self.sfx("dungeon")
        self.notify("[SYSTEM] A gate has opened", "You finished the course %s. A KEY is yours. Gate 1 of %d is on your quest list." % (c["title"], len(c["gates"])),
                    urgent=True, key="gate-%s-%d" % (c["id"], st["tries"]))
        return " That was the last lesson. A key is yours and the gate has opened."

    def gate_quests(self, d):
        out = []
        for c in COURSE_PACK.values():
            st = self.cstate(c["id"])
            if st["gate"] and not st["done"] and d >= (st["next"] or d):
                g = c["gates"][min(st["tries"], len(c["gates"]) - 1)]
                out.append({"id": "gate_" + c["id"], "title": "Gate %d of %d (%s, %s): %d marks, pass at 90 (%d min)" % (
                    st["tries"] + 1, len(c["gates"]), c["subject"], c["title"], 100, g.get("minutes", 60)),
                    "xp": 0, "stat": "intellect", "mins": int(g.get("minutes", 60))})
        return out

    def gate_start(self, cid):
        c = COURSE_PACK.get(cid)
        if not c:
            return ""
        st = self.cstate(cid)
        run = self.s.get("gate_run")
        if run and run["cid"] == cid:
            run["paused"] = False
        if not (run and run["cid"] == cid):
            if st["tries"] == 0 and not st.get("key_used"):
                if self.s.get("keys", 0) < 1:
                    self.sfx("error")
                    return " The gate is locked. You need a key."
                self.s["keys"] -= 1
                st["key_used"] = True
            self.s["gate_run"] = {"cid": cid, "i": 0, "tot": 0.0, "phase": "answer", "marks": []}
            self.sfx("dungeon")
        return " " + self.gate_ask()

    def gate_ask(self):
        run = self.s["gate_run"]
        c = COURSE_PACK[run["cid"]]
        qs = c["gates"][min(self.cstate(run["cid"])["tries"], len(c["gates"]) - 1)]["questions"]
        q = qs[run["i"]]
        if run["phase"] == "mark":
            return "Marking scheme:\n%s\nHow many marks did you earn for this question? (0 to %g)" % (q["scheme"], q["marks"])
        return "Question %d of %d (lesson %d, %g marks):\n%s\nWrite your answer, or say 'skip'. Gate active: say 'pause gate' to leave." % (
            run["i"] + 1, len(qs), q["lesson"], q["marks"], q["q"])

    def gate_handle(self, text):
        run = self.s["gate_run"]
        c = COURSE_PACK.get(run["cid"])
        if not c:
            self.s["gate_run"] = None
            return None
        st = self.cstate(run["cid"])
        qs = c["gates"][min(st["tries"], len(c["gates"]) - 1)]["questions"]
        q = qs[run["i"]]
        low = text.strip().lower()
        if low in ("later", "pause", "pause gate", "stop gate"):
            run["paused"] = True
            return "The gate is paused. Other commands work now. Say 'accept' to continue the gate."
        if low in ("status", "gate status"):
            return None
        if low in ("check photo", "check my photo", "check my working", "mark my photo", "photo answer"):
            return "__photo__"
        if run["phase"] == "answer":
            if low == "skip":
                run["marks"].append(0.0)
                return self.gate_next(c, st, qs, q, "Skipped. 0 marks.")
            run["phase"] = "mark"
            return self.gate_ask()
        m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*(?:marks?)?\s*", low)
        if not m:
            return None              # not a mark: it may be a command. handle() says "Say a number" if nothing else understands it
        if float(m.group(1)) > q["marks"]:
            return "Say a number from 0 to %g. Say 'pause gate' to leave." % q["marks"]
        run["marks"].append(float(m.group(1)))
        return self.gate_next(c, st, qs, q, "Saved %s." % m.group(1))

    def gate_next(self, c, st, qs, q, note):
        run = self.s["gate_run"]
        run["i"] += 1
        run["phase"] = "answer"
        if run["i"] < len(qs):
            return note + "\n" + self.gate_ask()
        return note + "\n" + self.gate_finish(c, st, qs)

    def gate_finish(self, c, st, qs):
        run = self.s["gate_run"]
        self.s["gate_run"] = None
        got = run["marks"]
        score = sum(got)
        lessons = len(c["lessons"])
        newest = [(a, q["marks"]) for a, q in zip(got, qs) if q["lesson"] == lessons]
        rel = (sum(a for a, _ in newest) / sum(m for _, m in newest) * 100) if newest else score
        prev = st["scores"][-1] if st["scores"] else self.s.get("gate_last")
        st["scores"].append({"s": round(score, 1), "r": round(rel, 1), "d": today_s()})
        self.s["gate_last"] = {"s": round(score, 1), "r": round(rel, 1)}
        self.day()["q"]["gate_" + c["id"]] = 1
        if self.s["active"] and self.s["active"]["id"] == "gate_" + c["id"]:
            self.s["active"] = None
        for a, q in zip(got, qs):
            if a < q["marks"]:
                les = c["lessons"][q["lesson"] - 1]["title"]
                if sum(1 for m in self.s["mistakes"] if m["created"] == today_s() and m["sub"] == c["subject"]) < 8:
                    self.s["mistakes"].append({"id": self.new_id(), "sub": c["subject"], "cat": "concept",
                                               "txt": "Gate question lost marks (lesson %d, %s): %s" % (q["lesson"], les, q["q"][:90]), "created": today_s(), "step": 0})
        up = ""
        if prev and not self.light_on():
            ps, pr = prev["s"], prev["r"]
            if abs(rel - pr) <= 10:
                self.add_levels(1, "Gate: steady result")
                up += " Level up: your lesson result stayed within 10% of the last gate."
            n = int(max(0.0, score - ps) // 10)
            if n:
                self.add_levels(n, "Gate: higher score")
                up += " Level up x%d: your score rose by %d%% over the last gate." % (n, round(score - ps))
        if score >= 90:
            st["done"], st["gate"] = True, False
            bonus = LESSON_MP * len(c["lessons"])
            g = self.award(100 + bonus, "intellect", "Gate cleared: " + c["title"], free=True)
            self.sfx("gate")
            nxt = self.active_course(c["subject"])
            return "GATE CLEARED. %g out of 100. Plus %d MP (100 for the gate and %d for its %d lessons).%s %s" % (score, g, bonus, len(c["lessons"]), up, ("Next course unlocked: " + nxt["title"]) if nxt else "That was the last course of %s." % c["subject"])
        st["tries"] += 1
        self.sfx("error")
        if st["tries"] >= len(c["gates"]) or st["tries"] >= 3:
            st.update({"tries": 0, "lesson": 0, "gate": False, "next": "", "key_used": False})
            return "Gate failed: %g out of 100. That was your third try, so you must learn the course again from lesson 1.%s" % (score, up)
        st["next"] = add_days(today_s(), 1)
        return "Gate failed: %g out of 100 (pass is 90). Read your notes tonight. A different gate opens on %s. The lost questions are in your mistakes.%s" % (score, st["next"], up)

    def courses_text(self):
        if not COURSE_PACK:
            return ["No courses yet. Put a course file in the packs folder: " + os.path.join(APP_DIR, "packs")]
        out = []
        for subj in SYLLABUS:
            cs = sorted([c for c in COURSE_PACK.values() if c["subject"] == subj], key=lambda c: c["number"])
            if not cs:
                continue
            out.append("== " + subj)
            locked = False
            for c in cs:
                st = self.cstate(c["id"])
                if st.get("learned") and not st["done"]:
                    s_ = "LEARNED, gate not ready yet"
                elif st["done"]:
                    s_ = "CLEARED (best %g)" % max(x["s"] for x in st["scores"])
                elif locked:
                    s_ = "locked"
                elif st["gate"]:
                    s_ = "GATE OPEN, try %d of %d" % (st["tries"] + 1, min(3, len(c["gates"])))
                else:
                    s_ = "lesson %d of %d" % (min(st["lesson"] + 1, len(c["lessons"])), len(c["lessons"]))
                    locked = True
                out.append("Course %d: %s  [%s]" % (c["number"], c["title"], s_))
        out.append("")
        out.append("Keys: %d" % self.s.get("keys", 0))
        return out

    def add_memory(self, text):
        text = (text or "").strip()
        if not text:
            return "Type the fact, formula or equation you want to remember."
        self.s["mistakes"].append({"id": self.new_id(), "sub": "Memory box", "cat": "fact", "txt": text[:300], "created": today_s(), "step": 0})
        return "Saved. I will quiz you after 1, 2, 4, 8, 16 and 32 days."

    def set_mode(self, mode):
        self.s["mode"] = mode
        self.s["mode_log"][today_s()] = mode
        return {"normal": "Normal mode.", "light": "Light day. One quest keeps the day.",
                "vacation": "Vacation declared. No quests. Rest properly.",
                "emergency": "Emergency mode. Only the essentials. No penalties."}[mode]

    @staticmethod
    def same_error(m, subject, cat, text):
        """Same error TYPE: same subject and same kind (careless, fact, concept) with a similar cause, or the very same words."""
        a, b = m["txt"].strip().lower(), text.strip().lower()
        if m["sub"] != subject:
            return False
        if a[:60] == b[:60]:
            return True
        if m.get("cat") != cat:
            return False
        wa = {w for w in re.findall(r"[a-z]+", a) if len(w) > 3}
        wb = {w for w in re.findall(r"[a-z]+", b) if len(w) > 3}
        return len(wa & wb) >= 2 or difflib.SequenceMatcher(None, a, b).ratio() >= 0.6

    def log_mistake(self, subject, cat, text):
        if not text:
            return "Tell me what went wrong and the right answer."
        again = any(self.same_error(m, subject or "Other", cat, text) for m in self.s["mistakes"])
        if again and not self.light_on():
            self.penalize(1, "Repeated mistake")      # your rule: -1 MP for a repeated mistake
        self.s["mistakes"].append({"id": self.new_id(), "sub": subject or "Other", "cat": cat,
                                   "txt": text, "created": today_s(), "step": 0})
        n_today = sum(1 for m in self.s["mistakes"] if m["created"] == today_s())
        g = self.award(5, "intellect", "Mistake logged") if n_today <= 10 else 0
        return "Mistake saved. First review tomorrow. Plus %d MP." % g

    def review_done(self, how=""):
        """how = '' (normal), 'forgot' (back one step, again tomorrow, no MP) or 'easy' (skips one step)."""
        due = self.due_reviews()
        if not due:
            return "Nothing is due for review."
        m = due[0]
        if how == "forgot":
            m["step"] = max(0, m["step"] - 1)
            m["due"] = add_days(today_s(), 1)
            return "Noted: you forgot %s: %s. It comes back tomorrow, one step earlier. No MP. %d more due." % (m["sub"], m["txt"][:40], len(due) - 1)
        m.pop("due", None)
        m["step"] += 2 if how == "easy" else 1
        m["step"] = min(m["step"], len(STEPS))
        g = self.award(10, "memory", "Spaced review")
        left = len(due) - 1
        tail = " This one is retired." if m["step"] >= len(STEPS) else ""
        return "Review done for %s: %s. Plus %d MP.%s %d more due." % (m["sub"], m["txt"][:40], g, tail, left)

    def predict(self, name, pred, out):
        if pred < 0 or pred > out or out <= 0:
            return "The prediction must be between 0 and the total."
        self.s["preds"].append({"id": self.new_id(), "name": name, "pred": pred, "out": out,
                                "actual": None, "date": today_s()})
        g = self.award(5, "intellect", "Prediction locked")
        return "Prediction locked: %s, %d out of %d. Now do the paper. Plus %d MP." % (name, pred, out, g)

    def actual(self, mark):
        open_ = [p for p in self.s["preds"] if p["actual"] is None]
        if not open_:
            return "You have no open prediction. Predict first, then tell me the real mark."
        p = open_[0]
        if mark < 0 or mark > p["out"]:
            return "The mark must be between 0 and %d." % p["out"]
        p["actual"] = mark
        g = self.award(min(round(mark / p["out"] * 100), 60), "intellect", "Mark: " + p["name"])
        gap = mark - p["pred"]
        note = ("You rated yourself higher than the paper did. Check which answers felt right but lost marks."
                if gap < 0 else "You under-rated yourself." if gap > 0 else "Spot on.")
        return "%s: predicted %d, got %d. Gap %+d. %s Plus %d MP." % (p["name"], p["pred"], mark, gap, note, g)

    def add_event(self, kind, name, date, start="", end="", weekly=False):
        """A class, school period or other event with a time. Quests are moved out of its time."""
        kind = (kind or "").lower().strip()
        name = (name or "").strip()
        if not name:
            return "Write a name."
        try:
            dt.date.fromisoformat(date)
        except ValueError:
            return "The date must look like 2026-12-21."
        if kind in ("exam", "test", "project", "competition", "exhibition"):
            return self.add_exam(name, date)
        if not (re.fullmatch(r"\d{2}:\d{2}", start or "") and re.fullmatch(r"\d{2}:\d{2}", end or "") and start < end):
            return "Give a start and an end time like 14:00 and 16:00, start before end."
        ev = self.s.setdefault("events", [])
        ev.append({"id": self.new_id(), "kind": kind or "class", "name": name, "date": date, "from": start, "to": end, "weekly": bool(weekly)})
        del ev[:-300]
        return "Added %s on %s, %s to %s%s." % (name, date, start, end, ", every week" if weekly else "")

    def remove_event(self, eid):
        n = len(self.s.get("events", []))
        self.s["events"] = [e for e in self.s.get("events", []) if e["id"] != eid]
        return "Removed." if len(self.s["events"]) < n else "Not found."

    def events_on(self, d):
        wd = dt.date.fromisoformat(d).weekday()
        return sorted([e for e in self.s.get("events", []) if e["date"] == d or (e["weekly"] and e["date"] <= d and dt.date.fromisoformat(e["date"]).weekday() == wd)],
                      key=lambda e: e["from"])

    def busy_shift(self, d, hm, mins):
        """If a quest at hm would run into a class or event, start it when the event ends."""
        evs = self.events_on(d)
        for _ in range(len(evs) + 1):
            h, m = int(hm[:2]), int(hm[3:])
            end = h * 60 + m + mins
            hit = next((e for e in evs if hm < e["to"] and e["from"] < "%02d:%02d" % (min(end, 1439) // 60, min(end, 1439) % 60)), None)
            if not hit:
                break
            hm = hit["to"]
        return hm

    def add_exam(self, name, date):
        self.s["exams"].append({"id": self.new_id(), "name": name, "date": date})
        return "Added %s on %s." % (name, date)

    def phys(self):
        return self.s.setdefault("phys", {"phase": 1, "tests": {}, "last": {}})

    def phys_quest(self, d):
        if self.diary_on(d) or d < self.s["al_start"]:
            return []
        code = PHYS_DAYS.get(dt.date.fromisoformat(d).weekday())
        if not code:
            return []
        ph = self.phys()["phase"]
        return [{"id": "train", "title": "Training: " + PHYS_TEXT[ph][code], "xp": 20 + 5 * ph, "stat": "resolve", "mins": 60, "m": False, "pri": False}]

    def phys_level(self, skill, a, b=None):
        """Level (0 to 5) a test result earns. a = reps or seconds or km; b = minutes for running."""
        if skill == "Running and cardio endurance":
            km, mins = a, b or 0
            return 5 if km >= 10 and mins and mins <= 50 else 4 if km >= 10 else 3 if km >= 5 and mins and mins <= 28 else 2 if km >= 5 else 1 if mins >= 20 or km >= 2 else 0
        if skill == "Squats":
            return 0       # handled in phys_test: air squats and pistols
        return sum(1 for x in PHYS_LEVELS[skill] if a >= x)

    def phys_test(self, text):
        t = text.lower().strip()
        nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", t)]
        word = next((w for w in sorted(PHYS_WORDS, key=len, reverse=True) if re.search(r"\b" + w + r"\b", t)), None)
        if not word or not nums:
            return "Say the test and your result, for example: test push ups 25, test plank 90, test running 5 km 27 min."
        skill = PHYS_WORDS[word]
        ph = self.phys()
        if ph["last"].get(word) and ph["last"][word] > add_days(today_s(), -14):
            return "You tested %s on %s. Test it again after 14 days." % (word, ph["last"][word])
        if skill == "Running and cardio endurance":
            lv = self.phys_level(skill, nums[0], nums[1] if len(nums) > 1 else None)
        elif skill == "Squats":
            lv = (1 if nums[0] >= 30 else 0) + (1 if nums[0] >= 50 else 0) if word == "squats" else (3 if nums[0] >= 1 else 0) + (1 if nums[0] >= 5 else 0) + (1 if nums[0] >= 10 else 0)
        else:
            lv = self.phys_level(skill, nums[0])
        ph["last"][word] = today_s()
        sk = next(x for x in all_skills(self.s) if x["name"] == skill)
        old = self.s["skills"].get(sk["id"], 0)
        ph["tests"][skill] = max(ph["tests"].get(skill, 0), lv)
        msg = "%s test counted." % skill
        if lv > old:
            self.s["skills"][sk["id"]] = lv
            g = self.award(20 * (lv - old), "resolve", "Test: " + skill, free=True)
            msg += " %s is now %s (%d of 5). Plus %d MP." % (skill, LEVEL_NAMES[lv], lv, g)
        else:
            msg += " Your level stays %s (%d of 5)." % (LEVEL_NAMES[old], old)
        t_ = ph["tests"]
        new = 3 if all(t_.get(k, 0) >= 3 for k in ("Push ups", "Pull ups", "Squats", "Running and cardio endurance")) else \
            2 if all(t_.get(k, 0) >= 2 for k in ("Push ups", "Pull ups", "Running and cardio endurance")) else 1
        if new > ph["phase"]:
            ph["phase"] = new
            self.notify("[SYSTEM] Training phase up", "You passed the tests. Training phase %d begins. The workouts are harder now." % new, urgent=True, key="ph-%d" % new)
            msg += " Training phase %d begins." % new
        return msg

    def phys_text(self):
        ph = self.phys()
        lines = ["TRAINING PLAN. Phase %d of 3. You move up by passing tests, not by date." % ph["phase"]]
        names = "Mon Tue Wed Thu Fri Sat".split()
        for i, nm in enumerate(names):
            lines.append("%s: %s" % (nm, PHYS_TEXT[ph["phase"]][PHYS_DAYS[i]]))
        lines.append("Sun: rest.")
        lines.append("Test day is the last Sunday of the month. The System asks you the results one by one. "
                     "Levels: push ups 10, 20, 35, 50, 70. Pull ups 1, 5, 10, 15, 20. Plank 60, 120, 180, 240, 300 seconds. "
                     "Dead hang 30, 60, 90, 120, 180 seconds.")
        lines.append("Phase 2 needs level 2 in push ups, pull ups and running. Phase 3 needs level 3 in those and squats.")
        return "\n".join(lines)

    def skill_picks(self, d):
        """The 3 skills for day d: lowest level first, then least practised, three different branches."""
        sq = self.s.setdefault("skillq", {"n": {}, "last": {}, "picks": {}})
        if d in sq["picks"]:
            return sq["picks"][d]
        sk = all_skills(self.s)
        lv = self.s["skills"]
        pool = [x for x in sk if lv.get(x["id"], 0) < 5] or list(sk)
        pool.sort(key=lambda x: (lv.get(x["id"], 0), sq["n"].get(x["id"], 0), sq["last"].get(x["id"], ""), x["id"]))
        picks, used = [], set()
        foc = [x for x in pool if x["id"] in self.s["focus"]]
        for x in foc[:1] + pool:
            b = x.get("branch", "Custom")
            if b in used or x["id"] in picks:
                continue
            picks.append(x["id"])
            used.add(b)
            if len(picks) == 3:
                break
        if d <= today_s():
            sq["picks"][d] = picks
            for k in sorted(sq["picks"])[:-10]:
                del sq["picks"][k]
        return picks

    def skill_quests(self, d):
        if self.diary_on(d) or d < self.s["al_start"]:
            return []
        byid = {x["id"]: x for x in all_skills(self.s)}
        out = []
        for i, sid in enumerate(self.skill_picks(d)):
            x = byid.get(sid)
            if not x:
                continue
            v = self.s["skills"].get(sid, 0)
            out.append({"id": "sk%d" % (i + 1), "title": "Skill: %s (%s)" % (x["name"], LEVEL_NAMES[v]), "xp": skill_mp(v),
                        "stat": SKILL_STAT.get(x.get("branch"), "resolve"), "mins": SKILL_MINS, "m": False, "pri": False})
        return out

    def skill_pick_of(self, qid):
        m = re.match(r"sk([123])$", qid)
        if not m:
            return None
        picks = self.skill_picks(today_s())
        i = int(m.group(1)) - 1
        if i >= len(picks):
            return None
        sid = picks[i]
        name = next((x["name"] for x in all_skills(self.s) if x["id"] == sid), sid)
        return name, self.s["skills"].get(sid, 0)

    def skill_brief(self, qid):
        r = self.skill_pick_of(qid)
        if not r:
            return ""
        name, v = r
        sk, tr = pack_skill(name), pack_tier(name, v)
        if not tr:
            return ""
        out = "\nYour task: %s\nCheck yourself: %s" % (tr["task"], tr["check"])
        if sk.get("how"):
            out += "\nHow to do it right:\n" + "\n".join("%d. %s" % (i + 1, h) for i, h in enumerate(sk["how"]))
        if sk.get("mistakes"):
            out += "\nAvoid: " + " | ".join(sk["mistakes"])
        return out

    def skill_why(self, qid):
        r = self.skill_pick_of(qid)
        if not r:
            return ""
        sk = pack_skill(r[0])
        return (" Why it matters: " + sk["why"]) if sk and sk.get("why") else ""

    def skill_done(self, qid):
        m = re.match(r"sk([123])$", qid)
        if not m:
            return ""
        picks = self.skill_picks(today_s())
        i = int(m.group(1)) - 1
        if i >= len(picks):
            return ""
        sid = picks[i]
        sq = self.s["skillq"]
        name = next((x["name"] for x in all_skills(self.s) if x["id"] == sid), sid)
        v = self.s["skills"].get(sid, 0)
        sq["last"][sid] = today_s()
        if v >= 5:
            return ""
        if name in PHYS_LEVELS or name in ("Squats", "Running and cardio endurance"):
            sq["n"][sid] = sq["n"].get(sid, 0) + 1
            return " Practice counted. This skill rises by the real test on test day."
        n = sq["n"].get(sid, 0) + 1
        if n >= skill_need(v):
            self.s["skills"][sid] = v + 1
            sq["n"][sid] = 0
            return " %s is now %s (%d of 5)." % (name, LEVEL_NAMES[v + 1], v + 1)
        sq["n"][sid] = n
        return " %s: %d of %d to the next level." % (name, n, skill_need(v))

    def skill_change(self, name, delta=None, focus=False):
        sk = all_skills(self.s)
        names = [x["name"].lower() for x in sk]
        match = difflib.get_close_matches(name.lower(), names, n=1, cutoff=0.6)
        if not match:
            hits = [x for x in sk if name.lower() in x["name"].lower()]
            if not hits:
                return "I could not find a skill called %s." % name
            target = hits[0]
        else:
            target = sk[names.index(match[0])]
        if focus:
            f = self.s["focus"]
            if target["id"] in f:
                f.remove(target["id"])
                return "Removed %s from focus." % target["name"]
            if len(f) >= 3:
                return "Three focus skills at most. Remove one first."
            f.append(target["id"])
            return "%s is now a focus skill." % target["name"]
        if delta is None:
            return "Say: skill up %s, skill down %s, or focus %s." % (target["name"], target["name"], target["name"])
        v = max(0, min(5, self.s["skills"].get(target["id"], 0) + delta))
        self.s["skills"][target["id"]] = v
        return "%s is now %s (%d of 5)." % (target["name"], LEVEL_NAMES[v], v)

    def gate_info(self):
        lvl = level_of(self.s["xp"])[0]
        rk = self.rank_t(lvl)[0]
        name, task, skill = GATES[rk]
        n, ok = self.key_state()
        return "%s (rank %s gate). Key: %s. Task: %s Reward: +50 MP and the skill %s goes up one." % (
            name, rk, "earned" if ok else "%d of 5 days" % n, task, skill)

    def gate_cleared(self):
        n, ok = self.key_state()
        if not ok:
            return "You have no key yet. %d of 5 active days this week." % n
        lvl = level_of(self.s["xp"])[0]
        rk = self.rank_t(lvl)[0]
        name, task, skill = GATES[rk]
        self.s["last_gate"] = today_s()
        self.s["gates"] += 1
        g = self.award(50, "intellect", "Gate cleared: " + name, free=True)
        up = self.skill_change(skill, +1)
        return "%s cleared. Plus %d MP. %s" % (name, g, up)

    def unit_done(self, subj):
        subj = subj or self.day_subject(today_s())
        if subj not in SYLLABUS:
            return "Say which: Pure Maths, Applied Maths, Physics or Chemistry."
        name, i, n = self.current_unit(subj)
        if i >= n:
            return "%s is finished. Hunt past papers now." % subj
        self.s["units"][subj] = i + 1
        g = self.award(30, "intellect", "Unit done: %s, %s" % (subj, name))
        nxt = self.current_unit(subj)[0]
        self.s["keys"] = self.s.get("keys", 0) + 1
        self.s["dg_n"] = self.s.get("dg_n", 0) + 1
        self.s.setdefault("dungeons", []).append({"id": "dg%d" % self.s["dg_n"], "sub": subj, "unit": name})
        self.sfx("gate")
        self.sfx("key")
        self.sfx("dungeon")
        self.notify("[SYSTEM] Dungeon opened", "You cleared the course %s. A dungeon opened: past-paper questions on %s. "
                    "It needs your key. It will appear in your quests." % (name, name), urgent=True, key="dg-%d" % self.s["dg_n"])
        return "%s, %s finished. A KEY is yours (keys: %d). The next course unlocks. Plus %d MP. Next unit: %s. Now hunt a past paper that has this unit, and log what you lose." % (subj, name, self.s["keys"], g, nxt)

    def set_tuition(self, text):
        days = sorted({DAYS3[k] for k in DAYS3 if re.search(r"\b" + k, text)})
        self.s["tuition_days"] = days
        names = ", ".join(k.title() for k, v in DAYS3.items() if v in days) or "none"
        return "Tuition days set: %s. Those days get lighter quests." % names

    def set_no_school(self, d):
        if d not in self.s["no_school"]:
            self.s["no_school"].append(d)
        return "No school on %s. A second learn block is added." % d

    def set_start(self, d):
        self.s["al_start"] = d
        return "A/L start set to %s. Before that day the System stays in standby." % d

    def syllabus_text(self):
        out = []
        for subj, units in SYLLABUS.items():
            name, i, n = self.current_unit(subj)
            done = sum(p for _, p in units[:i])
            tot = sum(p for _, p in units)
            out.append("%s: unit %d of %d, %s. %d%% of the periods done." % (subj, min(i + 1, n), n, name, round(done * 100 / tot)))
        return "\n".join(out)

    def apply_marking(self, data):
        qs = [q for q in data.get("questions", []) if isinstance(q, dict)]
        try:
            tot = sum(float(q.get("awarded", 0)) for q in qs)
            out = sum(float(q.get("out_of", 0)) for q in qs)
        except (TypeError, ValueError):
            return "I could not read the marks. Try again."
        if out <= 0:
            return "I found no marks to count. Check that the scheme and the photos are clear."
        subj = data.get("subject") if data.get("subject") in SYLLABUS else (find_subject(str(data.get("unit", ""))) or "Other")
        unit = str(data.get("unit", ""))[:40]
        pct = tot / out * 100
        prev_all = self.s["paper_marks"][-1]["p"] if self.s["paper_marks"] else None
        self.s["paper_marks"].append({"d": today_s(), "s": subj, "p": round(pct, 1)})
        del self.s["paper_marks"][:-80]
        lv_txt = ""
        if prev_all is not None and subj != "Other":      # your rule: steady (within 10%) = +1 level, every 10% above the last dungeon = +1
            gain = int(max(0.0, pct - prev_all) // 10) + (1 if abs(pct - prev_all) <= 10 else 0)
            if gain and not self.light_on():
                got = self.add_levels(gain, "Dungeon cleared: " + (unit or subj))
                if got:
                    lv_txt = " Dungeon result: %+.0f%% against the last one, so +%d level%s." % (pct - prev_all, got, "" if got == 1 else "s")
        g = self.award(min(round(pct * 0.6), 60), "intellect", "Marked: " + (unit or subj))
        gap = ""
        op = [p for p in self.s["preds"] if p["actual"] is None]
        if op and op[0]["out"] == round(out):
            op[0]["actual"] = round(tot)
            gap = " Your guess was %d, so the gap is %+d." % (op[0]["pred"], round(tot) - op[0]["pred"])
        logged = 0
        for q in qs:
            if float(q.get("awarded", 0)) < float(q.get("out_of", 0)) and logged < 8:
                cat = q.get("cause") if q.get("cause") in ("careless", "fact", "concept") else "careless"
                self.log_mistake(subj, cat, "Q%s: %s" % (q.get("q", "?"), str(q.get("reason", ""))[:120]))
                logged += 1
        msg = "Marked: %s out of %s (%.0f%%). Plus %d MP.%s %d lost marks saved as mistakes." % (
            ("%g" % tot), ("%g" % out), pct, g, gap, logged)
        if data.get("unreadable"):
            msg += " I could not read: %s." % ", ".join(str(x) for x in data["unreadable"][:6])
        if data.get("advice"):
            msg += " " + str(data["advice"])[:200]
        return msg + lv_txt + " The AI can be wrong: check the questions it marked down against the scheme."

    # --- background scan (the app calls this every 30 seconds)
    def times_map(self):
        t = dict(DEFAULT_TIMES)
        t.update(self.s["times"])
        return t

    def uselog_window(self):
        a = self.s.get("al_start") or ""
        if a and self.s["settings"].get("uselog_on", True):
            USELOG_WIN[0], USELOG_WIN[1] = a, add_days(a, 6)
        else:
            USELOG_WIN[0] = USELOG_WIN[1] = ""

    def _crash_recent(self, hours=24):
        """Errors in crash.log in the last N hours -> {where: count}."""
        out = {}
        try:
            path = os.path.join(APP_DIR, "crash.log")
            with open(path, "rb") as f:
                f.seek(0, 2)
                f.seek(max(0, f.tell() - 300000))
                lines = f.read().decode("utf-8", "ignore").splitlines()
            limit = time.time() - hours * 3600
            for ln in lines:
                m = re.match(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)(?: \[(.+)\])?$", ln)
                if m and time.mktime(time.strptime(m.group(1), "%Y-%m-%d %H:%M:%S")) >= limit:
                    w = m.group(2) or "app"
                    out[w] = out.get(w, 0) + 1
        except OSError:
            pass
        return out

    def _next_checkin(self, d, hm):
        if self.s["mode"] != "normal" or not self.s["settings"].get("checkin_on", True) or d < self.start_eff():
            return "off (mode %s)" % self.s["mode"] if self.s["mode"] != "normal" else "off"
        c = self.s.get("checkin", {})
        done = c.get("done", {}) if c.get("d") == d else {}
        rows = []
        for k, t0d, t1d, q, _ in self.CHECKINS:
            t0 = self.checkin_start(k)
            w = int(t1d[:2]) * 60 + int(t1d[3:]) - (int(t0d[:2]) * 60 + int(t0d[3:]))
            e_ = min(1439, int(t0[:2]) * 60 + int(t0[3:]) + w)
            rows.append((t0, "%02d:%02d" % (e_ // 60, e_ % 60), k))
        for t0, t1, k in sorted(rows):
            if k not in done and hm <= t1:
                return "%s at %s%s" % (k, t0, " (open now)" if t0 <= hm else "")
        return "%s tomorrow at %s" % (sorted(rows)[0][2], sorted(rows)[0][0])

    def health_text(self):
        d, hm = today_s(), time.strftime("%H:%M")
        L = ["SYSTEM HEALTH  (%s %s)" % (d, hm)]
        si = SAVE_INFO
        try:
            mt = os.path.getmtime(STATE_FILE)
            mts = time.strftime("%Y-%m-%d %H:%M", time.localtime(mt))
        except OSError:
            mts = "no file yet"
        L.append("Saving: last save in this session %s (%s). state.json last written %s." % (
            time.strftime("%H:%M", time.localtime(si["t"])) if si["t"] else "not yet", "worked" if si["ok"] else ("FAILED: " + si["err"] if si["ok"] is False else "no save yet"), mts))
        good = [pth for pth in _backup_files() if _read_state(pth) is not None]
        L.append("Backups: %d good (%d daily, %d weekly). secrets.json: %s." % (
            len(good), sum(1 for x in good if x.endswith(".bak")), sum(1 for x in good if x.endswith(".wkly")),
            "present" if os.path.exists(secrets_path()) else "missing"))
        er = self._crash_recent(24)
        L.append("Errors in the last 24 hours: %s." % (", ".join("%s x%d" % kv for kv in sorted(er.items())) if er else "none"))
        qs = self.quests_for(d)[0]
        rec = self.day(d)
        if qs:
            L.append("Today's quests (%d done of %d):" % (sum(1 for q in qs if rec["q"].get(q["id"])), len(qs)))
            for q in qs:
                L.append("  [%s] %s (%s min)" % ("x" if rec["q"].get(q["id"]) else (" " if not rec.get("ref", {}).get(q["id"]) else "refused"), q["title"][:60], q.get("mins", "?")))
        else:
            L.append("Today's quests: none (%s)." % ("standby until %s" % self.s["al_start"] if d < self.s["al_start"] else "mode " + self.s["mode"]))
        lvl = level_of(self.s["xp"])[0]
        L.append("MP: %d today, %d total, level %d%s." % (rec.get("xp", 0), self.s["xp"], lvl, " (light mode: no penalties)" if self.light_on(d) else ""))
        opens = []
        for cid, st in self.s.get("course_state", {}).items():
            if st.get("gate") and not st.get("done"):
                c = COURSE_PACK.get(cid)
                opens.append(c["title"] if c else cid)
        L.append("Keys: %d. Open gates: %s%s." % (self.s.get("keys", 0), ", ".join(opens) or "none", " (a gate is running now)" if self.s.get("gate_run") else ""))
        L.append("Mistakes due for review today: %d." % len(self.due_reviews()))
        L.append("Voice and phone link: not in the Android app.")
        L.append("Next check-in: %s." % self._next_checkin(d, hm))
        if USELOG_WIN[0]:
            L.append("7-day log: on, %s to %s." % (USELOG_WIN[0], USELOG_WIN[1]))
        return "\n".join(L)

    def uselog_report(self, d):
        """Written once, the day after the 7-day window: facts from uselog.jsonl and crash.log, ranked by how much they hurt."""
        recs = []
        try:
            with open(os.path.join(APP_DIR, "uselog.jsonl"), encoding="utf-8") as f:
                for ln in f:
                    try:
                        recs.append(json.loads(ln))
                    except ValueError:
                        pass
        except OSError:
            pass
        a, b = USELOG_WIN
        cmds = [r for r in recs if r["k"] == "cmd"]
        unk = [r for r in cmds if r.get("unknown")]
        done = [r for r in recs if r["k"] == "quest_done"]
        mp_in = sum(r["xp"] for r in recs if r["k"] == "mp")
        pens = [r for r in recs if r["k"] == "penalty"]
        errs = [r for r in recs if r["k"] == "error"]
        msgs = [r for r in recs if r["k"] == "msg" and r.get("by") == "system"]
        sys_mp = [r for r in recs if r["k"] in ("mp", "penalty") and r.get("by") == "system"]
        days = sorted({r["d"] for r in recs})
        L = ["THE SYSTEM: FIRST 7 DAYS (%s to %s)" % (a, b), "These are facts from the log. I cannot judge what surprised YOU; read the last section and tell me.", ""]
        L.append("WHAT HURT, WORST FIRST")
        n = 0
        if errs:
            n += 1
            L.append("%d. Errors: %d (in %s). Worst: %s" % (n, len(errs), ", ".join(sorted({r['where'] for r in errs})), errs[0].get("msg", "")))
        if pens:
            n += 1
            tot = sum(r["n"] for r in pens)
            L.append("%d. MP lost: %d in %d penalties: %s" % (n, tot, len(pens), "; ".join(sorted({r['label'] for r in pens}))[:200]))
        if unk:
            n += 1
            L.append("%d. Commands the System did not understand: %d of %d. Examples: %s" % (n, len(unk), len(cmds), " | ".join(r["text"] for r in unk[:6])))
        if msgs:
            n += 1
            per = len(msgs) / float(max(1, len(days)))
            L.append("%d. System messages sent by itself: %d (about %.0f a day)." % (n, len(msgs), per))
        if not n:
            L.append("Nothing hurt in the log.")
        L += ["", "WHAT WORKED",
              "- Days the System was used: %d (%s)." % (len(days), ", ".join(days)),
              "- Quests finished: %d, which gave %d MP in total (all MP given: %d)." % (len(done), sum(r["mp"] for r in done), mp_in),
              "- Commands you said or typed: %d, understood: %d." % (len(cmds), len(cmds) - len(unk)),
              "", "THINGS THE SYSTEM DID WITHOUT YOU ASKING (read these and tell me which surprised you)"]
        seen = {}
        for r in msgs:
            seen[r["title"]] = seen.get(r["title"], 0) + 1
        L += ["- %s x%d" % kv for kv in sorted(seen.items(), key=lambda kv: -kv[1])[:12]] or ["- no messages"]
        L += ["- MP changes made by the System itself: %s" % ("; ".join("%s %+d" % (r.get("label", ""), r.get("xp", -r.get("n", 0))) for r in sys_mp[:10]) or "none")]
        path = os.path.join(APP_DIR, "week1_report.txt")
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write("\n".join(L) + "\n")
        except OSError:
            path = "(could not write the file)"
        self.s["uselog_report"] = d
        self.notify("[SYSTEM] First 7 days report", "Your 7-day report is ready: %s. It has %d errors, %d penalties and %d commands I did not understand. Send the file to Claude." % (path, len(errs), len(pens), len(unk)), key="uselog-report")

    def scan(self, now=None):
        now = now or dt.datetime.now()
        d, hm = now.date().isoformat(), now.strftime("%H:%M")
        with self.lock:
            n0 = len(self.s["inbox"])
            if self.pack_rep and self.pack_sig != "done":
                self.pack_sig = "done"
                self.notify("Skills pack", "; ".join(self.pack_rep[:6]))
            if not self.s["first_open"]:
                self.s["first_open"] = d
            self.s["mode_log"][d] = self.s["mode"]
            for k in sorted(self.s["mode_log"])[:-60]:
                del self.s["mode_log"][k]
            self.uselog_window()
            if USELOG_WIN[1] and d > USELOG_WIN[1] and not self.s.get("uselog_report"):
                self.uselog_report(d)
            self.settle(d)
            cy = self.s["settings"].get("carry")
            if cy:
                self.s["settings"]["carry"] = [c for c in cy if c["d"] >= add_days(d, -6)]      # settled days are never read again
            self.monthly_check(d)
            self.phys_alert(d, hm)
            self.exam_alerts(d)
            self.brief(d, hm)
            self.setup_tick(d, hm)
            self.incident_tick(d, hm, now.timestamp())
            self.checkin_tick(d, hm, now.timestamp())
            self.quest_alerts(d, hm, now.timestamp())
            self.finish_active(now.timestamp())
            return len(self.s["inbox"]) - n0

    def settle(self, today):
        y = add_days(today, -1)
        start = max(self.start_eff(), self.s["first_open"] or today)
        d = add_days(max(self.s["settled"] or "0000-00-00", add_days(y, -3)), 1)
        while d <= y:
            if d >= start:
                self.settle_day(d)
            d = add_days(d, 1)
        self.s["settled"] = y

    CARRY_DAY_MINS = 90      # one carried item per task name per day, never more than 90 minutes

    def _carry_add(self, carry, item):
        """Add carried work to a day. The same task on the same day is merged, so the backlog can never grow without limit."""
        base = re.sub(r"\s*\((?:moved|part \d/\d)\)", "", item["title"])
        for c in carry:
            if c["d"] == item["d"] and re.sub(r"\s*\((?:moved|part \d/\d)\)", "", c["title"]) == base and not c["id"].startswith("merged") and not item["id"].startswith("merged"):
                c["mins"] = min(self.CARRY_DAY_MINS, int(c["mins"]) + int(item["mins"]))
                c["xp"] = int(c["xp"]) + int(item["xp"])
                return
        for _ in range(30):      # a day holds at most 120 minutes of carried work, the rest waits for a lighter day
            if sum(int(c["mins"]) for c in carry if c["d"] == item["d"]) + int(item["mins"]) <= 120:
                carry.append(item)
                return
            item["d"] = add_days(item["d"], 1)
        self.notify("[SYSTEM] Backlog is full", "Thirty days of missed work are already waiting. New missed work is not added. "
                    "Clear your backlog first.", urgent=True, key="cf-" + today_s())

    def split_work(self, items, d, days=5):
        """Your rule: missed work is split equally over the next 5 days."""
        carry = self.s["settings"].setdefault("carry", [])
        items = [x for x in items if not re.match(r"sk\d$", x["id"])]      # a 10-minute skill quest is not split, the miss still counts
        for x in items:
            if "(part " in x["title"] or x["id"].startswith("merged"):      # an unfinished part just moves to tomorrow, it is not split again
                nid = re.sub(r"n+$", "", x["id"]) + "n"      # one stable id, it never grows longer
                if not any(c["id"] == nid and c["d"] == add_days(d, 1) for c in carry):
                    self._carry_add(carry, {"id": nid, "d": add_days(d, 1), "title": x["title"], "xp": x.get("xp", 5), "stat": x.get("stat", "intellect"),
                                            "mins": x.get("mins", 10), "m": False, "pri": bool(x.get("pri")), "src": d})
                continue
            part = max(5, -(-int(x.get("mins") or 20) // days))
            base = re.sub(r"\s*\((?:moved|part \d/\d)\)", "", x["title"])
            for k in range(1, days + 1):
                cid = "p%s_%s_%d" % (x["id"], d[5:], k)
                if not any(c["id"] == cid for c in carry):
                    self._carry_add(carry, {"id": cid, "d": add_days(d, k), "title": "%s (part %d/%d)" % (base, k, days),
                                            "xp": max(2, int(x.get("xp", 10)) // days), "stat": x.get("stat", "intellect"), "mins": part,
                                            "m": False, "pri": bool(x.get("pri")), "src": d})
        del carry[:-800]

    def settle_day(self, d):
        mode = self.s["mode_log"].get(d, "normal")
        if mode in ("vacation", "emergency") or self.s["days"].get(d, {}).get("pass") or self.light_on(d):
            return          # light period (until the O/L ends): the System is gentle, nothing is taken away
        qs, _ = self.quests_for(d, makeup=False)
        if not qs:
            return
        rec = self.s["days"].get(d, {"q": {}})
        refused = rec.get("ref", {})
        undone = [x for x in qs if not rec["q"].get(x["id"])]
        miss = self.s.setdefault("miss", {"run": []})
        if not undone:
            miss["run"] = []
            return
        if mode == "light" or self.exam_day(d):
            if len(undone) < len(qs):
                miss["run"] = []
                return
        fresh = [x for x in undone if x["id"] not in refused]
        lost = 0
        if fresh:
            lost = self.penalize(10, "Missed daily quest " + d)      # refused work was already charged and split when you refused
            self.split_work(fresh, d, 5)
            self.sfx("error")
        miss["run"] = (miss.get("run", []) + [d]) if len(undone) == len(qs) else []
        inc = self.s.get("incident")
        body = "%s: %d MP lost. Missed: %s. The work is split equally over the next 5 days." % (d, lost, "; ".join(x["title"] for x in undone))
        if len(miss["run"]) >= 3 and not inc:
            self.s["incident"] = {"days": miss["run"][-3:], "opened": today_s(), "open": True}
            body += (" You missed 3 days in a row. Tell me what happened and give evidence: say  evidence  and then your reason. "
                     "If it is proved, you are relieved. If not by tomorrow night, all the work becomes one quest and you lose 1 MP every hour until it is done.")
        if lost or undone:
            self.notify("[SYSTEM] Penalty", body, urgent=True, key="pen-" + d)

    def judge_incident(self, text):
        inc = self.s.get("incident")
        if not inc or not inc.get("open"):
            return "There is no missed-days case open."
        text = text.strip()
        if len(text.split()) < 4:
            return "Give me more: what happened, and your evidence. Say: evidence and then the details."
        ok = False
        try:
            good, ans, _ = llm(self.s, "A student missed 3 days of study quests. Their reason and evidence: \"%s\". "
                               "Reply with exactly ACCEPT if it is a real, believable reason (illness, family emergency, power or network failure, travel, exams) "
                               "backed by some evidence, otherwise REJECT." % text[:600], max_tokens=20)
            if good:
                ok = "ACCEPT" in ans.upper()
            else:
                raise RuntimeError
        except Exception:
            ok = bool(re.search(r"\b(sick|ill|fever|hospital|doctor|funeral|death|accident|flood|power cut|emergency|travel|exam|no internet)\b", text.lower())) and len(text.split()) >= 8
        if ok:
            self.s["incident"] = None
            self.s["miss"] = {"run": []}
            return "Evidence accepted. You are relieved. Nothing more is taken. Return to your quests."
        return "I do not accept that as proof. Show better evidence before tomorrow night, or the work merges into one quest and MP drains."

    def incident_tick(self, d, hm, ts):
        """Not proved by the end of the next day: merge the work into one quest and drain 1 MP per hour until it is done."""
        inc = self.s.get("incident")
        if inc and inc.get("open") and d > inc["opened"] and hm >= "20:00":
            carry = self.s["settings"].setdefault("carry", [])
            mine = [c for c in carry if c.get("src") in inc["days"] or c.get("src") == add_days(inc["days"][-1], 1)]
            mins = min(480, sum(int(c["mins"]) for c in mine) or 120)
            xp = sum(int(c["xp"]) for c in mine) or 30
            self.s["settings"]["carry"] = [c for c in carry if c not in mine]
            self.s["settings"]["carry"].append({"id": "merged", "d": d, "title": "Merged backlog (missed days)", "xp": xp,
                                                "stat": "intellect", "mins": mins, "m": False, "pri": True})
            inc["open"] = False
            self.s["drain"] = {"since": ts, "paid": 0}
            self.notify("[SYSTEM] Judgement", "No proof was given. All missed work is now ONE quest: Merged backlog (%d min). "
                        "You lose 1 MP every hour until you finish it." % mins, urgent=True, key="inc-" + d)
            self.sfx("error")
        dr = self.s.get("drain")
        if dr:          # the drain runs all day and all night (your rule)
            hrs = int((ts - dr["since"]) // 3600)
            while dr["paid"] < hrs:
                dr["paid"] += 1
                self.penalize(1, "Backlog drain")

    PHYS_ASK = [("push ups", "How many push ups in one go, with clean form?"), ("pull ups", "How many pull ups in one go?"),
                ("squats", "How many body-weight squats in one go?"), ("pistols", "How many pistol squats per leg? Say 0 if none."),
                ("running", "Running: how many km without stopping, and in how many minutes? Say two numbers."),
                ("plank", "How many seconds can you hold a plank?"), ("dead hang", "How many seconds can you hang from a bar?")]

    def phys_next_question(self):
        ph = self.phys()
        ask = ph.get("ask")
        if not ask:
            return None
        while ask["i"] < len(self.PHYS_ASK):
            w = self.PHYS_ASK[ask["i"]][0]
            if ph["last"].get(w) and ph["last"][w] > add_days(today_s(), -14):
                ask["i"] += 1
                continue
            return self.PHYS_ASK[ask["i"]][1]
        ph["ask"] = None
        return None

    CHECKINS = [("awake", "03:30", "12:00", "Player, are you awake?", "Then get up now and wash your face."),
                ("eaten", "13:00", "20:00", "Have you eaten?", "Then eat something now. Study needs fuel."),
                ("teeth", "20:00", "20:29", "Have you brushed your teeth?", "Then brush them now before sleep.")]

    def checkin_tick(self, d, hm, ts):
        if self.s["mode"] != "normal" or d < self.start_eff() or not self.s["settings"].get("checkin_on", True):
            return
        ea = self.s.setdefault("expask", {"pending": False, "last": ""})
        if self.s["settings"].get("exp_day") is None and not ea["pending"] and ea["last"] != d and hm >= "15:30" and not is_quiet(hm):
            ea["pending"], ea["last"] = True, d
            self.notify("[SYSTEM] Which day for your weekly experiment?", "Tell me a day of the week, for example: Friday. Or say: skip.", urgent=True, key="exp-%s" % d)
        c = self.s.setdefault("checkin", {})
        if c.get("d") != d:
            c.clear()
            c.update({"d": d, "done": {}, "pending": None})
        pend = c.get("pending")
        if pend and ts - c.get("ts", ts) > 7200:
            c["done"][pend] = "none"      # no answer in 2 hours: skipped, no penalty
            c["pending"] = None
        if c.get("pending"):
            return
        for k, t0d, t1d, q, _ in self.CHECKINS:
            t0 = self.checkin_start(k)
            w = int(t1d[:2]) * 60 + int(t1d[3:]) - (int(t0d[:2]) * 60 + int(t0d[3:]))
            e_ = min(1439, int(t0[:2]) * 60 + int(t0[3:]) + w)
            t1 = "%02d:%02d" % (e_ // 60, e_ % 60)
            if k not in c["done"] and t0 <= hm <= t1:
                c["pending"], c["ts"] = k, ts
                self.notify("[SYSTEM] " + q, "Say yes or no.", urgent=True, key="ci-%s-%s" % (d, k))
                return

    def expday_answer(self, text):
        t = text.lower()
        days = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
        hit = next((i for i, w in enumerate(days) if w in t), None)
        if hit is None:
            if re.search(r"\bskip\b|\bno\b", t):
                self.s["expask"]["pending"] = False
                return "Okay. I will ask again in a few days."
            return None
        self.s["settings"]["exp_day"] = hit
        self.s["expask"]["pending"] = False
        return "Your weekly experiment is on %s. I will put it on your list every week." % days[hit].title()

    def checkin_answer(self, text):
        t = re.sub(r"[^a-z ]", "", text.lower()).strip()
        yes = t in ("yes", "yeah", "yep", "yes i am", "yes i have", "i am", "i have", "yes sir", "yes system")
        no = t in ("no", "nope", "not yet", "no i have not", "no i am not", "i have not", "no system")
        if not (yes or no):
            return None
        c = self.s["checkin"]
        k = c["pending"]
        c["done"][k], c["pending"] = ("yes" if yes else "no"), None
        if yes:
            return "Good."
        msg = next(x[4] for x in self.CHECKINS if x[0] == k)
        lost = 0 if self.light_on() else self.penalize(2, "Check-in answered no: " + k)
        return msg + (" Minus 2 MP." if lost else " (Light mode: no penalty yet.)")

    def phys_answer(self, text):
        """Test day: the System asks, you answer with numbers. 'skip' passes a question, 'later' stops for today."""
        ph = self.phys()
        ask = ph.get("ask")
        t = text.lower().strip()
        if not ask:
            return None
        if t in ("later", "ask me later", "stop"):
            ph["ask"] = None
            return "Okay. Tell me your test results when you are ready: I will ask again next Sunday."
        if not re.search(r"\d", t) and t not in ("skip", "pass", "next"):
            return None
        w = self.PHYS_ASK[ask["i"]][0]
        msg = ""
        if t not in ("skip", "pass", "next"):
            msg = self.phys_test(w + " " + t) + " "
        ask["i"] += 1
        q = self.phys_next_question()
        return msg + (q if q else "That is all the tests. Well done. Take your monthly photos too.")

    def phys_alert(self, d, hm):
        dd = dt.date.fromisoformat(d)
        if dd.weekday() == 6 and (dd + dt.timedelta(days=7)).month != dd.month and hm >= "15:30" and d >= self.s["al_start"]:
            nid = self.notify("[SYSTEM] Test day", "Last Sunday of the month. Test your body, I will ask you the results one by one. "
                              "Also take your monthly photos.", urgent=True, key="pt-" + d)
            if nid:
                self.phys()["ask"] = {"i": 0}
                q = self.phys_next_question()
                if q:
                    self.notify("[SYSTEM] Test 1", q, urgent=True, key="pq-" + d)

    def monthly_check(self, today):
        prev = add_days(today[:7] + "-01", -1)[:7]
        if prev in self.s["monthly"] or prev < self.s["al_start"][:7] or (self.s["first_open"] and prev < self.s["first_open"][:7]):
            return
        n = sum(1 for x in self.s["resolve_days"] if x.startswith(prev))
        self.s["monthly"][prev] = n
        lv = level_of(self.s["xp"])[0]
        sk = self.s.get("skills", {})
        self.notify("[SYSTEM] Progress report, %s" % prev,
                    "You showed up %d days. Level %d, %d MP in total. Skills started: %d of %d, at level 3 or more: %d. Mistakes logged: %d. "
                    "Say 'scholarship report' for the donors' version." % (n, lv, self.s["xp"], sum(1 for v in sk.values() if v), len(all_skills(self.s)),
                                                                           sum(1 for v in sk.values() if v >= 3), len(self.s.get("mistakes", []))),
                    key="rep-" + prev)
        if n >= 20:
            g = self.award(100, "resolve", "Monthly dedication " + prev, free=True)
            tip = RARE_TIPS[len(self.s["monthly"]) % len(RARE_TIPS)]
            self.notify("[SYSTEM] Monthly reward", "You showed up %d days in %s. Plus %d MP. Rare tip: %s" % (n, prev, g, tip),
                        urgent=True, key="mo-" + prev)
        if self.s.get("mp_month", {}).get(prev, 0) >= self.s["settings"].get("movie_mp", MOVIE_MP):
            first = dt.date.fromisoformat(today[:7] + "-01")
            sat = first + dt.timedelta(days=(5 - first.weekday()) % 7)
            self.notify("[SYSTEM] Movie time", "You worked hard in %s (%d MP). Your movie slot this month: Saturday %s at 7 pm. Choose the film yourself." % (
                prev, self.s["mp_month"][prev], sat.isoformat()), key="mv-" + prev)

    def exam_alerts(self, d):
        for e in self.s["exams"]:
            k = (dt.date.fromisoformat(e["date"]) - dt.date.fromisoformat(d)).days
            if k in (14, 7, 3, 1, 0):
                sub = find_subject(e["name"]) or "physics"
                body = "%s is %s. Say 'readiness %s' to see where you stand." % (
                    e["name"], "today" if k == 0 else "in %d days" % k, sub.lower())
                self.notify("[SYSTEM] Exam alert", body, urgent=k <= 1, key="ex-%s-%d" % (e["id"], k))

    def brief(self, d, hm):
        if d < self.start_eff() or self.s["mode"] != "normal":
            return
        tm = {k: self.busy_shift(d, v, MINS.get(k, 30)) for k, v in self.times_map().items()}
        if hm >= "03:30":
            qs = self.quests_for(d)[0]
            if qs:
                self.notify("[SYSTEM] Today's quests", "\n".join("%s  %s" % (tm.get(x["id"], "17:00"), x["title"]) for x in qs),
                            key="br-" + d)
        if hm >= "19:00":
            qs = self.quests_for(add_days(d, 1), makeup=False)[0]
            if qs:
                self.notify("[SYSTEM] Tomorrow, prepare", "\n".join("%s  %s" % (tm.get(x["id"], "17:00"), x["title"]) for x in qs),
                            key="tm-" + d)

    def quest_alerts(self, d, hm, ts):
        if self.s["mode"] != "normal" or d < self.start_eff() or is_quiet(hm) or self.s["days"].get(d, {}).get("pass"):
            return
        o = self.s["offer"]
        if o and ts - o["ts"] > 1800:
            self.s["offer"] = None
            o = None
        if o or self.s["active"]:
            return
        tm = self.times_map()
        rec = self.day(d)
        dq = self.quests_for(d)[0]
        if self.diary_on(d):
            tm.update(self.slot_times(d, dq))
        tm = {k: self.busy_shift(d, v, MINS.get(k, 30)) for k, v in tm.items()}
        for x in sorted(dq, key=lambda x: tm.get(x["id"], "17:00")):
            if rec["q"].get(x["id"]) or rec.get("ref", {}).get(x["id"]):
                continue
            key = "q-%s-%s" % (d, x["id"])
            if hm >= tm.get(x["id"], "17:00") and key not in self.s["sent"]:
                nid = self.notify("QUEST: " + x["title"], "%d minutes. Say 'accept' to begin, or 'refuse'." % x["mins"],
                                  urgent=not self.light_on(d), key=key)
                self.s["offer"] = {"id": x["id"], "title": x["title"], "mins": x["mins"], "ts": ts, "nid": nid}
                return

    def accept(self):
        act = self.s["active"]
        gr = self.s.get("gate_run")
        if act and gr and gr.get("paused") and act["id"] == "gate_" + gr["cid"]:
            gr["paused"] = False
            return "Gate continues. " + self.gate_ask()
        lr = self.s.get("ldg")
        if lr and lr.get("paused"):
            lr["paused"] = False
            return "Dungeon continues. " + self.ldg_ask()
        if act:
            return "You are already in a quest: %s." % act["title"]
        o = self.s["offer"]
        if not o:
            return "No quest is waiting. Say 'what next'."
        self.s["active"] = {"id": o["id"], "title": o["title"], "mins": o["mins"], "start": time.time()}
        self.s["offer"] = None
        gate = self.gate_start(o["id"][5:]) if o["id"].startswith("gate_") else ""
        if gate and "locked" in gate:
            self.s["active"] = None
            self.s["offer"] = o
        return "Accepted: %s. %d minutes, starting now. I will tell you when time is up.%s%s" % (o["title"], o["mins"], self.skill_brief(o["id"]), gate)

    def refuse(self):
        o = self.s["offer"]
        if not o:
            return "Nothing to refuse."
        self.day().setdefault("ref", {})[o["id"]] = 1
        self.sfx("error")
        lost = 0 if self.light_on() else self.penalize(10, "Refused: " + o["title"])
        if not self.light_on():
            q0 = next((x for x in self.quests_for()[0] if x["id"] == o["id"]), None)
            if q0:
                self.split_work([q0], today_s(), 5)
        if o["id"] in REPEAT_TYPES:
            self.s["missed_open"].append({"d": today_s(), "id": o["id"], "title": o["title"]})
            del self.s["missed_open"][:-12]
        self.s["offer"] = None
        if self.light_on():
            return "Okay. Light mode: nothing is taken away. Come back to it when you can."
        return "Refused. Minus %d MP. The work is split equally over the next 5 days." % lost

    def finish_active(self, ts):
        a = self.s["active"]
        if a and ts >= a["start"] + a["mins"] * 60:
            self.s["active"] = None
            self.notify("[SYSTEM] Time is up", "%s. If you finished, say 'done' and the quest name." % a["title"],
                        urgent=True, key="fin-%d" % a["start"])
            return True
        return False

    def active_left(self, ts=None):
        a = self.s["active"]
        if not a:
            return None
        return max(0, int(a["start"] + a["mins"] * 60 - (ts or time.time())))

    def set_times(self, text):
        names = {"practice": "practice", "recall": "recall", "dungeon": "paper", "paper": "paper",
                 "speak": "speak", "speaking": "speak", "career": "career", "makeup": "makeup"}
        got = []
        for w, hh, mm in re.findall(r"([a-z]+)\D{0,6}?(\d{1,2}):(\d{2})", text):
            if w in names and int(hh) < 24 and int(mm) < 60:
                self.s["times"][names[w]] = "%02d:%02d" % (int(hh), int(mm))
                got.append("%s %02d:%02d" % (w, int(hh), int(mm)))
        if not got:
            return "Say it like: quest times learn 16:30 practice 18:00 recall 20:00."
        return "Quest times set: " + ", ".join(got) + "."

    # --- teaching helpers
    def confused(self, text):
        subj = find_subject(text)
        words = {w for w in re.findall(r"[a-z]+", text.lower()) if len(w) > 3}
        best, score = None, 0
        for sj, us in SYLLABUS.items():
            if subj and sj != subj:
                continue
            for name, _ in us:
                sc = len(words & {w for w in re.findall(r"[a-z]+", name.lower()) if len(w) > 3})
                if sc > score:
                    best, score = (sj, name), sc
        if not best:
            sj = subj or self.day_subject(today_s())
            best = (sj, self.current_unit(sj)[0])
        sj, unit = best
        self.log_mistake(sj, "concept", "Did not understand: " + unit)
        exp = EXPERIMENTS.get(unit, "")
        return ("Noted: %s, %s. Steps: 1) Read the first page of this unit in your notes slowly. "
                "2) Search YouTube for \"A/L %s %s\" and watch one lesson, pausing to solve each example yourself. "
                "%s3) Solve 3 easy questions, then 3 harder ones, and say 'done practice'. "
                "It is saved as a concept mistake, so it comes back for review after 1, 3, 7 and 14 days.") % (
                    sj, unit, sj, unit, (exp + " ") if exp else "")

    def readiness(self, text):
        subj = find_subject(text) or self.day_subject(today_s())
        if subj not in SYLLABUS:
            return "Say: readiness pure maths, applied maths, physics or chemistry."
        units = SYLLABUS[subj]
        i = self.s["units"].get(subj, 0)
        tot = sum(p for _, p in units)
        done = sum(p for _, p in units[:i])
        op = [m for m in self.s["mistakes"] if m["sub"] == subj and m["step"] < len(STEPS)]
        cats = {"careless": 0, "fact": 0, "concept": 0}
        for m in op:
            cats[m["cat"]] = cats.get(m["cat"], 0) + 1
        key = subj.lower().split()[0]
        got = [p for p in self.s["preds"] if p["actual"] is not None and key in p["name"].lower()]
        out = ["%s: %d of %d units done (%d%% of the periods)." % (subj, i, len(units), round(done * 100 / tot)),
               "Open mistakes: %d (careless %d, fact %d, concept %d)." % (len(op), cats["careless"], cats["fact"], cats["concept"])]
        if got:
            last = got[-3:]
            avg = sum(p["actual"] / p["out"] * 100 for p in last) / len(last)
            out.append("Your last %d paper(s) average %.0f%%." % (len(last), avg))
            verdict = "Strong so far." if avg >= 75 else "Steady, keep pushing the weak units." if avg >= 55 else "Weak: go back to the units where you lose marks."
        else:
            verdict = "No papers logged yet, so I cannot judge your marks. Hunt a past paper first."
        out.append(verdict)
        nxt = units[max(0, min(i, len(units)) - 1)][0]
        out.append("Booster dungeon: one timed paper section on %s, then log every lost mark. This is a guide, not a prediction of your result." % nxt)
        return " ".join(out)

    def tips_text(self):
        if not self.s["tips"]:
            return "No secret tips yet. Every level up unlocks one."
        return "Secret tips:\n" + "\n".join("%d. %s" % (k + 1, TIPS[i]) for k, i in enumerate(self.s["tips"]))

    def rest_text(self):
        return ("Rest is part of the plan. Stand up, drink water, and walk for 15 minutes without your phone. "
                "If you want a film tonight, a few good ones: Hidden Figures, October Sky, The Martian. One film, then sleep. "
                "Not more than one or two a week.")

    def scholarship_report(self):
        s = self.s
        lvl = level_of(s["xp"])[0]
        rk = self.rank_t(lvl)[0]
        done = [p for p in s["preds"] if p["actual"] is not None]
        lines = ["Progress report for the scholarship donors, %s" % today_s(), "",
                 "Stream: " + s["stream"],
                 "Days I showed up and finished my set work: %d" % len(s["resolve_days"]),
                 "Level %d, rank %s." % (lvl, rk), "Syllabus progress:"]
        for subj, units in SYLLABUS.items():
            i = s["units"].get(subj, 0)
            tot = sum(p for _, p in units)
            lines.append("  %s: %d of %d units (%d%% of the periods)" % (subj, i, len(units), round(sum(p for _, p in units[:i]) * 100 / tot)))
        if done:
            avg = sum(p["actual"] / p["out"] * 100 for p in done) / len(done)
            lines.append("Papers and tests recorded: %d, average %.0f%%." % (len(done), avg))
        else:
            lines.append("Papers and tests recorded: none yet.")
        lines.append("Mistakes logged: %d, fully corrected: %d." % (len(s["mistakes"]), sum(1 for m in s["mistakes"] if m["step"] >= len(STEPS))))
        lines += ["", "Thank you for helping me study. I will keep working toward a university place and a career where I can serve others."]
        text = "\n".join(lines)
        try:
            os.makedirs(APP_DIR, exist_ok=True)
            path = os.path.join(APP_DIR, "scholarship_report_%s.txt" % today_s())
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
            return text + "\n\nSaved to " + path
        except OSError:
            return text

    # --- summaries
    def status_text(self):
        lvl, rem, nd = level_of(self.s["xp"])
        st = self.stats()
        rk = self.rank_t(lvl)
        n, ok = self.key_state()
        return ("Level %d, rank %s. %d of %d MP to the next level. Aura %d. Intellect %d, Resolve %d days, Memory %d, Calm %d. "
                "Key: %s." % (lvl, rk[0], rem, nd, st["aura"], st["intellect"], st["resolve"], st["memory"], st["calm"],
                              "earned" if ok else "%d of 5 days" % n))

    def advice(self):
        ex = self.next_exam()
        due = len(self.due_reviews())
        qs, tuition = self.quests_for()
        undone = [q for q in qs if not self.day()["q"].get(q["id"])]
        bits = []
        if not qs and today_s() < self.s["al_start"]:
            left = (dt.date.fromisoformat(self.s["al_start"]) - dt.date.today()).days
            return "Standby for %d more days. The O/L is yours. Rest, sleep, and say guide if you want to read the first message again." % left
        if ex:
            n = (dt.date.fromisoformat(ex["date"]) - dt.date.today()).days
            when = "today" if n == 0 else "tomorrow" if n == 1 else "in %d days" % n
            bits.append("Next exam: %s %s." % (ex["name"], when))
            if n <= 1:
                bits.append("Light recall only, two past mistakes, early sleep.")
        if due:
            bits.append("%d mistake reviews are due." % due)
        if self.s["mode"] in ("normal", "light") and undone:
            if self.diary_on():
                tm = self.slot_times(today_s(), qs)
                bits.append("Next: %s at %s. %d of %d tasks left today. Say 'done' and the subject when finished." % (
                    undone[0]["title"], tm.get(undone[0]["id"], "now"), len(undone), len(qs)))
            else:
                bits.append("Open quest: %s." % undone[0]["title"])
        if not bits:
            bits.append("You are clear for today. Rest.")
        return " ".join(bits)

    def help_text(self):
        return ("Diary plan: add task physics revision on 28 november / add task tamil poems every 2 days. my jobs. remove task physics. diary plan (today's list). tomorrow. done tamil. done 3. start history. stop. skip tamil. postpone history. undo tamil. xp. recordings. recording done. class hours 2 pm to 5 pm. play music. "
                "Say: status. done learn / done practice / done recall / done dungeon. unit done physics. syllabus. "
                "say: next, back, begin (guide); accept, refuse; navigate to today; scroll the page down; mark my answers; show the mark folder; "
                "(click the circle at the side of the screen to type a command); call yourself System; voice accent indian; voice debug off; hide the application; show the application; window mode; hidden mode; stop listening; terminate the application. gemini key YOUR_KEY. find competitions. accept / refuse (when a quest alert appears). read the inbox, open 2, dismiss this message. secret tips. i need a rest. show my gate. readiness physics. "
                "i did not understand mechanics. scholarship report. quest times learn 16:30. add competition robotics on 5 March. "
                "shop, buy game hour, gold. check challenges. trial (what S rank needs). challenge physics: ... . tuition days thursday friday sunday. no school today. al start 2027-01-04. slept on time. light day, vacation mode, normal mode. "
                "log mistake maths careless forgot the minus sign. review done. predict maths 70 out of 100. "
                "actual 62. add exam physics test on 20 December. skill up deep work. focus deep work. "
                "gate cleared. what next. week plan. guide. research my roadmap.")

    # --- voice / text command router
    def word_slot(self):
        asked = self.s["settings"].setdefault("words_asked", [])
        for sl in WORD_SLOTS:
            if sl[0] not in asked:
                return sl
        return None

    def setup_question(self, sl):
        cur = self.s["settings"].get("words", {}).get(sl[0], sl[1])
        return ("What word do you want to say to %s? Say it or type it (one to three words). "
                "Say 'keep' to keep '%s'. Say 'later' to ask me tomorrow." % (sl[2], cur))

    def setup_tick(self, d, hm):
        OPEN_MIC["on"] = bool(self.s.get("setup"))
        if self.s.get("setup") or is_quiet(hm) or self.s["settings"].get("words_later") == d:
            return
        sl = self.word_slot()
        if sl and d >= self.start_eff():
            self.s["setup"] = {"slot": sl[0]}
            OPEN_MIC["on"] = True
            self.notify("[SYSTEM] Command words", self.setup_question(sl), urgent=True, key="cw-%s-%s" % (sl[0], d))

    def setup_answer(self, text):
        sl = next((x for x in WORD_SLOTS if x[0] == self.s["setup"]["slot"]), None)
        t = re.sub(r"^(?:hey |ok |okay )?(?:system|sistem)[, ]+", "", text.lower().strip())
        t = re.sub(r"[^a-z0-9' ]", " ", t)
        t = re.sub(r"\s+", " ", t).strip()
        words = self.s["settings"].setdefault("words", {})
        asked = self.s["settings"].setdefault("words_asked", [])
        if t in ("later", "ask me later", "tomorrow"):
            self.s["settings"]["words_later"] = today_s()
            self.s["setup"] = None
            OPEN_MIC["on"] = False
            return "Okay. I will ask again tomorrow."
        if not t:
            return self.setup_question(sl)
        if t in ("keep", "same", "no change", "keep it"):
            pass
        else:
            if len(t.split()) > 3:
                return "Too long. Say one to three words. " + self.setup_question(sl)
            used = [k for k, w in words.items() if w == t and k != sl[0]]
            if used:
                return "You already use '%s' for another command. Say a different word." % t
            words[sl[0]] = t
        asked.append(sl[0])
        got = words.get(sl[0], sl[1])
        nxt = self.word_slot()
        if nxt:
            self.s["setup"] = {"slot": nxt[0]}
            return "Saved: '%s' will %s.\nNext: %s" % (got, sl[2], self.setup_question(nxt))
        self.s["setup"] = None
        OPEN_MIC["on"] = False
        return "Saved: '%s' will %s. All command words are saved." % (got, sl[2])

    def sync_words(self):
        USER_WORDS.clear()
        sl = {x[0]: x[1] for x in WORD_SLOTS}
        for k, w in self.s["settings"].get("words", {}).items():
            if k in sl and w:
                USER_WORDS[w] = sl[k]

    def handle(self, text):
        """Everything you say or type comes here. This wrapper only writes the 7-day log; the work is in handle_core."""
        self._depth = getattr(self, "_depth", 0) + 1
        try:
            r = self.handle_core(text)
        finally:
            self._depth -= 1
        if USELOG_WIN[0]:
            hidden = bool(re.search(r"\b(gemini|google|anthropic|claude)\b.*\bkey\b", text or "", re.I))
            _uselog_write({"k": "cmd", "text": "[key command hidden]" if hidden else (text or "")[:200], "reply": ("" if hidden else str(r))[:200],
                           "unknown": str(r) == "UNKNOWN" or str(r).startswith("I did not understand")})
        return r

    def handle_core(self, text):
        text = _mytext(text)
        self.sync_words()
        if self.s.get("setup"):
            return self.setup_answer(text)
        if self.s.get("phys", {}).get("ask"):
            pa = self.phys_answer(text)
            if pa is not None:
                return pa
        if self.s.get("gate_run") and not self.s["gate_run"].get("paused"):
            ga = self.gate_handle(text)
            if ga is not None:
                return ga
        if self.s.get("ldg") and not self.s["ldg"].get("paused"):
            la = self.ldg_handle(text)
            if la is not None:
                return la
        if self.s.get("expask", {}).get("pending"):
            xa = self.expday_answer(text)
            if xa is not None:
                return xa
        if self.s.get("checkin", {}).get("pending"):
            ca = self.checkin_answer(text)
            if ca is not None:
                return ca
        text = apply_user_words(text)
        said = norm_cmd(text)
        pc = self.pending_cmd
        if pc and time.time() - pc[1] < 25:
            if said in ("yes", "yeah", "yep", "correct", "right", "do it", "ok", "okay", "sure"):
                self.pending_cmd = None
                return self.handle_exact(pc[0])
            if said in ("no", "nope", "cancel", "wrong", "never mind"):
                self.pending_cmd = None
                return "Okay. Tell me again."
        self.pending_cmd = None
        dc = self.diary_cmd(text)
        if dc is not None:
            return dc
        dd = self.diary_done(text)
        if dd is not None:
            return dd
        mal = re.match(r"^\s*(?:hey |ok |okay )?(?:system[, ]*)?(?:add|new) lesson\s+(.+)$", text, re.I | re.S)
        if mal:
            return self.add_lesson(mal.group(1))
        mrl = re.match(r"^\s*(?:remove|delete) lesson\s+(.+)$", text, re.I)
        if mrl:
            return self.remove_lesson(mrl.group(1))
        r = route_command(text)
        if r:
            if r[0] == "run":
                return self.handle_exact(r[1])
            self.pending_cmd = (r[1], time.time())
            return 'Did you mean "%s"? Say yes or no.' % r[1]
        r2 = self.handle_exact(text)
        lr = self.s.get("ldg")
        if r2 == "UNKNOWN" and lr and not lr.get("paused") and lr.get("phase") == "mark":
            return "Say a number from 0 to %g. Say 'bad question' if the question is wrong, or 'pause dungeon' to leave." % self.ldg_q(lr)["marks"]
        gr = self.s.get("gate_run")
        if r2 == "UNKNOWN" and gr and not gr.get("paused") and gr.get("phase") == "mark":
            c = COURSE_PACK.get(gr["cid"])
            if c:
                st = self.cstate(gr["cid"])
                q = c["gates"][min(st["tries"], len(c["gates"]) - 1)]["questions"][gr["i"]]
                return "Say a number from 0 to %g. Say 'pause gate' to leave." % q["marks"]
        return r2

    def handle_exact(self, text):
        t = text.strip().lower()
        t = re.sub(r"^(hey |ok |okay )?system[, ]*", "", t).strip()
        if not t:
            return "I am listening."
        if t in ("add lesson", "new lesson"):
            return "Tell me the lesson. For example: add lesson physics: Newton's laws 2026-12-22 https://link (date and link are optional)."
        if t in ("remove lesson", "delete lesson"):
            return "Say the number, for example: remove lesson 3. Say 'my syllabus' to see the numbers."
        if t in ("my syllabus", "my lessons", "show my lessons", "my lesson list"):
            return self.own_syllabus_text()
        ml = re.match(r"^(?:lesson done|lesson finished|finished lesson|done lesson|i learned|i learnt|learned|lesson complete)(?: (.+))?$", t)
        if ml:
            return self.lesson_done((ml.group(1) or "").strip())
        if t in ("start dungeon", "lesson dungeon", "start lesson dungeon", "enter dungeon", "open dungeon", "continue dungeon"):
            return self.ldg_command()
        if t in ("pause dungeon", "stop dungeon") and not self.s.get("ldg"):
            return "No lesson dungeon is running."
        if t in ("bad question", "wrong question") and not self.s.get("ldg"):
            return "No lesson dungeon is running."
        mu = re.match(r"^(?:unlock|open|change|choose|pick) course (.+)$", t)
        if mu:
            return self.unlock_course(mu.group(1))
        mg = re.match(r"^(?:go to|jump to|unlock|open|start) lesson (\d+)$", t)
        if mg:
            return self.goto_lesson(int(mg.group(1)))
        if t in ("open lesson", "open the lesson", "watch lesson", "watch the lesson", "lesson link", "show lesson link"):
            lk = self.lesson_link()
            if not lk:
                return "No lesson link for today. Your course pack gives no web address for today's lesson."
            return "__url__:%s|Opening today's lesson: %s" % (lk[1], lk[0])
        if t in ("run self test", "run the self test", "start self test"):
            return "__selftest__"
        if t in ("health", "show health", "health check", "show system health"):
            return self.health_text()
        dc = self.diary_cmd(t)
        if dc is not None:
            return dc
        m = re.match(r"^(?:hey |ok |okay )?(?:system[, ]*)?(gemini|google|anthropic|claude) (?:api )?key[: ]+(\S+)$", text.strip(), re.I)
        if m:
            k = "gemini_key" if m.group(1).lower() in ("gemini", "google") else "api_key"
            self.s["settings"][k] = m.group(2)
            return "%s key saved on this phone only. I will not show it again." % ("Gemini" if k == "gemini_key" else "Anthropic")
        if re.match(r"^(forget|remove|delete|clear) (my )?(gemini|google|anthropic|claude) key$", t):
            self.s["settings"]["gemini_key" if re.search(r"gemini|google", t) else "api_key"] = ""
            return "Key removed from this phone."
        if re.match(r"^(ai|key) status$|^do i have (a |an )?(ai )?key$", t):
            prov, _ = ai_provider(self.s)
            return "AI: %s key is set." % prov if prov else "No AI key yet. Type: gemini key YOUR_KEY"
        m = re.search(r"\b(narration|narrate|narrator|voice replies|speak replies|read aloud)\b.*\b(on|off)\b|\b(turn|switch) (on|off) (the )?(narration|narrator)\b", t)
        if m:
            on = "on" in re.findall(r"\b(on|off)\b", t)[-1:]
            self.s["settings"]["speak"] = on
            return "The System does not speak. You talk to it; it answers in writing and with sound effects."
        m = re.match(r"^(?:set |my )?class(?:es)? hours?(?: (.*))?$", t)
        if m:
            rest = (m.group(1) or "").strip()
            if not rest:
                return self.class_text()
            if re.match(r"^(clear|remove|none|off)$", rest):
                self.s["settings"]["class_hours"] = {}
                return "Class hours cleared."
            rng = parse_time_range(rest)
            if not rng:
                return "I did not get the times. Say, for example: class hours 2 pm to 5 pm, or class hours monday 14:00 to 17:00."
            ch = self.s["settings"].setdefault("class_hours", {})
            keys = [str(DAYS3[w[:3]]) for w in re.findall(r"\b(mon|tue|wed|thu|fri|sat|sun)[a-z]*", rest)]
            if "weekdays" in rest:
                keys = [str(i) for i in range(5)]
            if "weekends" in rest:
                keys = ["5", "6"]
            for k in (keys or ["all"]):
                lst = ch.setdefault(k, [])
                if list(rng) not in lst:
                    lst.append(list(rng))
            return "Saved. " + self.class_text()
        if re.match(r"^(clear|remove|no) class(es)? hours?$", t):
            self.s["settings"]["class_hours"] = {}
            return "Class hours cleared."
        m = re.match(r"^recordings? (\d+)(?: (?:left|total|to watch))?$", t)
        if m:
            r = self.s["settings"].setdefault("rec", {"total": 20, "done": 0, "mins": 120, "deadline": DIARY_END})
            r["total"], r["done"] = int(m.group(1)) + r["done"], r["done"]
            return "Recordings to watch: %d left, 2 hours each." % (r["total"] - r["done"])
        m = re.match(r"^recordings? deadline (.+)$", t)
        if m:
            dd = parse_date(m.group(1))
            if not dd:
                return "Say a date like: recordings deadline 2026-12-07."
            self.s["settings"].setdefault("rec", {"total": 20, "done": 0, "mins": 120, "deadline": DIARY_END})["deadline"] = dd
            return "Recordings deadline is %s. %s" % (dd, self.rec_text())
        if re.match(r"^(recordings?( status| left)?|how many recordings( left)?)$", t):
            return self.rec_text()
        if re.match(r"^(recording done|i (watched|finished) (a |one )?recordings?|watched (a |one )?recording)$", t):
            r = self.s["settings"].get("rec")
            if not r or r["done"] >= r["total"]:
                return "No recordings left."
            r["done"] += 1
            return "Good. " + self.rec_text()
        if re.match(r"^(play )?(some |a )?(relaxing |calm |chill )?(music|song|songs)$|^play (some )?(relaxing |calm )?music$|^i (am|feel) stressed$", t):
            return "__music__"
        m = re.match(r"^music link (\S+)$", text.strip(), re.I)
        if m:
            self.s["settings"]["music_url"] = m.group(1)
            return "Music link saved. Say 'play music' to open it."
        if re.match(r"^diary( plan| status| today)?$", t):
            return self.diary_text()
        if re.match(r"^diary reload$", t):
            return "Diary plan reloaded: %d tasks. File: %s" % (len(diary_tasks(True)), diary_path())
        if re.match(r"^diary (on|off)$", t):
            self.s["settings"]["diary"] = t.endswith("on")
            return "The diary plan is %s." % ("on" if t.endswith("on") else "off")
        if re.match(r"^(reload|refresh) (the )?diary( plan)?$", t):
            n = len(diary_tasks(True))
            return "Diary plan reloaded: %d tasks. File: %s" % (n, diary_path())
        if re.match(r"^(edit|open|where is) (the )?diary( plan| file)?$", t):
            return "The diary plan is a text file you can edit in Notepad: %s . After editing, say: reload diary." % diary_path()
        m = re.match(r"^bug (.+)$", text.strip(), re.I)
        if m:
            try:
                with open(os.path.join(APP_DIR, "bugs.txt"), "a", encoding="utf-8") as f:
                    f.write("%s | %s | xp %s\n" % (time.strftime("%Y-%m-%d %H:%M"), m.group(1), self.s["xp"]))
            except OSError:
                return "I could not save the note."
            return "Noted. I will use it to fix the System."
        if re.match(r"^(show |read )?bugs$", t):
            try:
                return open(os.path.join(APP_DIR, "bugs.txt"), encoding="utf-8").read()[-1500:] or "No notes yet."
            except OSError:
                return "No notes yet."
        if re.search(r"\b(find|search for|look for|search) (new )?(competitions?|exhibitions?|olympiads?|opportunities)\b", t):
            return "__opps__"
        if re.search(r"\b(system guide|user guide|app guide|how to use (the |this )?system|how do i use (the |this )?system)\b", t):
            return "__guide__:system"
        if re.match(r"^(?:(?:show|display|read|open|bring up) )?(?:the )?(?:a l |al )?(?:guide|intro|introduction|first message|tutorial)$|^how does this work$", t):
            return "__guide__"
        m = re.match(r"^(go to|open|show|switch to|see)( the| my)? (status|today|mistakes|skills|roadmap|log|inbox|messages|shop|commands)( tab| page)?$", t)
        if m:
            return "__tab__:" + ("Inbox" if m.group(3) == "messages" else m.group(3).title())
        if re.match(r"^(scroll|page|go) (down|up)$", t):
            return "__scroll__:" + re.search(r"(down|up)$", t).group(1)
        if re.match(r"^(close|quit|exit|shut down|stop) (the )?(app|system|program)$", t):
            return "__quit__"
        if re.match(r"^(minimi[sz]e( the)?( app| system| window)?|hide( the)? (app|system|window)|close the window)$", t):
            return "__minimize__"
        if re.match(r"^(window mode|always show (the )?window|show (the )?window always)$", t):
            self.s["settings"]["ui_hidden"] = False
            return "__uimode__:window"
        if re.match(r"^(hidden mode|float mode|system mode|hide mode)$", t):
            self.s["settings"]["ui_hidden"] = True
            return "__uimode__:hidden"
        if re.match(r"^(maximi[sz]e|restore|bring up|show|open)( the)? (app|system|window)$", t):
            return "__restore__"
        m = re.match(r"^(?:call yourself|your name is|wake word|wake up word|change wake word to|be called|you are called) (?:to )?([a-z]{3,12})$", t)
        if m:
            self.s["settings"]["wake"] = m.group(1)
            return "I will answer to %s. Say %s, then your command." % (m.group(1).title(), m.group(1).title())
        m = re.match(r"^voice (?:accent )?(american|us|british|uk|indian|india|sri lankan|sinhala)$", t)
        if m:
            lang = {"american": "en-US", "us": "en-US", "british": "en-GB", "uk": "en-GB", "indian": "en-IN", "india": "en-IN",
                    "sri lankan": "en-IN", "sinhala": "si-LK"}[m.group(1)]
            self.s["settings"]["voice_lang"] = lang
            return "Voice recognition set to %s." % lang
        m = re.match(r"^voice debug (on|off)$", t)
        if m:
            self.s["settings"]["voice_debug"] = m.group(1) == "on"
            return "I will %s show what I heard when it was not a command." % ("now" if m.group(1) == "on" else "no longer")
        m = re.match(r"^(?:hands ?free|no wake word|wake ?free) (on|off)$", t)
        if m:
            self.s["settings"]["wakefree"] = m.group(1) == "on"
            return "Hands-free is %s. %s" % (m.group(1), "Just say a command. I use only the voice nearest to the microphone." if m.group(1) == "on" else "Say System before every command.")
        if re.match(r"^(download|install|get) (the )?(offline voice|vosk)( model)?$", t):
            return "__dlvosk__"
        if re.match(r"^(stop listening|mute|stop voice)$", t):
            return "__listen_off__"
        if re.match(r"^(?:(?:open|show|display|bring up) )?(?:the )?mark folder$", t):
            return "__markfolder__"
        if re.match(r"^mark (?:my |the )?(?:answers?|papers?|photos?|it)\b", t):
            return "__mark__"
        if re.match(r"^(check|judge) (my )?challenges?$", t):
            return "__challenge__"
        if re.match(r"^(shop|store)$", t):
            return "__tab__:Shop"
        m = re.match(r"^(?:buy|purchase) (.+)$", t)
        if m:
            return self.buy(m.group(1))
        if re.match(r"^(my )?(gold|money|coins)$", t):
            return "Gold is gone. You earn magic points (MP) now. Say: status, or rewards"
        if re.match(r"^(professor )?(s )?trial$|^s rank$", t):
            return self.trial_text()
        m = re.match(r"^(?:setter )?challenge\b[:, ]*(.+)$", t)
        if m:
            sub = find_subject(m.group(1))
            if sub not in S_SUBJECTS:
                return "Say the subject first, for example: challenge physics: the paper had two correct answers in Q4."
            self.s["challenges"].append({"d": today_s(), "s": sub, "t": m.group(1)[:300], "ok": None})
            del self.s["challenges"][:-40]
            if ai_provider(self.s)[0]:
                return "__challenge__"
            return "Saved, but not checked yet: S rank needs the AI to check it. Add a key (gemini key YOUR_KEY), then say: check challenges."
        m = re.match(r"^(?:sound )?(?:circle|orb) (on|off)$", t)
        if m:
            self.s["settings"]["orb"] = m.group(1) == "on"
            return "__orb__:" + m.group(1)
        m = re.match(r"^voice engine (auto|offline|vosk|whisper|google|online)$", t)
        if m:
            self.s["settings"]["stt"] = {"auto": "auto", "offline": "vosk", "vosk": "vosk", "whisper": "vosk", "google": "google", "online": "google"}[m.group(1)]
            return "Voice engine: %s. (auto = Google when online, Vosk when offline)" % self.s["settings"]["stt"]
        m = re.match(r"^(?:animation|animations|effects) (on|off)$", t)
        if m:
            self.s["settings"]["fx"] = m.group(1) == "on"
            return "Animation is %s. It applies to windows that open from now on." % m.group(1)
        m = re.match(r"^timer (?:panel|window) (on|off)$", t)
        if m:
            self.s["settings"]["timer_panel"] = m.group(1) == "on"
            return "Timer panel is %s." % m.group(1)
        m = re.match(r"^auto research (on|off)$", t)
        if m:
            self.s["settings"]["auto_research"] = m.group(1) == "on"
            return "Automatic daily research is %s." % m.group(1)
        m = re.match(r"^voice only (on|off)$", t)
        if m:
            self.s["settings"]["voice_only"] = m.group(1) == "on"
            return "Voice only is %s. It starts listening by itself next time the app opens." % m.group(1) if m.group(1) == "on" else "Voice only is off."
        if re.match(r"^(?:(?:read|show|open|check) )?(?:the |my )?(?:notification )?inbox(?: messages)?$", t):
            return self.inbox_text()
        m = re.match(r"^(show|open|read)( (the )?(message|notification|it))?( (\d+))?$", t)
        if m:
            return "__show__:%s" % (m.group(6) or "") if self.s["inbox"] else "Nothing waiting."
        if re.match(r"^(cancel|hide|dismiss|close|go away)( (it|this|that|panel|popup|message|notification|the (panel|popup|message|notification)|this (panel|popup|message|notification)))?$", t):
            return "__cancel__"
        if re.match(r"^(i )?(accept|accepted)( it| the quest)?$", t):
            return self.accept()
        if re.match(r"^(i )?(refuse|decline|reject)( it| the quest)?$", t):
            return self.refuse()
        if re.match(r"^(?:(?:show|read|give) )?(?:me )?(?:the |my )?(?:secret )?tips?$", t):
            return self.tips_text()
        if re.match(r"^(?:i need (?:a )?(?:rest|break)|take a break|rest time|i am tired|i'm tired)(?: now)?$|^rest$", t):
            return self.rest_text()
        m = re.search(r"^(?:i )?(?:did not|didn't|do not|don't|cannot|can't) understand\b(.*)", t) or \
            re.search(r"^(?:i(?:'m| am) )?(?:confused|stuck) (?:on|with|about)\b(.*)", t)
        if m:
            return self.confused(m.group(1) or "")
        if re.match(r"^(?:readiness|am i ready|how ready|check my readiness)\b", t):
            return self.readiness(t)
        if re.search(r"\bscholarship\b.*\b(report|progress)\b|\b(report|progress)\b.*\bscholarship\b", t):
            return self.scholarship_report()
        m = re.match(r"^quest times?\b(.*)", t)
        if m:
            return self.set_times(m.group(1))
        if re.match(r"^(?:show |what is |which )?(?:my )?(?:gate|gate info|gate information|gate and key)(?: and key)?$", t):
            return self.gate_info()
        if re.match(r"^(?:show |what is )?(?:my |the )?(?:syllabus|units)$|^where am i in\b", t):
            return self.syllabus_text()
        m = re.search(r"^(?:set )?(?:my )?tuition(?: days?)?\b(.*)", t)
        if m and re.search(r"\b(mon|tue|wed|thu|fri|sat|sun)", m.group(1)):
            return self.set_tuition(m.group(1))
        if re.match(r"^no school\b", t):
            return self.set_no_school(parse_date(t) or today_s())
        m = re.match(r"^(al|a/l) start\b(.*)", t)
        if m:
            d = parse_date(m.group(2))
            return self.set_start(d) if d else "Say it like: al start 2027-01-04."
        if re.match(r"^(?:i )?(?:have )?(?:unit (?:done|finished|completed)|(?:finished|completed|done with) (?:the |this )?unit)\b", t):
            return self.unit_done(find_subject(t))
        if re.match(r"^(?:help|help me|commands|what can i say)$", t):
            return self.help_text()
        if re.match(r"^(?:research|verify)(?: my roadmap)?$|^(?:check|update|research) my roadmap$", t):
            return "__research__"
        if re.match(r"^(?:week plan|plan for the week|this week|next days|schedule|my schedule)$", t):
            return self.plan_text()
        if re.match(r"^(?:what next|what should i do(?: next| now)?|what now|plan|my plan)$", t):
            return self.advice()
        if re.match(r"^(?:status|my status|how am i(?: doing)?|my level|my rank)$", t):
            return self.status_text()
        m = re.match(r"^(?:set |start |declare |activate |go to |back to |return to )?(light day|vacation|emergency|normal)(?: mode)?$", t)
        if m:
            return self.set_mode({"light day": "light", "vacation": "vacation",
                                  "emergency": "emergency", "normal": "normal"}[m[1]])
        if re.match(r"^(?:i (?:have )?)?(?:gate (?:cleared|done|finished)|cleared the gate)$", t):
            return self.gate_cleared()
        if re.match(r"^(?:i )?slept (?:on time|well|early|regularly)(?: last night)?$", t):
            return self.do_sleep()
        if re.match(r"^(?:review forgot|i forgot (?:the )?review|forgot (?:the )?review)$", t):
            return self.review_done("forgot")
        if re.match(r"^(?:review easy|review was easy|easy review|remembered it very well)$", t):
            return self.review_done("easy")
        if re.match(r"^(?:(?:i did my|all) )?reviews? (?:(?:is|are) )?(?:done|complete|completed)$|^i remembered(?: it)?$|^got it right$", t):
            return self.review_done()
        if t in ("weekly report", "show weekly report", "my week", "week report"):
            return self.weekly_report()
        if t in ("check photo", "check my photo", "check my working", "mark my photo", "photo answer"):
            return "__photo__"
        m = re.search(r"^(?:log|record|save) (?:a )?mistake\b(.*)", t) or re.search(r"^mistake\b(.*)", t)
        if m:
            rest = m.group(m.lastindex).strip(" ,:.")
            subj = find_subject(rest)
            cat = "concept" if re.search(r"\bconcept\b", rest) else "fact" if re.search(r"\b(fact|forgot a fact|missing)\b", rest) else "careless"
            for w in ("careless", "concept", "fact"):
                rest = re.sub(r"\b" + w + r"\b", "", rest, count=1)
            if subj:
                for w in SUBJECT_WORDS[subj]:
                    rest = re.sub(r"\b" + re.escape(w) + r"\b", "", rest, count=1)
            rest = re.sub(r"^\s*(in|for|on|,|:)\s+", "", rest.strip(" ,:.")).strip()
            return self.log_mistake(subj, cat, rest)
        m = re.search(r"^predict\b\s*(.*?)\s*(\d+)(?:\s*(?:out of|over|/)\s*(\d+))?\s*$", t)
        if m:
            name = m.group(1).strip() or "Paper"
            subj = find_subject(name)
            return self.predict(subj or name.title(), int(m.group(2)), int(m.group(3) or 100))
        m = re.match(r"^(actual|i got|got|i scored|scored)\b\D{0,12}(\d+)(?:\s*(?:marks?|%|points?|out of \d+|/\s*\d+))?$", t)
        if m:
            return self.actual(int(m.group(2)))
        m = re.match(r"^add (an |a )?(exam|test|project|competition|exhibition)\b\s*(.*)", t)
        if m:
            rest = m.group(3)
            d = parse_date(rest)
            if not d:
                return "I did not catch the date. Say, for example: add exam physics test on 20 December."
            name = re.split(r"\b(on|at|in|by)\b", rest)[0].strip().title() or m.group(2).title()
            return self.add_exam(name, d)
        if re.match(r"^(?:i )?(?:have )?(?:done|finished|completed|did)\b", t) or re.search(r"\b(?:done|finished|completed)$", t):
            act = self.s["active"]
            if act and re.fullmatch(r"(?:i )?(?:have )?(?:done|finished|completed|did)(?: it)?", t):
                return self.do_quest(act["id"])
            sk = [q for q in self.quests_for()[0] if q["id"].startswith("sk") and not self.day()["q"].get(q["id"])]
            if sk:
                hit = [q for q in sk if q["title"].split(": ", 1)[1].rsplit(" (", 1)[0].lower() in t]
                if hit:
                    return self.do_quest(hit[0]["id"])
                if re.search(r"\bskill\b", t):
                    pick = next((q for q in sk if act and act["id"] == q["id"]), None)
                    if not pick:
                        words = set(w for w in re.findall(r"[a-z]{5,}", t) if w != "skill")
                        scored = [(len(words & set(re.findall(r"[a-z]{5,}", q["title"].lower()))), -i, q) for i, q in enumerate(sk)]
                        pick = max(scored)[2]
                    return self.do_quest(pick["id"])
            if re.search(r"\bafter\b", t) and self.day_has("after"):
                return self.do_quest("after")
            if re.search(r"\b(paper|past paper|dungeon)\b", t):
                return self.do_quest("paper")
            if re.search(r"\bmake ?-?up\b", t):
                return self.do_quest("makeup")
            if re.search(r"\b(speak|speaking)\b", t):
                return self.do_quest("speak")
            if re.search(r"\bcareer\b", t):
                return self.do_quest("career")
            if re.search(r"\b(learn|learned|lesson)\b", t):
                return self.lesson_done("")
            if re.search(r"\b(practice|practise|questions)\b", t):
                return self.do_quest("practice")
            if re.search(r"\b(recall|review|revision)\b", t):
                return self.do_quest("recall")
        return "UNKNOWN"


# ----------------------------------------------------------------- first message (guide for a new player)
AL_EXAM_EST = "2028-08-01"   # my estimate, not confirmed


def guide_pages():
    left = (dt.date.fromisoformat(AL_EXAM_EST) - dt.date.today()).days
    return [
        ("[SYSTEM] First message",
         "[SYSTEM] A new gate has opened after the O/L: the Advanced Level.\n\n"
         "You are new here, and that is fine. Every hunter starts at the bottom. This guide explains the A/L from the very beginning, in simple words.\n\n"
         "Your goal: a university place through the physical science stream, and after that a career in investing money and serving people. The A/L is the gate to that goal.\n\n"
         "The A/L is much bigger and deeper than the O/L. Combined Maths alone has 600 teaching periods over six terms. It is a real fight, and that is why this System exists.\n\n"
         "Read one page at a time. Press Next."),
        ("What the A/L is",
         "The A/L is the national exam after Grades 12 and 13. It is the main way into a Sri Lankan state university.\n\n"
         "- You study for two years, usually from about age 17 to 19.\n"
         "- The exam is held once a year, usually in August. Results take months.\n"
         "- You can take it in Sinhala, Tamil or English.\n"
         "- You sit three main subjects from one stream, plus three common papers: General English, General IT and the Common General Test. The common papers do not count in university selection.\n"
         "- To qualify for any university you need at least an S in all three main subjects at one sitting, and at least 30% in the Common General Paper. You get at most three attempts.\n\n"
         "Sources: UGC Student Handbook 2025/26 and Wikipedia."),
        ("Your stream and subjects",
         "You chose the physical science stream.\n\n"
         "- Combined Mathematics: Pure Mathematics and Applied Mathematics, each with its own paper.\n"
         "- Physics: 11 units, from mechanics and waves to electricity and modern physics.\n"
         "- Chemistry: 14 units, from atomic structure and bonding to organic chemistry, equilibrium and electrochemistry. Its table lists 600 periods.\n\n"
         "Engineering at six universities, including Moratuwa and Sri Jayewardenepura, is offered under the physical science stream. Medicine is listed under the Biological Science stream, so it is not your route."),
        ("How it is marked",
         "Each subject gets a grade: A, B, C, S or F. S is the lowest pass.\n\n"
         "Grades are only the entry ticket. University places are ranked by the Z-score. The Department of Examinations calculates it from your mark, the average mark of everyone in that subject that year, and how spread out the marks were:\n\n"
         "     Z = (your mark - subject average) / spread of marks\n\n"
         "A tutoring site says your final Z-score is the average of your three subject Z-scores. That is not official, so I will confirm it before we set targets.\n\n"
         "What it means: you are ranked against everyone else that year. The System will aim you at being clearly above the average in each subject, not at one fixed mark."),
        ("The university seat",
         "Each course fills its seats in three ways (UGC handbook 2025/26):\n"
         "- 40% island-wide merit: the highest Z-scores in the country.\n"
         "- 55% district quota: shared among the 25 districts by population.\n"
         "- 5% for 16 disadvantaged districts.\n\n"
         "After the results the UGC publishes a cut-off Z-score for each course. Above it, you can get the course.\n\n"
         "The odds, honestly: in 2025, 281,810 people sat the A/L and 176,527 qualified (62.64%, Department of Examinations). State universities take about 40,000 to 42,000 students a year (UGC figure, year not stated). That is about 1 in 7 of the people who sit the exam, and about 1 in 4 of those who qualify.\n\n"
         "Your schoolmates said 8%. My numbers give about 14%, and the exact figure depends on how you count. The message is the same: passing is not enough, you must rank high."),
        ("Your two years",
         "Grade 12 is Terms 1 to 3 and Grade 13 is Terms 4 to 6 in the official syllabus.\n\n"
         "- Classes start after the O/L results. The date is not confirmed.\n"
         "- The A/L is expected around August 2028. That is my estimate, not confirmed. From today that is about %d days.\n"
         "- Your own rule: finish the whole syllabus about 6 months before the exam, then spend the last stretch only on past papers and weak spots.\n\n"
         "So the plan has three eras: learn Grade 12, learn Grade 13, then hunt papers. The System will fix the real dates when the facts are confirmed." % left),
        ("How the System plays with you",
         "- Daily quests: Learn one unit, Practice 10 questions on it, then Recall and mistake review. Each shows its minutes.\n"
         "- Dungeons are past papers only. You hunt a paper under time, and the System sorts every lost mark by unit.\n"
         "- Mistakes are logged and come back after 1, 2, 4, 8, 16 and 32 days.\n"
         "- MP comes from results, not hours. Resolve counts the days you showed up and never goes down.\n"
         "- Ranks go from E to S. Keys open gates for each rank.\n"
         "- Vacation and emergency modes exist. Say \"help\" to see every command.\n\n"
         "- Quest alerts pop up in the middle of the screen with a beep. Say accept or refuse. Refusing or missing work costs MP and the work comes back as make-up.\n"
         "- Your rank colour lights the border: E plain, D neon blue, C sapphire, B crystal blue, A French violet, S wisteria.\n"
         "- Every level up unlocks a secret study tip. Say tips.\n\n"
         "The camera hand-sign check (opencv + mediapipe) and offline voice are optional and need extra installs."),
        ("Your first steps",
         "1. Tell the System your tuition days, for example: tuition days thursday friday sunday.\n"
         "2. Say \"syllabus\" to see which unit you are on in each subject.\n"
         "3. Send your past papers after 17 December.\n"
         "4. Say \"what next\" any time you do not know what to do.\n\n"
         "[SYSTEM] Begin when you are ready, Hunter."),
    ]


def system_guide_pages():
    """How to use this System: what each part does and how to talk to it."""
    return [
        ("[SYSTEM] How to use the System",
         "This is the System guide. It explains how this app works. (The A/L guide explains the exam itself: say \"al guide\".)\n\n"
         "You talk to it, it answers in writing and with sound effects. It never speaks.\n\n"
         "Say \"what next\" any time. Say \"commands\" for the full list. Read one page at a time. Press Next."),
        ("Talking to the System",
         "- Type a command in the box at the bottom of the chat and press Send. Say \"commands\" for the full list.\n"
         "- When a quest alert comes, press the big Accept or Refuse button.\n"
         "- The tabs at the bottom show Today, Skills, Memory box, Status, Inbox and Settings.\n"
         "- If it understands you wrongly it asks \"Did you mean...?\" Say yes or no."),
        ("Alerts on your phone",
         "The System sends a phone notification that says to open THE SYSTEM. Tap it and the app opens on the message.\n\n"
         "- A small notification stays on while the System watches the time. Do not remove it.\n"
         "- Quiet hours (20:30 to 03:30 unless you change them) stay silent; messages wait for the morning.\n"
         "- API keys are typed in Settings and kept only on this phone."),
        ("Quests, MP and levels",
         "- Each day the System gives quests: learn a unit, practise questions, recall and review mistakes. Say \"accept\" or \"refuse\" when a quest alert appears.\n"
         "- MP comes from results, not hours. Learning or watching a lesson gives no MP. Clearing a gate gives 100 MP plus 20 MP for each lesson of that course.\n"
         "- You can unlock any course yourself: say \"unlock course physics 5\" and \"go to lesson 3\".\n"
         "- Level 1 needs 100 MP. Every next level needs 30 MP more than the one before.\n"
         "- Refusing or missing work costs MP, and the work comes back as make-up.\n"
         "- Resolve counts the days you showed up. It never goes down."),
        ("Ranks, aura and the S trial",
         "Ranks follow your level out of 100: E below 10, D from 10, C from 30, B from 50, A from 70, S from 90. Your rank colours the border: E plain, D neon blue, C sapphire, B crystal blue, A French violet, S wisteria.\n\n"
         "Aura grows from your stats and is also needed for each rank. To become S you must also pass the Professor Trial: three papers in each subject with an average of 90 or more and none under 80, and one AI-checked challenge for each subject. In other words, you must be able to challenge the person who sets the paper.\n\n"
         "Every level up unlocks a secret study tip. Say \"tips\"."),
        ("Mistakes, papers and dungeons",
         "- Log every mistake. It comes back after 1, 3, 7 and 14 days for a review.\n"
         "- Dungeons are past papers only. Do one under time, then tell the System your marks; it sorts the lost marks by unit.\n"
         "- Say \"mark my answers\" to send a photo of your work to be checked, and \"show the mark folder\" to see the results.\n"
         "- Predict your mark before you check it. The gap shows how well you really know the work."),
        ("Rewards",
         "There is no shop now. Rewards come when you reach a new rank (D at level 10, C at 30, B at 50, A at 70, S at 90). Each one is a real help for your goal, and you ask a parent for it.\n\n"
         "Finishing a course gives a KEY and opens a dungeon. A dungeon needs one key. Once a month the Demon Castle opens (knowledge, accuracy, speed). \n\nYou earn magic points (MP) for work. A dungeon (a marked past paper) gives levels: within 10% of your last one = +1 level, and +1 more for every 10% above it."),
        ("Modes, panels and privacy",
         "- Vacation, emergency and light-day modes exist. Nothing is ever taken away in them. Declare vacation before it starts.\n"
         "- Notices come as phone notifications. Quiet hours stay silent.\n"
         "- Everything is stored on this phone, in the app's private folder.\n"
         "- Photos and questions you send to the AI go to Google or Anthropic, depending on the key you set."),
        ("Be careful with the AI, and begin",
         "The AI can be wrong, especially about Maths, Physics and Chemistry facts. Check anything important against your textbook, your teacher and past papers before you trust it.\n\n"
         "If the AI says the limit is used up, wait; the free daily limit resets about 12:30 pm Sri Lanka time.\n\n"
         "First steps: say \"syllabus\", then \"what next\". Say \"al guide\" to read about the A/L itself.\n\n"
         "[SYSTEM] Begin when you are ready, Hunter."),
    ]


# ----------------------------------------------------------------- research skill
GEMINI_HOST = "generativelanguage.googleapis.com"
_GM = {"model": None}
LAST = {"sources": []}   # grounding sources (title, uri) of the last search answer
MAX_FILE = 7 * 1024 * 1024
MIMES = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp", ".pdf": "application/pdf"}


def online(timeout=3):
    for host in (GEMINI_HOST, "api.anthropic.com"):
        try:
            socket.create_connection((host, 443), timeout).close()
            return True
        except OSError:
            continue
    return False


def ai_provider(state):
    """Gemini key first (free tier), then Anthropic. Keys come from the environment or from the app's settings."""
    st = state["settings"]
    g = os.environ.get("GEMINI_API_KEY") or st.get("gemini_key", "")
    if g:
        return "gemini", g
    a = os.environ.get("ANTHROPIC_API_KEY") or st.get("api_key", "")
    if a:
        return "anthropic", a
    return "", ""


def api_key(state):
    return ai_provider(state)[1]


def gemini_model(key):
    if os.environ.get("SYSTEM_GEMINI_MODEL"):
        return os.environ["SYSTEM_GEMINI_MODEL"]
    if _GM["model"]:
        return _GM["model"]
    pick = "gemini-flash-latest"
    try:
        import requests
        r = requests.get("https://%s/v1beta/models?pageSize=200" % GEMINI_HOST, headers={"x-goog-api-key": key}, timeout=15)
        names = [m["name"].split("/", 1)[1] for m in r.json().get("models", [])
                 if "generateContent" in m.get("supportedGenerationMethods", [])]
        if names and pick not in names:
            bad = ("lite", "live", "tts", "image", "audio", "embedding", "thinking", "exp", "vision", "learnlm", "transcribe", "translate")
            cands = sorted(n for n in names if "flash" in n and not any(b in n for b in bad))
            if cands:
                pick = cands[-1]
    except Exception:
        pass
    _GM["model"] = pick
    return pick


def file_part(path):
    import base64
    ext = os.path.splitext(path)[1].lower()
    if ext not in MIMES:
        raise ValueError("Unsupported file type: " + os.path.basename(path))
    if os.path.getsize(path) > MAX_FILE:
        raise ValueError(os.path.basename(path) + " is bigger than 7 MB. Take a smaller photo.")
    with open(path, "rb") as f:
        return MIMES[ext], base64.b64encode(f.read()).decode("ascii")


def llm(state, prompt, files=None, search=False, want_json=False, max_tokens=4000, timeout=120):
    """One call to whichever AI key you set. Returns (ok, text_or_error, searched).
    files = list of (mime, base64). searched is True only if the answer was really grounded in a web search."""
    prov, key = ai_provider(state)
    if not prov:
        return False, "No AI key yet. Type: gemini key YOUR_KEY", False
    try:
        import requests
    except ImportError:
        return False, "Install requests first: pip install requests", False
    files = files or []
    try:
        if prov == "gemini":
            parts = [{"text": prompt}] + [{"inline_data": {"mime_type": m, "data": d}} for m, d in files]

            def call(model, with_search):
                url = "https://%s/v1beta/models/%s:generateContent" % (GEMINI_HOST, model)
                body = {"contents": [{"role": "user", "parts": parts}], "generationConfig": {"maxOutputTokens": max_tokens}}
                if with_search:
                    body["tools"] = [{"google_search": {}}]
                elif want_json:
                    body["generationConfig"]["responseMimeType"] = "application/json"
                return requests.post(url, headers={"x-goog-api-key": key, "content-type": "application/json"},
                                     json=body, timeout=timeout)
            # The free plan has a small separate daily limit for each model, and an even smaller one for web search.
            # So: try with search, then without search, then the next model, before giving up.
            models = []
            for mname in (gemini_model(key), "gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-flash-lite-latest"):
                if mname not in models:
                    models.append(mname)
            r, searched, why = None, search, ""
            for mname in models:
                for ws in ([True, False] if search else [False]):
                    r = call(mname, ws)
                    searched = ws
                    if r.status_code == 429:
                        try:
                            why = (r.json().get("error") or {}).get("message", "")[:160]
                        except Exception:
                            why = ""
                        continue
                    if ws and r.status_code != 200:      # search not allowed for this model/key: try without it
                        continue
                    break
                if r is not None and r.status_code not in (429,):
                    break
            if r.status_code == 429:
                return False, ("Google says the free AI limit is used up (every model I tried). %s The daily limit resets about 12:30 pm Sri Lanka time. "
                               "To avoid it: use a key from a project with billing, or ask Claude here." % ("Reason: " + why if why else "")), False
            if r.status_code != 200:
                return False, "The AI refused (%s): %s" % (r.status_code, r.text[:200]), False
            cands = r.json().get("candidates", [])
            text = "".join(p.get("text", "") for c in cands[:1] for p in c.get("content", {}).get("parts", []))
            if not text:
                return False, "The AI gave an empty answer. Try again.", False
            gm = cands[0].get("groundingMetadata") or {}
            LAST["sources"] = [((c.get("web") or {}).get("title", ""), (c.get("web") or {}).get("uri", ""))
                               for c in gm.get("groundingChunks", []) if c.get("web")]
            if searched and not gm:
                searched = False
            return True, text, searched
        content = [{"type": "document" if m == "application/pdf" else "image",
                    "source": {"type": "base64", "media_type": m, "data": d}} for m, d in files]
        content.append({"type": "text", "text": prompt})
        body = {"model": MODEL, "max_tokens": max_tokens, "messages": [{"role": "user", "content": content}]}
        if search:
            body["tools"] = [{"type": "web_search_20250305", "name": "web_search", "max_uses": 6}]
        r = requests.post("https://api.anthropic.com/v1/messages",
                          headers={"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
                          json=body, timeout=timeout)
        if r.status_code != 200:
            return False, "The AI refused (%s): %s" % (r.status_code, r.text[:200]), False
        text = "".join(b.get("text", "") for b in r.json().get("content", []) if b.get("type") == "text")
        return (True, text, search) if text else (False, "The AI gave an empty answer. Try again.", False)
    except Exception as e:  # noqa
        return False, "The AI call failed: %s" % e, False


def parse_json_block(text):
    if not isinstance(text, str):
        return None
    a, b = text.find("{"), text.rfind("}")
    if a == -1 or b <= a:
        return None
    try:
        return json.loads(text[a:b + 1])
    except Exception:
        return None


def research_prompt(state):
    lvl, _, _ = level_of(state["xp"])
    brief = {
        "today": today_s(),
        "stream_decided": state["stream"],
        "o_l_papers": [e for e in state["exams"] if e["name"].startswith("O/L")],
        "system_level": lvl, "resolve_days": len(state["resolve_days"]),
        "mistakes_logged": len(state["mistakes"]),
        "goal": "Get into a Sri Lankan university from the Colombo district via the A/L physical science stream, "
                "then a career in investing money and serving people. Studies in Sinhala medium for A/L.",
        "roadmap": state["roadmap"],
    }
    return (
        "You are the research skill inside a study app for a Sri Lankan student (age about 16) finishing the GCE O/L in December 2026 and then starting the A/L. "
        "Use web search to check the facts in the roadmap below against current official or reputable Sri Lankan sources "
        "(Department of Examinations, UGC, Ministry of Education, major news). Check: O/L dates and results timing, when A/L classes "
        "start for his batch, the A/L exam date for his batch, A/L physical science subject combinations, Z-score and district quota "
        "rules, and anything that changes his plan. Then judge whether his current state is good, at risk, or off track.\n"
        "Reply with ONLY JSON of this shape:\n"
        '{"verdict":"on_track|at_risk|off_track","summary":"2-3 simple sentences",'
        '"changes":[{"phase":"<roadmap id>","field":"start|end|note|status","new":"<value>","why":"short","source":"<url>"}],'
        '"warnings":["short"],"next_steps":["short, concrete, doable this week"]}\n'
        "Only include a change when you have a source URL. Use simple English. If you cannot verify something, say so in warnings.\n\n"
        "STATE:\n" + json.dumps(brief, ensure_ascii=False)
    )


def run_research(state, lock=None):
    """Returns (ok, message). Applies verified changes to state['roadmap'] and records the result."""
    from contextlib import nullcontext
    if not api_key(state):
        return False, "No AI key. Type: gemini key YOUR_KEY   or use 'Copy research prompt' and paste it into Claude."
    if not online():
        return False, "No internet right now. I will try again when you are online."
    ok, text, searched = llm(state, research_prompt(state), search=True, max_tokens=4000, timeout=180)
    if not ok:
        return False, text
    data = parse_json_block(text)
    if data is None:
        return False, "I got an answer I could not read. Try again later."
    if not searched:
        data["changes"] = []
        data["warnings"] = ["This key could not use web search, so nothing was checked on the web and no dates were changed. Ask Claude to verify."] + list(data.get("warnings", []))
    if searched and LAST["sources"]:   # keep only changes whose source site really appeared in the search results
        doms = {t.lower() for t, _u in LAST["sources"] if t}
        ok_ch = []
        for c in data.get("changes", []):
            host = re.sub(r"^https?://(www\.)?", "", str(c.get("source", ""))).split("/")[0].lower()
            if any(host.endswith(d.replace("www.", "")) or d.replace("www.", "").endswith(host) for d in doms if host):
                ok_ch.append(c)
        data["changes"] = ok_ch
    with (lock or nullcontext()):
        msg = apply_research(state, data)
    if searched and LAST["sources"]:
        state["research"]["sources"] = [t for t, _u in LAST["sources"]][:8]
        msg += " Sources searched: " + ", ".join(t for t, _u in LAST["sources"][:4]) + "."
    return True, msg


def run_marking(state, paper, scheme, answers):
    """Mark photographed answers against the official marking scheme. Returns (ok, data_or_error)."""
    try:
        files = [file_part(x) for x in list(paper) + list(scheme) + list(answers)]
    except (ValueError, OSError) as e:
        return False, str(e)
    prompt = (
        "You are a strict but fair Sri Lankan GCE A/L examiner. The attached files are, in order: %d question paper file(s), "
        "%d official marking scheme file(s), then %d photo(s) of the student's handwritten answers. "
        "Mark ONLY with the marking scheme. If a page is unreadable or you cannot find the scheme for a question, list it in "
        "\"unreadable\" and do not guess marks for it. Reply with ONLY JSON of this shape: "
        '{"subject":"Pure Maths|Applied Maths|Physics|Chemistry|Other","unit":"short unit name","unreadable":["1(a)"],'
        '"questions":[{"q":"1(a)","awarded":2,"out_of":3,"reason":"short, simple English","cause":"careless|fact|concept|none"}],'
        '"advice":"two simple sentences"}'
    ) % (len(paper), len(scheme), len(answers))
    ok, text, _ = llm(state, prompt, files=files, want_json=True, max_tokens=4000, timeout=180)
    if not ok:
        return False, text
    data = parse_json_block(text)
    if data is None:
        return False, "I got a marking I could not read. Try again with clearer photos."
    return True, data


def run_opps(state, lock=None):
    """Search for competitions and exhibitions on his path. Needs real web search; otherwise it invents nothing."""
    from contextlib import nullcontext
    if not api_key(state):
        return False, "No AI key. Type: gemini key YOUR_KEY   or ask Claude to find competitions."
    if not online():
        return False, "No internet right now."
    prompt = (
        "Today is %s. Search the web for upcoming competitions, olympiads, science exhibitions, coding or robotics contests, and "
        "university open days in Sri Lanka in the next 12 months that suit a student starting A/L physical science "
        "(Combined Maths, Physics, Chemistry). Only include items that have a specific date and an official or news URL. "
        'Reply with ONLY JSON: {"items":[{"name":"","date":"YYYY-MM-DD","url":"","why":"one short sentence"}]}' % today_s())
    ok, text, searched = llm(state, prompt, search=True, max_tokens=3000, timeout=180)
    if not ok:
        return False, text
    if not searched:
        return False, "This key has no web search, so I searched nothing and invented nothing. Ask Claude here: find competitions."
    data = parse_json_block(text)
    if data is None:
        return False, "I got an answer I could not read. Try again later."
    with (lock or nullcontext()):
        return True, apply_opps(state, data)


def apply_opps(state, data):
    today = dt.date.today()
    names = {e["name"].lower() for e in state["exams"]}
    added = []
    for it in data.get("items", []):
        try:
            d = dt.date.fromisoformat(str(it.get("date", ""))[:10])
        except ValueError:
            continue
        name = str(it.get("name", "")).strip()[:60]
        url = str(it.get("url", ""))
        if not name or not url.startswith("http") or d < today or (d - today).days > 550:
            continue
        full = "Competition: " + name
        if full.lower() in names:
            continue
        state["next_id"] += 1
        state["exams"].append({"id": "i%d" % state["next_id"], "name": full, "date": d.isoformat(), "url": url[:200]})
        names.add(full.lower())
        added.append("%s on %s (%s)" % (name, d.isoformat(), url[:80]))
    state["opps_last"] = today_s()
    if not added:
        return "No new competitions found with a date and a link."
    return "Found %d: %s. They are on your exam list, with alerts before each date." % (len(added), "; ".join(added[:4]))


def apply_research(state, data):
    applied = []
    ids = {p["id"]: p for p in state["roadmap"]}
    for c in data.get("changes", []):
        p = ids.get(c.get("phase"))
        if not p or c.get("field") not in ("start", "end", "note", "status") or not c.get("source"):
            continue
        old = p.get(c["field"])
        if old == c["new"]:
            continue
        p[c["field"]] = str(c["new"])[:300]
        p["verified"] = "web, " + today_s()
        applied.append({"phase": p["title"], "field": c["field"], "old": old, "new": p[c["field"]],
                        "why": str(c.get("why", ""))[:200], "source": str(c["source"])[:200]})
    state["research"] = {"last": today_s(), "verdict": data.get("verdict", "unknown"),
                         "summary": str(data.get("summary", ""))[:500], "changes": applied,
                         "warnings": [str(w)[:200] for w in data.get("warnings", [])][:6],
                         "next_steps": [str(w)[:200] for w in data.get("next_steps", [])][:6]}
    words = {"on_track": "on track", "at_risk": "at risk", "off_track": "off track"}
    return "Research done. You are %s. %s %d roadmap change%s." % (
        words.get(state["research"]["verdict"], "unclear"), state["research"]["summary"],
        len(applied), "" if len(applied) == 1 else "s")


# ----------------------------------------------------------------- voice wake word
WAKE_FILLER = ("hey", "ok", "okay", "hi", "hello", "yo")
WAKE_ALIASES = {"system", "sistem", "systems", "zeno", "xeno", "zino", "jeno", "geno", "gino", "jino", "xino", "sino", "seno",
                "zenno", "zenu", "zeeno", "seeno", "zeenu", "zenon", "zenos", "jenno", "zenoh"}
WAKE_NEVER = {"zero", "hero", "demo", "video", "know", "now", "nine", "zone", "scene", "seen", "gene", "jeans", "dino", "send"}
BARE_WORDS = {"confirm", "decline", "exercised", "gamble", "accept", "refuse", "next", "back", "previous", "begin", "close", "cancel", "show", "open", "done", "skip",
              "yes", "no", "yeah", "yep", "nope"}


def _wake_key(w, fold):
    """A rough 'how it sounds' spelling, so Gino / Jeno / Xeno / Zeeno all become 'zeno'."""
    w = re.sub(r"[^a-z]", "", w.lower())
    if not w:
        return ""
    if fold:
        w = re.sub(r"^(ts|sh|ch|kh)", "z", w)
        if w[0] in "xjgcs":
            w = "z" + w[1:]
    w = w.replace("ee", "e").replace("ea", "e").replace("oh", "o").replace("y", "e").replace("i", "e")
    w = re.sub(r"[uah]$", "o", w)
    return re.sub(r"(.)\1+", r"\1", w)


def is_wake(word, wake):
    """True if a heard word is the wake name (Zeno by default), a known mishearing, a word that sounds like it, or 'system'."""
    w = re.sub(r"'s$", "", word.lower().strip(" .,!?'\""))
    wake = (wake or "system").lower()
    if not w:
        return False
    if w == wake or w in WAKE_ALIASES:
        return True
    if len(w) < 3 or w in WAKE_NEVER:
        return False
    fold = wake[:1] in "zxjgcs"
    ka, kb = _wake_key(w, fold), _wake_key(wake, fold)
    if not ka or not kb or abs(len(ka) - len(kb)) > 1:
        return False
    return difflib.SequenceMatcher(None, ka, kb).ratio() >= 0.88


def phrase_rms(audio):
    """How loud the VOICED part of a heard phrase is (a nearby voice is loud, a far voice or a TV is quiet).
    Only the voiced 20 ms frames count, so the silence before and after the words no longer drags a real
    command below the threshold."""
    import array
    raw = audio.get_raw_data(convert_width=2)
    a = array.array("h")
    a.frombytes(raw[: len(raw) // 2 * 2])
    n = len(a)
    if not n:
        return 0.0
    rate = getattr(audio, "sample_rate", 16000) or 16000
    frame = max(160, rate // 50)
    levels = []
    for i in range(0, n - frame + 1, frame):
        seg = a[i:i + frame:4]
        levels.append((sum(x * x for x in seg) / float(len(seg))) ** 0.5)
    if not levels:
        seg = a[:: max(1, n // 2000)]
        return (sum(x * x for x in seg) / float(len(seg))) ** 0.5
    ranked = sorted(levels, reverse=True)
    ref = ranked[min(len(ranked) - 1, len(ranked) // 10)]        # about the 90th percentile: a voiced frame even in a short word
    voiced = [x for x in levels if x >= 0.5 * ref]
    return sum(voiced) / float(len(voiced))


def near_ok(rms, hist, energy):
    """Only the voice closest to the microphone counts: not far below the room's speech threshold and not
    far quieter than the phrases already accepted from you."""
    floor = 0.9 * energy
    if len(hist) >= 5:
        srt = sorted(hist)
        floor = max(floor, 0.4 * srt[len(srt) // 2])
    return rms >= floor


HEARD_FIX = {"clothes": "close", "cloths": "close", "clothe": "close", "clothed": "close", "claws": "close", "cloze": "close",
             "klose": "close", "closed": "close", "clothing": "close"}


def _split_wake(text, wake):
    """-> (had_wake_name, words_after_it). Known mishearings of command words are corrected (clothes -> close)."""
    words = [HEARD_FIX.get(w, w) for w in re.sub(r"[,;:]", " ", text.lower()).split() if w]
    while words and words[0].strip(".!?") in WAKE_FILLER:
        words = words[1:]
    if len(words) >= 2 and not is_wake(words[0], wake) and is_wake(words[0] + words[1], wake):
        words = [words[0] + words[1]] + words[2:]          # "zee no" -> "zeeno"
    if words and is_wake(words[0], wake):
        return True, words[1:]
    return False, words


def _cand_score(text, wake, ctx, bare):
    had, words = _split_wake(text, wake)
    rest = " ".join(words).strip(" .,!?")
    if not rest:
        sc = 1.0 if had else 0.0
    else:
        rc = route_command(rest)
        if rc:
            sc = 3.0 if rc[0] == "run" else 2.0
        elif ctx and rest in bare:
            sc = 2.5
        elif had:
            sc = 1.0
        else:
            sc = 0.0
    return sc + (0.3 if had else 0.0)


def pick_candidate(primary, secondary, wake, ctx=None, bare=BARE_WORDS):
    """Several guesses from one or two engines: keep the one that is a real command.
    'primary' guesses are all eligible. 'secondary' guesses (the second opinion from the offline model) only win when
    they are a certain command AND the main engine heard no command in a short phrase. A long sentence the main
    engine understood (for the AI to answer) is never replaced."""
    best, best_s, best_len = None, -1.0, 0
    for i, t in enumerate(primary):
        if not t:
            continue
        sc = _cand_score(t, wake, ctx, bare) - 0.02 * i
        if sc > best_s:
            best, best_s = t, sc
            best_len = len(_split_wake(t, wake)[1])
    if best is None or (best_s < 2.0 and best_len <= 3):
        for i, t in enumerate(secondary):
            if not t:
                continue
            sc = _cand_score(t, wake, ctx, bare) - 0.02 * (len(primary) + i)
            if sc >= 2.9 and sc > best_s:
                best, best_s = t, sc
    return best


def wake_decision(v, text, ctx, now, bare, wake="system"):
    """What to do with a heard phrase. The wake name alone arms a 10-second window for the next phrase, so
    'System ... (pause) ... what next' works. Returns the command text, 'ARMED', or None."""
    if OPEN_MIC["on"] and text.strip():
        had0, w0 = _split_wake(text, wake)
        return (" ".join(w0).strip(" .,!?") or "ARMED") if had0 else text.strip(" .,!?")
    had, words = _split_wake(text, wake)
    if had:
        rest = " ".join(words).strip(" .,!?")
        if not rest:
            v["armed"] = now + 10
            return "ARMED"
        v["armed"] = 0
        return rest
    low = " ".join(words).strip(" .,!?")
    if now < v.get("armed", 0) and low:
        v["armed"] = 0
        return low
    if ctx and low in bare:
        return low
    return None


# ----------------------------------------------------------------- self test and health (they never change your real progress)
LIVE = {"voice": False, "phone": False}      # the window keeps these two up to date for "system health"
SAVE_INFO = {"t": 0.0, "ok": None, "err": ""}


def _st_add(res, status, rule, expected, actual, note=""):
    res.append({"s": status, "rule": rule, "exp": str(expected), "act": str(actual), "note": note})


def selftest_main(work_dir, real_dir=None):
    """Check every rule against the REAL code, in a safe copy of your state, with a fake clock and no network.
    Writes selftest_report.txt and selftest_summary.txt into work_dir and returns the list of result lines."""
    global APP_DIR, STATE_FILE, today_s, llm, online, QUIET_FROM, QUIET_TO
    import copy
    import tempfile
    import shutil
    import http.client
    real_dir = real_dir or APP_DIR
    keep = (APP_DIR, STATE_FILE, today_s, llm, online, QUIET_FROM, QUIET_TO, USELOG_WIN[:])
    res = []
    cur = {"d": "2026-12-21"}
    today_s = lambda: cur["d"]                       # noqa: E731  (the fake clock)
    llm = lambda *a, **k: (False, "no network in the self test", False)     # noqa: E731
    online = lambda *a, **k: False                   # noqa: E731
    os.makedirs(work_dir, exist_ok=True)
    home = os.path.join(work_dir, "home")
    os.makedirs(os.path.join(home, "packs"), exist_ok=True)
    APP_DIR = home
    STATE_FILE = os.path.join(home, "state.json")
    _SECRETS_LAST[0] = None
    rp = os.path.join(real_dir, "packs")
    if os.path.isdir(rp):
        for f in os.listdir(rp):
            if f.lower().endswith(".json"):
                shutil.copyfile(os.path.join(rp, f), os.path.join(home, "packs", f))
    ex_dir = [0]

    def newdir():
        global APP_DIR, STATE_FILE
        ex_dir[0] += 1
        d = os.path.join(work_dir, "t%d" % ex_dir[0])
        os.makedirs(os.path.join(d, "packs"), exist_ok=True)
        APP_DIR, STATE_FILE = d, os.path.join(d, "state.json")
        _SECRETS_LAST[0] = None
        LOAD_NOTE[0] = ""
        return d

    def base_state(d="2026-12-21"):
        cur["d"] = d
        s = default_state()
        s["settings"].update({"diary": False, "words_asked": [w[0] for w in WORD_SLOTS]})
        s["setup"], s["onboarded"] = None, True
        s["al_start"], s["first_open"] = "2026-12-18", "2026-12-18"
        return s

    def mk(d="2026-12-21", d_func=None):
        s = base_state(d)
        if d_func:
            d_func(s)
        return Engine(state=s)

    def run(name, fn):
        try:
            fn()
        except Exception as ex:      # the test itself broke: that is a failure to look at
            _st_add(res, "FAIL", name + " (the test crashed)", "the test runs", "%s: %s" % (type(ex).__name__, str(ex)[:160]), "crash")

    def chk(rule, cond, exp, act, note=""):
        _st_add(res, "PASS" if cond else "FAIL", rule, exp, act, note)

    def nt(rule, why):
        _st_add(res, "NOT TESTED", rule, "-", why)

    # ---------------------------------------------------------------- 1 DATA
    def g1():
        d = newdir()
        e = mk("2026-12-21")
        e.s["xp"], e.s["days"] = 500, {"x": {}}
        e.save()
        cur["d"] = "2026-12-22"
        e.s["xp"] = 600
        e.save()
        with open(STATE_FILE, "w") as f:
            f.write('{"xp": 12, "da')
        got = load_state()
        chk("1.1 A damaged state.json restores from the newest good backup", got["xp"] == 500 and bool(LOAD_NOTE[0]),
            "xp 500 from the backup and a message", "xp %s, message: %s" % (got["xp"], "yes" if LOAD_NOTE[0] else "no"))
        LOAD_NOTE[0] = ""
        d = newdir()
        e = mk("2026-12-21")
        e.s["xp"], e.s["days"] = 300, {"a": {}}
        e.save()
        for i in range(10):
            cur["d"] = "2027-02-%02d" % (i + 1)
            e.s["xp"], e.s["days"], e.s["mistakes"] = 0, {}, []
            e.save()
        files = [f for f in os.listdir(d) if f.endswith(".bak") or f.endswith(".wkly")]
        vals = [json.load(open(os.path.join(d, f))) for f in files]
        blank = [1 for v in vals if not v.get("xp") and not v.get("days")]
        chk("1.2 A blank state is never backed up (good backups survive 10 blank saves)",
            any(v.get("xp") == 300 for v in vals) and not blank, "a backup with xp 300, no blank backups",
            "%d backups, good one kept: %s, blank backups: %d" % (len(vals), any(v.get("xp") == 300 for v in vals), len(blank)))
        d = newdir()
        e = mk("2026-12-21")
        e.s["settings"]["gemini_key"], e.s["settings"]["phone_pin"], e.s["xp"], e.s["days"] = "TESTKEY-AAA111", "654321", 5, {"a": {}}
        e.save()
        cur["d"] = "2026-12-22"
        e.s["xp"] = 6
        e.save()
        sec_ok = os.path.exists(os.path.join(d, "secrets.json")) and "TESTKEY-AAA111" in open(os.path.join(d, "secrets.json")).read()
        leaks = [f for f in os.listdir(d) if f.startswith("state.json") and ("TESTKEY-AAA111" in open(os.path.join(d, f), errors="ignore").read()
                                                                            or '"654321"' in open(os.path.join(d, f), errors="ignore").read())]
        chk("1.3 secrets.json exists; state.json and its backups hold no API key or PIN", sec_ok and not leaks,
            "secrets.json holds the key; no leaks", "secrets.json ok: %s; files with a leak: %s" % (sec_ok, leaks or "none"))
        try:
            raise ValueError("selftest-error-marker")
        except ValueError:
            log_error("selftest")
        txt = open(os.path.join(d, "crash.log"), errors="ignore").read() if os.path.exists(os.path.join(d, "crash.log")) else ""
        chk("1.4 Errors go to crash.log", "selftest-error-marker" in txt, "the error text is in crash.log", "found" if "selftest-error-marker" in txt else "not found")
        # your real files (read only)
        rs, rsec = os.path.join(real_dir, "state.json"), os.path.join(real_dir, "secrets.json")
        if not os.path.exists(rs):
            nt("1.5 Your real folder: state.json and backups hold no key or PIN, and secrets.json exists", "no state.json in %s yet" % real_dir)
        else:
            bad = []
            for f in os.listdir(real_dir):
                if f.startswith("state.json") and not f.endswith(".tmp"):
                    try:
                        st = json.load(open(os.path.join(real_dir, f), encoding="utf-8")).get("settings", {})
                        if any(st.get(k) for k in SECRET_KEYS):
                            bad.append(f)
                    except Exception:
                        pass
            chk("1.5 Your real folder: state.json and backups hold no key or PIN, and secrets.json exists", not bad and os.path.exists(rsec),
                "no file holds a key; secrets.json present", "files that still hold a key or PIN: %s; secrets.json: %s" % (bad or "none", "present" if os.path.exists(rsec) else "missing"),
                "Older backups are cleaned the first time the new version starts.")

    # ---------------------------------------------------------------- 2 QUESTS AND TIMETABLE
    def g2():
        newdir()
        rs = os.path.join(real_dir, "state.json")
        src = "a clean default state"
        s = None
        if os.path.exists(rs):
            try:
                s = json.load(open(rs, encoding="utf-8"))
                if _state_ok(s):
                    _deep_fill(s, default_state())
                    src = "a copy of your real state"
                else:
                    s = None
            except Exception:
                s = None
        if s is None:
            s = default_state()
        s["mode"], s["offer"], s["active"], s["missed_open"] = "normal", None, None, []
        s["settings"]["diary"] = False
        s["settings"]["words_asked"] = [w[0] for w in WORD_SLOTS]
        s["setup"], s["onboarded"] = None, True
        al = s["al_start"]
        cur["d"] = al
        e = Engine(state=s)
        days = [add_days(al, i) for i in range(14)]
        before = e.quests_for(add_days(al, -1))[0]
        chk("2.1 Before the A/L start date there are no quests (standby)", not before, "no quests on %s" % add_days(al, -1), "%d quests" % len(before))
        empty, fewer, wrong_subj, quiet_bad, overlaps, tuition_bad = [], [], [], [], [], []
        tuition_days = list(s.get("tuition_days", []))
        for d in days:
            qs = e.quests_for(d)[0]
            core = [q for q in qs if not q["id"].startswith(NONCORE)]
            if not qs:
                empty.append(d)
            elif len(core) < 2:
                fewer.append("%s (%d core)" % (d, len(core)))
            wd = dt.date.fromisoformat(d).weekday()
            if any(q["id"] in ("learn", "learn2") for q in qs):
                wrong_subj.append(d)
            if wd in tuition_days and any(q["id"] in ("learn", "learn2") for q in qs):
                tuition_bad.append(d)
            tm = e.times_map()
            slots = []
            for q in qs:
                st_ = e.busy_shift(d, tm.get(q["id"], "17:00"), MINS.get(q["id"], 30))
                a = int(st_[:2]) * 60 + int(st_[3:])
                b = a + int(q.get("mins") or 30)
                slots.append((a, b, q["id"]))
                qf = int(QUIET_FROM[:2]) * 60 + int(QUIET_FROM[3:])
                qt = int(QUIET_TO[:2]) * 60 + int(QUIET_TO[3:])
                if is_quiet(st_) or b > qf or a < qt:
                    quiet_bad.append("%s %s %s-%02d:%02d" % (d, q["id"], st_, (b // 60) % 24, b % 60))
            slots.sort()
            for x, y in zip(slots, slots[1:]):
                if y[0] < x[1]:
                    overlaps.append("%s: %s and %s" % (d, x[2], y[2]))
        chk("2.2 No day is empty (14 days from the A/L start, %s)" % src, not empty, "every day has quests", "empty days: %s" % (empty or "none"))
        chk("2.3 Every day has at least 2 core quests (the System needs 2 to count a day)", not fewer, "2 or more core quests a day", "days with fewer: %s" % (fewer or "none"))
        chk("2.4 The Learn subject follows the weekday (Mon Pure Maths, Tue Physics, Wed Chemistry, Thu Applied Maths, Fri Physics, Sat Chemistry, Sun Pure Maths)",
            not wrong_subj, "the subject matches the weekday", "wrong days: %s" % (wrong_subj or "none"))
        chk("2.5 No quest starts or ends inside quiet hours (%s to %s)" % (QUIET_FROM, QUIET_TO), not quiet_bad, "all quests fit between %s and %s" % (QUIET_TO, QUIET_FROM),
            "%d problems, first: %s" % (len(quiet_bad), quiet_bad[:3] or "none"))
        if tuition_days:
            chk("2.6 On tuition days the Learn quest is replaced by the 30-minute practice", not tuition_bad, "no Learn quest on tuition days", "days with Learn: %s" % (tuition_bad or "none"))
        else:
            nt("2.6 On tuition days the Learn quest is replaced by the 30-minute practice", "your tuition days are not saved in the state yet")
        nt("2.7 No quest clashes with tuition TIMES or with sleep", "the System saves tuition days but not tuition hours, and it does not save your bed time")
        chk("2.8 Planned quest times do not overlap each other (extra check, not one of your rules)", not overlaps, "no two quests planned at the same time",
            "%d overlaps over 14 days, first: %s" % (len(overlaps), overlaps[:3] or "none"),
            "The System offers quests one at a time, so overlaps become a queue, but the planned times are crowded." if overlaps else "")

    # ---------------------------------------------------------------- 3 MP
    def g3():
        newdir()
        e = mk("2026-12-21")
        sid = next(x["id"] for x in all_skills(e.s) if x["name"] not in PHYS_LEVELS and x["name"] not in ("Squats", "Running and cardio endurance") and x.get("branch") != "Physical")
        got = []
        for v in range(0, 5):
            cur["d"] = add_days("2026-12-21", v)
            e.s["skills"][sid], e.s["focus"] = v, [sid]
            q = next((x for x in e.quests_for(cur["d"])[0] if x["id"] == "sk1"), None)
            xp0 = e.s["xp"]
            e.do_quest("sk1")
            got.append((v, q["xp"] if q else None, e.s["last_done"]["xp"]))
        chk("3.1 A skill quest gives 5 + the skill level in MP", all(a == 5 + v and b == 5 + v for v, a, b in got), "levels 0..4 give 5,6,7,8,9",
            ", ".join("L%d=%s/%s" % x for x in got))
        e5 = mk("2026-12-21")
        x0 = e5.s["xp"]
        no_learn = not any(q["id"] in ("learn", "learn2") for q in e5.quests_for()[0])
        e5.add_lesson("physics: Test lesson today")
        r35 = e5.lesson_done("")
        chk("3.5 There is no Learn quest, and finishing your own lesson gives no MP", no_learn and e5.s["xp"] == x0 and r35.startswith("__ldgen__:"),
            "no learn quest, MP stays the same, the AI dungeon is asked for", "no learn quest: %s, MP change %s, reply %s" % (no_learn, e5.s["xp"] - x0, r35[:30]))
        pm = [c for c in COURSE_PACK.values() if c["subject"] == "Pure Maths" and len(c["lessons"]) >= 2]
        if not pm:
            nt("3.6 You can unlock a course and a lesson yourself, and it gives no MP", "NOT TESTED: no Pure Maths course with 2 lessons is loaded in the test copy")
        else:
            c0 = pm[-1]
            r1 = e5.handle("unlock course pure maths %d" % c0["number"])
            r2 = e5.handle("go to lesson 2")
            pc = e5.active_course("Pure Maths")
            chk("3.6 You can unlock a course and a lesson yourself, and it gives no MP",
                pc is not None and pc["id"] == c0["id"] and e5.cstate(pc["id"])["lesson"] == 1 and e5.s["xp"] == x0,
                "course chosen, lesson 2 set, MP unchanged", "%s | %s | MP change %s" % (r1[:60], r2[:50], e5.s["xp"] - x0))
        got = []
        for ph in (1, 2, 3):
            cur["d"] = add_days("2026-12-30", ph)
            while dt.date.fromisoformat(cur["d"]).weekday() == 6:
                cur["d"] = add_days(cur["d"], 1)
            e.s["phys"] = {"phase": ph, "tests": {}, "last": {}}
            q = next((x for x in e.quests_for(cur["d"])[0] if x["id"] == "train"), None)
            e.do_quest("train")
            got.append((ph, q["xp"] if q else None, e.s["last_done"]["xp"]))
        chk("3.2 The training quest gives 20 + 5 x phase in MP", all(a == 20 + 5 * ph and b == 20 + 5 * ph for ph, a, b in got), "phases 1,2,3 give 25,30,35",
            ", ".join("P%d=%s/%s" % x for x in got))
        cur["d"] = "2026-12-21"
        # a timed-out quest gives nothing and clears nothing
        e3 = mk("2026-12-21")
        e3.s["xp"] = 100
        e3.s["drain"] = {"since": time.time(), "paid": 0}
        e3.s["incident"] = {"days": ["2026-12-18", "2026-12-19", "2026-12-20"], "opened": "2026-12-20", "open": False}
        qs = e3.quests_for()[0]
        first = next(x for x in qs if x["id"] == "practice")
        e3.s["offer"] = {"id": first["id"], "title": first["title"], "mins": first["mins"], "ts": time.time()}
        e3.accept()
        e3.finish_active(time.time() + first["mins"] * 60 + 5)
        chk("3.3 A timed-out quest gives no MP and does not clear the drain or the incident",
            e3.s["xp"] == 100 and e3.s["active"] is None and e3.s["drain"] is not None and e3.s["incident"] is not None and not e3.day()["q"].get("practice"),
            "MP stays 100, quest not done, drain and incident stay", "MP %s, done: %s, drain: %s, incident: %s" % (
                e3.s["xp"], bool(e3.day()["q"].get("practice")), "kept" if e3.s["drain"] else "cleared", "kept" if e3.s["incident"] else "cleared"))
        e4 = mk("2026-12-21")
        e4.s["drain"] = {"since": time.time(), "paid": 0}
        e4.s["incident"] = {"days": ["x"], "opened": "2026-12-20", "open": False}
        e4.s["settings"]["carry"] = [{"id": "merged", "d": "2026-12-21", "title": "Merged backlog (missed days)", "xp": 30, "stat": "intellect", "mins": 120, "m": False, "pri": True}]
        e4.do_quest("practice")
        kept = e4.s["drain"] is not None
        e4.do_quest("merged")
        chk("3.4 Only 'done' on the merged quest clears the drain", kept and e4.s["drain"] is None and e4.s["incident"] is None,
            "other quests keep the drain; the merged quest clears it", "kept after other quests: %s; cleared by the merged quest: %s" % (kept, e4.s["drain"] is None))

    # ---------------------------------------------------------------- 4 GATES
    def make_course():
        d = newdir()

        def gate(i):
            return {"id": "st%d" % i, "minutes": 60, "questions": [{"lesson": 1, "q": "Q1", "marks": 40, "scheme": "S1"}, {"lesson": 2, "q": "Q2", "marks": 60, "scheme": "S2"}]}
        c = {"id": "st-course", "subject": "Physics", "number": 900, "title": "Self test course", "lessons": [{"n": 1, "title": "A", "notes": "n"}, {"n": 2, "title": "B", "notes": "n"}],
             "gates": [gate(1), gate(2), gate(3)]}
        with open(os.path.join(d, "packs", "st.json"), "w") as f:
            json.dump({"pack": "course", "courses": [c]}, f)
        return d

    def gate_engine(keys=1):
        make_course()
        e = mk("2026-12-21")
        e.s["keys"] = keys
        e.s["course_state"] = {"st-course": {"lesson": 2, "tries": 0, "next": "", "scores": [], "done": False, "gate": True, "key_used": False}}
        return e

    def run_gate(e, marks):
        e.s["active"] = None
        e.s["offer"] = {"id": "gate_st-course", "title": "gate", "mins": 60, "ts": time.time()}
        r = e.accept()
        for mkv in marks:
            e.handle("my written answer")
            r = e.handle(str(mkv))
        return r

    def g4():
        e = gate_engine(1)
        run_gate(e, [10, 10])
        k1 = e.s["keys"]
        cur["d"] = "2026-12-22"
        r2 = run_gate(e, [10, 10])
        k2 = e.s["keys"]
        chk("4.1 A key is used once per course (a retry does not use another key)", k1 == 0 and k2 == 0 and "locked" not in r2.lower(),
            "keys 1 -> 0 after the first try, still 0 after the retry, not locked", "after try 1: %s, after try 2: %s, retry text starts: %s" % (k1, k2, r2[:40]))
        cur["d"] = "2026-12-23"
        run_gate(e, [10, 10])
        st = e.s["course_state"]["st-course"]
        chk("4.2 The third failed gate resets the course to lesson 1", st["lesson"] == 0 and not st["gate"] and st["tries"] == 0,
            "lesson index 0 (lesson 1), gate closed, tries 0", "lesson index %s, gate %s, tries %s" % (st["lesson"], st["gate"], st["tries"]))
        e = gate_engine(1)
        xp0, dxp0 = e.s["xp"], e.day()["xp"]
        r = run_gate(e, [40, 50])
        st = e.s["course_state"]["st-course"]
        chk("4.3 A gate score of 90 passes and gives 100 MP + 20 per lesson, free", "GATE CLEARED" in r and st["done"] and e.s["xp"] - xp0 == 100 + LESSON_MP * len(COURSE_PACK["st-course"]["lessons"]) and e.day()["xp"] == dxp0,
            "cleared, +100 MP plus 20 for each lesson of the course, day MP unchanged", "text: %s, MP change %s, day MP change %s" % (r[:14], e.s["xp"] - xp0, e.day()["xp"] - dxp0))
        e = gate_engine(1)
        r = run_gate(e, [40, 49])
        chk("4.4 A gate score of 89 fails", "Gate failed" in r and not e.s["course_state"]["st-course"]["done"], "failed, not done", r[:60])

        def levels(first, second):
            e = gate_engine(1)
            run_gate(e, first)
            cur["d"] = "2026-12-22"
            l0 = level_of(e.s["xp"])[0]
            run_gate(e, second)
            return level_of(e.s["xp"])[0] - l0
        a = levels([20, 30], [30, 36])      # lesson result 50 -> 60 (10 apart) and score 50 -> 66 (+16)
        b = levels([20, 30], [20, 37])      # lesson result 50 -> 61.7 (more than 10 apart) and score +7
        c = levels([30, 36], [20, 30])      # lesson result 60 -> 50 (a drop of 10) and score down
        chk("4.5 Level-up rule: lesson result within 10 points of the last gate gives +1 level, plus +1 for every 10 points the score rose",
            (a, b, c) == (2, 0, 1), "within 10 and +16 points -> +2; 11.7 apart and +7 -> 0; a drop of 10 -> +1",
            "within 10 and +16 -> %+d; 11.7 apart and +7 -> %+d; drop of 10 -> %+d" % (a, b, c))
        e = gate_engine(1)
        e.s["offer"] = {"id": "gate_st-course", "title": "gate", "mins": 60, "ts": time.time()}
        e.accept()
        e.handle("my answer")
        r1 = e.handle("pause gate")
        r2 = e.handle("status")
        r3 = e.accept()
        chk("4.6 'pause gate' frees my commands, and 'accept' continues the gate", "paused" in r1 and "Question" not in r2 and "Marking" not in r2 and "Gate continues" in r3,
            "paused, status works, accept resumes", "%s | %s | %s" % (r1[:30], r2[:30], r3[:30]))

        # ---- 4.7 to 4.9: your own syllabus and the AI lesson dungeon (the AI is NOT called here; its answer is a fixed test text)
        e = mk("2026-12-21")
        e.add_lesson("physics: Selftest lesson 2026-12-21")
        qs7 = ldg_parse(json.dumps({"questions": [{"q": "Self test question %d, explain it" % i, "scheme": "Key step and answer %d" % i} for i in range(LESSON_DUNGEON_Q)]}))
        ok_parse = bool(qs7) and len(qs7) == LESSON_DUNGEON_Q and abs(sum(q["marks"] for q in qs7) - 100) < 0.01 and ldg_parse("not json at all") is None
        w7 = e.s["syllabus"][0]
        w7["done"] = True
        w7["dg"] = {"qs": qs7, "tries": 0, "cleared": False, "scores": []}

        def run7(marks):
            e.handle("start dungeon")
            r = ""
            for m_ in marks:
                e.handle("my answer")
                r = e.handle("bad question" if m_ is None else str(m_))
            return r
        x7 = e.s["xp"]
        r_fail = run7([10] * LESSON_DUNGEON_Q)
        fail_ok = e.s["xp"] == x7 and w7["dg"]["tries"] == 1 and not w7["dg"]["cleared"]
        r_void = run7([20, 20, 20, 20, None])
        pass_ok = w7["dg"]["cleared"] and e.s["xp"] - x7 == LESSON_DUNGEON_MP
        chk("4.7 A lesson dungeon has 5 questions of 20 marks; a bad AI answer is refused; below 90 fails with no MP",
            ok_parse and fail_ok, "parsed, 5 x 20 marks, a fail gives no MP and counts a try", "parse ok: %s, fail ok: %s (%s)" % (ok_parse, fail_ok, r_fail[-60:]))
        chk("4.8 In a lesson dungeon a voided ('bad question') question does not count, and 90 or more clears it for %d MP, free" % LESSON_DUNGEON_MP,
            pass_ok, "4 right + 1 voided clears, +%d MP" % LESSON_DUNGEON_MP, "cleared: %s, MP change %s (%s)" % (w7["dg"]["cleared"], e.s["xp"] - x7, r_void[-60:]))
        e2 = mk("2026-12-21")
        e2.add_lesson("physics: Selftest 2")
        w8 = e2.s["syllabus"][0]
        w8["done"] = True
        w8["dg"] = {"qs": qs7, "tries": 2, "cleared": False, "scores": []}
        e2.handle("start dungeon")
        e2.handle("my answer")
        p1 = e2.handle("pause dungeon")
        p2 = e2.handle("my syllabus")
        p3 = e2.accept()
        for _ in range(LESSON_DUNGEON_Q):
            if _:
                e2.handle("my answer")
            e2.handle("0")
        chk("4.9 'pause dungeon' frees my commands and 'accept' continues; the third fail sends the lesson back to learning with new questions",
            "paused" in p1 and p2.startswith("YOUR SYLLABUS") and "continues" in p3 and not w8["done"] and w8["dg"] is None,
            "paused, commands work, accept resumes, third fail: lesson not done, questions dropped", "%s | %s | %s | done=%s" % (p1[:20], p2[:20], p3[:20], w8["done"]))

        # ---- 4.10 to 4.12: new on 24 Dec (the AI is NOT called here)
        e3 = mk("2026-12-21")
        e3.log_mistake("Physics", "fact", "selftest review words alpha")
        cur["d"] = "2026-12-22"
        step_before = e3.s["mistakes"][-1]["step"]
        e3.handle("review forgot")
        mm = e3.s["mistakes"][-1]
        forgot_ok = mm["step"] == 0 and not e3.due_reviews()
        cur["d"] = "2026-12-23"
        back_ok = len(e3.due_reviews()) == 1
        e3.handle("review easy")
        easy_ok = mm["step"] == 2
        cur["d"] = "2026-12-21"
        chk("4.10 'review forgot' brings the review back tomorrow one step earlier; 'review easy' skips one step",
            forgot_ok and back_ok and easy_ok, "forgot: back a step and due tomorrow; easy: step 2", "forgot ok: %s, back ok: %s, easy ok: %s" % (forgot_ok, back_ok, easy_ok))
        e4 = mk("2026-12-21")
        empty_rep = e4.handle("weekly report")
        e4.log_mistake("Physics", "careless", "selftest week report words beta")
        full_rep = e4.handle("weekly report")
        chk("4.11 The weekly report says so when there is no data, and uses only real records when there is",
            "nothing to analyse" in empty_rep and "WEEKLY REPORT" in full_rep and "Physics" in full_rep, "empty: no analysis; with data: lists the mistake",
            "empty: %s | full has Physics: %s" % (empty_rep[-40:], "Physics" in full_rep))
        e5b = mk("2026-12-21")
        e5b.add_lesson("physics: Selftest A")
        e5b.add_lesson("physics: Selftest B")
        r12 = e5b.lesson_done("2")
        chk("4.12 'check photo' asks for a photo; finishing a lesson out of order only warns, it never blocks",
            e5b.handle("check photo") == "__photo__" and r12.startswith("__ldgen__:") and "earlier Physics lesson" in r12, "photo token; warning but lesson done",
            "photo: %s, lesson reply: %s" % (e5b.handle("check photo"), r12[:70]))

    # ---------------------------------------------------------------- 5 MEMORY BOX
    def g5():
        newdir()
        e = mk("2026-12-21")
        rows = []
        for i, stp in enumerate(STEPS):
            e.s["mistakes"] = [{"id": 1, "sub": "Physics", "cat": "fact", "txt": "x", "created": "2026-12-21", "step": i}]
            cur["d"] = add_days("2026-12-21", stp - 1)
            early = len(e.due_reviews())
            cur["d"] = add_days("2026-12-21", stp)
            ontime = len(e.due_reviews())
            rows.append((stp, early, ontime))
        chk("5.1 Reviews are due 1, 2, 4, 8, 16, 32 days after the created date", all(early == 0 and ontime == 1 for _, early, ontime in rows),
            "not due the day before, due on the day", ", ".join("%dd: %d/%d" % r for r in rows),
            "This counts from the day the mistake was created, as you wrote.")
        cur["d"] = "2026-12-21"
        e = mk("2026-12-21")
        x0 = e.s["xp"]
        gains = []
        for i in range(12):
            before = e.s["xp"]
            e.log_mistake("Subject%d" % i, "fact", "unique%d words%d alpha%d" % (i, i * 7, i * 13))
            gains.append(e.s["xp"] - before)
        chk("5.2 A new mistake gives +5 MP for the first 10 a day, then 0", gains[:10] == [5] * 10 and gains[10:] == [0, 0], "ten times +5, then 0, 0", str(gains))
        e = mk("2026-12-21")
        e.s["xp"] = 100
        e.log_mistake("Physics", "careless", "forgot the unit on the answer")
        x1 = e.s["xp"]
        e.log_mistake("Physics", "careless", "forgot the unit on the answer")
        net = e.s["xp"] - x1
        pen = [l for l in e.s["log"] if l["label"] == "Repeated mistake"]
        chk("5.3 A repeated mistake costs -1 MP", len(pen) == 1 and pen[0]["xp"] == -1, "one -1 MP penalty", "penalties: %s" % [p["xp"] for p in pen],
            "The repeat is also logged and still gives +5, so the net change was %+d MP." % net)

    # ---------------------------------------------------------------- 6 SKILLS
    def g6():
        newdir()
        e = mk("2026-12-21")
        byid = {x["id"]: x for x in all_skills(e.s)}
        bad = []
        for i in range(14):
            d = add_days("2026-12-21", i)
            picks = e.skill_picks(d)
            br = [byid[p]["branch"] for p in picks if p in byid]
            if len(picks) != 3 or len(set(br)) != 3:
                bad.append("%s: %d picks, %d branches" % (d, len(picks), len(set(br))))
        chk("6.1 Three daily skill quests, from three different branches", not bad, "3 quests and 3 branches every day for 14 days", "problems: %s" % (bad[:3] or "none"))
        sid = next(x["id"] for x in all_skills(e.s) if x["name"] not in PHYS_LEVELS and x["name"] not in ("Squats", "Running and cardio endurance") and x.get("branch") != "Physical")
        need_seen = []
        d = "2027-01-04"
        for v in range(0, 3):
            e.s["skills"][sid] = v
            e.s["skillq"]["n"][sid] = 0
            e.s["focus"] = [sid]
            n = 0
            while e.s["skills"][sid] == v and n < 40:
                cur["d"] = d
                d = add_days(d, 1)
                e.s["xp"] = 0
                e.do_quest("sk1")
                n += 1
            need_seen.append((v, n, 3 + 2 * v))
        chk("6.2 A skill needs 3 + 2 x level completions to rise", all(n == w for _, n, w in need_seen), "level 0 -> 3, level 1 -> 5, level 2 -> 7",
            ", ".join("L%d took %d (expected %d)" % x for x in need_seen))
        pname = next(iter(PHYS_LEVELS))
        psid = next(x["id"] for x in all_skills(e.s) if x["name"] == pname)
        e.s["skills"][psid], e.s["focus"] = 0, [psid]
        for i in range(25):
            cur["d"] = d
            d = add_days(d, 1)
            e.do_quest("sk1")
        chk("6.3 A Physical skill does not rise from quests (25 practices)", e.s["skills"][psid] == 0, "level stays 0", "level %s" % e.s["skills"][psid])
        word = next(w for w, nm in PHYS_WORDS.items() if nm == pname)
        cur["d"] = "2027-03-01"
        e.s["phys"] = {"phase": 1, "tests": {}, "last": {}}
        r1 = e.phys_test("test %s 25" % word)
        lv = e.s["skills"].get(psid, 0)
        cur["d"] = "2027-03-10"
        r2 = e.phys_test("test %s 60" % word)
        cur["d"] = "2027-03-16"
        r3 = e.phys_test("test %s 60" % word)
        chk("6.4 A Physical skill rises by a real test; the same test cannot repeat within 14 days",
            lv >= 1 and "again after 14 days" in r2 and "again after 14 days" not in r3, "test raises it; day 9 refused; day 15 allowed",
            "after the test: level %s; day 9: %s; day 15: %s" % (lv, "refused" if "again after 14 days" in r2 else "allowed", "refused" if "again after 14 days" in r3 else "allowed"))

    # ---------------------------------------------------------------- 7 CHECK-INS
    def g7():
        newdir()
        e = mk("2026-12-21")
        d = "2026-12-21"

        def mins(t_):
            return int(t_[:2]) * 60 + int(t_[3:])

        def hm_of(m_):
            return "%02d:%02d" % (m_ // 60, m_ % 60)

        def pend_at(k, hm):
            others = {x[0]: "yes" for x in Engine.CHECKINS if x[0] != k}
            e.s["checkin"] = {"d": d, "done": others, "pending": None}
            e.checkin_tick(d, hm, 1000.0)
            return e.s["checkin"].get("pending")
        rows = []
        for k, a, b in (("awake", "03:30", "12:00"), ("eaten", "13:00", "20:00"), ("teeth", "20:00", "20:29")):
            ins = [pend_at(k, hm_of(mins(a))) == k, pend_at(k, hm_of(mins(b))) == k]
            outs = [pend_at(k, hm_of(mins(a) - 1)) != k, pend_at(k, hm_of(mins(b) + 1)) != k]
            rows.append((k, a, b, all(ins), all(outs)))
        chk("7.1 Check-in windows: awake 03:30-12:00, eaten 13:00-20:00, teeth 20:00-20:29", all(r[3] and r[4] for r in rows), "asked at both ends of each window and not one minute outside",
            "; ".join("%s: inside %s, outside %s" % (r[0], "ok" if r[3] else "WRONG", "ok" if r[4] else "WRONG") for r in rows))
        e.s["checkin"] = {"d": d, "done": {}, "pending": "awake", "ts": 1000.0}
        e.s["xp"] = 100
        e.checkin_answer("no")
        chk("7.2 A 'no' at a check-in costs -2 MP", e.s["xp"] == 98, "100 -> 98", "100 -> %s" % e.s["xp"])

    # ---------------------------------------------------------------- 8 INCIDENT
    def g8():
        newdir()
        e = mk("2026-12-21")
        e.s["settled"] = "2026-12-20"
        for d in ("2026-12-21", "2026-12-22", "2026-12-23"):
            cur["d"] = d
            e.s["xp"] = 500
            e.settle_day(d)
        inc = e.s.get("incident")
        chk("8.1 Three missed days in a row open an incident", bool(inc and inc.get("open") and len(inc["days"]) == 3), "an open incident with 3 days", str(inc)[:90])
        r1 = e.judge_incident("I was sick")
        r2 = e.judge_incident("I had a high fever and went to the hospital with a doctor letter")
        chk("8.2 Evidence check: a short excuse is refused, a real reason with details is accepted (the offline rule is used here)",
            "more" in r1 and "accepted" in r2.lower() and not e.s.get("incident"), "short refused, long accepted, incident closed", "%s | %s" % (r1[:30], r2[:30]))
        e.s["incident"] = {"days": ["2026-12-21", "2026-12-22", "2026-12-23"], "opened": "2026-12-23", "open": True}
        e.s["settings"]["carry"] = []
        cur["d"] = "2026-12-24"
        e.incident_tick("2026-12-24", "20:10", 5000.0)
        merged = [c for c in e.s["settings"]["carry"] if c["id"] == "merged"]
        chk("8.3 No proof by the next night: the work becomes ONE merged quest", len(merged) == 1 and merged[0]["mins"] <= 480 and e.s.get("drain"),
            "one merged quest of at most 480 minutes, and the drain starts", "merged quests: %d (%s min), drain: %s" % (len(merged), merged[0]["mins"] if merged else "-", bool(e.s.get("drain"))))
        e.s["xp"] = 100
        e.s["drain"] = {"since": 10000.0, "paid": 0}
        e.incident_tick("2026-12-24", "03:00", 10000.0 + 3 * 3600 + 5)
        night = 100 - e.s["xp"]
        e.incident_tick("2026-12-24", "22:00", 10000.0 + 5 * 3600 + 5)
        chk("8.4 The drain is 1 MP per hour and runs day and night", night == 3 and 100 - e.s["xp"] == 5, "-3 MP after 3 hours at 03:00 (quiet hours), -5 after 5 hours",
            "-%d after 3 hours at 03:00, -%d after 5 hours" % (night, 100 - e.s["xp"]))
        cur["d"] = "2026-12-24"
        e.s["settings"]["carry"] = merged
        e.do_quest("merged")
        chk("8.5 Saying done on the merged quest stops the drain", e.s["drain"] is None, "drain cleared", "drain: %s" % e.s["drain"])

    # ---------------------------------------------------------------- 9 VOICE AND PHONE
    def g9():
        newdir()
        e = mk("2026-12-21")
        v = {}
        ok, rows = True, []
        for phrase, rest in (("system what next", "what next"), ("system status", "status"), ("system show mistakes", "show mistakes"), ("system show skills", "show skills"), ("system open inbox", "open inbox")):
            res_ = wake_decision(v, phrase, None, 100.0, BARE_WORDS, "system")
            rep = e.handle(res_) if res_ and res_ != "ARMED" else "-"
            good = (res_ == rest and rep != "UNKNOWN")
            ok = ok and good
            rows.append("%s -> %s / %s" % (phrase, res_, rep[:20].replace("\n", " ")))
        chk("9.1 Five spoken commands with the wake name are understood (the text step, not the microphone)", ok, "each gives its command and a real reply", " | ".join(rows))
        v = {}
        stray = wake_decision(v, "i think the weather is nice today", None, 100.0, BARE_WORDS, "system")
        stray2 = wake_decision(v, "what next", None, 100.0, BARE_WORDS, "system")
        chk("9.2 A sentence without the wake name is ignored", stray is None and stray2 is None, "None for both", "%s and %s" % (stray, stray2))
        nt("9.3 The microphone, the offline model and Google speech hear your real voice", "REMOVED: the Android app has no voice listening (typed commands only)")
        nt("9.4 The phone link needs the PIN and locks after 5 wrong tries", "REMOVED: the Android app has no phone web link, so there is no PIN link to test")

    # ---------------------------------------------------------------- 10 COMMANDS
    def g10():
        newdir()
        e = mk("2026-12-21")
        base = copy.deepcopy(e.s)
        bad, n = [], 0
        for cid, grp, desc, phr, canon, sens in COMMANDS:
            ph, cn = _expand(phr[0], canon)[0] if "{rest}" not in phr[0] else (phr[0], canon)
            word = "1" if cid == "gotolesson" else "physics 1" if cid == "unlockcourse" else "science" if cid in ("d_done", "d_skip", "d_post", "d_start") else "test"   # these four need the name of a real task
            ph, cn = ph.replace("{rest}", word), cn.replace("{rest}", word)
            n += 1
            e.s = copy.deepcopy(base)
            e.pending_cmd = None
            if grp == "Diary plan":          # the diary commands only work inside the diary dates, so they run on a fake 1 Dec
                cur["d"] = "2026-12-01"
                e.s["settings"]["diary"] = True
            else:
                cur["d"] = "2026-12-21"
            try:
                rc = route_command(ph)
                if not rc or rc[1] != cn:
                    bad.append("%s: said '%s', matched %s" % (cid, ph, rc))
                    continue
                rep = e.handle(ph)
                if not isinstance(rep, str) or not rep.strip() or rep == "UNKNOWN":
                    bad.append("%s: '%s' gave %r" % (cid, ph, rep))
            except Exception as ex:
                bad.append("%s: '%s' crashed: %s" % (cid, ph, str(ex)[:60]))
        chk("10.1 Every command in the COMMANDS table is matched and gives a sensible reply (%d commands)" % n, not bad, "0 problems", "%d problems: %s" % (len(bad), bad[:5] or "none"),
            "Commands that open a window or need the network return a token that the window handles; the window part itself is NOT TESTED here.")

    for name, fn in (("1 Data", g1), ("2 Quests", g2), ("3 MP", g3), ("4 Gates", g4), ("5 Memory box", g5), ("6 Skills", g6), ("7 Check-ins", g7), ("8 Incident", g8),
                     ("9 Voice and phone", g9), ("10 Commands", g10)):
        run(name, fn)
    nt("11 The windows (Settings, Calendar, Memory box, Ask Gemini), sounds, the flame border and the orb", "they need a real screen; run the live checklist on your phone")
    # ---------------------------------------------------------------- report
    npass = sum(1 for r in res if r["s"] == "PASS")
    nfail = sum(1 for r in res if r["s"] == "FAIL")
    nnot = sum(1 for r in res if r["s"] == "NOT TESTED")
    out = ["THE SYSTEM: SELF TEST", "Run on %s in a safe copy with a fake clock. Your real progress was not touched." % time.strftime("%Y-%m-%d %H:%M"),
           "RESULT: %d PASS, %d FAIL, %d NOT TESTED" % (npass, nfail, nnot), ""]
    for r in res:
        out.append("%s  %s" % (r["s"], r["rule"]))
        out.append("    Expected: " + r["exp"])
        out.append("    Actual:   " + r["act"])
        if r["note"]:
            out.append("    Note:     " + r["note"])
    diff = [r for r in res if r["s"] == "FAIL" and r["note"] != "crash"]
    out += ["", "WHERE THE CODE DIFFERS FROM YOUR RULES (I did not change any of these; you decide):"]
    out += ["- %s\n    Your rule: %s\n    The code:  %s" % (r["rule"], r["exp"], r["act"]) for r in diff] or ["- none"]
    notes = [r for r in res if r["s"] == "PASS" and r["note"]]
    out += ["", "THINGS TO KNOW (passed, but worth reading):"] + ["- %s: %s" % (r["rule"], r["note"]) for r in notes] if notes else []
    crashes = [r for r in res if r["note"] == "crash"]
    if crashes:
        out += ["", "TESTS THAT CRASHED (look at these first):"] + ["- %s: %s" % (r["rule"], r["act"]) for r in crashes]
    summary = ["SELF TEST: %d PASS, %d FAIL, %d NOT TESTED." % (npass, nfail, nnot)]
    summary += ["FAIL: " + r["rule"] for r in res if r["s"] == "FAIL"][:8]
    with open(os.path.join(work_dir, "selftest_report.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")
    with open(os.path.join(work_dir, "selftest_summary.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(summary) + "\n")
    APP_DIR, STATE_FILE, today_s, llm, online, QUIET_FROM, QUIET_TO = keep[:7]
    USELOG_WIN[:] = keep[7]
    return res


SELFTEST_BUSY = threading.Event()


def run_selftest_inprocess():
    """Run the self test in a safe copy folder. selftest_main puts every global back afterwards. -> (summary, report_path)."""
    import tempfile
    import shutil
    work = tempfile.mkdtemp(prefix="system_selftest_")
    real = APP_DIR
    with DATA_LOCK:                  # nothing else (screen or service) touches the files while the test borrows the engine settings
        SELFTEST_BUSY.set()
        try:
            selftest_main(work, real)
        finally:
            SELFTEST_BUSY.clear()
    rep, summ = os.path.join(work, "selftest_report.txt"), os.path.join(work, "selftest_summary.txt")
    if not os.path.exists(rep):
        return "The self test did not finish. Nothing was changed.", ""
    os.makedirs(APP_DIR, exist_ok=True)
    dest = os.path.join(APP_DIR, "selftest_report.txt")
    shutil.copyfile(rep, dest)
    return open(summ, encoding="utf-8").read().strip() + "\nFull report: " + dest, dest


# ================================================================= Android additions (no rule is changed here)
class DataLock:
    """One lock file shared by the screen process and the background service, so they never write the state at the same time."""
    def __init__(self):
        self._t = threading.RLock()
        self._f = None
        self._n = 0

    def __enter__(self):
        self._t.acquire()
        if self._n == 0:
            try:
                import fcntl
                os.makedirs(APP_DIR, exist_ok=True)
                self._f = open(os.path.join(APP_DIR, ".lock"), "a+")
                fcntl.flock(self._f, fcntl.LOCK_EX)
            except Exception:
                self._f = None
        self._n += 1
        return self

    def __exit__(self, *a):
        self._n -= 1
        if self._n == 0 and self._f is not None:
            try:
                import fcntl
                fcntl.flock(self._f, fcntl.LOCK_UN)
                self._f.close()
            except Exception:
                pass
            self._f = None
        self._t.release()


DATA_LOCK = DataLock()


def _engine_reload(self):
    """Read the newest state from disk (the other process may have changed it). Call only while holding DATA_LOCK."""
    with self.lock:
        self.s = load_state()


Engine.reload = _engine_reload


def export_backup(dest_dir):
    """Zip state.json + the packs into dest_dir. secrets.json (API key, PIN) is NEVER put in the zip. -> path."""
    import zipfile
    os.makedirs(dest_dir, exist_ok=True)
    name = "TheSystem-backup-%s.zip" % time.strftime("%Y%m%d-%H%M%S")
    path = os.path.join(dest_dir, name)
    with DATA_LOCK:
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            if os.path.exists(STATE_FILE):
                z.write(STATE_FILE, "state.json")
            pk = os.path.join(APP_DIR, "packs")
            if os.path.isdir(pk):
                for f in sorted(os.listdir(pk)):
                    if f.lower().endswith(".json"):
                        z.write(os.path.join(pk, f), "packs/" + f)
    return path


def import_backup(zip_path):
    """Put a backup zip back. The current state is kept first as state.json.before-import. -> (ok, message)."""
    import zipfile
    import io
    try:
        with zipfile.ZipFile(zip_path) as z:
            names = z.namelist()
            if "state.json" not in names:
                return False, "This zip has no state.json. Nothing was changed."
            raw = z.read("state.json")
            try:
                data = json.loads(raw.decode("utf-8"))
            except ValueError:
                return False, "The state.json inside is damaged. Nothing was changed."
            if not _state_ok(data):
                return False, "The state.json inside is not a System file. Nothing was changed."
            if any(k in data.get("settings", {}) for k in SECRET_KEYS) or any(k in data for k in SECRET_KEYS):
                for k in SECRET_KEYS:
                    data.pop(k, None)
                    data.get("settings", {}).pop(k, None)
            with DATA_LOCK:
                if os.path.exists(STATE_FILE):
                    shutil_copy(STATE_FILE, STATE_FILE + ".before-import")
                os.makedirs(os.path.join(APP_DIR, "packs"), exist_ok=True)
                _write_json_atomic(STATE_FILE, data)
                n = 0
                for nm in names:
                    if nm.startswith("packs/") and nm.lower().endswith(".json") and "/" not in nm[6:] and ".." not in nm:
                        with open(os.path.join(APP_DIR, "packs", nm[6:]), "wb") as f:
                            f.write(z.read(nm))
                        n += 1
        return True, "Backup restored. %d pack file(s) restored. Your old progress is kept as state.json.before-import." % n
    except zipfile.BadZipFile:
        return False, "That is not a zip file. Nothing was changed."
    except Exception as ex:
        log_error("import_backup")
        return False, "Import failed: %s. Nothing was changed." % str(ex)[:80]


def shutil_copy(a, b):
    import shutil
    shutil.copyfile(a, b)


def add_pack_file(path):
    """Copy one pack .json into the packs folder and re-read all packs. -> message."""
    try:
        with open(path, encoding="utf-8") as f:
            raw = f.read()
        try:
            json.loads(raw)
        except ValueError:
            json.loads(_pack_clean(raw))
    except Exception as ex:
        return "That file is not a readable pack: %s" % str(ex)[:80]
    os.makedirs(os.path.join(APP_DIR, "packs"), exist_ok=True)
    dest = os.path.join(APP_DIR, "packs", os.path.basename(path))
    shutil_copy(path, dest)
    rep = load_packs()
    return "Pack added. " + "; ".join(rep[-4:])


def judge_challenges(eng):
    """The AI checks the S-rank challenges that are waiting (same rules as the laptop version). -> list of messages."""
    out = []
    with eng.lock:
        pend = [(i, dict(c)) for i, c in enumerate(eng.s["challenges"]) if c.get("ok") is None]
    if not pend:
        return ["No challenge is waiting to be checked."]
    if not (api_key(eng.s) and online()):
        return ["I need the internet and an AI key to check a challenge. It stays saved."]
    for i, c in pend:
        prompt = (
            "You are a strict Sri Lankan A/L physical science examiner. A student reports a 'challenge' to a past paper or its marking "
            "scheme in %s: \"%s\". Accept ONLY if it is specific (names the question or concept), technically plausible, and shows real "
            "understanding: a genuine error or ambiguity found, or a harder question the student made AND solved, with the key step stated. "
            "Reject vague or boastful claims. Reply with ONLY JSON: "
            '{"valid": true, "reason": "one short sentence", "ask": "what detail to add if rejected"}' % (c["s"], c["t"]))
        ok, text, _s = llm(eng.s, prompt, max_tokens=400, timeout=60)
        if not ok:
            out.append(text)
            return out
        data = parse_json_block(text)
        if not isinstance(data, dict) or "valid" not in data:
            out.append("I could not read the AI's answer. Try again later.")
            return out
        with eng.lock:
            if i < len(eng.s["challenges"]):
                eng.s["challenges"][i]["ok"] = bool(data["valid"])
            g = eng.award(20, "intellect", "Challenge accepted: " + c["s"]) if data["valid"] else 0
        if data["valid"]:
            out.append("Challenge accepted for %s. Plus %d MP. %s" % (c["s"], g, str(data.get("reason", ""))[:140]))
        else:
            out.append("Challenge not accepted: %s %s The AI can be wrong; add detail and try again." % (
                str(data.get("reason", ""))[:140], str(data.get("ask", ""))[:140]))
    return out


def smart_command(eng, text):
    """Ask the AI to turn a loose sentence into one of the System's commands ('' when it cannot)."""
    try:
        ok, out_, _s = llm(eng.s, "Turn the student's sentence into ONE of these exact command forms, or reply NONE.\n" +
                           eng.help_text() + "\nSentence: " + text + "\nReply with the command only.", max_tokens=120, timeout=30)
        cmd = out_.strip().splitlines()[0].strip() if ok and out_.strip() else ""
        return cmd if cmd and cmd.upper() != "NONE" else ""
    except Exception:
        return ""


def ldg_parse(text):
    """Turn the AI's answer into 5 clean questions of 20 marks, or None. Never accepts a half-made question."""
    data = parse_json_block(text)
    items = data.get("questions") if isinstance(data, dict) else data
    if not isinstance(items, list):
        return None
    out = []
    for it in items:
        if not isinstance(it, dict):
            continue
        q, sc = str(it.get("q", "")).strip(), str(it.get("scheme", "")).strip()
        if len(q) < 10 or len(sc) < 5:
            continue
        out.append({"q": q[:700], "marks": 100.0 / LESSON_DUNGEON_Q, "scheme": sc[:900]})
    if len(out) < LESSON_DUNGEON_Q:
        return None
    return out[:LESSON_DUNGEON_Q]


def ldg_generate(eng, lid):
    """Ask the AI for the dungeon questions of one finished lesson (needs the internet and your key), save them, start the dungeon.
    Network work: the phone app calls this in a background thread, not on the screen thread. -> message."""
    with eng.lock:
        w = next((x for x in eng.s["syllabus"] if x["id"] == lid), None)
        if not w:
            return "I cannot find that lesson."
        if w.get("dg") and w["dg"].get("qs"):
            return eng.ldg_start(lid)
        subject, title, url = w["subject"], w["title"], w.get("url", "")
        have_key = api_key(eng.s)
    if not have_key:
        return "I need your AI key to make the dungeon. Add it in Settings. The lesson stays done. Say 'start dungeon' later."
    if not online():
        return "No internet. The lesson stays done. Say 'start dungeon' when you are online."
    prompt = (
        "You are a strict Sri Lankan G.C.E. Advanced Level examiner for %s (Physical Science stream). Write exactly %d exam-style questions "
        "to test ONLY this lesson: \"%s\"%s. Mix recall, calculation and explanation, at A/L difficulty. Every question must be answerable "
        "alone and have one clear correct answer. For each give a marking scheme: the key steps and the final answer, so a student can mark "
        "himself out of 20. Plain text only, no LaTeX, write maths like x^2 and sqrt(x). If you are not sure about a fact, do not use it. "
        'Reply with ONLY JSON: {"questions": [{"q": "...", "scheme": "..."}]}' % (subject, LESSON_DUNGEON_Q, title, (" (source: %s)" % url) if url else ""))
    qs = None
    last = ""
    for _ in range(2):
        ok, text, _s = llm(eng.s, prompt, max_tokens=3000, timeout=90)
        if not ok:
            last = text
            continue
        qs = ldg_parse(text)
        if qs:
            break
    if not qs:
        return "I could not make good questions this time (%s). The lesson stays done. Say 'start dungeon' to try again." % (last[:80] or "the AI answer was not usable")
    with eng.lock:
        w = next((x for x in eng.s["syllabus"] if x["id"] == lid), None)
        if not w:
            return "That lesson was removed."
        w["dg"] = {"qs": qs, "tries": 0, "cleared": False, "scores": []}
        return eng.ldg_start(lid)


def photo_review(eng, paths):
    """A photo of your whiteboard working. In a lesson dungeon: the AI suggests marks from the marking scheme and you still type your own marks.
    Free check: the AI reads your lines and says which line goes wrong first. Nothing is saved and no MP is given. Network work: run in a thread. -> message."""
    with eng.lock:
        ctx = eng.photo_context()
        have_key = api_key(eng.s)
    if not paths:
        return "No photo was chosen."
    if not have_key:
        return "I need your AI key to read a photo. Add it in Settings. You can still mark yourself."
    if not online():
        return "No internet. Mark yourself now, or try the photo again later."
    try:
        files = [file_part(p) for p in paths[:3]]
    except (ValueError, OSError) as e:
        return str(e)
    if ctx["mode"] == "dungeon":
        prompt = (
            "You are a strict Sri Lankan G.C.E. A/L examiner. The attached photo(s) show a student's handwritten working on a whiteboard or paper for ONE question.\n"
            "QUESTION: %s\nMARKING SCHEME: %s\nMAXIMUM MARKS: %g\n"
            "Mark ONLY what you can clearly read, using the marking scheme. If the writing is unreadable or does not match this question, say readable=false and do not guess. "
            "Reply with ONLY JSON: "
            '{"readable": true, "awarded": 0, "out_of": %g, "reason": "two short simple sentences", "missing": ["short"]}' % (ctx["q"], ctx["scheme"], ctx["marks"], ctx["marks"]))
    else:
        prompt = (
            "You are a careful Sri Lankan A/L physical science teacher. The attached photo(s) show a student's handwritten working. "
            "Read it line by line. Say which line goes wrong FIRST, and why, in simple English. If everything is right, say so. "
            "If a line is unreadable, say so. Do not invent lines that are not there. "
            'Reply with ONLY JSON: {"readable": true, "summary": "two simple sentences", "first_error": "line and reason, or none", "unreadable": ["short"]}')
    ok, text, _s = llm(eng.s, prompt, files=files, want_json=True, max_tokens=1200, timeout=120)
    if not ok:
        return text + " You can mark yourself."
    data = parse_json_block(text)
    if not isinstance(data, dict) or "readable" not in data:
        return "I could not read the AI's answer. Try again with a clearer photo."
    if not data.get("readable"):
        return "The AI could not read your writing. Take a closer photo with good light, or mark yourself."
    if ctx["mode"] == "free":
        return "PHOTO CHECK (the AI can be wrong):\n%s\nFirst error: %s%s" % (
            str(data.get("summary", ""))[:400], str(data.get("first_error", "none"))[:300],
            ("\nCould not read: " + ", ".join(str(x) for x in data.get("unreadable", [])[:5])) if data.get("unreadable") else "")
    try:
        got = float(data.get("awarded"))
    except (TypeError, ValueError):
        return "The AI gave marks I could not use. Mark yourself with the scheme."
    if not 0 <= got <= ctx["marks"]:
        return "The AI gave marks outside 0 to %g, so I ignore them. Mark yourself with the scheme." % ctx["marks"]
    with eng.lock:
        run = eng.s.get("ldg")
        if not run or run["lid"] != ctx["lid"] or run["i"] != ctx["i"]:
            return "You moved on while the AI was reading. The photo result is dropped."
        run["phase"] = "mark"
        run["paused"] = False
        return "AI SUGGESTS %g of %g (it can be wrong): %s\nYou decide. Check the scheme, then type your own marks.\n%s" % (
            got, ctx["marks"], str(data.get("reason", ""))[:300], eng.ldg_ask())
