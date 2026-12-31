
import sqlite3

from pathlib import Path
from datetime import datetime, date, timedelta
from contextlib import contextmanager
from zoneinfo import ZoneInfo


# =========================================================
# CONFIGURATION
# =========================================================

DB_PATH = Path(__file__).resolve().parent / "devos.db"

LOCAL_TZ = ZoneInfo("Asia/Kolkata")

DEFAULT_TOPIC_TARGET = 500

SUPPORTED_PLATFORMS = [
    "LeetCode",
    "CodeChef",
    "Codeforces",
    "GFG",
    "Other"
]

SUPPORTED_DIFFICULTIES = ["Easy", "Medium", "Hard"]

DSA_TOPICS = [
    "Arrays",
    "Strings",
    "Hashing",
    "Two Pointers",
    "Sliding Window",
    "Binary Search",
    "Sorting",
    "Linked Lists",
    "Stacks",
    "Queues",
    "Recursion",
    "Backtracking",
    "Trees",
    "Binary Search Trees",
    "Heaps",
    "Graphs",
    "Greedy",
    "Dynamic Programming",
    "Tries",
    "Bit Manipulation",
    "Math",
    "Unclassified"
]


# =========================================================
# TAG MAPPING
# =========================================================

TAG_MAPPING = {
    "arrays": "Arrays",
    "array": "Arrays",
    "matrices": "Arrays",
    "matrix": "Arrays",
    "prefix sums": "Arrays",
    "prefix sum": "Arrays",

    "strings": "Strings",
    "string": "Strings",
    "string matching": "Strings",
    "string manipulation": "Strings",

    "hashing": "Hashing",
    "hash table": "Hashing",
    "hash tables": "Hashing",
    "hash map": "Hashing",
    "hashmaps": "Hashing",

    "two pointers": "Two Pointers",
    "two pointer": "Two Pointers",

    "sliding window": "Sliding Window",

    "binary search": "Binary Search",
    "ternary search": "Binary Search",

    "sortings": "Sorting",
    "sorting": "Sorting",

    "linked list": "Linked Lists",
    "linked lists": "Linked Lists",

    "stack": "Stacks",
    "stacks": "Stacks",

    "queue": "Queues",
    "queues": "Queues",

    "recursion": "Recursion",
    "divide and conquer": "Recursion",

    "backtracking": "Backtracking",

    "trees": "Trees",
    "tree": "Trees",
    "tree algorithms": "Trees",

    "binary search tree": "Binary Search Trees",
    "binary search trees": "Binary Search Trees",

    "heaps": "Heaps",
    "heap": "Heaps",

    "graphs": "Graphs",
    "graph": "Graphs",
    "shortest paths": "Graphs",
    "dsu": "Graphs",
    "disjoint set union": "Graphs",
    "topological sort": "Graphs",
    "flows": "Graphs",

    "greedy": "Greedy",

    "dp": "Dynamic Programming",
    "dynamic programming": "Dynamic Programming",

    "tries": "Tries",
    "trie": "Tries",

    "bitmasks": "Bit Manipulation",
    "bitmask": "Bit Manipulation",
    "bit manipulation": "Bit Manipulation",
    "bit operations": "Bit Manipulation",

    "math": "Math",
    "number theory": "Math",
    "combinatorics": "Math",
    "probabilities": "Math",
    "probability": "Math",
    "geometry": "Math"
}


# =========================================================
# DATABASE CONNECTION
# =========================================================

@contextmanager
def get_connection():

    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row

    try:
        connection.execute("PRAGMA foreign_keys = ON")
        yield connection
        connection.commit()

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


# =========================================================
# DATE UTILITIES
# =========================================================

def get_local_date():
    return datetime.now(LOCAL_TZ).date()


def normalize_solved_date(value, allow_today=False):

    if value is None or str(value).strip() == "":

        if allow_today:
            return get_local_date().isoformat()

        raise ValueError("A verified solve date is required.")

    if isinstance(value, datetime):

        parsed = value

        if parsed.tzinfo:
            parsed = parsed.astimezone(LOCAL_TZ)

        return parsed.date().isoformat()

    if isinstance(value, date):
        return value.isoformat()

    value = str(value).strip()

    try:

        parsed = datetime.fromisoformat(
            value.replace("Z", "+00:00")
        )

        if parsed.tzinfo:
            parsed = parsed.astimezone(LOCAL_TZ)

        return parsed.date().isoformat()

    except ValueError:

        try:
            return date.fromisoformat(value).isoformat()

        except ValueError:
            raise ValueError(
                "Invalid date. Use YYYY-MM-DD or an ISO timestamp."
            )


