"""Auto-fill engine for job applications using resume data and LLM."""

import json
from dataclasses import dataclass, field, asdict
from typing import Dict, List, Optional

from ..resume.models import Resume


@dataclass
class ApplicationForm:
    """Represents a filled application form."""
    job_title: str = ""
    company: str = ""
    job_url: str = ""

    # Personal info
    first_name: str = ""
    last_name: str = ""
    email: str = ""
    phone: str = ""
    location: str = ""
    linkedin_url: str = ""
    github_url: str = ""
    website_url: str = ""

    # Professional
    current_title: str = ""
    current_company: str = ""
    years_of_experience: str = ""
    highest_education: str = ""

    # Generated content
    cover_letter: str = ""
    why_interested: str = ""
    biggest_achievement: str = ""
    salary_expectation: str = ""

    # Custom Q&A
    custom_answers: Dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent)

    def save(self, filepath: str) -> None:
        with open(filepath, "w") as f:
            f.write(self.to_json())


class AutoFillEngine:
    """Generate application field answers from resume data, optionally enhanced by LLM."""

    def __init__(self, llm_client=None, llm_model: str = ""):
        self.llm_client = llm_client
        self.llm_model = llm_model

    def fill(self, resume: Resume, job_title: str = "", company: str = "",
             job_url: str = "", job_description: str = "") -> ApplicationForm:
        """Auto-fill application form fields from resume data."""

        name_parts = resume.name.split() if resume.name else []
        first_name = name_parts[0] if name_parts else ""
        last_name = " ".join(name_parts[1:]) if len(name_parts) > 1 else ""

        highest_edu = ""
        if resume.education:
            highest_edu = resume.education[0].degree
            if resume.education[0].field_of_study:
                highest_edu += f" in {resume.education[0].field_of_study}"
            highest_edu += f" — {resume.education[0].school}"

        form = ApplicationForm(
            job_title=job_title,
            company=company,
            job_url=job_url,
            first_name=first_name,
            last_name=last_name,
            email=resume.email,
            phone=resume.phone,
            location=resume.location,
            linkedin_url=resume.linkedin,
            github_url=resume.github,
            website_url=resume.website,
            current_title=resume.latest_title,
            current_company=resume.latest_company,
            years_of_experience=str(len(resume.experience)),
            highest_education=highest_edu,
        )

        if self.llm_client and job_description:
            form = self._generate_llm_content(form, resume, job_description)
        else:
            form.cover_letter = self._generate_basic_cover_letter(resume, job_title, company)
            form.why_interested = self._generate_basic_interest(resume, job_title, company)
            form.biggest_achievement = self._generate_basic_achievement(resume)

        return form

    def answer_question(self, resume: Resume, question: str,
                        job_title: str = "", company: str = "",
                        job_description: str = "") -> str:
        """Answer a custom application question using resume + LLM."""
        if self.llm_client:
            return self._llm_answer_question(resume, question, job_title, company, job_description)
        return self._basic_answer_question(resume, question)

    def _generate_basic_cover_letter(self, resume: Resume, job_title: str, company: str) -> str:
        skills_str = ", ".join(resume.skill_names[:8]) if resume.skills else "various technical skills"
        exp_str = f"as a {resume.latest_title} at {resume.latest_company}" if resume.latest_title else "in the technology industry"

        return f"""Dear Hiring Manager,

I am writing to express my strong interest in the {job_title or 'open'} position at {company or 'your company'}. With my experience {exp_str} and expertise in {skills_str}, I believe I would be a valuable addition to your team.

{resume.summary if resume.summary else f"Throughout my career, I have developed deep expertise in {skills_str}, consistently delivering impactful results."}

I am excited about the opportunity to contribute to {company or 'your organization'} and would welcome the chance to discuss how my background aligns with your needs.

Best regards,
{resume.name}"""

    def _generate_basic_interest(self, resume: Resume, job_title: str, company: str) -> str:
        return (
            f"I am drawn to the {job_title} role at {company} because it aligns perfectly "
            f"with my experience in {', '.join(resume.skill_names[:3]) if resume.skills else 'the field'}. "
            f"I'm eager to bring my background as a {resume.latest_title} to contribute to your team's success."
        )

    def _generate_basic_achievement(self, resume: Resume) -> str:
        if resume.experience and resume.experience[0].highlights:
            return resume.experience[0].highlights[0]
        return (
            f"In my role as {resume.latest_title} at {resume.latest_company}, "
            f"I drove significant impact through my work in {', '.join(resume.skill_names[:3]) if resume.skills else 'my area of expertise'}."
        )

    def _basic_answer_question(self, resume: Resume, question: str) -> str:
        q_lower = question.lower()
        if any(kw in q_lower for kw in ["salary", "compensation", "pay"]):
            return "I am open to discussing compensation that reflects the role's responsibilities and market rates."
        elif any(kw in q_lower for kw in ["remote", "office", "hybrid", "relocate"]):
            return f"I am currently based in {resume.location or 'the US'} and am flexible regarding work arrangements."
        elif any(kw in q_lower for kw in ["start", "available", "notice"]):
            return "I can be available to start within 2-4 weeks of accepting an offer."
        elif any(kw in q_lower for kw in ["sponsor", "visa", "authorization"]):
            return "I am authorized to work in the United States."
        elif any(kw in q_lower for kw in ["strength", "skill"]):
            return f"My key strengths include {', '.join(resume.skill_names[:5]) if resume.skills else 'problem-solving and technical excellence'}."
        return f"Based on my experience as {resume.latest_title}, I can speak to this in detail during an interview."

    def _generate_llm_content(self, form: ApplicationForm, resume: Resume,
                              job_description: str) -> ApplicationForm:
        resume_summary = f"""
Name: {resume.name}
Current Role: {resume.latest_title} at {resume.latest_company}
Skills: {', '.join(resume.skill_names[:15])}
Experience: {'; '.join(f'{e.title} at {e.company}' for e in resume.experience[:3])}
Education: {'; '.join(f'{e.degree} from {e.school}' for e in resume.education)}
Summary: {resume.summary[:300]}"""

        prompts = {
            "cover_letter": f"""Write a concise, professional cover letter (250 words max) for:
Job: {form.job_title} at {form.company}
Job Description: {job_description[:1500]}
Candidate: {resume_summary}
Write in first person. Be specific about how the candidate's skills match. No generic fluff.""",

            "why_interested": f"""In 2-3 sentences, explain why this candidate would be interested in:
Job: {form.job_title} at {form.company}
Job Description: {job_description[:800]}
Candidate Background: {resume_summary}
Be specific and genuine.""",

            "biggest_achievement": f"""In 2-3 sentences, describe the candidate's most relevant achievement for:
Job: {form.job_title} at {form.company}
Candidate: {resume_summary}
Pick the most impressive and relevant accomplishment.""",
        }

        for field_name, prompt in prompts.items():
            try:
                response = self._call_llm(prompt)
                if response:
                    setattr(form, field_name, response)
            except Exception:
                pass

        return form

    def _llm_answer_question(self, resume: Resume, question: str,
                             job_title: str, company: str, job_description: str) -> str:
        prompt = f"""Answer this job application question concisely and professionally:

Question: {question}

Context:
Job: {job_title} at {company}
Job Description: {job_description[:1000]}

Candidate:
Name: {resume.name}
Current Role: {resume.latest_title} at {resume.latest_company}
Skills: {', '.join(resume.skill_names[:10])}
Summary: {resume.summary[:300]}

Answer in first person, 2-4 sentences, specific to the candidate's background."""

        return self._call_llm(prompt) or self._basic_answer_question(resume, question)

    def _call_llm(self, prompt: str) -> Optional[str]:
        if not self.llm_client:
            return None
        try:
            if hasattr(self.llm_client, "chat"):
                response = self.llm_client.chat.completions.create(
                    model=self.llm_model or "gpt-4o-mini",
                    messages=[{"role": "user", "content": prompt}],
                    max_tokens=600,
                )
                return response.choices[0].message.content
            elif hasattr(self.llm_client, "messages"):
                response = self.llm_client.messages.create(
                    model=self.llm_model or "claude-sonnet-4-20250514",
                    max_tokens=600,
                    messages=[{"role": "user", "content": prompt}],
                )
                return response.content[0].text
        except Exception:
            return None
