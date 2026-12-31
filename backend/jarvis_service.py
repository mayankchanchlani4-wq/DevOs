
import os
import re
import json
import traceback

from pathlib import Path
from datetime import datetime, timezone

from dotenv import load_dotenv
from google import genai
from google.genai import types

from project_scanner import scan_project
from security_scanner import scan_security

from activity_engine import (
    get_daily_activity,
    get_platform_problem_summary,
    get_activity_overview,
    get_weekly_activity
)

from dsa_tracker import (
    get_dsa_summary,
    get_topics,
    get_recent_problems
)

from dsa_ai_service import (
    classify_unclassified_problems,
    is_dsa_classification_request
)


# =========================================================
# CONFIGURATION
# =========================================================

BACKEND_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BACKEND_DIR.parent

load_dotenv(BACKEND_DIR / ".env")

API_KEY = os.getenv("GEMINI_API_KEY")
MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")

if not API_KEY:
    raise RuntimeError("GEMINI_API_KEY missing in backend/.env")

client = genai.Client(api_key=API_KEY)


SYSTEM_INSTRUCTIONS = """
You are J.A.R.V.I.S., the personal AI intelligence system
inside DevOS.

You are a developer command center, not a generic chatbot.

YOUR RESPONSIBILITIES:

- Understand actual DevOS source code.
- Explain frontend and backend architecture.
- Analyze verified DSA progress.
- Analyze coding activity and platform performance.
- Recommend learning priorities.
- Perform security analysis.
- Support developer productivity.

STRICT RULES:

1. Use actual supplied data.
2. Never invent files, functions, APIs or statistics.
3. Distinguish verified facts from recommendations.
4. Mention inspected filenames when discussing architecture.
5. Never claim to inspect files that were not supplied.
6. Never reveal API keys, passwords or environment secrets.
7. Never execute arbitrary commands or modify project files.
8. Explain technical concepts clearly.
9. Address the user as Operator when natural.
10. Do not ask for files if source code is already supplied.
11. Missing data is not the same as zero data.
12. Distinguish implemented features from planned features.
13. Never claim a recommendation has been scheduled or saved.
14. Do not claim a security scan succeeded if it failed.
15. Treat database records as the source of truth.
16. Do not confuse lifetime platform statistics with dated
    verified activity records.
17. Explain uncertainty instead of guessing.
18. Keep recommendations practical and actionable.
"""


# =========================================================
# RESPONSE HELPERS
# =========================================================

def make_reply(text, tools_used=None):

    return {
        "reply": str(text),
        "tools_used": tools_used or []
    }


def safe_call(function, *args, **kwargs):

    try:
        return function(*args, **kwargs)

    except Exception as error:

        print(
            f"[JARVIS] Error in {function.__name__}: {error}",
            flush=True
        )

        traceback.print_exc()

        return {
            "available": False,
            "error": str(error)
        }


def safe_json(data):

    try:
        return json.dumps(
            data,
            indent=2,
            default=str
        )

    except Exception:
        return str(data)


# =========================================================
# PROJECT STRUCTURE
# =========================================================

def get_project_structure():

    print("[JARVIS] Scanning project structure...", flush=True)

    files = scan_project(PROJECT_ROOT)

    return {
        "project": "DevOS",
        "root": str(PROJECT_ROOT),
        "total_items": len(files),
        "structure": files[:200]
    }


# =========================================================
# SECRET REDACTION
# =========================================================

def redact_secrets(content):

    patterns = [
        (
            r'(?i)(api[_-]?key|secret|password|token)'
            r'(\s*[:=]\s*)["\']?[^"\'\s,}]+',
            r'\1\2[REDACTED]'
        ),
        (
            r'AIza[0-9A-Za-z_-]{20,}',
            '[REDACTED_API_KEY]'
        ),
        (
            r'sk-[A-Za-z0-9_-]{15,}',
            '[REDACTED_SECRET]'
        ),
        (
            r'(?i)Bearer\s+[A-Za-z0-9._-]+',
            'Bearer [REDACTED]'
        ),
        (
            r'(?i)(xi-api-key\s*[:=]\s*)["\']?[^"\'\s,}]+',
            r'\1[REDACTED]'
        )
    ]

    for pattern, replacement in patterns:
        content = re.sub(pattern, replacement, content)

    return content


