
import os
import sqlite3
import json
import re

from pathlib import Path
from datetime import datetime, timezone, date, timedelta
from zoneinfo import ZoneInfo


DB_PATH = Path(
    os.getenv(
        "DEVOS_DB_PATH",
        str(Path(__file__).resolve().parent / "devos.db")
    )
)
DB_PATH.parent.mkdir(parents=True, exist_ok=True)
LOCAL_TZ = ZoneInfo("Asia/Kolkata")


# =========================================
# DATABASE CONNECTION
# =========================================

def get_connection():
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    return connection


def get_local_date():
    return datetime.now(LOCAL_TZ).date()


def normalize_solved_date(value):
    if isinstance(value, datetime):
        if value.tzinfo:
            value = value.astimezone(LOCAL_TZ)
        return value.date().isoformat()

    if isinstance(value, date):
        return value.isoformat()

    if not value:
        raise ValueError("A verified solve date is required")

    raw = str(value).strip()

    try:
        return date.fromisoformat(raw[:10]).isoformat()
    except ValueError:
        raise ValueError("Invalid solve date. Use YYYY-MM-DD.")


def normalize_platform(platform):
    return str(platform or "").strip().lower()


def normalize_problem_name(name):
    return re.sub(
        r"[^a-z0-9]+",
        "",
        str(name or "").lower()
    )


def normalize_problem_key(platform, problem_key, problem_url=None):

    platform = normalize_platform(platform)
    raw_key = str(problem_key or "").strip()

    if platform != "codeforces":
        return raw_key

    patterns = [
        r"(?:problemset/problem|gym)/(\d+)/([A-Za-z0-9]+)",
        r"^(\d+)-([A-Za-z0-9]+)$"
    ]

    candidates = [
        raw_key,
        str(problem_url or "").strip()
    ]

    for candidate in candidates:
        for pattern in patterns:
            match = re.search(
                pattern,
                candidate,
                re.IGNORECASE
            )

            if match:
                return (
                    f"{match.group(1)}-"
                    f"{match.group(2).upper()}"
                )

    return raw_key


# =========================================
# DATABASE HELPERS
# =========================================

def table_exists(conn, table_name):

    result = conn.execute("""
        SELECT name
        FROM sqlite_master
        WHERE type = 'table'
        AND name = ?
    """, (table_name,)).fetchone()

    return result is not None


