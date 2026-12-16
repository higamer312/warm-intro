"""Local storage. Everything stays in one SQLite file on the student's computer."""

import csv
import io
import json
import os
import sqlite3
from datetime import date, timedelta
from pathlib import Path

STATUSES = ("new", "drafted", "sent", "followed_up", "replied", "declined", "no_reply", "do_not_contact")
OPENING_STATUSES = ("saved", "applied", "interview", "offer", "rejected", "withdrawn")
TEXT_FIELDS = ("name", "email", "role", "company", "school", "source", "location")


def data_dir() -> Path:
    path = Path(os.environ.get("WARM_INTRO_HOME", Path.home() / ".warm-intro"))
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    return path


class Store:
    def __init__(self, path: Path | str | None = None):
        self.db = sqlite3.connect(path or data_dir() / "warm_intro.db", check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(
            """
            CREATE TABLE IF NOT EXISTS contacts (
              id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT, role TEXT, company TEXT,
              school TEXT, source TEXT, grad_year INTEGER, affiliations TEXT,
              mentor INTEGER, connected INTEGER, status TEXT NOT NULL DEFAULT 'new',
              location TEXT NOT NULL DEFAULT '');
            CREATE TABLE IF NOT EXISTS drafts (
              id INTEGER PRIMARY KEY, contact_id INTEGER NOT NULL REFERENCES contacts(id),
              subject TEXT NOT NULL, body TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS openings (
              id INTEGER PRIMARY KEY, company TEXT NOT NULL, role TEXT NOT NULL,
              link TEXT NOT NULL DEFAULT '', deadline TEXT NOT NULL DEFAULT '',
              status TEXT NOT NULL DEFAULT 'saved', UNIQUE (company, role));
            CREATE TABLE IF NOT EXISTS profile (id INTEGER PRIMARY KEY CHECK (id = 1), data TEXT);
            """
        )
        # Databases made before areas existed need the column.
        columns = {r["name"] for r in self.db.execute("PRAGMA table_info(contacts)")}
        for column in ("location", "sent_on"):
            if column not in columns:
                self.db.execute(f"ALTER TABLE contacts ADD COLUMN {column} TEXT NOT NULL DEFAULT ''")

    def set_profile(self, profile: dict) -> None:
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO profile VALUES (1, ?)", (json.dumps(profile),))

    def profile(self) -> dict:
        row = self.db.execute("SELECT data FROM profile").fetchone()
        return json.loads(row["data"]) if row else {}

    def add_contact(self, contact: dict) -> int:
        """Add a contact, or return the existing id for the same person."""
        row = {k: (contact.get(k) or "").strip() for k in TEXT_FIELDS}
        if not row["name"]:
            raise ValueError("A contact needs a name.")
        existing = self.db.execute(
            "SELECT id FROM contacts WHERE (email != '' AND lower(email) = lower(?)) OR "
            "(lower(name) = lower(?) AND lower(company) = lower(?))",
            (row["email"], row["name"], row["company"]),
        ).fetchone()
        if existing:
            return existing["id"]
        row["grad_year"] = int(contact["grad_year"]) if contact.get("grad_year") else None
        row["affiliations"] = json.dumps(contact.get("affiliations") or [])
        row["mentor"] = int(bool(contact.get("mentor")))
        row["connected"] = int(bool(contact.get("connected")))
        cols = ", ".join(row)
        marks = ", ".join("?" * len(row))
        with self.db:
            return self.db.execute(
                f"INSERT INTO contacts ({cols}) VALUES ({marks})", list(row.values())
            ).lastrowid

    def contacts(self) -> list[dict]:
        rows = self.db.execute("SELECT * FROM contacts ORDER BY id").fetchall()
        return [dict(r) | {"affiliations": json.loads(r["affiliations"])} for r in rows]

    def contact(self, contact_id: int) -> dict:
        for c in self.contacts():
            if c["id"] == contact_id:
                return c
        raise ValueError(f"No contact with id {contact_id}.")

    def update_contact(self, contact_id: int, changes: dict) -> None:
        """Fill in details, e.g. school and email for a LinkedIn import. None means unchanged."""
        self.contact(contact_id)
        clean = {k: v for k, v in changes.items() if v is not None}
        if "name" in clean and not clean["name"].strip():
            raise ValueError("A contact needs a name.")
        if "affiliations" in clean:
            clean["affiliations"] = json.dumps(clean["affiliations"])
        allowed = {*TEXT_FIELDS, "grad_year", "affiliations", "mentor"}
        if unknown := set(clean) - allowed:
            raise ValueError(f"Unknown fields: {', '.join(sorted(unknown))}")
        if clean:
            sets = ", ".join(f"{k} = ?" for k in clean)
            with self.db:
                self.db.execute(f"UPDATE contacts SET {sets} WHERE id = ?", [*clean.values(), contact_id])

    def set_status(self, contact_id: int, status: str) -> None:
        if status not in STATUSES:
            raise ValueError(f"Status must be one of: {', '.join(STATUSES)}")
        if self.contact(contact_id)["status"] == "followed_up" and status == "sent":
            raise ValueError("Already followed up once; keep it as followed_up.")
        with self.db:
            self.db.execute("UPDATE contacts SET status = ? WHERE id = ?", (status, contact_id))
            if status == "sent":
                self.db.execute("UPDATE contacts SET sent_on = ? WHERE id = ?",
                                (date.today().isoformat(), contact_id))

    def follow_ups_due(self, days: int = 10, today: date | None = None) -> list[dict]:
        """Sent, unanswered and quiet for this many days. Followed-up people are never listed."""
        cutoff = ((today or date.today()) - timedelta(days=days)).isoformat()
        return [c for c in self.contacts()
                if c["status"] == "sent" and c["sent_on"] and c["sent_on"] <= cutoff]

    def save_opening(self, company: str, role: str, link: str = "", deadline: str = "",
                     status: str = "saved") -> int:
        """Add an opening, or update the one with the same company and role."""
        if status not in OPENING_STATUSES:
            raise ValueError(f"Status must be one of: {', '.join(OPENING_STATUSES)}")
        if deadline:
            deadline = date.fromisoformat(deadline).isoformat()
        with self.db:
            return self.db.execute(
                "INSERT INTO openings (company, role, link, deadline, status) VALUES (?, ?, ?, ?, ?) "
                "ON CONFLICT (company, role) DO UPDATE SET status = excluded.status, "
                "link = COALESCE(NULLIF(excluded.link, ''), link), "
                "deadline = COALESCE(NULLIF(excluded.deadline, ''), deadline) RETURNING id",
                (company.strip(), role.strip(), link, deadline, status),
            ).fetchone()[0]

    def openings(self) -> list[dict]:
        """Soonest deadline first; openings without one come last."""
        rows = self.db.execute("SELECT * FROM openings ORDER BY deadline = '', deadline, id")
        return [dict(r) for r in rows]

    def save_draft(self, contact_id: int, subject: str, body: str) -> int:
        status = self.contact(contact_id)["status"]
        if status in ("declined", "do_not_contact"):
            raise ValueError(f"This contact is marked {status}; not drafting.")
        with self.db:
            draft_id = self.db.execute(
                "INSERT INTO drafts (contact_id, subject, body) VALUES (?, ?, ?)",
                (contact_id, subject, body),
            ).lastrowid
        if status == "new":
            self.set_status(contact_id, "drafted")
        return draft_id

    def draft(self, draft_id: int) -> dict:
        row = self.db.execute("SELECT * FROM drafts WHERE id = ?", (draft_id,)).fetchone()
        if not row:
            raise ValueError(f"No draft with id {draft_id}.")
        return dict(row)

    def import_csv(self, text: str, school: str = "", source: str = "csv") -> int:
        """Import our CSV format or a LinkedIn Connections.csv. Returns how many were new."""
        lines = text.lstrip("﻿").splitlines()
        # LinkedIn puts a few lines of notes above the real header row.
        start = next(
            (i for i, line in enumerate(lines)
             if line.lower().startswith(("name,", "first name,"))),
            None,
        )
        if start is None:
            raise ValueError("No header row starting with 'name' or 'First Name'.")
        before = len(self.contacts())
        for raw in csv.DictReader(io.StringIO("\n".join(lines[start:]))):
            r = {k.strip().lower(): (v or "").strip() for k, v in raw.items() if k}
            linkedin = "first name" in r
            name = f"{r.get('first name', '')} {r.get('last name', '')}" if linkedin else r.get("name", "")
            if not name.strip():
                continue
            self.add_contact({
                "name": name,
                "email": r.get("email") or r.get("email address"),
                "role": r.get("role") or r.get("position"),
                "company": r.get("company"),
                "location": r.get("location"),
                # LinkedIn's export has no school column, so never assume one.
                "school": "" if linkedin else r.get("school") or school,
                "source": "linkedin" if linkedin else source,
                "grad_year": r.get("grad_year") if r.get("grad_year", "").isdigit() else None,
                "affiliations": [a.strip() for a in r.get("affiliations", "").split(";") if a.strip()],
                "mentor": r.get("mentor", "").lower() in ("yes", "true", "1"),
                "connected": linkedin,
            })
        return len(self.contacts()) - before
