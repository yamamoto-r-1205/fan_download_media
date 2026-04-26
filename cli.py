"""CLI entry point for Fantia downloader."""
import logging
import tempfile
from pathlib import Path

import typer

from auth import get_fantia_session, inject_csrf_token, verify_session
from scraper import download_image, get_backnumber_posts
from uploader import authenticate, get_or_create_folder, list_uploaded_filenames, upload_file

app = typer.Typer(
    name="fantia-dl",
    help="Fantiaのバックナンバー画像をGoogle Driveへ自動保存するツール",
    add_completion=False,
)
logger = logging.getLogger(__name__)


def _setup_logging(verbose: bool) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )


@app.command()
def download(
    plan_id: int = typer.Argument(..., help="FantiaのバックナンバープランID（URLの plan= 以降の数字）"),
    drive_folder_id: str = typer.Argument(..., help="保存先のGoogle DriveフォルダID"),
    start_month: str = typer.Argument(..., help="取得開始月（YYYYMM形式、例: 202401）"),
    end_month: str = typer.Option(None, "--end-month", "-e", help="取得終了月（YYYYMM形式）。省略時は当月まで"),
    credentials: str = typer.Option(
        "credentials.json",
        "--credentials", "-c",
        help="credentials.jsonのパス",
    ),
    relogin: bool = typer.Option(False, "--relogin", help="保存済みCookieを無視して再ログインする"),
    verbose: bool = typer.Option(False, "--verbose", "-v", help="詳細ログを表示"),
) -> None:
    """FantiaバックナンバーをGoogle Driveにダウンロードします。

    プランID:   https://fantia.jp/fanclubs/XXXXX/backnumbers?plan=[ここの数字]
    フォルダID: https://drive.google.com/drive/folders/[ここの文字列]
    """
    _setup_logging(verbose)

    # --- 月フォーマット検証 ---
    import re
    if not re.fullmatch(r"\d{6}", start_month):
        typer.echo("エラー: start_month は YYYYMM 形式で指定してください（例: 202401）", err=True)
        raise typer.Exit(1)
    if end_month and not re.fullmatch(r"\d{6}", end_month):
        typer.echo("エラー: --end-month は YYYYMM 形式で指定してください（例: 202412）", err=True)
        raise typer.Exit(1)

    # --- Fantia 認証 ---
    typer.echo("Fantia: 認証中...")
    try:
        session = get_fantia_session(force_relogin=relogin)
    except RuntimeError as e:
        typer.echo(f"エラー: {e}", err=True)
        raise typer.Exit(1)

    if not verify_session(session):
        typer.echo(
            "エラー: Cookieが期限切れの可能性があります。"
            "--relogin オプションを付けて再実行してください。",
            err=True,
        )
        raise typer.Exit(1)
    inject_csrf_token(session)
    typer.echo("Fantia: 認証OK")

    # --- Google Drive 認証 ---
    typer.echo("Google Drive: 認証中（初回はブラウザが開きます）...")
    try:
        creds = authenticate(credentials)
    except FileNotFoundError as e:
        typer.echo(f"エラー: {e}", err=True)
        raise typer.Exit(1)
    typer.echo("Google Drive: 認証OK")

    # --- バックナンバー取得 ---
    end_label = end_month or "当月"
    typer.echo(f"\nプラン {plan_id} のバックナンバーを取得中（{start_month} 〜 {end_label}）...")
    try:
        posts = get_backnumber_posts(session, plan_id, start_month, end_month)
    except ValueError as e:
        typer.echo(f"エラー: {e}", err=True)
        raise typer.Exit(1)
    typer.echo(f"{len(posts)} ヶ月分のコンテンツを検出")

    total_uploaded = 0
    total_skipped = 0
    total_errors = 0

    with tempfile.TemporaryDirectory() as tmpdir:
        for post in posts:
            if not post.images:
                continue

            # 月ごとのサブフォルダを取得または作成（例: "202407"）
            subfolder_id = get_or_create_folder(creds, drive_folder_id, post.title)
            uploaded: set[str] = list_uploaded_filenames(creds, subfolder_id)

            typer.echo(f"  [{post.id}] {post.title}  ({len(post.images)} 枚、既存: {len(uploaded)} 件)")

            for image in post.images:
                if image.filename in uploaded:
                    logger.debug("Skip (already uploaded): %s", image.filename)
                    total_skipped += 1
                    continue

                local_path = str(Path(tmpdir) / image.filename)
                try:
                    download_image(session, image, local_path)
                    upload_file(creds, local_path, subfolder_id)
                    uploaded.add(image.filename)
                    total_uploaded += 1
                    typer.echo(f"    ✓ {image.filename}")
                except Exception as e:
                    logger.error("Failed to process %s: %s", image.filename, e)
                    total_errors += 1

    typer.echo(
        f"\n完了: {total_uploaded} 枚アップロード "
        f"/ {total_skipped} 枚スキップ "
        f"/ {total_errors} 件エラー"
    )


if __name__ == "__main__":
    app()
