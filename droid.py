"""Everything that talks to Android: notifications, alarms, the background service, battery settings, file export.
Every function does nothing (and returns False/None) when not running on Android, so the same code can be tested on a computer.
Nothing in here is tested on a real phone yet (NOT TESTED)."""
import os
import time

ON_ANDROID = "ANDROID_ARGUMENT" in os.environ or "ANDROID_PRIVATE" in os.environ

CH_CALM, CH_URGENT, CH_SERVICE = "system_calm", "system_urgent", "system_service"
OPEN_TEXT = "Open THE SYSTEM"
ALARM_EVERY_SECS = 300          # the backup alarm restarts the service within 5 minutes if Android killed it


def data_dir():
    base = os.environ.get("ANDROID_PRIVATE") or os.path.join(os.path.expanduser("~"), ".system_app_android")
    return os.path.join(base, "system_data")


def _ctx():
    from jnius import autoclass
    try:
        svc = autoclass("org.kivy.android.PythonService").mService
        if svc is not None:
            return svc
    except Exception:
        pass
    return autoclass("org.kivy.android.PythonActivity").mActivity


def ensure_channels():
    if not ON_ANDROID:
        return False
    try:
        from jnius import autoclass
        ctx = _ctx()
        Build = autoclass("android.os.Build$VERSION")
        if Build.SDK_INT < 26:
            return True
        NM = autoclass("android.app.NotificationManager")
        NC = autoclass("android.app.NotificationChannel")
        mgr = ctx.getSystemService("notification")
        for cid, name, imp in ((CH_CALM, "System messages", NM.IMPORTANCE_DEFAULT), (CH_URGENT, "System urgent messages", NM.IMPORTANCE_HIGH),
                               (CH_SERVICE, "System is watching the time", NM.IMPORTANCE_LOW)):
            mgr.createNotificationChannel(NC(cid, name, imp))
        return True
    except Exception:
        return False


def _launch_intent(ctx, tab):
    pm = ctx.getPackageManager()
    it = pm.getLaunchIntentForPackage(ctx.getPackageName())
    it.putExtra("open_tab", tab or "Inbox")
    it.setFlags(0x20000000 | 0x10000000)        # SINGLE_TOP | NEW_TASK
    return it


def post(title, nid, urgent=False, tab="Inbox"):
    """One phone notification. The text only says to open the System; the message itself is read inside the app."""
    if not ON_ANDROID:
        return False
    try:
        from jnius import autoclass
        ctx = _ctx()
        ensure_channels()
        PI = autoclass("android.app.PendingIntent")
        Build = autoclass("android.os.Build$VERSION")
        flags = PI.FLAG_UPDATE_CURRENT | (PI.FLAG_IMMUTABLE if Build.SDK_INT >= 23 else 0)
        pi = PI.getActivity(ctx, abs(hash(str(nid))) % 100000, _launch_intent(ctx, tab), flags)
        icon = ctx.getApplicationInfo().icon
        ch = CH_URGENT if urgent else CH_CALM
        if Build.SDK_INT >= 26:
            B = autoclass("android.app.Notification$Builder")
            b = B(ctx, ch)
        else:
            B = autoclass("android.app.Notification$Builder")
            b = B(ctx)
        b.setSmallIcon(icon)
        b.setContentTitle(title[:60] if title else "THE SYSTEM")
        b.setContentText(OPEN_TEXT)
        b.setContentIntent(pi)
        b.setAutoCancel(True)
        ctx.getSystemService("notification").notify(abs(hash(str(nid))) % 100000 + 100, b.build())
        return True
    except Exception:
        return False


def start_service():
    """Start the foreground service (it shows a small low-priority notification)."""
    if not ON_ANDROID:
        return False
    try:
        from jnius import autoclass
        ctx = _ctx()
        ensure_channels()
        cls = autoclass(ctx.getPackageName() + ".ServiceScan")
        cls.start(ctx, "")
        return True
    except Exception:
        return False


def schedule_alarm(delay=ALARM_EVERY_SECS):
    """AlarmManager backup: in `delay` seconds Android starts the service again if it is not running."""
    if not ON_ANDROID:
        return False
    try:
        from jnius import autoclass
        ctx = _ctx()
        cls = autoclass(ctx.getPackageName() + ".ServiceScan")
        intent = cls.getDefaultIntent(ctx, "", "", "", "")
        PI = autoclass("android.app.PendingIntent")
        Build = autoclass("android.os.Build$VERSION")
        flags = PI.FLAG_UPDATE_CURRENT | (PI.FLAG_IMMUTABLE if Build.SDK_INT >= 23 else 0)
        pi = PI.getForegroundService(ctx, 7, intent, flags) if Build.SDK_INT >= 26 else PI.getService(ctx, 7, intent, flags)
        am = ctx.getSystemService("alarm")
        when = int(time.time() * 1000) + int(delay * 1000)
        if Build.SDK_INT >= 23:
            am.setExactAndAllowWhileIdle(0, when, pi)
        else:
            am.setExact(0, when, pi)
        return True
    except Exception:
        return False


