
import os
import hmac
import traceback
import requests
import sqlite3
import csv
import io
import json
import re

from functools import wraps
from pathlib import Path
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from flask import Flask, jsonify, request, Response
from flask_cors import CORS
from dotenv import load_dotenv
from werkzeug.security import check_password_hash
from itsdangerous import (
    URLSafeTimedSerializer,
    BadSignature,
    SignatureExpired
)
from apscheduler.schedulers.background import BackgroundScheduler


# =========================================
# ENVIRONMENT CONFIGURATION
# =========================================

BACKEND_DIR = Path(__file__).resolve().parent
load_dotenv(BACKEND_DIR / ".env")

PROJECT_ROOT = BACKEND_DIR.parent


# =========================================
# EXISTING SERVICE IMPORTS
# =========================================

from platform_service import (
    get_leetcode_data,
    get_codechef_data,
    get_codeforces_data,
    get_all_platform_data,
    get_leetcode_calendar,
    sync_codeforces_activity,
    sync_leetcode_activity
)

from activity_engine import (
    get_connection,
    get_daily_activity,
    get_platform_problem_summary,
    initialize_activity_database
)

from project_scanner import scan_project
from security_scanner import scan_security

from jarvis_service import (
    generate_jarvis_response,
    generate_jarvis_briefing
)

from voice_service import generate_speech

from dsa_tracker import (
    add_problem,
    add_external_problem,
    get_topics,
    get_recent_problems,
    get_problem_by_id,
    get_dsa_summary,
    DSA_TOPICS,
    initialize_database
)


# =========================================
# FLASK CONFIGURATION
# =========================================

app = Flask(__name__)

app.config["SECRET_KEY"] = os.getenv("DEVOS_SECRET_KEY")
app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024

frontend_url = os.getenv("FRONTEND_URL", "").strip().rstrip("/")

configured_origins = os.getenv("CORS_ORIGINS", "").split(",")

allowed_origins = [
    "http://localhost:5173",
    "http://127.0.0.1:5173"
]

if frontend_url:
    allowed_origins.append(frontend_url)

allowed_origins.extend(
    origin.strip().rstrip("/")
    for origin in configured_origins
    if origin.strip()
)

allowed_origins = list(dict.fromkeys(allowed_origins))

CORS(
    app,
    resources={
        r"/api/*": {
            "origins": allowed_origins
        }
    }
)

print("[DEVOS] Allowed CORS origins:", allowed_origins)


# =========================================
# DATABASE INITIALIZATION
# =========================================

def initialize_devos():

    print("\n====================================")
    print(" DEVOS DATABASE INITIALIZATION")
    print("====================================")

    try:
        initialize_database()

        print("[DEVOS] DSA database initialized.")

        initialize_activity_database()

        print("[DEVOS] Activity Engine initialized.")

        print("[DEVOS] Database initialization complete.")
        print("====================================\n")

    except Exception as error:

        print("[DEVOS] DATABASE INITIALIZATION FAILED")
        print(error)

        traceback.print_exc()

        raise


# Initialize when Flask/Gunicorn imports this module.
initialize_devos()


# =========================================
# GITHUB API CONFIGURATION
# =========================================

GITHUB_TOKEN = os.getenv("GITHUB_TOKEN", "").strip()

GITHUB_HEADERS = {
    "Accept": "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28"
}

if GITHUB_TOKEN:
    GITHUB_HEADERS["Authorization"] = f"Bearer {GITHUB_TOKEN}"


def github_request(url, params=None):

    response = requests.get(
        url,
        params=params,
        headers=GITHUB_HEADERS,
        timeout=15
    )

    if response.status_code == 403:
        print("GitHub API rate limit or permission error.")
        print("GitHub response:", response.text[:500])

    response.raise_for_status()

    return response.json()


# =========================================
# ADMIN CONFIGURATION
# =========================================

ADMIN_USERNAME = os.getenv(
    "DEVOS_ADMIN_USERNAME",
    "admin"
).strip()

ADMIN_PASSWORD_HASH = os.getenv(
    "DEVOS_ADMIN_PASSWORD_HASH"
)

TOKEN_MAX_AGE = 12 * 60 * 60

token_serializer = URLSafeTimedSerializer(
    app.config["SECRET_KEY"] or "missing-secret",
    salt="devos-admin-auth"
)


# =========================================
# ADMIN AUTHENTICATION DECORATOR
# =========================================

