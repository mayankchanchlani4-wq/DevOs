
from pathlib import Path

path = Path("jarvis_service.py")
source = path.read_text(encoding="utf-8")

# 1. Add DSA AI imports
old_import = """from dsa_tracker import (
    get_dsa_summary,
    get_topics,
    get_recent_problems
)
"""

new_import = old_import + """
from dsa_ai_service import (
    classify_unclassified_problems,
    is_dsa_classification_request
)
"""

if "from dsa_ai_service import" not in source:
    if old_import not in source:
        raise RuntimeError("Could not find DSA import block.")
    source = source.replace(old_import, new_import, 1)


# 2. Add classification intent detection
if 'return "dsa_classification"' not in source:

    marker = "def detect_intent(message):"

    if marker not in source:
        raise RuntimeError("Could not find detect_intent function.")

    start = source.index(marker)
    next_function = source.find("\ndef ", start + len(marker))

    if next_function == -1:
        next_function = len(source)

    function = source[start:next_function]

    lines = function.splitlines(keepends=True)

    insert_at = None

    for i, line in enumerate(lines):
        if "re.sub" in line and ".strip()" in line:
            insert_at = i + 1
            break

    if insert_at is None:
        raise RuntimeError(
            "Could not find normalization line inside detect_intent."
        )

    lines.insert(
        insert_at,
        '\n    # DSA classification\n'
        '    if is_dsa_classification_request(message):\n'
        '        return "dsa_classification"\n'
    )

    updated_function = "".join(lines)
    source = source[:start] + updated_function + source[next_function:]


# 3. Add classification execution
execution_anchor = """        # -------------------------------------------------
        # DSA ANALYST
        # -------------------------------------------------
"""

execution_block = """        # -------------------------------------------------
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
                "DSA classification completed.\\n\\n"
                f"Successfully classified: {classified}\\n"
                f"Needs manual review: {needs_review}\\n"
                f"Skipped: {skipped}\\n"
                f"Remaining unclassified: {remaining}\\n"
                f"Errors: {len(errors)}\\n\\n"
                "Only existing database records were updated. "
                "Existing difficulty values were preserved."
            )

            if errors:
                report += (
                    "\\n\\nSome batches encountered errors. "
                    "Check the backend terminal for details."
                )

            return make_reply(
                report,
                ["dsa_classification", "dsa_tracker"]
            )

""" + execution_anchor

if 'if intent == "dsa_classification":' not in source:
    if execution_anchor not in source:
        raise RuntimeError("Could not find DSA analyst execution anchor.")
    source = source.replace(execution_anchor, execution_block, 1)


# 4. Save
path.write_text(source, encoding="utf-8")

print("[JARVIS] DSA classification integration added.")
print("[JARVIS] Existing features preserved.")
