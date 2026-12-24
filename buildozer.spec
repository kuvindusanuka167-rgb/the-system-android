[app]
title = THE SYSTEM
package.name = thesystem
package.domain = org.thesystem
source.dir = .
source.include_exts = py,json
source.exclude_dirs = tests,.github,bin,.buildozer
source.exclude_patterns = *.md,*.txt
version = 1.0.0
requirements = python3,kivy==2.3.0,pyjnius,android,requests,urllib3,idna,charset-normalizer,certifi,androidstorage4kivy
orientation = portrait
fullscreen = 0
# The background service: scans every 30 seconds and sends phone notifications.
services = scan:service.py:foreground:sticky
android.permissions = INTERNET,FOREGROUND_SERVICE,WAKE_LOCK,REQUEST_IGNORE_BATTERY_OPTIMIZATIONS,SCHEDULE_EXACT_ALARM,POST_NOTIFICATIONS
android.api = 33
android.minapi = 24
android.ndk = 25b
android.archs = arm64-v8a
android.accept_sdk_license = True
android.allow_backup = False

[buildozer]
log_level = 2
warn_on_root = 1
