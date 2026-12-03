"""
Alumni Management System (AMS) - Front-end (Tkinter GUI)
Run:  python main.py        Back-end: database.py (SQLite)
"""
import functools
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog, filedialog

from database import Database, ValidationError, PURPOSES, DEPARTMENTS

BG, SIDEBAR, ACCENT = "#F4F6FA", "#1F3A5F", "#2F5597"
ADMIN_DESIGNATIONS = ["Teacher / Faculty", "Alumni Cell Staff", "Head of Department", "Placement Officer", "Administrator"]


def guard(fn):
    """Show validation errors from the back-end in a message box."""
    @functools.wraps(fn)
    def wrapper(*a, **k):
        try:
            return fn(*a, **k)
        except ValidationError as e:
            messagebox.showerror("Error", str(e))
    return wrapper


# ====================================================================== widgets
class Table(ttk.Frame):
    """Scrollable table. columns = [(key, heading, width), ...]"""

    def __init__(self, parent, columns, height=14):
        super().__init__(parent)
        self.cols = [c[0] for c in columns]
        self.tree = ttk.Treeview(self, columns=self.cols, show="headings", height=height, selectmode="browse")
        for key, head, width in columns:
            self.tree.heading(key, text=head)
            self.tree.column(key, width=width, anchor="w")
        sb = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

    def load(self, rows, id_key):
        self.tree.delete(*self.tree.get_children())
        for r in rows:
            self.tree.insert("", "end", iid=str(r[id_key]),
                             values=["" if r.get(k) is None else r.get(k) for k in self.cols])

    def selected(self):
        sel = self.tree.selection()
        return int(sel[0]) if sel else None


class Form(tk.Toplevel):
    """Pop-up form. fields = [(key, label, kind, options)], kind: entry|password|combo|text|check"""

    def __init__(self, master, title, fields, on_submit, initial=None, button="Save"):
        super().__init__(master)
        self.title(title)
        self.resizable(False, False)
        self.on_submit = on_submit
        self.items = {}
        initial = initial or {}
        frm = ttk.Frame(self, padding=16)
        frm.pack()
        for i, (key, label, kind, opts) in enumerate(fields):
            ttk.Label(frm, text=label).grid(row=i, column=0, sticky="nw", pady=4, padx=(0, 10))
            val = initial.get(key)
            if kind == "combo":
                var = tk.StringVar(value=str(val) if val not in (None, "") else (opts[0] if opts else ""))
                w = ttk.Combobox(frm, textvariable=var, values=opts, state="readonly", width=30)
            elif kind == "check":
                var = tk.IntVar(value=int(val or 0))
                w = ttk.Checkbutton(frm, variable=var)
            elif kind == "text":
                var = None
                w = tk.Text(frm, width=33, height=5)
                w.insert("1.0", val or "")
            else:
                var = tk.StringVar(value="" if val is None else str(val))
                w = ttk.Entry(frm, textvariable=var, width=33, show="*" if kind == "password" else "")
            w.grid(row=i, column=1, pady=4, sticky="w")
            self.items[key] = (kind, var, w)
        ttk.Button(frm, text=button, command=self.submit).grid(row=len(fields), column=0, columnspan=2, pady=(12, 0))
        self.transient(master.winfo_toplevel())
        try:
            self.grab_set()
        except tk.TclError:
            pass

    def values(self):
        out = {}
        for key, (kind, var, w) in self.items.items():
            out[key] = w.get("1.0", "end").strip() if kind == "text" else var.get()
        return out

    def submit(self):
        try:
            self.on_submit(self.values())
        except ValidationError as e:
            messagebox.showerror("Cannot save", str(e), parent=self)
            return
        self.destroy()


class Page(ttk.Frame):
    """Base class of every screen."""
    title = ""

    def __init__(self, parent, app):
        super().__init__(parent, padding=14)
        self.app, self.db, self.user = app, app.db, app.user
        ttk.Label(self, text=self.title, style="H1.TLabel").pack(anchor="w", pady=(0, 8))
        self.build()
        self.refresh()

    def toolbar(self, buttons):
        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=6)
        for text, cmd in buttons:
            ttk.Button(bar, text=text, command=cmd).pack(side="left", padx=(0, 6))
        return bar

    def pick(self, table):
        row_id = table.selected()
        if row_id is None:
            messagebox.showinfo("Select a row", "Please select a row in the table first.")
        return row_id

    def build(self):
        pass

    def refresh(self):
        pass


