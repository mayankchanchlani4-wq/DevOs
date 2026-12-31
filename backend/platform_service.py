
import requests
import time
import json
import sqlite3

from datetime import datetime, timezone
from threading import Lock

from activity_engine import (
    get_platform_problem_summary,
    record_verified_problem
)

from dsa_tracker import add_external_problem


# =========================================
# CONFIGURATION
# =========================================

LEETCODE_USERNAME = "MayankChanchlani"
CODECHEF_USERNAME = "goofy_gleam_89"
CODEFORCES_USERNAME = "mayank156"

CACHE_TTL = 300
REQUEST_TIMEOUT = 20

# Codeforces historical pagination
CF_PAGE_SIZE = 1000
CF_MAX_PAGES = 50

# LeetCode public recent submission endpoint
LEETCODE_RECENT_LIMIT = 20

cache = {}
cache_lock = Lock()

session = requests.Session()
session.headers.update({
    "User-Agent": "DevOS Developer Analytics/1.0",
    "Accept": "application/json"
})

# Codeforces rate limiter
cf_request_lock = Lock()
last_cf_request_time = 0


# =========================================
# CACHE ENGINE
# =========================================

def get_cached(key):

    with cache_lock:

        item = cache.get(key)

        if item and time.time() - item["time"] < CACHE_TTL:
            return item["data"]

    return None


def set_cached(key, data):

    with cache_lock:

        cache[key] = {
            "time": time.time(),
            "data": data
        }


def fetched_at():

    return datetime.now(timezone.utc).isoformat()


def api_error(platform, error):

    return {
        "status": "error",
        "platform": platform,
        "message": str(error),
        "fetched_at": fetched_at()
    }


def safe_number(value):

    if value is None or isinstance(value, bool):
        return None

    try:
        return int(float(value))

    except (TypeError, ValueError):
        return None


# =========================================
# LEETCODE HELPERS
# =========================================

def leetcode_graphql(query, variables):

    response = session.post(
        "https://leetcode.com/graphql",
        json={
            "query": query,
            "variables": variables
        },
        headers={
            "Referer": "https://leetcode.com/"
        },
        timeout=REQUEST_TIMEOUT
    )

    response.raise_for_status()

    result = response.json()

    if result.get("errors"):

        raise ValueError(
            f"LeetCode GraphQL error: {result['errors']}"
        )

    return result.get("data") or {}


def get_leetcode_recent(username):

    """
    Fetch recent accepted LeetCode submissions.

    Returns:
        submissions, available

    Important:
        This endpoint does not provide lifetime history.
        API failures and empty responses are logged separately.
    """

    errors = []

    # =====================================
    # QUERY 1: RECENT ACCEPTED SUBMISSIONS
    # =====================================

    accepted_query = """
    query recentAccepted(
        $username: String!,
        $limit: Int!
    ) {
        recentAcSubmissionList(
            username: $username,
            limit: $limit
        ) {
            title
            titleSlug
            timestamp
        }
    }
    """

    try:

        data = leetcode_graphql(
            accepted_query,
            {
                "username": username,
                "limit": LEETCODE_RECENT_LIMIT
            }
        )

        submissions = data.get("recentAcSubmissionList") or []

        if submissions:
            return submissions, True

        errors.append(
            "Accepted query returned an empty result."
        )

    except Exception as error:

        errors.append(
            f"Accepted query failed: {error}"
        )

    # =====================================
    # QUERY 2: GENERAL RECENT SUBMISSIONS
    # =====================================

    fallback_query = """
    query recentSubmissions(
        $username: String!,
        $limit: Int!
    ) {
        recentSubmissionList(
            username: $username,
            limit: $limit
        ) {
            title
            titleSlug
            timestamp
            statusDisplay
        }
    }
    """

    try:

        data = leetcode_graphql(
            fallback_query,
            {
                "username": username,
                "limit": LEETCODE_RECENT_LIMIT
            }
        )

        submissions = data.get("recentSubmissionList") or []

        accepted = [
            item for item in submissions
            if item.get("statusDisplay") == "Accepted"
        ]

        if accepted:
            return accepted, True

        errors.append(
            "Fallback query returned no accepted submissions."
        )

    except Exception as error:

        errors.append(
            f"Fallback query failed: {error}"
        )

    # =====================================
    # DIAGNOSTICS
    # =====================================
    print("[DEBUG] get_leetcode_recent() was called")
    print("\n[LeetCode] Recent submission diagnostics:")

    for error in errors:
        print(" -", error)

    return [], False


