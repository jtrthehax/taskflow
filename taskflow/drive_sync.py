"""
Google Drive sync — uploads finished outputs to a Drive folder.
Uses a service account or OAuth credentials via the Google API.
"""

import os
import json
import mimetypes
import requests
from pathlib import Path
from typing import Optional


SCOPES = ["https://www.googleapis.com/auth/drive.file"]

# Mime type mapping for common outputs
MIME_MAP = {
    ".py": "text/x-python",
    ".html": "text/html",
    ".css": "text/css",
    ".js": "application/javascript",
    ".json": "application/json",
    ".yaml": "application/x-yaml",
    ".yml": "application/x-yaml",
    ".md": "text/markdown",
    ".txt": "text/plain",
    ".csv": "text/csv",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".svg": "image/svg+xml",
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".zip": "application/zip",
}


class DriveSync:
    """Handles uploading files to Google Drive."""

    def __init__(self, credentials_file: str, folder_name: str = "TaskFlow"):
        self.credentials_file = credentials_file
        self.folder_name = folder_name
        self._access_token = None
        self._folder_id = None

    def _get_access_token(self) -> str:
        """
        Get an access token. Supports two modes:
        1. Service account JSON → JWT flow (fully automated)
        2. OAuth token JSON (from `gcloud auth` or manual OAuth) → uses access_token directly
        """
        if self._access_token:
            return self._access_token

        with open(self.credentials_file) as f:
            creds = json.load(f)

        if "access_token" in creds:
            # Pre-authorized OAuth token
            self._access_token = creds["access_token"]
        elif creds.get("type") == "service_account":
            self._access_token = self._service_account_token(creds)
        elif "installed" in creds or "web" in creds:
            # OAuth client credentials — need token.json alongside
            token_path = Path(self.credentials_file).parent / "token.json"
            if token_path.exists():
                with open(token_path) as f:
                    token_data = json.load(f)
                self._access_token = token_data.get("access_token", "")
                # Try refresh if we have a refresh token
                if not self._access_token and "refresh_token" in token_data:
                    self._access_token = self._refresh_token(creds, token_data)
            else:
                raise FileNotFoundError(
                    f"OAuth credentials found but no token.json at {token_path}. "
                    f"Run: python -m taskflow.auth to authorize."
                )
        else:
            raise ValueError(f"Unrecognized credentials format in {self.credentials_file}")

        return self._access_token

    def _service_account_token(self, creds: dict) -> str:
        """Get token via service account JWT assertion."""
        import time
        import hashlib
        import base64
        import hmac

        # For simplicity, use the googleapis oauth2 token endpoint
        # In production you'd use a proper JWT library
        # This uses the simpler approach of shelling out or using requests
        payload = {
            "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
            "assertion": self._make_jwt(creds),
        }
        resp = requests.post("https://oauth2.googleapis.com/token", data=payload)
        resp.raise_for_status()
        return resp.json()["access_token"]

    def _refresh_token(self, creds: dict, token_data: dict) -> str:
        """Refresh an expired OAuth token."""
        client_config = creds.get("installed") or creds.get("web", {})
        payload = {
            "grant_type": "refresh_token",
            "refresh_token": token_data["refresh_token"],
            "client_id": client_config["client_id"],
            "client_secret": client_config["client_secret"],
        }
        resp = requests.post("https://oauth2.googleapis.com/token", data=payload)
        resp.raise_for_status()
        new_token = resp.json()["access_token"]

        # Save refreshed token
        token_data["access_token"] = new_token
        token_path = Path(self.credentials_file).parent / "token.json"
        with open(token_path, "w") as f:
            json.dump(token_data, f, indent=2)

        return new_token

    def _make_jwt(self, creds: dict) -> str:
        """Create a signed JWT for service account auth (minimal implementation)."""
        # This is a simplified JWT — for production, use PyJWT or google-auth
        import time
        import base64
        import json as _json

        header = base64.urlsafe_b64encode(
            _json.dumps({"alg": "RS256", "typ": "JWT"}).encode()
        ).rstrip(b"=")

        now = int(time.time())
        claims = {
            "iss": creds["client_email"],
            "scope": " ".join(SCOPES),
            "aud": "https://oauth2.googleapis.com/token",
            "iat": now,
            "exp": now + 3600,
        }
        payload = base64.urlsafe_b64encode(
            _json.dumps(claims).encode()
        ).rstrip(b"=")

        # Sign with private key (requires cryptography or similar)
        # For the simple version, we recommend using OAuth instead
        signing_input = header + b"." + payload
        try:
            from cryptography.hazmat.primitives import hashes, serialization
            from cryptography.hazmat.primitives.asymmetric import padding

            private_key = serialization.load_pem_private_key(
                creds["private_key"].encode(), password=None
            )
            signature = private_key.sign(signing_input, padding.PKCS1v15(), hashes.SHA256())
            sig_b64 = base64.urlsafe_b64encode(signature).rstrip(b"=")
            return (signing_input + b"." + sig_b64).decode()
        except ImportError:
            raise ImportError(
                "Service account auth requires 'cryptography' package. "
                "Install it: pip install cryptography\n"
                "Or use OAuth credentials instead (simpler setup)."
            )

    def _get_or_create_folder(self) -> str:
        """Find or create the TaskFlow folder in Drive."""
        if self._folder_id:
            return self._folder_id

        token = self._get_access_token()
        headers = {"Authorization": f"Bearer {token}"}

        # Search for existing folder
        query = (
            f"name='{self.folder_name}' and "
            f"mimeType='application/vnd.google-apps.folder' and "
            f"trashed=false"
        )
        resp = requests.get(
            "https://www.googleapis.com/drive/v3/files",
            headers=headers,
            params={"q": query, "fields": "files(id,name)"},
        )
        resp.raise_for_status()
        files = resp.json().get("files", [])

        if files:
            self._folder_id = files[0]["id"]
        else:
            # Create folder
            metadata = {
                "name": self.folder_name,
                "mimeType": "application/vnd.google-apps.folder",
            }
            resp = requests.post(
                "https://www.googleapis.com/drive/v3/files",
                headers={**headers, "Content-Type": "application/json"},
                json=metadata,
            )
            resp.raise_for_status()
            self._folder_id = resp.json()["id"]

        return self._folder_id

    def upload_file(self, local_path: str, subfolder: Optional[str] = None) -> dict:
        """
        Upload a single file to the TaskFlow Drive folder.

        Returns dict with: id, name, webViewLink
        """
        local_path = Path(local_path)
        if not local_path.exists():
            raise FileNotFoundError(f"File not found: {local_path}")

        token = self._get_access_token()
        headers = {"Authorization": f"Bearer {token}"}
        folder_id = self._get_or_create_folder()

        # Detect mime type
        suffix = local_path.suffix.lower()
        mime_type = MIME_MAP.get(suffix) or mimetypes.guess_type(str(local_path))[0] or "application/octet-stream"

        # Metadata
        metadata = {
            "name": local_path.name,
            "parents": [folder_id],
        }

        # Multipart upload
        import io
        boundary = "taskflow_boundary_12345"
        body = io.BytesIO()

        # Part 1: metadata
        body.write(f"--{boundary}\r\n".encode())
        body.write(b"Content-Type: application/json; charset=UTF-8\r\n\r\n")
        body.write(json.dumps(metadata).encode())
        body.write(b"\r\n")

        # Part 2: file content
        body.write(f"--{boundary}\r\n".encode())
        body.write(f"Content-Type: {mime_type}\r\n\r\n".encode())
        body.write(local_path.read_bytes())
        body.write(b"\r\n")
        body.write(f"--{boundary}--".encode())

        resp = requests.post(
            "https://www.googleapis.com/upload/drive/v3/files?uploadType=multipart&fields=id,name,webViewLink",
            headers={
                **headers,
                "Content-Type": f"multipart/related; boundary={boundary}",
            },
            data=body.getvalue(),
        )
        resp.raise_for_status()
        return resp.json()

    def upload_directory(self, dir_path: str, allowed_outputs: Optional[list] = None, extensions: Optional[list] = None) -> list:
        """
        Upload all files in a directory to Drive.

        Args:
            dir_path: Local directory path.
            extensions: Optional list of extensions to filter (e.g., [".py", ".html"]).

        Returns list of upload result dicts.
        """
        results = []
        dir_path = Path(dir_path)

        for f in sorted(dir_path.rglob("*")):
            # If allowed_outputs is provided, only upload those exact paths
            if allowed_outputs is not None:
                # Normalize paths for comparison
                rel = str(f.relative_to(dir_path))
                if rel not in allowed_outputs:
                    continue

            if not f.is_file():
                continue
            if f.name.startswith("_taskflow_run_"):
                continue  # Skip internal scripts
            if extensions and f.suffix.lower() not in extensions:
                continue

            try:
                result = self.upload_file(str(f))
                results.append(result)
                print(f"  ☁️  Uploaded: {f.name} → {result.get('webViewLink', 'Drive')}")
            except Exception as e:
                print(f"  ⚠️  Failed to upload {f.name}: {e}")
                results.append({"name": f.name, "error": str(e)})

        return results
