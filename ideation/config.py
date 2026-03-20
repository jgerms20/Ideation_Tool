from dataclasses import dataclass
from dotenv import load_dotenv
import os
import sys

load_dotenv()


@dataclass
class Settings:
    anthropic_api_key: str
    notion_api_key: str
    notion_database_id: str
    claude_model: str = "claude-sonnet-4-20250514"


def get_settings() -> Settings:
    api_key = os.getenv("ANTHROPIC_API_KEY")
    notion_key = os.getenv("NOTION_API_KEY")
    notion_db = os.getenv("NOTION_DATABASE_ID")

    missing = []
    if not api_key:
        missing.append("ANTHROPIC_API_KEY")
    if not notion_key:
        missing.append("NOTION_API_KEY")
    if not notion_db:
        missing.append("NOTION_DATABASE_ID")

    if missing:
        print(f"Missing required env vars: {', '.join(missing)}")
        print("Copy .env.example to .env and fill in your values.")
        sys.exit(1)

    return Settings(
        anthropic_api_key=api_key,
        notion_api_key=notion_key,
        notion_database_id=notion_db,
        claude_model=os.getenv("CLAUDE_MODEL", "claude-sonnet-4-20250514"),
    )
