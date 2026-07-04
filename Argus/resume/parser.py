"""Resume parser supporting PDF and DOCX formats."""

import re
import os
from typing import Optional
from .models import Resume, Experience, Education, Skill


class ResumeParser:
    """Parse resumes from PDF or DOCX files into structured Resume objects."""

    SKILL_CATEGORIES = {
        "programming": [
            "python", "java", "javascript", "typescript", "c++", "c#", "go",
            "rust", "ruby", "php", "swift", "kotlin", "scala", "r", "matlab",
            "sql", "bash", "shell", "perl", "lua", "dart", "elixir", "haskell",
        ],
        "framework": [
            "react", "angular", "vue", "django", "flask", "fastapi", "spring",
            "express", "nextjs", "next.js", "node.js", "nodejs", "rails",
            "tensorflow", "pytorch", "keras", "scikit-learn", "pandas", "numpy",
            "spark", "hadoop", "airflow", "kafka", "celery", "graphql",
        ],
        "cloud": [
            "aws", "azure", "gcp", "docker", "kubernetes", "terraform",
            "cloudformation", "jenkins", "ci/cd", "github actions", "circleci",
            "heroku", "vercel", "netlify", "lambda", "ec2", "s3", "dynamodb",
            "rds", "redshift", "snowflake", "databricks", "sagemaker",
        ],
        "data": [
            "sql", "nosql", "mongodb", "postgresql", "mysql", "redis",
            "elasticsearch", "cassandra", "neo4j", "bigquery", "dbt",
            "etl", "data pipeline", "data warehouse", "data lake",
        ],
        "ml_ai": [
            "machine learning", "deep learning", "nlp", "computer vision",
            "reinforcement learning", "generative ai", "llm", "transformers",
            "bert", "gpt", "rag", "fine-tuning", "mlops", "model deployment",
            "feature engineering", "a/b testing", "recommendation systems",
        ],
        "soft_skill": [
            "leadership", "communication", "teamwork", "problem solving",
            "project management", "agile", "scrum", "mentoring",
        ],
    }

    SECTION_HEADERS = {
        "experience": [
            "experience", "work experience", "professional experience",
            "employment", "work history", "career history",
        ],
        "education": [
            "education", "academic", "academics", "degrees", "qualifications",
        ],
        "skills": [
            "skills", "technical skills", "core competencies", "technologies",
            "tools", "proficiencies", "expertise",
        ],
        "certifications": [
            "certifications", "certificates", "licenses", "credentials",
        ],
        "summary": [
            "summary", "objective", "profile", "about", "professional summary",
            "career objective", "personal statement",
        ],
    }

    EMAIL_PATTERN = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
    PHONE_PATTERN = re.compile(
        r"(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}"
    )
    LINKEDIN_PATTERN = re.compile(
        r"(?:https?://)?(?:www\.)?linkedin\.com/in/[\w-]+"
    )
    GITHUB_PATTERN = re.compile(
        r"(?:https?://)?(?:www\.)?github\.com/[\w-]+"
    )
    URL_PATTERN = re.compile(r"https?://[\w./\-?=&#+]+")
    DATE_PATTERN = re.compile(
        r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|"
        r"Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|"
        r"Dec(?:ember)?)\s*\.?\s*\d{4}|"
        r"\d{1,2}/\d{4}|\d{4}"
    )

    def parse(self, filepath: str) -> Resume:
        ext = os.path.splitext(filepath)[1].lower()
        if ext == ".pdf":
            return self._parse_pdf(filepath)
        elif ext in (".docx", ".doc"):
            return self._parse_docx(filepath)
        elif ext == ".txt":
            return self._parse_text(filepath)
        elif ext == ".json":
            return Resume.load(filepath)
        else:
            raise ValueError(f"Unsupported file format: {ext}. Use PDF, DOCX, TXT, or JSON.")

    def _parse_pdf(self, filepath: str) -> Resume:
        try:
            import pdfplumber
        except ImportError:
            raise ImportError("Install pdfplumber: pip install pdfplumber")

        text = ""
        with pdfplumber.open(filepath) as pdf:
            for page in pdf.pages:
                page_text = page.extract_text()
                if page_text:
                    text += page_text + "\n"

        return self._parse_raw_text(text)

    def _parse_docx(self, filepath: str) -> Resume:
        try:
            from docx import Document
        except ImportError:
            raise ImportError("Install python-docx: pip install python-docx")

        doc = Document(filepath)
        text = "\n".join(para.text for para in doc.paragraphs if para.text.strip())
        return self._parse_raw_text(text)

    def _parse_text(self, filepath: str) -> Resume:
        with open(filepath, "r") as f:
            text = f.read()
        return self._parse_raw_text(text)

    def _parse_raw_text(self, text: str) -> Resume:
        resume = Resume(raw_text=text)

        resume.name = self._extract_name(text)
        resume.email = self._extract_email(text)
        resume.phone = self._extract_phone(text)
        resume.linkedin = self._extract_linkedin(text)
        resume.github = self._extract_github(text)
        resume.website = self._extract_website(text)

        sections = self._split_sections(text)

        resume.summary = self._extract_summary(sections)
        resume.skills = self._extract_skills(sections, text)
        resume.experience = self._extract_experience(sections)
        resume.education = self._extract_education(sections)
        resume.certifications = self._extract_certifications(sections)
        resume.location = self._extract_location(text)

        return resume

    def _extract_name(self, text: str) -> str:
        lines = [l.strip() for l in text.split("\n") if l.strip()]
        if not lines:
            return ""
        first_line = lines[0]
        if not self.EMAIL_PATTERN.search(first_line) and not self.PHONE_PATTERN.search(first_line):
            if len(first_line.split()) <= 5 and len(first_line) < 60:
                return first_line
        return ""

    def _extract_email(self, text: str) -> str:
        match = self.EMAIL_PATTERN.search(text)
        return match.group(0) if match else ""

    def _extract_phone(self, text: str) -> str:
        match = self.PHONE_PATTERN.search(text)
        return match.group(0) if match else ""

    def _extract_linkedin(self, text: str) -> str:
        match = self.LINKEDIN_PATTERN.search(text)
        return match.group(0) if match else ""

    def _extract_github(self, text: str) -> str:
        match = self.GITHUB_PATTERN.search(text)
        return match.group(0) if match else ""

    def _extract_website(self, text: str) -> str:
        urls = self.URL_PATTERN.findall(text)
        for url in urls:
            if "linkedin.com" not in url and "github.com" not in url:
                return url
        return ""

    def _extract_location(self, text: str) -> str:
        lines = text.split("\n")[:8]
        location_patterns = [
            re.compile(
                r"(?:San Francisco|New York|Los Angeles|Seattle|Austin|Chicago|"
                r"Boston|Denver|Portland|Atlanta|Miami|Dallas|Houston|"
                r"Washington|Remote|Hybrid)"
                r"(?:\s*,\s*[A-Z]{2})?",
                re.IGNORECASE,
            ),
            re.compile(r"[A-Z][a-z]+(?:\s[A-Z][a-z]+)?,\s*[A-Z]{2}\s*\d{5}"),
            re.compile(r"[A-Z][a-z]+(?:\s[A-Z][a-z]+)?,\s*[A-Z]{2}"),
        ]
        for line in lines:
            for pattern in location_patterns:
                match = pattern.search(line)
                if match:
                    return match.group(0).strip()
        return ""

    def _split_sections(self, text: str) -> dict:
        sections = {}
        lines = text.split("\n")
        current_section = "header"
        current_content = []

        for line in lines:
            line_stripped = line.strip()
            line_lower = line_stripped.lower().rstrip(":")
            matched_section = None
            for section_name, headers in self.SECTION_HEADERS.items():
                if line_lower in headers:
                    matched_section = section_name
                    break

            if matched_section:
                if current_content:
                    sections[current_section] = "\n".join(current_content)
                current_section = matched_section
                current_content = []
            else:
                current_content.append(line)

        if current_content:
            sections[current_section] = "\n".join(current_content)

        return sections

    def _extract_summary(self, sections: dict) -> str:
        return sections.get("summary", "").strip()

    def _extract_skills(self, sections: dict, full_text: str) -> list:
        skills = []
        seen = set()

        skills_text = sections.get("skills", "").lower()
        if not skills_text:
            skills_text = full_text.lower()

        for category, keywords in self.SKILL_CATEGORIES.items():
            for keyword in keywords:
                if keyword in skills_text and keyword not in seen:
                    seen.add(keyword)
                    skills.append(Skill(name=keyword, category=category))

        return skills

    def _extract_experience(self, sections: dict) -> list:
        experience_text = sections.get("experience", "")
        if not experience_text:
            return []

        experiences = []
        lines = experience_text.split("\n")
        cleaned = [l.strip() for l in lines if l.strip()]

        TITLE_KEYWORDS = [
            "engineer", "developer", "manager", "analyst", "scientist",
            "designer", "architect", "consultant", "director", "lead",
            "intern", "specialist", "coordinator", "member of technical staff",
        ]
        COMPANY_DATE_PATTERN = re.compile(
            r"^(.+?)\s*[|–—]\s*(.+)$"
        )

        i = 0
        while i < len(cleaned):
            line = cleaned[i]

            is_title_line = (
                any(kw in line.lower() for kw in TITLE_KEYWORDS)
                and len(line) < 80
                and not line.startswith(("•", "-", "·", "▪", "*"))
                and not line.lower().startswith("technology stack")
            )

            if is_title_line:
                title = line
                company = ""
                location = ""
                start_date = ""
                end_date = ""

                if i + 1 < len(cleaned):
                    next_line = cleaned[i + 1]
                    cd_match = COMPANY_DATE_PATTERN.match(next_line)
                    if cd_match:
                        company_loc = cd_match.group(1).strip()
                        date_str = cd_match.group(2).strip()
                        loc_parts = company_loc.rsplit(",", 1)
                        company = loc_parts[0].strip()
                        if len(loc_parts) > 1:
                            location = loc_parts[-1].strip()
                            remaining = company_loc.split(",")
                            company = remaining[0].strip()
                            location = ", ".join(p.strip() for p in remaining[1:])
                        dates = self.DATE_PATTERN.findall(date_str)
                        start_date = dates[0] if dates else ""
                        end_date = dates[1] if len(dates) > 1 else ("Present" if "present" in date_str.lower() else (dates[0] if dates else ""))
                        i += 1

                highlights = []
                i += 1
                while i < len(cleaned):
                    bullet = cleaned[i]
                    if any(kw in bullet.lower() for kw in TITLE_KEYWORDS) and len(bullet) < 80 and not bullet.startswith(("•", "-", "·", "▪", "*")) and not bullet.lower().startswith("technology stack"):
                        break
                    if bullet.lower().startswith("technology stack"):
                        i += 1
                        continue
                    text = bullet.lstrip("•-·▪* ").strip()
                    if text:
                        highlights.append(text)
                    i += 1

                experiences.append(Experience(
                    company=company,
                    title=title,
                    start_date=start_date,
                    end_date=end_date,
                    location=location,
                    highlights=highlights,
                ))
            else:
                i += 1

        return experiences

    def _extract_education(self, sections: dict) -> list:
        education_text = sections.get("education", "")
        if not education_text:
            return []

        educations = []
        lines = [l.strip() for l in education_text.split("\n") if l.strip()]

        degree_patterns = [
            re.compile(
                r"(?:Bachelor|Master|Doctor|Ph\.?D|M\.?S\.?|B\.?S\.?|B\.?A\.?|"
                r"M\.?B\.?A\.?|Associate|Diploma)",
                re.IGNORECASE,
            ),
        ]

        current_edu = None
        for line in lines:
            has_degree = any(p.search(line) for p in degree_patterns)
            is_school_line = (
                any(kw in line.lower() for kw in ["university", "college", "institute", "school"])
                or has_degree
            )

            if is_school_line:
                if current_edu:
                    educations.append(current_edu)

                dates = self.DATE_PATTERN.findall(line)
                parts = re.split(r"\s*[|–—,]\s*", line)

                edu = Education(school=parts[0].strip())
                if has_degree:
                    for part in parts:
                        if any(p.search(part) for p in degree_patterns):
                            edu.degree = part.strip()
                            break
                if dates:
                    edu.end_date = dates[-1]
                    if len(dates) > 1:
                        edu.start_date = dates[0]

                current_edu = edu
            elif current_edu:
                if has_degree and not current_edu.degree:
                    current_edu.degree = line
                elif not current_edu.field_of_study:
                    current_edu.field_of_study = line

        if current_edu:
            educations.append(current_edu)

        return educations

    def _extract_certifications(self, sections: dict) -> list:
        cert_text = sections.get("certifications", "")
        if not cert_text:
            return []

        certs = []
        for line in cert_text.split("\n"):
            line = line.strip().lstrip("•-·▪* ")
            if line and len(line) > 3:
                certs.append(line)
        return certs
