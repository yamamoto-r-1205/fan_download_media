# 2_fantia_downloader

Fantiaのバックナンバーページにある画像を、Google Driveへ自動アップロードするCLIツール。

## 動作条件

- Python 3.11+
- ChromeでFantiaにログイン済みであること
- Google Cloud ConsoleでDrive APIが有効になっていること
- `credentials.json` をGCPからダウンロード済みであること

## 初回セットアップ

```bash
# 仮想環境を作成・有効化
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate

# 依存パッケージをインストール
pip install -r requirements.txt
playwright install chromium

# credentials.jsonをこのディレクトリに置く
cp /path/to/downloaded/credentials.json .
```

### Fantia Cookie の取得

FantiaはPlaywrightによる自動ログインをブロックするため、Chromeの拡張機能でCookieを手動エクスポートします。

1. Chrome に [Cookie-Editor](https://chromewebstore.google.com/detail/cookie-editor/hlkenndednhfkekhgcdicdfddnkalmdm) をインストール
2. Chrome で Fantia にログインした状態で `https://fantia.jp` を開く
3. Cookie-Editor を開き「Export」→「Export as JSON」をクリック
4. コピーした内容を `fantia_cookies.json` というファイル名でこのディレクトリに保存

### Google Drive 認証

初回実行時にブラウザが自動で開きます。Googleアカウントでログインして許可すると `token.json` が生成され、以降は自動です。

## 使い方

`2_fantia_downloader/` ディレクトリ内で実行します。

```bash
# 基本実行（開始月〜当月まで全取得）
python3 run.py <プランID> <DriveフォルダID> <開始月>

# 例
python3 run.py 598363 1aBcDeFgHiJkLmNoPqRsTuVwXy 202407

# 終了月を指定
python3 run.py 598363 1aBcDeFgHiJkLmNoPqRsTuVwXy 202407 --end-month 202412

# 詳細ログあり
python3 run.py 598363 1aBcDeFgHiJkLmNoPqRsTuVwXy 202407 --verbose
```

## IDの調べ方

| 項目 | URLの場所 |
|------|---------|
| プランID | `https://fantia.jp/fanclubs/XXXXX/backnumbers?plan=[ここ]` |
| DriveフォルダID | `https://drive.google.com/drive/folders/[ここ]` |

## PC移行時の手順

新しいPCでセットアップする場合は以下の順番で行います。

### 1. リポジトリをクローン・セットアップ

```bash
git clone <リポジトリURL>
cd 2_fantia_downloader

python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
playwright install chromium
```

### 2. 認証ファイルを用意する

| ファイル | 入手方法 |
|---------|---------|
| `credentials.json` | GCP Console からダウンロード（または旧PCからコピー） |
| `token.json` | 旧PCからコピー（なければ初回実行時に自動生成） |
| `fantia_cookies.json` | **新PCのChromeでエクスポートし直す**（Cookie は PC/ブラウザに紐づかないためコピーも可だが、期限切れなら再エクスポートが必要） |

### 3. 動作確認

```bash
python3 run.py <プランID> <DriveフォルダID> <開始月> --verbose
```

### Cookie が期限切れになったら

エラーが出て `--relogin` を勧めるメッセージが出た場合は、Cookie-Editor で再エクスポートして `fantia_cookies.json` を上書きしてください。

```bash
# fantia_cookies.json を上書き後、そのまま再実行するだけ
python3 run.py <プランID> <DriveフォルダID> <開始月>
```

## Git 管理について

以下のファイルは `.gitignore` に追加して Git に含めないようにしてください。

```
fantia_cookies.json   # Fantia ログイン Cookie（個人情報）
credentials.json      # GCP OAuth クライアント情報
token.json            # Google Drive アクセストークン
.venv/                # 仮想環境
```

## テスト実行

```bash
pip install -r requirements-dev.txt
pytest tests/ -v --cov=. --cov-report=term-missing
```