# ============================================================== admin screens
class DashboardPage(Page):
    title = "Dashboard"

    def build(self):
        self.cards = ttk.Frame(self)
        self.cards.pack(fill="x", pady=10)
        self.toolbar([("Refresh", self.refresh), ("Load Sample Data", self.sample)])
        ttk.Label(self, text="Use the menu on the left to manage alumni, events, jobs, donations, notices and reports.",
                  wraplength=700).pack(anchor="w", pady=12)

    def refresh(self):
        for w in self.cards.winfo_children():
            w.destroy()
        for i, (k, v) in enumerate(self.db.dashboard().items()):
            card = tk.Frame(self.cards, bg="white", highlightbackground="#C9D3E3", highlightthickness=1, padx=18, pady=12)
            card.grid(row=0, column=i, padx=6, sticky="nsew")
            tk.Label(card, text=str(v), bg="white", fg=ACCENT, font=("Segoe UI", 20, "bold")).pack()
            tk.Label(card, text=k, bg="white", fg="#444").pack()

    @guard
    def sample(self):
        if messagebox.askyesno("Sample data", "Add the demo alumni, events, jobs and donations? Existing records will be kept and duplicate demo alumni will be skipped."):
            added = self.db.seed_demo()
            self.refresh()
            messagebox.showinfo("Done", f"Demo data checked. {added} new alumni record(s) added. Sample alumni password: Secure@123")


class RegistrationsPage(Page):
    title = "Registration Approvals"

    def build(self):
        self.table = Table(self, [("Alumni_ID", "ID", 60), ("Name", "Name", 160), ("Email", "Email", 220),
                                  ("Batch_Year", "Batch", 70), ("Department", "Dept", 80), ("Current_Org", "Organisation", 160)])
        self.toolbar([("Approve", self.approve), ("Reject", self.reject), ("Refresh", self.refresh)])
        self.table.pack(fill="both", expand=True)

    def refresh(self):
        self.table.load(self.db.pending_registrations(), "Alumni_ID")

    @guard
    def approve(self):
        i = self.pick(self.table)
        if i:
            self.db.decide_registration(i, "Approved", "Approved by administrator")
            self.refresh()
            messagebox.showinfo("Approved", "Registration approved. The alumnus can now log in.")

    @guard
    def reject(self):
        i = self.pick(self.table)
        if i:
            remarks = simpledialog.askstring("Reject", "Reason (optional):", parent=self)
            if remarks is None:
                return
            self.db.decide_registration(i, "Rejected", remarks)
            self.refresh()


class AlumniPage(Page):
    title = "Alumni Directory (records and search)"
    FIELDS = [("Name", "Name", "entry", None), ("Email", "Email", "entry", None), ("Phone", "Phone (10 digits)", "entry", None),
              ("Batch_Year", "Batch year", "entry", None), ("Department", "Department", "combo", DEPARTMENTS),
              ("Current_Org", "Current organisation", "entry", None), ("Designation", "Designation", "entry", None),
              ("Location", "City / location", "entry", None), ("Mentor_Available", "Available as mentor", "check", None)]

    def build(self):
        box = ttk.LabelFrame(self, text="Search / filter", padding=8)
        box.pack(fill="x")
        self.f = {}
        for i, (k, label) in enumerate([("kw", "Name / email / ID"), ("batch", "Batch"), ("dept", "Department"),
                                         ("company", "Company"), ("city", "City")]):
            ttk.Label(box, text=label).grid(row=0, column=i * 2, padx=(0, 4))
            self.f[k] = tk.StringVar()
            ttk.Entry(box, textvariable=self.f[k], width=14).grid(row=0, column=i * 2 + 1, padx=(0, 10))
        ttk.Button(box, text="Search", command=self.refresh).grid(row=0, column=10, padx=4)
        ttk.Button(box, text="Clear", command=self.clear).grid(row=0, column=11)
        self.table = Table(self, [("Alumni_ID", "ID", 50), ("Name", "Name", 130), ("Email", "Email", 170), ("Phone", "Phone", 90),
                                  ("Batch_Year", "Batch", 55), ("Department", "Dept", 55), ("Current_Org", "Organisation", 110),
                                  ("Designation", "Designation", 110), ("Location", "City", 80), ("Mentor", "Mentor", 55)])
        self.toolbar([("Add Alumnus", self.add), ("Edit", self.edit), ("Delete", self.delete), ("Export CSV", self.export)])
        self.table.pack(fill="both", expand=True)
        self.rows = []

    def clear(self):
        for v in self.f.values():
            v.set("")
        self.refresh()

    @guard
    def refresh(self):
        self.rows = self.db.search_alumni(self.f["kw"].get(), self.f["batch"].get(), self.f["dept"].get(),
                                          self.f["company"].get(), self.f["city"].get())
        for r in self.rows:
            r["Mentor"] = "Yes" if r["Mentor_Available"] else "No"
        self.table.load(self.rows, "Alumni_ID")

    def add(self):
        fields = self.FIELDS + [("Password", "Password (default Welcome@123)", "password", None)]
        Form(self, "Add alumnus", fields, lambda d: (self.db.add_alumnus(d), self.refresh()))

    def edit(self):
        i = self.pick(self.table)
        if i:
            Form(self, "Edit alumnus", self.FIELDS, lambda d: (self.db.update_alumnus(i, d), self.refresh()),
                 initial=self.db.get_alumnus(i))

    @guard
    def delete(self):
        i = self.pick(self.table)
        if i and messagebox.askyesno("Delete", "Delete this alumnus record permanently?"):
            self.db.delete_alumnus(i)
            self.refresh()

    def export(self):
        if not self.rows:
            messagebox.showinfo("Export", "No records to export.")
            return
        path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV file", "*.csv")], initialfile="alumni.csv")
        if path:
            keys = ["Alumni_ID", "Name", "Email", "Phone", "Batch_Year", "Department", "Current_Org", "Designation", "Location"]
            self.db.export_csv(path, keys, [[r[k] for k in keys] for r in self.rows])
            messagebox.showinfo("Export", "Saved to " + path)


