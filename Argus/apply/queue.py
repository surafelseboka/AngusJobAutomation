"""Application queue - loads discovered jobs and prioritizes for submission."""

import json
from pathlib import Path
from typing import List, Optional, Set
from datetime import datetime

from .models import ApplicationRecord, ApplicationStatus
from .tracker import ApplicationTracker


class ApplicationQueue:
    """Loads jobs from job_results/ and queues them for application."""

    # ATS types that support direct API submission (prioritized)
    API_SUPPORTED_ATS = {"greenhouse", "lever", "ashby"}

    # ATS types that require browser automation
    BROWSER_ATS = {"workday", "custom", "amazon", "google", "tiktok", "uber", "meta"}

    def __init__(
        self,
        job_results_dir: str = "job_results",
        profile: str = "default",
        tracker: Optional[ApplicationTracker] = None,
    ):
        """Initialize application queue.

        Args:
            job_results_dir: Path to job results directory.
            profile: Profile name (results stored under profile subdir).
            tracker: Application tracker for deduplication.
        """
        self.job_results_dir = Path(job_results_dir)
        self.profile = profile
        self.tracker = tracker
        self._queue: List[ApplicationRecord] = []

    def load(
        self,
        date: Optional[str] = None,
        companies: Optional[List[str]] = None,
        ats_types: Optional[List[str]] = None,
        limit: Optional[int] = None,
    ) -> List[ApplicationRecord]:
        """Load jobs from results directory into the queue.

        Args:
            date: Specific date folder to load (YYYY-MM-DD). Latest if None.
            companies: Filter to specific companies. All if None.
            ats_types: Filter to specific ATS types. All if None.
            limit: Maximum number of jobs to queue.

        Returns:
            List of ApplicationRecord objects queued.
        """
        self._queue = []

        # Find the results directory
        results_path = self.job_results_dir / self.profile
        if not results_path.exists():
            print(f"No results found at {results_path}")
            return []

        # Get date folders
        if date:
            date_folders = [results_path / date]
        else:
            # Default: use only the most recent date folder
            date_folders = sorted(results_path.iterdir(), reverse=True)
            date_folders = [f for f in date_folders if f.is_dir()]
            if date_folders:
                date_folders = [date_folders[0]]  # Most recent only

        if not date_folders:
            print("No date folders found in results")
            return []

        # Get already-applied URLs to skip
        applied_urls: Set[str] = set()
        if self.tracker:
            applied_urls = self.tracker.get_applied_urls()

        # Load jobs from each date/company folder
        for date_folder in date_folders:
            if not date_folder.is_dir():
                continue

            for company_folder in sorted(date_folder.iterdir()):
                if not company_folder.is_dir():
                    continue

                company_name = company_folder.name.replace("_", " ")

                # Filter by company if specified
                if companies and company_name.lower() not in [
                    c.lower() for c in companies
                ]:
                    continue

                # Load jobs.json
                jobs_file = company_folder / "jobs.json"
                if not jobs_file.exists():
                    continue

                try:
                    with open(jobs_file, "r") as f:
                        jobs_data = json.load(f)
                except (json.JSONDecodeError, IOError):
                    continue

                for job in jobs_data:
                    url = job.get("url", "")
                    source = job.get("source", "unknown")

                    # Filter by ATS type
                    if ats_types and source not in ats_types:
                        continue

                    # Skip already applied
                    if url.lower() in applied_urls:
                        continue

                    record = ApplicationRecord(
                        job_url=url,
                        company=job.get("company", company_name),
                        title=job.get("title", ""),
                        location=job.get("location", ""),
                        ats_type=source,
                    )
                    self._queue.append(record)

        # Prioritize: API-supported ATS first, then browser-based
        self._queue = self._prioritize(self._queue)

        # Apply limit
        if limit:
            self._queue = self._queue[:limit]

        return self._queue

    def _prioritize(self, records: List[ApplicationRecord]) -> List[ApplicationRecord]:
        """Prioritize application records.

        Order:
        1. API-supported ATS (greenhouse, lever, ashby) — most reliable
        2. Browser-based ATS — less reliable, slower
        3. Within each group, sort by company name for consistency

        Args:
            records: List of application records to prioritize.

        Returns:
            Sorted list.
        """

        def priority_key(record: ApplicationRecord) -> tuple:
            if record.ats_type in self.API_SUPPORTED_ATS:
                tier = 0
            elif record.ats_type in self.BROWSER_ATS:
                tier = 1
            else:
                tier = 2
            return (tier, record.company.lower(), record.title.lower())

        return sorted(records, key=priority_key)

    @property
    def pending(self) -> List[ApplicationRecord]:
        """Get all pending (not yet applied) records."""
        return [
            r for r in self._queue
            if r.status == ApplicationStatus.QUEUED.value
        ]

    @property
    def size(self) -> int:
        """Number of items in the queue."""
        return len(self._queue)

    def next(self) -> Optional[ApplicationRecord]:
        """Get the next job to apply to.

        Returns:
            Next ApplicationRecord, or None if queue is empty.
        """
        for record in self._queue:
            if record.status == ApplicationStatus.QUEUED.value:
                return record
        return None

    def summary(self) -> dict:
        """Get queue summary statistics."""
        by_ats = {}
        by_company = {}
        by_status = {}

        for record in self._queue:
            by_ats[record.ats_type] = by_ats.get(record.ats_type, 0) + 1
            by_company[record.company] = by_company.get(record.company, 0) + 1
            by_status[record.status] = by_status.get(record.status, 0) + 1

        return {
            "total": len(self._queue),
            "by_ats": by_ats,
            "by_company": by_company,
            "by_status": by_status,
        }