def admin_required(function):

    @wraps(function)
    def wrapper(*args, **kwargs):

        auth_header = request.headers.get(
            "Authorization", ""
        )

        if not auth_header.startswith("Bearer "):
            return jsonify({
                "status": "error",
                "message": "Administrator authentication required."
            }), 401

        token = auth_header.split(" ", 1)[1].strip()

        if not token:
            return jsonify({
                "status": "error",
                "message": "Invalid authentication token."
            }), 401

        try:
            payload = token_serializer.loads(
                token,
                max_age=TOKEN_MAX_AGE
            )

            if (
                payload.get("role") != "ADMIN"
                or payload.get("user") != ADMIN_USERNAME
            ):
                return jsonify({
                    "status": "error",
                    "message": "Administrator access required."
                }), 403

        except SignatureExpired:
            return jsonify({
                "status": "error",
                "message": "Session expired. Please login again."
            }), 401

        except BadSignature:
            return jsonify({
                "status": "error",
                "message": "Invalid authentication token."
            }), 401

        return function(*args, **kwargs)

    return wrapper


# =========================================
# ADMIN LOGIN API
# =========================================

@app.route("/api/auth/login", methods=["POST"])
def admin_login():

    if (
        not ADMIN_PASSWORD_HASH
        or not app.config["SECRET_KEY"]
    ):
        return jsonify({
            "status": "error",
            "message": "Authentication is not configured."
        }), 503

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        data = {}

    password = data.get("password", "")

    if not isinstance(password, str):
        return jsonify({
            "status": "error",
            "message": "Invalid credentials."
        }), 400

    if not password or len(password) > 1024:
        return jsonify({
            "status": "error",
            "message": "Invalid credentials."
        }), 400

    try:
        password_valid = check_password_hash(
            ADMIN_PASSWORD_HASH,
            password
        )

    except (ValueError, TypeError):
        return jsonify({
            "status": "error",
            "message": "Authentication configuration error."
        }), 500

    if not password_valid:
        return jsonify({
            "status": "error",
            "message": "Invalid administrator credentials."
        }), 401

    token = token_serializer.dumps({
        "role": "ADMIN",
        "user": ADMIN_USERNAME
    })

    return jsonify({
        "status": "success",
        "message": "Administrator authenticated.",
        "role": "ADMIN",
        "token": token,
        "expires_in": TOKEN_MAX_AGE
    })


# =========================================
# ADMIN SESSION VERIFICATION
# =========================================

@app.route("/api/auth/verify", methods=["GET"])
@admin_required
def verify_admin():

    return jsonify({
        "status": "success",
        "authenticated": True,
        "role": "ADMIN"
    })


# =========================================
# HOME API
# =========================================

@app.route("/")
def home():

    return jsonify({
        "message": "Welcome to DevOS Backend",
        "status": "online"
    })


# =========================================
# HEALTH CHECK API
# =========================================

@app.route("/api/health")
def health():

    return jsonify({
        "status": "healthy",
        "service": "DevOS API"
    })


# =========================================
# GITHUB PROFILE API
# =========================================

@app.route("/api/github/<username>")
def github_stats(username):

    try:
        data = github_request(
            f"https://api.github.com/users/{username}"
        )

        return jsonify({
            "username": data["login"],
            "name": data["name"],
            "public_repos": data["public_repos"],
            "followers": data["followers"],
            "following": data["following"],
            "profile_url": data["html_url"],
            "avatar": data["avatar_url"]
        })

    except requests.HTTPError as error:

        status = error.response.status_code if error.response else 502

        print("GitHub Profile HTTP Error:", status)

        if status == 404:
            return jsonify({
                "error": "GitHub user not found"
            }), 404

        if status == 403:
            return jsonify({
                "error": "GitHub API rate limit exceeded or access denied"
            }), 429

        return jsonify({
            "error": "GitHub profile request failed"
        }), 502

    except requests.RequestException as error:

        print("GitHub Profile Connection Error:", error)

        return jsonify({
            "error": "Unable to connect to GitHub"
        }), 502

    except (KeyError, ValueError) as error:

        print("GitHub Profile Data Error:", error)

        return jsonify({
            "error": "Invalid GitHub profile response"
        }), 502


# =========================================
# GITHUB REPOSITORIES API
# =========================================

