from pathlib import Path

from dotenv import load_dotenv


# Locate the project's root .env file.
PROJECT_ROOT = Path(__file__).resolve().parents[1]

load_dotenv(PROJECT_ROOT / ".env")