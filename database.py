"""
Alumni Management System (AMS) - Back-end (database + business logic)
SQLite database. Table names follow the project Data Dictionary:
  D1 Alumni_Master, D2 Event_Master, D3 Event_Registration,
  D4 Donation_Record, D5 Job_Posting, D6 Notice_Board
plus Admin, Mentorship and Feedback (SRS modules).
All functions raise ValidationError with a user-friendly message on bad input.
"""
import csv
import hashlib
import hmac
import os
import re
import secrets
import sqlite3
import sys
import time
from datetime import date, datetime


def app_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


DB_PATH = os.path.join(app_dir(), "ams.db")
ADMIN_CODE = "AMS@2026"          # needed to register a new administrator
DEFAULT_ALUMNI_PASSWORD = "Welcome@123"
PURPOSES = ["Scholarship Fund", "Infrastructure", "Events", "General"]
MAX_ATTEMPTS = 3
LOCK_SECONDS = 30


class ValidationError(Exception):
    pass


# ------------------------------------------------------------------ validation
def need(value, label):
    value = "" if value is None else str(value).strip()
    if not value:
        raise ValidationError(f"{label} is required.")
    return value


DEPARTMENTS = ["CSE", "IT", "ECE", "EE", "ME", "CE"]
_L = r"[^\W\d_]"          # any letter (digits and symbols not allowed)


def tidy(value):
    """Trim and collapse repeated spaces."""
    return re.sub(r"\s+", " ", "" if value is None else str(value)).strip()


def _capitalise(value):
    # 'geet sen' / 'GEET SEN' -> 'Geet Sen'; mixed case like 'McDonald' is kept
    return value.title() if (value.islower() or value.isupper()) else value


def v_name(value, label="Name"):
    value = tidy(need(value, label))
    if not 2 <= len(value) <= 50:
        raise ValidationError(f"{label} must be 2 to 50 characters long.")
    if not re.fullmatch(rf"{_L}+(?:[ .'\-]{{1,2}}{_L}+)*\.?", value):
        raise ValidationError(f"{label} can contain only letters, spaces, dots, hyphens and apostrophes "
                              "(no digits or other symbols).")
    return _capitalise(value)


def v_place(value, label="City"):
    value = tidy(value)
    if not value:
        return ""
    if len(value) > 50 or not re.fullmatch(rf"{_L}+(?:[ .,'\-]{{1,2}}{_L}+)*", value):
        raise ValidationError(f"{label} can contain only letters, spaces, commas, dots and hyphens (max 50 characters).")
    return _capitalise(value)


def v_work(value, label):
    """Organisation / designation: letters, digits and . , & ( ) / - '"""
    value = tidy(value)
    if not value:
        return ""
    if len(value) > 60 or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 &.,'()/\-]*", value):
        raise ValidationError(f"{label} can contain only letters, digits and . , & ( ) / - (max 60 characters).")
    return value


def v_dept(value):
    value = need(value, "Department").upper()
    if value not in DEPARTMENTS:
        raise ValidationError("Choose a department from the list: " + ", ".join(DEPARTMENTS) + ".")
    return value


def v_username(value):
    value = need(value, "Username").lower()
    if not re.fullmatch(r"[a-z][a-z0-9_.]{2,19}", value):
        raise ValidationError("Username must be 3 to 20 characters: letters, digits, dot or underscore, "
                              "starting with a letter.")
    return value


def v_email(value):
    value = need(value, "Email").lower()
    if len(value) > 100 or ".." in value or not re.fullmatch(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", value):
        raise ValidationError("Enter a valid email address (for example name@example.com).")
    return value


def v_phone(value):
    digits = re.sub(r"[\s\-]", "", need(value, "Phone"))
    if digits.startswith("+91"):
        digits = digits[3:]
    elif digits.startswith("91") and len(digits) == 12:
        digits = digits[2:]
    elif digits.startswith("0") and len(digits) == 11:
        digits = digits[1:]
    if not re.fullmatch(r"[6-9]\d{9}", digits):
        raise ValidationError("Phone must be a valid 10-digit mobile number starting with 6, 7, 8 or 9.")
    return digits


def v_year(value):
    value = need(value, "Batch year")
    if not value.isdigit() or not (1980 <= int(value) <= date.today().year + 4):
        raise ValidationError("Batch year must be a valid year (e.g. 2022).")
    return int(value)


def v_password(value):
    value = need(value, "Password")
    if " " in value:
        raise ValidationError("Password cannot contain spaces.")
    if len(value) > 30:
        raise ValidationError("Password can be at most 30 characters.")
    if len(value) < 8 or not re.search(r"[A-Za-z]", value) or not re.search(r"\d", value):
        raise ValidationError("Password must be at least 8 characters and contain letters and digits.")
    return value


def v_date(value, label, allow_past=True):
    value = need(value, label)
    try:
        d = datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        raise ValidationError(f"{label} must be in YYYY-MM-DD format.")
    if not allow_past and d < date.today():
        raise ValidationError(f"{label} cannot be in the past.")
    return value


def v_amount(value):
    try:
        amount = float(str(value).strip())
    except ValueError:
        raise ValidationError("Amount must be a number.")
    if amount <= 0:
        raise ValidationError("Amount must be greater than zero.")
    return round(amount, 2)


def v_int(value, label, minimum=1):
    try:
        n = int(str(value).strip())
    except ValueError:
        raise ValidationError(f"{label} must be a whole number.")
    if n < minimum:
        raise ValidationError(f"{label} must be at least {minimum}.")
    return n


# ------------------------------------------------------------------- passwords
def hash_password(password):
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 100_000)
    return salt.hex() + "$" + digest.hex()


