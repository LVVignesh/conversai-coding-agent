import os
import pathlib
import shlex
import subprocess
import shutil
from dataclasses import dataclass
from typing import List, Optional
from git import Repo
from config import Config

@dataclass
class CommandResult:
    """Structured result of a sandboxed command execution."""
    command: str
    exit_code: Optional[int]
    stdout: str
    stderr: str
    is_executable_missing: bool = False
    is_execution_error: bool = False

    def to_string(self) -> str:
        output = [f"COMMAND: {self.command}"]
        if self.is_executable_missing:
            output.append("ERROR: Executable not found on system PATH.")
        elif self.is_execution_error:
            output.append(f"ERROR: Execution failure: {self.stderr}")
        else:
            if self.stdout:
                output.append(f"STDOUT:\n{self.stdout}")
            if self.stderr:
                output.append(f"STDERR:\n{self.stderr}")
            output.append(f"EXIT CODE: {self.exit_code}")
        return "\n".join(output)


class GenericTools:
    """Safe, generic repository manipulation tools for the AI Agent."""

    def __init__(self, config: Optional[Config] = None):
        self.config = config or Config()

    def _resolve_safe_path(self, repo_path: str, relative_path: str) -> pathlib.Path:
        """Resolve and validate path to prevent path traversal outside repo root."""
        base = pathlib.Path(repo_path).resolve()
        target = (base / relative_path).resolve()
        try:
            target.relative_to(base)
        except ValueError:
            raise PermissionError(f"Security Guard: Path '{relative_path}' attempts to traverse outside repository '{repo_path}'.")
        return target

    def explore_repository(self, repo_path: str) -> str:
        """
        Recursively inspect repository structure while skipping heavy/ignored directories.
        Returns a compact ASCII tree string representation.
        """
        base = pathlib.Path(repo_path).resolve()
        if not base.exists() or not base.is_dir():
            raise FileNotFoundError(f"Repository directory does not exist: {repo_path}")

        tree_lines = [f"{base.name}/"]

        def _build_tree(dir_path: pathlib.Path, prefix: str = "") -> None:
            try:
                entries = sorted(list(dir_path.iterdir()), key=lambda e: (not e.is_dir(), e.name.lower()))
            except PermissionError:
                return

            entries = [e for e in entries if e.name not in self.config.exclude_dirs and not e.name.startswith(".")]

            for idx, entry in enumerate(entries):
                is_last = idx == (len(entries) - 1)
                connector = "└── " if is_last else "├── "
                child_prefix = "    " if is_last else "│   "

                if entry.is_dir():
                    tree_lines.append(f"{prefix}{connector}{entry.name}/")
                    _build_tree(entry, prefix + child_prefix)
                else:
                    tree_lines.append(f"{prefix}{connector}{entry.name}")

        _build_tree(base)
        return "\n".join(tree_lines)

    def read_file(self, repo_path: str, relative_path: str) -> str:
        """Read a source/config file safely with path traversal protection."""
        target_file = self._resolve_safe_path(repo_path, relative_path)
        if not target_file.exists():
            raise FileNotFoundError(f"File not found: {relative_path}")
        if not target_file.is_file():
            raise ValueError(f"Path is not a regular file: {relative_path}")

        size_kb = target_file.stat().st_size / 1024
        if size_kb > self.config.max_file_size_kb:
            raise ValueError(f"File '{relative_path}' size ({size_kb:.1f} KB) exceeds allowed limit ({self.config.max_file_size_kb} KB).")

        try:
            return target_file.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            return f"[BINARY FILE SKIPPED: {relative_path}]"

    def search_code(self, repo_path: str, query: str) -> str:
        """Search repository source files for matching query strings or symbols."""
        base = pathlib.Path(repo_path).resolve()
        if not base.exists() or not base.is_dir():
            raise FileNotFoundError(f"Repository directory does not exist: {repo_path}")

        matches = []
        query_lower = query.lower()

        for root, dirs, files in os.walk(base):
            dirs[:] = [d for d in dirs if d not in self.config.exclude_dirs and not d.startswith(".")]

            for file in files:
                if file.startswith("."):
                    continue
                file_path = pathlib.Path(root) / file
                rel_path = file_path.relative_to(base)

                try:
                    content = file_path.read_text(encoding="utf-8", errors="ignore")
                except Exception:
                    continue

                lines = content.splitlines()
                for line_no, line in enumerate(lines, 1):
                    if query_lower in line.lower():
                        matches.append(f"{rel_path}:{line_no}: {line.strip()}")
                        if len(matches) >= 50:
                            matches.append("... [Search results capped at 50 matches]")
                            return "\n".join(matches)

        if not matches:
            return f"No code matches found for query: '{query}'"
        return "\n".join(matches)

    def write_file(self, repo_path: str, relative_path: str, content: str) -> str:
        """Safely write/modify a file within the target repository."""
        target_file = self._resolve_safe_path(repo_path, relative_path)
        target_file.parent.mkdir(parents=True, exist_ok=True)
        target_file.write_text(content, encoding="utf-8")
        return f"Successfully wrote file: {relative_path}"

    def create_file(self, repo_path: str, relative_path: str, content: str) -> str:
        """Safely create a new file inside the repository."""
        target_file = self._resolve_safe_path(repo_path, relative_path)
        if target_file.exists():
            return self.write_file(repo_path, relative_path, content)
        target_file.parent.mkdir(parents=True, exist_ok=True)
        target_file.write_text(content, encoding="utf-8")
        return f"Successfully created new file: {relative_path}"

    def run_command(self, repo_path: str, command: str) -> CommandResult:
        """
        Execute sandboxed development commands using strict allowlisting and shell=False.
        Returns a CommandResult detailing exit code, stdout, stderr, and infrastructure flags.
        """
        base = pathlib.Path(repo_path).resolve()
        cmd_trimmed = command.strip()

        # Handle node --check <file> with strict path verification
        if cmd_trimmed.startswith("node --check "):
            parts = shlex.split(cmd_trimmed)
            if len(parts) != 3 or parts[0] != "node" or parts[1] != "--check":
                raise PermissionError("Invalid 'node --check' format. Usage: node --check <safe-relative-file>")

            target_rel_path = parts[2]
            target_file = self._resolve_safe_path(repo_path, target_rel_path)
            if not target_file.exists() or not target_file.is_file():
                raise FileNotFoundError(f"Target file for node --check does not exist: {target_rel_path}")
            if target_file.suffix.lower() != ".js":
                raise PermissionError(f"node --check is only allowed on .js files: {target_rel_path}")

            args = ["node", "--check", str(target_file)]
        else:
            if cmd_trimmed not in self.config.allowlisted_commands:
                raise PermissionError(
                    f"Security Violation: Command '{command}' is not explicitly allowlisted.\n"
                    f"Allowed commands: {self.config.allowlisted_commands} or 'node --check <file.js>'"
                )
            args = shlex.split(cmd_trimmed)

        try:
            result = subprocess.run(
                args,
                cwd=str(base),
                shell=False,
                text=True,
                capture_output=True,
                timeout=60
            )
            return CommandResult(
                command=cmd_trimmed,
                exit_code=result.returncode,
                stdout=result.stdout.strip(),
                stderr=result.stderr.strip(),
                is_executable_missing=False,
                is_execution_error=False
            )
        except FileNotFoundError as fnf_err:
            return CommandResult(
                command=cmd_trimmed,
                exit_code=None,
                stdout="",
                stderr=f"Executable not found on system PATH: {fnf_err}",
                is_executable_missing=True,
                is_execution_error=True
            )
        except subprocess.TimeoutExpired:
            return CommandResult(
                command=cmd_trimmed,
                exit_code=None,
                stdout="",
                stderr="Command timed out after 60 seconds.",
                is_executable_missing=False,
                is_execution_error=True
            )
        except Exception as e:
            return CommandResult(
                command=cmd_trimmed,
                exit_code=None,
                stdout="",
                stderr=str(e),
                is_executable_missing=False,
                is_execution_error=True
            )

    def get_git_diff(self, repo_path: str) -> str:
        """Inspect git status and git diff for the repository."""
        base = pathlib.Path(repo_path).resolve()
        git_dir = base / ".git"

        if not git_dir.exists():
            return "[GIT ERROR] Target directory is not a valid Git repository (missing .git metadata)."

        try:
            repo = Repo(str(base))
            status = repo.git.status("--short")
            diff = repo.git.diff()
            output = []
            if status:
                output.append("=== GIT STATUS ===")
                output.append(status)
            if diff:
                output.append("=== GIT DIFF ===")
                output.append(diff)
            if not output:
                return "No changes detected in target repository."
            return "\n\n".join(output)
        except Exception as e:
            try:
                status_res = self.run_command(repo_path, "git status")
                diff_res = self.run_command(repo_path, "git diff")
                if status_res.exit_code != 0 or diff_res.exit_code != 0:
                    return f"[GIT ERROR] Failed to execute git commands: {status_res.stderr} {diff_res.stderr}"
                return f"{status_res.to_string()}\n\n{diff_res.to_string()}"
            except Exception as fallback_err:
                return f"[GIT ERROR] Unable to inspect git diff: {e} / {fallback_err}"

    def clone_repo_if_needed(self, repo_url_or_path: str, target_dir: str = "./target/node-easy-notes-app") -> str:
        """
        Clone remote repository using GitPython ensuring full .git metadata is preserved.
        If target_dir exists but lacks .git metadata, re-clones cleanly from upstream.
        """
        target_path = pathlib.Path(target_dir).resolve()
        git_dir = target_path / ".git"

        is_url = repo_url_or_path.startswith("http://") or repo_url_or_path.startswith("https://") or repo_url_or_path.startswith("git@")
        url_to_clone = repo_url_or_path if is_url else "https://github.com/callicoder/node-easy-notes-app"

        # Case 1: Target path exists and has valid .git metadata
        if target_path.exists() and git_dir.exists():
            print(f"[EXPLORE] Verified valid Git repository with .git metadata at '{target_dir}'.")
            return str(target_path)

        # Case 2: Target path exists but is missing .git metadata
        if target_path.exists() and not git_dir.exists():
            print(f"[EXPLORE] Target directory '{target_dir}' exists but lacks .git metadata.")
            print(f"[EXPLORE] Re-cloning from upstream repository '{url_to_clone}' to establish true Git tracking...")
            shutil.rmtree(str(target_path))

        # Case 3: Clone from repository URL
        print(f"[EXPLORE] Cloning repository from '{url_to_clone}' to '{target_dir}'...")
        target_path.parent.mkdir(parents=True, exist_ok=True)
        Repo.clone_from(url_to_clone, str(target_path))
        print(f"[EXPLORE] Repository cloned successfully with full .git metadata.")
        return str(target_path)