def normalize_leetcode_submissions(submissions):

    """
    Deduplicate accepted submissions by titleSlug.

    Retain the earliest accepted timestamp available
    in the fetched window.
    """

    unique_problems = {}

    for item in submissions:

        slug = str(
            item.get("titleSlug") or ""
        ).strip().lower()

        if not slug:
            continue

        timestamp = safe_number(item.get("timestamp"))

        if timestamp is None:
            continue

        try:

            solved_at = datetime.fromtimestamp(
                timestamp,
                timezone.utc
            ).isoformat()

        except (ValueError, OSError, OverflowError):
            continue

        problem = {
            "external_id": slug,
            "name": item.get("title") or slug,
            "url": f"https://leetcode.com/problems/{slug}/",
            "solved_at": solved_at,
            "platform": "LeetCode"
        }

        existing = unique_problems.get(slug)

        if (
            existing is None
            or solved_at < existing["solved_at"]
        ):
            unique_problems[slug] = problem

    return unique_problems


# =========================================
# LEETCODE PROFILE
# =========================================

def get_leetcode_data(username=LEETCODE_USERNAME):

    cache_key = f"leetcode:{username}"

    cached = get_cached(cache_key)

    if cached is not None:
        return cached

    query = """
    query userProfile($username: String!) {
        matchedUser(username: $username) {
            username

            profile {
                ranking
            }

            submitStats {
                acSubmissionNum {
                    difficulty
                    count
                    submissions
                }
            }
        }

        userContestRanking(username: $username) {
            attendedContestsCount
            rating
            globalRanking
            topPercentage
        }
    }
    """

    try:

        data = leetcode_graphql(
            query,
            {"username": username}
        )

        user = data.get("matchedUser")

        if not user:
            raise ValueError("LeetCode profile not found")

        stats = (
            user.get("submitStats", {}).get("acSubmissionNum", [])
            or []
        )

        difficulty = {
            item.get("difficulty"): safe_number(item.get("count"))
            for item in stats
        }

        contest = data.get("userContestRanking")

        recent_submissions, recent_available = (
            get_leetcode_recent(username)
        )

        recent = []

        for problem in recent_submissions:

            slug = problem.get("titleSlug")

            if not slug:
                continue

            timestamp = safe_number(problem.get("timestamp"))

            solved_at = None

            if timestamp is not None:

                try:

                    solved_at = datetime.fromtimestamp(
                        timestamp,
                        timezone.utc
                    ).isoformat()

                except (ValueError, OSError, OverflowError):
                    solved_at = None

            recent.append({
                "name": problem.get("title"),
                "slug": slug,
                "url": f"https://leetcode.com/problems/{slug}/",
                "solved_at": solved_at,
                "platform": "LeetCode"
            })

        profile = {
            "status": "success",
            "platform": "LeetCode",
            "username": user.get("username", username),

            "profile_url": (
                f"https://leetcode.com/u/{username}/"
            ),

            "ranking": (
                user.get("profile", {}).get("ranking")
            ),

            "total_solved": difficulty.get("All"),
            "easy_solved": difficulty.get("Easy"),
            "medium_solved": difficulty.get("Medium"),
            "hard_solved": difficulty.get("Hard"),

            "contest_rating": (
                contest.get("rating") if contest else None
            ),

            "contests_attended": (
                contest.get("attendedContestsCount")
                if contest else None
            ),

            "recent_problems": recent,
            "recent_submissions_checked": len(recent_submissions),
            "recent_submissions_available": recent_available,

            "data_source": "Public LeetCode GraphQL",
            "fetched_at": fetched_at()
        }

        set_cached(cache_key, profile)

        return profile

    except Exception as error:

        return api_error("LeetCode", error)


