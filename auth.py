"""Fantia authentication via Playwright browser login."""
import json
import logging
import re
from pathlib import Path

import requests
from playwright.sync_api import TimeoutError as PlaywrightTimeout
from playwright.sync_api import sync_playwright

logger = logging.getLogger(__name__)

COOKIES_PATH = Path("fantia_cookies.json")
# マイページにアクセスすると未ログイン時は自動でログイン画面にリダイレクトされる
_LOGIN_URL = "https://fantia.jp/mypage"
_MYPAGE_PATTERN = "https://fantia.jp/mypage/**"
_LOGIN_TIMEOUT_MS = 180_000  # 3分以内にログインしてください

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "ja-JP,ja;q=0.9,en-US;q=0.8",
    "Origin": "https://fantia.jp",
    "Referer": "https://fantia.jp/",
    "X-Requested-With": "XMLHttpRequest",
}


def _browser_login() -> list[dict]:
    """Launch a headed browser and wait for the user to log in manually.

    Returns:
        List of cookie dicts captured after login.

    Raises:
        RuntimeError: If login times out or browser fails to start.
    """
    print("\nブラウザを起動します。Fantiaにログインしてください。")
    print(f"（{_LOGIN_TIMEOUT_MS // 60_000}分以内にログインしてください）\n")

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=False)
            context = browser.new_context()
            page = context.new_page()

            page.goto(_LOGIN_URL)
            # マイページに遷移した = ログイン完了
            page.wait_for_url(_MYPAGE_PATTERN, timeout=_LOGIN_TIMEOUT_MS)
            print("ログイン確認。Cookieを保存しています...\n")

            cookies = context.cookies()
            browser.close()

        return cookies
    except PlaywrightTimeout as e:
        raise RuntimeError("ログインがタイムアウトしました。再度実行してください。") from e
    except Exception as e:
        logger.error("Browser login failed: %s", e)
        raise RuntimeError(f"ブラウザ起動に失敗しました: {e}") from e


def _save_cookies(cookies: list[dict]) -> None:
    """Persist cookies to JSON file for reuse.

    Args:
        cookies: List of Playwright cookie dicts.
    """
    with open(COOKIES_PATH, "w", encoding="utf-8") as f:
        json.dump(cookies, f, ensure_ascii=False, indent=2)
    logger.info("Cookies saved to %s", COOKIES_PATH)


def _load_cookies() -> list[dict] | None:
    """Load cookies from saved JSON file.

    Returns:
        List of cookie dicts, or None if file does not exist.
    """
    if not COOKIES_PATH.exists():
        return None
    with open(COOKIES_PATH, encoding="utf-8") as f:
        return json.load(f)


def get_fantia_session(force_relogin: bool = False) -> requests.Session:
    """Create an authenticated requests session for Fantia.

    初回はブラウザを起動してログインを促します。
    2回目以降は fantia_cookies.json を再利用します。

    Args:
        force_relogin: Trueにすると保存済みCookieを無視して再ログインします。

    Returns:
        Authenticated requests.Session.

    Raises:
        RuntimeError: ログイン失敗またはブラウザ起動失敗時。
    """
    cookies: list[dict] | None = None

    if not force_relogin:
        cookies = _load_cookies()
        if cookies:
            logger.info("Loaded saved cookies from %s", COOKIES_PATH)

    if not cookies:
        cookies = _browser_login()
        _save_cookies(cookies)

    session = requests.Session()
    session.headers.update(_HEADERS)

    for cookie in cookies:
        # Playwright の domain は ".fantia.jp" のようにドットが付く場合がある
        domain = cookie.get("domain", "").lstrip(".")
        session.cookies.set(cookie["name"], cookie["value"], domain=domain)

    logger.info("Session ready with %d cookies", len(cookies))
    return session


def inject_csrf_token(session: requests.Session) -> None:
    """Fetch a Fantia page and inject the CSRF token into session headers.

    Fantia の API は GET リクエストでも X-CSRF-Token を要求します。
    トップページの <meta name="csrf-token"> から取得してセッションに設定します。

    Args:
        session: requests.Session to update in-place.
    """
    # HTML取得時は API 用ヘッダーを外す（Accept: application/json だと HTML が返らない）
    html_headers = {
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "X-Requested-With": None,  # セッションヘッダーを一時的に除去
    }
    try:
        resp = session.get("https://fantia.jp/mypage", timeout=10, headers=html_headers)
        resp.raise_for_status()
    except requests.RequestException as e:
        logger.warning("Could not fetch CSRF token: %s", e)
        return

    match = re.search(r'<meta\s+name="csrf-token"\s+content="([^"]+)"', resp.text)
    if match:
        token = match.group(1)
        session.headers.update({"X-CSRF-Token": token})
        logger.info("CSRF token injected")
    else:
        logger.warning("CSRF token not found in page HTML")


def verify_session(session: requests.Session) -> bool:
    """Verify that the session is authenticated.

    Args:
        session: requests.Session to verify.

    Returns:
        True if authenticated, False otherwise.
    """
    try:
        resp = session.get("https://fantia.jp/api/v1/me", timeout=10)
        if resp.status_code != 200:
            logger.warning("Session check: HTTP %d", resp.status_code)
            return False
        data: dict = resp.json()
        user_id = data.get("current_user", {}).get("id")
        if user_id is None:
            logger.warning("Session check: not logged in (body=%s)", str(data)[:100])
            return False
        logger.info("Session check: logged in as user id=%s", user_id)
        return True
    except requests.RequestException as e:
        logger.warning("Session verification failed: %s", e)
        return False
