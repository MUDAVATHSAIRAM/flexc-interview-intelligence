#!/usr/bin/env python
"""Django command-line utility for FlexC Interview Intelligence."""
import os
import sys
from pathlib import Path


def main() -> None:
    try:
        from dotenv import load_dotenv
        load_dotenv(Path(__file__).resolve().parent / ".env")
    except ImportError:  # python-dotenv is optional at runtime
        pass
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.development")
    from django.core.management import execute_from_command_line
    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()
