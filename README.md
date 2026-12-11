# 🍑 momoeditor

ももいろの、かわいいテキストエディタ。
ふんわりしたガラスのような見た目で、プログラムも普段のメモも書けます。

## できること

- **タブ**で複数のファイルを同時に開ける(ドラッグで並べ替え、真ん中クリックで閉じる)
- **行番号**と、今いる行のハイライト
- **プログラムの色分け**: Python / JavaScript・TypeScript / C・C++・C#・Java / Go / Rust / HTML・XML / PHP / CSS / JSON / Markdown / SQL / 設定ファイル (INI・YAML・TOML) / シェル・バッチ・PowerShell
- **検索と置換**(大文字小文字の区別、単語単位、正規表現)
- **ファイル一覧**(フォルダを開いて左側に表示)と**最近のファイル**
- **自動保存**(オン/オフ)
- **前回の続きから**: 閉じたときに開いていたタブを、保存していない内容ごと元に戻す
- ほかのアプリでファイルが変更されたら、自動で読み込み直す
- 文字コード (UTF-8 / UTF-8 BOM付き / Shift_JIS) と改行コード (CRLF / LF) の自動判定と切り替え
- 自動インデント、Tab / Shift+Tab での字下げ、コメントの切り替え、行の移動・コピー
- ライトモード(ピンク)とダークモード(夜のもも)
- Windows 11 では、窓の後ろがすりガラスのように透けます

## インストール

1. [Releases](../../releases) ページから `momoeditor-setup-<バージョン>.exe` をダウンロードします。
2. ダブルクリックしてインストールします。管理者の権限は要りません。

> **「Windows によって PC が保護されました」と出たら**
> 個人で作ったアプリなので、Windows がまだ知らないアプリとして警告を出します。
> 「詳細情報」→「実行」を押すとインストールできます。

## ショートカット

| キー | できること |
| --- | --- |
| Ctrl+N / Ctrl+T | 新しいタブ |
| Ctrl+O | ファイルを開く |
| Ctrl+K → Ctrl+O | フォルダを開く |
| Ctrl+S / Ctrl+Shift+S | 保存 / 名前を付けて保存 |
| Ctrl+W | タブを閉じる |
| Ctrl+Shift+T | 閉じたタブを開き直す |
| Ctrl+Tab / Ctrl+Shift+Tab | タブの切り替え |
| Ctrl+F / Ctrl+H | 検索 / 置換 |
| F3 / Shift+F3 | 次 / 前を検索 |
| Ctrl+G | 行へ移動 |
| Ctrl+/ | コメントの切り替え |
| Alt+↑ / Alt+↓ | 行を上下に移動 |
| Shift+Alt+↓ | 行を下にコピー |
| Ctrl+B | ファイル一覧の表示 / 非表示 |
| Alt+Z | 右端で折り返す |
| Ctrl+ホイール / Ctrl++ / Ctrl+- / Ctrl+0 | 文字の大きさ |

## ソースから動かす

Python 3.10 以上が必要です。

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python -m momoeditor
```

## テスト

```powershell
.venv\Scripts\python tests\run_tests.py
```

ファイルの読み書き、色分け、編集の操作、タブ、保存、前回の続きなど、56 項目を自動で確かめます。

## インストーラーを作る

```powershell
.venv\Scripts\pip install pyinstaller
.\build.ps1
```

[Inno Setup 6](https://jrsoftware.org/isinfo.php) が入っていれば、`dist\momoeditor-setup-<バージョン>.exe` ができます。
GitHub に `v0.1.0` のようなタグを送ると、GitHub Actions が自動でインストーラーを作り、Releases ページに置きます。

## ライセンス

[MIT License](LICENSE)

画面には [Qt for Python (PySide6)](https://doc.qt.io/qtforpython/) を使っています (LGPLv3)。