# =========================================
# LEETCODE DSA + ACTIVITY SYNC
# =========================================

def sync_leetcode_activity(username=LEETCODE_USERNAME):

    """
    Import recent accepted LeetCode problems into:

    1. DSA Tracker
    2. Coding Activity database

    Uses titleSlug as the unique external problem ID.
    Only genuine accepted submission timestamps are imported.
    """

    try:

        submissions, available = get_leetcode_recent(username)

        if not available:

            raise ValueError(
                "LeetCode submission history is unavailable "
                "through the current public API. "
                "Check backend diagnostics for the actual API errors."
            )

        solved = normalize_leetcode_submissions(submissions)

        dsa_imported = 0
        activity_imported = 0
        skipped = 0

        detected_problems = []

        for problem in solved.values():

            if not problem.get("solved_at"):
                continue

            # 1. DSA TRACKER

            dsa_result = add_external_problem(
                platform="leetcode",
                external_id=problem["external_id"],
                problem_name=problem["name"],
                difficulty=None,
                topic_tags=None,
                problem_url=problem["url"],
                solved_at=problem["solved_at"]
            )

            if dsa_result.get("inserted"):

                dsa_imported += 1

                detected_problems.append({
                    "name": problem["name"],
                    "external_id": problem["external_id"],
                    "platform": "LeetCode",
                    "topic": dsa_result.get("topic"),
                    "solved_at": problem["solved_at"]
                })

            # 2. CODING ACTIVITY

            activity_result = record_verified_problem(
                platform="leetcode",
                problem_key=problem["external_id"],
                problem_name=problem["name"],
                solved_at=problem["solved_at"],
                problem_url=problem["url"],
                difficulty=None,
                topic=None,
                source="leetcode_api"
            )

            if activity_result.get("recorded"):
                activity_imported += 1

            if (
                not dsa_result.get("inserted")
                and not activity_result.get("recorded")
            ):
                skipped += 1

        with cache_lock:
            cache.pop(f"leetcode:{username}", None)

        return {
            "status": "success",
            "platform": "LeetCode",
            "username": username,

            "submissions_checked": len(submissions),
            "unique_accepted_problems": len(solved),

            "dsa_imported": dsa_imported,
            "activity_imported": activity_imported,
            "skipped": skipped,

            "history_scope": "Recent accepted submissions only",
            "new_problems": detected_problems,

            "activity_summary": get_platform_problem_summary(),
            "synced_at": fetched_at()
        }

    except (
        requests.RequestException,
        ValueError,
        KeyError,
        IndexError,
        sqlite3.Error
    ) as error:

        return {
            "status": "error",
            "platform": "LeetCode",
            "username": username,
            "message": str(error),
            "synced_at": fetched_at()
        }


# =========================================
# LEETCODE CALENDAR
# =========================================