# =========================================================
# CODEBASE INTELLIGENCE
# =========================================================

IGNORED_DIRS = {
    ".git",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    "dist",
    "build",
    ".idea",
    ".vscode",
    ".pytest_cache",
    "coverage",
    ".next"
}

SENSITIVE_NAMES = {
    ".env",
    ".env.local",
    ".env.production",
    "id_rsa",
    "id_ed25519",
    "credentials.json",
    "secrets.json"
}

IGNORED_FILES = {
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "poetry.lock",
    "pipfile.lock"
}

ALLOWED_EXTENSIONS = {
    ".py",
    ".js",
    ".jsx",
    ".ts",
    ".tsx",
    ".css",
    ".html",
    ".json",
    ".md",
    ".sql"
}

ALLOWED_CONFIG_FILES = {
    "package.json",
    "vite.config.js",
    "vite.config.ts",
    "requirements.txt"
}

MAX_FILES = 35
MAX_FILE_SIZE = 100_000
MAX_FILE_CHARS = 7_000
MAX_TOTAL_CHARS = 45_000

PRIORITY_NAMES = {
    "app.py",
    "jarvis_service.py",
    "project_scanner.py",
    "security_scanner.py",
    "activity_engine.py",
    "dsa_tracker.py",
    "platform_service.py",
    "voice_service.py",
    "app.jsx",
    "main.jsx",
    "jarvis.jsx",
    "jarvis.css",
    "package.json"
}


def get_codebase_context(message="", architecture=False):

    print("\n[JARVIS] Starting codebase inspection...", flush=True)

    if not PROJECT_ROOT.exists():

        return {
            "files_read": 0,
            "source_code": [],
            "error": "Project directory not found."
        }

    candidates = []

    query_words = set(
        re.findall(r"[a-zA-Z_]{3,}", message.lower())
    )

    for current_root, dirs, files in os.walk(
        PROJECT_ROOT,
        topdown=True,
        followlinks=False
    ):

        dirs[:] = [
            directory
            for directory in dirs
            if directory not in IGNORED_DIRS
            and not (Path(current_root) / directory).is_symlink()
        ]

        for filename in files:

            lower_name = filename.lower()

            if lower_name in SENSITIVE_NAMES:
                continue

            if lower_name in IGNORED_FILES:
                continue

            if lower_name.startswith(".env"):
                continue

            file_path = Path(current_root) / filename

            if file_path.is_symlink():
                continue

            if (
                file_path.suffix.lower() not in ALLOWED_EXTENSIONS
                and lower_name not in ALLOWED_CONFIG_FILES
            ):
                continue

            try:

                relative_path = file_path.relative_to(
                    PROJECT_ROOT
                ).as_posix()

                size = file_path.stat().st_size

                if size == 0 or size > MAX_FILE_SIZE:
                    continue

                score = 0

                if lower_name in PRIORITY_NAMES:
                    score += 15

                if relative_path.startswith("backend/"):
                    score += 7

                if relative_path.startswith("src/"):
                    score += 7

                if architecture:

                    architecture_words = [
                        "app", "main", "jarvis", "service",
                        "engine", "tracker", "scanner",
                        "config", "component", "api"
                    ]

                    if any(
                        word in lower_name
                        for word in architecture_words
                    ):
                        score += 8

                for word in query_words:

                    if word in lower_name:
                        score += 4

                    if word in relative_path.lower():
                        score += 2

                candidates.append({
                    "path": file_path,
                    "relative_path": relative_path,
                    "score": score
                })

            except Exception as error:

                print(
                    f"[JARVIS] Skipping {filename}: {error}",
                    flush=True
                )

    candidates.sort(
        key=lambda item: (
            -item["score"],
            item["relative_path"]
        )
    )

    source_code = []
    total_chars = 0

    for item in candidates:

        if len(source_code) >= MAX_FILES:
            break

        if total_chars >= MAX_TOTAL_CHARS:
            break

        try:

            with open(
                item["path"],
                "r",
                encoding="utf-8",
                errors="ignore"
            ) as file:

                content = file.read(MAX_FILE_CHARS)

            content = redact_secrets(content)

            remaining = MAX_TOTAL_CHARS - total_chars
            content = content[:remaining]

            if not content.strip():
                continue

            source_code.append({
                "file": item["relative_path"],
                "content": content
            })

            total_chars += len(content)

        except Exception as error:

            print(
                f"[JARVIS] Could not read "
                f"{item['relative_path']}: {error}",
                flush=True
            )

    inspected_files = [
        item["file"] for item in source_code
    ]

    print(
        f"[JARVIS] Inspection complete. "
        f"Files read: {len(source_code)}",
        flush=True
    )

    for filename in inspected_files:
        print(f"[JARVIS] Inspected: {filename}", flush=True)

    return {
        "project": "DevOS",
        "project_root": str(PROJECT_ROOT),
        "files_read": len(source_code),
        "total_characters": total_chars,
        "source_code": source_code,
        "inspected_files": inspected_files
    }


