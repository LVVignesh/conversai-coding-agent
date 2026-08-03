# ConversAI Labs AI Coding Agent

An autonomous, tool-using AI coding agent written in Python 3.11+ that explores unfamiliar target codebases, formulates technical execution plans, modifies source files to implement natural language product requirements, validates changes, and reports diff summaries.

---

## Architecture Overview

The agent is built as a **bounded agentic pipeline inspired by ReAct**. This intentional design choice balances LLM intelligence with deterministic software engineering controls:
- **Deterministic Pipeline**: High-level execution lifecycle is controlled in Python to guarantee safety, bounded API usage, and predictable validation.
- **Dynamic In-Phase Reasoning**: The LLM reasons within specific execution phases (exploration analysis, JSON planning, code generation, diff review).

```
                      +-----------------------------+
                      |   CLI User Product Request  |
                      +--------------+--------------+
                                     |
                                     v
                  +----------------------------------+
                  |  CodingAgent Orchestrator        |
                  |  (agent.py)                      |
                  +--------------+-------------------+
                                 |
         +-----------------------+-----------------------+
         |                       |                       |
         v                       v                       v
+------------------+   +-------------------+   +-------------------+
|  llm_client.py   |   |     tools.py      |   |    prompts.py     |
|  Google GenAI    |   |  Safe Tool Suite  |   | Context & Format  |
|  (Gemini-only)   |   |  (shell=False)    |   | Prompt Templates  |
+------------------+   +-------------------+   +-------------------+
         |                       |                       |
         +-----------------------+-----------------------+
                                 |
                                 v
                  +----------------------------------+
                  |   Target Repository (Node.js)    |
                  +----------------------------------+
```

---

## Agent Workflow

The agent operates in 7 sequential phases with clean, concise console feedback:

1. **[EXPLORE] Repository Discovery**: Clones target repo if remote URL given, recursively scans files (ignoring heavy folders like `node_modules`, `.git`), and outputs a compact tree.
2. **[UNDERSTAND] Codebase Architecture**: Reads `package.json` and entry points (`server.js`), inspects imported modules dynamically, and queries LLM for a grounded codebase architecture summary.
3. **[PLAN] Structured Execution Plan**: Reads candidate files, prompts LLM for a structured JSON plan specifying file modifications and validation steps.
4. **[IMPLEMENT] Complete Code Generation**: Backs up original file contents in memory for safety rollback, prompts LLM for full updated source code (preserving existing style and endpoints), and writes files.
5. **[VALIDATE] Validation & Self-Repair**: Runs syntax checks (`node --check <file>`) and `npm test`. If errors occur, executes a bounded repair loop (`MAX_REPAIR_ATTEMPTS = 2`).
6. **[DIFF] Actionable Diff Review**: Captures `git status` and `git diff`, requesting LLM automated review. If `verdict == "NEEDS_REPAIR"`, executes an actionable repair cycle.
7. **[SUMMARY] Final Status & Summary**: Outputs a clean summary detailing requirement interpretation, implementation details, modified files, validation results, and explicit status (`SUCCESS`, `COMPLETED WITH WARNINGS`, or `FAILED`).

---

## Hardened Generic Tool Suite

The agent interacts with target repositories exclusively through secure, generic tools in `tools.py`:

- `explore_repository(repo_path)`: Scans repo structure and outputs ASCII tree while ignoring `node_modules`, `.git`, `venv`, etc.
- `read_file(repo_path, relative_path)`: Safe file reading with path-traversal guarding.
- `search_code(repo_path, query)`: Case-insensitive text search across repository files.
- `write_file(repo_path, relative_path, content)`: Safely writes/updates files inside repository root.
- `create_file(repo_path, relative_path, content)`: Creates new files within repository boundaries.
- `run_command(repo_path, command)`: Executes pre-approved development commands (`node --check`, `npm test`, `git status`, `git diff`). Uses `shell=False` with `shlex.split()`. Strictly blocks arbitrary npm commands (`npm install`, `npm exec`, `npx`).
- `get_git_diff(repo_path)`: Captures `git status --short` and `git diff`.
- `clone_repo_if_needed(repo_url, target_dir)`: Clones git repository dynamically if URL is provided.

---

## Repository Exploration & Dynamic Selection