@app.route("/api/github/<username>/repos")
def github_repos(username):

    try:
        repos = github_request(
            f"https://api.github.com/users/{username}/repos",
            params={
                "sort": "updated",
                "per_page": 10
            }
        )

        if not isinstance(repos, list):
            raise ValueError("Unexpected GitHub repository response")

        return jsonify([
            {
                "name": repo["name"],
                "description": repo["description"],
                "language": repo["language"],
                "stars": repo["stargazers_count"],
                "forks": repo["forks_count"],
                "url": repo["html_url"],
                "updated_at": repo["updated_at"]
            }
            for repo in repos
        ])

    except requests.HTTPError as error:

        status = error.response.status_code if error.response else 502

        print("GitHub Repositories HTTP Error:", status)

        if status == 404:
            return jsonify({
                "error": "GitHub user not found"
            }), 404

        if status == 403:
            return jsonify({
                "error": "GitHub API rate limit exceeded or access denied"
            }), 429

        return jsonify({
            "error": "GitHub repository request failed"
        }), 502

    except requests.RequestException as error:

        print("GitHub Repositories Connection Error:", error)

        return jsonify({
            "error": "Unable to connect to GitHub"
        }), 502

    except (KeyError, ValueError) as error:

        print("GitHub Repository Data Error:", error)

        return jsonify({
            "error": "Invalid GitHub repository response"
        }), 502


# =========================================
# PROJECT STRUCTURE API
# ADMIN ONLY
# =========================================

@app.route("/api/project/tree")
@admin_required
def project_tree():

    try:
        files = scan_project(PROJECT_ROOT)

        return jsonify({
            "status": "success",
            "project": "DevOS",
            "total_items": len(files),
            "structure": files
        })

    except (ValueError, OSError) as error:

        return jsonify({
            "status": "error",
            "message": str(error)
        }), 400


# =========================================
# SECURITY SCANNER API
# ADMIN ONLY
# =========================================

@app.route("/api/security/scan", methods=["GET"])
@admin_required
def security_scan():

    try:
        report = scan_security(PROJECT_ROOT)

        return jsonify(report)

    except (ValueError, OSError) as error:

        return jsonify({
            "status": "error",
            "message": str(error)
        }), 400


# =========================================
# DSA PROBLEM FILTER HELPER
# =========================================

def filter_dsa_problems(
    problems,
    platform=None,
    topic=None,
    difficulty=None,
    search=None
):

    filtered = problems

    if platform:
        filtered = [
            problem for problem in filtered
            if str(problem.get("platform", "")).casefold()
            == platform.casefold()
        ]

    if topic:
        filtered = [
            problem for problem in filtered
            if str(problem.get("topic", "")).casefold()
            == topic.casefold()
        ]

    if difficulty:
        filtered = [
            problem for problem in filtered
            if str(problem.get("difficulty", "")).casefold()
            == difficulty.casefold()
        ]

    if search:

        search_term = search.casefold()

        filtered = [
            problem for problem in filtered
            if (
                search_term in str(
                    problem.get("problem_name", "")
                ).casefold()
                or search_term in str(
                    problem.get("problem_url", "")
                ).casefold()
                or search_term in str(
                    problem.get("notes", "")
                ).casefold()
            )
        ]

    return filtered


# =========================================
# DSA OVERVIEW API
# PUBLIC READ
# =========================================

@app.route("/api/dsa/overview", methods=["GET"])
def dsa_overview():

    try:
        return jsonify({
            "status": "success",
            "summary": get_dsa_summary(),
            "topics": get_topics(),
            "recent_problems": get_recent_problems(10)
        })

    except Exception as error:

        print("DSA Overview Error:", error)
        traceback.print_exc()

        return jsonify({
            "status": "error",
            "message": "Unable to fetch DSA overview"
        }), 500


# =========================================
# DSA TOPICS API
# PUBLIC READ
# =========================================

@app.route("/api/dsa/topics", methods=["GET"])
def dsa_topics():

    try:
        return jsonify({
            "status": "success",
            "topics": get_topics(),
            "available_topics": DSA_TOPICS
        })

    except Exception as error:

        print("DSA Topics Error:", error)
        traceback.print_exc()

        return jsonify({
            "status": "error",
            "message": "Unable to fetch DSA topics"
        }), 500


# =========================================
# DSA PROBLEMS API
# PUBLIC READ
# =========================================