def request_ignore_battery():
    """Opens Android's own question 'let this app ignore battery optimisation?'."""
    if not ON_ANDROID:
        return False
    try:
        from jnius import autoclass
        Intent = autoclass("android.content.Intent")
        Uri = autoclass("android.net.Uri")
        act = autoclass("org.kivy.android.PythonActivity").mActivity
        it = Intent("android.settings.REQUEST_IGNORE_BATTERY_OPTIMIZATIONS")
        it.setData(Uri.parse("package:" + act.getPackageName()))
        act.startActivity(it)
        return True
    except Exception:
        return False


def open_app_settings():
    if not ON_ANDROID:
        return False
    try:
        from jnius import autoclass
        Intent = autoclass("android.content.Intent")
        Uri = autoclass("android.net.Uri")
        act = autoclass("org.kivy.android.PythonActivity").mActivity
        it = Intent("android.settings.APPLICATION_DETAILS_SETTINGS")
        it.setData(Uri.parse("package:" + act.getPackageName()))
        act.startActivity(it)
        return True
    except Exception:
        return False


def start_tab_from_intent():
    """The tab the notification asked for (or None)."""
    if not ON_ANDROID:
        return None
    try:
        from jnius import autoclass
        act = autoclass("org.kivy.android.PythonActivity").mActivity
        return act.getIntent().getStringExtra("open_tab")
    except Exception:
        return None


def bind_new_intent(cb):
    if not ON_ANDROID:
        return
    try:
        import android.activity as aa
        aa.bind(on_new_intent=lambda intent: cb(intent.getStringExtra("open_tab")))
    except Exception:
        pass


def request_runtime_permissions():
    """Android 13 and later ask for the notification permission here. Android 10 does not need it."""
    if not ON_ANDROID:
        return
    try:
        from android.permissions import request_permissions, Permission
        request_permissions(["android.permission.POST_NOTIFICATIONS"])
    except Exception:
        pass


# ---- backup files ----
def export_dir():
    """Where the app can always write. The Files app can open it on Android 10."""
    if ON_ANDROID:
        try:
            ctx = _ctx()
            d = ctx.getExternalFilesDir(None)
            if d is not None:
                return os.path.join(d.getAbsolutePath(), "backups")
        except Exception:
            pass
    return os.path.join(data_dir(), "backups")


def share_to_documents(path):
    """Also copy the zip into the phone's public Documents folder (so Files and Huawei Drive can see it). -> message."""
    if not ON_ANDROID:
        return "Saved in %s" % os.path.dirname(path)
    try:
        from androidstorage4kivy import SharedStorage
        from android.storage import primary_external_storage_path  # noqa
        from jnius import autoclass
        Env = autoclass("android.os.Environment")
        SharedStorage().copy_to_shared(path, collection=Env.DIRECTORY_DOCUMENTS)
        return "Saved in Documents (Files app > Documents) and in %s" % os.path.dirname(path)
    except Exception:
        return "Saved in %s (Files app > Android > data > the app > files > backups)" % os.path.dirname(path)


def choose_file(callback):
    """Let the user pick a file (backup zip or pack). callback(private_copy_path or None)."""
    if not ON_ANDROID:
        callback(None)
        return
    try:
        from androidstorage4kivy import Chooser, SharedStorage

        def got(uris):
            if not uris:
                callback(None)
                return
            try:
                callback(SharedStorage().copy_from_shared(uris[0]))
            except Exception:
                callback(None)
        Chooser(got).choose_content("*/*")
    except Exception:
        callback(None)


def choose_images(callback):
    """Let the user pick up to 3 photos. callback(list of private copy paths, empty when nothing was chosen). NOT TESTED on a phone."""
    if not ON_ANDROID:
        callback([])
        return
    try:
        from androidstorage4kivy import Chooser, SharedStorage

        def got(uris):
            out = []
            for u in (uris or [])[:3]:
                try:
                    out.append(SharedStorage().copy_from_shared(u))
                except Exception:
                    pass
            callback(out)
        ch = Chooser(got)
        try:
            ch.choose_content("image/*", multiple=True)
        except TypeError:
            ch.choose_content("image/*")
    except Exception:
        callback([])


_WL = [None]


def acquire_wakelock():
    """Keeps the phone's CPU awake for the service, so the 30-second scan is not delayed while the screen is off. Costs some battery."""
    if not ON_ANDROID or _WL[0] is not None:
        return False
    try:
        pm = _ctx().getSystemService("power")
        wl = pm.newWakeLock(1, "TheSystem:scan")       # 1 = PARTIAL_WAKE_LOCK
        wl.setReferenceCounted(False)
        wl.acquire()
        _WL[0] = wl
        return True
    except Exception:
        return False


def open_url(url):
    """Open a web address in the phone's browser (or the computer's browser when testing)."""
    if ON_ANDROID:
        try:
            from jnius import autoclass
            Intent = autoclass("android.content.Intent")
            Uri = autoclass("android.net.Uri")
            act = autoclass("org.kivy.android.PythonActivity").mActivity
            it = Intent(Intent.ACTION_VIEW, Uri.parse(url))
            act.startActivity(it)
            return True
        except Exception:
            return False
    try:
        import webbrowser
        return webbrowser.open(url)
    except Exception:
        return False