# =========================================================
# SECURITY SCAN
# =========================================================

def run_security_scan():

    print("[JARVIS] Running security scan...", flush=True)

    return scan_security(PROJECT_ROOT)


# =========================================================
# VERIFIED DATA COLLECTION
# =========================================================

def get_dsa_intelligence_data():

    print("[JARVIS] Collecting DSA intelligence...", flush=True)

    return {
        "summary": safe_call(get_dsa_summary),
        "topics": safe_call(get_topics),
        "recent_problems": safe_call(
            get_recent_problems,
            limit=30
        )
    }


def get_weekly_intelligence_data():

    print("[JARVIS] Collecting weekly analytics...", flush=True)

    return {
        "weekly_activity": safe_call(get_weekly_activity),
        "activity_overview": safe_call(
            get_activity_overview,
            days=365
        )
    }


def get_platform_intelligence_data():

    print("[JARVIS] Collecting platform analytics...", flush=True)

    return {
        "verified_platform_summary": safe_call(
            get_platform_problem_summary
        ),
        "daily_activity": safe_call(get_daily_activity),
        "activity_overview": safe_call(
            get_activity_overview,
            days=365
        )
    }


def get_project_status_data(message=""):

    print("[JARVIS] Collecting actual DevOS status...", flush=True)

    return {
        "project": safe_call(get_project_structure),
        "daily_activity": safe_call(get_daily_activity),
        "platform_summary": safe_call(
            get_platform_problem_summary
        ),
        "dsa_summary": safe_call(get_dsa_summary),
        "topics": safe_call(get_topics),
        "recent_problems": safe_call(get_recent_problems),
        "source_code": safe_call(
            get_codebase_context,
            message=message,
            architecture=False
        )
    }


# =========================================================
# DSA INTELLIGENCE
# =========================================================

def build_dsa_analysis_prompt(data):

    return f"""
The Operator requested a DSA performance analysis.

VERIFIED DATABASE DATA:

{safe_json(data)}

Analyse the actual DSA records.

Include:

1. Total recorded problems.
2. Difficulty distribution.
3. Platform distribution.
4. Topic-wise progress.
5. Topics with the fewest solved problems.
6. Topics not practised yet.
7. Unclassified problems.
8. Practical priorities for the next study sessions.

IMPORTANT:

- Use the supplied topic targets and solved counts.
- A low solved count does not prove poor understanding.
- Do not call a topic weak based only on one metric.
- Distinguish unpractised topics from weak topics.
- Do not invent accuracy, speed, ranking or mastery.
- Give recommendations based on the available evidence.
- If data retrieval failed, explain that clearly.
"""


# =========================================================
# WEEKLY INTELLIGENCE
# =========================================================

