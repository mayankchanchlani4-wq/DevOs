
from pathlib import Path
import subprocess

IGNORED_DIRS = {
    ".git", ".venv", "venv", "node_modules",
    "__pycache__", "dist", "build", ".idea"
}

PRIVATE_KEY_NAMES = {
    "id_rsa", "id_ed25519", "id_ecdsa",
    "private.key", "server.key"
}

EXAMPLE_ENV_FILES = {
    ".env.example",
    ".env.sample",
    ".env.template"
}


def is_sensitive_file(path):
    name = path.name.lower()

    if name in PRIVATE_KEY_NAMES:
        return True

    if name in EXAMPLE_ENV_FILES:
        return False

    return name == ".env" or name.startswith(".env.")


def get_git_output(root, command):
    try:
        result = subprocess.run(
            ["git", "-C", str(root)] + command,
            capture_output=True,
            text=True,
            timeout=10,
            check=False
        )

        if result.returncode != 0:
            return None

        return result.stdout

    except (FileNotFoundError, subprocess.TimeoutExpired):
        return None


def get_tracked_files(root):
    output = get_git_output(
        root,
        ["ls-files", "--cached", "-z"]
    )

    if output is None:
        return None

    return set(output.split("\0")) - {""}


def is_git_ignored(root, file_path):
    output = get_git_output(
        root,
        ["check-ignore", "-q", "--", file_path]
    )

    # check-ignore -q returns no stdout on success.
    # Use a separate command to inspect the return code.
    try:
        result = subprocess.run(
            [
                "git", "-C", str(root),
                "check-ignore", "-q", "--", file_path
            ],
            capture_output=True,
            text=True,
            timeout=10,
            check=False
        )

        if result.returncode == 0:
            return True

        if result.returncode == 1:
            return False

        return None

    except (FileNotFoundError, subprocess.TimeoutExpired):
        return None


def scan_security(project_path):
    root = Path(project_path).resolve()

    if not root.exists() or not root.is_dir():
        raise ValueError("Invalid project directory")

    findings = []

    tracked_files = get_tracked_files(root)

    if tracked_files is None:
        findings.append({
            "check": "Git Tracking",
            "severity": "INFO",
            "file": None,
            "message": "Unable to inspect Git tracking status."
        })

    # Detect sensitive files without reading their contents.
    for path in root.rglob("*"):

        relative = path.relative_to(root)

        if any(part in IGNORED_DIRS for part in relative.parts):
            continue

        if path.is_symlink() or not path.is_file():
            continue

        if not is_sensitive_file(path):
            continue

        relative_path = relative.as_posix()

        is_tracked = (
            tracked_files is not None
            and relative_path in tracked_files
        )

        if is_tracked:
            findings.append({
                "check": "Sensitive Git Tracking",
                "severity": "CRITICAL",
                "file": relative_path,
                "message": (
                    "Sensitive file is tracked by Git. "
                    "Remove it from version control and rotate "
                    "any exposed credentials."
                )
            })

        elif tracked_files is None:
            findings.append({
                "check": "Sensitive File Detection",
                "severity": "HIGH",
                "file": relative_path,
                "message": (
                    "Sensitive file detected, but Git tracking "
                    "could not be verified."
                )
            })

        else:
            ignored = is_git_ignored(root, relative_path)

            if ignored is True:
                findings.append({
                    "check": "Local Sensitive File",
                    "severity": "INFO",
                    "file": relative_path,
                    "message": (
                        "Sensitive file exists locally and is "
                        "ignored by Git. No Git tracking detected."
                    )
                })

            elif ignored is False:
                findings.append({
                    "check": "Git Ignore Protection",
                    "severity": "HIGH",
                    "file": relative_path,
                    "message": (
                        "Sensitive file is not tracked, but is "
                        "not ignored by Git. Add it to .gitignore."
                    )
                })

            else:
                findings.append({
                    "check": "Git Ignore Verification",
                    "severity": "INFO",
                    "file": relative_path,
                    "message": (
                        "Unable to verify whether this sensitive "
                        "file is ignored by Git."
                    )
                })

    critical = sum(
        item["severity"] == "CRITICAL" for item in findings
    )
    high = sum(
        item["severity"] == "HIGH" for item in findings
    )
    medium = sum(
        item["severity"] == "MEDIUM" for item in findings
    )

    total = len(findings)

    score = max(
        0,
        100 - (critical * 40) - (high * 20) - (medium * 10)
    )

    return {
        "status": "completed",
        "project": root.name,
        "security_score": score,
        "summary": {
            "critical": critical,
            "high": high,
            "medium": medium,
            "info": sum(
                item["severity"] == "INFO" for item in findings
            ),
            "total_findings": total
        },
        "findings": findings
    }