def initialize_activity_database():

    with get_connection() as conn:

        conn.execute("""
            CREATE TABLE IF NOT EXISTS platform_problems (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                platform TEXT NOT NULL,
                problem_key TEXT NOT NULL,
                problem_name TEXT NOT NULL,
                problem_url TEXT,
                difficulty TEXT,
                topic TEXT,
                solved_at TEXT NOT NULL,
                source TEXT NOT NULL,
                created_at TEXT NOT NULL,
                UNIQUE(platform, problem_key)
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS platform_snapshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                platform TEXT NOT NULL,
                snapshot_date TEXT NOT NULL,
                total_solved INTEGER,
                rating REAL,
                extra_data TEXT,
                created_at TEXT NOT NULL,
                UNIQUE(platform, snapshot_date)
            )
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_platform_problems_date
            ON platform_problems(solved_at)
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_platform_problems_platform_date
            ON platform_problems(platform, solved_at)
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_platform_problems_topic_date
            ON platform_problems(topic, solved_at)
        """)

        if table_exists(conn, "dsa_problems"):

            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_dsa_problems_date
                ON dsa_problems(solved_at)
            """)

            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_dsa_problems_platform_date
                ON dsa_problems(platform, solved_at)
            """)

            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_dsa_problems_topic_date
                ON dsa_problems(topic, solved_at)
            """)

    migrate_codeforces_problem_keys()


# =========================================
# CODEFORCES DUPLICATE MIGRATION
# =========================================

def migrate_codeforces_problem_keys():

    with get_connection() as conn:

        rows = conn.execute("""
            SELECT *
            FROM platform_problems
            WHERE LOWER(platform) = 'codeforces'
            ORDER BY id ASC
        """).fetchall()

        groups = {}

        for row in rows:

            canonical_key = normalize_problem_key(
                "codeforces",
                row["problem_key"],
                row["problem_url"]
            )

            groups.setdefault(
                canonical_key,
                []
            ).append(row)

        merged_count = 0

        for canonical_key, group in groups.items():

            group.sort(
                key=lambda row: (
                    row["problem_key"] != canonical_key,
                    row["id"]
                )
            )

            keeper = group[0]

            solved_dates = [
                normalize_solved_date(row["solved_at"])
                for row in group
                if row["solved_at"]
            ]

            earliest_solved = (
                min(solved_dates)
                if solved_dates
                else keeper["solved_at"]
            )

            def first_available(field):
                for row in group:
                    value = row[field]
                    if value is not None and str(value).strip():
                        return value
                return None

            final_name = (
                first_available("problem_name")
                or keeper["problem_name"]
            )

            final_url = first_available("problem_url")
            final_difficulty = first_available("difficulty")
            final_topic = first_available("topic")
            final_source = (
                first_available("source")
                or keeper["source"]
            )

            for duplicate in group[1:]:

                conn.execute("""
                    DELETE FROM platform_problems
                    WHERE id = ?
                """, (duplicate["id"],))

                merged_count += 1

            conn.execute("""
                UPDATE platform_problems
                SET problem_key = ?,
                    problem_name = ?,
                    problem_url = ?,
                    difficulty = ?,
                    topic = ?,
                    solved_at = ?,
                    source = ?
                WHERE id = ?
            """, (
                canonical_key,
                final_name,
                final_url,
                final_difficulty,
                final_topic,
                earliest_solved,
                final_source,
                keeper["id"]
            ))

        print(
            f"[ACTIVITY ENGINE] Codeforces migration complete. "
            f"Duplicates merged: {merged_count}",
            flush=True
        )


# =========================================
# UNIFIED ACTIVITY SOURCE
# =========================================

def get_unified_activity_records():

    """
    dsa_problems is the primary source.

    platform_problems supplements it when a verified
    platform record has not yet been imported into DSA.

    Matching priority:
    1. Platform + external ID / problem key
    2. Platform + normalized problem name

    Duplicates are counted only once.
    """

    records = []
    seen_keys = set()

    with get_connection() as conn:

        dsa_rows = []

        if table_exists(conn, "dsa_problems"):

            dsa_rows = conn.execute("""
                SELECT
                    id,
                    problem_name,
                    platform,
                    difficulty,
                    topic,
                    problem_url,
                    solved_at,
                    external_id
                FROM dsa_problems
                ORDER BY id ASC
            """).fetchall()

        platform_rows = conn.execute("""
            SELECT
                id,
                problem_name,
                platform,
                difficulty,
                topic,
                problem_url,
                solved_at,
                problem_key
            FROM platform_problems
            ORDER BY id ASC
        """).fetchall()

    # DSA records get priority.
    for row in dsa_rows:

        platform = normalize_platform(row["platform"])
        external_id = str(row["external_id"] or "").strip()

        if external_id:
            identity = normalize_problem_key(
                platform,
                external_id,
                row["problem_url"]
            )
            dedup_key = (platform, identity)
        else:
            dedup_key = (
                platform,
                normalize_problem_name(row["problem_name"])
            )

        if not dedup_key[1]:
            dedup_key = (
                platform,
                f"dsa-row-{row['id']}"
            )

        if dedup_key in seen_keys:
            continue

        seen_keys.add(dedup_key)

        records.append({
            "id": row["id"],
            "platform": platform,
            "problem_name": row["problem_name"],
            "difficulty": row["difficulty"],
            "topic": row["topic"],
            "problem_url": row["problem_url"],
            "solved_at": normalize_solved_date(row["solved_at"]),
            "source_table": "dsa_problems"
        })

    # Platform records supplement missing DSA records.
    for row in platform_rows:

        platform = normalize_platform(row["platform"])

        problem_key = normalize_problem_key(
            platform,
            row["problem_key"],
            row["problem_url"]
        )

        if problem_key:
            dedup_key = (platform, problem_key)
        else:
            dedup_key = (
                platform,
                normalize_problem_name(row["problem_name"])
            )

        if dedup_key in seen_keys:
            continue

        seen_keys.add(dedup_key)

        records.append({
            "id": row["id"],
            "platform": platform,
            "problem_name": row["problem_name"],
            "difficulty": row["difficulty"],
            "topic": row["topic"],
            "problem_url": row["problem_url"],
            "solved_at": normalize_solved_date(row["solved_at"]),
            "source_table": "platform_problems"
        })

    records.sort(
        key=lambda item: (
            item["solved_at"],
            item["id"]
        )
    )

    return records


# =========================================
# RECORD VERIFIED PLATFORM PROBLEM
# =========================================

def record_verified_problem(
    platform,
    problem_key,
    problem_name,
    solved_at,
    problem_url=None,
    difficulty=None,
    topic=None,
    source="api"
):

    platform = normalize_platform(platform)
    problem_name = str(problem_name or "").strip()

    if not platform or not problem_key or not problem_name:
        raise ValueError(
            "Platform, problem key and name are required"
        )

    solved_at = normalize_solved_date(solved_at)

    problem_key = normalize_problem_key(
        platform,
        problem_key,
        problem_url
    )

    if not problem_key:
        raise ValueError("Problem key is required")

    created_at = datetime.now(timezone.utc).isoformat()

    with get_connection() as conn:

        existing = conn.execute("""
            SELECT *
            FROM platform_problems
            WHERE LOWER(platform) = ?
            AND problem_key = ?
        """, (
            platform,
            problem_key
        )).fetchone()

        if existing:

            earliest_solved = min(
                normalize_solved_date(existing["solved_at"]),
                solved_at
            )

            conn.execute("""
                UPDATE platform_problems
                SET problem_name = ?,
                    problem_url = COALESCE(?, problem_url),
                    difficulty = COALESCE(?, difficulty),
                    topic = COALESCE(?, topic),
                    solved_at = ?
                WHERE id = ?
            """, (
                problem_name,
                problem_url,
                difficulty,
                topic,
                earliest_solved,
                existing["id"]
            ))

            return {
                "success": True,
                "recorded": False,
                "platform": platform,
                "problem": problem_name,
                "problem_key": problem_key,
                "message": "Problem already exists"
            }

        cursor = conn.execute("""
            INSERT OR IGNORE INTO platform_problems (
                platform,
                problem_key,
                problem_name,
                problem_url,
                difficulty,
                topic,
                solved_at,
                source,
                created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            platform,
            problem_key,
            problem_name,
            problem_url,
            difficulty,
            topic,
            solved_at,
            source,
            created_at
        ))

        inserted = cursor.rowcount == 1

        return {
            "success": True,
            "recorded": inserted,
            "platform": platform,
            "problem": problem_name,
            "problem_key": problem_key,
            "message": (
                "New verified problem recorded"
                if inserted
                else "Problem already exists"
            )
        }


