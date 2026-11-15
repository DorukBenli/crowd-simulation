"""Compatibility imports; new callers should use social_behaviors."""
from social_behaviors.library import *  # noqa: F401,F403

# Preserve legacy script/resource paths for existing callers.
from pathlib import Path
ROOT = Path(__file__).resolve().parent
