"""THE SYSTEM - Android app (Kivy). Typed commands are the main input. The rules live in engine.py and are not changed here."""
import os
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import droid  # noqa: E402
os.environ["SYSTEM_APP_DIR"] = droid.data_dir()

from kivy.app import App  # noqa: E402
from kivy.clock import Clock, mainthread  # noqa: E402
from kivy.core.window import Window  # noqa: E402
from kivy.metrics import dp, sp  # noqa: E402
from kivy.uix.boxlayout import BoxLayout  # noqa: E402
from kivy.uix.button import Button  # noqa: E402
from kivy.uix.label import Label  # noqa: E402
from kivy.uix.progressbar import ProgressBar  # noqa: E402
from kivy.uix.screenmanager import ScreenManager, Screen, NoTransition  # noqa: E402
from kivy.uix.scrollview import ScrollView  # noqa: E402
from kivy.uix.textinput import TextInput  # noqa: E402
from kivy.uix.togglebutton import ToggleButton  # noqa: E402

import engine as E  # noqa: E402
import views  # noqa: E402
import runner  # noqa: E402

BG = (0.04, 0.06, 0.12, 1)
PANEL = (0.08, 0.11, 0.2, 1)
FG = (0.9, 0.94, 1, 1)
MUTED = (0.55, 0.62, 0.75, 1)
STYLE = {"": FG, "m": MUTED, "ok": (0.4, 0.95, 0.6, 1), "warn": (1, 0.8, 0.3, 1), "bad": (1, 0.4, 0.4, 1)}
TABS = ["Chat", "Today", "Skills", "Memory", "Status", "Inbox", "Settings"]
TAB_ALIAS = {"Mistakes": "Memory", "Courses": "Memory", "Quests": "Today"}
BIG = sp(18)
Window.clearcolor = BG


def hexcol(c):
    return "%02x%02x%02x" % (int(c[0] * 255), int(c[1] * 255), int(c[2] * 255))


def wrap_label(text, color=FG, size=BIG, bold=False, **kw):
    lb = Label(text=text, color=color, font_size=size, bold=bold, size_hint_y=None, halign="left", valign="top", **kw)
    lb.bind(width=lambda w, v: setattr(w, "text_size", (v - dp(8), None)))
    lb.bind(texture_size=lambda w, v: setattr(w, "height", v[1] + dp(6)))
    return lb


def big_button(text, color=(0.15, 0.3, 0.7, 1), **kw):
    return Button(text=text, font_size=BIG, background_normal="", background_color=color, size_hint_y=None, height=dp(56), **kw)


class Lines(ScrollView):
    """A scrolling list of (style, text) lines."""
    def __init__(self, **kw):
        super().__init__(**kw)
        self.box = BoxLayout(orientation="vertical", size_hint_y=None, padding=dp(8), spacing=dp(2))
        self.box.bind(minimum_height=self.box.setter("height"))
        self.add_widget(self.box)

    def set_lines(self, lines, accent=(0.3, 0.7, 1, 1)):
        self.box.clear_widgets()
        for st, tx in lines:
            col = accent if st in ("h", "big") else STYLE.get(st, FG)
            self.box.add_widget(wrap_label(tx, col, sp(24) if st == "big" else BIG, bold=st in ("h", "big")))