class EventsPage(Page):
    title = "Event Management"
    FIELDS = [("Title", "Title", "entry", None), ("Description", "Description", "text", None),
              ("Event_Date", "Date (YYYY-MM-DD)", "entry", None), ("Venue", "Venue", "entry", None),
              ("Capacity", "Capacity", "entry", None)]

    def build(self):
        self.table = Table(self, [("Event_ID", "ID", 50), ("Title", "Title", 200), ("Event_Date", "Date", 100),
                                  ("Venue", "Venue", 160), ("Capacity", "Capacity", 70), ("Registered", "Registered", 80),
                                  ("Booked", "Seats booked", 90)])
        self.toolbar([("Create Event", self.add), ("Edit", self.edit), ("Delete", self.delete), ("Attendees", self.attendees)])
        self.table.pack(fill="both", expand=True)

    def refresh(self):
        self.rows = {r["Event_ID"]: r for r in self.db.list_events()}
        self.table.load(list(self.rows.values()), "Event_ID")

    def add(self):
        Form(self, "Create event", self.FIELDS, lambda d: (self.db.add_event(d), self.refresh()))

    def edit(self):
        i = self.pick(self.table)
        if i:
            Form(self, "Edit event", self.FIELDS, lambda d: (self.db.update_event(i, d), self.refresh()), initial=self.rows[i])

    def delete(self):
        i = self.pick(self.table)
        if i and messagebox.askyesno("Delete", "Delete this event and its registrations?"):
            self.db.delete_event(i)
            self.refresh()

    def attendees(self):
        i = self.pick(self.table)
        if not i:
            return
        win = tk.Toplevel(self)
        win.title("Attendees - " + self.rows[i]["Title"])
        t = Table(win, [("Reg_ID", "Reg", 50), ("Alumni_ID", "Alumni ID", 80), ("Name", "Name", 170),
                        ("Batch_Year", "Batch", 60), ("Guest_Count", "Guests", 60), ("AttendedText", "Attended", 80)], height=10)
        info = ttk.Label(win)

        def load():
            rows = self.db.attendees(i)
            for r in rows:
                r["AttendedText"] = "Yes" if r["Attended"] else "No"
            t.load(rows, "Reg_ID")
            info.config(text=f"Registered: {len(rows)}    Attended: {sum(r['Attended'] for r in rows)}")

        def toggle():
            r = t.selected()
            if r:
                self.db.toggle_attendance(r)
                load()
                self.refresh()

        t.pack(padx=10, pady=10, fill="both", expand=True)
        info.pack()
        ttk.Button(win, text="Mark / unmark attended", command=toggle).pack(pady=8)
        load()


