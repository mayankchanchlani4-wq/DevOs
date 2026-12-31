
import requests
import json

username = "MayankChanchlani"

query = """
query recentSubmissions($username: String!) {
    recentSubmissionList(username: $username, limit: 20) {
        title
        titleSlug
        timestamp
        statusDisplay
    }
}
"""

response = requests.post(
    "https://leetcode.com/graphql",
    json={
        "query": query,
        "variables": {"username": username}
    },
    headers={
        "Referer": "https://leetcode.com/",
        "User-Agent": "Mozilla/5.0"
    },
    timeout=20
)

print("HTTP STATUS:", response.status_code)
print(json.dumps(response.json(), indent=4))