def build_weekly_analysis_prompt(data):

    return f"""
The Operator requested a weekly coding performance analysis.

VERIFIED ACTIVITY DATA:

{safe_json(data)}

Analyse:

1. Current week activity.
2. Previous week activity.
3. Week-on-week change, if available.
4. Active coding days.
5. Daily problem distribution.
6. Platform contribution.
7. Whether activity is increasing, decreasing or unchanged.
8. One practical improvement for the next week.

IMPORTANT:

- Use actual dates and counts.
- Do not confuse calendar weeks with rolling seven-day periods.
- If the previous week has zero activity, do not calculate
  a misleading percentage.
- Do not describe missing data as zero.
- Do not invent streaks or future activity.
"""


# =========================================================
# PLATFORM INTELLIGENCE
# =========================================================

def build_platform_analysis_prompt(data):

    return f"""
The Operator requested a coding platform comparison.

VERIFIED PLATFORM DATA:

{safe_json(data)}

Compare:

1. Recorded problems by platform.
2. Daily activity by platform.
3. Platform-wise consistency.
4. Which platform has the most verified records.
5. What can and cannot be concluded from this dataset.
6. Practical suggestions for balancing practice.

IMPORTANT:

- Do not mix lifetime profile totals with dated activity records.
- Do not assume missing platform data means zero lifetime solves.
- Do not invent ratings, ranks or acceptance rates.
- Make clear that a larger recorded count does not necessarily
  indicate greater skill.
"""


# =========================================================
# LEARNING ADVISOR
# =========================================================

def build_learning_advice_prompt(data):

    return f"""
The Operator wants a practical DSA learning recommendation.

VERIFIED DSA DATA:

{safe_json(data)}

Create a focused learning recommendation.

Include:

1. One primary topic to practise next.
2. Why that topic is a reasonable priority.
3. A secondary topic if useful.
4. A manageable practice plan.
5. A suggestion for reviewing previously solved problems.
6. How the Operator can measure progress.

IMPORTANT:

- Base recommendations on actual topic counts.
- Do not assume a topic is mastered because it has solved records.
- Do not claim the Operator has forgotten a topic.
- Do not invent deadlines or available study hours.
- Do not create or save goals or reminders.
- Present the plan as a recommendation, not a scheduled task.
"""


# =========================================================
# INTENT DETECTION
# =========================================================