class JobsPage(Page):
    title = "Job and Referral Postings"
    FIELDS = [("Company", "Company", "entry", None), ("Job_Title", "Job title", "entry", None),
              ("Description", "Description", "text", None), ("Location", "Location", "entry", None),
              ("Last_Date", "Last date (YYYY-MM-DD)", "entry", None)]

    def build(self):
        bar = ttk.Frame(self)
        bar.pack(fill="x")
        self.q = tk.StringVar()
        ttk.Label(bar, text="Company / location:").pack(side="left")
        ttk.Entry(bar, textvariable=self.q, width=20).pack(side="left", padx=6)
        ttk.Button(bar, text="Search", command=self.refresh).pack(side="left")
        self.table = Table(self, [("Job_ID", "ID", 50), ("Company", "Company", 140), ("Job_Title", "Job title", 180),
                                  ("Location", "Location", 120), ("Last_Date", "Last date", 100), ("Posted_By", "Posted by", 140)])
        self.toolbar([("Post Job", self.post), ("Close Job", self.close)])
        self.table.pack(fill="both", expand=True)

    def refresh(self):
        self.rows = {r["Job_ID"]: r for r in self.db.list_jobs(True, self.q.get())}
        self.table.load(list(self.rows.values()), "Job_ID")

    def post(self):
        if self.user["role"] == "admin":
            fields = [("Alumni_ID", "Posted by (Alumni ID)", "entry", None)] + self.FIELDS
            Form(self, "Post job", fields, lambda d: (self.db.add_job(d["Alumni_ID"], d), self.refresh()))
        else:
            Form(self, "Post job", self.FIELDS, lambda d: (self.db.add_job(self.user["id"], d), self.refresh()))

    def close(self):
        i = self.pick(self.table)
        if not i:
            return
        if self.user["role"] == "alumni" and self.rows[i]["Alumni_ID"] != self.user["id"]:
            messagebox.showerror("Not allowed", "You can close only the jobs posted by you.")
            return
        self.db.close_job(i)
        self.refresh()


def receipt_text(r):
    return (f"DONATION RECEIPT\n\nReceipt No : {r['Receipt_No']}\nAlumni ID  : {r['Alumni_ID']}\n"
            f"Amount     : Rs. {r['Amount']:,.2f}\nPurpose    : {r['Purpose']}\nDate       : {r['Donation_Date']}\n\n"
            "Thank you for supporting the institution.")


class DonationsPage(Page):
    title = "Donation and Fund Tracking"

    def build(self):
        self.table = Table(self, [("Donation_ID", "ID", 50), ("Name", "Alumnus", 140), ("Alumni_ID", "Alumni ID", 70),
                                  ("Amount", "Amount (Rs.)", 100), ("Purpose", "Purpose", 130), ("Donation_Date", "Date", 90),
                                  ("Receipt_No", "Receipt", 110), ("Status", "Status", 80)])
        self.toolbar([("Record Donation", self.add), ("Cancel Donation", self.cancel), ("Totals", self.totals)])
        self.table.pack(fill="both", expand=True)

    def refresh(self):
        self.table.load(self.db.list_donations(), "Donation_ID")

    def add(self):
        def save(d):
            r = self.db.add_donation(d["Alumni_ID"], d["Amount"], d["Purpose"])
            self.refresh()
            messagebox.showinfo("Receipt", receipt_text(r))
        Form(self, "Record donation", [("Alumni_ID", "Alumni ID", "entry", None), ("Amount", "Amount (Rs.)", "entry", None),
                                       ("Purpose", "Purpose", "combo", PURPOSES)], save)

    @guard
    def cancel(self):
        i = self.pick(self.table)
        if i:
            reason = simpledialog.askstring("Cancel donation", "Reason for cancellation:", parent=self)
            if reason is not None:
                self.db.cancel_donation(i, reason)
                self.refresh()

    def totals(self):
        text = f"Total received: Rs. {self.db.donation_total():,.2f}\n\n"
        for kind in ("Donations by purpose", "Donations by batch"):
            h, rows = self.db.report(kind)
            text += kind + "\n" + "\n".join(f"  {r[0]}:  {r[2]}  ({r[1]} donations)" for r in rows) + "\n\n"
        messagebox.showinfo("Donation totals", text)


class NoticesPage(Page):
    title = "Announcements and Notices"

    def build(self):
        self.admin = self.user["role"] == "admin"
        cols = [("Notice_ID", "ID", 50), ("Title", "Title", 220), ("Publish_Date", "Date", 100), ("Content", "Message", 420)]
        if self.admin:
            cols.append(("Status", "Status", 80))
        self.table = Table(self, cols)
        if self.admin:
            self.toolbar([("New Notice", self.add), ("Archive", self.archive), ("Delete", self.delete)])
        self.table.pack(fill="both", expand=True)

    def refresh(self):
        self.table.load(self.db.list_notices(include_archived=self.admin), "Notice_ID")

    def add(self):
        Form(self, "New notice", [("Title", "Title", "entry", None), ("Content", "Message", "text", None)],
             lambda d: (self.db.add_notice(d["Title"], d["Content"]), self.refresh()), button="Publish")

    def archive(self):
        i = self.pick(self.table)
        if i:
            self.db.archive_notice(i)
            self.refresh()

    def delete(self):
        i = self.pick(self.table)
        if i and messagebox.askyesno("Delete", "Delete this notice?"):
            self.db.delete_notice(i)
            self.refresh()