def get_leetcode_calendar(username=LEETCODE_USERNAME, year=None):

    if year is None:
        year = datetime.now(timezone.utc).year

    cache_key = f"leetcode_calendar:{username}:{year}"

    cached = get_cached(cache_key)

    if cached is not None:
        return cached

    query = """
    query userProfileCalendar(
        $username: String!,
        $year: Int
    ) {
        matchedUser(username: $username) {
            userCalendar(year: $year) {
                activeYears
                streak
                totalActiveDays
                submissionCalendar
            }
        }
    }
    """

    try:

        data = leetcode_graphql(
            query,
            {
                "username": username,
                "year": year
            }
        )

        user = data.get("matchedUser")

        if not user:
            raise ValueError("LeetCode profile not found")

        calendar = user.get("userCalendar")

        if not calendar:
            raise ValueError("LeetCode calendar unavailable")

        raw_calendar = calendar.get("submissionCalendar") or "{}"

        if isinstance(raw_calendar, str):
            daily_activity = json.loads(raw_calendar)
        else:
            daily_activity = raw_calendar

        activity = []

        for timestamp, count in daily_activity.items():

            activity.append({
                "date": datetime.fromtimestamp(
                    int(timestamp),
                    timezone.utc
                ).strftime("%Y-%m-%d"),
                "count": int(count)
            })

        activity.sort(key=lambda item: item["date"])

        profile = {
            "status": "success",
            "platform": "LeetCode",
            "username": username,
            "year": year,

            "streak": calendar.get("streak", 0),
            "total_active_days": calendar.get("totalActiveDays", 0),
            "active_years": calendar.get("activeYears", []),

            "daily_activity": activity,

            "data_source": "Public LeetCode GraphQL",
            "fetched_at": fetched_at()
        }

        set_cached(cache_key, profile)

        return profile

    except Exception as error:

        return api_error("LeetCode Calendar", error)


# =========================================
# CODECHEF PROFILE
# =========================================

def get_codechef_data(username=CODECHEF_USERNAME):

    cache_key = f"codechef:{username}"

    cached = get_cached(cache_key)

    if cached is not None:
        return cached

    try:

        response = session.get(
            f"https://codechef-stats.tashif.codes/profile/{username}",
            timeout=REQUEST_TIMEOUT
        )

        response.raise_for_status()

        data = response.json()

        if not isinstance(data, dict):
            raise ValueError("Invalid CodeChef response")

        if data.get("success") is False:
            raise ValueError("CodeChef profile unavailable")

        if data.get("status") not in (None, 200, "200", "success"):
            raise ValueError(
                "CodeChef profile service returned an error"
            )

        profile_data = (
            data.get("profile")
            or data.get("data")
            or {}
        )

        if not isinstance(profile_data, dict) or not profile_data:
            raise ValueError("CodeChef profile data missing")

        solved_count = None

        for field in (
            "totalSolved",
            "total_solved",
            "totalProblemsSolved",
            "fullySolved"
        ):

            candidate = safe_number(profile_data.get(field))

            if candidate is not None:
                solved_count = candidate
                break

        profile = {
            "status": "success",
            "platform": "CodeChef",
            "username": data.get("handle", username),

            "name": profile_data.get("name"),

            "profile_url": (
                f"https://www.codechef.com/users/{username}"
            ),

            "rating": safe_number(
                profile_data.get("currentRating")
                or profile_data.get("rating")
            ),

            "highest_rating": safe_number(
                profile_data.get("highestRating")
            ),

            "stars": profile_data.get("stars"),

            "global_rank": safe_number(
                profile_data.get("globalRank")
            ),

            "country_rank": safe_number(
                profile_data.get("countryRank")
            ),

            "total_solved": solved_count,

            "country": profile_data.get("countryName"),
            "avatar": profile_data.get("profile"),

            "data_source": "Unofficial public profile service",
            "fetched_at": fetched_at()
        }

        set_cached(cache_key, profile)

        return profile

    except Exception as error:

        return api_error("CodeChef", error)


# =========================================
# CODEFORCES API
# =========================================

def codeforces_request(endpoint, params):

    global last_cf_request_time

    with cf_request_lock:

        elapsed = time.monotonic() - last_cf_request_time
        wait_time = 2.1 - elapsed

        if wait_time > 0:
            time.sleep(wait_time)

        response = session.get(
            f"https://codeforces.com/api/{endpoint}",
            params=params,
            timeout=REQUEST_TIMEOUT
        )

        last_cf_request_time = time.monotonic()

    response.raise_for_status()

    data = response.json()

    if data.get("status") != "OK":

        raise ValueError(
            data.get("comment", "Codeforces API failed")
        )

    return data["result"]


