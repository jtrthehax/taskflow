"""
OAuth helper — one-time interactive auth for Google Drive.

Run:  python -m taskflow.auth
"""

import json
import http.server
import urllib.parse
import webbrowser
from pathlib import Path


SCOPES = ["https://www.googleapis.com/auth/drive.file"]

REDIRECT_URI = "http://localhost/"



def authorize(credentials_file="credentials.json", token_file="token.json", manual=False):

    """
    Run the OAuth2 flow to get a refresh token for Google Drive.

    Steps:
    1. Opens browser for Google sign-in
    2. User approves access
    3. Saves token.json for future use
    """
    creds_path = Path(credentials_file)
    if not creds_path.exists():
        print("❌ credentials.json not found.")
        print("\nTo set up Google Drive sync:")
        print("  1. Go to https://console.cloud.google.com/apis/credentials")
        print("  2. Create an OAuth 2.0 Client ID (Desktop app)")
        print("  3. Download the JSON and save as credentials.json")
        print("  4. Enable the Google Drive API in your project")
        print("  5. Re-run: python -m taskflow.auth")
        return

    with open(creds_path) as f:
        creds = json.load(f)

    client_config = creds.get("installed") or creds.get("web", {})
    client_id = client_config["client_id"]
    client_secret = client_config["client_secret"]

    # Build auth URL
    auth_url = (
        "https://accounts.google.com/o/oauth2/v2/auth?"
        + urllib.parse.urlencode({
            "client_id": client_id,
            "redirect_uri": REDIRECT_URI,
            "response_type": "code",
            "scope": " ".join(SCOPES),
            "access_type": "offline",
            "prompt": "consent",
        })
    )
    
    print(f"\n🔐 Opening browser for Google sign-in...")
    print(f"   If it doesn't open, visit:\n   {auth_url}\n")

# --- INSERT MANUAL MODE HERE ---
    if manual:
        print("\n🔐 Manual OAuth mode enabled")
        print("Open the URL above in your browser.")
        print("After granting access, Google will show you a code.")
        print("Paste that code here:")
        auth_code = input("> ").strip()
    else:
        webbrowser.open(auth_url)

    # Start local server to catch the redirect
        auth_code = None

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                nonlocal auth_code
                query = urllib.parse.urlparse(self.path).query
                params = urllib.parse.parse_qs(query)
                auth_code = params.get("code", [None])[0]

                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.end_headers()
                self.wfile.write(
                    b"<html><body><h2>&#10004; TaskFlow authorized!</h2>"
                    b"<p>You can close this tab.</p></body></html>"
                )

            def log_message(self, format, *args):
                pass  # Suppress server logs

        server = http.server.HTTPServer(("localhost", REDIRECT_PORT), Handler)
        server.handle_request()
    # --- END MANUAL MODE INSERT ---



    if not auth_code:
        print("❌ Authorization failed — no code received.")
        return

    # Exchange code for tokens
    import requests
    resp = requests.post("https://oauth2.googleapis.com/token", data={
        "code": auth_code,
        "client_id": client_id,
        "client_secret": client_secret,
        "redirect_uri": REDIRECT_URI,
        "grant_type": "authorization_code",
    })
    print("DEBUG status:", resp.status_code, resp.text)
    

    resp.raise_for_status()
    token_data = resp.json()

    # Save token
    token_path = Path(token_file)
    with open(token_path, "w") as f:
        json.dump(token_data, f, indent=2)

    print(f"✅ Authorized! Token saved to {token_path}")
    print(f"   Google Drive sync is now ready.")


if __name__ == "__main__":
    import sys
    manual = "--manual" in sys.argv
    authorize(manual=manual)