def check_password(password, stored):
    try:
        salt_hex, digest_hex = stored.split("$")
        digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt_hex), 100_000)
        return hmac.compare_digest(digest.hex(), digest_hex)
    except Exception:
        return False


SCHEMA = """
CREATE TABLE IF NOT EXISTS Admin(
    Admin_ID INTEGER PRIMARY KEY AUTOINCREMENT,
    Name TEXT NOT NULL, Username TEXT NOT NULL UNIQUE,
    Password_Hash TEXT NOT NULL, Created_On TEXT NOT NULL,
    Designation TEXT DEFAULT 'Administrator');
CREATE TABLE IF NOT EXISTS Alumni_Master(
    Alumni_ID INTEGER PRIMARY KEY AUTOINCREMENT,
    Name TEXT NOT NULL, Email TEXT NOT NULL UNIQUE, Phone TEXT NOT NULL,
    Batch_Year INTEGER NOT NULL, Department TEXT NOT NULL,
    Current_Org TEXT, Designation TEXT, Location TEXT,
    Password_Hash TEXT NOT NULL,
    Status TEXT NOT NULL DEFAULT 'Pending',
    Mentor_Available INTEGER NOT NULL DEFAULT 0,
    Remarks TEXT);
CREATE TABLE IF NOT EXISTS Event_Master(
    Event_ID INTEGER PRIMARY KEY AUTOINCREMENT,
    Title TEXT NOT NULL, Description TEXT, Event_Date TEXT NOT NULL,
    Venue TEXT NOT NULL, Capacity INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS Event_Registration(
    Reg_ID INTEGER PRIMARY KEY AUTOINCREMENT,
    Event_ID INTEGER NOT NULL REFERENCES Event_Master(Event_ID) ON DELETE CASCADE,
    Alumni_ID INTEGER NOT NULL REFERENCES Alumni_Master(Alumni_ID) ON DELETE CASCADE,
    Reg_Date TEXT NOT NULL, Guest_Count INTEGER NOT NULL DEFAULT 0,
    Attended INTEGER NOT NULL DEFAULT 0,
    UNIQUE(Event_ID, Alumni_ID));
CREATE TABLE IF NOT EXISTS Donation_Record(
    Donation_ID INTEGER PRIMARY KEY AUTOINCREMENT,
    Alumni_ID INTEGER NOT NULL REFERENCES Alumni_Master(Alumni_ID),
    Amount REAL NOT NULL, Purpose TEXT NOT NULL, Donation_Date TEXT NOT NULL,
    Receipt_No TEXT, Status TEXT NOT NULL DEFAULT 'Received', Cancel_Reason TEXT);
CREATE TABLE IF NOT EXISTS Job_Posting(
    Job_ID INTEGER PRIMARY KEY AUTOINCREMENT,
    Alumni_ID INTEGER NOT NULL REFERENCES Alumni_Master(Alumni_ID) ON DELETE CASCADE,
    Company TEXT NOT NULL, Job_Title TEXT NOT NULL, Description TEXT,
    Location TEXT NOT NULL, Last_Date TEXT NOT NULL,
    Status TEXT NOT NULL DEFAULT 'Open');
CREATE TABLE IF NOT EXISTS Notice_Board(
    Notice_ID INTEGER PRIMARY KEY AUTOINCREMENT,
    Title TEXT NOT NULL, Content TEXT NOT NULL, Publish_Date TEXT NOT NULL,
    Status TEXT NOT NULL DEFAULT 'Active');
CREATE TABLE IF NOT EXISTS Mentorship(
    Request_ID INTEGER PRIMARY KEY AUTOINCREMENT,
    Requester_Name TEXT NOT NULL, Interest_Area TEXT NOT NULL,
    Mentor_ID INTEGER REFERENCES Alumni_Master(Alumni_ID) ON DELETE SET NULL,
    Status TEXT NOT NULL DEFAULT 'Pending', Created_On TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS Feedback(
    Feedback_ID INTEGER PRIMARY KEY AUTOINCREMENT,
    Alumni_ID INTEGER NOT NULL REFERENCES Alumni_Master(Alumni_ID) ON DELETE CASCADE,
    Subject TEXT NOT NULL, Message TEXT NOT NULL,
    Rating INTEGER NOT NULL, Given_On TEXT NOT NULL);
"""