# =========================================================
# DAILY ACTIVITY
# =========================================================

def refresh_daily_activity(connection, activity_date=None):

    if activity_date:

        connection.execute("""
            DELETE FROM dsa_daily_activity
            WHERE activity_date = ?
        """, (activity_date,))

        row = connection.execute("""
            SELECT
                COUNT(*) AS problems_solved,
                COUNT(DISTINCT topic) AS topics_practised
            FROM dsa_problems
            WHERE solved_at = ?
        """, (activity_date,)).fetchone()

        if row["problems_solved"] > 0:

            connection.execute("""
                INSERT INTO dsa_daily_activity (
                    activity_date,
                    problems_solved,
                    topics_practised
                )
                VALUES (?, ?, ?)
            """, (
                activity_date,
                row["problems_solved"],
                row["topics_practised"]
            ))

    else:

        connection.execute("""
            DELETE FROM dsa_daily_activity
        """)

        connection.execute("""
            INSERT INTO dsa_daily_activity (
                activity_date,
                problems_solved,
                topics_practised
            )
            SELECT
                solved_at,
                COUNT(*),
                COUNT(DISTINCT topic)
            FROM dsa_problems
            GROUP BY solved_at
        """)


def get_daily_activity(days=365):

    try:
        days = int(days)

    except (ValueError, TypeError):
        days = 365

    days = max(1, min(days, 5000))

    start_date = (
        get_local_date() - timedelta(days=days - 1)
    ).isoformat()

    with get_connection() as connection:

        rows = connection.execute("""
            SELECT
                activity_date,
                problems_solved,
                topics_practised
            FROM dsa_daily_activity
            WHERE activity_date >= ?
            ORDER BY activity_date ASC
        """, (start_date,)).fetchall()

    return [dict(row) for row in rows]


# =========================================================
# DATABASE INITIALIZATION
# =========================================================