Unlike brittle scripts, **zero file paths, patch templates, or domain features are hardcoded** in Python:
- The agent discovers entry points and files through tree scanning and import inspection.
- Candidate files (e.g. `app/models/note.model.js`, `app/controllers/note.controller.js`, `app/routes/note.routes.js`) are identified dynamically by the LLM based on repository evidence.

---

## LLM Provider Integration

- **Primary Provider**: Google Gemini via official `google-genai` SDK (`from google import genai`).
- **Configurable Model**: Defaults to `gemini-2.5-flash` (configurable via `GEMINI_MODEL` in `.env`).
- **API Resilience**: Retries transient API failures with exponential backoff.
- **Robust Parsing**: `clean_and_parse_json()` strips Markdown code fences (` ```json `) to guarantee clean structured JSON parsing.

---

## Reference Run / Example Result

### Example Generated Implementation

For the assignment request:

> "Improve the application so users can better organise and search their notes."

the agent dynamically generated the following solution:

1. **Mongoose Schema Enhancement (`app/models/note.model.js`)**
   - Added `tags` as an array of strings.
   - Added `category` with a default value.
   - Added `priority` with Low, Medium, and High options.

2. **Controller Enhancements (`app/controllers/note.controller.js`)**
   - Updated create and update operations to support the new organisational fields.
   - Added configurable sorting when retrieving notes.
   - Added search and filtering across note content and organisational metadata.

3. **Search Endpoint (`app/routes/note.routes.js`)**
   - Added `GET /notes/search`.
   - Supports text search and filtering using tags, category, and priority.
   - The search route is registered before `/notes/:noteId` to avoid Express route conflicts.

All original CRUD endpoints were preserved.
---

## Validation & Status Reporting

1. **Syntax Checks**: Executed `node --check` across modified JavaScript files (`app/models/note.model.js`, `app/controllers/note.controller.js`).
2. **Actionable Diff Review**: Analyzed `git diff` with LLM code review to ensure zero collateral deletion of existing endpoints.
3. **Status Reporting**:
   - `SUCCESS`: All validations and diff review passed cleanly.
   - `COMPLETED WITH WARNINGS`: Non-fatal warnings remain.
   - `FAILED`: Critical syntax or validation errors remain unrepaired.

---

## Safety & Rollback Mechanics

- **Path Traversal Guard**: All file access paths are validated using `target_path.relative_to(repo_root)`.
- **Command Security**: Commands execute with `shell=False`. Arbitrary execution (`npm install`, `del`, `rm -rf`, piped downloads) is strictly rejected.
- **Rollback Helper**: `_rollback_changes()` restores original file contents stored in memory if an unrecoverable error occurs.

---

## Generalization Capability

The Python agent source code contains **zero domain-specific hardcoding** for notes, tags, or search. The exact same agent handles any generic feature request:

```bash
# Example 1: Add priority levels
python agent.py --repo ./target/node-easy-notes-app --request "Add priority levels (LOW, MEDIUM, HIGH) to notes and allow filtering notes by priority."

# Example 2: Archive & restore functionality
python agent.py --repo ./target/node-easy-notes-app --request "Allow users to archive and restore notes."
```

---

## Setup & Installation

### Environment Setup

#### Windows PowerShell
```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

#### macOS / Linux
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### Configuration

Copy `.env.example` to `.env` and set your Google Gemini API key:

```bash
cp .env.example .env
```

Edit `.env`:
```env
LLM_PROVIDER=gemini
GEMINI_API_KEY=your_actual_gemini_api_key_here
GEMINI_MODEL=gemini-2.5-flash
```

---

## Usage

Run the agent against the target Node.js repository:

```bash
python agent.py --repo ./target/node-easy-notes-app --request "Improve the application so users can better organise and search their notes."
```

Or run with automatic Git cloning:

```bash
python agent.py --repo-url https://github.com/callicoder/node-easy-notes-app --request "Improve the application so users can better organise and search their notes."
```

---

## Demo

Demo video: <Google Drive link>

---

## Limitations

- **Context Window Limits**: Extremely large monolithic codebases require chunked indexing or vector search integration.
- **Sandboxed Command Scope**: Complex multi-step database setup or integration tests requiring live MongoDB connections need external service management.
- **LLM Rate Limits**: Free-tier Gemini API quotas may limit execution frequency without exponential backoff retries.
