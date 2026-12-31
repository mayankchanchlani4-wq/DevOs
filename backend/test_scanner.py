from pathlib import Path
from project_scanner import scan_project

PROJECT_PATH = Path(__file__).resolve().parent.parent
files = scan_project(PROJECT_PATH)

for item in files:
    print(item)
