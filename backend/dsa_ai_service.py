
import json
import os
import re
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import types

from dsa_tracker import (
    DSA_TOPICS,
    get_connection,
    normalize_difficulty,
    refresh_daily_activity
)


# =========================================================
# CONFIGURATION
# =========================================================

BACKEND_DIR = Path(__file__).resolve().parent

load_dotenv(BACKEND_DIR / ".env")

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
GEMINI_MODEL = os.getenv(
    "GEMINI_MODEL",
    "gemini-3.8-flash"
)

BATCH_SIZE = 10
DEFAULT_LIMIT = 100
MAX_LIMIT = 500

CONFIDENCE_THRESHOLD = 0.75
DIFFICULTY_CONFIDENCE_THRESHOLD = 0.85

ALLOWED_TOPICS = [
    topic for topic in DSA_TOPICS
    if topic != "Unclassified"
]

ALLOWED_DIFFICULTIES = [
    "Easy",
    "Medium",
    "Hard"
]


# =========================================================
# GEMINI CLIENT
# =========================================================

def get_gemini_client():

    if not GEMINI_API_KEY:
        raise RuntimeError(
            "GEMINI_API_KEY is missing in backend/.env"
        )

    return genai.Client(api_key=GEMINI_API_KEY)


# =========================================================
# REQUEST DETECTION
# =========================================================

def is_dsa_classification_request(message):

    text = str(message or "").lower().strip()

    keywords = [
        "classify my unclassified",
        "classify unclassified problems",
        "classify my dsa problems",
        "classify dsa problems",
        "classify my problems",
        "classify unclassified dsa",
        "run dsa classification",
        "categorize my dsa",
        "categorise my dsa",
        "organize my dsa problems",
        "organise my dsa problems"
    ]

    return any(
        keyword in text
        for keyword in keywords
    )


# =========================================================
# DATABASE: FETCH UNCLASSIFIED PROBLEMS
# =========================================================

def get_unclassified_problems(
    limit=DEFAULT_LIMIT,
    platform=None,
    force_review=False
):

    limit = max(
        1,
        min(int(limit), MAX_LIMIT)
    )

    query = """
        SELECT
            id,
            problem_name,
            platform,
            difficulty,
            topic,
            problem_url,
            solved_at,
            external_id,
            notes
        FROM dsa_problems
        WHERE topic = 'Unclassified'
    """

    params = []

    if platform:

        query += """
            AND LOWER(platform) = LOWER(?)
        """

        params.append(platform)

    if not force_review:

        query += """
            AND (
                notes IS NULL
                OR notes NOT LIKE '%[JARVIS REVIEW]%'
            )
        """

    query += """
        ORDER BY solved_at DESC, id DESC
        LIMIT ?
    """

    params.append(limit)

    with get_connection() as connection:

        rows = connection.execute(
            query,
            params
        ).fetchall()

    return [
        dict(row)
        for row in rows
    ]


# =========================================================
# PROMPT BUILDER
# =========================================================

def build_classification_prompt(problems):

    allowed_topics = json.dumps(
        ALLOWED_TOPICS,
        ensure_ascii=False
    )

    problem_data = []

    for problem in problems:

        problem_data.append({

            "id": problem["id"],

            "external_id": problem["external_id"],

            "problem_name": problem["problem_name"],

            "platform": problem["platform"],

            "difficulty": problem["difficulty"],

            "problem_url": problem["problem_url"]

        })

    return f"""
You are the DSA classification intelligence engine
inside DevOS.

Your task is to classify programming problems.

AVAILABLE PRIMARY TOPICS:
{allowed_topics}

AVAILABLE DIFFICULTIES:
{ALLOWED_DIFFICULTIES}

PROBLEMS:
{json.dumps(problem_data, indent=2)}

CLASSIFICATION RULES:

1. Select exactly one primary topic from AVAILABLE PRIMARY TOPICS.

2. Secondary topics must also come from AVAILABLE PRIMARY TOPICS.

3. Do not invent topics.

4. Understand the underlying algorithm or data structure,
   not just keywords in the problem title.

5. Use the problem title and URL as clues.
   Do not pretend you have inspected the problem statement
   or solution if it was not provided.

6. Difficulty must be Easy, Medium, Hard or null.

7. Existing difficulty is authoritative.
   Do not change it.

8. Give a confidence score between 0 and 1.

9. If information is insufficient, use a low confidence score.

10. Keep the rationale short and factual.

Return ONLY valid JSON.

Required structure:

{{
    "results": [
        {{
            "id": 123,
            "primary_topic": "Arrays",
            "secondary_topics": ["Hashing"],
            "confidence": 0.91,
            "difficulty": "Easy",
            "difficulty_confidence": 0.90,
            "rationale": "Uses array traversal and a hash table."
        }}
    ]
}}

Every input problem must have one result.
Do not change problem IDs.
"""


