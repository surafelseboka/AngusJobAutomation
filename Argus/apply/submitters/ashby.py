"""Ashby ATS application submitter.

Ashby provides a JSON API for submitting applications.
"""

import re
import json
from pathlib import Path
from typing import Optional, Dict, Any, List

from .base import BaseSubmitter, SubmitResult
from ..models import ApplicationRecord, ResumeProfile


class AshbySubmitter(BaseSubmitter):
    """Submit applications via Ashby's job board API."""

    ATS_TYPE = "ashby"

    ASHBY_API = "https://jobs.ashbyhq.com/api"

    def _extract_company_and_job_id(self, job_url: str) -> tuple:
        """Extract company slug and job posting ID from Ashby URL.

        Supports:
        - https://jobs.ashbyhq.com/COMPANY/JOB_UUID

        Returns:
            Tuple of (company_slug, job_id) or (None, None).
        """
        match = re.search(
            r"jobs\.ashbyhq\.com/([^/]+)/([a-f0-9-]+)",
            job_url,
        )
        if match:
            return match.group(1), match.group(2)

        # Sometimes just the company slug without specific job ID
        match = re.search(r"jobs\.ashbyhq\.com/([^/]+)", job_url)
        if match:
            return match.group(1), None

        return None, None

    def get_job_questions(self, record: ApplicationRecord) -> List[Dict[str, Any]]:
        """Fetch application form fields from Ashby API.

        Ashby exposes job posting details including custom questions
        via their public API.

        Args:
            record: Application record.

        Returns:
            List of question dictionaries.
        """
        company, job_id = self._extract_company_and_job_id(record.job_url)
        if not company or not job_id:
            return []

        try:
            # Ashby's API endpoint for job application form
            url = f"{self.ASHBY_API}/posting/{job_id}/application-form"
            response = self.client.get(url)

            if response.status_code != 200:
                # Try alternative endpoint format
                url = f"{self.ASHBY_API}/non-user-graphql"
                payload = {
                    "operationName": "ApiJobPostingApplicationForm",
                    "variables": {"jobPostingId": job_id},
                }
                response = self.client.post(url, json=payload)

            if response.status_code != 200:
                return []

            data = response.json()
            return self._parse_form_fields(data)

        except Exception as e:
            print(f"  Error fetching Ashby questions: {e}")
            return []

    def _parse_form_fields(self, data: dict) -> List[Dict[str, Any]]:
        """Parse form fields from Ashby API response.

        Args:
            data: JSON response from Ashby API.

        Returns:
            List of question dictionaries.
        """
        questions = []

        # Ashby returns form sections with fields
        sections = data.get("sections", data.get("data", {}).get("sections", []))
        if not sections and "applicationForm" in str(data):
            # Try nested structure
            form = data.get("data", {}).get("applicationForm", {})
            sections = form.get("sections", [])

        for section in sections:
            fields = section.get("fields", [])
            for field in fields:
                question = {
                    "id": field.get("id", field.get("path", "")),
                    "label": field.get("title", field.get("label", "")),
                    "type": self._map_field_type(field.get("type", "")),
                    "required": field.get("isRequired", False),
                    "options": [],
                }

                # Extract select options
                if "selectableValues" in field:
                    question["options"] = [
                        {"id": v.get("value", v.get("id")), "label": v.get("label", "")}
                        for v in field["selectableValues"]
                    ]

                questions.append(question)

        return questions

    def _map_field_type(self, ashby_type: str) -> str:
        """Map Ashby field type to standard types."""
        mapping = {
            "String": "text",
            "LongText": "textarea",
            "File": "file",
            "ValueSelect": "select",
            "MultiValueSelect": "multi_select",
            "Boolean": "select",
            "Email": "text",
            "Phone": "text",
            "URL": "text",
        }
        return mapping.get(ashby_type, "text")

    def submit(
        self,
        record: ApplicationRecord,
        profile: ResumeProfile,
        cover_letter: str = "",
        resume_path: Optional[str] = None,
    ) -> SubmitResult:
        """Submit application via Ashby's API.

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

        # Ashby application submission endpoint
        submit_url = f"{self.ASHBY_API}/posting/{job_id}/application"

        # Build application payload
        application_data = {
            "firstName": profile.first_name,
            "lastName": profile.last_name,
            "email": profile.email,
            "phoneNumber": profile.phone,
            "linkedInUrl": profile.linkedin_url,
            "githubUrl": profile.github_url,
            "portfolioUrl": profile.portfolio_url,
            "currentLocation": f"{profile.city}, {profile.state}".strip(", "),
        }

        if cover_letter:
            application_data["coverLetter"] = cover_letter

        # Remove empty values
        application_data = {k: v for k, v in application_data.items() if v}

        # Handle file upload
        files = {}
        if resume_path and Path(resume_path).exists():
            resume_file = Path(resume_path)
            files["resume"] = (
                resume_file.name,
                open(resume_file, "rb"),
                "application/pdf",
            )

        try:
            if files:
                # Multipart form submission with file
                response = self.client.post(
                    submit_url,
                    data=application_data,
                    files=files,
                )
            else:
                # JSON submission without file
                response = self.client.post(
                    submit_url,
                    json=application_data,
                )

            if response.status_code in (200, 201):
                result_data = response.json() if response.text else {}
                app_id = str(result_data.get("id", result_data.get("applicationId", "")))
                return SubmitResult.ok(
                    confirmation_id=app_id or f"ashby-{job_id}",
                    response_code=response.status_code,
                )
            elif response.status_code == 400:
                error_data = response.json() if response.text else {}
                return SubmitResult.review(
                    f"Validation error: {error_data}",
                    response_code=response.status_code,
                    response_body=error_data,
                )
            elif response.status_code == 422:
                error_data = response.json() if response.text else {}
                return SubmitResult.fail(
                    f"Unprocessable: {error_data.get('message', response.text[:200])}",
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
