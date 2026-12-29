# CamJr - version 0.26.0

A Windows desktop app for the Cambridge Lower Secondary Stage 9 AI tutoring workflow
(Mathematics 0862, English 0861, Science 0893), built from the five design documents:
Grand Design, Master Plan v6.0, Implementation Spec v1.66, Repository DB Design v1 and
Student Learning DB Design v1.

**Stack:** Python 3.12 + PySide6 + SQLite (Spec decision v1.4). No AI API calls, no
API keys, no cloud. Everything stays on the computer.

## The learning loop

1. **Choose** - the app recommends the next objective (prerequisite gaps first, then due
   retention checks, weak areas, reassessment, and new curriculum). The student can pick
   something else; the choice and reason are recorded.
2. **Plan** - a short, adjustable ~45-minute plan per subject (skip, reorder, change minutes).
   English sessions get a text specification so the tutor writes original passages.
3. **Prompt** - a provider-specific prompt (ChatGPT, Claude or Gemini) with the objective,
   verified source references, repository questions, relevant evidence, tutoring rules and the
   report schema. Copy it, open the AI website, work there.
4. **Report** - paste the AI's end-of-session report (or use the guided form). The app checks
   structure, IDs, marks and the session reference. If something is wrong it writes a
   correction request to paste back into the same chat. After the retry limit, usable items are
   saved as provisional evidence and the report goes to the Report Issues queue.
5. **Summary** - what was practised, marks with a plain-language meaning, items under review,
   and the recommended next step.

**No report yet?** On the report step, *End session - upload report later* ends the session
without its report (nothing from it counts yet). It is then listed on Home under *Sessions
waiting for their report* and in Session history (filter *Report missing*). Use *Upload missing
report...* on the session, or *Upload a report and find its session...*, which reads the session
reference inside the report. A report is only ever attached to the session it names: a report for
another session is refused (and the app tells you which session it belongs to), and a session that
already has a report cannot take a second one. Late reports are dated to when the session happened.

## Run from source (any OS)

```
python -m venv .venv
.venv\Scripts\activate          (Windows)   |   source .venv/bin/activate   (macOS/Linux)
pip install -r requirements.txt
python run_app.py
```

To try it without real data: **Settings -> Switch real / demo data**. Demo data is invented,
lives in separate files and includes an "Insert sample report" button so the whole loop can be
tried without an AI chat.

## Build the Windows installer