class MentorshipPage(Page):
    title = "Mentorship and Feedback"

    def build(self):
        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True)
        a, b = ttk.Frame(nb, padding=8), ttk.Frame(nb, padding=8)
        nb.add(a, text="Mentorship requests")
        nb.add(b, text="Feedback")
        self.mt = Table(a, [("Request_ID", "ID", 50), ("Requester_Name", "Requester", 160), ("Interest_Area", "Area", 160),
                            ("Mentor", "Mentor", 140), ("Status", "Status", 90), ("Created_On", "Date", 90)], height=12)
        bar = ttk.Frame(a)
        bar.pack(fill="x", pady=4)
        ttk.Button(bar, text="Add Request", command=self.add_request).pack(side="left", padx=(0, 6))
        ttk.Button(bar, text="Update Status", command=self.set_status).pack(side="left")
        self.mt.pack(fill="both", expand=True)
        self.ft = Table(b, [("Feedback_ID", "ID", 50), ("Name", "Alumnus", 140), ("Subject", "Subject", 160),
                            ("Rating", "Rating", 60), ("Given_On", "Date", 90), ("Message", "Message", 300)], height=12)
        self.avg = ttk.Label(b)
        self.avg.pack(anchor="w", pady=4)
        self.ft.pack(fill="both", expand=True)

    def refresh(self):
        self.mt.load(self.db.list_mentorship(), "Request_ID")
        self.ft.load(self.db.list_feedback(), "Feedback_ID")
        self.avg.config(text=f"Average rating: {self.db.average_rating()} / 5")

    def add_request(self):
        mentors = [f"{m['Alumni_ID']} - {m['Name']}" for m in self.db.list_mentors()]
        if not mentors:
            messagebox.showinfo("No mentors", "No alumnus is available as a mentor yet.")
            return
        Form(self, "New mentorship request", [("Requester_Name", "Requester name", "entry", None),
                                              ("Interest_Area", "Area of interest", "entry", None),
                                              ("Mentor", "Mentor", "combo", mentors)],
             lambda d: (self.db.add_mentorship(d["Requester_Name"], d["Interest_Area"], d["Mentor"].split(" - ")[0]),
                        self.refresh()))

    def set_status(self):
        i = self.pick(self.mt)
        if i:
            Form(self, "Update status", [("Status", "Status", "combo", ["Pending", "Accepted", "Completed"])],
                 lambda d: (self.db.set_mentorship_status(i, d["Status"]), self.refresh()), button="Update")


class ReportsPage(Page):
    title = "Reports"
    KINDS = ["Alumni by batch", "Alumni by department", "Donations by purpose", "Donations by batch"]

    def build(self):
        bar = ttk.Frame(self)
        bar.pack(fill="x")
        self.kind = tk.StringVar(value=self.KINDS[0])
        ttk.Combobox(bar, textvariable=self.kind, values=self.KINDS, state="readonly", width=28).pack(side="left")
        ttk.Button(bar, text="Generate", command=self.generate).pack(side="left", padx=6)
        ttk.Button(bar, text="Export CSV", command=self.export).pack(side="left")
        self.holder = ttk.Frame(self)
        self.holder.pack(fill="both", expand=True, pady=8)
        self.data = None

    def refresh(self):
        self.generate()

    @guard
    def generate(self):
        headers, rows = self.db.report(self.kind.get())
        self.data = (headers, rows)
        for w in self.holder.winfo_children():
            w.destroy()
        cols = [(f"c{i}", h, 160) for i, h in enumerate(headers)]
        t = Table(self.holder, cols)
        t.tree.delete(*t.tree.get_children())
        for r in rows:
            t.tree.insert("", "end", values=list(r))
        t.pack(fill="both", expand=True)
        if not rows:
            ttk.Label(self.holder, text="No data available for this report.").pack()

    def export(self):
        if not self.data or not self.data[1]:
            messagebox.showinfo("Export", "No data to export.")
            return
        path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV file", "*.csv")], initialfile="report.csv")
        if path:
            self.db.export_csv(path, self.data[0], self.data[1])
            messagebox.showinfo("Export", "Saved to " + path)


