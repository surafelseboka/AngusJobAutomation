#!/usr/bin/env python3
"""Argus+ CLI — Job search, skill matching, auto-fill, and application tracking."""

import argparse
import json
import os
import sys
from pathlib import Path

from .resume import ResumeParser
from .matcher import SkillMatcher
from .autofill import AutoFillEngine
from .tracker import ApplicationTracker


def get_llm_client():
    """Try to initialize an LLM client from environment variables."""
    if os.environ.get("OPENAI_API_KEY"):
        try:
            from openai import OpenAI
            return OpenAI(), "openai"
        except ImportError:
            pass
    if os.environ.get("ANTHROPIC_API_KEY"):
        try:
            from anthropic import Anthropic
            return Anthropic(), "anthropic"
        except ImportError:
            pass
    return None, None


def print_header(text: str):
    print(f"\n{'='*60}")
    print(f"  {text}")
    print(f"{'='*60}\n")


def print_table(headers: list, rows: list, widths: list = None):
    if not widths:
        widths = [max(len(str(h)), max((len(str(r[i])) for r in rows), default=0)) + 2
                  for i, h in enumerate(headers)]
        widths = [min(w, 40) for w in widths]

    header_line = "".join(str(h).ljust(w) for h, w in zip(headers, widths))
    print(header_line)
    print("-" * sum(widths))
    for row in rows:
        print("".join(str(v)[:w-1].ljust(w) for v, w in zip(row, widths)))


def cmd_parse(args):
    """Parse a resume file."""
    print_header("📄 Resume Parser")
    parser = ResumeParser()
    resume = parser.parse(args.resume)

    print(f"  Name:     {resume.name}")
    print(f"  Email:    {resume.email}")
    print(f"  Phone:    {resume.phone}")
    print(f"  Location: {resume.location}")
    print(f"  LinkedIn: {resume.linkedin}")
    print(f"  GitHub:   {resume.github}")
    print()

    if resume.skills:
        print(f"  Skills ({len(resume.skills)}):")
        by_cat = {}
        for s in resume.skills:
            by_cat.setdefault(s.category, []).append(s.name)
        for cat, skills in by_cat.items():
            print(f"    {cat}: {', '.join(skills)}")
    print()

    if resume.experience:
        print(f"  Experience ({len(resume.experience)}):")
        for exp in resume.experience:
            print(f"    • {exp.title} at {exp.company} ({exp.duration_str})")
    print()

    if resume.education:
        print(f"  Education ({len(resume.education)}):")
        for edu in resume.education:
            print(f"    • {edu.degree} — {edu.school}")

    if args.output:
        resume.save(args.output)
        print(f"\n  ✅ Saved parsed resume to {args.output}")


def cmd_match(args):
    """Match resume skills against a job description."""
    print_header("🎯 Skill Matcher")

    parser = ResumeParser()
    resume = parser.parse(args.resume)

    llm_client, _ = get_llm_client() if args.use_ai else (None, None)
    matcher = SkillMatcher(llm_client=llm_client)

    jd = args.job_description
    if os.path.isfile(jd):
        with open(jd) as f:
            jd = f.read()

    result = matcher.match(
        resume=resume,
        job_title=args.title or "",
        job_description=jd,
        company=args.company or "",
    )

    print(f"  Job:       {result.job_title} at {result.company}")
    print(f"  Score:     {result.overall_score:.1%}  ({result.match_level})")
    print(f"  Skills:    {result.experience_match:.1%}")
    print(f"  Education: {result.education_match:.1%}")
    print()

    if result.matched_skills:
        print(f"  ✅ Matched Skills: {', '.join(result.matched_skills)}")
    if result.missing_skills:
        print(f"  ❌ Missing Skills: {', '.join(result.missing_skills)}")
    if result.partial_matches:
        print(f"  🔄 Partial Matches: {', '.join(result.partial_matches)}")
    print()
    print(f"  💡 {result.recommendation}")

    if result.detailed_analysis:
        print(f"\n  🤖 AI Analysis:\n  {result.detailed_analysis}")


