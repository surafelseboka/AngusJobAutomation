# Argus Auto-Apply Module

Automatically submits job applications to positions discovered by Argus's job search crawler.

## Architecture

```
job_results/ (from Argus crawler)
        │
        v
┌─────────────────────────┐
│  Application Queue      │  Loads jobs, prioritizes by ATS type
├─────────────────────────┤
│  Profile Manager        │  Your resume data, contact info, Q&A
├─────────────────────────┤
│  Application Engine     │  Dispatches to ATS-specific submitters
│  ├─ Greenhouse Submit   │  Direct API (most reliable)
│  ├─ Lever Submit        │  Direct API
│  ├─ Ashby Submit        │  Direct API
│  └─ Browser Submit      │  Playwright fallback (flags for review)
├─────────────────────────┤
│  LLM Layer (optional)   │  Cover letters, form Q&A
├─────────────────────────┤
│  Application Tracker    │  SQLite DB - never double-applies
└─────────────────────────┘
```

## Quick Start

### 1. Create your profile

```bash
python run_apply.py --init-profile
```

Then edit `config/profiles/default/apply_profile.yaml` with your real info.

### 2. Add your resume

Place your resume PDF at the path specified in your profile (default: `config/resume.pdf`).

### 3. Dry run (recommended first)

```bash
python run_apply.py --dry-run
```

This shows what would be submitted without actually applying.

### 4. Apply to Greenhouse jobs (safest start)

```bash
python run_apply.py --ats greenhouse --limit 5
```

### 5. Apply to all API-supported platforms

```bash
python run_apply.py --ats greenhouse --ats lever --ats ashby
```

## CLI Reference

```
python run_apply.py [OPTIONS]

Options:
  --profile, -p NAME     Profile name (default: 'default')
  --ats TYPE             Filter to ATS type (repeatable)
  --limit, -n N          Maximum applications to submit
  --dry-run              Simulate without submitting
  --no-llm               Disable cover letter generation
  --llm-provider NAME    LLM provider: anthropic|openai
  --date YYYY-MM-DD      Process specific date folder
  --company NAME         Filter to company (repeatable)
  --init-profile         Create sample profile and exit
  --status               Show application stats and exit
  --no-headless          Show browser window (for debugging)
  --delay SECONDS        Wait between applications (default: 5)
  --job-results PATH     Job results directory
```

## How It Works

### Submission Priority

The engine processes jobs in this order:
1. **Greenhouse** - Public API, most reliable
2. **Lever** - Form POST, reliable
3. **Ashby** - JSON API, reliable
4. **Browser-based** - Playwright automation, flags for human review

### Safety Features

- **Dry run mode**: See what would happen without submitting
- **Deduplication**: SQLite tracker prevents double-applying
- **Browser safety**: Browser submitter fills forms but requires review before submission
- **Rate limiting**: Configurable delay between applications
- **Error tracking**: Failed applications can be retried

### LLM Integration (Optional)

When an LLM API key is configured, the system can:
- Generate tailored cover letters per application
- Answer custom form questions intelligently
- Evaluate job fit before applying

Set your API key:
```bash
export ANTHROPIC_API_KEY="sk-..."
# or
export OPENAI_API_KEY="sk-..."
```

Without an LLM key, applications submit with no cover letter and skip questions that can't be answered from your profile.

## ATS Coverage

| ATS | Method | Companies Using |
|-----|--------|-----------------|
| Greenhouse | Direct API | Anthropic, DeepMind, DoorDash, Stripe, Databricks, ~20 more |
| Lever | Form POST | Mistral AI, Palantir, Plaid, Spotify |
| Ashby | JSON API | OpenAI, Cohere, Confluent, Perplexity AI, Snowflake |
| Workday | Browser | Various enterprise companies |
| Custom | Browser | Amazon, Apple, Netflix, etc. |

## File Structure

```
Argus/apply/
├── __init__.py          # Module exports
├── models.py            # ApplicationRecord, ResumeProfile, CoverLetter
├── profile.py           # Loads apply_profile.yaml, Q&A matching
├── queue.py             # Loads from job_results/, prioritizes
├── tracker.py           # SQLite application status tracking
├── engine.py            # Orchestrator - dispatches to submitters
├── llm.py              # Cover letter generation, form Q&A
└── submitters/
    ├── __init__.py
    ├── base.py          # BaseSubmitter interface, SubmitResult
    ├── greenhouse.py    # Greenhouse API submitter
    ├── lever.py         # Lever form submitter
    ├── ashby.py         # Ashby API submitter
    └── browser.py       # Playwright browser fallback

config/profiles/default/
├── titles.yaml          # Job search preferences
└── apply_profile.yaml   # Application profile (contact, resume, Q&A)

data/
└── applications.db      # SQLite tracker database
```

## Extending

### Adding a new ATS submitter

1. Create `Argus/apply/submitters/myats.py`
2. Extend `BaseSubmitter`
3. Implement `submit()` and `get_job_questions()`
4. Register in `engine.py`'s `_submitters` dict

### Custom Q&A answers

Add keyword patterns to your `apply_profile.yaml`:

```yaml
custom_answers:
  "clearance": "No, I do not hold a security clearance"
  "salary expectations": "Competitive with market rate"
  "programming languages": "Python, Java, C++, Rust"
```

## Responsibility Notice

This tool automates **your own** job applications with **your own** credentials and resume. You are responsible for:
- Accuracy of submitted information
- Compliance with each company's terms of service
- Reviewing applications flagged for human review
- Rate-limiting to avoid overwhelming career portals
