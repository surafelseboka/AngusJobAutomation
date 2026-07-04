"""Application tracker with SQLite persistence."""

import sqlite3
import json
from pathlib import Path
from typing import List, Optional, Set
from datetime import datetime

from .models import ApplicationRecord, ApplicationStatus


class ApplicationTracker:
    """Tracks application status with SQLite database."""

    def __init__(self, db_path: str = "data/applications.db"):
        """Initialize tracker.

        Args:
            db_path: Path to SQLite database file.
        """
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn: Optional[sqlite3.Connection] = None
        self._init_db()

    @property
    def conn(self) -> sqlite3.Connection:
        """Get database connection."""
        if self._conn is None:
            self._conn = sqlite3.connect(str(self.db_path))
            self._conn.row_factory = sqlite3.Row
        return self._conn

    def _init_db(self) -> None:
        """Initialize database schema."""
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS applications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                job_url TEXT UNIQUE NOT NULL,
                company TEXT NOT NULL,
                title TEXT NOT NULL,
                location TEXT DEFAULT '',
                status TEXT DEFAULT 'queued',
                ats_type TEXT DEFAULT '',
                applied_at TEXT,
                created_at TEXT NOT NULL,
                cover_letter_used TEXT DEFAULT '',
                resume_used TEXT DEFAULT '',
                confirmation_id TEXT DEFAULT '',
                error_message TEXT DEFAULT '',
                retry_count INTEGER DEFAULT 0,
                custom_fields TEXT DEFAULT '{}'
            );

            CREATE INDEX IF NOT EXISTS idx_applications_status
                ON applications(status);
            CREATE INDEX IF NOT EXISTS idx_applications_company
                ON applications(company);
            CREATE INDEX IF NOT EXISTS idx_applications_url
                ON applications(job_url);
        """)
        self.conn.commit()

    def add(self, record: ApplicationRecord) -> int:
        """Add or update an application record.

        Args:
            record: ApplicationRecord to save.

        Returns:
            Row ID of the record.
        """
        try:
            cursor = self.conn.execute(
                """
                INSERT INTO applications
                    (job_url, company, title, location, status, ats_type,
                     applied_at, created_at, cover_letter_used, resume_used,
                     confirmation_id, error_message, retry_count, custom_fields)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(job_url) DO UPDATE SET
                    status = excluded.status,
                    applied_at = excluded.applied_at,
                    error_message = excluded.error_message,
                    retry_count = excluded.retry_count,
                    confirmation_id = excluded.confirmation_id,
                    custom_fields = excluded.custom_fields
                """,
                (
                    record.job_url,
                    record.company,
                    record.title,
                    record.location,
                    record.status,
                    record.ats_type,
                    record.applied_at,
                    record.created_at,
                    record.cover_letter_used,
                    record.resume_used,
                    record.confirmation_id,
                    record.error_message,
                    record.retry_count,
                    json.dumps(record.custom_fields),
                ),
            )
            self.conn.commit()
            return cursor.lastrowid
        except sqlite3.Error as e:
            print(f"Database error: {e}")
            return -1

    def update_status(
        self,
        job_url: str,
        status: ApplicationStatus,
        error: str = "",
        confirmation_id: str = "",
    ) -> None:
        """Update the status of an application.

        Args:
            job_url: URL of the job.
            status: New status.
            error: Error message (for failed status).
            confirmation_id: Confirmation ID (for applied status).
        """
        applied_at = datetime.now().isoformat() if status == ApplicationStatus.APPLIED else None

        self.conn.execute(
            """
            UPDATE applications
            SET status = ?,
                error_message = ?,
                confirmation_id = ?,
                applied_at = COALESCE(?, applied_at),
                retry_count = CASE
                    WHEN ? = 'failed' THEN retry_count + 1
                    ELSE retry_count
                END
            WHERE job_url = ?
            """,
            (status.value, error, confirmation_id, applied_at, status.value, job_url),
        )
        self.conn.commit()

    def get(self, job_url: str) -> Optional[ApplicationRecord]:
        """Get application record by URL.

        Args:
            job_url: URL of the job.

        Returns:
            ApplicationRecord or None.
        """
        row = self.conn.execute(
            "SELECT * FROM applications WHERE job_url = ?", (job_url,)
        ).fetchone()

        if row is None:
            return None

        return self._row_to_record(row)

    def get_by_status(self, status: ApplicationStatus) -> List[ApplicationRecord]:
        """Get all records with a specific status.

        Args:
            status: Status to filter by.

        Returns:
            List of ApplicationRecord objects.
        """
        rows = self.conn.execute(
            "SELECT * FROM applications WHERE status = ? ORDER BY created_at DESC",
            (status.value,),
        ).fetchall()

        return [self._row_to_record(row) for row in rows]

    def get_applied_urls(self) -> Set[str]:
        """Get all URLs that have been applied to or are in progress.

        Returns:
            Set of job URLs (lowercased).
        """
        active_statuses = (
            ApplicationStatus.APPLIED.value,
            ApplicationStatus.IN_PROGRESS.value,
            ApplicationStatus.SKIPPED.value,
        )
        placeholders = ",".join("?" for _ in active_statuses)

        rows = self.conn.execute(
            f"SELECT job_url FROM applications WHERE status IN ({placeholders})",
            active_statuses,
        ).fetchall()

        return {row["job_url"].lower() for row in rows}

    def get_retryable(self) -> List[ApplicationRecord]:
        """Get all failed applications that can be retried.

        Returns:
            List of retryable ApplicationRecord objects.
        """
        rows = self.conn.execute(
            """
            SELECT * FROM applications
            WHERE status = 'failed' AND retry_count < 3
            ORDER BY created_at ASC
            """,
        ).fetchall()

        return [self._row_to_record(row) for row in rows]

    def stats(self) -> dict:
        """Get application statistics.

        Returns:
            Dictionary with counts by status.
        """
        rows = self.conn.execute(
            "SELECT status, COUNT(*) as count FROM applications GROUP BY status"
        ).fetchall()

        stats = {row["status"]: row["count"] for row in rows}
        stats["total"] = sum(stats.values())
        return stats

    def _row_to_record(self, row: sqlite3.Row) -> ApplicationRecord:
        """Convert database row to ApplicationRecord."""
        custom_fields = {}
        try:
            custom_fields = json.loads(row["custom_fields"] or "{}")
        except (json.JSONDecodeError, TypeError):
            pass

        return ApplicationRecord(
            job_url=row["job_url"],
            company=row["company"],
            title=row["title"],
            location=row["location"] or "",
            status=row["status"],
            ats_type=row["ats_type"] or "",
            applied_at=row["applied_at"],
            created_at=row["created_at"],
            cover_letter_used=row["cover_letter_used"] or "",
            resume_used=row["resume_used"] or "",
            confirmation_id=row["confirmation_id"] or "",
            error_message=row["error_message"] or "",
            retry_count=row["retry_count"],
            custom_fields=custom_fields,
        )

    def close(self) -> None:
        """Close database connection."""
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    def __enter__(self) -> "ApplicationTracker":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()
