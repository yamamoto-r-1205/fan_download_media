"""Fantia backnumber scraping - extract image URLs from monthly content."""
import logging
import time
from dataclasses import dataclass, field
from datetime import date

import requests

logger = logging.getLogger(__name__)

FANTIA_BASE = "https://fantia.jp"
REQUEST_DELAY = 1.5  # サーバー負荷軽減のためリクエスト間隔(秒)


@dataclass
class PostImage:
    """A single image within a backnumber post."""

    url: str
    filename: str
    post_id: int
    post_title: str


@dataclass
class Post:
    """A Fantia backnumber post (= 1ヶ月分のコンテンツ) and its images."""

    id: int
    title: str
    images: list[PostImage] = field(default_factory=list)


def get_backnumber_posts(
    session: requests.Session,
    plan_id: int,
    start_month: str,
    end_month: str | None = None,
) -> list[Post]:
    """Fetch all purchased backnumber posts across a range of months.

    Args:
        session: Authenticated requests session.
        plan_id: Fantia backnumber plan ID (URLの plan= 以降の数字).
        start_month: 開始月 (YYYYMM形式, 例: 202401).
        end_month: 終了月 (YYYYMM形式). Noneの場合は当月まで.

    Returns:
        List of Post objects that are purchased and contain images.

    Raises:
        ValueError: start_month / end_month のフォーマットが不正な場合.
        requests.RequestException: HTTP エラー時.
    """
    _validate_month(start_month)
    if end_month is None:
        today = date.today()
        end_month = f"{today.year}{today.month:02d}"
    _validate_month(end_month)

    months = _iter_months(start_month, end_month)
    posts: list[Post] = []

    for yyyymm in months:
        post = _get_month_post(session, plan_id, yyyymm)
        if post is not None:
            posts.append(post)
        time.sleep(REQUEST_DELAY)

    return posts


def _get_month_post(
    session: requests.Session,
    plan_id: int,
    yyyymm: str,
) -> Post | None:
    """Fetch a single month's backnumber content.

    Args:
        session: Authenticated requests session.
        plan_id: Backnumber plan ID.
        yyyymm: Target month in YYYYMM format.

    Returns:
        Post with images, or None if not found / not purchased.
    """
    url = (
        f"{FANTIA_BASE}/api/v1/fanclub/backnumbers/"
        f"monthly_contents/plan/{plan_id}/month/{yyyymm}"
    )

    try:
        resp = session.get(url, params={"page": 1}, timeout=15)
    except requests.RequestException as e:
        logger.error("Request failed for plan=%d month=%s: %s", plan_id, yyyymm, e)
        raise

    # 404 = 該当月のコンテンツなし、422 = Fantia側の「存在しない月」エラー、どちらもスキップ
    if resp.status_code in (404, 422):
        logger.debug(
            "plan=%d month=%s: %d (no content) body=%s",
            plan_id, yyyymm, resp.status_code, resp.text[:100],
        )
        return None

    try:
        resp.raise_for_status()
    except requests.RequestException as e:
        logger.error(
            "HTTP error for plan=%d month=%s: %s | body: %s",
            plan_id, yyyymm, e, resp.text[:300],
        )
        raise

    data: dict = resp.json()
    backnumber: dict = data.get("backnumber") or {}
    if not backnumber:
        logger.debug("plan=%d month=%s: empty response body", plan_id, yyyymm)
        return None

    post_id: int = backnumber.get("id", 0)
    post = Post(id=post_id, title=yyyymm)

    # backnumber_contents は backnumber の中にネストされている
    for content in backnumber.get("backnumber_contents", []):
        for photo in content.get("post_content_photos", []):
            orig_url: str = photo.get("url", {}).get("original", "")
            if not orig_url:
                continue
            ext = _extract_ext(orig_url)
            post.images.append(
                PostImage(
                    url=orig_url,
                    filename=f"{post_id}_{len(post.images):03d}.{ext}",
                    post_id=post_id,
                    post_title=yyyymm,
                )
            )

    logger.info("plan=%d month=%s (id=%d): %d images", plan_id, yyyymm, post_id, len(post.images))
    return post


def _iter_months(start_yyyymm: str, end_yyyymm: str) -> list[str]:
    """Generate YYYYMM strings from start to end inclusive.

    Args:
        start_yyyymm: Start month in YYYYMM format.
        end_yyyymm: End month in YYYYMM format.

    Returns:
        Ordered list of YYYYMM strings.
    """
    year, month = int(start_yyyymm[:4]), int(start_yyyymm[4:])
    end_year, end_month = int(end_yyyymm[:4]), int(end_yyyymm[4:])
    months: list[str] = []
    while (year, month) <= (end_year, end_month):
        months.append(f"{year}{month:02d}")
        month += 1
        if month > 12:
            month = 1
            year += 1
    return months


def _validate_month(yyyymm: str) -> None:
    """Raise ValueError if yyyymm is not a valid YYYYMM string.

    Args:
        yyyymm: Month string to validate.

    Raises:
        ValueError: If format is invalid.
    """
    if len(yyyymm) != 6 or not yyyymm.isdigit():
        raise ValueError(f"月の形式が不正です（YYYYMM形式で指定してください）: {yyyymm!r}")
    month = int(yyyymm[4:])
    if not 1 <= month <= 12:
        raise ValueError(f"月の値が不正です（01〜12）: {yyyymm!r}")


def _extract_ext(url: str) -> str:
    """Extract file extension from URL, defaulting to 'jpg'.

    Args:
        url: Image URL string.

    Returns:
        Lowercase file extension without leading dot.
    """
    path = url.split("?")[0]
    parts = path.rsplit(".", 1)
    return parts[-1].lower() if len(parts) == 2 else "jpg"


def download_image(
    session: requests.Session,
    image: PostImage,
    dest_path: str,
) -> None:
    """Download a single image to a local path.

    Args:
        session: Authenticated requests session.
        image: PostImage to download.
        dest_path: Absolute path to save the file.

    Raises:
        requests.RequestException: On HTTP error.
    """
    try:
        resp = session.get(image.url, timeout=30, stream=True)
        resp.raise_for_status()
        with open(dest_path, "wb") as f:
            for chunk in resp.iter_content(chunk_size=8192):
                f.write(chunk)
        logger.debug("Downloaded: %s -> %s", image.url, dest_path)
    except requests.RequestException as e:
        logger.error("Failed to download %s: %s", image.url, e)
        raise
