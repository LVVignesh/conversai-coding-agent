import os
from dataclasses import dataclass, field
from typing import List
from dotenv import load_dotenv

# Load environment variables from .env if present
load_dotenv()

@dataclass
class Config:
    """Agent configuration parameters and safety settings."""

    # LLM Settings
    llm_provider: str = field(default_factory=lambda: os.getenv("LLM_PROVIDER", "gemini").lower())
    gemini_api_key: str = field(default_factory=lambda: os.getenv("GEMINI_API_KEY", ""))
    gemini_model: str = field(default_factory=lambda: os.getenv("GEMINI_MODEL", "gemini-2.5-flash"))

    # Agent Limits
    max_repair_attempts: int = 2
    max_review_repair_attempts: int = 1
    max_file_size_kb: int = 500

    # Directory exclusion filters for exploration
    exclude_dirs: List[str] = field(default_factory=lambda: [
        ".git",
        "node_modules",
        "venv",
        ".venv",
        "__pycache__",
        "dist",
        "build",
        "coverage",
        ".idea",
        ".vscode"
    ])

    # Command allowlist for safe command execution (Strict matching only)
    allowlisted_commands: List[str] = field(default_factory=lambda: [
        "npm test",
        "npm run test",
        "npm run build",
        "npm run lint",
        "git diff",
        "git status",
        "git log"
    ])

    def validate(self) -> None:
        """Ensure required Gemini credentials exist."""
        if not self.gemini_api_key:
            raise ValueError(
                "GEMINI_API_KEY environment variable is missing!\n"
                "Please configure your key in .env or environment variables.\n"
                "Example: GEMINI_API_KEY=your_gemini_api_key_here"
            )
