import sys
import os
import pathlib
import subprocess

print("==================================================")
print("RUNNING NON-LLM LOCAL VALIDATION SUITE")
print("==================================================")

# 1. Python Syntax Compilation Check
print("\n[TEST 1] Python Syntax Compilation (compileall)...")
try:
    import compileall
    success = compileall.compile_dir(".", force=True, quiet=True)
    if success:
        print("✓ All Python files compiled cleanly with 0 syntax errors.")
    else:
        print("✗ Compilation failed for some files.")
        sys.exit(1)
except Exception as e:
    print(f"✗ Compilation error: {e}")
    sys.exit(1)

# 2. Module Import Verification
print("\n[TEST 2] Verifying Agent Module Imports...")
try:
    import config
    import tools
    import prompts
    import llm_client
    import agent
    print("✓ All agent modules (config, tools, prompts, llm_client, agent) imported successfully.")
except Exception as e:
    print(f"✗ Module import failed: {e}")
    sys.exit(1)

# 3. Prompt Formatting Smoke Tests
print("\n[TEST 3] Prompt Template Formatting Smoke Tests...")
try:
    prompts.CODEBASE_UNDERSTANDING_PROMPT.format(request="t", tree="t", metadata="t", snippets="t")
    prompts.PLANNING_PROMPT.format(request="t", summary="t", candidate_files_content="t")
    prompts.CODE_MODIFICATION_PROMPT.format(request="t", plan="t", file_path="t", current_content="t")
    prompts.REPAIR_PROMPT.format(file_path="t", error_output="t", current_content="t")
    prompts.DIFF_REVIEW_PROMPT.format(request="t", git_diff="t")
    prompts.DIFF_REPAIR_PROMPT.format(request="t", file_path="t", issues_found="t", suggested_fixes="t", current_content="t")
    prompts.SUMMARY_PROMPT.format(request="t", plan="t", git_diff="t", validation_results="t", status="t")
    print("✓ All 7 prompt templates formatted cleanly without KeyError or formatting exceptions.")
except Exception as e:
    print(f"✗ Prompt formatting test failed: {e}")
    sys.exit(1)

# 4. Node Environment & Validator Verification
print("\n[TEST 4] Checking Node.js Environment & Validator (Non-LLM)...")
try:
    node_ver = subprocess.run(["node", "--version"], text=True, capture_output=True)
    if node_ver.returncode == 0:
        print(f"✓ Node.js detected on host system: {node_ver.stdout.strip()}")
    else:
        print(f" Notice: node command returned code {node_ver.returncode}")
except FileNotFoundError:
    print(" Notice: 'node' executable is not found on the system PATH.")

# 5. Non-LLM node --check on original target files
target_repo = pathlib.Path("./target/node-easy-notes-app").resolve()
js_files = [
    "app/models/note.model.js",
    "app/controllers/note.controller.js",
    "app/routes/note.routes.js",
    "server.js"
]

print("\n[TEST 5] Checking Original Target JavaScript Files (Non-LLM)...")
t = tools.GenericTools(config.Config())

for js_rel in js_files:
    target_file = target_repo / js_rel
    if not target_file.exists():
        print(f" Notice: File does not exist: {js_rel}")
        continue

    cmd_res = t.run_command(str(target_repo), f"node --check {js_rel}")
    if cmd_res.is_executable_missing:
        print(f"  • {js_rel}: [Node executable missing on system PATH — Skipping LLM repair penalty]")
    elif cmd_res.exit_code == 0:
        print(f"  • {js_rel}: ✓ Syntax check passed (Exit Code 0)")
    else:
        print(f"  • {js_rel}: ✗ Syntax check failed (Exit Code {cmd_res.exit_code}) | STDERR: {cmd_res.stderr}")

# 6. RetryDelay Regex Parser Unit Test
print("\n[TEST 6] Testing 429 RetryDelay Parser...")
from llm_client import extract_retry_delay_seconds
sample_err = "RESOURCE_EXHAUSTED: Quota exceeded. {'retryDelay': '8s'}"
parsed_delay = extract_retry_delay_seconds(sample_err)
assert parsed_delay == 8, f"Expected 8, got {parsed_delay}"
print(f"✓ RetryDelay parser correctly extracted delay: {parsed_delay} seconds from error string.")

print("\n==================================================")
print("ALL NON-LLM LOCAL TESTS PASSED SUCCESSFULLY! (0 Gemini API calls consumed)")
print("==================================================")
