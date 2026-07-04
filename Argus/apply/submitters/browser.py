"""Browser-based fallback submitter using Playwright.

Used for ATS platforms that don't have public APIs (Workday, custom portals).
Uses Playwright to automate form filling with LLM assistance for field mapping.
"""

import time
from pathlib import Path
from typing import Optional, Dict, Any, List

from .base import BaseSubmitter, SubmitResult
from ..models import ApplicationRecord, ResumeProfile


class BrowserSubmitter(BaseSubmitter):
    """Submit applications via browser automation (Playwright).

    This is the fallback submitter for ATS platforms that require
    actual browser interaction (Workday, custom career portals, etc.).
    """

    ATS_TYPE = "browser"

    def __init__(
        self,
        timeout: float = 60.0,
        headless: bool = True,
        screenshot_dir: Optional[str] = None,
    ):
        """Initialize browser submitter.

        Args:
            timeout: Page load timeout in seconds.
            headless: Run browser in headless mode.
            screenshot_dir: Directory to save screenshots for debugging.
        """
        super().__init__(timeout=timeout)
        self.headless = headless
        self.screenshot_dir = Path(screenshot_dir) if screenshot_dir else None
        self._browser = None
        self._playwright = None

    def _ensure_browser(self):
        """Ensure Playwright browser is launched."""
        if self._browser is not None:
            return

        try:
            from playwright.sync_api import sync_playwright

            self._playwright = sync_playwright().start()
            self._browser = self._playwright.chromium.launch(
                headless=self.headless,
                args=["--disable-blink-features=AutomationControlled"],
            )
        except ImportError:
            raise RuntimeError(
                "Playwright is required for browser-based submissions. "
                "Install with: pip install playwright && python -m playwright install chromium"
            )

    def _take_screenshot(self, page, name: str) -> Optional[str]:
        """Take a screenshot for debugging.

        Args:
            page: Playwright page.
            name: Screenshot filename (without extension).

        Returns:
            Path to screenshot, or None.
        """
        if not self.screenshot_dir:
            return None

        self.screenshot_dir.mkdir(parents=True, exist_ok=True)
        path = self.screenshot_dir / f"{name}.png"
        page.screenshot(path=str(path))
        return str(path)

    def can_handle(self, record: ApplicationRecord) -> bool:
        """Browser submitter is a fallback for any ATS type."""
        return record.ats_type in ("workday", "custom", "unknown", "browser")

    def get_job_questions(self, record: ApplicationRecord) -> List[Dict[str, Any]]:
        """Inspect the application page for form fields.

        Navigates to the job URL and extracts form elements.

        Args:
            record: Application record.

        Returns:
            List of question dictionaries.
        """
        self._ensure_browser()
        context = self._browser.new_context()
        page = context.new_page()

        try:
            page.goto(record.job_url, timeout=self.timeout * 1000)
            page.wait_for_load_state("networkidle", timeout=15000)
            time.sleep(3)  # Extra wait for SPA rendering

            # Check if form fields are already visible (Greenhouse SPA style)
            email_field = page.locator('#email, input[type="email"]').first
            try:
                if email_field.is_visible(timeout=2000):
                    # Form already present — extract fields directly
                    questions = self._extract_form_fields(page)
                    return questions
            except Exception:
                pass

            # Otherwise try clicking Apply button
            apply_selectors = [
                'button:has-text("Apply")', 'a:has-text("Apply")',
                'button:has-text("Submit")', 'a:has-text("Apply Now")',
            ]
            for selector in apply_selectors:
                try:
                    btn = page.locator(selector).first
                    if btn.is_visible(timeout=1000):
                        btn.click()
                        time.sleep(3)
                        break
                except Exception:
                    continue

            # Extract form fields
            questions = self._extract_form_fields(page)
            return questions

        except Exception as e:
            print(f"  Error inspecting page: {e}")
            return []
        finally:
            context.close()

    def _extract_form_fields(self, page) -> List[Dict[str, Any]]:
        """Extract form fields from the current page.

        Args:
            page: Playwright page with the application form loaded.

        Returns:
            List of question dictionaries.
        """
        questions = []

        # Find all form inputs, selects, textareas
        fields = page.query_selector_all(
            "input[type='text'], input[type='email'], input[type='tel'], "
            "input[type='file'], input[type='url'], "
            "select, textarea"
        )

        for i, field in enumerate(fields):
            tag = field.evaluate("el => el.tagName.toLowerCase()")
            field_type = field.get_attribute("type") or tag

            # Get label
            field_id = field.get_attribute("id") or ""
            label = ""
            if field_id:
                label_el = page.query_selector(f'label[for="{field_id}"]')
                if label_el:
                    label = label_el.inner_text().strip()

            if not label:
                # Try aria-label or placeholder
                label = (
                    field.get_attribute("aria-label")
                    or field.get_attribute("placeholder")
                    or field.get_attribute("name")
                    or f"Field {i+1}"
                )

            # Get options for select elements
            options = []
            if tag == "select":
                option_els = field.query_selector_all("option")
                options = [
                    {"id": el.get_attribute("value") or "", "label": el.inner_text().strip()}
                    for el in option_els
                    if el.get_attribute("value")
                ]

            # Map type
            type_map = {
                "text": "text",
                "email": "text",
                "tel": "text",
                "url": "text",
                "file": "file",
                "select": "select",
                "textarea": "textarea",
            }

            questions.append({
                "id": field.get_attribute("name") or field_id or f"field_{i}",
                "label": label,
                "type": type_map.get(field_type, "text"),
                "required": field.get_attribute("required") is not None,
                "options": options,
            })

        return questions

    def submit(
        self,
        record: ApplicationRecord,
        profile: ResumeProfile,
        cover_letter: str = "",
        resume_path: Optional[str] = None,
    ) -> SubmitResult:
        """Submit application via browser automation.

        Args:
            record: Application record.
            profile: User profile data.
            cover_letter: Cover letter text.
            resume_path: Path to resume PDF.

        Returns:
            SubmitResult.
        """
        self._ensure_browser()
        context = self._browser.new_context()
        page = context.new_page()

        try:
            # Navigate to job page
            page.goto(record.job_url, timeout=self.timeout * 1000)
            page.wait_for_load_state("networkidle", timeout=15000)

            self._take_screenshot(page, f"{record.company}_{record.title}_before")

            # Find and click apply button (try multiple patterns)
            apply_button = None
            button_selectors = [
                'a:has-text("Apply")',
                'button:has-text("Apply")',
                'a:has-text("Submit")',
                'button:has-text("Submit")',
                'button:has-text("Submit Application")',
                'button:has-text("Submit application")',
                'a:has-text("Apply Now")',
                'button:has-text("Apply Now")',
                'a:has-text("Apply for this job")',
                '[data-test="apply-button"]',
                '[class*="apply"]',
            ]

            for selector in button_selectors:
                try:
                    btn = page.locator(selector).first
                    if btn.is_visible(timeout=2000):
                        apply_button = btn
                        break
                except Exception:
                    continue

            if apply_button is None:
                # Maybe the form is already visible (no apply button needed)
                form_visible = page.locator(
                    'input[type="email"], input[name*="email"]'
                ).first
                try:
                    if form_visible.is_visible(timeout=3000):
                        # Form is already showing, skip the button click
                        pass
                    else:
                        return SubmitResult.review(
                            "Could not find Apply button on page",
                            url=record.job_url,
                        )
                except Exception:
                    return SubmitResult.review(
                        "Could not find Apply button or application form on page",
                        url=record.job_url,
                    )
            else:
                apply_button.click()
                page.wait_for_load_state("networkidle", timeout=10000)
                time.sleep(2)  # Wait for dynamic form loading

            # Fill form fields using ID-based selectors (Greenhouse SPA pattern)
            # and fallback to generic selectors for other ATS platforms
            fields_filled = 0

            # --- Standard fields (by ID first, then generic fallbacks) ---
            standard_fields = [
                ('#first_name', ['input[autocomplete="given-name"]', 'input[name*="first" i]'], profile.first_name, "First Name"),
                ('#last_name', ['input[autocomplete="family-name"]', 'input[name*="last" i]'], profile.last_name, "Last Name"),
                ('#email', ['input[type="email"]', 'input[autocomplete="email"]', 'input[name*="email" i]'], profile.email, "Email"),
                ('#phone', ['input[type="tel"]', 'input[name*="phone" i]'], profile.phone, "Phone"),
            ]

            for id_sel, fallbacks, value, label in standard_fields:
                if not value:
                    continue
                for selector in [id_sel] + fallbacks:
                    try:
                        field = page.locator(selector).first
                        if field.is_visible(timeout=1000):
                            field.fill(value)
                            fields_filled += 1
                            print(f"    ✓ {label}")
                            break
                    except Exception:
                        continue

            # --- Upload resume ---
            if resume_path and Path(resume_path).exists():
                try:
                    file_input = page.locator('#resume, input[type="file"]').first
                    if file_input.count() > 0:
                        file_input.set_input_files(resume_path)
                        fields_filled += 1
                        print(f"    ✓ Resume uploaded")
                        time.sleep(2)  # Wait for upload processing
                except Exception as e:
                    print(f"    ✗ Resume upload failed: {e}")

            # --- URL fields (LinkedIn, GitHub, Website) ---
            url_fields = [
                (['[aria-label*="LinkedIn" i]', 'input[id*="linkedin" i]'], profile.linkedin_url, "LinkedIn"),
                (['[aria-label*="GitHub" i]', 'input[id*="github" i]'], profile.github_url, "GitHub"),
                (['[aria-label*="Website" i]', 'input[id*="website" i]', 'input[name*="portfolio" i]'], profile.portfolio_url, "Website"),
            ]

            for selectors, value, label in url_fields:
                if not value:
                    continue
                for selector in selectors:
                    try:
                        field = page.locator(selector).first
                        if field.is_visible(timeout=1000):
                            field.fill(value)
                            fields_filled += 1
                            print(f"    ✓ {label}")
                            break
                    except Exception:
                        continue

            # --- Custom questions: match by label text against profile answers ---
            labels = page.query_selector_all('label')
            for lbl in labels:
                try:
                    label_text = lbl.inner_text().strip()
                    if not label_text or len(label_text) < 5:
                        continue

                    # Get answer from profile's custom_answers + built-in patterns
                    answer = self._match_question_answer(label_text, profile)
                    if not answer:
                        continue

                    # Find associated input field
                    for_id = lbl.get_attribute('for')
                    if not for_id:
                        continue

                    field = page.locator(f'#{for_id}')
                    if not field.is_visible(timeout=500):
                        continue

                    tag = field.evaluate('el => el.tagName.toLowerCase()')
                    autocomplete = field.get_attribute('autocomplete') or ''

                    if tag == 'textarea':
                        field.fill(answer)
                        fields_filled += 1
                        print(f"    ✓ {label_text[:50]}")
                    elif autocomplete == 'off':
                        # React dropdown — click to open, then select option
                        field.click()
                        time.sleep(0.5)
                        option = page.locator(f'[role="option"]:has-text("{answer}"), li:has-text("{answer}")').first
                        try:
                            if option.is_visible(timeout=1500):
                                option.click()
                                fields_filled += 1
                                print(f"    ✓ {label_text[:40]} → {answer}")
                            else:
                                # Fallback: type into the field
                                field.fill(answer)
                                fields_filled += 1
                                print(f"    ✓ {label_text[:50]}")
                        except Exception:
                            field.fill(answer)
                            fields_filled += 1
                    else:
                        field.fill(answer)
                        fields_filled += 1
                        print(f"    ✓ {label_text[:50]}")
                except Exception:
                    continue

            # --- Cover letter (textarea) ---
            if cover_letter:
                cover_selectors = [
                    'textarea[aria-label*="Why" i]',
                    'textarea[aria-label*="cover" i]',
                    'textarea[id*="cover" i]',
                ]
                for selector in cover_selectors:
                    try:
                        textarea = page.locator(selector).first
                        if textarea.is_visible(timeout=1000):
                            textarea.fill(cover_letter)
                            fields_filled += 1
                            print(f"    ✓ Cover letter")
                            break
                    except Exception:
                        continue

            self._take_screenshot(page, f"{record.company}_{record.title}_filled")

            if fields_filled == 0:
                return SubmitResult.review(
                    "Could not fill any form fields — form structure may need manual review",
                    url=record.job_url,
                )

            # Look for submit button (but DON'T click it — flag for review)
            # This is a safety measure: browser-based submissions are risky
            submit_button = page.locator(
                'button[type="submit"], button:has-text("Submit"), '
                'input[type="submit"]'
            ).first

            if not submit_button.is_visible(timeout=3000):
                return SubmitResult.review(
                    f"Form filled ({fields_filled} fields) but no submit button found",
                    fields_filled=fields_filled,
                )

            # For safety: require explicit opt-in for auto-submit via browser
            # In production, you'd call submit_button.click() here
            return SubmitResult.review(
                f"Form filled ({fields_filled} fields) — ready for manual submission",
                fields_filled=fields_filled,
                url=page.url,
            )

        except Exception as e:
            self._take_screenshot(page, f"{record.company}_error")
            return SubmitResult.fail(f"Browser error: {e}")
        finally:
            context.close()

    def _match_question_answer(self, question: str, profile: ResumeProfile) -> Optional[str]:
        """Match a form question to a profile answer.

        Args:
            question: The label/question text.
            profile: User profile.

        Returns:
            Answer string, or None if no match.
        """
        q = question.lower().strip()

        # Check custom answers first
        for pattern, answer in profile.custom_answers.items():
            if pattern.lower() in q:
                return answer

        # Built-in question patterns
        patterns = {
            "visa sponsorship": "No" if not profile.requires_sponsorship else "Yes",
            "require visa": "No" if not profile.requires_sponsorship else "Yes",
            "require sponsorship": "No" if not profile.requires_sponsorship else "Yes",
            "authorized to work": "Yes" if profile.authorized_to_work else "No",
            "work authorization": "Yes" if profile.authorized_to_work else "No",
            "open to relocation": "Yes" if profile.willing_to_relocate else "No",
            "relocat": "Yes" if profile.willing_to_relocate else "No",
            "earliest": profile.available_start_date or "2 weeks",
            "start date": profile.available_start_date or "2 weeks",
            "linkedin": profile.linkedin_url,
            "github": profile.github_url,
            "website": profile.portfolio_url,
            "in-person": "Yes",
            "on-site": "Yes",
            "interviewed": "No",
            "interviewed at": "No",
            "how did you hear": "Company career page",
        }

        for pattern, answer in patterns.items():
            if pattern in q and answer:
                return answer

        return None

    def close(self) -> None:
        """Clean up browser resources."""
        super().close()
        if self._browser:
            self._browser.close()
            self._browser = None
        if self._playwright:
            self._playwright.stop()
            self._playwright = None