# =========================================
# SAVE PLATFORM SNAPSHOT
# =========================================

def save_platform_snapshot(
    platform,
    total_solved=None,
    rating=None,
    extra_data=None
):

    platform = normalize_platform(platform)
    snapshot_date = get_local_date().isoformat()

    created_at = datetime.now(timezone.utc).isoformat()

    with get_connection() as conn:

        conn.execute("""
            INSERT INTO platform_snapshots (
                platform,
                snapshot_date,
                total_solved,
                rating,
                extra_data,
                created_at
            )
            VALUES (?, ?, ?, ?, ?, ?)

            ON CONFLICT(platform, snapshot_date)
            DO UPDATE SET
                total_solved = excluded.total_solved,
                rating = excluded.rating,
                extra_data = excluded.extra_data,
                created_at = excluded.created_at
        """, (
            platform,
            snapshot_date,
            total_solved,
            rating,
            json.dumps(extra_data or {}),
            created_at
        ))

    return {
        "success": True,
        "platform": platform,
        "snapshot_date": snapshot_date
    }


# =========================================
# FILTER UNIFIED RECORDS
# =========================================

def filter_activity_records(
    start_date=None,
    end_date=None,
    platform=None
):

    records = get_unified_activity_records()

    if start_date:
        start_date = normalize_solved_date(start_date)

    if end_date:
        end_date = normalize_solved_date(end_date)

    normalized_platform = (
        normalize_platform(platform)
        if platform
        else None
    )

    filtered = []

    for record in records:

        activity_date = record["solved_at"]

        if start_date and activity_date < start_date:
            continue

        if end_date and activity_date > end_date:
            continue

        if (
            normalized_platform
            and record["platform"] != normalized_platform
        ):
            continue

        filtered.append(record)

    return filtered


# =========================================
# GET DAILY ACTIVITY
# =========================================

def get_daily_activity(
    start_date=None,
    end_date=None,
    platform=None
):

    records = filter_activity_records(
        start_date,
        end_date,
        platform
    )

    activity = {}

    for record in records:

        activity_date = record["solved_at"]

        activity[activity_date] = (
            activity.get(activity_date, 0) + 1
        )

    return [
        {
            "date": activity_date,
            "problems_solved": count
        }
        for activity_date, count in sorted(activity.items())
    ]


# =========================================
# PLATFORM-WISE DAILY ACTIVITY
# =========================================

def get_platform_daily_activity(
    start_date=None,
    end_date=None
):

    records = filter_activity_records(
        start_date,
        end_date
    )

    result = {}

    for record in records:

        platform = record["platform"]
        activity_date = record["solved_at"]

        result.setdefault(platform, {})

        result[platform][activity_date] = (
            result[platform].get(activity_date, 0) + 1
        )

    return {
        platform: [
            {
                "date": activity_date,
                "problems_solved": count
            }
            for activity_date, count in sorted(days.items())
        ]
        for platform, days in result.items()
    }


# =========================================
# TOPIC ACTIVITY
# =========================================