class Database:
    def __init__(self, path=DB_PATH):
        self.conn = sqlite3.connect(path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.executescript(SCHEMA)
        # older database files: add the Designation column if it is missing
        if "Designation" not in [r[1] for r in self.conn.execute("PRAGMA table_info(Admin)").fetchall()]:
            self.conn.execute("ALTER TABLE Admin ADD COLUMN Designation TEXT DEFAULT 'Administrator'")
        # first Alumni_ID will be 101
        if not self.conn.execute("SELECT 1 FROM sqlite_sequence WHERE name='Alumni_Master'").fetchone():
            self.conn.execute("INSERT INTO sqlite_sequence(name, seq) VALUES('Alumni_Master', 100)")
        self.conn.commit()
        self._fails = {}
        if not self.one("SELECT 1 FROM Admin"):
            self.conn.execute("INSERT INTO Admin(Name,Username,Password_Hash,Created_On) VALUES(?,?,?,?)",
                              ("Default Admin", "admin", hash_password("Admin@123"), str(date.today())))
            self.conn.commit()

    # ---------------------------------------------------------------- helpers
    def rows(self, sql, args=()):
        return [dict(r) for r in self.conn.execute(sql, args).fetchall()]

    def one(self, sql, args=()):
        r = self.conn.execute(sql, args).fetchone()
        return dict(r) if r else None

    def run(self, sql, args=()):
        cur = self.conn.execute(sql, args)
        self.conn.commit()
        return cur.lastrowid

    def _lock_check(self, key):
        fails, until = self._fails.get(key, (0, 0))
        if until > time.time():
            raise ValidationError(f"Too many failed attempts. Try again in {int(until - time.time()) + 1} seconds.")

    def _fail(self, key):
        fails, until = self._fails.get(key, (0, 0))
        fails += 1
        if fails >= MAX_ATTEMPTS:
            self._fails[key] = (0, time.time() + LOCK_SECONDS)
            raise ValidationError(f"Too many failed attempts. Login blocked for {LOCK_SECONDS} seconds.")
        self._fails[key] = (fails, 0)
        raise ValidationError("Invalid credentials.")

    # ------------------------------------------------------ 1. authentication
    def register_admin(self, name, username, password, code, designation="Administrator"):
        name, username = v_name(name), v_username(username)
        designation = (designation or "").strip() or "Administrator"
        v_password(password)
        if code != ADMIN_CODE:
            raise ValidationError("Invalid administrator access code.")
        if self.one("SELECT 1 FROM Admin WHERE Username=?", (username,)):
            raise ValidationError("Username already exists.")
        self.run("INSERT INTO Admin(Name,Username,Password_Hash,Created_On,Designation) VALUES(?,?,?,?,?)",
                 (name, username, hash_password(password), str(date.today()), designation))

    def login_admin(self, username, password):
        key = "admin:" + (username or "").strip().lower()
        self._lock_check(key)
        row = self.one("SELECT * FROM Admin WHERE Username=?", (need(username, "Username").lower(),))
        if not row or not check_password(password or "", row["Password_Hash"]):
            self._fail(key)
        self._fails.pop(key, None)
        return {"role": "admin", "id": row["Admin_ID"], "name": row["Name"],
                "designation": row.get("Designation") or "Administrator"}

    def register_alumnus(self, d):
        name = v_name(d.get("Name"))
        email = v_email(d.get("Email"))
        phone = v_phone(d.get("Phone"))
        year = v_year(d.get("Batch_Year"))
        dept = v_dept(d.get("Department"))
        org = v_work(d.get("Current_Org"), "Organisation")
        desig = v_work(d.get("Designation"), "Designation")
        city = v_place(d.get("Location"), "City")
        pw = v_password(d.get("Password"))
        if self.one("SELECT 1 FROM Alumni_Master WHERE Email=?", (email,)):
            raise ValidationError("This email is already registered.")
        return self.run(
            "INSERT INTO Alumni_Master(Name,Email,Phone,Batch_Year,Department,Current_Org,Designation,Location,Password_Hash,Status)"
            " VALUES(?,?,?,?,?,?,?,?,?,'Pending')",
            (name, email, phone, year, dept, org, desig, city, hash_password(pw)))

    def login_alumnus(self, email, password):
        email = v_email(email)
        key = "alumni:" + email
        self._lock_check(key)
        row = self.one("SELECT * FROM Alumni_Master WHERE Email=?", (email,))
        if not row or not check_password(password or "", row["Password_Hash"]):
            self._fail(key)
        if row["Status"] == "Pending":
            raise ValidationError("Your registration is pending administrator approval.")
        if row["Status"] == "Rejected":
            raise ValidationError("Your registration was rejected. Contact the alumni cell.")
        self._fails.pop(key, None)
        return {"role": "alumni", "id": row["Alumni_ID"], "name": row["Name"]}

    def pending_registrations(self):
        return self.rows("SELECT Alumni_ID,Name,Email,Batch_Year,Department,Current_Org,Status "
                         "FROM Alumni_Master WHERE Status='Pending' ORDER BY Alumni_ID")

    def decide_registration(self, alumni_id, decision, remarks=""):
        if decision not in ("Approved", "Rejected"):
            raise ValidationError("Decision must be Approved or Rejected.")
        if not self.one("SELECT 1 FROM Alumni_Master WHERE Alumni_ID=? AND Status='Pending'", (alumni_id,)):
            raise ValidationError("Registration not found or already decided.")
        self.run("UPDATE Alumni_Master SET Status=?, Remarks=? WHERE Alumni_ID=?", (decision, remarks, alumni_id))

    # ------------------------------------------- 2. alumni records / 3. search
    def _alumni_fields(self, d):
        return (v_name(d.get("Name")), v_email(d.get("Email")), v_phone(d.get("Phone")),
                v_year(d.get("Batch_Year")), v_dept(d.get("Department")),
                v_work(d.get("Current_Org"), "Organisation"), v_work(d.get("Designation"), "Designation"),
                v_place(d.get("Location"), "City"), 1 if d.get("Mentor_Available") else 0)

    def add_alumnus(self, d):
        f = self._alumni_fields(d)
        if self.one("SELECT 1 FROM Alumni_Master WHERE Email=?", (f[1],)):
            raise ValidationError("An alumnus with this email already exists.")
        pw = (d.get("Password") or "").strip() or DEFAULT_ALUMNI_PASSWORD
        v_password(pw)
        return self.run(
            "INSERT INTO Alumni_Master(Name,Email,Phone,Batch_Year,Department,Current_Org,Designation,Location,"
            "Mentor_Available,Password_Hash,Status) VALUES(?,?,?,?,?,?,?,?,?,?,'Approved')", f + (hash_password(pw),))

    def update_alumnus(self, alumni_id, d):
        f = self._alumni_fields(d)
        if self.one("SELECT 1 FROM Alumni_Master WHERE Email=? AND Alumni_ID<>?", (f[1], alumni_id)):
            raise ValidationError("Another alumnus already uses this email.")
        self.run("UPDATE Alumni_Master SET Name=?,Email=?,Phone=?,Batch_Year=?,Department=?,Current_Org=?,"
                 "Designation=?,Location=?,Mentor_Available=? WHERE Alumni_ID=?", f + (alumni_id,))

    def update_profile(self, alumni_id, d):
        self.run("UPDATE Alumni_Master SET Phone=?,Current_Org=?,Designation=?,Location=?,Mentor_Available=? "
                 "WHERE Alumni_ID=?", (v_phone(d.get("Phone")), v_work(d.get("Current_Org"), "Organisation"),
                                       v_work(d.get("Designation"), "Designation"), v_place(d.get("Location"), "City"),
                                       1 if d.get("Mentor_Available") else 0, alumni_id))

    def delete_alumnus(self, alumni_id):
        try:
            self.run("DELETE FROM Alumni_Master WHERE Alumni_ID=?", (alumni_id,))
        except sqlite3.IntegrityError:
            raise ValidationError("Cannot delete: this alumnus has donation records.")

    def get_alumnus(self, alumni_id):
        return self.one("SELECT * FROM Alumni_Master WHERE Alumni_ID=?", (alumni_id,))

    def search_alumni(self, keyword="", batch="", dept="", company="", city=""):
        sql, a = "SELECT * FROM Alumni_Master WHERE Status='Approved'", []
        if keyword.strip():
            k = f"%{keyword.strip()}%"
            sql += " AND (Name LIKE ? OR Email LIKE ? OR CAST(Alumni_ID AS TEXT) LIKE ?)"
            a += [k, k, k]
        if batch.strip():
            if not batch.strip().isdigit():
                raise ValidationError("Batch must be a year, e.g. 2022.")
            sql += " AND Batch_Year=?"
            a.append(int(batch))
        for col, val in (("Department", dept), ("Current_Org", company), ("Location", city)):
            if val.strip():
                sql += f" AND {col} LIKE ?"
                a.append(f"%{val.strip()}%")
        return self.rows(sql + " ORDER BY Batch_Year DESC, Name", a)

    # ------------------------------------------------------------- 4. events
    def add_event(self, d):
        return self.run("INSERT INTO Event_Master(Title,Description,Event_Date,Venue,Capacity) VALUES(?,?,?,?,?)",
                        (need(d.get("Title"), "Title"), (d.get("Description") or "").strip(),
                         v_date(d.get("Event_Date"), "Event date", allow_past=False),
                         need(d.get("Venue"), "Venue"), v_int(d.get("Capacity"), "Capacity")))

    def update_event(self, event_id, d):
        self.run("UPDATE Event_Master SET Title=?,Description=?,Event_Date=?,Venue=?,Capacity=? WHERE Event_ID=?",
                 (need(d.get("Title"), "Title"), (d.get("Description") or "").strip(),
                  v_date(d.get("Event_Date"), "Event date"), need(d.get("Venue"), "Venue"),
                  v_int(d.get("Capacity"), "Capacity"), event_id))

    def delete_event(self, event_id):
        self.run("DELETE FROM Event_Master WHERE Event_ID=?", (event_id,))

    def list_events(self, upcoming_only=False):
        sql = ("SELECT e.*, COALESCE(SUM(1+r.Guest_Count),0) AS Booked, COUNT(r.Reg_ID) AS Registered "
               "FROM Event_Master e LEFT JOIN Event_Registration r ON r.Event_ID=e.Event_ID ")
        a = []
        if upcoming_only:
            sql += "WHERE e.Event_Date>=? "
            a.append(str(date.today()))
        return self.rows(sql + "GROUP BY e.Event_ID ORDER BY e.Event_Date", a)

    def register_for_event(self, event_id, alumni_id, guests=0):
        guests = v_int(guests, "Guest count", 0)
        ev = self.one("SELECT * FROM Event_Master WHERE Event_ID=?", (event_id,))
        if not ev:
            raise ValidationError("Event not found.")
        if ev["Event_Date"] < str(date.today()):
            raise ValidationError("This event is already over.")
        if self.one("SELECT 1 FROM Event_Registration WHERE Event_ID=? AND Alumni_ID=?", (event_id, alumni_id)):
            raise ValidationError("This alumnus is already registered for the event.")
        booked = self.one("SELECT COALESCE(SUM(1+Guest_Count),0) AS n FROM Event_Registration WHERE Event_ID=?",
                          (event_id,))["n"]
        if booked + 1 + guests > ev["Capacity"]:
            raise ValidationError(f"Not enough seats. Seats left: {max(ev['Capacity'] - booked, 0)}.")
        self.run("INSERT INTO Event_Registration(Event_ID,Alumni_ID,Reg_Date,Guest_Count) VALUES(?,?,?,?)",
                 (event_id, alumni_id, str(date.today()), guests))

    def attendees(self, event_id):
        return self.rows("SELECT r.Reg_ID, r.Alumni_ID, a.Name, a.Batch_Year, r.Guest_Count, r.Attended "
                         "FROM Event_Registration r JOIN Alumni_Master a ON a.Alumni_ID=r.Alumni_ID "
                         "WHERE r.Event_ID=? ORDER BY a.Name", (event_id,))

    def toggle_attendance(self, reg_id):
        self.run("UPDATE Event_Registration SET Attended=1-Attended WHERE Reg_ID=?", (reg_id,))

    def my_event_ids(self, alumni_id):
        return {r["Event_ID"] for r in self.rows("SELECT Event_ID FROM Event_Registration WHERE Alumni_ID=?", (alumni_id,))}

    # --------------------------------------------------------------- 5. jobs
    def add_job(self, alumni_id, d):
        alumni_id = v_int(alumni_id, "Alumni ID")
        if not self.one("SELECT 1 FROM Alumni_Master WHERE Alumni_ID=? AND Status='Approved'", (alumni_id,)):
            raise ValidationError("Alumni ID not found.")
        return self.run("INSERT INTO Job_Posting(Alumni_ID,Company,Job_Title,Description,Location,Last_Date) VALUES(?,?,?,?,?,?)",
                        (alumni_id, need(d.get("Company"), "Company"), need(d.get("Job_Title"), "Job title"),
                         (d.get("Description") or "").strip(), need(d.get("Location"), "Location"),
                         v_date(d.get("Last_Date"), "Last date", allow_past=False)))

    def close_job(self, job_id):
        self.run("UPDATE Job_Posting SET Status='Closed' WHERE Job_ID=?", (job_id,))

    def list_jobs(self, open_only=True, company=""):
        sql = ("SELECT j.*, a.Name AS Posted_By FROM Job_Posting j JOIN Alumni_Master a ON a.Alumni_ID=j.Alumni_ID WHERE 1=1")
        a = []
        if open_only:
            sql += " AND j.Status='Open' AND j.Last_Date>=?"
            a.append(str(date.today()))
        if company.strip():
            sql += " AND (j.Company LIKE ? OR j.Location LIKE ?)"
            a += [f"%{company.strip()}%"] * 2
        return self.rows(sql + " ORDER BY j.Last_Date", a)

    # ----------------------------------------------------------- 6. donations
    def add_donation(self, alumni_id, amount, purpose):
        alumni_id = v_int(alumni_id, "Alumni ID")
        amount = v_amount(amount)
        purpose = need(purpose, "Purpose")
        if not self.one("SELECT 1 FROM Alumni_Master WHERE Alumni_ID=? AND Status='Approved'", (alumni_id,)):
            raise ValidationError("Alumni ID not found.")
        today = str(date.today())
        did = self.run("INSERT INTO Donation_Record(Alumni_ID,Amount,Purpose,Donation_Date) VALUES(?,?,?,?)",
                       (alumni_id, amount, purpose, today))
        receipt = f"RCP{date.today().year}{did:05d}"
        self.run("UPDATE Donation_Record SET Receipt_No=? WHERE Donation_ID=?", (receipt, did))
        return {"Receipt_No": receipt, "Donation_ID": did, "Alumni_ID": alumni_id, "Amount": amount,
                "Purpose": purpose, "Donation_Date": today}

    def cancel_donation(self, donation_id, reason):
        self.run("UPDATE Donation_Record SET Status='Cancelled', Cancel_Reason=? WHERE Donation_ID=?",
                 (need(reason, "Reason"), donation_id))

    def list_donations(self, alumni_id=None):
        sql = ("SELECT d.*, a.Name FROM Donation_Record d JOIN Alumni_Master a ON a.Alumni_ID=d.Alumni_ID")
        a = []
        if alumni_id:
            sql += " WHERE d.Alumni_ID=?"
            a.append(alumni_id)
        return self.rows(sql + " ORDER BY d.Donation_ID DESC", a)

    def donation_total(self):
        return self.one("SELECT COALESCE(SUM(Amount),0) AS t FROM Donation_Record WHERE Status='Received'")["t"]

    # ----------------------------------------------------------- 7. notices
    def add_notice(self, title, content):
        return self.run("INSERT INTO Notice_Board(Title,Content,Publish_Date) VALUES(?,?,?)",
                        (need(title, "Title"), need(content, "Content"), str(date.today())))

    def list_notices(self, include_archived=False):
        sql = "SELECT * FROM Notice_Board"
        if not include_archived:
            sql += " WHERE Status='Active'"
        return self.rows(sql + " ORDER BY Notice_ID DESC")

    def archive_notice(self, notice_id):
        self.run("UPDATE Notice_Board SET Status='Archived' WHERE Notice_ID=?", (notice_id,))

    def delete_notice(self, notice_id):
        self.run("DELETE FROM Notice_Board WHERE Notice_ID=?", (notice_id,))

    # --------------------------------------------------- 8. mentorship/feedback
    def list_mentors(self):
        return self.rows("SELECT Alumni_ID,Name,Current_Org,Designation FROM Alumni_Master "
                         "WHERE Status='Approved' AND Mentor_Available=1 ORDER BY Name")

    def add_mentorship(self, requester, interest, mentor_id):
        mentor_id = v_int(mentor_id, "Mentor ID")
        if not self.one("SELECT 1 FROM Alumni_Master WHERE Alumni_ID=? AND Status='Approved' AND Mentor_Available=1",
                        (mentor_id,)):
            raise ValidationError("This alumnus is not available as a mentor.")
        return self.run("INSERT INTO Mentorship(Requester_Name,Interest_Area,Mentor_ID,Created_On) VALUES(?,?,?,?)",
                        (v_name(requester, "Requester name"), need(interest, "Area of interest"), mentor_id,
                         str(date.today())))

    def set_mentorship_status(self, request_id, status):
        if status not in ("Pending", "Accepted", "Completed"):
            raise ValidationError("Invalid status.")
        self.run("UPDATE Mentorship SET Status=? WHERE Request_ID=?", (status, request_id))

    def list_mentorship(self):
        return self.rows("SELECT m.*, a.Name AS Mentor FROM Mentorship m LEFT JOIN Alumni_Master a "
                         "ON a.Alumni_ID=m.Mentor_ID ORDER BY m.Request_ID DESC")

    def add_feedback(self, alumni_id, subject, message, rating):
        rating = v_int(rating, "Rating", 1)
        if rating > 5:
            raise ValidationError("Rating must be between 1 and 5.")
        return self.run("INSERT INTO Feedback(Alumni_ID,Subject,Message,Rating,Given_On) VALUES(?,?,?,?,?)",
                        (alumni_id, need(subject, "Subject"), need(message, "Message"), rating, str(date.today())))

    def list_feedback(self):
        return self.rows("SELECT f.*, a.Name FROM Feedback f JOIN Alumni_Master a ON a.Alumni_ID=f.Alumni_ID "
                         "ORDER BY f.Feedback_ID DESC")

    def average_rating(self):
        r = self.one("SELECT AVG(Rating) AS r FROM Feedback")["r"]
        return round(r, 2) if r else 0

    # ------------------------------------------------------ 9. reports/dashboard
    def dashboard(self):
        today = str(date.today())
        return {
            "Total alumni": self.one("SELECT COUNT(*) n FROM Alumni_Master WHERE Status='Approved'")["n"],
            "Pending registrations": self.one("SELECT COUNT(*) n FROM Alumni_Master WHERE Status='Pending'")["n"],
            "Upcoming events": self.one("SELECT COUNT(*) n FROM Event_Master WHERE Event_Date>=?", (today,))["n"],
            "Open jobs": self.one("SELECT COUNT(*) n FROM Job_Posting WHERE Status='Open' AND Last_Date>=?", (today,))["n"],
            "Total donations (Rs.)": f"{self.donation_total():,.2f}",
        }

    def report(self, kind):
        """Returns (headers, rows)."""
        if kind == "Alumni by batch":
            r = self.rows("SELECT Batch_Year, COUNT(*) n FROM Alumni_Master WHERE Status='Approved' GROUP BY Batch_Year ORDER BY Batch_Year DESC")
            return ["Batch", "Alumni"], [(x["Batch_Year"], x["n"]) for x in r]
        if kind == "Alumni by department":
            r = self.rows("SELECT Department, COUNT(*) n FROM Alumni_Master WHERE Status='Approved' GROUP BY Department ORDER BY n DESC")
            return ["Department", "Alumni"], [(x["Department"], x["n"]) for x in r]
        if kind == "Donations by purpose":
            r = self.rows("SELECT Purpose, COUNT(*) c, SUM(Amount) t FROM Donation_Record WHERE Status='Received' GROUP BY Purpose")
            return ["Purpose", "Donations", "Total (Rs.)"], [(x["Purpose"], x["c"], f"{x['t']:,.2f}") for x in r]
        if kind == "Donations by batch":
            r = self.rows("SELECT a.Batch_Year b, COUNT(*) c, SUM(d.Amount) t FROM Donation_Record d JOIN Alumni_Master a "
                          "ON a.Alumni_ID=d.Alumni_ID WHERE d.Status='Received' GROUP BY a.Batch_Year ORDER BY a.Batch_Year DESC")
            return ["Batch", "Donations", "Total (Rs.)"], [(x["b"], x["c"], f"{x['t']:,.2f}") for x in r]
        raise ValidationError("Choose a report type.")

    @staticmethod
    def export_csv(path, headers, rows):
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(headers)
            w.writerows(rows)

    # ------------------------------------------------------------ demo data
    def seed_demo(self):
        """Add demo records without requiring an empty database or duplicating alumni."""
        people = [
            ("Aarav Sen", "aarav.sen@example.com", "9830011111", 2019, "CSE", "TCS", "Systems Engineer", "Kolkata", 1),
            ("Riya Das", "riya.das@example.com", "9830022222", 2020, "IT", "Infosys", "Analyst", "Bengaluru", 1),
            ("Sourav Roy", "sourav.roy@example.com", "9830033333", 2018, "ECE", "Wipro", "Engineer", "Pune", 0),
            ("Priya Nandi", "priya.nandi@example.com", "9830044444", 2021, "CSE", "Accenture", "Developer", "Kolkata", 1),
            ("Kunal Ghosh", "kunal.ghosh@example.com", "9830055555", 2019, "CSE", "Cognizant", "Tester", "Chennai", 0),
            ("Ananya Paul", "ananya.paul@example.com", "9830066666", 2022, "IT", "Capgemini", "Consultant", "Hyderabad", 1),
        ]
        alumni_ids = {}
        added = 0
        for p in people:
            email = p[1].lower()
            existing = self.one("SELECT Alumni_ID FROM Alumni_Master WHERE Email=?", (email,))
            if existing:
                alumni_ids[email] = existing["Alumni_ID"]
                # Demo alumni should be visible in the approved directory.
                self.run("UPDATE Alumni_Master SET Status='Approved' WHERE Alumni_ID=?", (existing["Alumni_ID"],))
                continue
            aid = self.add_alumnus(dict(zip(
                ["Name", "Email", "Phone", "Batch_Year", "Department", "Current_Org",
                 "Designation", "Location", "Mentor_Available"], p), Password="Secure@123"))
            alumni_ids[email] = aid
            added += 1

        pending_email = "debjit.m@example.com"
        pending = self.one("SELECT Alumni_ID FROM Alumni_Master WHERE Email=?", (pending_email,))
        if not pending:
            self.register_alumnus(dict(Name="Debjit Mondal", Email=pending_email, Phone="9830077777",
                                       Batch_Year="2023", Department="CSE", Current_Org="Zoho",
                                       Designation="Trainee", Location="Chennai", Password="Secure@123"))
            added += 1

        # Resolve IDs from the database instead of assuming fixed auto-increment values.
        aarav = alumni_ids["aarav.sen@example.com"]
        riya = alumni_ids["riya.das@example.com"]
        priya = alumni_ids["priya.nandi@example.com"]

        if not self.one("SELECT 1 FROM Event_Master"):
            self.add_event(dict(Title="Annual Alumni Meet", Description="Reunion and networking",
                                Event_Date=str(date.fromordinal(date.today().toordinal() + 30)),
                                Venue="Main Auditorium", Capacity=150))
            self.add_event(dict(Title="Career Talk: Cloud", Description="Talk by alumni",
                                Event_Date=str(date.fromordinal(date.today().toordinal() + 12)),
                                Venue="Seminar Hall", Capacity=60))
        first_event = self.one("SELECT Event_ID FROM Event_Master ORDER BY Event_ID LIMIT 1")
        if first_event:
            for aid, guests in ((aarav, 1), (riya, 0)):
                if not self.one("SELECT 1 FROM Event_Registration WHERE Event_ID=? AND Alumni_ID=?",
                                (first_event["Event_ID"], aid)):
                    self.register_for_event(first_event["Event_ID"], aid, guests)

        if not self.one("SELECT 1 FROM Job_Posting"):
            self.add_job(aarav, dict(Company="TCS", Job_Title="Graduate Trainee",
                                     Description="Freshers hiring", Location="Kolkata",
                                     Last_Date=str(date.fromordinal(date.today().toordinal() + 20))))
            self.add_job(priya, dict(Company="Accenture", Job_Title="Java Developer",
                                     Description="0-2 years", Location="Remote",
                                     Last_Date=str(date.fromordinal(date.today().toordinal() + 15))))
        if not self.one("SELECT 1 FROM Donation_Record"):
            self.add_donation(aarav, 5000, "Scholarship Fund")
            self.add_donation(riya, 2500, "Infrastructure")
            self.add_donation(priya, 1000, "General")
        if not self.one("SELECT 1 FROM Notice_Board"):
            self.add_notice("Welcome", "Welcome to the Alumni Management System of our college.")
            self.add_notice("Annual Meet Registration Open", "Alumni can now register for the Annual Alumni Meet.")
        if not self.one("SELECT 1 FROM Mentorship"):
            self.add_mentorship("Rahul Jana", "Web development", aarav)
        if not self.one("SELECT 1 FROM Feedback"):
            self.add_feedback(riya, "Alumni portal", "A good initiative to stay connected.", 5)
        return added
