import sys,importlib.util,tempfile,os,shutil
from unittest.mock import MagicMock
for n in ("tkinter","tkinter.ttk","tkinter.messagebox","tkinter.filedialog","tkinter.simpledialog"): sys.modules[n]=MagicMock()
spec=importlib.util.spec_from_file_location("sa","engine.py"); m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
real=tempfile.mkdtemp(); m.APP_DIR=real; m.STATE_FILE=real+"/state.json"; os.makedirs(real+"/packs")
for f in os.listdir("packs") if os.path.isdir("packs") else []: shutil.copy("packs/"+f,real+"/packs/")
e=m.Engine(); e.save()
w=tempfile.mkdtemp()
m.selftest_main(w, real)
print(open(w+"/selftest_summary.txt").read() if os.path.exists(w+"/selftest_summary.txt") else "NO SUMMARY", os.listdir(w))
if os.path.exists(w+"/selftest_crash.txt"): print(open(w+"/selftest_crash.txt").read())
print(open(w+"/selftest_report.txt").read())
print("---HEALTH---"); print(e.health_text())
