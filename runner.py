"""One scan step, used by the background service AND by the screen. No screen code. Testable with a fake clock."""
import os
import time
import datetime as dt
import engine as E
import droid

UI_ALIVE = lambda: os.path.join(E.APP_DIR, "ui_alive")     # noqa: E731  the screen touches this file while it is open


def ui_touch():
    try:
        os.makedirs(E.APP_DIR, exist_ok=True)
        with open(UI_ALIVE(), "w") as f:
            f.write(str(time.time()))
    except OSError:
        pass


def ui_open(max_age=25.0):
    try:
        return time.time() - os.path.getmtime(UI_ALIVE()) < max_age
    except OSError:
        return False


def tick(eng, now=None, post=None, ui_is_open=None):
    """Reload the newest state, run the scan (settle, catch-up, check-ins, quest alerts, incident, drain), save, and send phone
    notifications for new messages. Quiet hours: nothing is sent, the messages wait (like the laptop version). -> list of messages sent."""
    post = post or droid.post
    now = now or dt.datetime.now()
    hm = now.strftime("%H:%M")
    ui = ui_open() if ui_is_open is None else ui_is_open
    sent = []
    with E.DATA_LOCK:
        eng.reload()
        eng.apply_quiet()
        eng.scan(now)
        if not E.is_quiet(hm) and not ui:
            new = [n for n in eng.s["inbox"] if not n["announced"]]
            for n in new:
                n["announced"] = True
            new.sort(key=lambda n: (not n["urgent"], -n["t"]))
            sent = [dict(n) for n in new[:5]]            # after a long catch-up: the 5 most important, the rest are in the Inbox
        eng.save()
    for n in sent:
        post(n["title"], n["id"], urgent=bool(n["urgent"]))
    return sent