def get_topic_activity(start_date=None, end_date=None):

    records = filter_activity_records(
        start_date,
        end_date
    )

    topics = {}

    for record in records:

        topic = str(record["topic"] or "").strip()

        if not topic:
            topic = "Unclassified"

        topics[topic] = topics.get(topic, 0) + 1

    return [
        {
            "topic": topic,
            "problems_solved": count
        }
        for topic, count in sorted(
            topics.items(),
            key=lambda item: (-item[1], item[0].lower())
        )
    ]


# =========================================
# PLATFORM PROBLEM SUMMARY
# =========================================

def get_platform_problem_summary():

    records = get_unified_activity_records()

    summary = {}

    for record in records:

        platform = record["platform"]

        summary[platform] = (
            summary.get(platform, 0) + 1
        )

    return summary


# =========================================
# WEEKLY ANALYTICS HELPERS
# =========================================

def get_week_range(reference_date=None):

    if reference_date is None:
        reference_date = get_local_date()

    elif isinstance(reference_date, datetime):
        reference_date = reference_date.date()

    elif isinstance(reference_date, str):
        reference_date = date.fromisoformat(
            reference_date[:10]
        )

    current_start = (
        reference_date
        - timedelta(days=reference_date.weekday())
    )

    current_end = current_start + timedelta(days=6)

    previous_start = current_start - timedelta(days=7)
    previous_end = current_start - timedelta(days=1)

    return {
        "current_week": {
            "start": current_start.isoformat(),
            "end": current_end.isoformat()
        },
        "previous_week": {
            "start": previous_start.isoformat(),
            "end": previous_end.isoformat()
        }
    }


def get_week_stats(start_date, end_date):

    records = filter_activity_records(
        start_date,
        end_date
    )

    total = len(records)

    platform_breakdown = {}
    topic_breakdown = {}
    daily_lookup = {}

    for record in records:

        platform = record["platform"]
        topic = str(record["topic"] or "").strip()

        if not topic:
            topic = "Unclassified"

        activity_date = record["solved_at"]

        platform_breakdown[platform] = (
            platform_breakdown.get(platform, 0) + 1
        )

        topic_breakdown[topic] = (
            topic_breakdown.get(topic, 0) + 1
        )

        daily_lookup[activity_date] = (
            daily_lookup.get(activity_date, 0) + 1
        )

    start = date.fromisoformat(start_date)

    daily = []

    for i in range(7):

        current_day = start + timedelta(days=i)
        day_string = current_day.isoformat()

        daily.append({
            "date": day_string,
            "day": current_day.strftime("%a"),
            "problems_solved": daily_lookup.get(day_string, 0)
        })

    return {
        "start_date": start_date,
        "end_date": end_date,
        "total_solved": total,
        "daily_activity": daily,
        "platform_breakdown": platform_breakdown,
        "topic_breakdown": [
            {
                "topic": topic,
                "problems_solved": count
            }
            for topic, count in sorted(
                topic_breakdown.items(),
                key=lambda item: (-item[1], item[0].lower())
            )
        ]
    }


# =========================================
# WEEKLY PROGRESS
# =========================================

def get_weekly_activity(reference_date=None):

    ranges = get_week_range(reference_date)

    current = get_week_stats(
        ranges["current_week"]["start"],
        ranges["current_week"]["end"]
    )

    previous = get_week_stats(
        ranges["previous_week"]["start"],
        ranges["previous_week"]["end"]
    )

    current_total = current["total_solved"]
    previous_total = previous["total_solved"]

    if previous_total > 0:

        change_percent = round(
            (
                (current_total - previous_total)
                / previous_total
            ) * 100,
            2
        )

    elif current_total > 0:
        change_percent = None

    else:
        change_percent = 0

    return {
        "status": "success",
        "current_week": current,
        "previous_week": previous,
        "comparison": {
            "current_total": current_total,
            "previous_total": previous_total,
            "difference": current_total - previous_total,
            "change_percent": change_percent,
            "comparison_available": previous_total > 0
        }
    }


# =========================================
# COMPLETE ACTIVITY OVERVIEW
# =========================================

def get_activity_overview(days=365):

    try:
        days = max(1, min(int(days), 730))
    except (ValueError, TypeError):
        days = 365

    today = get_local_date()
    start_date = today - timedelta(days=days - 1)

    start_string = start_date.isoformat()
    end_string = today.isoformat()

    daily_activity = get_daily_activity(
        start_date=start_string,
        end_date=end_string
    )

    platform_activity = get_platform_daily_activity(
        start_date=start_string,
        end_date=end_string
    )

    return {
        "status": "success",
        "start_date": start_string,
        "end_date": end_string,
        "total_solved": sum(
            item["problems_solved"]
            for item in daily_activity
        ),
        "daily_activity": daily_activity,
        "platform_activity": platform_activity,
        "platform_summary": get_platform_problem_summary()
    }


# =========================================
# INITIALIZE DATABASE
# =========================================

initialize_activity_database()
