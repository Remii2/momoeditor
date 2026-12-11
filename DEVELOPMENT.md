# 開発メモ

momoeditor を開発するときの手順です。

## ソースから動かす

Python 3.10 以上が必要です。

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python -m momoeditor
```

`起動.bat` をダブルクリックしても、同じように起動できます。

## テスト

```powershell
.venv\Scripts\python tests\run_tests.py
```

ファイルの読み書き、色分け、編集の操作、タブ、保存、前回の続きなど、61 項目を自動で確かめます。

## インストーラーを作る

```powershell
.venv\Scripts\pip install pyinstaller
.\build.ps1
```

[Inno Setup 6](https://jrsoftware.org/isinfo.php) が入っていれば、`dist\momoeditor-setup-<バージョン>.exe` ができます。

## 新しいバージョンを公開する

1. `momoeditor/__init__.py` の `__version__` を上げる (例: `0.1.1`)
2. テストを動かして、すべて成功することを確かめる
3. コミットして GitHub に送る
4. `v0.1.1` のようなタグを付けて送る

```powershell
git tag -a v0.1.1 -m "momoeditor 0.1.1"
git push origin v0.1.1
```

GitHub Actions が自動でインストーラーを作り、Releases ページに置きます。

## アイコンを描き直す

```powershell
.venv\Scripts\python tools\make_icon.py
```