def cmd_autofill(args):
    """Auto-fill application from resume."""
    print_header("📝 Auto-Fill Application")

    parser = ResumeParser()
    resume = parser.parse(args.resume)

    llm_client, _ = get_llm_client() if args.use_ai else (None, None)
    engine = AutoFillEngine(llm_client=llm_client)

    jd = ""
    if args.job_description:
        jd = args.job_description
        if os.path.isfile(jd):
            with open(jd) as f:
                jd = f.read()

    form = engine.fill(
        resume=resume,
        job_title=args.title or "",
        company=args.company or "",
        job_description=jd,
    )

    print("  Personal Info:")
    print(f"    Name:     {form.first_name} {form.last_name}")
    print(f"    Email:    {form.email}")
    print(f"    Phone:    {form.phone}")
    print(f"    Location: {form.location}")
    print()
    print("  Professional:")
    print(f"    Current:  {form.current_title} at {form.current_company}")
    print(f"    Exp:      {form.years_of_experience} positions")
    print(f"    Education:{form.highest_education}")
    print()

    if form.cover_letter:
        print("  Cover Letter:")
        print(f"    {form.cover_letter[:300]}...")
    print()

    if args.output:
        form.save(args.output)
        print(f"  ✅ Saved application form to {args.output}")


def cmd_track(args):
    """Manage application tracking."""
    tracker = ApplicationTracker(db_path=args.db or "argus_applications.db")

    if args.track_action == "add":
        app = tracker.add(
            company=args.company,
            job_title=args.title,
            job_url=args.url or "",
            match_score=args.score or 0.0,
            source=args.source or "",
            location=args.location or "",
            notes=args.notes or "",
            tags=args.tags or "",
        )
        print(f"  ✅ Added: [{app.id}] {app.job_title} at {app.company}")

    elif args.track_action == "status":
        app = tracker.update_status(args.id, args.new_status, note=args.notes or "")
        if app:
            print(f"  ✅ Updated: [{app.id}] {app.status_emoji} {app.status} — {app.job_title} at {app.company}")
        else:
            print(f"  ❌ Application #{args.id} not found")

    elif args.track_action == "list":
        apps = tracker.list_all(
            status=args.filter_status,
            company=args.company,
            min_score=args.min_score or 0.0,
        )
        if not apps:
            print("  No applications found.")
            return

        print_header(f"📋 Applications ({len(apps)})")
        rows = [
            (a.id, a.status_emoji, a.company[:20], a.job_title[:25], f"{a.match_score:.0%}", a.applied_date[:10] or "—")
            for a in apps
        ]
        print_table(["ID", "St", "Company", "Title", "Score", "Applied"], rows,
                     [5, 4, 22, 27, 7, 12])

    elif args.track_action == "stats":
        print_header("📊 Application Statistics")
        stats = tracker.stats()
        print(f"  Total Applications: {stats['total']}")
        print()
        for status, count in stats["by_status"].items():
            emoji = Application(status=status).status_emoji
            print(f"    {emoji} {status:15s} {count}")
        print(f"\n  Avg Match Score: {stats['average_match_score']:.1%}")
        print(f"  Conversion Rate: {stats['conversion_rate']:.1f}%")
        if stats["top_companies"]:
            print("\n  Top Companies:")
            for tc in stats["top_companies"][:5]:
                print(f"    • {tc['company']} ({tc['count']})")

    elif args.track_action == "export":
        count = tracker.export_csv(args.output or "applications_export.csv")
        print(f"  ✅ Exported {count} applications to CSV")

    elif args.track_action == "import":
        count = tracker.import_from_jobs(args.input_file)
        print(f"  ✅ Imported {count} jobs into tracker")

    elif args.track_action == "search":
        apps = tracker.search(args.keyword)
        if not apps:
            print(f"  No results for '{args.keyword}'")
            return
        rows = [
            (a.id, a.status_emoji, a.company[:20], a.job_title[:25], f"{a.match_score:.0%}")
            for a in apps
        ]
        print_table(["ID", "St", "Company", "Title", "Score"], rows,
                     [5, 4, 22, 27, 7])


