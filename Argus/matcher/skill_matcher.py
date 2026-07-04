"""AI-powered skill matching between resumes and job descriptions."""

import json
import os
import re
from dataclasses import dataclass, field, asdict
from typing import List, Optional, Dict, Tuple

from ..resume.models import Resume, Skill


@dataclass
class MatchResult:
    job_title: str
    company: str
    job_url: str = ""
    overall_score: float = 0.0
    matched_skills: List[str] = field(default_factory=list)
    missing_skills: List[str] = field(default_factory=list)
    partial_matches: List[str] = field(default_factory=list)
    experience_match: float = 0.0
    education_match: float = 0.0
    recommendation: str = ""
    detailed_analysis: str = ""

    def to_dict(self) -> dict:
        return asdict(self)

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent)

    @property
    def match_level(self) -> str:
        if self.overall_score >= 0.85:
            return "Excellent"
        elif self.overall_score >= 0.70:
            return "Strong"
        elif self.overall_score >= 0.55:
            return "Moderate"
        elif self.overall_score >= 0.40:
            return "Weak"
        return "Poor"


class SkillMatcher:
    """Match resume skills against job descriptions using keyword + optional AI matching."""

    SKILL_SYNONYMS = {
        "python": ["python3", "py"],
        "javascript": ["js", "ecmascript"],
        "typescript": ["ts"],
        "machine learning": ["ml", "statistical learning"],
        "deep learning": ["dl", "neural networks", "neural nets"],
        "natural language processing": ["nlp", "text mining", "text analysis"],
        "computer vision": ["cv", "image recognition", "image processing"],
        "amazon web services": ["aws"],
        "google cloud platform": ["gcp", "google cloud"],
        "ci/cd": ["continuous integration", "continuous deployment", "cicd"],
        "kubernetes": ["k8s"],
        "docker": ["containers", "containerization"],
        "postgresql": ["postgres"],
        "mongodb": ["mongo"],
        "react": ["reactjs", "react.js"],
        "node.js": ["nodejs", "node"],
        "tensorflow": ["tf"],
        "pytorch": ["torch"],
        "large language models": ["llm", "llms"],
    }

    EXPERIENCE_LEVEL_PATTERNS = {
        "intern": (0, 1),
        "junior": (0, 2),
        "entry": (0, 2),
        "mid": (2, 5),
        "senior": (5, 10),
        "staff": (8, 15),
        "principal": (10, 20),
        "lead": (5, 15),
        "manager": (5, 15),
        "director": (10, 20),
        "vp": (15, 25),
    }

    def __init__(self, llm_client=None, llm_model: str = ""):
        self.llm_client = llm_client
        self.llm_model = llm_model
        self._build_synonym_map()

    def _build_synonym_map(self):
        self._synonym_map = {}
        for canonical, synonyms in self.SKILL_SYNONYMS.items():
            self._synonym_map[canonical.lower()] = canonical.lower()
            for syn in synonyms:
                self._synonym_map[syn.lower()] = canonical.lower()

    def _normalize_skill(self, skill: str) -> str:
        skill_lower = skill.lower().strip()
        return self._synonym_map.get(skill_lower, skill_lower)

    def extract_job_requirements(self, job_description: str) -> Dict:
        """Extract structured requirements from a job description."""
        jd_lower = job_description.lower()

        required_skills = set()
        preferred_skills = set()
        experience_years = None
        education_level = None

        years_pattern = re.compile(r"(\d+)\+?\s*(?:years?|yrs?)\s*(?:of)?\s*(?:experience|exp)?")
        years_matches = years_pattern.findall(jd_lower)
        if years_matches:
            experience_years = max(int(y) for y in years_matches)

        edu_patterns = {
            "phd": re.compile(r"ph\.?d|doctorate|doctoral", re.IGNORECASE),
            "masters": re.compile(r"master'?s?\s*(?:degree)?|m\.?s\.?\s|m\.?b\.?a", re.IGNORECASE),
            "bachelors": re.compile(r"bachelor'?s?\s*(?:degree)?|b\.?s\.?\s|b\.?a\.?\s|undergraduate", re.IGNORECASE),
        }
        for level, pattern in edu_patterns.items():
            if pattern.search(job_description):
                education_level = level
                break

        all_known_skills = set()
        from ..resume.parser import ResumeParser
        for category_skills in ResumeParser.SKILL_CATEGORIES.values():
            all_known_skills.update(category_skills)
        for canonical, synonyms in self.SKILL_SYNONYMS.items():
            all_known_skills.add(canonical)
            all_known_skills.update(synonyms)

        for skill in all_known_skills:
            if skill.lower() in jd_lower:
                required_skills.add(self._normalize_skill(skill))

        req_section = self._extract_section(job_description, [
            "required", "requirements", "must have", "qualifications",
        ])
        pref_section = self._extract_section(job_description, [
            "preferred", "nice to have", "bonus", "desired", "plus",
        ])

        if pref_section:
            for skill in list(required_skills):
                if skill in pref_section.lower() and skill not in (req_section or "").lower():
                    required_skills.discard(skill)
                    preferred_skills.add(skill)

        return {
            "required_skills": list(required_skills),
            "preferred_skills": list(preferred_skills),
            "experience_years": experience_years,
            "education_level": education_level,
        }

    def _extract_section(self, text: str, headers: List[str]) -> Optional[str]:
        lines = text.split("\n")
        capturing = False
        section_lines = []

        for line in lines:
            line_lower = line.strip().lower().rstrip(":")
            if any(h in line_lower for h in headers):
                capturing = True
                continue
            elif capturing:
                if line.strip() and (
                    line.strip()[0].isupper() and len(line.strip().split()) <= 4
                    and not line.strip().startswith(("•", "-", "·", "*", "●"))
                ):
                    break
                section_lines.append(line)

        return "\n".join(section_lines) if section_lines else None

    def match(self, resume: Resume, job_title: str, job_description: str,
              company: str = "", job_url: str = "") -> MatchResult:
        """Match a resume against a job description and return a scored result."""

        requirements = self.extract_job_requirements(job_description)
        resume_skills = {self._normalize_skill(s.name) for s in resume.skills}

        required_skills = set(requirements["required_skills"])
        preferred_skills = set(requirements["preferred_skills"])
        all_job_skills = required_skills | preferred_skills

        matched = resume_skills & all_job_skills
        missing_required = required_skills - resume_skills
        missing_preferred = preferred_skills - resume_skills

        partial = set()
        for miss in list(missing_required) + list(missing_preferred):
            for res_skill in resume_skills:
                if (miss in res_skill or res_skill in miss) and miss != res_skill:
                    partial.add(f"{res_skill} ≈ {miss}")

        if all_job_skills:
            req_weight = 0.7
            pref_weight = 0.3
            req_score = (len(matched & required_skills) / len(required_skills)) if required_skills else 1.0
            pref_score = (len(matched & preferred_skills) / len(preferred_skills)) if preferred_skills else 1.0
            skill_score = req_weight * req_score + pref_weight * pref_score
        else:
            skill_score = 0.5

        exp_score = self._score_experience(resume, requirements.get("experience_years"))
        edu_score = self._score_education(resume, requirements.get("education_level"))

        overall = 0.50 * skill_score + 0.30 * exp_score + 0.20 * edu_score

        result = MatchResult(
            job_title=job_title,
            company=company,
            job_url=job_url,
            overall_score=round(overall, 3),
            matched_skills=sorted(matched),
            missing_skills=sorted(missing_required),
            partial_matches=sorted(partial),
            experience_match=round(exp_score, 3),
            education_match=round(edu_score, 3),
        )

        result.recommendation = self._generate_recommendation(result)

        if self.llm_client:
            result = self._enhance_with_llm(result, resume, job_description)

        return result

    def match_batch(self, resume: Resume, jobs: List[Dict]) -> List[MatchResult]:
        """Match resume against multiple job descriptions. Returns sorted by score."""
        results = []
        for job in jobs:
            result = self.match(
                resume=resume,
                job_title=job.get("title", ""),
                job_description=job.get("description", ""),
                company=job.get("company", ""),
                job_url=job.get("url", ""),
            )
            results.append(result)
        return sorted(results, key=lambda r: r.overall_score, reverse=True)

    def _score_experience(self, resume: Resume, required_years: Optional[int]) -> float:
        if required_years is None:
            return 0.7
        actual_years = len(resume.experience)
        if actual_years >= required_years:
            return 1.0
        elif actual_years >= required_years * 0.7:
            return 0.8
        elif actual_years >= required_years * 0.5:
            return 0.5
        return 0.3

    def _score_education(self, resume: Resume, required_level: Optional[str]) -> float:
        if required_level is None:
            return 0.7

        level_scores = {"phd": 3, "masters": 2, "bachelors": 1}
        required_score = level_scores.get(required_level, 1)

        actual_score = 0
        for edu in resume.education:
            degree_lower = edu.degree.lower()
            if any(kw in degree_lower for kw in ["ph.d", "phd", "doctor"]):
                actual_score = max(actual_score, 3)
            elif any(kw in degree_lower for kw in ["master", "m.s", "ms", "mba"]):
                actual_score = max(actual_score, 2)
            elif any(kw in degree_lower for kw in ["bachelor", "b.s", "bs", "b.a", "ba"]):
                actual_score = max(actual_score, 1)

        if actual_score >= required_score:
            return 1.0
        elif actual_score == required_score - 1:
            return 0.7
        return 0.4

    def _generate_recommendation(self, result: MatchResult) -> str:
        if result.overall_score >= 0.85:
            return "Excellent match! You should definitely apply."
        elif result.overall_score >= 0.70:
            return "Strong match. Apply and highlight your relevant experience."
        elif result.overall_score >= 0.55:
            msg = "Moderate match."
            if result.missing_skills:
                top_missing = result.missing_skills[:3]
                msg += f" Consider brushing up on: {', '.join(top_missing)}."
            return msg
        elif result.overall_score >= 0.40:
            return "Weak match. Consider gaining more skills before applying."
        return "Poor match. This role may not align with your current profile."

    def _enhance_with_llm(self, result: MatchResult, resume: Resume,
                          job_description: str) -> MatchResult:
        """Use LLM to provide deeper analysis."""
        if not self.llm_client:
            return result

        prompt = f"""Analyze this job match and provide a brief, actionable analysis.

Resume Skills: {', '.join(resume.skill_names)}
Latest Role: {resume.latest_title} at {resume.latest_company}
Education: {', '.join(e.degree + ' from ' + e.school for e in resume.education)}

Job: {result.job_title} at {result.company}
Job Description (first 2000 chars): {job_description[:2000]}

Matched Skills: {', '.join(result.matched_skills)}
Missing Skills: {', '.join(result.missing_skills)}
Current Score: {result.overall_score}

Provide:
1. A 2-3 sentence analysis of the match quality
2. Top 3 specific actions to strengthen this application
3. Any transferable skills from the resume that weren't captured in keyword matching"""

        try:
            if hasattr(self.llm_client, "chat"):
                response = self.llm_client.chat.completions.create(
                    model=self.llm_model or "gpt-4o-mini",
                    messages=[{"role": "user", "content": prompt}],
                    max_tokens=500,
                )
                result.detailed_analysis = response.choices[0].message.content
            elif hasattr(self.llm_client, "messages"):
                response = self.llm_client.messages.create(
                    model=self.llm_model or "claude-sonnet-4-20250514",
                    max_tokens=500,
                    messages=[{"role": "user", "content": prompt}],
                )
                result.detailed_analysis = response.content[0].text
        except Exception as e:
            result.detailed_analysis = f"LLM analysis unavailable: {e}"

        return result
