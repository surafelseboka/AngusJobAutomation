"""Profile manager for loading user resume data and Q&A answers."""

import yaml
from pathlib import Path
from typing import Optional

from .models import ResumeProfile


class ProfileManager:
    """Manages user profile data for applications."""

    DEFAULT_PROFILE_DIR = "config/profiles"

    def __init__(self, profile_name: str = "default", config_dir: str = "config"):
        """Initialize profile manager.

        Args:
            profile_name: Name of the profile to load.
            config_dir: Base config directory.
        """
        self.profile_name = profile_name
        self.config_dir = Path(config_dir)
        self.profile_dir = self.config_dir / "profiles" / profile_name
        self._profile: Optional[ResumeProfile] = None

    @property
    def profile(self) -> ResumeProfile:
        """Get the loaded profile, loading from disk if needed."""
        if self._profile is None:
            self._profile = self.load()
        return self._profile

    def load(self) -> ResumeProfile:
        """Load profile from YAML config file.

        Looks for apply_profile.yaml in the profile directory.
        Falls back to config/apply_profile.yaml if not found.

        Returns:
            ResumeProfile instance.
        """
        # Try profile-specific apply config first
        profile_path = self.profile_dir / "apply_profile.yaml"
        if not profile_path.exists():
            # Fall back to global apply profile
            profile_path = self.config_dir / "apply_profile.yaml"

        if not profile_path.exists():
            print(f"Warning: No apply profile found at {profile_path}")
            print("Create one with: python run_apply.py --init-profile")
            return ResumeProfile()

        with open(profile_path, "r") as f:
            data = yaml.safe_load(f) or {}

        return ResumeProfile.from_dict(data)

    def save(self, profile: Optional[ResumeProfile] = None) -> None:
        """Save profile to YAML config file.

        Args:
            profile: Profile to save. Uses current profile if None.
        """
        if profile is not None:
            self._profile = profile

        if self._profile is None:
            return

        # Save to profile-specific directory
        self.profile_dir.mkdir(parents=True, exist_ok=True)
        profile_path = self.profile_dir / "apply_profile.yaml"

        data = self._profile.to_dict()

        with open(profile_path, "w") as f:
            yaml.dump(data, f, default_flow_style=False, sort_keys=False)

        print(f"Profile saved to {profile_path}")

    def get_resume_path(self) -> Optional[Path]:
        """Get resolved path to resume file.

        Returns:
            Path to resume PDF, or None if not configured.
        """
        if not self.profile.resume_path:
            return None

        resume_path = Path(self.profile.resume_path)

        # Try relative to config dir first
        if not resume_path.is_absolute():
            relative = self.config_dir / resume_path
            if relative.exists():
                return relative

        if resume_path.exists():
            return resume_path

        return None

    def get_answer(self, question: str) -> Optional[str]:
        """Look up answer for a common application question.

        Uses fuzzy matching against known Q&A patterns in the profile.

        Args:
            question: The question text from the application form.

        Returns:
            Answer string, or None if no match found.
        """
        question_lower = question.lower().strip()

        # Direct match in custom answers
        for pattern, answer in self.profile.custom_answers.items():
            if pattern.lower() in question_lower:
                return answer

        # Common question patterns
        patterns = {
            "first name": self.profile.first_name,
            "last name": self.profile.last_name,
            "email": self.profile.email,
            "phone": self.profile.phone,
            "linkedin": self.profile.linkedin_url,
            "github": self.profile.github_url,
            "portfolio": self.profile.portfolio_url,
            "website": self.profile.portfolio_url,
            "city": self.profile.city,
            "state": self.profile.state,
            "country": self.profile.country,
            "authorized to work": "Yes" if self.profile.authorized_to_work else "No",
            "work authorization": "Yes" if self.profile.authorized_to_work else "No",
            "sponsorship": "Yes" if self.profile.requires_sponsorship else "No",
            "visa": "Yes" if self.profile.requires_sponsorship else "No",
            "years of experience": self.profile.years_of_experience,
            "education": self.profile.highest_education,
            "salary": self.profile.desired_salary,
            "start date": self.profile.available_start_date,
            "relocate": "Yes" if self.profile.willing_to_relocate else "No",
        }

        for pattern, answer in patterns.items():
            if pattern in question_lower and answer:
                return answer

        return None

    def validate(self) -> list:
        """Validate that required profile fields are filled.

        Returns:
            List of missing required fields.
        """
        required = [
            ("first_name", self.profile.first_name),
            ("last_name", self.profile.last_name),
            ("email", self.profile.email),
            ("phone", self.profile.phone),
            ("resume_path", self.profile.resume_path),
        ]

        missing = [name for name, value in required if not value]
        return missing
