#!/usr/bin/env python3
"""Auto-apply CLI entry point for Argus.

Usage:
    # Dry run (see what would be applied without submitting)
    python run_apply.py --dry-run

    # Apply to Greenhouse jobs only (most reliable)
    python run_apply.py --ats greenhouse

    # Apply to all API-supported ATS (greenhouse, lever, ashby)
    python run_apply.py --ats greenhouse --ats lever --ats ashby

    # Limit to 5 applications
    python run_apply.py --limit 5

    # Use a specific profile
    python run_apply.py --profile alice

    # Initialize a new apply profile
    python run_apply.py --init-profile

    # Check application status
    python run_apply.py --status
"""

import argparse
import sys
from pathlib import Path

# Ensure project root is in path
sys.path.insert(0, str(Path(__file__).parent))

from Argus.apply.profile import ProfileManager
from Argus.apply.tracker import ApplicationTracker
from Argus.apply.queue import ApplicationQueue
from Argus.apply.engine import ApplicationEngine
from Argus.apply.llm import LLMLayer


def init_profile(profile_name: str, config_dir: str = "config") -> None:
    """Create a sample apply profile."""
    from Argus.apply.models import ResumeProfile

    manager = ProfileManager(profile_name=profile_name, config_dir=config_dir)

    # Create sample profile
    profile = ResumeProfile(
        first_name="Your",
        last_name="Name",
        email="your.email@example.com",
        phone="+1-555-000-0000",
        linkedin_url="https://linkedin.com/in/yourprofile",
        github_url="https://github.com/yourusername",
        portfolio_url="",
        city="San Francisco",
        state="CA",
        country="United States",
        resume_path="config/resume.pdf",
        authorized_to_work=True,
        requires_sponsorship=False,
        years_of_experience="5",
        highest_education="Master's in Computer Science",
        desired_salary="",
        available_start_date="2 weeks",
        willing_to_relocate=True,
        custom_answers={
            "why do you want to work": "I'm excited about the company's mission and believe my skills in ML/AI align well with the team's goals.",
            "how did you hear": "Company career page",
        },
    )

    manager.save(profile)
    print(f"\n✓ Sample profile created!")
    print(f"  Edit the file to add your real information.")
    print(f"  Don't forget to place your resume PDF at: config/resume.pdf")


def show_status(tracker: ApplicationTracker) -> None:
    """Display application statistics."""
    stats = tracker.stats()

    print("\n" + "=" * 40)
    print("APPLICATION STATUS")
    print("=" * 40)
    print(f"  Total tracked: {stats.get('total', 0)}")
    print(f"  Applied: {stats.get('applied', 0)}")
    print(f"  Failed: {stats.get('failed', 0)}")
    print(f"  Queued: {stats.get('queued', 0)}")
    print(f"  Needs review: {stats.get('requires_review', 0)}")
    print(f"  Skipped: {stats.get('skipped', 0)}")

    # Show recent applications
    from Argus.apply.models import ApplicationStatus

    recent = tracker.get_by_status(ApplicationStatus.APPLIED)[:5]
    if recent:
        print(f"\nRecent applications:")
        for app in recent:
            print(f"  • {app.title} @ {app.company} ({app.applied_at})")


def main():
    parser = argparse.ArgumentParser(
        description="Argus Auto-Apply: Automatically submit job applications",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    parser.add_argument(
        "--profile", "-p",
        default="default",
        help="Profile name (default: 'default')",
    )
    parser.add_argument(
        "--ats",
        action="append",
        help="Filter to specific ATS types (can repeat: --ats greenhouse --ats lever)",
    )
    parser.add_argument(
        "--limit", "-n",
        type=int,
        help="Maximum number of applications to submit",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Simulate applications without actually submitting",
    )
    parser.add_argument(
        "--no-llm",
        action="store_true",
        help="Disable LLM (no cover letters or AI-generated answers)",
    )
    parser.add_argument(
        "--llm-provider",
        default="anthropic",
        choices=["anthropic", "openai"],
        help="LLM provider (default: anthropic)",
    )
    parser.add_argument(
        "--date",
        help="Specific date folder to process (YYYY-MM-DD). Defaults to latest.",
    )
    parser.add_argument(
        "--company",
        action="append",
        help="Filter to specific companies (can repeat)",
    )
    parser.add_argument(
        "--init-profile",
        action="store_true",
        help="Create a sample apply profile and exit",
    )
    parser.add_argument(
        "--status",
        action="store_true",
        help="Show application status and exit",
    )
    parser.add_argument(
        "--headless",
        action="store_true",
        default=True,
        help="Run browser in headless mode (default: True)",
    )
    parser.add_argument(
        "--no-headless",
        action="store_true",
        help="Run browser with visible window (for debugging)",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=5.0,
        help="Seconds between applications (default: 5)",
    )
    parser.add_argument(
        "--job-results",
        default="job_results",
        help="Path to job results directory",
    )

    args = parser.parse_args()

    # Handle --init-profile
    if args.init_profile:
        init_profile(args.profile)
        return

    # Initialize tracker
    tracker = ApplicationTracker(db_path="data/applications.db")

    # Handle --status
    if args.status:
        show_status(tracker)
        return

    # Initialize profile manager
    profile_manager = ProfileManager(profile_name=args.profile)
    missing = profile_manager.validate()
    if missing:
        print(f"✗ Profile incomplete. Missing: {', '.join(missing)}")
        print(f"  Run: python run_apply.py --init-profile --profile {args.profile}")
        sys.exit(1)

    print(f"Profile: {args.profile}")
    print(f"  Name: {profile_manager.profile.first_name} {profile_manager.profile.last_name}")
    print(f"  Email: {profile_manager.profile.email}")
    print(f"  Resume: {profile_manager.profile.resume_path}")

    # Initialize LLM (optional)
    llm = None
    if not args.no_llm:
        llm = LLMLayer(provider=args.llm_provider)
        if llm.is_available:
            print(f"  LLM: {args.llm_provider} ({llm.model})")
        else:
            print(f"  LLM: Not configured (no API key)")
            llm = None

    # Initialize queue
    queue = ApplicationQueue(
        job_results_dir=args.job_results,
        profile=args.profile,
        tracker=tracker,
    )

    # Determine headless mode
    headless = not args.no_headless

    # Initialize engine
    engine = ApplicationEngine(
        profile_manager=profile_manager,
        tracker=tracker,
        llm=llm,
        headless=headless,
        delay_between=args.delay,
        dry_run=args.dry_run,
    )

    try:
        results = engine.run(
            queue=queue,
            limit=args.limit,
            ats_types=args.ats,
            companies=args.company,
        )
    finally:
        engine.close()
        tracker.close()

    # Exit with non-zero if all failed
    if results["applied"] == 0 and results["failed"] > 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
