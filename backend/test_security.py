
from pathlib import Path
from security_scanner import scan_security

PROJECT_PATH = Path(__file__).resolve().parent.parent

result = scan_security(PROJECT_PATH)

print("\n===== JARVIS SECURITY REPORT =====")
print("Project:", result["project"])
print("Security Score:", result["security_score"])
print("Summary:", result["summary"])

for finding in result["findings"]:
    print("\nSeverity:", finding["severity"])
    print("Check:", finding["check"])
    print("File:", finding["file"])
    print("Message:", finding["message"])