# =========================================================
# JSON RESPONSE PARSER
# =========================================================

def parse_gemini_json(response_text):

    if not response_text:
        raise ValueError("Gemini returned an empty response.")

    cleaned = response_text.strip()

    cleaned = re.sub(
        r"^```(?:json)?\s*",
        "",
        cleaned,
        flags=re.IGNORECASE
    )

    cleaned = re.sub(
        r"\s*```$",
        "",
        cleaned
    )

    try:

        return json.loads(cleaned)

    except json.JSONDecodeError:

        start = cleaned.find("{")
        end = cleaned.rfind("}")

        if start == -1 or end == -1:
            raise ValueError(
                "Gemini did not return valid JSON."
            )

        return json.loads(
            cleaned[start:end + 1]
        )


# =========================================================
# GEMINI CLASSIFICATION
# =========================================================

def classify_problem_batch(problems):

    client = get_gemini_client()

    prompt = build_classification_prompt(
        problems
    )

    response = client.models.generate_content(

        model=GEMINI_MODEL,

        contents=prompt,

        config=types.GenerateContentConfig(

            temperature=0.1,

            max_output_tokens=3500,

            response_mime_type="application/json"

        )

    )

    parsed = parse_gemini_json(
        response.text
    )

    if not isinstance(parsed, dict):

        raise ValueError(
            "Unexpected Gemini response format."
        )

    results = parsed.get("results")

    if not isinstance(results, list):

        raise ValueError(
            "Gemini response does not contain results."
        )

    return results


# =========================================================
# VALIDATE CLASSIFICATION
# =========================================================

def validate_classification(item):

    if not isinstance(item, dict):
        return None

    try:

        problem_id = int(item.get("id"))

    except (TypeError, ValueError):

        return None

    topic = item.get("primary_topic")

    if topic not in ALLOWED_TOPICS:
        return None

    try:

        confidence = float(
            item.get("confidence", 0)
        )

    except (TypeError, ValueError):

        confidence = 0

    confidence = max(
        0,
        min(confidence, 1)
    )

    secondary_topics = item.get(
        "secondary_topics",
        []
    )

    if not isinstance(secondary_topics, list):
        secondary_topics = []

    secondary_topics = list(dict.fromkeys(
        topic_name
        for topic_name in secondary_topics
        if topic_name in ALLOWED_TOPICS
        and topic_name != topic
    ))

    difficulty = item.get("difficulty")

    if difficulty not in ALLOWED_DIFFICULTIES:
        difficulty = None

    try:

        difficulty_confidence = float(
            item.get("difficulty_confidence", 0)
        )

    except (TypeError, ValueError):

        difficulty_confidence = 0

    difficulty_confidence = max(
        0,
        min(difficulty_confidence, 1)
    )

    rationale = str(
        item.get("rationale", "")
    ).strip()[:500]

    return {

        "id": problem_id,

        "primary_topic": topic,

        "secondary_topics": secondary_topics,

        "confidence": confidence,

        "difficulty": difficulty,

        "difficulty_confidence": difficulty_confidence,

        "rationale": rationale

    }


# =========================================================
# NOTES METADATA
# =========================================================

def build_classification_notes(
    old_notes,
    classification,
    review=False
):

    lines = [
        line
        for line in str(old_notes or "").splitlines()
        if not line.startswith("[JARVIS AI]")
        and not line.startswith("[JARVIS REVIEW]")
    ]

    confidence = classification["confidence"]

    secondary = ", ".join(
        classification["secondary_topics"]
    ) or "None"

    rationale = classification["rationale"] or "Not provided"

    if review:

        metadata = (
            f"[JARVIS REVIEW] "
            f"Confidence={confidence:.2f}; "
            f"Suggested topic={classification['primary_topic']}; "
            f"Reason={rationale}"
        )

    else:

        metadata = (
            f"[JARVIS AI] "
            f"Confidence={confidence:.2f}; "
            f"Secondary topics={secondary}; "
            f"Reason={rationale}"
        )

    lines.append(metadata)

    return "\n".join(
        line for line in lines if line.strip()
    )


# =========================================================
# DATABASE: SAVE CLASSIFICATION
# =========================================================

