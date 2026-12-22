"""One-time Google sign-in for Drive, Sheets and YouTube. Run it again only when the sign-in has expired."""
import os

from google_auth_oauthlib.flow import InstalledAppFlow

from .config import get_settings
from .google_tools import scopes

PORT = 8765


def main() -> None:
    settings = get_settings()
    if not settings.google_client_id or not settings.google_client_secret:
        raise SystemExit("Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in .env first.")
    client = {"web": {
        "client_id": settings.google_client_id, "client_secret": settings.google_client_secret,
        "auth_uri": "https://accounts.google.com/o/oauth2/auth", "token_uri": "https://oauth2.googleapis.com/token",
    }}
    print(f"\nThe OAuth client needs this authorised redirect URI: http://localhost:{PORT}/\n")
    flow = InstalledAppFlow.from_client_config(client, scopes(settings))
    credentials = flow.run_local_server(
        host="localhost", bind_addr="0.0.0.0", port=PORT, open_browser=False, access_type="offline", prompt="consent",
        authorization_prompt_message="Open this link in your browser and sign in with the channel's Google account:\n\n{url}\n",
        success_message="Google is connected. You can close this tab.")
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    temporary = settings.google_token_path.with_suffix(".tmp")
    with open(os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        f.write(credentials.to_json())
    temporary.replace(settings.google_token_path)
    print("Google is connected. The studio picks it up by itself.")


if __name__ == "__main__":
    main()