# ============================================================== alumni screens
class ProfilePage(Page):
    title = "My Profile"

    def build(self):
        self.row = self.db.get_alumnus(self.user["id"])
        frm = ttk.Frame(self)
        frm.pack(anchor="w")
        for i, (k, label) in enumerate([("Name", "Name"), ("Email", "Email"), ("Batch_Year", "Batch"), ("Department", "Department"),
                                        ("Status", "Status")]):
            ttk.Label(frm, text=label + ":").grid(row=i, column=0, sticky="w", pady=3, padx=(0, 12))
            ttk.Label(frm, text=str(self.row[k]), font=("Segoe UI", 10, "bold")).grid(row=i, column=1, sticky="w")
        self.v = {}
        for j, (k, label) in enumerate([("Phone", "Phone"), ("Current_Org", "Current organisation"),
                                        ("Designation", "Designation"), ("Location", "City / location")], start=5):
            ttk.Label(frm, text=label + ":").grid(row=j, column=0, sticky="w", pady=3, padx=(0, 12))
            self.v[k] = tk.StringVar(value=self.row[k] or "")
            ttk.Entry(frm, textvariable=self.v[k], width=34).grid(row=j, column=1, sticky="w")
        self.mentor = tk.IntVar(value=self.row["Mentor_Available"])
        ttk.Checkbutton(frm, text="I am available as a mentor", variable=self.mentor).grid(row=9, column=1, sticky="w", pady=6)
        ttk.Button(frm, text="Save Changes", command=self.save).grid(row=10, column=1, sticky="w", pady=8)

    @guard
    def save(self):
        d = {k: v.get() for k, v in self.v.items()}
        d["Mentor_Available"] = self.mentor.get()
        self.db.update_profile(self.user["id"], d)
        messagebox.showinfo("Saved", "Profile updated.")


class AlumniEventsPage(Page):
    title = "Upcoming Events"

    def build(self):
        self.table = Table(self, [("Event_ID", "ID", 50), ("Title", "Title", 200), ("Event_Date", "Date", 100),
                                  ("Venue", "Venue", 150), ("Left", "Seats left", 80), ("Mine", "Registered", 80)])
        self.toolbar([("Register for Selected Event", self.register_event)])
        self.table.pack(fill="both", expand=True)

    def refresh(self):
        mine = self.db.my_event_ids(self.user["id"])
        rows = self.db.list_events(upcoming_only=True)
        for r in rows:
            r["Left"] = max(r["Capacity"] - r["Booked"], 0)
            r["Mine"] = "Yes" if r["Event_ID"] in mine else ""
        self.table.load(rows, "Event_ID")

    @guard
    def register_event(self):
        i = self.pick(self.table)
        if i:
            guests = simpledialog.askinteger("Guests", "Number of guests coming with you (0 for none):",
                                             parent=self, minvalue=0, maxvalue=10, initialvalue=0)
            if guests is not None:
                self.db.register_for_event(i, self.user["id"], guests)
                self.refresh()
                messagebox.showinfo("Registered", "You are registered for the event.")


class DonatePage(Page):
    title = "Make a Donation"

    def build(self):
        frm = ttk.Frame(self)
        frm.pack(anchor="w", pady=6)
        self.amount, self.purpose = tk.StringVar(), tk.StringVar(value=PURPOSES[0])
        ttk.Label(frm, text="Amount (Rs.):").grid(row=0, column=0, padx=(0, 8), pady=4)
        ttk.Entry(frm, textvariable=self.amount, width=16).grid(row=0, column=1)
        ttk.Label(frm, text="Purpose:").grid(row=0, column=2, padx=(16, 8))
        ttk.Combobox(frm, textvariable=self.purpose, values=PURPOSES, state="readonly", width=18).grid(row=0, column=3)
        ttk.Button(frm, text="Donate", command=self.donate).grid(row=0, column=4, padx=14)
        ttk.Label(self, text="My donations", font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(14, 4))
        self.table = Table(self, [("Donation_ID", "ID", 50), ("Amount", "Amount (Rs.)", 110), ("Purpose", "Purpose", 150),
                                  ("Donation_Date", "Date", 100), ("Receipt_No", "Receipt", 120), ("Status", "Status", 90)], height=10)
        self.table.pack(fill="both", expand=True)

    def refresh(self):
        self.table.load(self.db.list_donations(self.user["id"]), "Donation_ID")

    @guard
    def donate(self):
        r = self.db.add_donation(self.user["id"], self.amount.get(), self.purpose.get())
        self.amount.set("")
        self.refresh()
        messagebox.showinfo("Receipt", receipt_text(r))


class SupportPage(Page):
    title = "Feedback and Mentorship"

    def build(self):
        self.toolbar([("Give Feedback", self.feedback), ("Request a Mentor", self.request)])
        ttk.Label(self, text="Alumni available as mentors", font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(10, 4))
        self.table = Table(self, [("Alumni_ID", "ID", 50), ("Name", "Name", 160), ("Current_Org", "Organisation", 160),
                                  ("Designation", "Designation", 160)], height=10)
        self.table.pack(fill="both", expand=True)

    def refresh(self):
        self.table.load(self.db.list_mentors(), "Alumni_ID")

    def feedback(self):
        def save(d):
            self.db.add_feedback(self.user["id"], d["Subject"], d["Message"], d["Rating"])
            messagebox.showinfo("Thank you", "Your feedback was submitted.")
        Form(self, "Give feedback", [("Subject", "Subject", "entry", None), ("Message", "Message", "text", None),
                                     ("Rating", "Rating (1-5)", "combo", ["5", "4", "3", "2", "1"])], save, button="Submit")

    def request(self):
        mentors = [f"{m['Alumni_ID']} - {m['Name']}" for m in self.db.list_mentors()]
        if not mentors:
            messagebox.showinfo("No mentors", "No alumnus is available as a mentor yet.")
            return

        def save(d):
            self.db.add_mentorship(self.user["name"], d["Interest_Area"], d["Mentor"].split(" - ")[0])
            messagebox.showinfo("Sent", "Your mentorship request was recorded.")
        Form(self, "Request a mentor", [("Interest_Area", "Area of interest", "entry", None),
                                        ("Mentor", "Mentor", "combo", mentors)], save, button="Send")