**Option A - on a Windows PC:** install Python 3.12 (tick "Add to PATH") and
[Inno Setup](https://jrsoftware.org/isdl.php) (version 7 or 6), then double-click `build_windows.bat`.
It creates a virtual environment, runs all tests, builds the app with PyInstaller and produces
`dist\installer\CamJr-Setup-<version>.exe`. The end user does not need Python.

**Option B - GitHub Actions:** push this folder to a GitHub repository. The workflow in
`.github/workflows/build-windows.yml` runs the tests on Windows. On `main` a new version is published
as a GitHub Release (the installers are attached there); other branches upload the installers as a
build artifact kept for one day (Actions tab -> run -> *CamJr-Windows*). Screenshots are kept 3 days.

The installer is per-user (no administrator rights). Student data lives in
`%LOCALAPPDATA%\CamJr` (CamJr Studio: `%LOCALAPPDATA%\CamJrStudio`) and survives uninstalling or updating.
Before release R (0.16.9) the folders were called `Stage9Tutor` and `Stage9Studio`; the first start after the rename copies the
old folder to the new name, checks it and leaves the old one untouched (`app/core/rename_migration.py`).

## Upgrading an existing installation

Run the new `CamJr-Setup-<version>.exe` on the computer that already has the app. **Do not
uninstall first.** The installer recognises the existing installation (same app ID), shows
"Upgrade from version X to Y", replaces only the program files, and keeps the folder and
shortcuts. It asks to close the app if it is open.

Student data, repositories, sessions, backups and settings live in `%LOCALAPPDATA%\CamJr`,
which the installer never touches. On the first start after an upgrade the app:

1. checks both databases,
2. saves a verified backup (`backups\camjr-backup-...-pre-migration.zip`; backups made before release R are called `stage9-backup-...` and are still listed),
3. updates the database structure (0.2.0 adds three columns to the session table; nothing is removed),
4. shows a one-time "updated" message with the old and new version and what is new.

To confirm the version: Settings -> *About this version*, the status bar, or Windows Settings ->
Apps (shows "CamJr" with the version number). If anything went wrong, Settings -> *Restore from a backup* and
choose the pre-migration backup.

For future releases: keep the `AppId` in `packaging/installer.iss`, raise `APP_VERSION` in
`app/config.py`, `AppVersion` in the installer script and `packaging/version_info.txt`, and add any
database change as a new numbered migration in `app/db/schema.py` (never edit an old one).

**Requirements:** Windows 10 version 1809 or later, or Windows 11 (64-bit). The installer refuses older
versions with a message.

The installer is not code-signed, so Windows SmartScreen will show "Windows protected your PC"
the first time; choose *More info -> Run anyway*. Signing needs a code-signing certificate.

## First real use

1. **Load the curriculum** (Review -> Curriculum). The app never invents objective codes, so it
   ships without the official wording. Click *Extraction prompt*, paste it into an AI chat with
   the official framework PDF, then paste the returned JSON with *Paste curriculum JSON* (or load
   a CSV). Repeat for each subject.
2. **Import resources** (Review -> Repository): past papers, mark schemes, worksheets
   (PDF/DOCX/PPTX/XLSX/TXT). Use *Extraction prompt* + *Paste AI proposals* to turn them into
   questions and objective mappings, then verify them in **Verification**.
3. Set the display name, text size and AI tutor per subject in **Settings**, and choose an
   external backup folder.

## Where things are

| Section | Screens |
|---|---|
| Learn | Home, Objectives (with detail: evidence, Bloom's levels, prerequisites, resources, difficulties, notes, teacher decisions), Session |
| Progress | Progress report (PDF/CSV), Session history, Parent / teacher overview |
| Review | Evidence review, Report issues, Verification queue, Repository (import, archive, deactivate, reactivate, delete permanently), Curriculum, Improvement log |
| Settings | Display/accessibility, AI tutors, data folder, demo mode, backups/restore, exports, rules, wellbeing, diagnostics, delete data |

## Key rules implemented

- **Mastery (product rule, mastery-rule/1):** objective % = accepted marks / accepted marks
  available. A qualifying assessment uses accepted, independent (unhinted), authoritative,
  certain items. <60% needs review, 60-79% practising, >=80% provisional. **Confirmed** needs
  a second qualifying assessment >=80% on a later calendar day, with no shared questions and at
  least one unfamiliar-context item. Retention checks follow at 7, 14, 30, 60, 90 days; a failed
  check keeps the historical confirmation and flags decline.
- **Authoritative items** need a verified question, a verified mapping to the objective, and a
  verified mark scheme or answer. AI-generated questions count towards mastery only after a
  reviewer approves them in Evidence review.
- **Bloom's levels** come from verified mappings only; no evidence shows "Not assessed", never 0%.
- **Working and units:** there is no rule that zeroes a right answer for missing working or a unit
  slip (89C and 97C were removed on 27 Dec 2026).
- **Subject evidence models** are separate tables (math_evidence, english_evidence,
  science_evidence) with subject-specific fields (Decision 41).
- **Provider workflows** are separate and incompatible (181A): each has its own prompt format and
  report wrapper; a Claude report is rejected in a ChatGPT session.
- **Integrity:** every acceptance is one transaction; corrections create new versions; the exact
  prompt and every pasted report are kept; duplicate pastes are not counted twice.
- **Backups:** daily automatic (keeps 14) plus manual; verified by checksum and SQLite integrity
  check; restore takes a safety backup first. Backups are unencrypted (Decision 23A).
- **Startup:** integrity check on both databases; problems are reported, a copy is preserved and
  a restore offered - nothing is repaired destructively.

## How conflicting decisions were interpreted

The spec records some later decisions that override earlier safeguards. They were implemented
as written, with these interpretations:

| Decision | Implemented as |
|---|---|
| 167A duplicate evidence counts | No cross-session de-duplication in scores. Mastery **confirmation** still requires different questions, because that is the definition of the mastery rule (v1.3). Change `scoring.evaluate` if you want 167A to apply there too. |
| 168A delete session immediately | *Session history -> Delete session* deletes at once, with no prompt, and recalculates. A daily backup exists. "Delete all student data" in Settings still confirms (Decision 24B). |
| 166A / 169A recalc silently, as if the corrected mapping always applied | Scores are always computed live from current mappings and evidence, so corrections flow through without an explanation banner. Raw evidence and version history are still kept. |
| 173A hard-coded edition | The edition is fixed in `app/config.py`; objective wording is loaded from the official framework because codes must never be invented. |
| 196A vs 199B release | The build script and CI run the tests first; a failing test stops the installer build. |
| Wellbeing (Master Plan s8) | Rest day, 21:00 curfew, 15-minute break and 12/week ceiling are shown as warnings before a session (can be turned off in Settings); the prompt tells the tutor to stop and point to a trusted adult on distress. |

## Not included in this version

Automatic update checks (there is no update server; migrations and pre-migration backups are
in place for when one exists), image/OCR capture of handwritten work, mock-paper timing, and
multi-student profiles. These are out of the MVP scope in the spec or need decisions first.

## Tests

```
pip install -r requirements-dev.txt
python -m pytest -q                                   # 42 tests (43 with the real-upgrade check below)
QT_QPA_PLATFORM=offscreen python tests/ui_smoke.py shots   # opens every screen, runs sessions end to end
```

Acceptance tests for 0.2.0 are in `tests/test_v020.py` (repository delete, archive/deactivate,
ending a session without its report, reopening, uploading it later, correct association, and
upgrade). To also run the upgrade against the real 0.1.0 code, point `CAMJR_BASELINE` at an
unzipped 0.1.0 source folder:
`CAMJR_BASELINE=/path/to/0.1.0 python -m pytest tests/test_v020.py`.

## Version history

- **0.70.0** - Marks decision: lessons keep no marks or scores; answers are complete / part there / not yet. Levels count complete answers without help. Practice papers alone give marks, with a warning. Learner app only.
- **0.73.0** - Every AI call gets the General text and then its own task's page; lessons, Power Up lessons and reports are separate. Studio has a sub-menu under Prompt Engineering. Server, learner app and Studio.
- **0.72.2** - A question whose picture was missing is told so, and its last try is asked for without a diagram. Learner app and website.
- **0.72.1** - English reading questions are spread over the paragraphs in order, and a repeat of an earlier question is written again. Learner app and website.
- **0.72.0** - One complete system text per AI task (app/core/tasks.py): nothing is shared between tasks. Studio shows a tab for each. Server, learner app and Studio.
- **0.71.10** - Practice papers: the server tells the AI that no learner reads a paper request, so the coaching rule does not apply and the checker answers instead of hinting. Server change.
- **0.71.9** - Practice papers: the third English try stands again; an unreadable reply is recorded with how it ended. Learner app only.
- **0.71.8** - Practice papers: the checker's objection goes back to the writer; English questions are checked on every try, and after three failures a plain find-it question of the same marks is written instead. Learner app only.
- **0.71.7** - Practice papers: the server gives a paper request at least 4000 reply tokens (replies were cut off at Lite); an English mark scheme is fitted to the marks; a failing question no longer stops the others. Server and learner app.
- **0.71.6** - Practice papers: in English the last try at a question stands, so a paper cannot stall on its checker; the reason a question was thrown out is kept with the paper. Learner app only.
- **0.71.5** - Practice papers: a diagram with a repeated attribute is repaired, and one that cannot be read is written again instead of showing broken. Learner app only.
- **0.71.4** - Practice papers: diagrams with arrow heads are no longer dropped; a question that points at a missing picture is written again. Learner app only.
- **0.71.3** - Practice papers: graph or grid diagrams without numbers are written again; writer and checker starting text asks for clear labels and one reading. Learner app only.
- **0.71.2** - Website: practice papers are saved at each step and Hand in is answered at once. Learner app only.
- **0.71.1** - Practice papers: unwritten questions are out of score and total; working alone counts as the answer. Learner app only.
- **0.71.0** - All lesson and practice paper instructions are written in Studio; the server only fills and joins them. Needs a server deploy, then both publishes.
- **0.69.0** - No zero for missing working or a unit slip (zeroed answers are counted again). No marks in the past-lesson window. Practice papers say marks can be wrong. Learner app only.
- **0.68.0** - Lessons: "I'm stuck" replaces "I don't know this"; no added "Look at the question" line and no repeated spoken words on the page. For parents uses the child's name and shows credit kept aside. Learner app only.
- **0.67.0** - Studio: Publish topic list also sends the student content pack to the website (camjr.edtonic.com runs the real app screens in the browser). Learner app unchanged. Studio release.
- **0.66.1** - Progress is counted by itself only at 15 new answers over all lessons (Start again and finished Power Up lessons no longer count earlier); Update now unchanged. The tutor's words in a lesson use the interface sans instead of Instrument Serif. Learner app only.
- **0.66.0** - The startup video is the new voiced tour of the real screens (student and parent versions, both in Help, WebM). Top up with UPI is a web page in the app instead of a Qt window. Studio: "Choose a game for each villain" passes the library and AI in and reports `failed`.
- **0.65.2** - Top up with UPI has a new look: amount screen with the balance after, a live countdown, a calm "not received yet" note, a receipt and an expired screen.
- **0.65.1** - Top up with UPI shows a real UPI QR code (Razorpay QR Codes, falls back to the payment link); the QR code no longer overlaps the text.
- **0.65.0** - For parents is credits and account: recharge amounts, tutor level with a parent switch to hide it, what each top-up bought, links to every charge and Session history.
- **0.64.3** - Home: the school-test calendar is removed. Carry on lists an unfinished Power Up session.
- **0.64.2** - Calendar: a test date can cover several subjects, each with its own units (tick as many as you like). Up to six tests.
- **0.64.1** - Practice papers: making a paper only makes a new one; a paper in progress is continued under Your papers. Home no longer repeats the progress update line; the calendar scrolls so Save stays in reach.
- **0.64.0** - Home: a calendar for school tests (subject, units, reminder) and one Today's pick with Swap. Generate QP is now Practice papers, with making a paper apart from your papers. Learner app only; no server deploy.
- **0.63.1** - The end of a lesson and the past-lesson list no longer show marks (Power Up never did).
- **0.63.0** - New look, colours and type only: two-tone sepia (dark brown side menu, paper pages), serif screen titles, line icons in the side menu, a flat dot on Power Up, a clear answer box in lessons. No wording, items or behaviour changed.
- **0.62.1** - My progress now matches the approved mock (look only; same data). Learner app only; no server deploy.
- **0.62.0** - My progress rebuilt: four cards (How far I have got, Topics to revise, Where I lose marks, My activity), All subjects or one subject, each opens in place, plain words and no marks. One go-to button at the end. Update line kept. Mark Hunter now counts rounds played and won (from this version). `app/core/progress_view.py`, `web_pages.progress_view_data`. Learner app only; no server deploy.
- **0.61.0** - Mark Hunter in Power Up: the learner marks other students' answers against a real mark scheme. Studio makes the answers (Mark Hunter page) and publishes them. Needs "Deploy credits server" once.
- **0.60.0** - Curriculum map opens one level at a time, down to a mind map of each topic, with View infographic for topics that have a quick reference sheet. Studio makes the mind maps from the lesson notes (Lesson visuals) and publishes them with the lesson visuals. No server deploy.
- **0.59.0** - Generate QP: finished papers are kept and can be reopened, their scores show under For parents, and Science papers have graph-plotting and diagram-labelling questions made and marked by code. Learner app only.
- **0.58.0** - Generate QP, the rest of it: English papers (an original reading text, questions on it and a writing task), Maths drawing questions made and marked by code, lost marks can go into Power Up, and the credits for a paper are kept aside before it starts. Run “Deploy credits server” once.
- **0.57.0** - Generate QP. Studio gets a Blueprints page: one press reads the question papers and mark schemes of a paper and works out its shape (marks for each strand at each thinking level), tests it against held-back papers and sends it to students. The learner app gets a Generate QP screen: a new 50-mark paper written live to that shape, each question checked before it is shown, timed (the clock pauses while she types), marked by the AI with a one-time re-mark. Run “Deploy credits server” once.
- **0.56.0** - Villain battles rebuilt as three levels against the same mistake: cut the wires on the bomb (two right answers out of six), drop the bridge (hit every false claim and no true one, one shot), unlock the drawbridge (type the correction, no options). The AI writes all three in one call, with a fresh set for each life, around the villain's own trap and examiner note. Replaces the seven earlier games. No server or Studio change.
- **0.55.0** - Seventh villain game, "Across the river", for science villains whose mistake is about what a thing will do (floats, conducts, is magnetic, reacts). The AI chooses it at battle time, so villains already published get it with nothing to do in Studio. Five right before three wrong; a missed question is explained and not asked again. No server change.
- **0.54.0** - Villain games in 3D. A three.js world (app/web/villains3d.js, source in app/web-src/villains3d) plays behind the six existing games; a computer without WebGL gets the old look. The villain is cut out of his picture and given depth on the learner's computer (app/core/villain3d.py; two models, about 280 MB, downloaded once). Harder to win by guessing: 10 bomb statements, 3 lantern rounds, the gate no longer says how many are wrong, a wrong cage step restarts the trap. No server change.
- **0.53.1** - Fixed: after an in-app update the old process could stay alive with no window, blocking the installer and the reopen. The app ends itself once data is closed, and a silent installer ends a stuck copy after 10 seconds. No server change.
- **0.53.0** - Villains release 2: Collections (subject decks, Captured/Uncaptured, unit rows), unlimited rematches at half XP, Hunter rank badge, lit dot on Power Up, diagrams in games and a draw-the-picture step with drag-on parts. Studio picks each villain's syllabus unit with its game. No server change.
- **0.52.0** - Villains in Power Up: up to 10 a day, one game per villain (six games, written live by the AI), Studio game choice and Publish to students. Needs the credits server deployed.
- **0.51.4** - Studio: villain pictures in batches of 25. One prompt for five 5x3 character sheets; each pasted sheet is cut into 15 pictures and put on its villains. Studio installer published.
- **0.51.3** - Studio: each villain has Taunting, Hurt and Defeated picture slots with Paste picture, Choose file and Remove. Studio installer published.
- **0.51.2** - Studio: villains and cards are auto-approved (Unapprove to drop one), three copyable art prompts per card, model picker on the Villain Cards screen. Studio installer published.
- **0.51.1** - Studio: Find traps sends the mistakes in batches of 80 and halves a batch whose answer is cut off. Studio installer published.
- **0.51.0** - Studio: Villain Cards. Traps are grouped from the examiner report mistakes and counted by exam series; the owner keeps, rejects or merges them and approves the drafted cards. New server task `villain` (run "Deploy credits server"). Nothing reaches learners yet. Studio installer published.
- **0.50.0** - Updates and the tutor voice download now come from the public installers-only repository `edtonic-app/camjr-releases`, so the code repository can be made private. Releases are published to both repositories; the build machine can be switched with the repository variable `BUILD_RUNNER`. Studio installer published.
- **0.49.1** - Studio: an examiner report whose headings break across lines gave Mathematics only; all three subjects are now found, and a listed section that cannot be found stops the upload. Studio installer published.
- **0.49.0** - Studio: new Examiner Reports screen for Cambridge end of series reports; their points go into lesson notes and exam style. Run "Deploy credits server". Studio installer published.
- **0.48.1** - Studio: Lesson visuals no longer freezes on a large library; GPT Image added and made the default for quick reference sheets. Run "Deploy credits server". Studio installer published.
- **0.48.0** - Studio: new look with a side menu; new Overview and Gaps screens (counted from the library); Question Papers, Textbooks and Workbooks as cards; March and May sessions. No server deploy of its own. Studio installer published.
- **0.47.0** - Studio: optional AI-made quick reference sheets on Lesson visuals, checked by a second AI; upload and paste stay and now show on every topic. Run "Deploy credits server". Studio installer published.
- **0.46.1** - Long tutor answers show from the first line; the My credits box opens usage and recharge; Edtonic has a bold "Ed". Studio installer published.
- **0.46.0** - One way only: every Studio part has its own Publish (topic list, tutor instructions, voice, lesson notes, lesson visuals); old prompts, persona and charter removed. Run "Deploy credits server", then publish all five. Studio installer published.
- **0.45.0** - Each Studio menu publishes its own part (tutor instructions, voice, lesson notes) and the server only stitches them; the learner's record is fixed at the start of a lesson. Run "Deploy credits server". Studio installer published.
- **0.44.6** - Lean lesson is the default at the next Publish; gentler opening, no giving away the answer, raised powers. Run "Deploy credits server". Studio installer published.
- **0.44.5** - Lean lesson always speaks and answers a wrong claim aloud; speech written without tags is read out; Compare runs on the learners' own models and shows all the AI wrote. Run "Deploy credits server". Studio installer published.
- **0.44.4** - Lean lesson (goal-led, no activity plan, about 40 words a turn), switched on in Studio and applied at Publish; Compare in Studio; session plan card removed. Run "Deploy credits server". Studio installer published.
- **0.44.2** - Studio Updates tab: a run report for every file and objective, plain state names, run messages at the top, a run stops when the OpenRouter key is empty. No server deploy. Studio installer published.
- **0.43.0** - Studio writes lesson notes for each objective (Updates tab; nothing uses AI until Run, nothing reaches learners until Publish), trees with select all, model choice, automatic maths test, paper inserts. "Something is wrong" in lessons. Power Up shows the earlier text again. **Needs a server deploy** (Actions > Deploy credits server).
- **0.42.0** - Power Up replaces the practice screen: mistakes by kind, stages from Spotted to Cracked (two right answers on your own on different days), a record for each. Study (was Curriculum map). No lesson timings; lessons aim for Analyse. My progress has no lesson links. **Needs a server deploy** (Actions > Deploy credits server). Learner app only (no Studio installer).
- **0.41.0** - Quick reference (and the other helps) can be docked, floated, moved, resized and filled out; on by default for settings saved before it existed. Home and menu trimmed. New tutor and light/dark switches. No server deploy. Learner app only (no Studio installer).
- **0.40.0** - New Home, shorter menu, My progress by unit, Curriculum list with the dot map behind Map, For parents week summary, teacher wording removed. Levels (Recall, Explain, Use, Work it out, Make my own) are calculated in the app from marked answers (app/core/preparation.py; numbers in Studio > Premium settings). One Update now for all lessons; automatic update counts answers across lessons. **Server deploy needed.** Studio installer published too.
- **0.39.0** - One Exit (no confirm box or saving screen; the lesson stays open). Update my progress: a checked report on new answers only, the lesson continuing in a new session with the same chat; suggested at 5 new answers, automatic at 15 (Studio > Premium settings). My preparation map replaces Passed once / Mastered. Exam tips. **Server deploy needed.** Studio installer published too.
- **0.38.0** - Screens: new lesson screen (narrow tool rail with More tools, paper buttons on the page, Hint and "I don't know this", answers marked right or not yet, question in focus, last words shown on resume), new welcome window with auto-link after payment, student and parent videos, Help, new menu order with one-press tutor level and theme, "Getting your topics". Welcome offer (pay ₹1, get ₹50; once per parent, UPI ID and computer) built and **off**. **Server deploy needed** (hint and dunno instructions, right/wrong, offer, new table `welcome_offers`). Before switching the offer on: check that Razorpay shows the UPI ID of a live payment, add the offer to the privacy policy and Terms, and add the `refund.processed` webhook event. Studio installer published too.
- **0.37.0** - New brand: CamJr logo and app icon (teal rounded square, white C, yellow dot) on the splash, sidebar, window, installer and shortcuts; brand colours as CSS variables; brand manual and logo files in `docs/brand` (`tools/brand_assets.py` regenerates them). Studio installer published too (shared icon). No server change.
- **0.36.0** - Overview, Practice studio and Session history redesigned (nothing removed: route, topic tray and time road are second views); plain progress words; a session opens in the list with what went well, mistakes to watch and the lesson chat, which is now kept on the learner's computer after the report is saved. Learner app only; no server change.
- **0.35.0** - Quick reference (one-page infographic per objective) in the lesson help tools, switchable in Settings; Studio Lesson visuals tab (pictures, infographic, plain words, filters); session plan total time with independent parts and Close and report done by the software; High contrast and Classic layout removed. Learners need this version; no server change.
- **0.34.5** - CamJr Studio: the plain words beside the topic picture have their own brief covering the whole objective (not one picture). Studio only, no server change.
- **0.34.4** - CamJr Studio: a better picture brief (understand first, separate from neighbouring objectives, show cause and effect, keep everything constant but one thing, ask when unclear, check against the objective), and the plain-words text beside the topic picture is back (written per objective in the Pictures tab, published with the pictures). Learners need this version to see the words; no server change.
- **0.34.3** - CamJr Studio: question paper and mark scheme stay together. Better auto-pairing, pick-the-pair dropdowns in the upload window, a later upload joins its paper, and a Join button merges two records that are one paper. Removing a file now really deletes its PDF from the shared folder. Pictures are now for each learning objective (subject tabs, chapters, objectives, a copy-ready brief for an image AI, many pictures each). Studio only, no server change.
- **0.34.2** - CamJr Studio: the Tutor Persona tab keeps only voice and guardrails, prefilled with the agreed text; name, background, personality scores and appearance removed. Studio only, no server change.
- **0.34.1** - CamJr Studio: a file that cannot be shared (name, size) no longer holds up the rest; double dots in names are accepted (needs "Deploy credits server").
- **0.34.0** - CamJr Studio, invite only: the owner connects their Google Drive once; invited people just sign in with Google. The server passes files to and from that Drive and keeps no copies. Needs "Deploy credits server".
- **0.33.1** - CamJr Studio: "Edit details" on an uploaded file; the update window opens in Studio (its button was on the hidden status bar).
- **0.33.0** - CamJr Studio overhaul: new screens (`app/web/studio2.*`, `app/studio/`) for question papers with mark schemes, textbook and workbook chapters, AI reading with side-by-side review, syllabus matching, prompts, tutor persona, review dashboard, chapter pictures, AI cost and Excel accounts. Work is kept as small change files in the shared Drive folder. Server: `server/src/studio.js` (people and roles, AI through the server with a monthly cap and a cost log), approved prompt parts joined at lesson time, chapter pictures (`/v1/pictures`), no book titles or page numbers in published lessons. Needs "Deploy credits server". The old command center is under Settings.
- **0.23.0** - One lesson prompt per objective: page mapping (`app/core/pagemap.py`), examiner report linking (`app/core/reportmap.py`), Studio generation and approval (`app/core/lessonprompt.py`; approved files in the master folder, `lesson-prompts/`). The server teaches an approved objective from shared rules + that prompt + the student record (`server/src/brief.js`; needs "Deploy credits server"). No database change.
- **0.24.0** - In-app lessons end on their own screen (`app/premium/ending.py`, `app/web/lesson.*`): saving, summary or results pending; a report that stays invalid after the retry limit is filed as provisional (Report Issues) instead of opening the copy-and-paste step. The learner app uses its own cards and notices instead of Windows message boxes. No database or server change.
- **0.25.0** - Session reports get their own reply limit on the server (12000 tokens) and a cut-off report is not retried. Reports carry `summary.student_well` / `student_next`, the only tutor text on the end screen. Needs "Deploy credits server". No database change.
- **0.26.0** - Learner app: Review is behind a support view (`app/support.py`); Settings trimmed to updates, consent, planner, data and logs, with Privacy and About-the-AI-tutor footnotes; credit usage by session and date range. `/v1/me` returns 500 history lines and each level's models. Needs "Deploy credits server". No database change.
- **0.21.0** - The tutor's voice is made on the learner's computer (`app/speech`: Kokoro-82M through onnxruntime, British dictionaries). The voice pack (`tools/voice_pack.py`, release `voice-1`) is a one-time download into the data folder. The online voice (`/v1/speak`, Studio *Tutor voice*) is removed; needs "Deploy credits server".
- **0.20.1** - The voice streams (`/v1/speak` with `stream`, raw 16-bit sound played by `QAudioSink`); timing noted on each voice line. Deploy the server.
- **0.20.0** - Natural tutor voice: server `/v1/speak` (charged by the character, off until the owner switches it on), `app/ui/voice.py` plays it, Studio "Tutor voice...". Consent notice 2026-12-b. Deploy the server.
- **0.19.5** - No group tabs over a lesson; lead-in talk moved from the notebook to the voice (`notebook._tidy`, `NOTEBOOK_STYLE`; deploy the server).
- **0.19.4** - Lesson screen rebuilt: spoken line + notebook (`app/premium/notebook.py`, `app/web/lesson.*`), Windows voice (`app/ui/voice.py`, build check `CAMJR_SELFTEST_VOICE`). The app sends `screen: notebook1` and the server then uses `NOTEBOOK_STYLE` (deploy the server).
- **0.19.3** - Lesson screen: web chat view (`app/ui/lesson_view.py`, `app/web/lesson.*`), topic names instead of codes for learners, tutor style added by the credits server (`LESSON_STYLE`; deploy the server). Studio installers are published only when `STUDIO_RELEASE` is true (`app/config.py`).
- **0.19.2** - Start resumes the paused session on the same objective and kind (`sessions.open_session_for`); Dashboard reads the ledger level as `level/SUBJECT`.
- **0.19.1** - Dashboard: paused sessions in a small card (latest three) instead of full-width banners; compact sidebar below 820 px height.
- **0.19.0** - Learner redesign step 1: Dashboard (replaces Today) and sidebar with tutor level and credits, ported from the learner prototype with real data only (`app/ui/web_api.py` `_dashboard`, `app/web`). Credits are read from `/v1/me` on a background thread (`Bridge.api_wallet`); the level is the `tutor_level` setting, shared with the lesson page. No server or database change.
- **0.18.0** - Lessons inside CamJr (item 0b), paid only, with a **server-built brief**. The learner's app has no copy-paste step any more (`app/premium/lesson.py`, `app/ui/lesson_ui.py`; `lesson_mode()` = learner edition, or `CAMJR_LESSONS=1` from source): the lesson is a chat with the tutor, paid with credits, and when it ends the tutor writes the session report, which the app's own checker accepts or sends back for correction (up to the retry limit, then the provisional route). The app sends the credits server only *which lesson* (subject, objective codes, session type, plan with skipped activities), the student's own records for the objective and its direct prerequisites (`snapshot`) and the chat; the server (`POST /v1/lesson`, `server/src/brief.js`) builds the Engine v2 brief and prepends the safety prompt. The brief comes out identical to the old copy-paste prompt (a test compares them). The chat is kept in `session_drafts` on the learner's computer only. `needs_sign_in` / `consent_needed` open the sign-in gate and the message is sent again. **Drive stays master**: CamJr Studio > Settings > Premium tutor > *Lessons on the server...* has *Create the charter* (writes `charter.json` once into the Drive master folder from the wording built into the app; the owner edits it; never overwritten), *Publish to server* (charter + per-objective lesson content from `app/core/lesson_export.py`: wording, strand, verified prerequisites, up to 8 example questions with every mark-scheme row and figure descriptions, up to 6 book pages, other excerpts; staged under a new version and switched live only when everything arrived) and *Preview a lesson brief*. Text goes to a second D1 database `camjr-lessons` (binding `LESSONS`, `server/lessons_schema.sql`, created by *Deploy credits server*); an R2 picture store is prepared (`PUT /v1/admin/lessons/image`, binding `IMAGES`, **not switched on**; nothing sends pictures to the tutor yet - item 3). Never uploaded: original files, page texts, chunks, fingerprints, rules, decisions, notes, student records. Also: `sessions.save_draft` merges state keys; `sessions.open_errors_for`; wording constants hoisted in `app/core/prompts.py`. **Not done on purpose:** the rules text is still in `app/core/prompts.py` (the charter is made from it); delete it from the repository in a later release once `charter.json` exists and is published. It stays in git history.

- **0.17.0** - Accounts (item G, DPDP). A computer no longer makes its own account. A parent or guardian signs in with **Google** (`app/ui/account_ui.py`; the sign-in runs on the credits server, so the Google secret never reaches the app), adds the child (first name + birth year), agrees to the versioned consent notice and pays a small UPI amount (default ₹10, a setting; it becomes the child's credit), then links the computer (up to 3 per child; removable by the parent or in Studio). The app is locked until a computer is linked (`ensure_linked`, learner edition only; works offline once linked; `CAMJR_NO_ACCOUNT_GATE=1` / `CAMJR_REQUIRE_ACCOUNT=1` for tests). Chat and top-ups are refused without active consent. Taking consent back deletes the child's profile and computer links; payment and credit records and the consent record stay. Old device accounts are offered to the parent once and their credit moves to the child. Server: new tables `parents students consents links signins claims`; endpoints `/v1/auth/*`, `/v1/parent/*`, `/v1/consent-notice`; secrets `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`. Studio: Learners dialog shows child, parent email, consent, computers, with Remove computers / Switch consent on. The parent's sign-in token lasts an hour and is held in memory only.
- **0.16.9** - Release R: rename to Edtonic (company) / CamJr (learner app) / CamJr Studio. Names in `edition.NAMES`, installers (`CamJr-Setup-x.exe`, `CamJrStudio-Setup-x.exe`; the same files are also attached as `Stage9Tutor-Setup-x.exe` / `Stage9Studio-Setup-x.exe` so installed 0.16.x apps, which only look for those names, can still update), executables, Start menu, reports, prompts, env vars (`CAMJR_*`; `STAGE9_DATA_DIR` still accepted). **Unchanged on purpose:** the installer AppIds, the device-ID hash prefix (`stage9-device-v1`), the content-pack and connection-file formats (`stage9-content-vNNNN`, `.s9p`, `.s9connect`), the report marker `S9_REPORT_JSON`, the curriculum `edition_key`, and the Cloudflare Worker / D1 name `stage9-credits`. `app/core/rename_migration.py`: data folder copied to the new name on first start (temporary sibling folder, SQLite integrity + row-count check, size check, atomic rename; old folder never changed; a chosen custom folder only gets its pointer file carried over; on failure the old folder is used and the copy retried next start). `premium.DEFAULT_SERVER` = `https://api.edtonic.com`; `canonical_server()` treats the old `stage9-credits.<account>.workers.dev` address as the same server so saved learner logins survive. Backups are written as `camjr-backup-*`, `stage9-backup-*` still read. Drive folder default name `CamJr Library` (found by saved id, then by either name).
- **0.16.8** - Studio Settings content-only (`SettingsPage.lean` = Studio edition); Premium card on top with summary; `AccountsDialog` (find, pause via `/v1/admin/block`, `HistoryDialog` via `/v1/admin/ledger`); `MoneyDialog` (`/v1/admin/openrouter` reads OpenRouter `/key` and, with optional `OPENROUTER_MGMT_KEY`, `/credits`; `/v1/admin/report`; `/v1/admin/topups`). Learner top-ups: server `/v1/topup`, `/v1/topup/<id>`, `/v1/razorpay/webhook` (Razorpay payment links, tables `topups`, `blocked`; credit added once in one transaction), settings `topup_*`; CamJr `TopupDialog` (segno QR, polls every 5 s). Optional secrets RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET, RAZORPAY_WEBHOOK_SECRET, OPENROUTER_MGMT_KEY.
- **0.16.7** - Premium levels renamed Lite / Standard / Premium with one OpenRouter model per subject per level (server `levels[].models{MATH,ENG,SCI}`, `thinking` -> `reasoning.effort`, chat needs `subject`, old settings carried over by `normalizeLevels`); settle charges the real cost up to hold + balance; default margin 2.5. App: `PremiumClient.send(level, subject, ...)`, `Level.subjects`, `premium.DEFAULT_SERVER`, packs carry `premium_server` (`content.adopt_premium_server`); Studio `LevelsDialog` subject x level grid + `SUGGESTED_MODELS`; CamJr *Settings > Premium tutor* (`premium_learner_ui`). Tests `server/test/server.test.mjs`, `tests/test_premium.py`.
- **0.16.6** - Engine v2 lesson brief (`prompt-templates/2`): repository = context, tutor writes every question new (`_rules`, `REMINDER`), teaching methods + adaptive Bloom ladder (`TEACHING_METHODS`, `BLOOM_LADDER`), textbook/workbook scope + stretch last (`_scope_lines`, `sessions.BOOK_TYPES`), strand position and last session in layer 6, `repository.bundle_mark_schemes` (all rows) + `item_assets_for`; reports gain `modelled_on` / `tutor_mark_scheme` / `stretch`, `reports.copied_from` + repository-origin flag for template-2 sessions, `sessions.generated_counts`. Tests `tests/test_engine_v2.py`.
- **0.16.5** - Viewer finds the page in the file when `page_ref` is the book's printed number: `studio_api.find_pages` (item text match on page_texts/passages, then printed page numbers / offset, then the raw number).
- **0.16.4** - `list_sources` counts pages read by text recognition (`_add_read_pages`); `workflow.all_steps` counts older paste runs (`paste`, `paste:pA-B`) as AI done; Repository cards built in batches (`_card_batch`); no refresh of the hidden Overview behind the Cockpit; slow bridge actions logged; `duplicates.similar_pairs` (shared-hash filter, same results) + Studio pair cache; pipeline counts in SQL; Curriculum viewer (`studio_api.link_view` / `page_image`, bridge `studio_link` / `studio_page`). Tests `tests/test_v0164.py`.
- **0.16.3** - Studio command center: `app/web/studio.html/.css/.js` (Cockpit, Triage, Vault, Curriculum, pipeline strip, A/R/C/S keys), data from `app/ui/studio_api.py`, bridge actions `studio_*` in `webshell.py`; classic pages open below the header via `_WebCentral(top=STUDIO_HEADER)`. Smoke test `tests/studio_smoke.py`.
- **0.16.2** - Fix: Overview rebuilt its filter combo inside a layout that `clear_layout` empties, then reused the deleted combo ("Internal C++ object already deleted"); the filter is now created with each drawing and its choice kept in `filter_key`. Test forces deferred deletes.
- **0.16.1** - Studio start screen: `app/core/coverage.py` (SubjectTile / PointCard from item_mappings + sources: kinds textbook / workbook (+worksheet) / paper / other, mark scheme via `bundle_mark_scheme`, states ready / thin / empty, links to check) and `app/ui/overview_ui.py` (Library > Overview: subject tiles → syllabus-point cards by strand with filter → PointDialog). GROUPS: Verification + All items moved from Review to Library; `LEARNER_GROUPS` hidden and redirected to Overview in the studio edition (Qt navs + web NAV `studioApp`). classify DOC_TYPES workbook → source_type `workbook`. Server DEFAULTS `starter_paise` 0.
- **0.16.0** - New product names: CamJr (learner's app, edition student) and CamJr Studio (edition studio) in `edition.NAMES`, window titles, splash/sidebar mark (C), CJ icon, installer AppName/publisher and version info, credits-server tutor prompt and X-Title. Hidden IDs unchanged: AppIds, data folders (CamJr/CamJrStudio), exe and installer file names (the updater matches `<AppId>-Setup-x.exe`), repo name, Drive folder. Installer: `UsePreviousGroup=no` + [InstallDelete] removes the old "Stage 9 Tutor"/"Stage 9 Studio" Start menu folder and desktop shortcut.
- **0.15.5** - `linked_mark_scheme` (item_links) as fallback in `bundle_mark_scheme` → sessions get the separate document's mark scheme. Automatic acceptance: the classify prompt asks for confidence per entry and link; `classify.apply(auto=True)` → `repository.auto_accept` (high/medium → verified, verification_events route "auto", reviewer "auto"; low stays). Setting `auto_accept` (Verification page switch); `pending_confident` + "Accept them now" for older items. `search_items` (ID, words, question number like 7a/7(b), document; statuses incl. needs_you / auto), `item_history`, `bring_back`; app/ui/items_ui.py = Review > All items (Studio only).
- **0.15.4** - app/core/folder_import.py: scan (recursive, PDFs, SHA-256, background) → plan (restore / skip / import / twin; cards still missing) → restore (copies back to stored_path or a new path, never overwrites, change_log restore_original) → import_list (guess_meta from the relative path incl. folder names). app/ui/folder_import_ui.py; Repository "Import a folder..." button, More actions "Find missing files...", also in the AI window (when the pages file is missing) and in Empty cards. (User: "any imported card I look for AI the file is missing"; "PDFs from this Drive folder and subfolders must be imported".)
- **0.15.3** - `attachments.locate_original` (this computer → shared folder → identical copies), used by Duplicates Open and the AI step; `batch.part_pdf_why` returns the pages file or the reason (not kept / not a PDF / not found / unreadable / no such pages); the AI window shows the reason; the older queue uses the same fallbacks. `classify.source_text`: pages without text use OCR text from page_texts (marked "read from a scan"). app/core/cleanup.py + app/ui/cleanup_ui.py: Empty cards (unprocessed, no import text) as no_file / scan / read; remove via delete_source with one backup; Read scans now starts the Knowledge runner.
- **0.15.2** - `attachments.write_pdf`: writes via a .tmp file and falls back to name-2.pdf, name-3.pdf ... when the target is locked (Windows: open in a PDF viewer → Errno 13). Used by batch.part_pdf (AI step pages file) and attachments.build_pack (session pages file). Duplicates tab: Open/Rename lambdas took the button's checked state (False) as the document → `lambda *_, d=doc`; `duplicates.original` falls back to the shared folder and to identical copies. Test guard: no button lambda with defaults unless it starts with `_=False` or `*_` (menu actions are not affected - verified).
- **0.15.1** - classify.plan accepts field-name and type aliases (FIELD_ALIASES / TYPE_ALIASES: type/text/question_number/marks/page/for/objective/bloom ...); a question number is never taken as wording; problems name the reason and the fields received; assets explain when their item was left out; prompt asks for exact field names; the AI window says "don't apply yet" when most new items are unusable and keeps watching for the corrected answer. (User saw 29 new items "no usable type or wording" from ChatGPT: the 29 rows of the Maths 0862/01 April 2024 mark scheme - answers with no question wording. Mark-scheme rows now build body_text from Answer / Part marks / Guidance.)
- **0.15.0** - Repository redesign (user, 30 Nov). `import_file(allow_duplicate=True)` keeps identical files and returns `duplicate_of`. app/core/duplicates.py: pairs by identical file / same text (MinHash >= 0.9) / same name; `resolve_same` deletes only the copy without processed work (items or AI runs) via delete_source; both processed = both stay; `mark_not_same` stored in decisions (kind duplicate_pair). app/ui/duplicates_ui.py: Library > Duplicates (Studio). app/core/workflow.py: AI step (classify parts done) and Verify step (unverified items + proposed mappings) per source; card buttons; `verification_queue(source_id)` + VerificationPage.set_source. AI window: Next line, clipboard pickup, Verify now. Top button = Next AI step; older tools in a submenu.
- **0.14.2** - `duplicate_where` names the matching document (title, subject, archived/deactivated, older version, original file) in single and batch import. `_parse_json_blob` repairs curly quotes, escaped quotes and trailing commas, then reads Python-style dicts with ast.literal_eval as a last resort. Classify prompt: question wording in mark schemes stays a question; examiner guidance only per question; objectives on questions. Retire proposals start unticked; general examiner instructions left out; hover shows old/new wording. `rename_source` (change log keeps the old title).
- **0.14.1** - Fix: the Paste AI answer button passed its checked state (False) as the pasted text; the pilot test now clicks the real buttons.
- **0.14.0** - AI classification pilot (Studio). app/core/classify.py: task classify_v1 per part (prompt lists the stored items for those pages + objective codes; PDF pages attached), `plan` validates the JSON into reviewable changes (document / revise / retire / new / mapping / asset, with problems listed), `apply` applies only ticked changes in one transaction: `revise_item` makes a new revision with the same item_key (item_type may change), retire = review_status retired, everything in change_log; series stored as year + publication_date (YYYY-MM), paper; import_runs kind ai_classify (classify:v1:pA-B). `partner`/`link_pair`: question ↔ mark scheme / examiner guidance by question number across the paper and its mark scheme. app/ui/classify_ui.py (excluded from CamJr): Repository > More actions > Classify with AI (pilot).
- **0.13.0** - Delivery without the Drive app (decision 2B). app/core/delivery.py (both apps): AES-256-GCM (`cryptography`), connection file (`.s9connect`: channel file id + key), encrypted channel file listing the last 5 packs, public download of "anyone with the link" files (drive.usercontent, then uc; follows the virus-scan page; only accepts S9E1 files), `download_pack` lays the zip out like releases/ so the normal install runs (InstallJob.folder None = no originals). app/cloud/delivery.py (Studio): key made once in <data>/delivery.json (DPAPI), `upload` after every publish (pack → CamJr Library/Delivery, shared by link; channel updated in place so its id never changes), `verify_public` checks the file the way a Student computer will. app/core/protect.py: DPAPI shared by both apps. Tutor: Settings > Shared content > Load connection file; background check 8 s after start and every 3 h (RemoteChecker); installs by itself when no session is open (`auto_install`). CI: CAMJR_SELFTEST_DELIVERY in both packaged apps.
- **0.12.0** - Permanent question bank (decisions 29 Nov 2026). Repository schema v3 (new columns/tables only): `sources.origin` and `content_items.origin` (official / school / ai_generated / unknown; item NULL = same as source), `item_links` (mark_scheme, examiner_guidance, solution, derived_from; keyed by item_key so corrections keep them; bundles back-filled as proposed), `item_assets` (diagram, graph, table, equation, image), `change_log` (reason required). `delete_source` needs a reason, logs the change with the backup file and moves the original to preserved/deleted-sources; the delete dialog always backs up. Studio `apply_install` over unpublished changes needs a reason (logged; change_log carried over). app/core/reconcile.py: read-only "Check library against Drive" (matched / differs / only here / only in Drive / missing / not kept / unknown in Drive; optional byte-for-byte), CSV report in exports. Students need 0.12 to install v3 packs (older apps refuse them with "update the app first").
- **0.11.1** - Sidebar: the mode/data button is removed from both editions (web `role_fixed`, classic `mode_btn` hidden); demo data stays in Settings > Data, with a "Demo data" pill while it is on. CamJr has no Library (web NAV and classic nav hidden for role student; `show_page` of a Library page opens Settings > Shared content; empty states offer Get content instead of Load curriculum).
- **0.11.0** - The split (decision 29 Nov): one code base, two products. app/edition.py (student / studio / dev; the build writes app/_edition_build.py). CamJr = student edition: role fixed to student, keeps AppId 6B0E3B8C and data folder CamJr, built without app.cloud, app.ui.google_ui and app.ui.batch_dialogs (CI checks the packed modules with pyi-archive_viewer). CamJr Studio = studio edition: role fixed to studio, new AppId EC358712-8909-40D8-9142-9FD0612F008B, folder CamJr Studio, data folder CamJrStudio; app/core/handover.py copies the Tutor library on first start (SQLite backup API, Tutor folder read-only, Tutor must be closed). Spec reads CAMJR_EDITION; ISCC /DEdition=studio; updater matches <AppId>-Setup-x.exe; CI builds, self-tests and releases both.
- **0.10.1** - content.config(): on a Studio, based_on is at least installed_version (packs installed as a Student were not recorded as the starting point); content.set_role() records it on the switch.
- **0.10.0** - Google Drive connection (decision 29 Nov, Option A: the owner's Google account, Studio computers only). app/cloud: storage.Storage interface with FolderStorage (Drive for desktop) and google_drive.GoogleDriveStorage (Drive v3 over plain HTTPS, drive.file scope, folder "CamJr Library", multipart and resumable uploads); google_auth (installed-app OAuth with PKCE and a 127.0.0.1 loopback, refresh token protected with DPAPI in google_token.bin, client key google_client.json in the data folder); manager (status, connect, test). Settings > Google Drive connection (app/ui/google_ui.py) only on Studio. Publishing still uses the folder until the switch-over. tests/test_cloud.py runs against local stand-ins for Google's servers.
- **0.9.3** - Start-up flashes fixed at the cause: widgets were made visible before having a parent (Page subtitle, GroupPage tab bars, the parentless _WebCentral holder), so Windows showed each as a separate window; rule: before a widget is parented only ever hide() it. tests/web_smoke.py watches Show events while MainWindow is built. ContentCard.pick(): a mode applies when clicked (folder chooser first for Studio/Student; content_ui.choose_folder is patchable). STUDIO_ONLY_TABS hidden on Student computers.
- **0.9.2** - Start-up splash (app/ui/splash.py) shown right after settings load; main.reveal() shows the web window at opacity 0 and makes it visible on web_ready (12 s cap), classic window at once; upgrade notice after the reveal. Settings > Shared content: RoleChooser (three checkable buttons, QComboBox-compatible API) replaces the drop-down; Save confirms and logs the saved mode.
- **0.9.1** - "This computer only" renamed Standalone (labels only; the setting value stays "standalone").
- **0.9.0** - Knowledge layer, part 1 (document intelligence, no AI): repository schema v2 adds new tables only (page_texts, doc_nodes, tag_facets, tags, entity_tags, concepts, kg_edges + view kg_edges_all, chunks + chunk_fts, doc_fingerprints, pipeline_runs, rules, decisions). app/knowledge: pipeline stages pages / ocr / fingerprint / chunks (plan on the main thread, compute on one background thread, store on the main thread; stage versions in pipeline.STAGES), Windows built-in text recognition (Windows.Media.Ocr through winrt; QtPdf draws the pages), bottom-k MinHash fingerprints, chunking and FTS5 search. app/ui/knowledge_ui.py: KnowledgeRunner (starts by itself after opening and after imports; not on Student computers) and Library > Knowledge. The existing passages and the Process-with-AI queue are untouched. Packaged-app check CAMJR_SELFTEST_OCR.
- **0.8.0** - New screens in Qt WebEngine: app/web (index.html, styles.css, app.js, icons.js, bundled Inter + Instrument Serif fonts) drawn by app/ui/webshell.py (QWebEngineView + QWebChannel bridge) from data in app/ui/web_api.py. Today and Learn are web; other pages are the Qt pages shown beside the web sidebar (dark palette in theme.DARK). Settings > Classic layout (classic_ui) or CAMJR_CLASSIC_UI=1 uses the old window; tests use it. tests/web_smoke.py and the packaged-app self-test (CAMJR_SELFTEST_WEB) check the new screens in CI. AI short names (curriculum.short_names_prompt / apply_short_names, stored in plain_language).
- **0.7.0** - New look: design tokens (theme.py, subject colours, highlighter), icons (app/ui/icons.py), sidebar
  NavButton badges and mode switch, Page header actions, panel/stat/ProgressRing/Segmented/empty_state, Table empty text;
  Home, Progress and Evidence redesigned.
- **0.6.3** - Choose as a drill-down (strands -> one strand's chapters -> one chapter's objectives) with a
  breadcrumb trail and a sideways slide (widgets.SlideArea, fade_in).
- **0.6.2** - Session > Choose by cards (app/core/chapters.py): strands from the objective codes (9Bs, 9ESp,
  9Rv, 9Ww, 9Ni ...; topic-name fallback), chapters = curriculum topics, coverage % and level word per card.
- **0.6.1** - Hands-free AI queue (clipboard watching), queue opens straight after import on a Studio,
  automatic publish after processing and on close, install an earlier content version (skipped / based_on), fix:
  the prompt's example answer is never stored (and old ones are rejected at start).
- **0.6.0** - Shared content (app/core/content.py, app/ui/content_ui.py): roles standalone / studio / student;
  master folder (Google Drive for desktop) with releases/stage9-content-vNNNN.zip (+ .sha256) and sources/;
  publish with conflict check, install with pre-content backup, checksum, carried-over local log rows and curriculum
  update; Student computers get a read-only Library.
- **0.5.1** - Speed: tables freeze their columns while filling and cache cell measurements (Objectives with a
  full curriculum: 45 s -> 0.2 s); Verification shows the top 200; file reading during import runs on a background
  thread; slow screens (>1 s) are logged.
- **0.5.0** - Revision planner: a 'This week' card on Home with today's plan (Start buttons open the session
  with objective and type chosen) and a Mon-Sun strip; revision on its due day, subjects rotated, rest day kept free.
  Settings > Revision planner (on/off, sessions per day). Worked out fresh each time - no new stored data.
- **0.4.0** - Batch adding of books and tests: multi-file import (and drag-and-drop) with one checkable
  table of guessed details; *Process with AI* queue that splits sources into ~30,000-character parts,
  copies each part's extraction prompt, stores the pasted answer and moves on; progress is recorded per
  part in `import_runs` (`paste:pA-B`), and sources processed by hand earlier are not queued again.
- **0.3.2** - Attach original pages: the prompt step cuts the original PDF pages behind the included
  repository questions and excerpts into `exports/attachments/<session>-pages.pdf` (max 20 pages; old
  packs tidied after 60 days), adds an *Attached original pages* section to the prompt for each
  provider, and offers *Show file* so the PDF can be dragged into the AI chat.
- **0.3.1** - Repository sources as cards (with a Cards / List switch) and a *More actions* menu; tables
  everywhere get spacing, coloured status/score badges, faded empty markers and full wrapped text.
- **0.3.0** - Navigation reduced from 13 sidebar entries to 6 groups with tabs (Home, Learn, Progress,
  Review, Library, Settings); one Review page with waiting counts; one-click *Copy prompt & open AI*;
  *Paste report & check* straight from the clipboard (offered automatically on returning to the app);
  clearer Home with coverage, a coloured progress bar and the next objective in words.
- **0.2.2** - Automatic updates from GitHub Releases: a daily check (and *Check for updates now* in
  Settings), release notes shown first, install when you choose, data backed up before installing
  (`pre-update` backup), checksum-verified download, silent per-user install, and the app reopens.
  Releases are published automatically when the version number changes on `main` (see *Releasing*).
- **0.2.1** - Fixed hanging/freezing on close: shutdown stops timers, saves the draft and closes the
  databases without waiting on file locks, then ends the process; errors during closing are logged
  instead of opening a hidden dialog; a 20-second watchdog writes `logs/shutdown_trace.log` and ends
  the process if closing ever stalls. Only one copy of the app can run at a time. Uses Qt 6.8.3 (long-term
  support) instead of 6.12, because Qt 6.10+ could not load on some Windows PCs ("DLL load failed while
  importing QtCore"); the build now checks Qt loads before running the tests and explains any problem.
- **0.2.0** - Delete uploaded sources permanently (with confirmation); reactivate archived or
  deactivated sources; end a session without its report and upload it later; in-place upgrades
  with an automatic pre-update backup, version shown in Settings -> About.
- **0.1.0** - First release.

## Project layout

```
app/
  config.py            settings, data folder, versions, hard-coded edition
  db/schema.py         both SQLite schemas (versioned migrations)
  db/connection.py     open, migrate, integrity checks
  core/curriculum.py   objective register, enrolment, curriculum import/extraction prompt
  core/repository.py   import, text extraction, AI proposals, verification, search
  core/prompts.py      subject plans and provider-specific prompts
  core/reports.py      report schemas, parsing, validation, correction prompts
  core/sessions.py     session lifecycle, acceptance, evidence review, deletion
  core/scoring.py      mastery rule, Bloom's breakdown, retention, summaries
  core/pathway.py      next-objective recommendation
  core/backup.py       backups, retention, verify, restore
  core/export.py       summary/detailed/full exports, printable report
  core/demo.py         demo data and sample reports
  ui/                  PySide6 screens
packaging/             PyInstaller spec, Inno Setup script, icon
tests/                 pytest suite and UI smoke test
```

## Releasing an update

1. Change the version in **four** places: `app/config.py` (`APP_VERSION`, plus a `WHATS_NEW` entry),
   `packaging/installer.iss` (`AppVersion`), and `packaging/version_info.txt` (both numbers).
   `python tools/release.py check` confirms they match. The test suite checks this too.
2. Push to `main`. The **Build and release** workflow runs the tests and builds the installer. If that
   version hasn't been released yet, it publishes a GitHub Release with `CamJr-Setup-<version>.exe`
   and its `.sha256`. The release notes are the `WHATS_NEW` entry.
3. Installed copies find the release within a day, or straight away with *Check for updates now*.

Never change the installer `AppId` or `APP_ID`. They are how upgrades find the existing installation
and its data.
