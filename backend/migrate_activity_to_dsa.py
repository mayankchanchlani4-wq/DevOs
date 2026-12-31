
import sqlite3
import sys
from pathlib import Path

from dsa_tracker import (
    DB_PATH,
    classify_topic,
    normalize_difficulty,
    normalize_solved_date,
    refresh_daily_activity,
)


def migrate():
    apply_changes = "--apply" in sys.argv

    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row

    try:
        rows = connection.execute("""
            SELECT
                problem_key,
                problem_name,
                problem_url,
                difficulty,
                topic,
                solved_at
            FROM platform_problems
            WHERE LOWER(platform) = 'leetcode'
            ORDER BY solved_at ASC, id ASC
        """).fetchall()

        print(f"\nLeetCode source records: {len(rows)}")
        print("Mode:", "APPLY" if apply_changes else "DRY RUN")

        imported = 0
        updated = 0
        duplicates = 0
        skipped = 0

        for row in rows:
            external_id = str(row["problem_key"] or "").strip()
            name = str(row["problem_name"] or "").strip()

            if not external_id or not name:
                skipped += 1
                continue

            solved_date = normalize_solved_date(row["solved_at"])
            difficulty = normalize_difficulty(row["difficulty"])
            topic = classify_topic(row["topic"])

            existing = connection.execute("""
                SELECT *
                FROM dsa_problems
                WHERE platform = 'LeetCode'
                AND external_id = ?
            """, (external_id,)).fetchone()

            if existing:
                old_date = existing["solved_at"]
                final_date = min(old_date, solved_date)

                if apply_changes:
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
                        name,
                        difficulty,
                        topic,
                        topic,
                        row["problem_url"],
                        final_date,
                        existing["id"]
                    ))

                updated += 1
                continue

            # Match an existing manual entry by name.
            manual = connection.execute("""
                SELECT *
                FROM dsa_problems
                WHERE platform = 'LeetCode'
                AND LOWER(TRIM(problem_name)) = LOWER(TRIM(?))
                AND external_id IS NULL
                ORDER BY id ASC
                LIMIT 1
            """, (name,)).fetchone()

            if manual:
                if apply_changes:
                    connection.execute("""
                        UPDATE dsa_problems
                        SET external_id = ?,
                            difficulty = COALESCE(?, difficulty),
                            topic = CASE
                                WHEN ? != 'Unclassified' THEN ?
                                ELSE topic
                            END,
                            problem_url = COALESCE(?, problem_url),
                            solved_at = ?
                        WHERE id = ?
                    """, (
                        external_id,
                        difficulty,
                        topic,
                        topic,
                        row["problem_url"],
                        min(manual["solved_at"], solved_date),
                        manual["id"]
                    ))

                updated += 1
                continue

            if apply_changes:
                connection.execute("""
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
                    VALUES (?, 'LeetCode', ?, ?, ?, ?, ?,
                            'Migrated from Activity Engine')
                """, (
                    name,
                    difficulty,
                    topic,
                    row["problem_url"],
                    solved_date,
                    external_id
                ))

            imported += 1

        if apply_changes:
            refresh_daily_activity(connection)
            connection.commit()
        else:
            connection.rollback()

        print("\n========== MIGRATION REPORT ==========")
        print("Source records:", len(rows))
        print("New records:", imported)
        print("Existing records updated:", updated)
        print("Skipped:", skipped)
        print("Mode:", "COMMITTED" if apply_changes else "NOT COMMITTED")
        print("======================================")

        if not apply_changes:
            print("\nNo database changes made.")
            print("Run with --apply to execute the migration.")

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


if __name__ == "__main__":
    migrate()