# ==================================================================== login
class LoginScreen(ttk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, padding=30)
        self.app, self.db = app, app.db
        ttk.Label(self, text="Alumni Management System", style="H1.TLabel").pack()
        ttk.Label(self, text="Stay connected with your college").pack(pady=(0, 14))
        nb = ttk.Notebook(self)
        nb.pack()
        self.build_login(nb)
        self.build_alumni_reg(nb)
        self.build_admin_reg(nb)

    def entry(self, frm, row, label, show=""):
        self.last_label = ttk.Label(frm, text=label)
        self.last_label.grid(row=row, column=0, sticky="w", pady=4, padx=(0, 12))
        v = tk.StringVar()
        ttk.Entry(frm, textvariable=v, width=32, show=show).grid(row=row, column=1, pady=4)
        return v

    def build_login(self, nb):
        f = ttk.Frame(nb, padding=20)
        nb.add(f, text="  Login  ")
        self.role = tk.StringVar(value="alumni")
        r = ttk.Frame(f)
        r.grid(row=0, column=0, columnspan=2, pady=(0, 8))
        ttk.Radiobutton(r, text="Alumnus", variable=self.role, value="alumni",
                        command=self.update_label).pack(side="left", padx=8)
        ttk.Radiobutton(r, text="Administrator", variable=self.role, value="admin",
                        command=self.update_label).pack(side="left", padx=8)
        self.ident = self.entry(f, 1, "Email")
        self.ident_label = self.last_label
        self.pw = self.entry(f, 2, "Password", "*")
        ttk.Button(f, text="Login", command=self.login).grid(row=3, column=0, columnspan=2, pady=12)
        for w in f.winfo_children():
            w.bind("<Return>", lambda e: self.login())

    def update_label(self):
        self.ident_label.config(text="Email" if self.role.get() == "alumni" else "Username")
        self.ident.set("")

    @guard
    def login(self):
        if self.role.get() == "admin":
            user = self.db.login_admin(self.ident.get(), self.pw.get())
        else:
            user = self.db.login_alumnus(self.ident.get(), self.pw.get())
        self.app.show_main(user)

    def build_alumni_reg(self, nb):
        f = ttk.Frame(nb, padding=20)
        nb.add(f, text="  Alumni Registration  ")
        self.reg = {}
        for i, (k, label, show) in enumerate([("Name", "Full name (letters only)", ""), ("Email", "Email", ""),
                                               ("Phone", "Mobile (10 digits)", ""), ("Batch_Year", "Batch (passing year)", ""),
                                               ("Department", "Department", ""), ("Current_Org", "Current organisation", ""),
                                               ("Designation", "Designation", ""), ("Location", "City", ""),
                                               ("Password", "Password", "*")]):
            if k == "Department":
                ttk.Label(f, text=label).grid(row=i, column=0, sticky="w", pady=4, padx=(0, 12))
                self.reg[k] = tk.StringVar()
                ttk.Combobox(f, textvariable=self.reg[k], values=DEPARTMENTS, state="readonly",
                             width=29).grid(row=i, column=1, pady=4, sticky="w")
            else:
                self.reg[k] = self.entry(f, i, label, show)
        ttk.Label(f, text="Password: 8-30 characters with letters and digits, no spaces",
                  foreground="#666666").grid(row=9, column=0, columnspan=2, pady=(6, 0))
        ttk.Button(f, text="Register", command=self.register_alumnus).grid(row=10, column=0, columnspan=2, pady=10)

    @guard
    def register_alumnus(self):
        self.db.register_alumnus({k: v.get() for k, v in self.reg.items()})
        for v in self.reg.values():
            v.set("")
        messagebox.showinfo("Registered", "Registration submitted.\nYou can log in after the administrator approves it.")

    def build_admin_reg(self, nb):
        f = ttk.Frame(nb, padding=20)
        nb.add(f, text="  Admin Registration  ")
        self.aname = self.entry(f, 0, "Name")
        ttk.Label(f, text="Designation").grid(row=1, column=0, sticky="w", pady=4, padx=(0, 12))
        self.adesig = tk.StringVar(value=ADMIN_DESIGNATIONS[0])
        ttk.Combobox(f, textvariable=self.adesig, values=ADMIN_DESIGNATIONS, state="readonly", width=29).grid(row=1, column=1, pady=4)
        self.auser = self.entry(f, 2, "Username")
        self.apw = self.entry(f, 3, "Password", "*")
        self.acode = self.entry(f, 4, "Admin access code", "*")
        ttk.Button(f, text="Register Administrator", command=self.register_admin).grid(row=5, column=0, columnspan=2, pady=10)

    @guard
    def register_admin(self):
        self.db.register_admin(self.aname.get(), self.auser.get(), self.apw.get(), self.acode.get(), self.adesig.get())
        for v in (self.aname, self.auser, self.apw, self.acode):
            v.set("")
        messagebox.showinfo("Registered", "Administrator account created. You can now log in.")