@app.route("/api/dsa/problems", methods=["GET"])
def dsa_problems():

    try:
        limit = request.args.get(
            "limit",
            default=50,
            type=int
        )

        offset = request.args.get(
            "offset",
            default=0,
            type=int
        )

        limit = max(1, min(limit, 5000))
        offset = max(0, offset)

        platform = request.args.get(
            "platform", ""
        ).strip()

        topic = request.args.get(
            "topic", ""
        ).strip()

        difficulty = request.args.get(
            "difficulty", ""
        ).strip()

        search = request.args.get(
            "search", ""
        ).strip()

        if any(len(value) > 200 for value in (
            platform, topic, difficulty, search
        )):
            return jsonify({
                "status": "error",
                "message": "A filter value is too long."
            }), 400

        all_problems = get_recent_problems(5000)

        filtered_problems = filter_dsa_problems(
            all_problems,
            platform=platform or None,
            topic=topic or None,
            difficulty=difficulty or None,
            search=search or None
        )

        total = len(filtered_problems)

        paginated_problems = filtered_problems[
            offset:offset + limit
        ]

        return jsonify({
            "status": "success",
            "total": total,
            "returned": len(paginated_problems),
            "limit": limit,
            "offset": offset,
            "has_more": offset + limit < total,
            "filters": {
                "platform": platform or None,
                "topic": topic or None,
                "difficulty": difficulty or None,
                "search": search or None
            },
            "problems": paginated_problems
        })

    except Exception as error:

        print("DSA Problems Error:", error)
        traceback.print_exc()

        return jsonify({
            "status": "error",
            "message": "Unable to fetch problems"
        }), 500


# =========================================
# SINGLE DSA PROBLEM API
# PUBLIC READ
# =========================================

@app.route(
    "/api/dsa/problems/<int:problem_id>",
    methods=["GET"]
)
def dsa_problem_detail(problem_id):

    try:
        problem = get_problem_by_id(problem_id)

        if not problem:
            return jsonify({
                "status": "error",
                "message": "Problem not found"
            }), 404

        return jsonify({
            "status": "success",
            "problem": problem
        })

    except Exception as error:

        print("DSA Problem Detail Error:", error)
        traceback.print_exc()

        return jsonify({
            "status": "error",
            "message": "Unable to fetch problem"
        }), 500


# =========================================
# CREATE DSA PROBLEM API
# ADMIN ONLY
# =========================================

@app.route("/api/dsa/problems", methods=["POST"])
@admin_required
def create_dsa_problem():

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({
            "status": "error",
            "message": "A valid JSON object is required."
        }), 400

    required = [
        "problem_name",
        "platform",
        "topic"
    ]

    for field in required:

        if (
            not isinstance(data.get(field), str)
            or not data[field].strip()
        ):
            return jsonify({
                "status": "error",
                "message": f"{field} is required"
            }), 400

    string_limits = {
        "problem_name": 200,
        "platform": 50,
        "topic": 100,
        "difficulty": 30,
        "problem_url": 1000,
        "external_id": 200,
        "notes": 2000,
        "solved_at": 30
    }

    for field, maximum in string_limits.items():

        value = data.get(field)

        if value is not None and not isinstance(value, str):
            return jsonify({
                "status": "error",
                "message": f"{field} must be text."
            }), 400

        if isinstance(value, str) and len(value) > maximum:
            return jsonify({
                "status": "error",
                "message": f"{field} exceeds the maximum length."
            }), 400

    try:
        problem_id = add_problem(
            problem_name=data["problem_name"].strip(),
            platform=data["platform"].strip(),
            difficulty=data.get("difficulty"),
            topic=data["topic"].strip(),
            problem_url=data.get("problem_url"),
            solved_at=data.get("solved_at"),
            external_id=data.get("external_id"),
            notes=data.get("notes")
        )

        return jsonify({
            "status": "success",
            "message": "Problem added successfully",
            "problem_id": problem_id
        }), 201

    except ValueError as error:

        return jsonify({
            "status": "error",
            "message": str(error)
        }), 400

    except sqlite3.IntegrityError:

        return jsonify({
            "status": "error",
            "message": "This problem already exists."
        }), 409

    except Exception as error:

        print("DSA Add Problem Error:", error)
        traceback.print_exc()

        return jsonify({
            "status": "error",
            "message": "Unable to add problem"
        }), 500


# =========================================
# JARVIS AI CHAT API
# ADMIN ONLY
# =========================================

