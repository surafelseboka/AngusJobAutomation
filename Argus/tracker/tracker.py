"""SQLite-based application tracker for managing job applications."""

import sqlite3
import json
import os
from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Optional, Dict


@dataclass
class Application:
    id: int = 0
    company: str = ""
    job_title: str = ""
    job_url: str = ""
    status: str = "discovered"  # discovered, matched, applied, interviewing, offered, rejected, withdrawn
    match_score: float = 0.0
    applied_date: str = ""
    discovered_date: str = ""
    last_updated: str = ""
    notes: str = ""
    resume_version: str = ""
    cover_letter_path: str = ""
    source: str = ""  # greenhouse, lever, workday, etc.
    location: str = ""
    salary_range: str = ""
    contact_name: str = ""
    contact_email: str = ""
    interview_dates: str = ""  # JSON list of dates
    tags: str = ""  # comma-separated

    @property
    def status_emoji(self) -> str:
        return {
            "discovered": "🔍",
            "matched": "🎯",
            "applied": "📨",
            "interviewing": "🗣️",
            "offered": "🎉",
            "rejected": "❌",
            "withdrawn": "🚫",
        }.get(self.status, "❓")


VALID_STATUSES = [
    "discovered", "matched", "applied", "interviewing",
    "offered", "rejected", "withdrawn",
]


