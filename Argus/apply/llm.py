"""LLM layer for cover letter generation and form Q&A.

Supports multiple LLM providers (Anthropic Claude, OpenAI GPT).
Falls back gracefully when no LLM is configured.
"""

import os
from typing import Optional, Dict, Any, List

from .models import ResumeProfile


class LLMLayer:
    """LLM-powered text generation for job applications."""

    def __init__(
        self,
        provider: str = "anthropic",
        model: Optional[str] = None,
        api_key: Optional[str] = None,
    ):
        """Initialize LLM layer.

        Args:
            provider: LLM provider ('anthropic', 'openai').
            model: Model name. Defaults to provider's best model.
            api_key: API key. Falls back to environment variables.
        """
        self.provider = provider
        self.model = model or self._default_model()
        self.api_key = api_key or self._get_api_key()
        self._client = None

    def _default_model(self) -> str:
        """Get default model for the provider."""
        defaults = {
            "anthropic": "claude-sonnet-4-20250514",
            "openai": "gpt-4o",
        }
        return defaults.get(self.provider, "claude-sonnet-4-20250514")

    def _get_api_key(self) -> str:
        """Get API key from environment variables."""
        env_vars = {
            "anthropic": "ANTHROPIC_API_KEY",
            "openai": "OPENAI_API_KEY",
        }
        var_name = env_vars.get(self.provider, "ANTHROPIC_API_KEY")
        return os.environ.get(var_name, "")

    @property
    def is_available(self) -> bool:
        """Check if LLM is configured and available."""
        return bool(self.api_key)

    def _get_client(self):
        """Get or create the LLM client."""
        if self._client is not None:
            return self._client

        if not self.api_key:
            raise RuntimeError(
                f"No API key configured for {self.provider}. "
                f"Set the environment variable or pass api_key."
            )

        if self.provider == "anthropic":
            try:
                import anthropic
                self._client = anthropic.Anthropic(api_key=self.api_key)
            except ImportError:
                raise RuntimeError("Install anthropic: pip install anthropic")
        elif self.provider == "openai":
            try:
                import openai
                self._client = openai.OpenAI(api_key=self.api_key)
            except ImportError:
                raise RuntimeError("Install openai: pip install openai")
        else:
            raise ValueError(f"Unsupported provider: {self.provider}")

        return self._client

    def _call(self, system: str, prompt: str, max_tokens: int = 1000) -> str:
        """Make a call to the LLM.

        Args:
            system: System prompt.
            prompt: User prompt.
            max_tokens: Maximum tokens in response.

        Returns:
            Generated text.
        """
        client = self._get_client()

        if self.provider == "anthropic":
            response = client.messages.create(
                model=self.model,
                max_tokens=max_tokens,
                system=system,
                messages=[{"role": "user", "content": prompt}],
            )
            return response.content[0].text

        elif self.provider == "openai":
            response = client.chat.completions.create(
                model=self.model,
                max_tokens=max_tokens,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": prompt},
                ],
            )
            return response.choices[0].message.content

        return ""

    def generate_cover_letter(
        self,
        company: str,
        title: str,
        profile: ResumeProfile,
        job_description: str = "",
        max_words: int = 300,
    ) -> str:
        """Generate a tailored cover letter.

        Args:
            company: Company name.
            title: Job title.
            profile: User's resume profile.
            job_description: Full job description (if available).
            max_words: Maximum word count.

        Returns:
            Generated cover letter text.
        """
        if not self.is_available:
            return ""

        system = (
            "You are a professional cover letter writer. Write concise, "
            "compelling cover letters tailored to the specific role. "
            "Be authentic and avoid generic filler. "
            f"Keep the letter under {max_words} words."
        )

        prompt = f"""Write a cover letter for the following application:

Company: {company}
Position: {title}

Applicant:
- Name: {profile.first_name} {profile.last_name}
- Experience: {profile.years_of_experience} years
- Education: {profile.highest_education}
- Location: {profile.city}, {profile.state}

{f"Job Description: {job_description[:1000]}" if job_description else ""}

Write a professional, concise cover letter (2-3 paragraphs) that:
1. Shows genuine interest in {company} specifically
2. Highlights relevant experience for the {title} role
3. Is conversational but professional
4. Does NOT start with "Dear Hiring Manager" — use a modern opening
"""

        try:
            return self._call(system, prompt, max_tokens=800)
        except Exception as e:
            print(f"  ⚠ Cover letter generation failed: {e}")
            return ""

    def answer_question(
        self,
        question: str,
        profile: ResumeProfile,
        company: str = "",
        title: str = "",
        options: Optional[List[str]] = None,
    ) -> str:
        """Generate an answer to a custom application question.

        Args:
            question: The question text.
            profile: User's resume profile.
            company: Company name for context.
            title: Job title for context.
            options: Available options (for select questions).

        Returns:
            Answer text, or selected option.
        """
        if not self.is_available:
            return ""

        system = (
            "You are helping fill out a job application form. "
            "Provide concise, professional answers. "
            "If options are given, return ONLY the best matching option text exactly."
        )

        prompt = f"""Answer this application question for {company} ({title}):

Question: {question}

Applicant context:
- Name: {profile.first_name} {profile.last_name}
- Experience: {profile.years_of_experience} years
- Education: {profile.highest_education}
- Work authorization: {"Yes" if profile.authorized_to_work else "No"}
- Requires sponsorship: {"Yes" if profile.requires_sponsorship else "No"}

{f"Available options: {options}" if options else ""}

Provide a brief, direct answer (1-3 sentences max, or just the option if multiple choice).
"""

        try:
            return self._call(system, prompt, max_tokens=200)
        except Exception as e:
            print(f"  ⚠ Q&A generation failed: {e}")
            return ""

    def should_apply(
        self,
        title: str,
        company: str,
        location: str,
        description: str = "",
        profile: ResumeProfile = None,
    ) -> tuple:
        """Use LLM to evaluate if the user should apply to this job.

        Args:
            title: Job title.
            company: Company name.
            location: Job location.
            description: Job description.
            profile: User profile for context.

        Returns:
            Tuple of (should_apply: bool, reason: str).
        """
        if not self.is_available:
            return True, "LLM not available — defaulting to apply"

        system = (
            "You are a job search advisor. Evaluate if a candidate should apply. "
            "Return ONLY 'YES' or 'NO' followed by a brief reason (one sentence)."
        )

        prompt = f"""Should this candidate apply?

Job: {title} at {company}
Location: {location}
{f"Description snippet: {description[:500]}" if description else ""}

Candidate:
- Experience: {profile.years_of_experience if profile else "Unknown"} years
- Education: {profile.highest_education if profile else "Unknown"}
- Requires sponsorship: {profile.requires_sponsorship if profile else "Unknown"}

Reply with YES or NO and a one-sentence reason.
"""

        try:
            response = self._call(system, prompt, max_tokens=100)
            should = response.strip().upper().startswith("YES")
            return should, response.strip()
        except Exception:
            return True, "LLM evaluation failed — defaulting to apply"