@app.route("/api/jarvis/chat", methods=["POST"])
@admin_required
def jarvis_chat():

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        data = {}

    message = data.get("message", "")

    if not isinstance(message, str) or not message.strip():

        return jsonify({
            "status": "error",
            "message": "Please provide a valid message."
        }), 400

    if len(message) > 4000:

        return jsonify({
            "status": "error",
            "message": "Message is too long. Maximum 4000 characters."
        }), 400

    try:
        result = generate_jarvis_response(message)

        return jsonify({
            "status": "success",
            "reply": result["reply"],
            "tools_used": result["tools_used"]
        })

    except Exception as error:

        print("\n========== JARVIS ERROR ==========")
        print(f"Error type: {type(error).__name__}")
        print(f"Error message: {error}")

        traceback.print_exc()

        print("==================================\n")

        return jsonify({
            "status": "error",
            "message": "JARVIS is temporarily unavailable."
        }), 502


# =========================================
# JARVIS INTELLIGENCE BRIEFING API
# ADMIN ONLY
# =========================================

@app.route("/api/jarvis/briefing", methods=["GET"])
@admin_required
def jarvis_briefing():

    try:
        result = generate_jarvis_briefing()

        return jsonify({
            "status": "success",
            "reply": result["reply"],
            "briefing_data": result["briefing_data"]
        })

    except Exception as error:

        print("\n========== JARVIS BRIEFING ERROR ==========")
        print(f"Error: {error}")

        traceback.print_exc()

        print("===========================================\n")

        return jsonify({
            "status": "error",
            "message": "Unable to generate intelligence briefing."
        }), 500


# =========================================
# JARVIS TEXT-TO-SPEECH API
# ADMIN ONLY
# =========================================

@app.route("/api/jarvis/tts", methods=["POST"])
@admin_required
def jarvis_tts():

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        data = {}

    text = data.get("text", "")

    if not isinstance(text, str) or not text.strip():

        return jsonify({
            "status": "error",
            "message": "Text is required."
        }), 400

    if len(text) > 5000:

        return jsonify({
            "status": "error",
            "message": "Text is too long. Maximum 5000 characters."
        }), 400

    try:
        audio_data = generate_speech(text)

        return Response(
            audio_data,
            mimetype="audio/mpeg",
            headers={
                "Cache-Control": "no-store"
            }
        )

    except Exception as error:

        print("\n========== JARVIS VOICE ERROR ==========")
        print(f"Error type: {type(error).__name__}")
        print(f"Error message: {error}")

        traceback.print_exc()

        print("========================================\n")

        return jsonify({
            "status": "error",
            "message": "Voice generation failed. Check backend logs."
        }), 502


# =========================================
# CODING PLATFORM APIs
# PUBLIC READ
# =========================================

@app.route("/api/platforms/leetcode")
def leetcode_profile():

    return jsonify(get_leetcode_data())


@app.route("/api/platforms/codechef")
def codechef_profile():

    return jsonify(get_codechef_data())


@app.route("/api/platforms/codeforces")
def codeforces_profile():

    return jsonify(get_codeforces_data())


@app.route("/api/platforms/all")
def all_platform_profiles():

    return jsonify(get_all_platform_data())


# =========================================
# LEETCODE CALENDAR API
# PUBLIC READ
# =========================================

@app.route("/api/platforms/leetcode/calendar", methods=["GET"])
def leetcode_calendar():

    year = request.args.get(
        "year",
        datetime.now().year,
        type=int
    )

    return jsonify(
        get_leetcode_calendar(
            username="MayankChanchlani",
            year=year
        )
    )


# =========================================
# AUTOMATIC CODEFORCES SYNC
# =========================================

def run_codeforces_auto_sync():

    try:
        print("\n[JARVIS] Starting automatic Codeforces sync...")

        result = sync_codeforces_activity()

        if result.get("status") == "success":

            print("[JARVIS] Codeforces sync completed.")

            print(
                f"[JARVIS] DSA imported: "
                f"{result.get('dsa_imported', 0)}"
            )

            print(
                f"[JARVIS] Activity imported: "
                f"{result.get('activity_imported', 0)}"
            )

            print(
                f"[JARVIS] New problems: "
                f"{result.get('new_problems', [])}"
            )

        else:

            print("[JARVIS] Codeforces sync failed:")
            print(result)

    except Exception as error:

        print("[JARVIS] Automatic sync error:", error)
        traceback.print_exc()


# =========================================
# BACKGROUND SCHEDULER
# =========================================

_scheduler = None


