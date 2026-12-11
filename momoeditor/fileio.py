"""ファイルの読み書き(文字コードと改行コードの判定つき)。"""

import os
import tempfile

ENCODINGS = {
    "utf-8": "UTF-8",
    "utf-8-bom": "UTF-8 (BOM付き)",
    "cp932": "Shift_JIS",
    "utf-16-le": "UTF-16 LE",
    "utf-16-be": "UTF-16 BE",
}
_CODECS = {"utf-8": "utf-8", "utf-8-bom": "utf-8-sig", "cp932": "cp932",
           "utf-16-le": "utf-16-le", "utf-16-be": "utf-16-be"}
_BOMS = {"utf-16-le": b"\xff\xfe", "utf-16-be": b"\xfe\xff"}
EOLS = {"CRLF": "CRLF (Windows)", "LF": "LF (Mac / Linux)"}
MAX_SIZE = 50 * 1024 * 1024


class FileError(Exception):
    """ユーザーに見せるためのエラー。"""


def read_text(path):
    """ファイルを読み、(本文, 文字コード, 改行コード, 更新時刻) を返す。"""
    try:
        size = os.path.getsize(path)
        if size > MAX_SIZE:
            raise FileError("ファイルが大きすぎます(50 MB まで開けます)")
        with open(path, "rb") as f:
            data = f.read()
        mtime = os.path.getmtime(path)
    except FileError:
        raise
    except OSError as e:
        raise FileError("開けませんでした: {}".format(e.strerror or e)) from e

    if data.startswith(b"\xef\xbb\xbf"):
        enc, text = "utf-8-bom", data[3:].decode("utf-8", errors="replace")
    elif data.startswith(b"\xff\xfe"):  # Windows のメモ帳の「Unicode」
        enc, text = "utf-16-le", data[2:].decode("utf-16-le", errors="replace")
    elif data.startswith(b"\xfe\xff"):
        enc, text = "utf-16-be", data[2:].decode("utf-16-be", errors="replace")
    else:
        if b"\x00" in data[:8192]:
            raise FileError("テキストファイルではないようです")
        try:
            text, enc = data.decode("utf-8"), "utf-8"
        except UnicodeDecodeError:
            try:
                text, enc = data.decode("cp932"), "cp932"
            except UnicodeDecodeError:
                text, enc = data.decode("utf-8", errors="replace"), "utf-8"

    if "\r\n" in text:
        eol = "CRLF"
    elif "\n" in text:
        eol = "LF"
    else:
        eol = "CRLF"
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return text, enc, eol, mtime


def write_text(path, text, enc, eol):
    """ファイルに書き、更新時刻を返す。途中で失敗しても元のファイルを壊さない。"""
    data = text.replace("\n", "\r\n") if eol == "CRLF" else text
    try:
        raw = _BOMS.get(enc, b"") + data.encode(_CODECS.get(enc, "utf-8"))
    except UnicodeEncodeError as e:
        raise FileError("{} では保存できない文字があります。文字コードを UTF-8 に変えてください".format(
            ENCODINGS.get(enc, enc))) from e

    folder = os.path.dirname(os.path.abspath(path)) or "."
    try:
        fd, tmp = tempfile.mkstemp(prefix=".momo-", suffix=".tmp", dir=folder)
    except OSError:
        fd, tmp = None, None
    try:
        if fd is not None:
            with os.fdopen(fd, "wb") as f:
                f.write(raw)
            try:
                os.replace(tmp, path)
                tmp = None
            except PermissionError:
                # ほかのアプリが開いていて置き換えられないときは、直接書く
                with open(path, "wb") as f:
                    f.write(raw)
        else:
            with open(path, "wb") as f:
                f.write(raw)
        return os.path.getmtime(path)
    except OSError as e:
        raise FileError("保存できませんでした: {}".format(e.strerror or e)) from e
    finally:
        if tmp and os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass
