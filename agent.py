import argparse
import sys
import os
import pathlib
import re
from typing import Dict, Any, List, Tuple
from config import Config
from llm_client import LLMClient, clean_and_parse_json
from tools import GenericTools, CommandResult
import prompts

DEFAULT_REQUEST = "Improve the application so users can better organise and search their notes."
DEFAULT_REPO_URL = "https://github.com/callicoder/node-easy-notes-app"
DEFAULT_TARGET_DIR = "./target/node-easy-notes-app"

class CodingAgent:
    """Bounded, tool-using AI coding agent for codebase exploration, implementation, and validation."""

    def __init__(self, repo_path: str, request: str, repo_url: str = "", config: Config = None):
        self.config = config or Config()
        self.tools = GenericTools(self.config)
        self.client = LLMClient(self.config)
        self.request = request
        self.repo_url = repo_url or DEFAULT_REPO_URL
        self.repo_path_input = repo_path
        self.repo_path = ""
        self.backup_contents: Dict[str, str] = {}
        self.plan: Dict[str, Any] = {}
        self.codebase_summary: str = ""
        self.overall_status: str = "FAILED"

    def run(self) -> bool:
        """Execute the 7-phase agent loop."""
        print("\n==================================================")
        print("CONVERSAI LABS — AI CODING AGENT EXECUTION")
        print("==================================================")
        print(f"Target Requirement: \"{self.request}\"\n")

        try:
            # Step 1: Explore
            self._phase_1_explore()

            # Step 2: Understand
            self._phase_2_understand()

            # Step 3: Plan
            self._phase_3_plan()

            # Step 4: Implement
            self._phase_4_implement()

            # Step 5: Validate
            val_success, val_results = self._phase_5_validate()

            # Step 6: Review Diff & Actionable Repair Loop
            diff_approved, git_diff_text = self._phase_6_review_diff()

            # Check for Git Repository metadata errors
            has_git_error = "[GIT ERROR]" in git_diff_text or "not a git repository" in git_diff_text.lower()

            # Strict Status Propagation: SUCCESS only if val_success, diff_approved, AND no git error
            if val_success and diff_approved and not has_git_error:
                self.overall_status = "SUCCESS"
            elif val_success:
                self.overall_status = "COMPLETED WITH WARNINGS"
            else:
                self.overall_status = "FAILED"

            # Step 7: Summary
            self._phase_7_summary(git_diff_text, val_results)

            return self.overall_status == "SUCCESS"
        except Exception as e:
            print(f"\n[ERROR] Catastrophic agent error: {e}")
            print("[ROLLBACK] Initiating safety rollback of modified files...")
            self._rollback_changes()
            self.overall_status = "FAILED"
            return False

    def _rollback_changes(self) -> None:
        """Rollback modified files to original state if an unrecoverable failure occurs."""
        if not self.backup_contents:
            print("[ROLLBACK] No backup contents recorded.")
            return

        for rel_path, original_content in self.backup_contents.items():
            try:
                self.tools.write_file(self.repo_path, rel_path, original_content)
                print(f"[ROLLBACK] Restored original content for: {rel_path}")
            except Exception as rollback_err:
                print(f"[ROLLBACK ERROR] Failed to restore {rel_path}: {rollback_err}")

    def _phase_1_explore(self) -> None:
        """Phase 1: Explore repository structure and metadata."""
        print("==================================================")
        print("STEP 1 — EXPLORING REPOSITORY")
        print("==================================================")

        if self.repo_url and not os.path.exists(self.repo_path_input):
            self.repo_path = self.tools.clone_repo_if_needed(self.repo_url, self.repo_path_input)
        else:
            self.repo_path = self.tools.clone_repo_if_needed(self.repo_path_input, self.repo_path_input)

        print("[EXPLORE] Inspecting repository structure...")
        tree = self.tools.explore_repository(self.repo_path)
        print("\nDiscovered Repository Structure:")
        print(tree)
        print("--------------------------------------------------\n")

    def _phase_2_understand(self) -> None:
        """Phase 2: Understand codebase architecture dynamically from discovered files and imports."""
        print("==================================================")
        print("STEP 2 — UNDERSTANDING CODEBASE")
        print("==================================================")

        metadata = ""
        try:
            print("[READ] package.json")
            metadata = self.tools.read_file(self.repo_path, "package.json")
        except Exception as e:
            metadata = f"package.json not found or unreadable: {e}"

        tree = self.tools.explore_repository(self.repo_path)
        snippets = []

        entry_file = "server.js"
        if '"main":' in metadata:
            match = re.search(r'"main":\s*"([^"]+)"', metadata)
            if match:
                entry_file = match.group(1)

        try:
            print(f"[READ] {entry_file}")
            entry_content = self.tools.read_file(self.repo_path, entry_file)
            snippets.append(f"--- ENTRY POINT: {entry_file} ---\n{entry_content}\n")

            requires = re.findall(r"require\(['\"](\.\/[^'\"]+)['\"]\)", entry_content)
            for req_path in requires:
                rel_req = req_path.lstrip("./")
                if not rel_req.endswith(".js"):
                    rel_req += ".js"
                try:
                    print(f"[READ] {rel_req}")
                    req_content = self.tools.read_file(self.repo_path, rel_req)
                    snippets.append(f"--- IMPORTED MODULE: {rel_req} ---\n{req_content}\n")
                except Exception:
                    pass
        except Exception as e:
            snippets.append(f"Entry point inspection notice: {e}")

        base = pathlib.Path(self.repo_path).resolve()
        for root, _, files in os.walk(base):
            for file in files:
                if file.endswith(".js") and not file.startswith("."):
                    file_path = pathlib.Path(root) / file
                    rel_p = str(file_path.relative_to(base)).replace("\\", "/")
                    if rel_p not in [entry_file] and any(kw in rel_p for kw in ["controller", "model", "route", "service"]):
                        try:
                            print(f"[READ] {rel_p}")
                            content = self.tools.read_file(self.repo_path, rel_p)
                            snippets.append(f"--- DISCOVERED FILE: {rel_p} ---\n{content}\n")
                        except Exception:
                            pass

        prompt = prompts.CODEBASE_UNDERSTANDING_PROMPT.format(
            request=self.request,
            tree=tree,
            metadata=metadata,
            snippets="\n".join(snippets)
        )

        print("[UNDERSTAND] Analyzing codebase architecture with LLM...")
        self.codebase_summary = self.client.generate(prompt)
        print("\nCodebase Summary:")
        print(self.codebase_summary)
        print("--------------------------------------------------\n")

    def _phase_3_plan(self) -> None:
        """Phase 3: Formulate technical execution plan."""
        print("==================================================")
        print("STEP 3 — CREATING EXECUTION PLAN")
        print("==================================================")

        base = pathlib.Path(self.repo_path).resolve()
        candidate_files = []
        for root, _, files in os.walk(base):
            for file in files:
                if file.endswith(".js") and not file.startswith("."):
                    rel_p = str(pathlib.Path(root).relative_to(base)).replace("\\", "/")
                    if rel_p != "node_modules":
                        candidate_files.append(rel_p)

        candidate_contents = []
        for file_rel in candidate_files:
            try:
                content = self.tools.read_file(self.repo_path, file_rel)
                candidate_contents.append(f"--- FILE: {file_rel} ---\n{content}\n")
            except Exception:
                pass

        prompt = prompts.PLANNING_PROMPT.format(
            request=self.request,
            summary=self.codebase_summary,
            candidate_files_content="\n".join(candidate_contents)
        )

        print("[PLAN] Requesting structured execution plan from LLM...")
        raw_plan = self.client.generate(prompt)
        self.plan = clean_and_parse_json(raw_plan)

        files_to_modify = self.plan.get("files", [])
        print(f"[PLAN] {len(files_to_modify)} files likely require modification:")
        for item in files_to_modify:
            print(f"  • {item.get('path')}: {item.get('reason')}")

        print("\nStructured Execution Plan:")
        print(f"Interpretation: {self.plan.get('interpretation')}")
        print(f"Approach: {self.plan.get('approach')}")
        print("--------------------------------------------------\n")

    def _phase_4_implement(self) -> None:
        """Phase 4: Modify target codebase according to execution plan."""
        print("==================================================")
        print("STEP 4 — IMPLEMENTING")
        print("==================================================")

        files_to_modify = self.plan.get("files", [])
        for file_info in files_to_modify:
            rel_path = file_info.get("path")
            reason = file_info.get("reason", "Implementation requirement")

            current_content = ""
            try:
                current_content = self.tools.read_file(self.repo_path, rel_path)
                self.backup_contents[rel_path] = current_content
            except Exception:
                current_content = "// New file"

            print(f"[EDIT] {rel_path}\n       └─ {reason}")

            prompt = prompts.CODE_MODIFICATION_PROMPT.format(
                request=self.request,
                plan=self.plan,
                file_path=rel_path,
                current_content=current_content
            )

            updated_code = self.client.generate(prompt)

            if updated_code.startswith("```"):
                lines = updated_code.splitlines()
                if lines[0].startswith("```"):
                    lines = lines[1:]
                if lines and lines[-1].startswith("```"):
                    lines = lines[:-1]
                updated_code = "\n".join(lines).strip()

            self.tools.write_file(self.repo_path, rel_path, updated_code)

        print("[EDIT] All planned file modifications applied successfully.")
        print("--------------------------------------------------\n")

    def _phase_5_validate(self) -> Tuple[bool, str]:
        """Phase 5: Validate modifications via syntax check and test script with bounded repair loop."""
        print("==================================================")
        print("STEP 5 — VALIDATING IMPLEMENTATION")
        print("==================================================")

        print("[VALIDATE] Running syntax and build validations...")
        files_to_modify = self.plan.get("files", [])
        validation_results = []
        overall_success = True

        for file_info in files_to_modify:
            rel_path = file_info.get("path")
            if rel_path.endswith(".js"):
                check_cmd = f"node --check {rel_path}"
                print(f"[VALIDATE] Executing: {check_cmd}")

                cmd_res: CommandResult = self.tools.run_command(self.repo_path, check_cmd)

                if cmd_res.is_executable_missing:
                    print(f"[VALIDATE] Notice: 'node' executable is not installed or not found on PATH.")
                    print(f"[VALIDATE] Skipping code repair since validator infrastructure is unavailable.")
                    validation_results.append(f"Validation for {rel_path}:\n[SKIPPED - Node executable missing on system PATH]")
                    continue

                if cmd_res.is_execution_error:
                    print(f"[VALIDATE] Command Execution Error: {cmd_res.stderr}")
                    validation_results.append(f"Validation for {rel_path}:\n[EXECUTION ERROR: {cmd_res.stderr}]")
                    continue

                print(f"[VALIDATE] Exit Code: {cmd_res.exit_code}")
                if cmd_res.stdout:
                    print(f"[VALIDATE] STDOUT:\n{cmd_res.stdout}")
                if cmd_res.stderr:
                    print(f"[VALIDATE] STDERR:\n{cmd_res.stderr}")

                validation_results.append(f"Validation for {rel_path}:\n{cmd_res.to_string()}")

                if cmd_res.exit_code != 0:
                    err_msg = cmd_res.stderr or cmd_res.stdout or f"Exit code {cmd_res.exit_code}"
                    print(f"[WARNING] Syntax check failed (Exit Code {cmd_res.exit_code}) for {rel_path}.")
                    print(f"[VALIDATE] Capturing validation error log for code repair...")

                    repaired = self._attempt_repair(rel_path, err_msg)
                    if not repaired:
                        overall_success = False

        try:
            pkg_json = self.tools.read_file(self.repo_path, "package.json")
            if '"test":' in pkg_json:
                if 'echo "Error: no test specified"' in pkg_json or ("exit 1" in pkg_json and "echo" in pkg_json):
                    validation_results.append("npm test notice: Default unconfigured test template detected (Skipped test failure penalty).")
                    print("[VALIDATE] npm test is an unconfigured default template. Skipping test failure penalty.")
                else:
                    print("[VALIDATE] Running 'npm test'...")
                    test_res = self.tools.run_command(self.repo_path, "npm test")
                    print(f"[VALIDATE] npm test Exit Code: {test_res.exit_code}")
                    if test_res.stdout:
                        print(f"[VALIDATE] npm test STDOUT:\n{test_res.stdout}")
                    if test_res.stderr:
                        print(f"[VALIDATE] npm test STDERR:\n{test_res.stderr}")

                    validation_results.append(f"npm test output:\n{test_res.to_string()}")
                    if test_res.exit_code != 0:
                        print("[WARNING] Real test suite execution failed.")
                        overall_success = False
        except Exception as e:
            validation_results.append(f"npm test check notice: {e}")

        if overall_success:
            print("[VALIDATE] Validation completed successfully!")
        else:
            print("[VALIDATE] Validation finished with errors/warnings.")

        print("--------------------------------------------------\n")
        return overall_success, "\n\n".join(validation_results)

    def _attempt_repair(self, file_path: str, error_output: str) -> bool:
        """Bounded repair loop for fixing syntax or logic errors (Max 2 attempts)."""
        for attempt in range(1, self.config.max_repair_attempts + 1):
            print(f"[REPAIR] Agent code repair attempt {attempt}/{self.config.max_repair_attempts} for {file_path}...")
            current_content = self.tools.read_file(self.repo_path, file_path)

            prompt = prompts.REPAIR_PROMPT.format(
                file_path=file_path,
                error_output=error_output,
                current_content=current_content
            )

            corrected_code = self.client.generate(prompt)

            if corrected_code.startswith("```"):
                lines = corrected_code.splitlines()
                if lines[0].startswith("```"):
                    lines = lines[1:]
                if lines and lines[-1].startswith("```"):
                    lines = lines[:-1]
                corrected_code = "\n".join(lines).strip()

            self.tools.write_file(self.repo_path, file_path, corrected_code)

            check_cmd = f"node --check {file_path}"
            res = self.tools.run_command(self.repo_path, check_cmd)
            if res.exit_code == 0:
                print(f"[REPAIR] Repair successful for {file_path} on attempt {attempt}!")
                return True
            error_output = res.stderr or res.stdout or f"Exit code {res.exit_code}"

        print(f"[REPAIR] Failed to repair {file_path} after {self.config.max_repair_attempts} attempts.")
        return False

    def _phase_6_review_diff(self) -> Tuple[bool, str]:
        """Phase 6: Inspect git diff and execute actionable review-repair cycle."""
        print("==================================================")
        print("STEP 6 — REVIEWING CHANGES")
        print("==================================================")

        print("[DIFF] Inspecting modifications...")
        git_diff_text = self.tools.get_git_diff(self.repo_path)
        print(git_diff_text)

        has_git_error = "[GIT ERROR]" in git_diff_text or "not a git repository" in git_diff_text.lower()
        if has_git_error:
            print("[DIFF WARNING] Git metadata error detected. Diff review approval set to False.")
            return False, git_diff_text

        prompt = prompts.DIFF_REVIEW_PROMPT.format(
            request=self.request,
            git_diff=git_diff_text
        )

        diff_approved = True
        try:
            raw_review = self.client.generate(prompt)
            review_json = clean_and_parse_json(raw_review)
            verdict = review_json.get("verdict", "APPROVED").upper()
            issues_found = review_json.get("issues_found", [])
            target_files = review_json.get("target_files", [])
            suggested_fixes = review_json.get("suggested_fixes", "")

            print(f"\n[DIFF REVIEW VERDICT]: {verdict}")
            if issues_found:
                print("Issues Found in Review:")
                for issue in issues_found:
                    print(f"  • {issue}")

            if verdict == "NEEDS_REPAIR" and target_files:
                diff_approved = self._attempt_diff_repair(target_files, issues_found, suggested_fixes)
            elif verdict == "NEEDS_REPAIR":
                diff_approved = False
        except Exception as e:
            print(f"[WARNING] Diff review evaluation exception: {e}")
            diff_approved = False

        print("--------------------------------------------------\n")
        return diff_approved, git_diff_text

    def _attempt_diff_repair(self, target_files: List[str], issues_found: List[str], suggested_fixes: str) -> bool:
        """Bounded repair cycle triggered by negative diff review verdict."""
        for attempt in range(1, self.config.max_review_repair_attempts + 1):
            print(f"\n[DIFF REPAIR] Diff repair attempt {attempt}/{self.config.max_review_repair_attempts}...")
            for rel_file in target_files:
                try:
                    current_content = self.tools.read_file(self.repo_path, rel_file)
                    print(f"[DIFF REPAIR] Applying targeted fixes to: {rel_file}")

                    prompt = prompts.DIFF_REPAIR_PROMPT.format(
                        request=self.request,
                        file_path=rel_file,
                        issues_found="\n".join(issues_found),
                        suggested_fixes=suggested_fixes,
                        current_content=current_content
                    )

                    repaired_code = self.client.generate(prompt)
                    if repaired_code.startswith("```"):
                        lines = repaired_code.splitlines()
                        if lines[0].startswith("```"):
                            lines = lines[1:]
                        if lines and lines[-1].startswith("```"):
                            lines = lines[:-1]
                        repaired_code = "\n".join(lines).strip()

                    self.tools.write_file(self.repo_path, rel_file, repaired_code)

                    if rel_file.endswith(".js"):
                        res = self.tools.run_command(self.repo_path, f"node --check {rel_file}")
                        if res.exit_code != 0:
                            print(f"[DIFF REPAIR WARNING] Syntax check failed after diff repair for {rel_file}")
                except Exception as e:
                    print(f"[DIFF REPAIR ERROR] Failed to apply repair for {rel_file}: {e}")

            git_diff_text = self.tools.get_git_diff(self.repo_path)
            if "[GIT ERROR]" in git_diff_text:
                return False

            prompt = prompts.DIFF_REVIEW_PROMPT.format(
                request=self.request,
                git_diff=git_diff_text
            )
            try:
                new_review = clean_and_parse_json(self.client.generate(prompt))
                if new_review.get("verdict", "").upper() == "APPROVED":
                    print("[DIFF REPAIR] Diff repair successful! Modifications approved.")
                    return True
            except Exception:
                pass

        print("[DIFF REPAIR] Modifications still flagged after repair cycle limit.")
        return False

    def _phase_7_summary(self, git_diff_text: str, validation_results: str) -> None:
        """Phase 7: Print clean reviewer summary and explicit final status."""
        print("==================================================")
        print("STEP 7 — FINAL SUMMARY")
        print("==================================================")

        prompt = prompts.SUMMARY_PROMPT.format(
            request=self.request,
            plan=self.plan,
            git_diff=git_diff_text,
            validation_results=validation_results,
            status=self.overall_status
        )

        try:
            summary = self.client.generate(prompt)
            print(summary)
        except Exception as e:
            print(f"User Request: {self.request}")
            print(f"Status: {self.overall_status}")
            print(f"Summary generation note: {e}")

        print("\n==================================================")
        if self.overall_status == "SUCCESS":
            print("AGENT COMPLETED SUCCESSFULLY")
        elif self.overall_status == "COMPLETED WITH WARNINGS":
            print("COMPLETED WITH WARNINGS")
        else:
            print("AGENT EXECUTION FAILED")
        print("==================================================")


def main():
    parser = argparse.ArgumentParser(
        description="ConversAI Labs AI Coding Agent — Explore, plan, modify, and validate target repositories."
    )
    parser.add_argument(
        "--repo",
        default=DEFAULT_TARGET_DIR,
        help="Path to the target repository directory (default: ./target/node-easy-notes-app)"
    )
    parser.add_argument(
        "--repo-url",
        default=DEFAULT_REPO_URL,
        help="Git URL of the target repository to clone if not present"
    )
    parser.add_argument(
        "--request",
        default=DEFAULT_REQUEST,
        help="Natural language product requirement to implement"
    )

    args = parser.parse_args()

    agent = CodingAgent(
        repo_path=args.repo,
        request=args.request,
        repo_url=args.repo_url
    )

    success = agent.run()
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