class SystemApp(App):
    title = "THE SYSTEM"

    # ------------------------------------------------------------ build
    def build(self):
        self.eng = None
        self.msgs = []
        self.accent = (0.3, 0.7, 1, 1)
        self.last_gate_text = ""
        root = BoxLayout(orientation="vertical")
        self.header = Label(text="THE SYSTEM", color=self.accent, font_size=sp(20), bold=True, size_hint_y=None, height=dp(44))
        root.add_widget(self.header)
        self.sm = ScreenManager(transition=NoTransition())
        root.add_widget(self.sm)
        nav = BoxLayout(size_hint_y=None, height=dp(52))
        self.navbtn = {}
        for t in TABS:
            b = ToggleButton(text=t, group="nav", font_size=sp(14), allow_no_selection=False, background_normal="",
                             background_down="", background_color=PANEL)
            b.bind(on_release=lambda w, tt=t: self.show_tab(tt))
            b.bind(state=lambda w, v: setattr(w, "background_color", (0.12, 0.3, 0.65, 1) if v == "down" else PANEL))
            self.navbtn[t] = b
            nav.add_widget(b)
        root.add_widget(nav)
        self.views = {}
        self.build_chat()
        for t in ("Today", "Skills", "Memory", "Status", "Inbox"):
            sc = Screen(name=t)
            ln = Lines()
            sc.add_widget(ln)
            self.views[t] = ln
            self.sm.add_widget(sc)
        self.build_settings()
        Window.softinput_mode = "below_target"
        return root

    def build_chat(self):
        sc = Screen(name="Chat")
        box = BoxLayout(orientation="vertical")
        self.chat = Lines()
        box.add_widget(self.chat)
        # active quest timer
        self.act_box = BoxLayout(orientation="vertical", size_hint_y=None, height=0, opacity=0)
        self.act_lbl = wrap_label("", self.accent, sp(16))
        self.act_bar = ProgressBar(max=100, value=0, size_hint_y=None, height=dp(14))
        self.act_box.add_widget(self.act_lbl)
        self.act_box.add_widget(self.act_bar)
        self.act_box.add_widget(big_button("Open lesson", (0.15, 0.3, 0.7, 1), on_release=lambda *_: self.send_text("open lesson")))
        box.add_widget(self.act_box)
        # offer: big Accept / Refuse
        self.offer_box = BoxLayout(size_hint_y=None, height=0, opacity=0, spacing=dp(8), padding=dp(4))
        self.offer_lbl = wrap_label("", (1, 0.8, 0.3, 1), sp(16))
        row = BoxLayout(spacing=dp(8))
        row.add_widget(big_button("ACCEPT", (0.1, 0.55, 0.3, 1), on_release=lambda *_: self.send_text("accept")))
        row.add_widget(big_button("REFUSE", (0.6, 0.15, 0.15, 1), on_release=lambda *_: self.send_text("refuse")))
        self.offer_box.orientation = "vertical"
        self.offer_box.add_widget(self.offer_lbl)
        self.offer_box.add_widget(row)
        box.add_widget(self.offer_box)
        # gate
        self.gate_box = BoxLayout(orientation="vertical", size_hint_y=None, height=0, opacity=0, spacing=dp(4))
        self.gate_scroll = Lines(size_hint_y=None, height=dp(170))
        self.gate_box.add_widget(self.gate_scroll)
        self.gate_row = BoxLayout(size_hint_y=None, height=dp(56), spacing=dp(6))
        self.mark_in = TextInput(hint_text="marks", input_filter="float", multiline=False, font_size=BIG, size_hint_x=0.3)
        self.gate_row.add_widget(self.mark_in)
        self.mark_btn = big_button("Send marks", on_release=lambda *_: self.send_mark())
        self.gate_row.add_widget(self.mark_btn)
        self.gate_row.add_widget(big_button("Photo", (0.15, 0.3, 0.5, 1), on_release=lambda *_: self.send_text("check photo")))
        self.gate_row.add_widget(big_button("Pause gate", (0.45, 0.35, 0.1, 1), on_release=lambda *_: self.send_text("pause gate")))
        self.gate_box.add_widget(self.gate_row)
        box.add_widget(self.gate_box)
        # input
        row = BoxLayout(size_hint_y=None, height=dp(56), spacing=dp(4))
        self.inp = TextInput(hint_text="Type a command", multiline=False, font_size=BIG, write_tab=False)
        self.inp.bind(on_text_validate=lambda *_: self.on_send())
        row.add_widget(self.inp)
        row.add_widget(big_button("Send", size_hint_x=0.25, on_release=lambda *_: self.on_send()))
        box.add_widget(row)
        sc.add_widget(box)
        self.sm.add_widget(sc)

    def build_settings(self):
        sc = Screen(name="Settings")
        sv = ScrollView()
        box = BoxLayout(orientation="vertical", size_hint_y=None, padding=dp(8), spacing=dp(6))
        box.bind(minimum_height=box.setter("height"))
        self.set_box = box
        sv.add_widget(box)
        sc.add_widget(sv)
        self.sm.add_widget(sc)
        self.fields = {}

        def field(label, key, hint=""):
            box.add_widget(wrap_label(label, MUTED, sp(15)))
            ti = TextInput(multiline=False, font_size=BIG, size_hint_y=None, height=dp(48), hint_text=hint)
            box.add_widget(ti)
            self.fields[key] = ti
        box.add_widget(wrap_label("SETTINGS", self.accent, sp(22), bold=True))
        field("Mode: normal, light, vacation or emergency", "mode")
        field("Quiet hours start (HH:MM)", "quiet_from")
        field("Quiet hours end (HH:MM)", "quiet_to")
        field("Check-in: awake (HH:MM)", "ci_awake")
        field("Check-in: eaten (HH:MM)", "ci_eaten")
        field("Check-in: teeth (HH:MM)", "ci_teeth")
        box.add_widget(big_button("Save settings", on_release=lambda *_: self.save_settings()))
        box.add_widget(wrap_label("AI key (kept only on this phone)", MUTED, sp(15)))
        self.key_in = TextInput(multiline=False, password=True, font_size=BIG, size_hint_y=None, height=dp(48), hint_text="Gemini key")
        box.add_widget(self.key_in)
        box.add_widget(big_button("Save key", on_release=lambda *_: self.save_key()))
        box.add_widget(wrap_label("BACKUP (no API key goes into a backup)", self.accent, sp(18), bold=True))
        box.add_widget(big_button("Export backup", on_release=lambda *_: self.do_export()))
        box.add_widget(big_button("Import backup (pick a zip)", on_release=lambda *_: self.do_import()))
        box.add_widget(big_button("Add a pack file (pick a .json)", on_release=lambda *_: self.do_pack()))
        box.add_widget(wrap_label("KEEP THE SYSTEM ALIVE", self.accent, sp(18), bold=True))
        box.add_widget(big_button("Allow background (battery)", on_release=lambda *_: droid.request_ignore_battery()))
        box.add_widget(big_button("Open this app's phone settings", on_release=lambda *_: droid.open_app_settings()))
        box.add_widget(big_button("Check the System is healthy", on_release=lambda *_: self.send_text("system health")))
        box.add_widget(big_button("Run self test", on_release=lambda *_: self.send_text("run self test")))
        self.set_msg = wrap_label("", (1, 0.8, 0.3, 1), sp(16))
        box.add_widget(self.set_msg)

    # ------------------------------------------------------------ start
    def on_start(self):
        droid.request_runtime_permissions()
        self.seed_packs()
        with E.DATA_LOCK:
            self.eng = E.Engine()
            self.eng.apply_quiet()
        runner.ui_touch()
        droid.ensure_channels()
        droid.start_service()
        droid.schedule_alarm()
        droid.bind_new_intent(self.open_from_intent)
        tab = droid.start_tab_from_intent()
        self.show_tab(TAB_ALIAS.get(tab, tab) if tab in TABS or tab in TAB_ALIAS else "Chat")
        self.catch_up(first=True)
        Clock.schedule_interval(lambda dt: self.tick(), 30)
        Clock.schedule_interval(lambda dt: self.fast(), 1)

    def seed_packs(self):
        """First run only: copy the packs shipped inside the app into the packs folder. Existing files are never overwritten."""
        try:
            src = os.path.join(os.path.dirname(os.path.abspath(__file__)), "packs")
            dst = os.path.join(droid.data_dir(), "packs")
            os.makedirs(dst, exist_ok=True)
            if os.path.isdir(src):
                for f in os.listdir(src):
                    if f.lower().endswith(".json") and not os.path.exists(os.path.join(dst, f)):
                        with open(os.path.join(src, f), "rb") as a, open(os.path.join(dst, f), "wb") as b:
                            b.write(a.read())
        except Exception:
            E.log_error("seed_packs")

    def on_resume(self):
        runner.ui_touch()
        self.catch_up()
        return True

    def on_pause(self):
        return True       # stay alive in the background; the service keeps scanning

    def open_from_intent(self, tab):
        Clock.schedule_once(lambda dt: self.show_tab(tab if tab in TABS else "Inbox"), 0)

    def catch_up(self, first=False):
        """Reopened after being closed: settle missed days, check-ins, incident and drain (see engine.scan)."""
        if E.SELFTEST_BUSY.is_set():
            return
        try:
            with E.DATA_LOCK:
                self.eng.reload()
                self.eng.apply_quiet()
                before = len(self.eng.s["inbox"])
                self.eng.scan()
                self.eng.save()
            self.announce_unseen()
            self.refresh()
        except Exception:
            E.log_error("catch_up")

    def tick(self):
        runner.ui_touch()
        if E.SELFTEST_BUSY.is_set():
            return
        try:
            with E.DATA_LOCK:
                self.eng.reload()
                self.eng.apply_quiet()
                self.eng.scan()
                self.eng.save()
            self.announce_unseen()
            self.refresh()
        except Exception:
            E.log_error("ui_tick")

    def announce_unseen(self):
        """While the app is open the System's messages appear in the chat (and are marked as announced so the service stays quiet)."""
        new = []
        with E.DATA_LOCK:
            self.eng.reload()
            for n in self.eng.s["inbox"]:
                if not n["announced"]:
                    n["announced"] = True
                    new.append(dict(n))
            if new:
                self.eng.save()
        for n in new:
            self.say("%s\n%s" % (n["title"], n["body"]), urgent=bool(n["urgent"]))

    # ------------------------------------------------------------ chat
    @mainthread
    def say(self, text, mine=False, urgent=False):
        self.msgs.append((mine, text))
        del self.msgs[:-150]
        self.render_chat()

    def render_chat(self):
        box = self.chat.box
        box.clear_widgets()
        for mine, tx in self.msgs:
            box.add_widget(wrap_label(("> " if mine else "") + tx, (0.7, 0.85, 1, 1) if mine else FG, BIG))
        Clock.schedule_once(lambda dt: setattr(self.chat, "scroll_y", 0), 0.05)

    def on_send(self):
        t = self.inp.text.strip()
        self.inp.text = ""
        if t:
            self.send_text(t)

    def send_mark(self):
        t = self.mark_in.text.strip()
        self.mark_in.text = ""
        if t:
            self.send_text(t)

    def send_text(self, text):
        self.say(text, mine=True)
        runner.ui_touch()
        if E.SELFTEST_BUSY.is_set():
            self.say("The self test is running. Wait about a minute, then try again.")
            return
        try:
            with E.DATA_LOCK:
                self.eng.reload()
                reply = self.eng.handle(text)
                self.eng.save()
        except Exception:
            E.log_error("send_text")
            self.say("Something went wrong. It is written in crash.log. Your progress was not changed by this command.")
            return
        self.handle_reply(text, reply)
        self.refresh()

    def handle_reply(self, text, reply):
        if not isinstance(reply, str):
            reply = str(reply)
        if reply == "UNKNOWN":
            if E.api_key(self.eng.s):
                self.say("Let me think about that.")
                threading.Thread(target=self.smart, args=(text,), daemon=True).start()
                return
            self.say("I did not understand. Say 'what can I say'.")
            return
        if reply.startswith("__tab__:"):
            nm = reply.split(":", 1)[1]
            if nm in TABS or nm in TAB_ALIAS:
                self.show_tab(TAB_ALIAS.get(nm, nm))
            else:
                self.say("\n".join(t for _s, t in views.lines_for(self.eng, nm))[:3000])
            return
        if reply.startswith("__url__:"):
            url, _, msg = reply[8:].partition("|")
            self.say(msg + "\n" + url)
            if not droid.open_url(url):
                self.say("I could not open the browser. Copy the address above.")
            return
        if reply == "__photo__":
            if not droid.ON_ANDROID:
                self.say("Photo choosing works on the phone only. On the phone I open your photos.")
                return
            self.say("Choose the photo of your working. I will ask the AI to read it. It only suggests; you decide the marks.")
            droid.choose_images(lambda paths: threading.Thread(target=self.photo, args=(paths,), daemon=True).start() if paths else self.say("No photo was chosen."))
            return
        if reply.startswith("__ldgen__:"):
            lid, _, msg = reply[10:].partition("|")
            self.say(msg)
            threading.Thread(target=self.ldgen, args=(lid,), daemon=True).start()
            return
        if reply == "__selftest__":
            self.say("Running the self test in a safe copy. It takes about a minute. Your progress is not touched.")
            threading.Thread(target=self.selftest, daemon=True).start()
            return
        if reply.startswith("__guide__"):
            pages = E.system_guide_pages() if reply.endswith(":system") else E.guide_pages()
            for title, body in pages:
                self.say(title + "\n" + body)
            return
        if reply == "__research__":
            self.say("Researching your road. This takes up to a minute.")
            threading.Thread(target=self.research, daemon=True).start()
            return
        if reply == "__opps__":
            self.say("Searching for competitions and exhibitions. This takes up to a minute.")
            threading.Thread(target=self.opps, daemon=True).start()
            return
        if reply == "__challenge__":
            self.say("Checking your challenge...")
            threading.Thread(target=self.judge, daemon=True).start()
            return
        if reply.startswith("__show__"):
            self.show_tab("Inbox")
            return
        if reply == "__cancel__":
            self.say("Closed.")
            return
        if reply == "__quit__":
            self.stop()
            return
        if reply.startswith("__"):
            self.say("That is not in the phone app (it needs the laptop: voice, camera, windows, music or photo marking).")
            return
        self.say(reply)

    def smart(self, text):
        cmd = E.smart_command(self.eng, text)
        if cmd:
            self.say("I think you meant: " + cmd)
            Clock.schedule_once(lambda dt: self.send_text(cmd), 0)
        else:
            self.say("I did not understand. Say 'what can I say'.")

    def selftest(self):
        try:
            summary, path = E.run_selftest_inprocess()
            self.say(summary)
        except Exception:
            E.log_error("selftest")
            self.say("The self test could not run. Nothing was changed.")
        Clock.schedule_once(lambda dt: self.tick(), 0)

    def research(self):
        ok, msg = E.run_research(self.eng.s, self.eng.lock)
        with E.DATA_LOCK:
            self.eng.save()
        self.say(msg)

    def opps(self):
        ok, msg = E.run_opps(self.eng.s, self.eng.lock)
        with E.DATA_LOCK:
            self.eng.save()
        self.say(msg)

    def photo(self, paths):
        self.say("Reading your photo...")
        try:
            msg = E.photo_review(self.eng, paths)
        except Exception:
            E.log_error("photo")
            msg = "The photo could not be read now. Mark yourself, or try again."
        with E.DATA_LOCK:
            self.eng.save()
        self.say(msg)
        self.refresh()

    def ldgen(self, lid):
        try:
            msg = E.ldg_generate(self.eng, lid)
        except Exception as ex:
            msg = "The dungeon could not be made now. Say 'start dungeon' to try again."
        with E.DATA_LOCK:
            self.eng.save()
        self.say(msg)
        self.refresh()

    def judge(self):
        for m in E.judge_challenges(self.eng):
            self.say(m)
        with E.DATA_LOCK:
            self.eng.save()

    # ------------------------------------------------------------ screens
    def show_tab(self, name):
        name = TAB_ALIAS.get(name, name)
        if name not in TABS:
            name = "Chat"
        self.sm.current = name
        for t, b in self.navbtn.items():
            b.state = "down" if t == name else "normal"
        if name == "Settings":
            self.load_settings()
        self.refresh()

    @mainthread
    def refresh(self):
        eng = self.eng
        if eng is None or E.SELFTEST_BUSY.is_set():
            return
        try:
            with eng.lock:
                lvl, rem, nd = E.level_of(eng.s["xp"])
                rk = eng.rank_t(lvl)
                self.accent = rk[2] and self.parse_color(rk[2])
                dr = eng.s.get("drain")
                self.header.text = "LV %d  RANK %s  MP %d/%d%s" % (lvl, rk[0], rem, nd, "   DRAIN!" if dr else "")
                self.header.color = (1, 0.4, 0.4, 1) if dr else self.accent
                cur = self.sm.current
                if cur in self.views:
                    self.views[cur].set_lines(views.lines_for(eng, cur), self.accent)
                offer, act, gr = eng.s.get("offer"), eng.s.get("active"), eng.s.get("gate_run")
                self.show_box(self.offer_box, bool(offer) and not act, dp(130))
                if offer:
                    self.offer_lbl.text = "QUEST: %s (%d min)" % (offer["title"], offer["mins"])
                self.show_box(self.act_box, bool(act), dp(120))
                if act:
                    left = eng.active_left()
                    tot = max(1, act["mins"] * 60)
                    self.act_bar.value = 100.0 * (tot - left) / tot
                    self.act_lbl.text = "ACTIVE  %s   %02d:%02d left" % (act["title"][:40], left // 60, left % 60)
                lr = eng.s.get("ldg")
                ldg_on = bool(lr) and not lr.get("paused")
                gate_on = (bool(gr) and not gr.get("paused")) or ldg_on
                self.show_box(self.gate_box, gate_on, dp(170) + dp(70))
                if gate_on:
                    txt = eng.ldg_ask() if ldg_on else eng.gate_ask()
                    self.gate_scroll.set_lines([("", txt)], self.accent)
                    mark_phase = (lr if ldg_on else gr).get("phase") == "mark"
                    self.mark_in.disabled = self.mark_btn.disabled = not mark_phase
        except Exception:
            E.log_error("refresh")

    @staticmethod
    def parse_color(c):
        try:
            c = c.lstrip("#")
            return (int(c[0:2], 16) / 255.0, int(c[2:4], 16) / 255.0, int(c[4:6], 16) / 255.0, 1)
        except Exception:
            return (0.3, 0.7, 1, 1)

    @staticmethod
    def show_box(box, on, h):
        box.height = h if on else 0
        box.opacity = 1 if on else 0
        box.disabled = not on

    def fast(self):
        """Every second: only the countdown bar (cheap)."""
        try:
            eng = self.eng
            act = eng.s.get("active") if eng and not E.SELFTEST_BUSY.is_set() else None
            if act:
                with eng.lock:
                    left = eng.active_left()
                tot = max(1, act["mins"] * 60)
                self.act_bar.value = 100.0 * (tot - left) / tot
                self.act_lbl.text = "ACTIVE  %s   %02d:%02d left" % (act["title"][:40], left // 60, left % 60)
                if left == 0:
                    self.tick()
        except Exception:
            pass

    # ------------------------------------------------------------ settings
    def load_settings(self):
        v = self.eng.settings_view()
        self.fields["mode"].text = v["mode"]
        self.fields["quiet_from"].text, self.fields["quiet_to"].text = v["quiet_from"], v["quiet_to"]
        self.fields["ci_awake"].text, self.fields["ci_eaten"].text, self.fields["ci_teeth"].text = (v["checkin"].get(k, "") for k in ("awake", "eaten", "teeth"))
        self.set_msg.text = "Gemini key: %s" % ("saved" if v["gemini_key_set"] else "not set")

    def save_settings(self):
        f = self.fields
        with E.DATA_LOCK:
            self.eng.reload()
            out = self.eng.settings_apply({"mode": f["mode"].text.strip().lower(), "quiet_from": f["quiet_from"].text.strip(),
                                           "quiet_to": f["quiet_to"].text.strip(),
                                           "checkin": {"awake": f["ci_awake"].text.strip(), "eaten": f["ci_eaten"].text.strip(), "teeth": f["ci_teeth"].text.strip()}})
            self.eng.save()
        self.set_msg.text = " ".join(out)

    def save_key(self):
        k = self.key_in.text.strip()
        self.key_in.text = ""
        if not k:
            self.set_msg.text = "Type the key first."
            return
        with E.DATA_LOCK:
            self.eng.reload()
            out = self.eng.settings_apply({"gemini_key": k})
            self.eng.save()
        self.set_msg.text = " ".join(out)

    def do_export(self):
        try:
            p = E.export_backup(droid.export_dir())
            self.set_msg.text = "Backup made: " + os.path.basename(p) + ". " + droid.share_to_documents(p)
        except Exception:
            E.log_error("export")
            self.set_msg.text = "Backup failed. See crash.log."

    def do_import(self):
        def got(path):
            if not path:
                self.set_msg.text = "No file chosen. (If the picker does not open, put the zip in %s and press Import again.)" % droid.export_dir()
                self.import_newest()
                return
            self.apply_import(path)
        droid.choose_file(got)
        if not droid.ON_ANDROID:
            self.import_newest()

    def import_newest(self):
        d = droid.export_dir()
        try:
            zs = sorted((f for f in os.listdir(d) if f.lower().endswith(".zip")), reverse=True)
        except OSError:
            zs = []
        if zs:
            self.apply_import(os.path.join(d, zs[0]))

    @mainthread
    def apply_import(self, path):
        ok, msg = E.import_backup(path)
        if ok:
            with E.DATA_LOCK:
                self.eng.reload()
                E.load_packs()
        self.set_msg.text = msg
        self.refresh()

    def do_pack(self):
        def got(path):
            if not path:
                self.set_msg.text = "No file chosen."
                return
            self.set_msg.text = E.add_pack_file(path)
        droid.choose_file(got)


if __name__ == "__main__":
    SystemApp().run()
