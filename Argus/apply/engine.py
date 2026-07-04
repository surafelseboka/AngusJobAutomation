"""Application engine - orchestrates the submission pipeline."""

import time
from typing import Optional, List, Dict

from .models import ApplicationRecord, ApplicationStatus, ResumeProfile
from .profile import ProfileManager
from .queue import ApplicationQueue
from .tracker import ApplicationTracker
from .llm import LLMLayer
from .submitters.base import BaseSubmitter, SubmitResult
from .submitters.greenhouse import GreenhouseSubmitter
from .submitters.lever import LeverSubmitter
from .submitters.ashby import AshbySubmitter
from .submitters.browser import BrowserSubmitter


class ApplicationEngine:
    """Orchestrates the job application process.

    Pipeline:
    1. Load jobs from queue
    2. For each job:
       a. Determine appropriate submitter
       b. Fetch custom questions (if any)
       c. Generate cover letter (via LLM, optional)
       d. Answer custom questions (via profile + LLM)
       e. Submit application
       f. Track result
    """

    def __init__(
        self,
        profile_manager: ProfileManager,
        tracker: ApplicationTracker,
        llm: Optional[LLMLayer] = None,
        headless: bool = True,
        delay_between: float = 5.0,
        dry_run: bool = False,
    ):
        """Initialize application engine.

        Args:
            profile_manager: Profile manager for user data.
            tracker: Application tracker for status persistence.
            llm: Optional LLM layer for cover letters and Q&A.
            headless: Run browser in headless mode.
            delay_between: Seconds to wait between applications.
            dry_run: If True, simulate without actually submitting.
        """
        self.profile_manager = profile_manager
        self.tracker = tracker
        self.llm = llm
        self.delay_between = delay_between
        self.dry_run = dry_run

        # Initialize submitters
        self._submitters: Dict[str, BaseSubmitter] = {
            "greenhouse": GreenhouseSubmitter(),
            "lever": LeverSubmitter(),
            "ashby": AshbySubmitter(),
        }
        self._browser_submitter = BrowserSubmitter(headless=headless)

    def get_submitter(self, record: ApplicationRecord) -> BaseSubmitter:
        """Get appropriate submitter for a job record.

        Args:
            record: Application record.

        Returns:
            BaseSubmitter instance.
        """
        # Greenhouse direct URLs with boards.greenhouse.io (old style) can use API
        # But job-boards.greenhouse.io (new SPA) requires browser
        if record.ats_type == "greenhouse":
            if "job-boards.greenhouse.io" in record.job_url:
                # New Greenhouse SPA — needs browser automation
                return self._browser_submitter
            elif "boards.greenhouse.io" in record.job_url:
                # Check if embed form exists
                return self._submitters["greenhouse"]
            else:
                # Embedded on company's own domain — needs browser
                return self._browser_submitter

        submitter = self._submitters.get(record.ats_type)
        if submitter:
            return submitter
        return self._browser_submitter

    def apply_single(self, record: ApplicationRecord) -> SubmitResult:
        """Apply to a single job.

        Args:
            record: Application record to submit.

        Returns:
            SubmitResult.
        """
        profile = self.profile_manager.profile

        print(f"\n{'='*60}")
        print(f"Applying: {record.title} @ {record.company}")
        print(f"URL: {record.job_url}")
        print(f"ATS: {record.ats_type}")
        print(f"{'='*60}")

        # Validate profile
        missing = self.profile_manager.validate()
        if missing:
            error = f"Profile missing required fields: {', '.join(missing)}"
            print(f"  ✗ {error}")
            record.mark_skipped(error)
            self.tracker.add(record)
            return SubmitResult.fail(error)

        # Mark as in progress (skip tracker write for dry runs)
        record.status = ApplicationStatus.IN_PROGRESS.value
        if not self.dry_run:
            self.tracker.add(record)

        # Get submitter
        submitter = self.get_submitter(record)
        print(f"  Using submitter: {submitter.__class__.__name__}")

        # Fetch custom questions
        print("  Fetching application questions...")
        questions = submitter.get_job_questions(record)
        if questions:
            print(f"  Found {len(questions)} custom questions")

        # Generate cover letter (if LLM available)
        cover_letter = ""
        if self.llm:
            print("  Generating cover letter...")
            cover_letter = self.llm.generate_cover_letter(
                company=record.company,
                title=record.title,
                profile=profile,
            )
            print(f"  Cover letter: {len(cover_letter)} chars")

        # Get resume path
        resume_path = self.profile_manager.get_resume_path()
        resume_str = str(resume_path) if resume_path else None

        if not resume_str:
            print("  ⚠ No resume file configured")

        # Dry run check
        if self.dry_run:
            print("  [DRY RUN] Would submit application")
            print(f"    Name: {profile.first_name} {profile.last_name}")
            print(f"    Email: {profile.email}")
            print(f"    Resume: {resume_str}")
            print(f"    Cover letter: {'Yes' if cover_letter else 'No'}")
            print(f"    Questions: {len(questions)}")
            return SubmitResult.ok(confirmation_id="dry-run")

        # Submit
        print("  Submitting application...")
        result = submitter.submit(
            record=record,
            profile=profile,
            cover_letter=cover_letter,
            resume_path=resume_str,
        )

        # Update tracker
        if result.success:
            print(f"  ✓ Applied! Confirmation: {result.confirmation_id}")
            record.mark_applied(result.confirmation_id)
            record.cover_letter_used = cover_letter[:500] if cover_letter else ""
            record.resume_used = resume_str or ""
        elif result.requires_review:
            print(f"  ⚠ Requires review: {result.error}")
            record.status = ApplicationStatus.REQUIRES_REVIEW.value
            record.error_message = result.error
        else:
            print(f"  ✗ Failed: {result.error}")
            record.mark_failed(result.error)

        self.tracker.add(record)
        return result

    def run(
        self,
        queue: ApplicationQueue,
        limit: Optional[int] = None,
        ats_types: Optional[List[str]] = None,
        companies: Optional[List[str]] = None,
    ) -> dict:
        """Run the application engine on a queue of jobs.

        Args:
            queue: ApplicationQueue with jobs to apply to.
            limit: Maximum number of applications to submit.
            ats_types: Filter to specific ATS types only.
            companies: Filter to specific companies only.

        Returns:
            Summary statistics.
        """
        print("\n" + "=" * 60)
        print("ARGUS AUTO-APPLY ENGINE")
        print("=" * 60)

        if self.dry_run:
            print("[DRY RUN MODE - No actual submissions]")

        # Load queue
        records = queue.load(ats_types=ats_types, companies=companies, limit=limit)
        print(f"\nJobs in queue: {len(records)}")

        summary = queue.summary()
        print(f"By ATS: {summary['by_ats']}")
        print(f"By company: {dict(list(summary['by_company'].items())[:5])}...")

        if not records:
            print("\nNo jobs to apply to!")
            return {"applied": 0, "failed": 0, "skipped": 0, "reviewed": 0}

        # Process queue
        results = {"applied": 0, "failed": 0, "skipped": 0, "reviewed": 0}
        count = 0

        for record in records:
            if limit and count >= limit:
                break

            result = self.apply_single(record)

            if result.success:
                results["applied"] += 1
            elif result.requires_review:
                results["reviewed"] += 1
            else:
                results["failed"] += 1

            count += 1

            # Delay between applications
            if count < len(records) and self.delay_between > 0:
                print(f"\n  Waiting {self.delay_between}s before next application...")
                time.sleep(self.delay_between)

        # Print summary
        print("\n" + "=" * 60)
        print("APPLICATION SUMMARY")
        print("=" * 60)
        print(f"  Applied: {results['applied']}")
        print(f"  Failed: {results['failed']}")
        print(f"  Needs review: {results['reviewed']}")
        print(f"  Total processed: {count}")

        return results

    def close(self) -> None:
        """Clean up resources."""
        for submitter in self._submitters.values():
            submitter.close()
        self._browser_submitter.close()

    def __enter__(self) -> "ApplicationEngine":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()
