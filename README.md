# Alumni Management System (AMS) - Prototype

Desktop application. Front-end: Python Tkinter (`main.py`). Back-end: SQLite (`database.py`).
Only the Python standard library is used.

## Run
    python main.py
The database file `ams.db` is created automatically on first run.

## Build the .exe (Windows)
Double-click `build_exe.bat`  ->  `dist\AMS.exe`
(Keep `ams.db` next to the .exe; it is created on first run.)

## Logins
| Role | Login | Password |
|---|---|---|
| Administrator | admin | Admin@123 |
| Alumnus | register a new one (needs admin approval), or use Admin > Dashboard > "Load Sample Data (safe to run more than once; existing alumni are preserved)" and log in as aarav.sen@example.com | Secure@123 |

New administrators need the access code `AMS@2026`.
First Alumni_ID is 101.

## Modules (tables follow the Data Dictionary)
| SRS module | Screen | Table |
|---|---|---|
| Registration / login / approval | Login screen, Admin > Registrations | Alumni_Master (D1), Admin |
| Alumni records | Admin > Alumni Directory | Alumni_Master (D1) |
| Directory search | Admin > Alumni Directory (filters) | Alumni_Master (D1) |
| Events | Admin > Events, Alumni > Events | Event_Master (D2), Event_Registration (D3) |
| Donations | Admin > Donations, Alumni > Donate | Donation_Record (D4) |
| Job postings | Job Board | Job_Posting (D5) |
| Announcements / notices | Notices | Notice_Board (D6) |
| Mentorship and feedback | Admin > Mentorship & Feedback, Alumni > Feedback & Mentorship | Mentorship, Feedback |
| Reports and dashboard | Admin > Dashboard, Reports (CSV export) | all |

## Put it on GitHub
1. Create a new public repository (e.g. `AMS`) on github.com.
2. Upload all files in this folder (or `git init`, `git add .`, `git commit`, `git push`).
3. Paste the repository link into `AMS.txt` and submit that file.