# ===================================================================== app
ADMIN_MENU = [("Dashboard", DashboardPage), ("Registrations", RegistrationsPage), ("Alumni Directory", AlumniPage),
              ("Events", EventsPage), ("Job Board", JobsPage), ("Donations", DonationsPage), ("Notices", NoticesPage),
              ("Mentorship & Feedback", MentorshipPage), ("Reports", ReportsPage)]
ALUMNI_MENU = [("My Profile", ProfilePage), ("Events", AlumniEventsPage), ("Donate", DonatePage), ("Job Board", JobsPage),
               ("Notices", NoticesPage), ("Feedback & Mentorship", SupportPage)]


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Alumni Management System")
        self.geometry("1150x700")
        self.minsize(1000, 620)
        self.configure(bg=BG)
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("TFrame", background=BG)
        style.configure("TLabel", background=BG, font=("Segoe UI", 10))
        style.configure("TLabelframe", background=BG)
        style.configure("TLabelframe.Label", background=BG)
        style.configure("TCheckbutton", background=BG)
        style.configure("TRadiobutton", background=BG)
        style.configure("H1.TLabel", font=("Segoe UI", 18, "bold"), foreground=ACCENT)
        style.configure("TButton", font=("Segoe UI", 10), padding=5)
        style.configure("Treeview", rowheight=24, font=("Segoe UI", 10))
        style.configure("Treeview.Heading", font=("Segoe UI", 10, "bold"))
        try:
            self.db = Database()
        except Exception as e:
            messagebox.showerror("Database error", f"Could not open the database:\n{e}")
            raise SystemExit
        self.user = None
        self.holder = None
        self.protocol("WM_DELETE_WINDOW", self.quit_app)
        self.show_login()

    def quit_app(self):
        self.db.conn.close()
        self.destroy()

    def clear(self):
        if self.holder is not None:
            self.holder.destroy()
        self.holder = ttk.Frame(self)
        self.holder.pack(fill="both", expand=True)

    def show_login(self):
        self.user = None
        self.clear()
        LoginScreen(self.holder, self).pack(expand=True)

    def show_main(self, user):
        self.user = user
        self.clear()
        side = tk.Frame(self.holder, bg=SIDEBAR, width=210)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        tk.Label(side, text="AMS", bg=SIDEBAR, fg="white", font=("Segoe UI", 20, "bold")).pack(pady=(18, 2))
        tk.Label(side, text=f"{user['name']}\n({user.get('designation', 'Administrator') if user['role'] == 'admin' else 'Alumnus'})",
                 bg=SIDEBAR, fg="#C9D3E3").pack(pady=(0, 14))
        self.content = ttk.Frame(self.holder)
        self.content.pack(side="left", fill="both", expand=True)
        self.current = None
        menu = ADMIN_MENU if user["role"] == "admin" else ALUMNI_MENU
        for text, page in menu:
            tk.Button(side, text=text, anchor="w", padx=18, pady=7, bg=SIDEBAR, fg="white", relief="flat", bd=0,
                      activebackground=ACCENT, activeforeground="white", cursor="hand2",
                      command=lambda p=page: self.show_page(p)).pack(fill="x")
        tk.Button(side, text="Logout", anchor="w", padx=18, pady=7, bg="#7A2E2E", fg="white", relief="flat", bd=0,
                  command=self.show_login).pack(side="bottom", fill="x", pady=10)
        self.show_page(menu[0][1])

    def show_page(self, page_cls):
        if self.current is not None:
            self.current.destroy()
        self.current = page_cls(self.content, self)
        self.current.pack(fill="both", expand=True)


if __name__ == "__main__":
    App().mainloop()
