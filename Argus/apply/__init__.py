"""Auto-apply module for Argus job search agent.

This module handles automated job application submission across
multiple ATS platforms (Greenhouse, Lever, Ashby) with browser-based
fallback for custom portals.
"""

from .models import ApplicationRecord, ApplicationStatus, ResumeProfile
from .tracker import ApplicationTracker
from .queue import ApplicationQueue
from .engine import ApplicationEngine

__all__ = [
    "ApplicationRecord",
    "ApplicationStatus",
    "ResumeProfile",
    "ApplicationTracker",
    "ApplicationQueue",
    "ApplicationEngine",
]
