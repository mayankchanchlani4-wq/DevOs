
from pathlib import Path

IGNORED_DIRS = {
    ".git",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    "dist",
    "build",
    ".idea",
    ".vscode"
}

SENSITIVE_FILES = {
    ".env",
    ".env.local",
    ".env.production",
    "id_rsa",
    "id_ed25519"
}


def scan_project(project_path):
    root = Path(project_path).resolve()

    if not root.exists() or not root.is_dir():
        raise ValueError("Invalid project directory")

    result = []

    for path in root.rglob("*"):
        relative = path.relative_to(root)

        if any(part in IGNORED_DIRS for part in relative.parts):
            continue

        if path.is_symlink():
            continue

        if path.is_file():
            if path.name in SENSITIVE_FILES:
                result.append({
                    "name": path.name,
                    "type": "protected_file",
                    "path": str(relative),
                    "accessible": False
                })
            else:
                result.append({
                    "name": path.name,
                    "type": "file",
                    "path": str(relative)
                })

        elif path.is_dir():
            result.append({
                "name": path.name,
                "type": "directory",
                "path": str(relative)
            })

    return result