def start_background_scheduler():

    global _scheduler

    if _scheduler is not None and _scheduler.running:

        print("[JARVIS] Scheduler is already running.")

        return _scheduler

    scheduler_instance = BackgroundScheduler(
        timezone="UTC"
    )

    scheduler_instance.add_job(
        func=run_codeforces_auto_sync,
        trigger="interval",
        minutes=5,
        id="codeforces_auto_sync",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
        misfire_grace_time=120,
        next_run_time=datetime.now(timezone.utc)
    )

    scheduler_instance.start()

    _scheduler = scheduler_instance

    print("\n====================================")
    print(" DEVOS BACKGROUND SCHEDULER ONLINE")
    print(" Codeforces sync: Every 5 minutes")
    print(" Initial sync: Immediate")
    print("====================================\n")

    return _scheduler


# =========================================
# SCHEDULER STARTUP CONTROL
# =========================================

RUN_SCHEDULER = (
    os.getenv("RUN_SCHEDULER", "false").lower()
    in ("true", "1", "yes")
)

if RUN_SCHEDULER:

    start_background_scheduler()

    print("[DEVOS] Scheduler started through environment configuration.")

else:

    print("[DEVOS] Automatic scheduler is disabled.")


# =========================================
# ACTIVITY ENGINE APIs
# PUBLIC READ
# =========================================

@app.route("/api/activity/overview", methods=["GET"])
def activity_overview():

    try:
        platforms = [
            "leetcode",
            "codechef",
            "codeforces"
        ]

        platform_activity = {
            platform: get_daily_activity(platform=platform)
            for platform in platforms
        }

        return jsonify({
            "status": "success",
            "platform_summary": get_platform_problem_summary(),
            "daily_activity": get_daily_activity(),
            "platform_daily_activity": platform_activity
        })

    except Exception as error:

        print("Activity Overview Error:", error)
        traceback.print_exc()

        return jsonify({
            "status": "error",
            "message": "Unable to fetch activity overview"
        }), 500


# =========================================
# MANUAL LEETCODE SYNC
# ADMIN ONLY
# =========================================

@app.route("/api/activity/leetcode/sync", methods=["POST"])
@admin_required
def sync_leetcode():

    try:
        result = sync_leetcode_activity()

        status_code = (
            200
            if result.get("status") == "success"
            else 502
        )

        return jsonify(result), status_code

    except Exception as error:

        print("Manual LeetCode Sync Error:", error)
        traceback.print_exc()

        return jsonify({
            "status": "error",
            "message": "LeetCode sync failed."
        }), 500


# =========================================
# MANUAL CODEFORCES SYNC
# ADMIN ONLY
# =========================================

@app.route("/api/activity/codeforces/sync", methods=["POST"])
@admin_required
def sync_codeforces():

    try:
        result = sync_codeforces_activity()

        status_code = (
            200
            if result.get("status") == "success"
            else 502
        )

        return jsonify(result), status_code

    except Exception as error:

        print("Manual Codeforces Sync Error:", error)
        traceback.print_exc()

        return jsonify({
            "status": "error",
            "message": "Codeforces sync failed."
        }), 500


# =========================================
# ACTIVITY PROBLEMS API
# PUBLIC READ
# =========================================

@app.route("/api/activity/problems", methods=["GET"])
def activity_problems():

    try:
        with get_connection() as conn:

            rows = conn.execute("""
                SELECT *
                FROM platform_problems
                ORDER BY solved_at DESC
                LIMIT 100
            """).fetchall()

        return jsonify({
            "status": "success",
            "problems": [dict(row) for row in rows]
        })

    except Exception as error:

        print("Activity Problems Error:", error)
        traceback.print_exc()

        return jsonify({
            "status": "error",
            "message": "Unable to fetch activity problems"
        }), 500


# =========================================
# LEETCODE HISTORICAL ACTIVITY IMPORTER
# ADMIN ONLY
# =========================================

LOCAL_TZ = ZoneInfo("Asia/Kolkata")
MAX_IMPORT_ROWS = 5000


def first_non_empty(row, keys):

    for key in keys:

        value = row.get(key)

        if value is not None and str(value).strip():

            return value

    return None


