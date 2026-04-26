"""Tests for scraper module."""
import pytest
import requests

from fantia_downloader.scraper import (
    Post,
    PostImage,
    _extract_ext,
    _extract_images_from_content,
    get_post_images,
)


class TestExtractExt:
    def test_jpeg_url(self):
        assert _extract_ext("https://example.com/image.jpg?size=large") == "jpg"

    def test_png_url(self):
        assert _extract_ext("https://example.com/photo.PNG") == "png"

    def test_no_extension(self):
        assert _extract_ext("https://example.com/image") == "jpg"

    def test_webp(self):
        assert _extract_ext("https://cdn.fantia.jp/photo.webp?v=1") == "webp"


class TestExtractImagesFromContent:
    def test_photo_gallery(self):
        post = Post(id=1, title="test")
        content = {
            "content_type": "photo_gallery",
            "post_content_photos": [
                {"url": {"original": "https://example.com/a.jpg"}},
                {"url": {"original": "https://example.com/b.png"}},
            ],
        }
        _extract_images_from_content(content, post)
        assert len(post.images) == 2
        assert post.images[0].filename == "1_000.jpg"
        assert post.images[1].filename == "1_001.png"

    def test_photo_gallery_skips_empty_url(self):
        post = Post(id=2, title="test")
        content = {
            "content_type": "photo_gallery",
            "post_content_photos": [
                {"url": {"original": ""}},
            ],
        }
        _extract_images_from_content(content, post)
        assert len(post.images) == 0

    def test_image_type(self):
        post = Post(id=3, title="test")
        content = {
            "content_type": "image",
            "url": "https://example.com/cover.jpg",
        }
        _extract_images_from_content(content, post)
        assert len(post.images) == 1
        assert post.images[0].filename == "3_000.jpg"

    def test_unknown_content_type_is_ignored(self):
        post = Post(id=4, title="test")
        content = {"content_type": "text", "body": "hello"}
        _extract_images_from_content(content, post)
        assert len(post.images) == 0


class TestGetPostImages:
    def test_success(self, requests_mock):
        requests_mock.get(
            "https://fantia.jp/api/v1/posts/100",
            json={
                "post": {
                    "id": 100,
                    "title": "テスト投稿",
                    "post_contents": [
                        {
                            "content_type": "photo_gallery",
                            "post_content_photos": [
                                {"url": {"original": "https://cdn.fantia.jp/img/001.jpg"}},
                            ],
                        }
                    ],
                }
            },
        )
        session = requests.Session()
        post = get_post_images(session, 100)

        assert post.id == 100
        assert post.title == "テスト投稿"
        assert len(post.images) == 1
        assert post.images[0].url == "https://cdn.fantia.jp/img/001.jpg"

    def test_http_error_raises(self, requests_mock):
        requests_mock.get("https://fantia.jp/api/v1/posts/999", status_code=403)
        session = requests.Session()
        with pytest.raises(requests.HTTPError):
            get_post_images(session, 999)