def fetch_codeforces_submissions(
    username,
    max_pages=CF_MAX_PAGES
):

    """
    Fetch Codeforces submission history using pagination.

    Maximum scan:
        50 pages x 1000 submissions = 50,000 submissions.

    history_complete is True only when the API indicates
    that there are no more pages to fetch.
    """

    all_submissions = []
    complete = False

    for page in range(max_pages):

        offset = page * CF_PAGE_SIZE + 1

        submissions = codeforces_request(
            "user.status",
            {
                "handle": username,
                "from": offset,
                "count": CF_PAGE_SIZE
            }
        )

        if not submissions:

            complete = True
            break

        all_submissions.extend(submissions)

        print(
            f"[Codeforces] Page {page + 1}: "
            f"{len(submissions)} submissions fetched"
        )

        if len(submissions) < CF_PAGE_SIZE:

            complete = True
            break

    return all_submissions, complete


def extract_codeforces_solved(submissions):

    """
    Extract unique accepted Codeforces problems.

    Unique ID:
        contestId-index

    If a problem has multiple accepted submissions,
    preserve the earliest accepted timestamp found.
    """

    solved = {}

    for submission in submissions:

        if submission.get("verdict") != "OK":
            continue

        problem = submission.get("problem") or {}

        contest_id = problem.get("contestId")
        index = problem.get("index")

        if contest_id is None or not index:
            continue

        problem_id = f"{contest_id}-{index}"

        timestamp = safe_number(
            submission.get("creationTimeSeconds")
        )

        if timestamp is None:
            continue

        try:

            solved_at = datetime.fromtimestamp(
                timestamp,
                timezone.utc
            ).isoformat()

        except (ValueError, OSError, OverflowError):
            continue

        existing = solved.get(problem_id)

        if (
            existing is not None
            and solved_at >= existing["solved_at"]
        ):
            continue

        solved[problem_id] = {
            "external_id": problem_id,
            "name": problem.get("name", "Unknown Problem"),
            "tags": problem.get("tags", []),
            "difficulty": problem.get("rating"),

            "url": (
                f"https://codeforces.com/problemset/problem/"
                f"{contest_id}/{index}"
            ),

            "solved_at": solved_at,
            "platform": "Codeforces"
        }

    return solved


# =========================================
# CODEFORCES PROFILE
# =========================================

def get_codeforces_data(username=CODEFORCES_USERNAME):

    cache_key = f"codeforces:{username}"

    cached = get_cached(cache_key)

    if cached is not None:
        return cached

    try:

        user_result = codeforces_request(
            "user.info",
            {"handles": username}
        )

        if not user_result:
            raise ValueError("Codeforces user not found")

        user_data = user_result[0]

        ratings = codeforces_request(
            "user.rating",
            {"handle": username}
        )

        submissions, history_complete = (
            fetch_codeforces_submissions(username)
        )

        solved = extract_codeforces_solved(submissions)

        recent = sorted(
            solved.values(),
            key=lambda item: item.get("solved_at") or "",
            reverse=True
        )[:20]

        latest_rating = (
            ratings[-1].get("newRating")
            if ratings
            else user_data.get("rating")
        )

        profile = {
            "status": "success",
            "platform": "Codeforces",
            "username": user_data.get("handle", username),

            "profile_url": (
                f"https://codeforces.com/profile/{username}"
            ),

            "rating": latest_rating,
            "max_rating": user_data.get("maxRating"),

            "rank": user_data.get("rank", "Unrated"),
            "max_rank": user_data.get("maxRank", "Unrated"),

            "contests_participated": len(ratings),

            "submissions_checked": len(submissions),

            "total_solved": (
                len(solved) if history_complete else None
            ),

            "unique_solved_in_window": len(solved),

            "lifetime_scan_complete": history_complete,

            "recent_problems": recent,

            "rating_history": [
                {
                    "contest_name": item.get("contestName"),
                    "rating": item.get("newRating"),
                    "date": datetime.fromtimestamp(
                        item["ratingUpdateTimeSeconds"],
                        timezone.utc
                    ).isoformat()
                }
                for item in ratings
                if item.get("ratingUpdateTimeSeconds") is not None
            ],

            "data_source": "Official Codeforces API",
            "fetched_at": fetched_at()
        }

        set_cached(cache_key, profile)

        return profile

    except Exception as error:

        return api_error("Codeforces", error)