def parse_leetcode_date(value):

    if value is None or not str(value).strip():

        raise ValueError("Submission date is missing.")

    raw = str(value).strip()

    # Unix timestamp: seconds or milliseconds.
    if raw.isdigit():

        timestamp = float(raw)

        if timestamp > 10_000_000_000:

            timestamp /= 1000

        return datetime.fromtimestamp(
            timestamp,
            timezone.utc
        ).astimezone(LOCAL_TZ).date().isoformat()

    # Date-only value.
    try:

        return datetime.strptime(
            raw[:10],
            "%Y-%m-%d"
        ).date().isoformat()

    except ValueError:

        pass

    # ISO datetime.
    try:

        parsed = datetime.fromisoformat(
            raw.replace("Z", "+00:00")
        )

    except ValueError:

        raise ValueError("Invalid submission date.")

    if parsed.tzinfo is None:

        parsed = parsed.replace(tzinfo=LOCAL_TZ)

    else:

        parsed = parsed.astimezone(LOCAL_TZ)

    return parsed.date().isoformat()


def extract_leetcode_rows(payload):

    if isinstance(payload, list):

        return payload, False

    if not isinstance(payload, dict):

        raise ValueError("Invalid JSON structure.")

    data = payload.get("data")

    if isinstance(data, dict):

        payload = data

    # These lists contain accepted submissions.
    for key in (
        "recentAcSubmissionList",
        "recent_ac_submission_list",
        "accepted_submissions"
    ):

        rows = payload.get(key)

        if isinstance(rows, list):

            return rows, True

    # These lists may contain non-accepted submissions.
    for key in (
        "submissions",
        "recentSubmissionList",
        "records",
        "problems"
    ):

        rows = payload.get(key)

        if isinstance(rows, list):

            return rows, False

    raise ValueError("No supported submission list found.")


def normalize_leetcode_row(row, accepted_only=False):

    if not isinstance(row, dict):

        raise ValueError("Invalid submission record.")

    status = first_non_empty(row, (
        "statusDisplay",
        "status_display",
        "status",
        "result"
    ))

    accepted_statuses = {
        "accepted",
        "ac",
        "10",
        "success",
        "passed"
    }

    if not accepted_only:

        if (
            status is None
            or str(status).strip().lower()
            not in accepted_statuses
        ):

            return None

    title = first_non_empty(row, (
        "title",
        "problem_name",
        "questionTitle",
        "name"
    ))

    slug = first_non_empty(row, (
        "titleSlug",
        "title_slug",
        "slug",
        "problem_slug"
    ))

    if not slug and title:

        slug = "-".join(
            re.sub(
                r"[^a-z0-9]+",
                " ",
                str(title).lower()
            ).split()
        )

    if not title and slug:

        title = str(slug).replace("-", " ").title()

    if not title or not slug:

        raise ValueError("Problem title or slug is missing.")

    timestamp = first_non_empty(row, (
        "timestamp",
        "submitTime",
        "submissionTime",
        "submitted_at",
        "solved_at",
        "date",
        "created_at"
    ))

    solved_at = parse_leetcode_date(timestamp)

    slug = str(slug).strip().strip("/")

    if not slug or len(slug) > 200:

        raise ValueError("Invalid problem slug.")

    return {
        "problem_key": slug,
        "problem_name": str(title).strip()[:200],
        "problem_url": f"https://leetcode.com/problems/{slug}/",
        "solved_at": solved_at
    }


