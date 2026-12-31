from jarvis_service import generate_jarvis_response

reply = generate_jarvis_response(
    "Introduce yourself and explain your role in DevOS."
)

print("\nJARVIS:")
print(reply)