def save_problem_classification(classification):

    problem_id = classification["id"]

    confidence = classification["confidence"]

    topic = classification["primary_topic"]

    review = (
        confidence < CONFIDENCE_THRESHOLD
    )

    with get_connection() as connection:

        problem = connection.execute("""

            SELECT
                id,
                platform,
                external_id,
                difficulty,
                topic,
                solved_at,
                notes

            FROM dsa_problems

            WHERE id = ?

        """, (problem_id,)).fetchone()

        if not problem:

            return {
                "status": "error",
                "reason": "Problem no longer exists."
            }

        if problem["topic"] != "Unclassified":

            return {
                "status": "skipped",
                "reason": "Problem is already classified."
            }

        if not problem["external_id"]:

            return {
                "status": "skipped",
                "reason": "External ID is missing."
            }

        # Never overwrite an existing difficulty.
        final_difficulty = problem["difficulty"]

        if (
            not final_difficulty
            and not review
            and classification["difficulty"]
            and classification["difficulty_confidence"]
                >= DIFFICULTY_CONFIDENCE_THRESHOLD
        ):

            final_difficulty = normalize_difficulty(
                classification["difficulty"]
            )

        notes = build_classification_notes(
            problem["notes"],
            classification,
            review=review
        )

        final_topic = (
            "Unclassified"
            if review
            else topic
        )

        cursor = connection.execute("""

            UPDATE dsa_problems

            SET
                topic = ?,
                difficulty = ?,
                notes = ?

            WHERE
                id = ?
                AND platform = ?
                AND external_id = ?
                AND topic = 'Unclassified'

        """, (

            final_topic,

            final_difficulty,

            notes,

            problem_id,

            problem["platform"],

            problem["external_id"]

        ))

        if cursor.rowcount != 1:

            return {
                "status": "skipped",
                "reason": "Record changed before update."
            }

        refresh_daily_activity(
            connection,
            problem["solved_at"]
        )

    return {

        "status": (
            "review"
            if review
            else "classified"
        ),

        "problem_id": problem_id,

        "problem_name": classification.get(
            "problem_name"
        ),

        "topic": topic,

        "confidence": confidence,

        "secondary_topics": classification[
            "secondary_topics"
        ],

        "difficulty": final_difficulty

    }


# =========================================================
# MAIN CLASSIFICATION ENGINE
# =========================================================

def classify_unclassified_problems(
    limit=DEFAULT_LIMIT,
    platform=None,
    force_review=False
):

    try:

        limit = max(
            1,
            min(int(limit), MAX_LIMIT)
        )

    except (TypeError, ValueError):

        limit = DEFAULT_LIMIT

    problems = get_unclassified_problems(

        limit=limit,

        platform=platform,

        force_review=force_review

    )

    if not problems:

        return {

            "status": "success",

            "message": "No eligible unclassified problems found.",

            "total_processed": 0,

            "classified": 0,

            "needs_review": 0,

            "skipped": 0,

            "errors": [],

            "remaining": 0

        }

    classified = 0
    needs_review = 0
    skipped = 0

    errors = []
    results = []

    print(
        f"[JARVIS DSA] Starting classification. "
        f"Problems: {len(problems)}",
        flush=True
    )

    for start in range(
        0,
        len(problems),
        BATCH_SIZE
    ):

        batch = problems[
            start:start + BATCH_SIZE
        ]

        try:

            ai_results = classify_problem_batch(
                batch
            )

            result_map = {}

            for item in ai_results:

                validated = validate_classification(
                    item
                )

                if validated:

                    result_map[
                        validated["id"]
                    ] = validated

            for problem in batch:

                problem_id = problem["id"]

                classification = result_map.get(
                    problem_id
                )

                if not classification:

                    errors.append({

                        "problem_id": problem_id,

                        "problem_name": problem["problem_name"],

                        "reason": "Missing or invalid AI classification."

                    })

                    continue

                # Add the verified database name to the result.
                classification["problem_name"] = (
                    problem["problem_name"]
                )

                saved = save_problem_classification(
                    classification
                )

                results.append(saved)

                if saved["status"] == "classified":

                    classified += 1

                elif saved["status"] == "review":

                    needs_review += 1

                else:

                    skipped += 1

        except Exception as error:

            print(
                f"[JARVIS DSA] Batch error: {error}",
                flush=True
            )

            errors.append({

                "batch_start": start,

                "reason": str(error)

            })

    remaining = len(
        get_unclassified_problems(
            limit=MAX_LIMIT,
            platform=platform,
            force_review=True
        )
    )

    print(
        "[JARVIS DSA] Classification complete. "
        f"Classified={classified}, "
        f"Review={needs_review}, "
        f"Skipped={skipped}",
        flush=True
    )

    return {

        "status": "success",

        "message": "DSA classification completed.",

        "total_processed": len(problems),

        "classified": classified,

        "needs_review": needs_review,

        "skipped": skipped,

        "errors": errors,

        "remaining": remaining,

        "results": results

    }
