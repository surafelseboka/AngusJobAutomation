"""Greenhouse ATS application submitter.

Greenhouse has a public application API that accepts multipart form submissions.
Reference: https://developers.greenhouse.io/job-board.html#submit-application
"""

import re
from pathlib import Path
from typing import Optional, Dict, Any, List

from .base import BaseSubmitter, SubmitResult
from ..models import ApplicationRecord, ResumeProfile


class GreenhouseSubmitter(BaseSubmitter):
    """Submit applications via Greenhouse's job board API."""

    ATS_TYPE = "greenhouse"

    # Greenhouse API base URLs
    BOARDS_API = "https://boards-api.greenhouse.io/v1/boards"

    def _extract_board_and_job_id(self, job_url: str) -> tuple:
        """Extract board token and job ID from Greenhouse URL.

        Supports formats:
        - https://boards.greenhouse.io/COMPANY/jobs/JOB_ID
        - https://job-boards.greenhouse.io/COMPANY/jobs/JOB_ID
        - https://COMPANY.com/careers/job?gh_jid=JOB_ID (embedded)

        Returns:
            Tuple of (board_token, job_id) or (None, None).
        """
        # Direct greenhouse URLs (preferred — these support form submission)
        match = re.search(
            r"(?:boards|job-boards)\.greenhouse\.io/([^/]+)/jobs/(\d+)",
            job_url,
        )
        if match:
            return match.group(1), match.group(2)

        # Embedded with gh_jid parameter (company's own domain)
        match = re.search(r"gh_jid=(\d+)", job_url)
        if match:
            # Try to extract board from URL path
            board_match = re.search(
                r"(?:boards|job-boards)\.greenhouse\.io/([^/]+)", job_url
            )
            if board_match:
                return board_match.group(1), match.group(1)

            # Mark as embedded (board unknown from URL alone)
            return None, match.group(1)

        return None, None

    @property
    def _is_direct_greenhouse_url(self) -> bool:
        """Check helper — set during submit."""
        return getattr(self, "_current_is_direct", False)

    def _get_board_token(self, record: ApplicationRecord) -> Optional[str]:
        """Try to determine board token from record or URL."""
        board, _ = self._extract_board_and_job_id(record.job_url)
        if board:
            return board

        # Fall back to company name (lowercased, no spaces)
        return record.company.lower().replace(" ", "")

    def get_job_questions(self, record: ApplicationRecord) -> List[Dict[str, Any]]:
        """Fetch custom questions for a Greenhouse job.

        Uses the Greenhouse boards API to get job-specific questions.

        Args:
            record: Application record.

        Returns:
            List of question dictionaries.
        """
        board_token = self._get_board_token(record)
        _, job_id = self._extract_board_and_job_id(record.job_url)

        if not board_token or not job_id:
            return []

        try:
            url = f"{self.BOARDS_API}/{board_token}/jobs/{job_id}"
            response = self.client.get(url, params={"questions": "true"})

            if response.status_code != 200:
                return []

            data = response.json()
            questions = []

            for q in data.get("questions", []):
                question = {
                    "id": str(q.get("id", "")),
                    "label": q.get("label", ""),
                    "type": self._map_field_type(q.get("fields", [{}])[0].get("type", "")),
                    "required": q.get("required", False),
                    "options": [],
                }

                # Extract options for select fields
                fields = q.get("fields", [])
                if fields and "values" in fields[0]:
                    question["options"] = [
                        {"id": v.get("value"), "label": v.get("label", "")}
                        for v in fields[0]["values"]
                    ]

                questions.append(question)

            return questions

        except Exception as e:
            print(f"  Error fetching questions: {e}")
            return []

    def _map_field_type(self, gh_type: str) -> str:
        """Map Greenhouse field type to our standard types."""
        mapping = {
            "input_text": "text",
            "textarea": "textarea",
            "input_file": "file",
            "multi_value_single_select": "select",
            "multi_value_multi_select": "multi_select",
        }
        return mapping.get(gh_type, "text")

    def submit(
        self,
        record: ApplicationRecord,
        profile: ResumeProfile,
        cover_letter: str = "",
        resume_path: Optional[str] = None,
    ) -> SubmitResult:
        """Submit application via Greenhouse's public web form.

        Uses the same endpoint that the Greenhouse job board UI uses,
        which does NOT require an API key.

        For embedded URLs (company's own domain with gh_jid param),
        flags for review since those companies control their own apply flow.

        Args:
            record: Application record.
            profile: User profile data.
            cover_letter: Cover letter text.
            resume_path: Path to resume PDF.

        Returns:
            SubmitResult.
        """
        board_token, job_id = self._extract_board_and_job_id(record.job_url)

        if not job_id:
            return SubmitResult.fail(
                f"Could not extract job ID from URL: {record.job_url}"
            )

        # If board_token is None, this is an embedded URL on the company's domain
        # These companies don't allow submission via Greenhouse's form endpoint
        if not board_token:
            board_token = self._get_board_token(record)
            # Verify the embed form exists before trying
            test_url = f"https://boards.greenhouse.io/embed/job_app?for={board_token}&token={job_id}"
            try:
                test_resp = self.client.get(test_url)
                if test_resp.status_code == 404:
                    return SubmitResult.review(
                        f"Embedded Greenhouse job — {record.company} requires applying through their portal: {record.job_url}",
                        response_code=404,
                    )
            except Exception:
                pass

        # Use the public web form submission endpoint (no API key needed)
        submit_url = f"https://boards.greenhouse.io/embed/job_app?for={board_token}&token={job_id}"

        # Build multipart form data matching Greenhouse's form field names
        form_data = {
            "job_application[first_name]": profile.first_name,
            "job_application[last_name]": profile.last_name,
            "job_application[email]": profile.email,
            "job_application[phone]": profile.phone,
            "job_application[location]": f"{profile.city}, {profile.state}".strip(", "),
        }

        # URL fields
        if profile.linkedin_url:
            form_data["job_application[urls][LinkedIn]"] = profile.linkedin_url
        if profile.github_url:
            form_data["job_application[urls][GitHub]"] = profile.github_url
        if profile.portfolio_url:
            form_data["job_application[urls][Portfolio]"] = profile.portfolio_url
        if cover_letter:
            form_data["job_application[cover_letter]"] = cover_letter

        # Prepare file upload
        files = {}
        if resume_path and Path(resume_path).exists():
            resume_file = Path(resume_path)
            files["job_application[resume]"] = (
                resume_file.name,
                open(resume_file, "rb"),
                "application/pdf",
            )

        try:
            # First, get the application page to extract any CSRF token or hidden fields
            app_page_url = f"https://boards.greenhouse.io/embed/job_app?for={board_token}&token={job_id}"
            page_response = self.client.get(app_page_url)

            # Extract hidden fields (CSRF token, authenticity_token, etc.)
            hidden_fields = self._extract_hidden_fields(page_response.text)
            form_data.update(hidden_fields)

            # Submit the form
            response = self.client.post(
                app_page_url,
                data=form_data,
                files=files if files else None,
                headers={
                    "Referer": app_page_url,
                    "Origin": "https://boards.greenhouse.io",
                },
            )

            if response.status_code in (200, 301, 302):
                # Check for success indicators in response
                response_text = response.text.lower() if response.text else ""
                if (
                    "thank" in response_text
                    or "success" in response_text
                    or "application has been" in response_text
                    or response.status_code in (301, 302)
                ):
                    return SubmitResult.ok(
                        confirmation_id=f"gh-{board_token}-{job_id}",
                        response_code=response.status_code,
                    )
                elif "error" in response_text or "required" in response_text:
                    return SubmitResult.review(
                        "Form returned validation errors — may need custom question answers",
                        response_code=response.status_code,
                    )
                else:
                    return SubmitResult.review(
                        "Submission completed but success not confirmed — check manually",
                        response_code=response.status_code,
                    )
            elif response.status_code == 422:
                return SubmitResult.review(
                    "Validation failed — likely missing required custom questions",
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
            # Close resume file handle
            for _, file_tuple in files.items():
                if hasattr(file_tuple[1], "close"):
                    file_tuple[1].close()

    def _extract_hidden_fields(self, html: str) -> dict:
        """Extract hidden form fields (CSRF tokens, etc.) from page HTML.

        Args:
            html: Raw HTML of the application form page.

        Returns:
            Dictionary of hidden field names and values.
        """
        fields = {}
        # Find all hidden inputs
        hidden_inputs = re.findall(
            r'<input[^>]+type=["\']hidden["\'][^>]*>',
            html,
            re.IGNORECASE,
        )
        for inp in hidden_inputs:
            name_match = re.search(r'name=["\']([^"\']+)["\']', inp)
            value_match = re.search(r'value=["\']([^"\']*)["\']', inp)
            if name_match:
                name = name_match.group(1)
                value = value_match.group(1) if value_match else ""
                fields[name] = value
        return fields