@app.route(
    "/api/activity/leetcode/import",
    methods=["POST"]
)
@admin_required
def import_leetcode_history():

    try:

        uploaded_file = request.files.get("file")

        if uploaded_file:

            filename = (uploaded_file.filename or "").lower()

            raw_data = uploaded_file.read()

            if not raw_data:

                return jsonify({
                    "status": "error",
                    "message": "Uploaded file is empty."
                }), 400

            if filename.endswith(".csv"):

                text_data = raw_data.decode("utf-8-sig")

                reader = csv.DictReader(
                    io.StringIO(text_data)
                )

                rows = list(reader)

                accepted_only = False

            elif filename.endswith(".json"):

                payload = json.loads(
                    raw_data.decode("utf-8-sig")
                )

                rows, accepted_only = extract_leetcode_rows(payload)

            else:

                return jsonify({
                    "status": "error",
                    "message": "Upload a CSV or JSON file."
                }), 400

        else:

            payload = request.get_json(silent=True)

            if payload is None:

                return jsonify({
                    "status": "error",
                    "message": "Provide a JSON body or upload a file."
                }), 400

            rows, accepted_only = extract_leetcode_rows(payload)

        if len(rows) > MAX_IMPORT_ROWS:

            return jsonify({
                "status": "error",
                "message": "Maximum 5000 rows per import."
            }), 413

        # =====================================
        # IMPORT COUNTERS
        # =====================================

        imported = 0
        duplicates = 0
        activity_errors = 0

        dsa_imported = 0
        dsa_duplicates = 0
        dsa_updated = 0
        dsa_errors = 0

        skipped = 0
        invalid = []

        from activity_engine import record_verified_problem

        # =====================================
        # PROCESS EACH SUBMISSION
        # =====================================

        for index, row in enumerate(rows, start=1):

            try:

                problem = normalize_leetcode_row(
                    row,
                    accepted_only=accepted_only
                )

                if problem is None:

                    skipped += 1

                    continue

            except (ValueError, TypeError, KeyError) as error:

                invalid.append({
                    "row": index,
                    "reason": str(error)
                })

                continue

            # =================================
            # 1. ACTIVITY ENGINE
            # =================================

            try:

                activity_result = record_verified_problem(
                    platform="leetcode",
                    problem_key=problem["problem_key"],
                    problem_name=problem["problem_name"],
                    solved_at=problem["solved_at"],
                    problem_url=problem["problem_url"],
                    source="manual_import"
                )

                if activity_result.get("recorded"):

                    imported += 1

                else:

                    duplicates += 1

            except Exception as error:

                activity_errors += 1

                print(
                    f"[LeetCode Activity Error] "
                    f"Row {index}: {error}"
                )

                traceback.print_exc()

            # =================================
            # 2. DSA TRACKER
            # =================================

            try:

                dsa_result = add_external_problem(
                    platform="leetcode",
                    external_id=problem["problem_key"],
                    problem_name=problem["problem_name"],
                    difficulty=first_non_empty(
                        row,
                        ("difficulty", "level")
                    ),
                    topic_tags=first_non_empty(
                        row,
                        ("topicTags", "tags", "topics")
                    ),
                    problem_url=problem["problem_url"],
                    solved_at=problem["solved_at"]
                )

                if dsa_result.get("inserted"):

                    dsa_imported += 1

                elif dsa_result.get("updated"):

                    dsa_updated += 1

                else:

                    dsa_duplicates += 1

            except Exception as error:

                dsa_errors += 1

                print(
                    f"[LeetCode DSA Tracker Error] "
                    f"Row {index}: {error}"
                )

                traceback.print_exc()

        # =====================================
        # FINAL RESPONSE
        # =====================================

        return jsonify({

            "status": "success",
            "platform": "leetcode",

            "rows_received": len(rows),

            "activity_engine": {
                "imported": imported,
                "duplicates": duplicates,
                "errors": activity_errors
            },

            "dsa_tracker": {
                "imported": dsa_imported,
                "duplicates": dsa_duplicates,
                "updated": dsa_updated,
                "errors": dsa_errors,
                "summary": get_dsa_summary()
            },

            "skipped_not_accepted": skipped,

            "invalid_count": len(invalid),
            "invalid_rows": invalid[:100],

            "activity_summary": get_platform_problem_summary()

        })

    except UnicodeDecodeError:

        return jsonify({
            "status": "error",
            "message": "Save your file using UTF-8 encoding."
        }), 400

    except json.JSONDecodeError:

        return jsonify({
            "status": "error",
            "message": "Invalid JSON file."
        }), 400

    except ValueError as error:

        return jsonify({
            "status": "error",
            "message": str(error)
        }), 400

    except Exception as error:

        print("[LeetCode Import Error]", error)

        traceback.print_exc()

        return jsonify({
            "status": "error",
            "message": "LeetCode import failed. Check backend logs."
        }), 500


# =========================================
# GLOBAL ERROR HANDLERS
# =========================================

@app.errorhandler(413)
def request_entity_too_large(error):

    return jsonify({
        "status": "error",
        "message": "Request too large. Maximum upload size is 10 MB."
    }), 413


@app.errorhandler(404)
def not_found(error):

    return jsonify({
        "status": "error",
        "message": "API endpoint not found."
    }), 404


@app.errorhandler(500)
def internal_server_error(error):

    return jsonify({
        "status": "error",
        "message": "An internal server error occurred."
    }), 500


# =========================================
# RUN SERVER
# =========================================

if __name__ == "__main__":

    if _scheduler is None or not _scheduler.running:

        start_background_scheduler()

    try:

        app.run(
            host="127.0.0.1",
            port=int(os.getenv("PORT", "5000")),
            debug=False,
            use_reloader=False
        )

    finally:

        if _scheduler is not None and _scheduler.running:

            _scheduler.shutdown(wait=False)

            print("[JARVIS] Background scheduler stopped.")
