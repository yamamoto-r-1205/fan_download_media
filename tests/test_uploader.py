"""Tests for uploader module."""
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from fantia_downloader.uploader import authenticate, list_uploaded_filenames, upload_file


class TestListUploadedFilenames:
    def test_returns_filenames(self):
        mock_creds = MagicMock()
        mock_service = MagicMock()
        mock_service.files().list().execute.return_value = {
            "files": [{"name": "123_000.jpg"}, {"name": "123_001.png"}]
        }

        with patch("fantia_downloader.uploader.build", return_value=mock_service):
            result = list_uploaded_filenames(mock_creds, "folder_abc")

        assert result == {"123_000.jpg", "123_001.png"}

    def test_empty_folder(self):
        mock_creds = MagicMock()
        mock_service = MagicMock()
        mock_service.files().list().execute.return_value = {"files": []}

        with patch("fantia_downloader.uploader.build", return_value=mock_service):
            result = list_uploaded_filenames(mock_creds, "folder_empty")

        assert result == set()


class TestUploadFile:
    def test_uploads_and_returns_id(self, tmp_path):
        test_file = tmp_path / "test_image.jpg"
        test_file.write_bytes(b"fake image data")

        mock_creds = MagicMock()
        mock_service = MagicMock()
        mock_service.files().create().execute.return_value = {"id": "drive_file_id_xyz"}

        with patch("fantia_downloader.uploader.build", return_value=mock_service):
            with patch("fantia_downloader.uploader.MediaFileUpload"):
                file_id = upload_file(mock_creds, str(test_file), "folder_abc")

        assert file_id == "drive_file_id_xyz"


class TestAuthenticate:
    def test_raises_if_credentials_missing(self):
        with pytest.raises(FileNotFoundError, match="credentials.json"):
            authenticate("nonexistent_credentials.json")
