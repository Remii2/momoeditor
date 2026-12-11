"""設定と、前回開いていたタブの保存・読み込み。"""

import json
import os
import tempfile

from PySide6.QtCore import QStandardPaths

DEFAULT_SETTINGS = {
    "theme": "light",
    "font": "mono",
    "font_size": 12.0,
    "wrap": True,
    "autosave": False,
    "tab_size": 4,
    "sidebar": True,
    "glass": "normal",
    "update_check": True,
    "last_update_check": 0,
    "skip_version": "",
}


def data_dir():
    path = QStandardPaths.writableLocation(QStandardPaths.AppDataLocation)
    os.makedirs(path, exist_ok=True)
    return path


def session_path():
    return os.path.join(data_dir(), "session.json")


def load():
    try:
        with open(session_path(), encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            return data
    except (OSError, ValueError):
        pass
    return {}


def save(data):
    path = session_path()
    fd, tmp = tempfile.mkstemp(prefix=".session-", dir=os.path.dirname(path))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        os.replace(tmp, path)
    except OSError:
        try:
            os.remove(tmp)
        except OSError:
            pass