# =========================================
# AUTOMATIC CODEFORCES DSA + ACTIVITY SYNC
# =========================================

def sync_codeforces_activity(username=CODEFORCES_USERNAME):

    """
    Historical Codeforces synchronization.

    Fetches paginated submissions and imports unique
    accepted problems into DSA Tracker and Activity DB.

    Note:
        A 50-page scan is limited to 50,000 submissions.
        history_complete=False means more history may exist.
    """

    try:

        print("[Codeforces] Starting historical sync...")

        submissions, history_complete = (
            fetch_codeforces_submissions(username)
        )

        solved = extract_codeforces_solved(submissions)

        dsa_imported = 0
        activity_imported = 0
        skipped = 0

        detected_problems = []

        for problem in solved.values():

            if not problem.get("solved_at"):
                continue

            # 1. DSA TRACKER

            dsa_result = add_external_problem(
                platform="codeforces",
                external_id=problem["external_id"],
                problem_name=problem["name"],
                difficulty=problem["difficulty"],
                topic_tags=problem["tags"],
                problem_url=problem["url"],
                solved_at=problem["solved_at"]
            )

            if dsa_result.get("inserted"):

                dsa_imported += 1

                detected_problems.append({
                    "name": problem["name"],
                    "external_id": problem["external_id"],
                    "platform": "Codeforces",
                    "topic": dsa_result.get("topic"),
                    "solved_at": problem["solved_at"]
                })

            # 2. CODING ACTIVITY

            activity_result = record_verified_problem(
                platform="codeforces",
                problem_key=problem["external_id"],
                problem_name=problem["name"],
                solved_at=problem["solved_at"],
                problem_url=problem["url"],
                difficulty=problem["difficulty"],
                topic=", ".join(problem["tags"]),
                source="codeforces_api"
            )

            if activity_result.get("recorded"):
                activity_imported += 1

            if (
                not dsa_result.get("inserted")
                and not activity_result.get("recorded")
            ):
                skipped += 1

        with cache_lock:
            cache.pop(f"codeforces:{username}", None)

        result = {
            "status": "success",
            "platform": "Codeforces",
            "username": username,

            "submissions_checked": len(submissions),
            "unique_accepted_problems": len(solved),

            "history_complete": history_complete,

            "dsa_imported": dsa_imported,
            "activity_imported": activity_imported,
            "skipped": skipped,

            "new_problems": detected_problems,

            "activity_summary": get_platform_problem_summary(),
            "synced_at": fetched_at()
        }

        print("[Codeforces] Historical sync completed.")
        print(result)

        return result

    except (
        requests.RequestException,
        ValueError,
        KeyError,
        IndexError,
        sqlite3.Error
    ) as error:

        return {
            "status": "error",
            "platform": "Codeforces",
            "username": username,
            "message": str(error),
            "synced_at": fetched_at()
        }


# =========================================
# UNIFIED PLATFORM DATA
# =========================================

def get_all_platform_data():

    leetcode = get_leetcode_data()
    codechef = get_codechef_data()
    codeforces = get_codeforces_data()

    profiles = {
        "leetcode": leetcode,
        "codechef": codechef,
        "codeforces": codeforces
    }

    successful = sum(
        1
        for profile in profiles.values()
        if profile.get("status") == "success"
    )

    return {
        "status": "success" if successful else "error",

        "platforms": profiles,

        "platforms_available": successful,
        "platforms_total": len(profiles),

        "fetched_at": fetched_at()
    }
