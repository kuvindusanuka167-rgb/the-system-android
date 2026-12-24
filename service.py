"""Background service (Android foreground service). It scans every 30 seconds and sends phone notifications.
Started by main.py and restarted by AlarmManager if Android kills it."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import droid  # noqa: E402
os.environ["SYSTEM_APP_DIR"] = droid.data_dir()
import engine as E  # noqa: E402
import runner  # noqa: E402


def main():
    droid.ensure_channels()
    droid.acquire_wakelock()
    eng = E.Engine()
    while True:
        try:
            runner.tick(eng)
        except Exception:
            E.log_error("service")
        droid.schedule_alarm()
        time.sleep(30)


if __name__ == "__main__":
    main()