def detect_intent(message):

    text = message.lower().strip()

    text = re.sub(r"[^a-z0-9_\s]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()

    # DSA classification
    if is_dsa_classification_request(message):
        return "dsa_classification"

    # Security
    security_keywords = [
        "security scan",
        "scan security",
        "check security",
        "project security",
        "security audit",
        "vulnerability scan",
        "check vulnerabilities"
    ]

    if any(keyword in text for keyword in security_keywords):
        return "security_scan"

    # DSA analysis
    dsa_keywords = [
        "dsa analysis",
        "analyse my dsa",
        "analyze my dsa",
        "analyse my topics",
        "analyze my topics",
        "dsa progress",
        "topic progress",
        "weak dsa topics",
        "weakest topic",
        "which topic am i weak",
        "which topic should i improve",
        "which dsa topic",
        "dsa performance",
        "dsa report"
    ]

    if any(keyword in text for keyword in dsa_keywords):
        return "dsa_analysis"

    # Weekly analysis
    weekly_keywords = [
        "weekly progress",
        "weekly analysis",
        "analyse this week",
        "analyze this week",
        "analyse my week",
        "analyze my week",
        "this week performance",
        "coding this week",
        "weekly report",
        "week on week",
        "week over week",
        "last week comparison"
    ]

    if any(keyword in text for keyword in weekly_keywords):
        return "weekly_analysis"

    # Platform comparison
    platform_keywords = [
        "compare platforms",
        "platform comparison",
        "compare my platforms",
        "platform performance",
        "leetcode vs codeforces",
        "codeforces vs leetcode",
        "leetcode and codeforces",
        "platform breakdown",
        "platform analysis"
    ]

    if any(keyword in text for keyword in platform_keywords):
        return "platform_analysis"

    # Learning advice
    learning_keywords = [
        "what should i practise",
        "what should i practice",
        "what to practise",
        "what to practice",
        "learning plan",
        "study plan",
        "recommend a topic",
        "suggest a topic",
        "what should i learn",
        "what next in dsa",
        "plan my dsa",
        "tomorrow practice",
        "tomorrow practise"
    ]

    if any(keyword in text for keyword in learning_keywords):
        return "learning_advice"

    # Architecture
    architecture_keywords = [
        "project architecture",
        "devos architecture",
        "explain architecture",
        "complete architecture",
        "system architecture",
        "how is the project organized",
        "frontend and backend",
        "explain the codebase",
        "understand the codebase",
        "how does the project work",
        "explain the complete project"
    ]

    if any(keyword in text for keyword in architecture_keywords):
        return "project_architecture"

    if (
        "architecture" in text
        and any(word in text for word in ["devos", "project", "code"])
    ):
        return "project_architecture"

    # Structure
    structure_keywords = [
        "project structure",
        "folder structure",
        "file structure",
        "show project files",
        "inspect project",
        "project folders",
        "show me the folders"
    ]

    if any(keyword in text for keyword in structure_keywords):
        return "project_structure"

    # Project status
    status_keywords = [
        "project update",
        "update about devos",
        "update about the project",
        "full project update",
        "complete project update",
        "devos update",
        "how is the project",
        "what have we built",
        "what is completed",
        "project progress",
        "current status",
        "overall progress",
        "what did we build",
        "what have we implemented",
        "project report",
        "development progress"
    ]

    if any(keyword in text for keyword in status_keywords):
        return "project_status"

    update_words = [
        "update",
        "progress",
        "status",
        "completed",
        "built",
        "developed",
        "implemented"
    ]

    project_words = [
        "project",
        "devos",
        "development",
        "workspace"
    ]

    if (
        any(word in text for word in update_words)
        and any(word in text for word in project_words)
    ):
        return "project_status"

    # Codebase questions
    codebase_keywords = [
        "which file",
        "what file",
        "where is",
        "where does",
        "find the function",
        "find the api",
        "show me the code",
        "explain this function",
        "explain this file",
        "how is this implemented",
        "how does the code",
        "how does jarvis",
        "debug this project",
        "which api",
        "which component",
        "which endpoint"
    ]

    if any(keyword in text for keyword in codebase_keywords):
        return "codebase_question"

    return "chat"


# =========================================================
# GEMINI
# =========================================================

def ask_gemini(prompt):

    response = client.models.generate_content(
        model=MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_INSTRUCTIONS,
            temperature=0.3,
            max_output_tokens=2500
        )
    )

    return (
        response.text
        or "I could not generate a response."
    )


# =========================================================
# MAIN RESPONSE ENGINE
# =========================================================

