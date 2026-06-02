import os
import urllib.parse
from pathlib import Path
from typing import Any, Dict

import requests
from dotenv import load_dotenv

# Load .env from the same directory as this script (not cwd)
load_dotenv(Path(__file__).resolve().parent / ".env", override=True)


AUTH_BASE = "https://cloud.ouraring.com/oauth/authorize"
TOKEN_URL = "https://api.ouraring.com/oauth/token"


def build_authorize_url(client_id: str, redirect_uri: str, scope: str, state: str) -> str:
    params = {
        "response_type": "code",
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "scope": scope,
        "state": state,
    }
    return f"{AUTH_BASE}?{urllib.parse.urlencode(params)}"


def exchange_code_for_token(
    client_id: str,
    client_secret: str,
    redirect_uri: str,
    code: str,
) -> Dict[str, Any]:
    data = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": redirect_uri,
        "client_id": client_id,
        "client_secret": client_secret,
    }
    resp = requests.post(TOKEN_URL, data=data, timeout=30)
    resp.raise_for_status()
    return resp.json()


def main() -> None:
    client_id = os.environ.get("OURA_CLIENT_ID") or input("OURA_CLIENT_ID: ").strip()
    client_secret = os.environ.get("OURA_CLIENT_SECRET") or input("OURA_CLIENT_SECRET: ").strip()
    redirect_uri = os.environ.get("OURA_REDIRECT_URI") or input(
        "OURA_REDIRECT_URI (e.g. https://localhost:8000/callback): "
    ).strip()

    # Minimal scopes for workouts + heart rate; adjust if you added more
    scope = "workout heartrate"
    state = "notion-sync"

    auth_url = build_authorize_url(client_id, redirect_uri, scope, state)

    print("\n1) Open this URL in your browser, log into Oura, and approve access:\n")
    print(auth_url)
    print(
        "\n2) After approving, your browser will try to open the redirect URL "
        "(which may fail to load)."
    )
    print("   Copy the FULL address bar URL and paste it here.\n")

    redirect_response = input("Paste the full redirect URL: ").strip()

    parsed = urllib.parse.urlparse(redirect_response)
    query = urllib.parse.parse_qs(parsed.query)
    code_list = query.get("code")

    if not code_list:
        print("Could not find 'code' parameter in the URL you pasted.")
        return

    code = code_list[0]

    print("\nExchanging code for access token...")
    token_data = exchange_code_for_token(client_id, client_secret, redirect_uri, code)

    access_token = token_data.get("access_token")
    refresh_token = token_data.get("refresh_token")

    print("\nSuccess!")
    if access_token:
        print("\nYour Oura access token (set this as OURA_ACCESS_TOKEN in your .env):\n")
        print(access_token)
    else:
        print("Did not receive an access_token field from Oura.")

    if refresh_token:
        print(
            "\nOura also returned a refresh token. You can store it safely if you "
            "want to later automate refreshing."
        )


if __name__ == "__main__":
    main()

