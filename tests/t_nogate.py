import sys,importlib.util,tempfile,os,shutil
from unittest.mock import MagicMock
for n in ("tkinter","tkinter.ttk","tkinter.messagebox","tkinter.filedialog","tkinter.simpledialog"): sys.modules[n]=MagicMock()
spec=importlib.util.spec_from_file_location("sa","engine.py"); m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
m.APP_DIR=tempfile.mkdtemp(); m.STATE_FILE=os.path.join(m.APP_DIR,"state.json"); os.makedirs(m.APP_DIR+"/packs")
shutil.copy("packs/course_physics_chem_p1.json",m.APP_DIR+"/packs/")
e=m.Engine(); print(m.PACK_REPORT); print(len(m.COURSE_PACK),"courses")
e.s["settings"]["words_asked"]=[w[0] for w in m.WORD_SLOTS]; e.s["setup"]=None; e.s["onboarded"]=True
for i in range(4): print(e.course_lesson_done("Physics")[:90])
print(e.course_lesson("Physics")[0]["id"], e.s.get("keys",0))
print("\n".join(e.courses_text()[:4]))
