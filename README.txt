THE SYSTEM - Android app (for the HUAWEI Y7a, EMUI 10.1.1, Android 10)
======================================================================
What this is: your same System engine (all rules unchanged) with phone screens, a background service and phone notifications.
Typed commands are the main input. No Google services are used.

HOW TO GET THE APK (I could not build it in my workspace: the Android tools cannot be downloaded there)
1. Make a free account at github.com (on a computer or in your phone browser).
2. Make a new PRIVATE repository, for example "thesystem".
3. Upload ALL the files and folders of this project (keep the folder names; the hidden folder ".github" must go too).
   Easiest on a computer: unzip the project, open the repository, press "Add file" > "Upload files", drag everything in.
4. Open the "Actions" tab. Press "Build THE SYSTEM apk" > "Run workflow".
5. Wait 20 to 40 minutes (the first time is slow). If it turns green, open the run and download the file "TheSystem-apk" (a zip with the .apk inside).
   If it turns red, copy the red error lines and send them to me. Cloud builds often need one fix; I could not test this build here.
6. Put the .apk on your phone (Huawei Drive, USB cable, or download it in the phone browser).

HOW TO INSTALL ON THE HUAWEI
1. Open the .apk from the Files app.
2. The phone says it blocks unknown apps. Tap "Settings" in that message and turn on "Allow from this source" for the app you used to open the file (Files or your browser). Go back.
3. Tap Install. If the Huawei security scan warns, tap "Continue" or "Install anyway".
4. Open THE SYSTEM. Then do PHONE_SETUP.txt (battery settings). This is the most important part.

APK SIZE, ANDROID VERSION
- Expected size: about 25 to 40 MB (an estimate; NOT measured, because I could not build it).
- Minimum Android: 7.0. Built for 64-bit phones only (your Kirin 710A is 64-bit).

UPDATING WITHOUT LOSING DATA
1. Settings > "Export backup" first. Always.
2. Install the new .apk over the old app (do not uninstall). Your data stays in the app's private folder.
3. If the phone says "App not installed" (the signing key changed), you must uninstall first. Then install, and use Settings > "Import backup".
The workflow keeps the same signing key between builds (a cache), but GitHub can delete a cache after about 7 days of no builds. So the backup is your safety.

HOW TO LOAD YOUR PACK FILES (courses, skills)
- Two packs are already inside the app (14 Physics/Chemistry courses and 109 skills). They are copied on the first start and never overwrite your files.
- To add more: Settings > "Add a pack file", pick the .json file. The System reads it at once.

BACKUP
- Settings > "Export backup" makes a zip (state + packs). The API key is NOT in the zip.
- It is saved in Documents (if the phone allows) and always in: Files > Android > data > (the app) > files > backups. Copy it to Huawei Drive or a USB.
- To restore: "Import backup" and pick the zip. Your old progress is kept as state.json.before-import.

LESSON LINKS (new)
- The Combined Maths pack (packs/course_combined_maths_links.json) has 32 units from e-thaksalawa. Each lesson has a web address.
  Only a few units have their own notes PDF; the others open the course page, where you go to that unit. I wrote NO lesson notes.
- While a quest is active, press "Open lesson" (or type "open lesson" / "watch lesson"). The phone browser opens the lesson.
- Physics courses 1 to 11 open their e-thaksalawa unit page (course 498). Chemistry courses open the Chemistry course page (id 501); go to the unit there.
- The e-thaksalawa page may ask you to log in, or be slow. I could not open the course page from my workspace (NOT TESTED).

MP RULE CHANGE (your order, 6 Dec)
- A lesson (the Learn quest) now gives 0 MP. Watching or learning gives nothing.
- Clearing a gate gives 100 MP + 20 MP for each lesson of that course (the old lesson MP is added to the gate).
- You can unlock any course yourself: "unlock course physics 5", "unlock course pure maths 12", "unlock course chemistry 2".
  Then "go to lesson 3" jumps to lesson 3 of the course for today's subject. "open lesson" opens it. No MP for any of this.
- Finishing the last lesson of a course still opens its gate and gives the key. Only the gate pass gives MP.


UPDATE: YOUR OWN SYLLABUS AND AI LESSON DUNGEONS
- There is no Learn quest any more. You learn when you want. Practice and Recall stay and name your own lesson of the day.
- Add a lesson: add lesson physics: Newton's laws 2026-12-22 https://link   (date and link are optional)
- See them: my syllabus.  Remove one: remove lesson 3.
- Finish learning: say "lesson done". No MP for learning. The AI then makes a dungeon: 5 questions, 20 marks each, with a marking scheme.
- Say "start dungeon" to enter it (it also starts by itself after the AI has made it). Write your answer, then give your own marks.
- 90 or more clears it: +20 MP (YOUR DECISION: the number is LESSON_DUNGEON_MP in engine.py). No key is needed.
- Below 90: no MP, lost marks become mistakes, you may try again with the same questions. Third fail: learn the lesson again, new questions.
- "bad question" voids a question that is wrong. It does not count for or against you. "pause dungeon" leaves it for later.
- The AI can be wrong. It needs your AI key (Settings) and internet. If it is down, the lesson stays done and you say "start dungeon" later.
- NOT TESTED: the real AI answer on a phone. Tested on computer with a fake AI answer.


UPDATE 24 DEC: PHOTO CHECK, SMARTER REVIEWS, WEEKLY REPORT, LESSON ORDER WARNING
- Photo: solve on your whiteboard, take a photo, say "check photo" (or press the Photo button). Choose the picture (up to 3).
  Inside a lesson dungeon: the AI reads your working and SUGGESTS marks from the marking scheme. It never saves marks. You type your own marks.
  Outside a dungeon: the AI says which line of your working goes wrong first. No MP, nothing saved. The AI can be wrong or misread handwriting.
  Needs internet and your AI key. Photos must be under 7 MB. NOT TESTED on a phone: the photo picker and the real AI answer.
- Reviews: "review done" (normal, next step), "review forgot" (one step back, comes again tomorrow, no MP), "review easy" (skips one step).
  YOUR DECISION: this changes your 1-2-4-8-16-32 rule only when you say forgot or easy. Plain "review done" works as before.
- Weekly report: say "weekly report". It uses only your own records (quests, MP, mistakes, dungeon scores). Notes at the end follow fixed rules in the code.
- Order warning: if you finish a lesson, or unlock a course, while earlier ones are not done, the System warns you. It never blocks you.
