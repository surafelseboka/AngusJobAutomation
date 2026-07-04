"""Base submitter interface for ATS-specific application submission."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Optional, Dict, Any, List
import httpx

from ..models import ApplicationRecord, ResumeProfile


@dataclass
class SubmitResult:
    """Result of an application submission attempt."""

    success: bool
    confirmation_id: str = ""
    error: str = ""
    requires_review: bool = False
    details: Dict[str, Any] = field(default_factory=dict)

    @classmethod
    def ok(cls, confirmation_id: str = "", **details) -> "SubmitResult":
        """Create a successful result."""
        return cls(success=True, confirmation_id=confirmation_id, details=details)

    @classmethod
    def fail(cls, error: str, **details) -> "SubmitResult":
        """Create a failed result."""
        return cls(success=False, error=error, details=details)

    @classmethod
    def review(cls, reason: str, **details) -> "SubmitResult":
        """Create a result requiring human review."""
        return cls(success=False, requires_review=True, error=reason, details=details)


class BaseSubmitter(ABC):
    """Abstract base class for ATS application submitters."""

    # Override in subclasses
    ATS_TYPE: str = "unknown"

    def __init__(self, timeout: float = 30.0):
        """Initialize submitter.

        Args:
            timeout: HTTP request timeout in seconds.
        """
        self.timeout = timeout
        self._client: Optional[httpx.Client] = None

    @property
    def client(self) -> httpx.Client:
        """Get or create HTTP client."""
        if self._client is None:
            self._client = httpx.Client(
                timeout=self.timeout,
                headers={
                    "User-Agent": (
                        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) "
                        "Chrome/120.0.0.0 Safari/537.36"
                    )
                },
                follow_redirects=True,
            )
        return self._client

    @abstractmethod
    def submit(
        self,
        record: ApplicationRecord,
        profile: ResumeProfile,
        cover_letter: str = "",
        resume_path: Optional[str] = None,
    ) -> SubmitResult:
        """Submit a job application.

        Args:
            record: The application record with job details.
            profile: User's resume profile data.
            cover_letter: Generated cover letter text.
            resume_path: Path to resume file (PDF).

        Returns:
            SubmitResult indicating success or failure.
        """
        pass

    def can_handle(self, record: ApplicationRecord) -> bool:
        """Check if this submitter can handle the given application.

        Args:
            record: Application record to check.

        Returns:
            True if this submitter supports the ATS type.
        """
        return record.ats_type == self.ATS_TYPE

    @abstractmethod
    def get_job_questions(self, record: ApplicationRecord) -> List[Dict[str, Any]]:
        """Fetch custom questions for a job posting.

        Args:
            record: Application record with job URL.

        Returns:
            List of question dictionaries with keys:
            - id: question identifier
            - label: question text
            - type: 'text', 'select', 'multi_select', 'textarea', 'file'
            - required: bool
            - options: list of options (for select/multi_select)
        """
        pass

    def close(self) -> None:
        """Clean up resources."""
        if self._client is not None:
            self._client.close()
            self._client = None

    def __enter__(self) -> "BaseSubmitter":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()