def cmd_search(args):
    """Run Argus job search (existing functionality)."""
    print_header("🔍 Argus Job Search")
    from .orchestrator import Orchestrator

    profile = args.profile or "default"
    config_dir = Path("config/profiles") / profile

    if not config_dir.exists():
        print(f"  ❌ Profile not found: {config_dir}")
        return

    orchestrator = Orchestrator(
        companies_path=str(config_dir / "companies.yaml"),
        titles_path=str(config_dir / "titles.yaml"),
        output_dir=args.output or "job_results",
        profile=profile,
    )
    orchestrator.run()


def main():
    parser = argparse.ArgumentParser(
        prog="argus",
        description="🔭 Argus+ — AI-Powered Job Search & Application Tool",
    )
    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # === parse ===
    p_parse = subparsers.add_parser("parse", help="Parse a resume (PDF/DOCX/TXT)")
    p_parse.add_argument("resume", help="Path to resume file")
    p_parse.add_argument("-o", "--output", help="Save parsed resume as JSON")

    # === match ===
    p_match = subparsers.add_parser("match", help="Match resume to job description")
    p_match.add_argument("resume", help="Path to resume file")
    p_match.add_argument("job_description", help="Job description text or file path")
    p_match.add_argument("-t", "--title", help="Job title")
    p_match.add_argument("-c", "--company", help="Company name")
    p_match.add_argument("--use-ai", action="store_true", help="Use AI for deeper analysis")

    # === autofill ===
    p_fill = subparsers.add_parser("autofill", help="Auto-fill application from resume")
    p_fill.add_argument("resume", help="Path to resume file")
    p_fill.add_argument("-t", "--title", help="Job title")
    p_fill.add_argument("-c", "--company", help="Company name")
    p_fill.add_argument("-j", "--job-description", help="Job description text or file")
    p_fill.add_argument("-o", "--output", help="Save filled form as JSON")
    p_fill.add_argument("--use-ai", action="store_true", help="Use AI for content generation")

    # === track ===
    p_track = subparsers.add_parser("track", help="Track job applications")
    p_track.add_argument("--db", help="Database path", default="argus_applications.db")
    track_sub = p_track.add_subparsers(dest="track_action")

    t_add = track_sub.add_parser("add", help="Add an application")
    t_add.add_argument("-c", "--company", required=True)
    t_add.add_argument("-t", "--title", required=True)
    t_add.add_argument("-u", "--url", help="Job URL")
    t_add.add_argument("-s", "--score", type=float, help="Match score")
    t_add.add_argument("--source", help="Source (greenhouse, lever, etc)")
    t_add.add_argument("-l", "--location")
    t_add.add_argument("-n", "--notes")
    t_add.add_argument("--tags", help="Comma-separated tags")

    t_status = track_sub.add_parser("status", help="Update application status")
    t_status.add_argument("id", type=int, help="Application ID")
    t_status.add_argument("new_status", choices=[
        "discovered", "matched", "applied", "interviewing", "offered", "rejected", "withdrawn",
    ])
    t_status.add_argument("-n", "--notes", help="Status change note")

    t_list = track_sub.add_parser("list", help="List applications")
    t_list.add_argument("-s", "--filter-status", help="Filter by status")
    t_list.add_argument("-c", "--company", help="Filter by company")
    t_list.add_argument("--min-score", type=float, help="Minimum match score")

    t_stats = track_sub.add_parser("stats", help="Show application statistics")

    t_export = track_sub.add_parser("export", help="Export to CSV")
    t_export.add_argument("-o", "--output", default="applications_export.csv")

    t_import = track_sub.add_parser("import", help="Import jobs from Argus results")
    t_import.add_argument("input_file", help="Path to jobs.json file")

    t_search = track_sub.add_parser("search", help="Search applications")
    t_search.add_argument("keyword", help="Search keyword")

    # === search ===
    p_search = subparsers.add_parser("search", help="Run Argus job search crawler")
    p_search.add_argument("-p", "--profile", default="default")
    p_search.add_argument("-o", "--output", help="Output directory")

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        return

    commands = {
        "parse": cmd_parse,
        "match": cmd_match,
        "autofill": cmd_autofill,
        "track": cmd_track,
        "search": cmd_search,
    }
    commands[args.command](args)


if __name__ == "__main__":
    main()
