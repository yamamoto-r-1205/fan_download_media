"""Google Drive uploader with OAuth2 authentication."""
import logging
import os
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

logger = logging.getLogger(__name__)

SCOPES = ["https://www.googleapis.com/auth/drive.file"]
TOKEN_PATH = Path("token.json")

_MIME_MAP = {
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "png": "image/png",
    "gif": "image/gif",
    "webp": "image/webp",
}


def authenticate(credentials_path: str = "credentials.json") -> Credentials:
    """Authenticate with Google Drive API using OAuth2.

    初回実行時はブラウザが開いて認証を求められます。
    以降はtoken.jsonを再利用します。

    Args:
        credentials_path: GCPからダウンロードしたcredentials.jsonのパス.

    Returns:
        Valid Google OAuth2 Credentials.

    Raises:
        FileNotFoundError: credentials.jsonが見つからない場合.
    """
    if not Path(credentials_path).exists():
        raise FileNotFoundError(
            f"credentials.json が見つかりません: {credentials_path}\n"
            "GCP Console > APIとサービス > 認証情報 からダウンロードしてください。"
        )

    creds: Credentials | None = None

    if TOKEN_PATH.exists():
        creds = Credentials.from_authorized_user_file(str(TOKEN_PATH), SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
            logger.info("Token refreshed")
        else:
            flow = InstalledAppFlow.from_client_secrets_file(credentials_path, SCOPES)
            creds = flow.run_local_server(port=0)
            logger.info("OAuth flow completed")

        with open(TOKEN_PATH, "w") as f:
            f.write(creds.to_json())

    return creds


def upload_file(
    creds: Credentials,
    file_path: str,
    folder_id: str,
) -> str:
    """Upload a local file to a Google Drive folder.

    Args:
        creds: Valid Google OAuth2 credentials.
        file_path: Local file path to upload.
        folder_id: Google Drive folder ID (URLの末尾部分).

    Returns:
        Google Drive file ID of the uploaded file.

    Raises:
        Exception: On Drive API error.
    """
    service = build("drive", "v3", credentials=creds)
    filename = os.path.basename(file_path)
    ext = filename.rsplit(".", 1)[-1].lower()
    mime_type = _MIME_MAP.get(ext, "application/octet-stream")

    file_metadata = {"name": filename, "parents": [folder_id]}
    media = MediaFileUpload(file_path, mimetype=mime_type, resumable=True)

    try:
        result = service.files().create(
            body=file_metadata,
            media_body=media,
            fields="id",
        ).execute()
        file_id: str = result.get("id", "")
        logger.info("Uploaded %s -> Drive ID: %s", filename, file_id)
        return file_id
    except Exception as e:
        logger.error("Failed to upload %s: %s", filename, e)
        raise


def get_or_create_folder(
    creds: Credentials,
    parent_id: str,
    name: str,
) -> str:
    """Get an existing subfolder by name, or create it under parent_id.

    Args:
        creds: Valid Google OAuth2 credentials.
        parent_id: Google Drive parent folder ID.
        name: Subfolder name (例: "202407").

    Returns:
        Google Drive folder ID of the found or created subfolder.
    """
    service = build("drive", "v3", credentials=creds)
    query = (
        f"'{parent_id}' in parents"
        f" and name='{name}'"
        f" and mimeType='application/vnd.google-apps.folder'"
        f" and trashed=false"
    )
    results = service.files().list(q=query, fields="files(id)").execute()
    files = results.get("files", [])

    if files:
        folder_id: str = files[0]["id"]
        logger.debug("Found existing folder '%s' (id=%s)", name, folder_id)
        return folder_id

    metadata = {
        "name": name,
        "mimeType": "application/vnd.google-apps.folder",
        "parents": [parent_id],
    }
    folder = service.files().create(body=metadata, fields="id").execute()
    folder_id = folder["id"]
    logger.info("Created folder '%s' (id=%s)", name, folder_id)
    return folder_id


def list_uploaded_filenames(creds: Credentials, folder_id: str) -> set[str]:
    """Get filenames already present in a Google Drive folder.

    差分アップロード（重複スキップ）に使います。

    Args:
        creds: Valid Google OAuth2 credentials.
        folder_id: Google Drive folder ID.

    Returns:
        Set of filenames already in the folder.
    """
    service = build("drive", "v3", credentials=creds)

    results = service.files().list(
        q=f"'{folder_id}' in parents and trashed=false",
        fields="files(name)",
        pageSize=1000,
    ).execute()

    names: set[str] = {f["name"] for f in results.get("files", [])}
    logger.info("Found %d existing files in Drive folder", len(names))
    return names
