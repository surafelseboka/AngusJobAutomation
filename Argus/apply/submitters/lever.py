"""Lever ATS application submitter.

Lever job boards accept applications via form POST to /apply endpoints.
"""

import re
from pathlib import Path
from typing import Optional, Dict, Any, List

from .base import BaseSubmitter, SubmitResult
from ..models import ApplicationRecord, ResumeProfile


class LeverSubmitter(BaseSubmitter):
    """Submit applications via Lever's job board."""

    ATS_TYPE = "lever"

    LEVER_BASE = "https://jobs.lever.co"

    def _extract_company_and_job_id(self, job_url: str) -> tuple:
        """Extract company slug and job ID from Lever URL.

        Supports:
        - https://jobs.lever.co/COMPANY/JOB_UUID
        - https://jobs.lever.co/COMPANY/JOB_UUID/apply

        Returns:
            Tuple of (company_slug, job_id) or (None, None).
        """
        match = re.search(
            r"jobs\.lever\.co/([^/]+)/([a-f0-9-]+)",
            job_url,
        )
        if match:
            return match.group(1), match.group(2)
        return None, None

    def get_job_questions(self, record: ApplicationRecord) -> List[Dict[str, Any]]:
        """Fetch custom questions from Lever job application page.

        Lever doesn't have a public questions API, so we scrape the /apply page.

        Args:
            record: Application record.

        Returns:
            List of question dictionaries.
        """
        company, job_id = self._extract_company_and_job_id(record.job_url)
        if not company or not job_id:
            return []

        # Lever's apply page contains the form fields
        apply_url = f"{self.LEVER_BASE}/{company}/{job_id}/apply"

        try:
            response = self.client.get(apply_url)
            if response.status_code != 200:
                return []

            # Parse custom questions from the HTML form
            # Lever uses a consistent form structure
            questions = self._parse_form_fields(response.text)
            return questions

        except Exception as e:
            print(f"  Error fetching Lever questions: {e}")
            return []

    def _parse_form_fields(self, html: str) -> List[Dict[str, Any]]:
        """Parse custom form fields from Lever apply page HTML.

        Args:
            html: Raw HTML of the apply page.

        Returns:
            List of question dictionaries.
        """
        questions = []

        # Find custom question blocks
        # Lever wraps custom Qs in <div class="application-additional">
        custom_section = re.search(
            r'class="application-additional"(.*?)(?=class="application-|$)',
            html,
            re.DOTALL,
        )
        if not custom_section:
            return questions

        section_html = custom_section.group(1)

        # Extract individual fields
        field_blocks = re.findall(
            r'<li[^>]*class="application-question[^"]*"[^>]*>(.*?)</li>',
            section_html,
            re.DOTALL,
        )

        for i, block in enumerate(field_blocks):
            label_match = re.search(r"<label[^>]*>(.*?)</label>", block, re.DOTALL)
            label = label_match.group(1).strip() if label_match else f"Question {i+1}"
            label = re.sub(r"<[^>]+>", "", label).strip()

            # Determine field type
            if "<select" in block:
                field_type = "select"
                options = re.findall(r'<option[^>]*value="([^"]*)"[^>]*>([^<]*)</option>', block)
                option_list = [{"id": v, "label": l} for v, l in options if v]
            elif "textarea" in block:
                field_type = "textarea"
                option_list = []
            elif 'type="file"' in block:
                field_type = "file"
                option_list = []
            else:
                field_type = "text"
                option_list = []

            required = "required" in block.lower()

            questions.append({
                "id": f"cards[{i}]",
                "label": label,
                "type": field_type,
                "required": required,
                "options": option_list,
            })

        return questions

    def submit(
        self,
        record: ApplicationRecord,
        profile: ResumeProfile,
        cover_letter: str = "",
        resume_path: Optional[str] = None,
    ) -> SubmitResult:
        """Submit application via Lever's apply endpoint.

        Args:
            record: Application record.
            profile: User profile data.
            cover_letter: Cover letter text.
            resume_path: Path to resume PDF.

        Returns:
            SubmitResult.
        """
        company, job_id = self._extract_company_and_job_id(record.job_url)
        if not company or not job_id:
            return SubmitResult.fail(
                f"Could not extract company/job ID from URL: {record.job_url}"
            )

        submit_url = f"{self.LEVER_BASE}/{company}/{job_id}/apply"

        # Build form data (Lever's standard fields)
        form_data = {
            "name": f"{profile.first_name} {profile.last_name}",
            "email": profile.email,
            "phone": profile.phone,
            "org": "",  # Current company (optional)
            "urls[LinkedIn]": profile.linkedin_url,
            "urls[GitHub]": profile.github_url,
            "urls[Portfolio]": profile.portfolio_url,
            "comments": cover_letter,  # Lever uses 'comments' for cover letter
        }

        # Remove empty values
        form_data = {k: v for k, v in form_data.items() if v}

        # Prepare file upload
        files = {}
        if resume_path and Path(resume_path).exists():
            resume_file = Path(resume_path)
            files["resume"] = (
                resume_file.name,
                open(resume_file, "rb"),
                "application/pdf",
            )

        try:
            response = self.client.post(
                submit_url,
                data=form_data,
                files=files if files else None,
            )

            # Lever typically returns 200 with a redirect on success,
            # or 200 with the form page if there are errors
            if response.status_code in (200, 301, 302):
                # Check if response indicates success
                if "thank" in response.text.lower() or response.status_code in (301, 302):
                    return SubmitResult.ok(
                        confirmation_id=f"lever-{job_id}",
                        response_code=response.status_code,
                    )
                elif "error" in response.text.lower() or "required" in response.text.lower():
                    return SubmitResult.review(
                        "Form submission returned validation errors",
                        response_code=response.status_code,
                    )
                else:
                    # Ambiguous response - flag for review
                    return SubmitResult.review(
                        "Submission completed but success not confirmed",
                        response_code=response.status_code,
                    )
            else:
                return SubmitResult.fail(
                    f"HTTP {response.status_code}: {response.text[:200]}",
                    response_code=response.status_code,
                )

        except Exception as e:
            return SubmitResult.fail(f"Request error: {e}")
        finally:
            for _, file_tuple in files.items():
                if hasattr(file_tuple[1], "close"):
                    file_tuple[1].close()
