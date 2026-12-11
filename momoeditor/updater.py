"""アップデートの確認と、新しいインストーラーのダウンロード・実行。

GitHub の Releases に新しいバージョンがあるかを調べ、あればインストーラーを
ダウンロードして、GitHub が公開している SHA-256 と一致するか確かめてから実行する。
インストーラーは同じ場所に上書きするので、古いバージョンは残らない。
"""

import hashlib
import json
import os
import re
import sys

from PySide6.QtCore import QObject, QProcess, QStandardPaths, QUrl, Signal
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

REPO = "Remii2/momoeditor"
LATEST_URL = "https://api.github.com/repos/{}/releases/latest".format(REPO)
RELEASES_PAGE = "https://github.com/{}/releases".format(REPO)
ASSET_PATTERN = re.compile(r"^momoeditor-setup-[\w.\-]+\.exe$", re.IGNORECASE)


def parse_version(text):
    """'v0.2.10' -> (0, 2, 10)。読めない部分は無視する。"""
    nums = []
    for part in str(text).strip().lstrip("vV").split("."):
        m = re.match(r"\d+", part)
        if not m:
            break
        nums.append(int(m.group(0)))
    return tuple(nums) or (0,)


def is_newer(latest, current):
    a, b = list(parse_version(latest)), list(parse_version(current))
    n = max(len(a), len(b))
    return a + [0] * (n - len(a)) > b + [0] * (n - len(b))


def release_info(data):
    """GitHub の Releases API の返事から、必要なところだけ取り出す。使えなければ None。"""
    if not isinstance(data, dict) or data.get("draft") or data.get("prerelease"):
        return None
    tag = data.get("tag_name") or ""
    for asset in data.get("assets") or []:
        name = asset.get("name") or ""
        if ASSET_PATTERN.match(name):
            digest = asset.get("digest") or ""
            return {
                "version": tag.lstrip("vV"),
                "notes": (data.get("body") or "").strip(),
                "page": data.get("html_url") or RELEASES_PAGE,
                "name": name,
                "url": asset.get("browser_download_url") or "",
                "size": int(asset.get("size") or 0),
                "sha256": digest[7:].lower() if digest.lower().startswith("sha256:") else "",
            }
    return None


def download_folder():
    return os.path.join(QStandardPaths.writableLocation(QStandardPaths.TempLocation), "momoeditor-update")


def cleanup_downloads():
    """前回の更新でダウンロードしたインストーラーを片付ける (使い中なら次の機会に)。"""
    folder = download_folder()
    if not os.path.isdir(folder):
        return
    for name in os.listdir(folder):
        try:
            os.remove(os.path.join(folder, name))
        except OSError:
            pass
    try:
        os.rmdir(folder)
    except OSError:
        pass


def is_installed_app():
    """インストーラーで入れたアプリとして動いているか (ソースから動かしているときは False)。"""
    if not getattr(sys, "frozen", False):
        return False
    return os.path.exists(os.path.join(os.path.dirname(sys.executable), "unins000.exe"))


class Updater(QObject):
    checked = Signal(object)         # 新しいバージョンの情報 (なければ None)
    check_failed = Signal(str)
    progress = Signal(int, int)      # 受け取ったバイト数, 全体
    downloaded = Signal(str)         # インストーラーの場所
    download_failed = Signal(str)

    def __init__(self, current_version, parent=None, latest_url=None):
        super().__init__(parent)
        self.current = current_version
        # テストのときだけ、問い合わせ先を差し替えられる
        self.latest_url = latest_url or os.environ.get("MOMO_UPDATE_URL") or LATEST_URL
        self.net = QNetworkAccessManager(self)
        self._reply = None
        self._file = None
        self._hash = None
        self._info = None
        self._path = None

    def _request(self, url, accept):
        req = QNetworkRequest(QUrl(url))
        req.setRawHeader(b"User-Agent", "momoeditor/{}".format(self.current).encode())
        req.setRawHeader(b"Accept", accept.encode())
        req.setAttribute(QNetworkRequest.RedirectPolicyAttribute,
                         QNetworkRequest.NoLessSafeRedirectPolicy)
        req.setTransferTimeout(30000)
        return req

    # ---------- 確認 ----------
    def check(self):
        reply = self.net.get(self._request(self.latest_url, "application/vnd.github+json"))
        reply.finished.connect(lambda r=reply: self._checked(r))

    def _checked(self, reply):
        reply.deleteLater()
        if reply.error() != QNetworkReply.NoError:
            self.check_failed.emit(reply.errorString())
            return
        try:
            data = json.loads(bytes(reply.readAll()).decode("utf-8"))
        except ValueError:
            self.check_failed.emit("返事が読めませんでした")
            return
        info = release_info(data)
        if info and info["url"] and is_newer(info["version"], self.current):
            self.checked.emit(info)
        else:
            self.checked.emit(None)

    # ---------- ダウンロード ----------
    def download(self, info):
        if self._reply is not None:
            return
        folder = download_folder()
        os.makedirs(folder, exist_ok=True)
        self._info = info
        self._path = os.path.join(folder, os.path.basename(info["name"]))
        try:
            self._file = open(self._path + ".part", "wb")
        except OSError as e:
            self.download_failed.emit(str(e))
            return
        self._hash = hashlib.sha256()
        self._cancelled = False
        self._reply = self.net.get(self._request(info["url"], "application/octet-stream"))
        self._reply.readyRead.connect(self._read)
        self._reply.downloadProgress.connect(lambda a, b: self.progress.emit(int(a), int(b)))
        self._reply.finished.connect(self._done)

    def cancel(self):
        """ダウンロードをやめる (窓を閉じるときなど)。エラーとしては知らせない。"""
        if self._reply is not None:
            self._cancelled = True
            self._reply.abort()

    def _read(self):
        chunk = bytes(self._reply.readAll())
        self._hash.update(chunk)
        self._file.write(chunk)

    def _done(self):
        reply, self._reply = self._reply, None
        self._read_rest(reply)
        self._file.close()
        reply.deleteLater()
        part = self._path + ".part"
        error = None
        if self._cancelled:
            try:
                os.remove(part)
            except OSError:
                pass
            return
        if reply.error() != QNetworkReply.NoError:
            error = reply.errorString()
        elif self._info.get("sha256") and self._hash.hexdigest() != self._info["sha256"]:
            error = "ダウンロードしたファイルが壊れているか、本物ではありません"
        elif not self._info.get("sha256"):
            error = "インストーラーの指紋 (SHA-256) が公開されていないため、安全のため中止しました"
        if error:
            try:
                os.remove(part)
            except OSError:
                pass
            self.download_failed.emit(error)
            return
        try:
            os.replace(part, self._path)
        except OSError as e:
            self.download_failed.emit(str(e))
            return
        self.downloaded.emit(self._path)

    def _read_rest(self, reply):
        rest = bytes(reply.readAll())
        if rest:
            self._hash.update(rest)
            self._file.write(rest)

    # ---------- インストール ----------
    @staticmethod
    def install_args():
        # /SILENT: 進み具合だけ見せて、質問はしない。/UPDATE=1: 終わったら momoeditor を開き直す
        return ["/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/UPDATE=1"]

    @classmethod
    def start_installer(cls, path):
        ok, _pid = QProcess.startDetached(path, cls.install_args())
        return ok
