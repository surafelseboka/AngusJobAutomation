# 🔭 Argus+ — AI-Powered Job Search & Application Tool

**Argus+** extends the [Argus](https://github.com/mshen1019/Argus) job search crawler with AI-powered resume matching, auto-fill, and application tracking. Find jobs → match skills → generate applications → track everything.

## ✨ Features

| Feature | Description |
|---|---|
| 🔍 **Job Search** | Crawl 55+ company career pages (Greenhouse, Lever, Workday, Amazon, Google, Meta, etc.) |
| 📄 **Resume Parser** | Parse PDF, DOCX, TXT resumes into structured data |
| 🎯 **Skill Matcher** | AI-powered skill matching with scoring (keyword + optional LLM) |
| 📝 **Auto-Fill** | Generate cover letters, answers from your resume |
| 📊 **Application Tracker** | SQLite-based tracker with status history and statistics |
| 🤖 **LLM Enhanced** | Optional OpenAI/Anthropic integration for deeper analysis |

## 🚀 Quick Start

```bash
# Clone and install
git clone https://github.com/mshen1019/Argus.git
cd Argus
pip install -e .

# Install browser automation (for job crawling)
playwright install chromium

# (Optional) Install AI features
pip install -e ".[ai]"
```

## 📖 Usage

### 1. Parse Your Resume

```bash
# Parse and display resume info
argus parse resume.pdf

# Save as JSON for reuse
argus parse resume.pdf -o my_resume.json
```

### 2. Match Skills to Job Descriptions

```bash
# Basic keyword matching
argus match resume.pdf "We are looking for a Senior ML Engineer with 5+ years of experience in Python, PyTorch, and distributed systems..." -t "ML Engineer" -c "Google"

# From a file
argus match resume.pdf job_description.txt -t "ML Engineer" -c "Google"

# With AI-enhanced analysis (needs OPENAI_API_KEY or ANTHROPIC_API_KEY)
argus match resume.pdf job_description.txt -t "ML Engineer" -c "Google" --use-ai
```

**Output:**
```
  Job:       ML Engineer at Google
  Score:     78.5%  (Strong)

  ✅ Matched Skills: python, pytorch, machine learning, docker
  ❌ Missing Skills: distributed systems, kubernetes
  🔄 Partial Matches: docker ≈ containers

  💡 Strong match. Apply and highlight your relevant experience.
```

### 3. Auto-Fill Applications

```bash
# Generate application form from resume
argus autofill resume.pdf -t "ML Engineer" -c "Google" -j job_description.txt -o application.json

# With AI-generated cover letter
argus autofill resume.pdf -t "ML Engineer" -c "Google" -j job_description.txt --use-ai
```

### 4. Track Applications

```bash
# Add an application
argus track add -c "Google" -t "ML Engineer" -u "https://careers.google.com/jobs/123" -s 0.85

# Update status
argus track status 1 applied
argus track status 1 interviewing -n "Phone screen scheduled"

# List all applications
argus track list
argus track list -s applied              # Filter by status
argus track list -c Google               # Filter by company
argus track list --min-score 0.7         # Filter by match score

# Search
argus track search "machine learning"

# View stats
argus track stats

# Export to CSV
argus track export -o my_applications.csv

# Import from Argus job search results
argus track import job_results/default/2024-01-15/Google/jobs.json
```

### 5. Search Jobs (Original Argus)

```bash
# Run job search with default profile
argus search

# Use a custom profile
argus search -p my_profile
```

## 🏗️ Architecture

```
Argus/
├── cli.py                    # Unified CLI entry point
├── orchestrator.py           # Job search coordinator (original)
├── models.py                 # Job data models (original)
├── filter.py                 # Title/location filters (original)
├── store.py                  # Job results storage (original)
├── registry.py               # Company registry (original)
├── resume/                   # NEW: Resume parsing
│   ├── models.py             #   Resume, Experience, Education, Skill
│   └── parser.py             #   PDF/DOCX/TXT parser
├── matcher/                  # NEW: Skill matching
│   └── skill_matcher.py      #   Keyword + LLM matching engine
├── autofill/                 # NEW: Application auto-fill
│   └── engine.py             #   Form generation + cover letters
├── tracker/                  # NEW: Application tracking
│   └── tracker.py            #   SQLite CRUD + stats + export
└── ats/                      # ATS adapters (original)
    ├── greenhouse.py
    ├── lever.py
    ├── workday.py
    └── ... (10 ATS adapters)
```

## ⚙️ Configuration

### Environment Variables

```bash
# For AI features (optional)
export OPENAI_API_KEY="sk-..."
# OR
export ANTHROPIC_API_KEY="sk-ant-..."
```

### Job Search Profiles

Edit `config/profiles/default/titles.yaml`:
```yaml
titles:
  - Software Engineer
locations:
  - California
  - Seattle
  - Remote
exclude_levels:
  - staff
  - principal
```

## 📊 Application Status Flow

```
🔍 Discovered → 🎯 Matched → 📨 Applied → 🗣️ Interviewing → 🎉 Offered
                                    ↓                              ↓
                                   ❌ Rejected                   🚫 Withdrawn
```

## 🧪 Python API

```python
from Argus.resume import ResumeParser
from Argus.matcher import SkillMatcher
from Argus.autofill import AutoFillEngine
from Argus.tracker import ApplicationTracker

# Parse resume
parser = ResumeParser()
resume = parser.parse("resume.pdf")
print(f"Found {len(resume.skills)} skills")

# Match against job
matcher = SkillMatcher()
result = matcher.match(resume, "ML Engineer", job_description, company="Google")
print(f"Score: {result.overall_score:.1%} - {result.recommendation}")

# Auto-fill application
engine = AutoFillEngine()
form = engine.fill(resume, "ML Engineer", "Google", job_description=jd)
form.save("application.json")

# Track application
tracker = ApplicationTracker()
app = tracker.add("Google", "ML Engineer", match_score=result.overall_score)
tracker.update_status(app.id, "applied")
print(tracker.stats())
```

## 📝 License

MIT