def generate_jarvis_response(message):

    try:

        if not isinstance(message, str) or not message.strip():
            return make_reply("Please enter a message, Operator.")

        intent = detect_intent(message)

        print(
            f"\n[JARVIS] Detected intent: {intent}",
            flush=True
        )

        # -------------------------------------------------
        # SECURITY SCAN
        # -------------------------------------------------

        if intent == "security_scan":

            result = safe_call(run_security_scan)

            prompt = f"""
The Operator requested a DevOS security scan.

ACTUAL SECURITY SCAN RESULT:

{safe_json(result)}

Explain:

1. Overall security status.
2. Critical and high-risk findings.
3. Why the findings matter.
4. Practical fixes.
5. Recommended next checks.

Do not invent findings.

If the scan failed, clearly report that it failed.
Do not describe a failed scan as a clean scan.
"""

            return make_reply(
                ask_gemini(prompt),
                ["security_scan"]
            )

        # -------------------------------------------------
        # DSA CLASSIFICATION
        # -------------------------------------------------

        if intent == "dsa_classification":

            print(
                "[JARVIS] Starting DSA classification...",
                flush=True
            )

            result = classify_unclassified_problems(limit=100)

            if not isinstance(result, dict):
                return make_reply(
                    "DSA classification returned an unexpected result.",
                    ["dsa_classification", "error"]
                )

            classified = result.get("classified", 0)
            needs_review = result.get("needs_review", 0)
            skipped = result.get("skipped", 0)
            errors = result.get("errors", [])
            remaining = result.get("remaining", "Unknown")

            report = (
                "DSA classification completed.\n\n"
                f"Successfully classified: {classified}\n"
                f"Needs manual review: {needs_review}\n"
                f"Skipped: {skipped}\n"
                f"Remaining unclassified: {remaining}\n"
                f"Errors: {len(errors)}\n\n"
                "Only existing database records were updated. "
                "Existing difficulty values were preserved."
            )

            if errors:
                report += (
                    "\n\nSome batches encountered errors. "
                    "Check the backend terminal for details."
                )

            return make_reply(
                report,
                ["dsa_classification", "dsa_tracker"]
            )

        # -------------------------------------------------
        # DSA ANALYST
        # -------------------------------------------------

        if intent == "dsa_analysis":

            data = get_dsa_intelligence_data()

            return make_reply(
                ask_gemini(build_dsa_analysis_prompt(data)),
                [
                    "dsa_tracker",
                    "dsa_analysis"
                ]
            )

        # -------------------------------------------------
        # WEEKLY ANALYST
        # -------------------------------------------------

        if intent == "weekly_analysis":

            data = get_weekly_intelligence_data()

            return make_reply(
                ask_gemini(build_weekly_analysis_prompt(data)),
                [
                    "activity_engine",
                    "weekly_analysis"
                ]
            )

        # -------------------------------------------------
        # PLATFORM ANALYST
        # -------------------------------------------------

        if intent == "platform_analysis":

            data = get_platform_intelligence_data()

            return make_reply(
                ask_gemini(build_platform_analysis_prompt(data)),
                [
                    "activity_engine",
                    "platform_analysis"
                ]
            )

        # -------------------------------------------------
        # LEARNING ADVISOR
        # -------------------------------------------------

        if intent == "learning_advice":

            data = get_dsa_intelligence_data()

            return make_reply(
                ask_gemini(build_learning_advice_prompt(data)),
                [
                    "dsa_tracker",
                    "learning_advisor"
                ]
            )

        # -------------------------------------------------
        # PROJECT ARCHITECTURE
        # -------------------------------------------------

        if intent == "project_architecture":

            print(
                "[JARVIS] Inspecting actual architecture...",
                flush=True
            )

            structure = safe_call(get_project_structure)

            codebase = get_codebase_context(
                message=message,
                architecture=True
            )

            prompt = f"""
The Operator wants the actual DevOS architecture.

PROJECT STRUCTURE:

{safe_json(structure)}

ACTUAL SOURCE CODE INSPECTED:

{safe_json(codebase)}

Explain:

1. Overall architecture.
2. Frontend and React components.
3. Python backend modules.
4. Frontend-backend communication.
5. API endpoints supported by inspected code.
6. JARVIS request processing.
7. Data flow.
8. DSA tracker and activity engine.
9. Database integration, only if verified.
10. Current limitations.

Use actual filenames and code evidence.
Mention the inspected files.
Do not invent missing features or APIs.
If only part of a file was read, say so.
"""

            return make_reply(
                ask_gemini(prompt),
                [
                    "project_structure",
                    "codebase_inspection"
                ]
            )

        # -------------------------------------------------
        # PROJECT STATUS
        # -------------------------------------------------

        if intent == "project_status":

            status = get_project_status_data(message)

            prompt = f"""
The Operator requested a verified DevOS project report.

ACTUAL PROJECT DATA:

{safe_json(status)}

Prepare a detailed report.

SECTIONS:

1. Current project structure.
2. Implemented features supported by inspected source code.
3. Coding activity.
4. DSA progress and topics.
5. Recently solved problems.
6. Available platform information.
7. Unavailable or failed data sources.
8. Features that cannot yet be verified.
9. Recommended development priorities.

Do not invent completed features.
Do not claim planned features are implemented.
Distinguish unavailable data from zero activity.
Explain differences between activity logs and DSA records.
Mention actual source files inspected.
"""

            return make_reply(
                ask_gemini(prompt),
                [
                    "project_status",
                    "project_structure",
                    "codebase_inspection",
                    "activity_engine",
                    "dsa_tracker"
                ]
            )

        # -------------------------------------------------
        # PROJECT STRUCTURE
        # -------------------------------------------------

        if intent == "project_structure":

            structure = safe_call(get_project_structure)

            prompt = f"""
The Operator requested the DevOS project structure.

ACTUAL STRUCTURE:

{safe_json(structure)}

Explain important folders and files.

Identify frontend, backend, configuration and database
areas only when supported by the supplied structure.

Do not invent files.
"""

            return make_reply(
                ask_gemini(prompt),
                ["project_structure"]
            )

        # -------------------------------------------------
        # CODEBASE QUESTIONS
        # -------------------------------------------------

        if intent == "codebase_question":

            codebase = get_codebase_context(
                message=message,
                architecture=False
            )

            prompt = f"""
The Operator asked:

{message}

ACTUAL SOURCE CODE:

{safe_json(codebase)}

Answer using the supplied source code.

Mention exact filenames.
Explain relevant functions and components.
If relevant source was not found, say so honestly.
Never invent implementation details.
Never reveal secrets.

If inspection returned zero files, state that clearly.
"""

            return make_reply(
                ask_gemini(prompt),
                ["codebase_inspection"]
            )

        # -------------------------------------------------
        # NORMAL CHAT
        # -------------------------------------------------

        prompt = f"""
The Operator says:

{message}

Respond naturally as JARVIS.

If project inspection is required, do not pretend
that inspection has already happened.

Do not invent project information.
"""

        return make_reply(
            ask_gemini(prompt),
            []
        )

    except Exception as error:

        print(
            f"\n[JARVIS] Response engine error: {error}",
            flush=True
        )

        traceback.print_exc()

        return make_reply(
            "I encountered an internal processing error. "
            "The backend terminal contains the technical details.",
            ["error"]
        )