def initialize_database():

    with get_connection() as connection:

        connection.execute("""
            CREATE TABLE IF NOT EXISTS dsa_problems (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                problem_name TEXT NOT NULL,
                platform TEXT NOT NULL,
                difficulty TEXT,
                topic TEXT NOT NULL,
                problem_url TEXT,
                solved_at TEXT NOT NULL,
                external_id TEXT,
                notes TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS dsa_daily_activity (
                activity_date TEXT PRIMARY KEY,
                problems_solved INTEGER DEFAULT 0,
                topics_practised INTEGER DEFAULT 0
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS dsa_topic_goals (
                topic TEXT PRIMARY KEY,
                target_problems INTEGER DEFAULT 500
            )
        """)

        for topic in DSA_TOPICS:

            connection.execute("""
                INSERT OR IGNORE INTO dsa_topic_goals (
                    topic,
                    target_problems
                )
                VALUES (?, ?)
            """, (topic, DEFAULT_TOPIC_TARGET))

        placeholders = ",".join("?" for _ in DSA_TOPICS)

        connection.execute(f"""
            UPDATE dsa_topic_goals
            SET target_problems = ?
            WHERE topic IN ({placeholders})
        """, (DEFAULT_TOPIC_TARGET, *DSA_TOPICS))

        # Remove old duplicate external records.
        connection.execute("""
            DELETE FROM dsa_problems
            WHERE external_id IS NOT NULL
            AND id NOT IN (
                SELECT MIN(id)
                FROM dsa_problems
                WHERE external_id IS NOT NULL
                GROUP BY platform, external_id
            )
        """)

        # Prevent future duplicates.
        connection.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS
            idx_dsa_external_problem
            ON dsa_problems(platform, external_id)
            WHERE external_id IS NOT NULL
        """)

        refresh_daily_activity(connection)


# =========================================================
# TOPIC CLASSIFICATION
# =========================================================

def normalize_tags(tags):

    if tags is None:
        return []

    if isinstance(tags, str):
        tags = tags.split(",")

    elif isinstance(tags, dict):
        tags = list(tags.keys())

    if not isinstance(tags, (list, tuple, set)):
        return []

    return [
        str(tag).strip().lower()
        for tag in tags
        if str(tag).strip()
    ]


def classify_topic(tags):

    normalized_tags = normalize_tags(tags)

    for tag in normalized_tags:

        if tag in TAG_MAPPING:
            return TAG_MAPPING[tag]

    return "Unclassified"


def classify_codeforces_topic(tags):
    return classify_topic(tags)


# =========================================================
# DIFFICULTY NORMALIZATION
# =========================================================

def normalize_difficulty(value):

    if value is None:
        return None

    if isinstance(value, str):

        normalized = value.strip().lower()

        if normalized == "easy":
            return "Easy"

        if normalized == "medium":
            return "Medium"

        if normalized == "hard":
            return "Hard"

    try:
        rating = int(value)

    except (ValueError, TypeError):
        return None

    if rating < 1200:
        return "Easy"

    if rating < 1800:
        return "Medium"

    return "Hard"


# =========================================================
# MANUAL PROBLEM ENTRY
# =========================================================

def add_problem(
    problem_name,
    platform,
    difficulty,
    topic,
    problem_url=None,
    solved_at=None,
    external_id=None,
    notes=None
):

    if not problem_name or not str(problem_name).strip():
        raise ValueError("Problem name is required")

    if platform not in SUPPORTED_PLATFORMS:
        raise ValueError("Invalid platform")

    if topic not in DSA_TOPICS:
        raise ValueError("Invalid DSA topic")

    difficulty = normalize_difficulty(difficulty)

    solved_date = normalize_solved_date(
        solved_at,
        allow_today=True
    )

    external_id = (
        str(external_id).strip()
        if external_id is not None
        else None
    )

    if external_id == "":
        external_id = None

    with get_connection() as connection:

        cursor = connection.execute("""
            INSERT OR IGNORE INTO dsa_problems (
                problem_name,
                platform,
                difficulty,
                topic,
                problem_url,
                solved_at,
                external_id,
                notes
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            str(problem_name).strip(),
            platform,
            difficulty,
            topic,
            problem_url,
            solved_date,
            external_id,
            notes
        ))

        if cursor.rowcount == 0 and external_id:

            existing = connection.execute("""
                SELECT id
                FROM dsa_problems
                WHERE platform = ?
                AND external_id = ?
            """, (platform, external_id)).fetchone()

            return existing["id"] if existing else None

        if cursor.rowcount > 0:

            refresh_daily_activity(
                connection,
                solved_date
            )

            return cursor.lastrowid

        return None


# =========================================================
# EXTERNAL PROBLEM IMPORT
# =========================================================

