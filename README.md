# HereOrNot - Course Project (Intro2SE)

Productization of Ex2: from a classroom demo to an attendance tool lecturers can really use.

**Status:** working version, online on Railway (see [deploy/README.md](deploy/README.md)).

## What it does

1. The lecturer logs in, chooses a course and starts a session. A QR code that changes twice a second fills the screen.
2. The student, logged in on their phone, taps **Scan**. The phone must read 3 different codes in a row.
3. The phone's location is compared with the room, and the lecturer's list updates by itself.

| Situation | Result |
|---|---|
| Within 200 m of the room | Present |
| More than 200 m away, even with the phone's margin of error | Refused, and the lecturer sees an alert |
| Location missing or not precise enough, a phone already used by another student, or a student who is not on the imported class list | The lecturer decides |

The lecturer can always correct the list, and download it as an Excel file. Location can be turned off for a course.

**Class photo.** The lecturer takes one photo of the room. The faces found get a green frame; a tap adds a missed person or
removes a mistake. The count is compared with the number of students present.
The photo, its frames and the numbers stay on the page of that session, so the lecturer can look at a past day. Someone fully hidden cannot be seen.

**Polls.** During a session the lecturer asks a question with 2 to 6 answers. Only students who checked in can answer, once,
and they can change their answer until the poll ends. The results stay with the session and in the Excel file.

**Comments.** Students who checked in can write to the lecturer during the session, at most once every 10 seconds. The lecturer
marks a comment as answered, and can then delete it.

**Course summaries.** After a class the lecturer sends the slides or notes (PDF, up to 100 pages, or text) and can say what was
really covered. Claude writes a detailed draft: context, what was covered, key ideas, examples, what to review. The lecturer corrects it, then publishes it
to the students of the course, including those who missed the class. Without an AI key, the lecturer writes the text.

**Privacy.** Stored about a student: name, university e-mail, password hash, attendance, a rounded distance to the room, and
a random number identifying the browser. The student's position itself is never stored.
One class photo per session is stored, visible only to the lecturer of the course, who can delete it. The browser sends a
smaller copy without the place or date hidden in the file. Faces are located, never recognised.
Who gave which answer to a poll is kept only while it is open, never shown, and erased when it ends.
The author of a comment is kept only during the session, to limit abuse, never shown, and erased when the session ends.
Files sent for a summary go to Anthropic's API and are not kept on this site; only the text of the summary is.

**Known limits.** A live video call from someone near the room still works. A phone can be made to report a false location.
A summary is written from the documents, not from what was said in class, and the AI can make mistakes: the lecturer must read it first.
E-mails are not verified yet: someone can sign up with a classmate's address (the lecturer can then delete that account).
Online, a secret `LECTURER_CODE` is required to sign up as a lecturer; the site does not start without it.

**Class list.** The lecturer uploads or pastes names and e-mails (Excel, CSV or text); other columns are ignored.
`STUDENT_DOMAIN` sets the accepted e-mail ending (default `msmail.ariel.ac.il`).

## Specification

| # | Requirement | State |
|---|---|---|
| 1 | A lecturer has an account, courses and sessions; nobody sees another lecturer's data | Done |
| 2 | The code on the screen changes every 0.5 s; three successive codes, the newest at most 2.5 s old, are needed | Done |
| 3 | A scan clearly outside 200 m is refused and reported; a doubtful one is left to the lecturer | Done |
| 4 | One account and one phone per student, identified by the university e-mail | Done, e-mail not verified |
| 5 | Class list import, live corrections, Excel export | Done |
| 6 | Works in the phone's browser, with no installation | Done, tried on iPhone; Android not tried yet |
| 7 | 100 students can scan at the same moment | Simulated on one computer: no error |
| 8 | Head count on one class photo: faces are found automatically, the lecturer taps the people who were missed | Done |
| 9 | Quick polls: students who checked in answer on their phone, anonymously | Done |
| 10 | Live comments: students who checked in write to the lecturer, anonymously | Done |
| 11 | Course summaries written by AI from the lecturer's PDF, corrected and published by the lecturer | Built; tried once with the real AI: 37 Hebrew slides in 66 seconds, for about $0.46 |

## Milestones

| Date | Step |
|---|---|
| 29 Dec 2026 | Prototype of the animated QR code, tried on a real phone |
| 29 Dec 2026 | Application: accounts, courses, location, live list, Excel, class list |
| 29 Dec 2026 | First version online |
| 30 Dec 2026 | Head count on a class photo, corrected by tapping |
| 30 Dec 2026 | Polls and live comments |
| 30 Dec 2026 | Course summaries |
| 4-5 Jan 2027 | Trial with several phones, fixes, rehearsal |
| 6 Jan 2027 | Presentation |

**What changed since [Ex2](https://github.com/ronsarfati/EX2_Teaching_Tool).** Real accounts and courses instead of one PIN and
nicknames; an animated code instead of a QR code plus a typed code; a location check; a permanent address instead of a
program started on a laptop.

**Use of AI.** The code, tests and documents were written with Claude (Anthropic). The author chose the
requirements and the rules, and tried the application on a phone.

## Run it

```
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
./run.command
```

The lecturer uses `http://localhost:5090` on the computer; phones use the https address shown, on the same Wi-Fi.
The phone warns about the test certificate the first time.

AI summaries need `ANTHROPIC_API_KEY` in the environment; without it, the rest works the same.

Tests: `.venv/bin/python -m pytest`

## Structure

| Folder | Content |
|---|---|
| `app/web/` | Pages and routes (lecturer, student, API) |
| `app/services/` | Business rules: accounts, courses, sessions, check-in |
| `app/repositories/` | Database access |
| `app/adapters/` | External tools: face detection, AI summaries |
| `app/templates/` | HTML pages: `lecturer/`, `student/`, `shared/` |
| `app/static/` | `css/`, `js/`, `img/` |
| `app/translations/` | Interface languages (English only for now) |
| `tests/` | `unit/`, `integration/`, `e2e/` (full scenarios) |
| `docs/` | `design/` (requirements, decisions, diagrams), `demo/` (presentation) |
| `prototypes/animated_qr/` | Trial of the animated QR code on real phones |
| `scripts/` | Helper scripts (none yet) |
| `deploy/`, `wsgi.py`, `Dockerfile` | Hosting: production server and steps |
| `.github/workflows/` | Automatic tests on GitHub |

Faces are found with [OpenCV](https://opencv.org) and its YuNet model (MIT). Uses [jsQR](https://github.com/cozmo/jsQR) 1.4.0 (Apache-2.0) and map pictures from [OpenStreetMap](https://www.openstreetmap.org/copyright).
