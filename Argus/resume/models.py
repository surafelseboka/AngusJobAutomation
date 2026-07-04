"""Data models for parsed resume information."""

from dataclasses import dataclass, field, asdict
from typing import List, Optional
import json


@dataclass
class Skill:
    name: str
    category: str = ""  # e.g. "programming", "framework", "cloud", "soft_skill"
    proficiency: str = ""  # e.g. "expert", "intermediate", "beginner"

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Experience:
    company: str
    title: str
    start_date: str = ""
    end_date: str = ""
    location: str = ""
    description: str = ""
    highlights: List[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)

    @property
    def duration_str(self) -> str:
        if self.start_date and self.end_date:
            return f"{self.start_date} - {self.end_date}"
        elif self.start_date:
            return f"{self.start_date} - Present"
        return ""


@dataclass
class Education:
    school: str
    degree: str = ""
    field_of_study: str = ""
    start_date: str = ""
    end_date: str = ""
    gpa: str = ""
    honors: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Resume:
    name: str = ""
    email: str = ""
    phone: str = ""
    location: str = ""
    linkedin: str = ""
    github: str = ""
    website: str = ""
    summary: str = ""
    skills: List[Skill] = field(default_factory=list)
    experience: List[Experience] = field(default_factory=list)
    education: List[Education] = field(default_factory=list)
    certifications: List[str] = field(default_factory=list)
    raw_text: str = ""

    def to_dict(self) -> dict:
        return asdict(self)

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent)

    @classmethod
    def from_dict(cls, data: dict) -> "Resume":
        skills = [Skill(**s) for s in data.get("skills", [])]
        experience = [Experience(**e) for e in data.get("experience", [])]
        education = [Education(**e) for e in data.get("education", [])]
        return cls(
            name=data.get("name", ""),
            email=data.get("email", ""),
            phone=data.get("phone", ""),
            location=data.get("location", ""),
            linkedin=data.get("linkedin", ""),
            github=data.get("github", ""),
            website=data.get("website", ""),
            summary=data.get("summary", ""),
            skills=skills,
            experience=experience,
            education=education,
            certifications=data.get("certifications", []),
            raw_text=data.get("raw_text", ""),
        )

    @classmethod
    def from_json(cls, json_str: str) -> "Resume":
        return cls.from_dict(json.loads(json_str))

    @property
    def skill_names(self) -> List[str]:
        return [s.name for s in self.skills]

    @property
    def years_of_experience(self) -> int:
        if not self.experience:
            return 0
        return len(self.experience)

    @property
    def latest_title(self) -> str:
        if self.experience:
            return self.experience[0].title
        return ""

    @property
    def latest_company(self) -> str:
        if self.experience:
            return self.experience[0].company
        return ""

    def save(self, filepath: str) -> None:
        with open(filepath, "w") as f:
            f.write(self.to_json())

    @classmethod
    def load(cls, filepath: str) -> "Resume":
        with open(filepath, "r") as f:
            return cls.from_json(f.read())