# =========================================================
# WAKE-UP BRIEFING
# =========================================================

def generate_jarvis_briefing():

    print(
        "[JARVIS] Preparing wake-up briefing...",
        flush=True
    )

    status = safe_call(
        get_project_status_data,
        message="DevOS project status briefing"
    )

    briefing_data = {

        "generated_at": datetime.now(
            timezone.utc
        ).isoformat(),

        "project": status.get("project")
        if isinstance(status, dict) else None,

        "daily_activity": status.get("daily_activity")
        if isinstance(status, dict) else None,

        "platform_summary": status.get("platform_summary")
        if isinstance(status, dict) else None,

        "dsa_summary": status.get("dsa_summary")
        if isinstance(status, dict) else None,

        "topics": status.get("topics")
        if isinstance(status, dict) else None,

        "recent_problems": status.get("recent_problems")
        if isinstance(status, dict) else None,

        "reminders": {
            "status": "not_configured"
        }
    }

    prompt = f"""
Prepare a spoken wake-up briefing for the Operator.

ACTUAL DEVOS DATA:

{safe_json(briefing_data)}

Create a natural briefing of approximately 100-160 words.

Include:

- A greeting.
- Today's available coding activity.
- Recent DSA progress.
- Project updates supported by data.
- One useful next action.

Do not invent reminders, deadlines, activity or achievements.
If data is unavailable, do not describe it as zero.
Use natural spoken sentences.
"""

    try:

        return ask_gemini(prompt)

    except Exception as error:

        print(
            f"[JARVIS] Briefing generation failed: {error}",
            flush=True
        )

        traceback.print_exc()

        return (
            "Good day, Operator. JARVIS is online, "
            "but I could not generate your full briefing. "
            "Your development systems are ready."
        )