def add_external_problem(
    platform,
    external_id,
    problem_name,
    difficulty=None,
    topic_tags=None,
    problem_url=None,
    solved_at=None
):

    platform_names = {
        "codeforces": "Codeforces",
        "leetcode": "LeetCode",
        "codechef": "CodeChef",
        "gfg": "GFG"
    }

    platform_key = str(platform).strip().lower()
    platform_name = platform_names.get(platform_key)

    if not platform_name:
        raise ValueError("Unsupported external platform")

    if not external_id:
        raise ValueError("External problem ID is required")

    if not problem_name or not str(problem_name).strip():
        raise ValueError("Problem name is required")

    external_id = str(external_id).strip()

    solved_date = normalize_solved_date(
        solved_at,
        allow_today=False
    )

    topic = classify_topic(topic_tags)
    difficulty = normalize_difficulty(difficulty)

    problem_name = str(problem_name).strip()

    with get_connection() as connection:

        existing = connection.execute("""
            SELECT *
            FROM dsa_problems
            WHERE platform = ?
            AND external_id = ?
        """, (
            platform_name,
            external_id
        )).fetchone()

        if existing:

            old_date = existing["solved_at"]

            final_date = min(
                old_date,
                solved_date
            )

            connection.execute("""
                UPDATE dsa_problems
                SET problem_name = ?,
                    difficulty = COALESCE(?, difficulty),
                    topic = CASE
                        WHEN ? != 'Unclassified' THEN ?
                        ELSE topic
                    END,
                    problem_url = COALESCE(?, problem_url),
                    solved_at = ?
                WHERE id = ?
            """, (
                problem_name,
                difficulty,
                topic,
                topic,
                problem_url,
                final_date,
                existing["id"]
            ))

            refresh_daily_activity(
                connection,
                old_date
            )

            if final_date != old_date:
                refresh_daily_activity(
                    connection,
                    final_date
                )

            return {
                "inserted": False,
                "updated": True,
                "problem_id": existing["id"],
                "problem_name": problem_name,
                "platform": platform_name,
                "topic": topic,
                "difficulty": difficulty,
                "solved_at": final_date
            }

        cursor = connection.execute("""
            INSERT INTO dsa_problems (
                problem_name,
                platform,
                difficulty,
                topic,
                problem_url,
                solved_at,
                external_id,
                notes
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            problem_name,
            platform_name,
            difficulty,
            topic,
            problem_url,
            solved_date,
            external_id,
            "Automatically detected by DevOS"
        ))

        refresh_daily_activity(
            connection,
            solved_date
        )

        return {
            "inserted": True,
            "updated": False,
            "problem_id": cursor.lastrowid,
            "problem_name": problem_name,
            "platform": platform_name,
            "topic": topic,
            "difficulty": difficulty,
            "solved_at": solved_date
        }


# =========================================================
# LEETCODE HISTORY IMPORT HELPER
# =========================================================

def import_leetcode_problems(submissions):

    if not isinstance(submissions, list):
        raise ValueError("Submissions must be a list.")

    imported = 0
    duplicates = 0
    updated = 0
    errors = []

    for index, submission in enumerate(submissions, start=1):

        try:

            if not isinstance(submission, dict):
                raise ValueError("Invalid submission format.")

            title = (
                submission.get("title")
                or submission.get("problem_name")
            )

            slug = (
                submission.get("titleSlug")
                or submission.get("title_slug")
                or submission.get("problem_key")
            )

            timestamp = submission.get("timestamp")

            if not title or not slug or timestamp is None:
                raise ValueError(
                    "Problem title, slug and timestamp are required."
                )

            solved_date = datetime.fromtimestamp(
                int(timestamp),
                tz=LOCAL_TZ
            ).date().isoformat()

            result = add_external_problem(
                platform="leetcode",
                external_id=slug,
                problem_name=title,
                difficulty=submission.get("difficulty"),
                topic_tags=submission.get("topicTags"),
                problem_url=(
                    "https://leetcode.com/problems/"
                    + str(slug)
                    + "/"
                ),
                solved_at=solved_date
            )

            if result["inserted"]:
                imported += 1

            elif result.get("updated"):
                updated += 1

            else:
                duplicates += 1

        except (
            ValueError,
            TypeError,
            KeyError,
            OverflowError,
            OSError
        ) as error:

            errors.append({
                "row": index,
                "reason": str(error)
            })

    return {
        "status": "success",
        "platform": "LeetCode",
        "rows_received": len(submissions),
        "imported": imported,
        "updated": updated,
        "duplicates": duplicates,
        "invalid_count": len(errors),
        "invalid_rows": errors[:100]
    }


# =========================================================
# TOPIC PROGRESS
# =========================================================

def get_topics():

    with get_connection() as connection:

        rows = connection.execute("""
            SELECT
                t.topic,
                t.target_problems,
                COUNT(p.id) AS problems_solved
            FROM dsa_topic_goals t
            LEFT JOIN dsa_problems p
                ON p.topic = t.topic
            GROUP BY t.topic, t.target_problems
            ORDER BY t.topic
        """).fetchall()

    result = []

    for row in rows:

        target = (
            row["target_problems"]
            or DEFAULT_TOPIC_TARGET
        )

        solved = row["problems_solved"]

        progress = (
            round(min(solved / target * 100, 100), 1)
            if target > 0 else 0
        )

        result.append({
            "topic": row["topic"],
            "target": target,
            "solved": solved,
            "remaining": max(target - solved, 0),
            "progress": progress
        })

    return result


def update_topic_goal(topic, target):

    if topic not in DSA_TOPICS:
        raise ValueError("Invalid DSA topic")

    try:
        target = int(target)

    except (ValueError, TypeError):
        raise ValueError("Target must be a number")

    if target < 1 or target > 10000:
        raise ValueError("Target must be between 1 and 10000")

    with get_connection() as connection:

        connection.execute("""
            INSERT INTO dsa_topic_goals (
                topic,
                target_problems
            )
            VALUES (?, ?)
            ON CONFLICT(topic)
            DO UPDATE SET target_problems = excluded.target_problems
        """, (topic, target))

    return {
        "topic": topic,
        "target": target
    }


# =========================================================
# PROBLEM HISTORY
# =========================================================

def get_recent_problems(limit=20):

    try:
        limit = int(limit)

    except (ValueError, TypeError):
        limit = 20

    limit = max(1, min(limit, 5000))

    with get_connection() as connection:

        rows = connection.execute("""
            SELECT *
            FROM dsa_problems
            ORDER BY solved_at DESC, id DESC
            LIMIT ?
        """, (limit,)).fetchall()

    return [dict(row) for row in rows]


def get_problems_by_topic(topic, limit=100):

    if topic not in DSA_TOPICS:
        raise ValueError("Invalid DSA topic")

    try:
        limit = int(limit)

    except (ValueError, TypeError):
        limit = 100

    limit = max(1, min(limit, 5000))

    with get_connection() as connection:

        rows = connection.execute("""
            SELECT *
            FROM dsa_problems
            WHERE topic = ?
            ORDER BY solved_at DESC, id DESC
            LIMIT ?
        """, (topic, limit)).fetchall()

    return [dict(row) for row in rows]


def get_problem_by_id(problem_id):

    with get_connection() as connection:

        row = connection.execute("""
            SELECT *
            FROM dsa_problems
            WHERE id = ?
        """, (problem_id,)).fetchone()

    return dict(row) if row else None


# =========================================================
# DSA SUMMARY
# =========================================================

def get_dsa_summary():

    today = get_local_date()
    today_string = today.isoformat()

    week_start = (
        today - timedelta(days=6)
    ).isoformat()

    with get_connection() as connection:

        total = connection.execute("""
            SELECT COUNT(*) AS total
            FROM dsa_problems
        """).fetchone()["total"]

        today_count = connection.execute("""
            SELECT COUNT(*) AS total
            FROM dsa_problems
            WHERE solved_at = ?
        """, (today_string,)).fetchone()["total"]

        weekly = connection.execute("""
            SELECT COUNT(*) AS total
            FROM dsa_problems
            WHERE solved_at >= ?
            AND solved_at <= ?
        """, (
            week_start,
            today_string
        )).fetchone()["total"]

        active_days = connection.execute("""
            SELECT COUNT(DISTINCT solved_at) AS total
            FROM dsa_problems
        """).fetchone()["total"]

        topics = connection.execute("""
            SELECT COUNT(DISTINCT topic) AS total
            FROM dsa_problems
            WHERE topic != 'Unclassified'
        """).fetchone()["total"]

        unclassified = connection.execute("""
            SELECT COUNT(*) AS total
            FROM dsa_problems
            WHERE topic = 'Unclassified'
        """).fetchone()["total"]

        platform_rows = connection.execute("""
            SELECT platform, COUNT(*) AS total
            FROM dsa_problems
            GROUP BY platform
        """).fetchall()

        difficulty_rows = connection.execute("""
            SELECT difficulty, COUNT(*) AS total
            FROM dsa_problems
            WHERE difficulty IS NOT NULL
            GROUP BY difficulty
        """).fetchall()

    return {
        "total_problems": total,
        "solved_today": today_count,
        "solved_last_7_days": weekly,
        "active_days": active_days,
        "topics_practised": topics,
        "unclassified_problems": unclassified,

        "platform_breakdown": {
            row["platform"]: row["total"]
            for row in platform_rows
        },

        "difficulty_breakdown": {
            row["difficulty"]: row["total"]
            for row in difficulty_rows
        }
    }


# =========================================================
# INITIALIZE
# =========================================================

initialize_database()