class ApplicationTracker:
    """SQLite-based tracker for job applications with full CRUD and reporting."""

    def __init__(self, db_path: str = "applications.db"):
        self.db_path = db_path
        self._init_db()

    def _init_db(self):
        os.makedirs(os.path.dirname(self.db_path) if os.path.dirname(self.db_path) else ".", exist_ok=True)
        with self._conn() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS applications (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    company TEXT NOT NULL,
                    job_title TEXT NOT NULL,
                    job_url TEXT DEFAULT '',
                    status TEXT DEFAULT 'discovered',
                    match_score REAL DEFAULT 0.0,
                    applied_date TEXT DEFAULT '',
                    discovered_date TEXT DEFAULT '',
                    last_updated TEXT DEFAULT '',
                    notes TEXT DEFAULT '',
                    resume_version TEXT DEFAULT '',
                    cover_letter_path TEXT DEFAULT '',
                    source TEXT DEFAULT '',
                    location TEXT DEFAULT '',
                    salary_range TEXT DEFAULT '',
                    contact_name TEXT DEFAULT '',
                    contact_email TEXT DEFAULT '',
                    interview_dates TEXT DEFAULT '[]',
                    tags TEXT DEFAULT '',
                    UNIQUE(company, job_url)
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS status_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    application_id INTEGER NOT NULL,
                    old_status TEXT,
                    new_status TEXT NOT NULL,
                    changed_at TEXT NOT NULL,
                    note TEXT DEFAULT '',
                    FOREIGN KEY (application_id) REFERENCES applications(id)
                )
            """)

    def _conn(self):
        return sqlite3.connect(self.db_path)

    def _now(self) -> str:
        return datetime.now().isoformat()

    def add(self, company: str, job_title: str, job_url: str = "",
            match_score: float = 0.0, source: str = "", location: str = "",
            notes: str = "", tags: str = "") -> Application:
        """Add a new application to the tracker."""
        now = self._now()
        with self._conn() as conn:
            try:
                cursor = conn.execute("""
                    INSERT INTO applications
                    (company, job_title, job_url, status, match_score, discovered_date, last_updated, source, location, notes, tags)
                    VALUES (?, ?, ?, 'discovered', ?, ?, ?, ?, ?, ?, ?)
                """, (company, job_title, job_url, match_score, now, now, source, location, notes, tags))
                app_id = cursor.lastrowid
                conn.execute("""
                    INSERT INTO status_history (application_id, old_status, new_status, changed_at)
                    VALUES (?, NULL, 'discovered', ?)
                """, (app_id, now))
                return self.get(app_id)
            except sqlite3.IntegrityError:
                row = conn.execute(
                    "SELECT id FROM applications WHERE company=? AND job_url=?",
                    (company, job_url)
                ).fetchone()
                return self.get(row[0]) if row else Application()

    def get(self, app_id: int) -> Optional[Application]:
        """Get a single application by ID."""
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM applications WHERE id=?", (app_id,)).fetchone()
            if row:
                return self._row_to_app(row)
        return None

    def update_status(self, app_id: int, new_status: str, note: str = "") -> Optional[Application]:
        """Update an application's status with history tracking."""
        if new_status not in VALID_STATUSES:
            raise ValueError(f"Invalid status: {new_status}. Must be one of {VALID_STATUSES}")

        now = self._now()
        with self._conn() as conn:
            old = conn.execute("SELECT status FROM applications WHERE id=?", (app_id,)).fetchone()
            if not old:
                return None

            update_fields = {"status": new_status, "last_updated": now}
            if new_status == "applied" and not self._get_field(conn, app_id, "applied_date"):
                update_fields["applied_date"] = now

            set_clause = ", ".join(f"{k}=?" for k in update_fields)
            values = list(update_fields.values()) + [app_id]
            conn.execute(f"UPDATE applications SET {set_clause} WHERE id=?", values)

            conn.execute("""
                INSERT INTO status_history (application_id, old_status, new_status, changed_at, note)
                VALUES (?, ?, ?, ?, ?)
            """, (app_id, old[0], new_status, now, note))

        return self.get(app_id)

    def update(self, app_id: int, **kwargs) -> Optional[Application]:
        """Update arbitrary fields on an application."""
        if not kwargs:
            return self.get(app_id)

        kwargs["last_updated"] = self._now()
        valid_fields = {
            "company", "job_title", "job_url", "match_score", "notes",
            "resume_version", "cover_letter_path", "source", "location",
            "salary_range", "contact_name", "contact_email", "interview_dates",
            "tags", "last_updated",
        }
        filtered = {k: v for k, v in kwargs.items() if k in valid_fields}
        if not filtered:
            return self.get(app_id)

        set_clause = ", ".join(f"{k}=?" for k in filtered)
        values = list(filtered.values()) + [app_id]
        with self._conn() as conn:
            conn.execute(f"UPDATE applications SET {set_clause} WHERE id=?", values)
        return self.get(app_id)

    def delete(self, app_id: int) -> bool:
        """Delete an application."""
        with self._conn() as conn:
            conn.execute("DELETE FROM status_history WHERE application_id=?", (app_id,))
            result = conn.execute("DELETE FROM applications WHERE id=?", (app_id,))
            return result.rowcount > 0

    def list_all(self, status: Optional[str] = None, company: Optional[str] = None,
                 min_score: float = 0.0, limit: int = 100,
                 sort_by: str = "last_updated", order: str = "DESC") -> List[Application]:
        """List applications with optional filters."""
        query = "SELECT * FROM applications WHERE 1=1"
        params = []

        if status:
            query += " AND status=?"
            params.append(status)
        if company:
            query += " AND company LIKE ?"
            params.append(f"%{company}%")
        if min_score > 0:
            query += " AND match_score >= ?"
            params.append(min_score)

        valid_sort = {"last_updated", "match_score", "company", "job_title", "applied_date", "discovered_date"}
        if sort_by not in valid_sort:
            sort_by = "last_updated"
        order = "ASC" if order.upper() == "ASC" else "DESC"

        query += f" ORDER BY {sort_by} {order} LIMIT ?"
        params.append(limit)

        with self._conn() as conn:
            rows = conn.execute(query, params).fetchall()
            return [self._row_to_app(row) for row in rows]

    def search(self, keyword: str) -> List[Application]:
        """Search applications by keyword in title, company, or notes."""
        with self._conn() as conn:
            rows = conn.execute("""
                SELECT * FROM applications
                WHERE company LIKE ? OR job_title LIKE ? OR notes LIKE ? OR tags LIKE ?
                ORDER BY last_updated DESC
            """, (f"%{keyword}%",) * 4).fetchall()
            return [self._row_to_app(row) for row in rows]

    def get_history(self, app_id: int) -> List[Dict]:
        """Get status change history for an application."""
        with self._conn() as conn:
            rows = conn.execute("""
                SELECT old_status, new_status, changed_at, note
                FROM status_history WHERE application_id=?
                ORDER BY changed_at
            """, (app_id,)).fetchall()
            return [
                {"old_status": r[0], "new_status": r[1], "changed_at": r[2], "note": r[3]}
                for r in rows
            ]

    def stats(self) -> Dict:
        """Get application statistics."""
        with self._conn() as conn:
            total = conn.execute("SELECT COUNT(*) FROM applications").fetchone()[0]
            by_status = {}
            for row in conn.execute("SELECT status, COUNT(*) FROM applications GROUP BY status").fetchall():
                by_status[row[0]] = row[1]
            avg_score = conn.execute("SELECT AVG(match_score) FROM applications WHERE match_score > 0").fetchone()[0]
            top_companies = conn.execute("""
                SELECT company, COUNT(*) as cnt FROM applications
                GROUP BY company ORDER BY cnt DESC LIMIT 10
            """).fetchall()

        return {
            "total": total,
            "by_status": by_status,
            "average_match_score": round(avg_score, 3) if avg_score else 0,
            "top_companies": [{"company": r[0], "count": r[1]} for r in top_companies],
            "conversion_rate": round(
                by_status.get("offered", 0) / by_status.get("applied", 1) * 100, 1
            ) if by_status.get("applied") else 0,
        }

    def import_from_jobs(self, jobs_json_path: str, match_results: Optional[List] = None) -> int:
        """Import discovered jobs from Argus job_results JSON into tracker."""
        with open(jobs_json_path, "r") as f:
            jobs = json.load(f)

        count = 0
        for job in jobs:
            score = 0.0
            if match_results:
                for mr in match_results:
                    if mr.job_url == job.get("url", ""):
                        score = mr.overall_score
                        break

            self.add(
                company=job.get("company", ""),
                job_title=job.get("title", ""),
                job_url=job.get("url", ""),
                match_score=score,
                source=job.get("source", ""),
                location=job.get("location", ""),
            )
            count += 1
        return count

    def export_csv(self, filepath: str, status: Optional[str] = None) -> int:
        """Export applications to CSV."""
        import csv
        apps = self.list_all(status=status, limit=10000)
        if not apps:
            return 0

        with open(filepath, "w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow([
                "ID", "Company", "Job Title", "URL", "Status", "Match Score",
                "Applied Date", "Discovered Date", "Location", "Source", "Tags", "Notes",
            ])
            for app in apps:
                writer.writerow([
                    app.id, app.company, app.job_title, app.job_url, app.status,
                    app.match_score, app.applied_date, app.discovered_date,
                    app.location, app.source, app.tags, app.notes,
                ])
        return len(apps)

    def _get_field(self, conn, app_id: int, field: str) -> Optional[str]:
        row = conn.execute(f"SELECT {field} FROM applications WHERE id=?", (app_id,)).fetchone()
        return row[0] if row else None

    def _row_to_app(self, row) -> Application:
        return Application(
            id=row[0], company=row[1], job_title=row[2], job_url=row[3],
            status=row[4], match_score=row[5], applied_date=row[6],
            discovered_date=row[7], last_updated=row[8], notes=row[9],
            resume_version=row[10], cover_letter_path=row[11], source=row[12],
            location=row[13], salary_range=row[14], contact_name=row[15],
            contact_email=row[16], interview_dates=row[17], tags=row[18],
        )
