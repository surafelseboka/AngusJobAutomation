"""Data models for the auto-apply module."""

from dataclasses import dataclass, field, asdict
from datetime import datetime
from enum import Enum
from typing import Optional, List, Dict, Any
import json


class ApplicationStatus(Enum):
    """Status of a job application."""

    QUEUED = "queued"
    IN_PROGRESS = "in_progress"
    APPLIED = "applied"
    FAILED = "failed"
    SKIPPED = "skipped"
    REQUIRES_REVIEW = "requires_review"


@dataclass
class ResumeProfile:
    """User profile data for job applications."""

    # Personal info
    first_name: str = ""
    last_name: str = ""
    email: str = ""
    phone: str = ""
    linkedin_url: str = ""
    github_url: str = ""
    portfolio_url: str = ""

    # Location
    city: str = ""
    state: str = ""
    country: str = "United States"

    # Resume
    resume_path: str = ""  # Path to PDF resume

    # Work authorization
    authorized_to_work: bool = True
    requires_sponsorship: bool = False

    # Demographics (optional, for EEO forms)
    gender: str = ""
    race_ethnicity: str = ""
    veteran_status: str = ""
    disability_status: str = ""

    # Common Q&A answers
    years_of_experience: str = ""
    highest_education: str = ""
    desired_salary: str = ""
    available_start_date: str = ""
    willing_to_relocate: bool = True

    # Custom Q&A (question pattern -> answer)
    custom_answers: Dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict:
        """Convert to dictionary."""
        data = asdict(self)
        return data

    @classmethod
    def from_dict(cls, data: dict) -> "ResumeProfile":
        """Create from dictionary."""
        # Filter out unknown keys
        valid_fields = {f.name for f in cls.__dataclass_fields__.values()}
        filtered = {k: v for k, v in data.items() if k in valid_fields}
        return cls(**filtered)


@dataclass
class ApplicationRecord:
    """Record of a job application attempt."""

    # Job identification
    job_url: str
    company: str
    title: str
    location: str = ""

    # Application metadata
    status: str = ApplicationStatus.QUEUED.value
    ats_type: str = ""
    applied_at: Optional[str] = None
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())

    # Submission details
    cover_letter_used: str = ""
    resume_used: str = ""
    confirmation_id: str = ""

    # Error tracking
    error_message: str = ""
    retry_count: int = 0
    max_retries: int = 3

    # Custom fields submitted
    custom_fields: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict:
        """Convert to dictionary."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "ApplicationRecord":
        """Create from dictionary."""
        valid_fields = {f.name for f in cls.__dataclass_fields__.values()}
        filtered = {k: v for k, v in data.items() if k in valid_fields}
        return cls(**filtered)

    @property
    def can_retry(self) -> bool:
        """Check if application can be retried."""
        return (
            self.status == ApplicationStatus.FAILED.value
            and self.retry_count < self.max_retries
        )

    def mark_applied(self, confirmation_id: str = "") -> None:
        """Mark as successfully applied."""
        self.status = ApplicationStatus.APPLIED.value
        self.applied_at = datetime.now().isoformat()
        self.confirmation_id = confirmation_id

    def mark_failed(self, error: str) -> None:
        """Mark as failed with error."""
        self.status = ApplicationStatus.FAILED.value
        self.error_message = error
        self.retry_count += 1

    def mark_skipped(self, reason: str) -> None:
        """Mark as skipped."""
        self.status = ApplicationStatus.SKIPPED.value
        self.error_message = reason


@dataclass
class CoverLetter:
    """Generated cover letter for a specific application."""

    job_url: str
    company: str
    title: str
    content: str
    generated_at: str = field(default_factory=lambda: datetime.now().isoformat())
    model_used: str = ""

    def to_dict(self) -> dict:
        """Convert to dictionary."""
        return asdict(self)
