# Drone Show
# Copyright (c) 2026 Sameer Ahmad Ansari.
# Developed by Sameer Ahmad.
# GitHub: https://github.com/sameerahmad005
# All rights reserved.
"""Ownership and application metadata (single source of truth)."""

APP_NAME = "Drone Show"
VERSION = "2.0.0"
COPYRIGHT_OWNER = "Sameer Ahmad Ansari"
DEVELOPER = "Sameer Ahmad"
GITHUB = "https://github.com/sameerahmad005"
WEBSITE = "https://sameerahmadansari.me"
COPYRIGHT = f"Copyright (c) 2026 {COPYRIGHT_OWNER}. All rights reserved."
LICENSE_NAME = "Proprietary - see LICENSE"


def about_text() -> str:
    return (
        f"{APP_NAME} v{VERSION}\n"
        f"{COPYRIGHT}\n"
        f"Developed by {DEVELOPER}\n"
        f"GitHub:  {GITHUB}\n"
        f"Website: {WEBSITE}\n"
        f"License: {LICENSE_NAME}\n"
        "All sound effects and music are synthesised procedurally by this program (original works)."
    )


def video_metadata(title: str = APP_NAME) -> dict:
    """Metadata tags written into exported MP4 files (where the container supports them)."""
    return {
        "title": title,
        "artist": DEVELOPER,
        "author": DEVELOPER,
        "copyright": f"Copyright (c) 2026 {COPYRIGHT_OWNER}",
        "comment": f"Created with {APP_NAME} v{VERSION} by {DEVELOPER} - {GITHUB} - {WEBSITE}",
        "encoder_app": f"{APP_NAME} {VERSION}",
    }
