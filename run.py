"""Entry point for fantia_downloader CLI."""
import sys
from pathlib import Path

# このスクリプト自身のディレクトリをパスに追加してインポートを解決する
sys.path.insert(0, str(Path(__file__).parent))

from cli import app  # noqa: E402

if __name__ == "__main__":
    app()
