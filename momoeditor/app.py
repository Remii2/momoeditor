"""momoeditor の起動。2つ目を起動したときは、1つ目の窓でファイルを開く。"""

import ctypes
import getpass
import json
import os
import sys
import traceback

from PySide6.QtCore import QByteArray
from PySide6.QtGui import QFontDatabase, QIcon
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication

from . import APP_NAME, __version__
from .theme import UI_FONTS

RESOURCES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "resources")


def _server_name():
    try:
        user = getpass.getuser()
    except Exception:
        user = "user"
    return "{}-{}".format(APP_NAME, "".join(ch for ch in user if ch.isalnum()) or "user")


def _send_to_running(paths):
    """もう起動していれば、そちらにファイルを渡して True を返す。"""
    sock = QLocalSocket()
    sock.connectToServer(_server_name())
    if not sock.waitForConnected(400):
        return False
    if sys.platform == "win32":
        try:  # 1つ目の窓が前に出られるように許可する
            ctypes.windll.user32.AllowSetForegroundWindow(-1)
        except Exception:
            pass
    sock.write(QByteArray(json.dumps(paths).encode("utf-8")))
    sock.flush()
    sock.waitForBytesWritten(1000)
    sock.disconnectFromServer()
    return True


def _listen(window):
    server = QLocalServer(window)
    name = _server_name()
    if not server.listen(name):
        QLocalServer.removeServer(name)
        server.listen(name)

    def on_conn():
        sock = server.nextPendingConnection()

        def read():
            raw = bytes(sock.readAll())
            buf.extend(raw)

        buf = bytearray()
        sock.readyRead.connect(read)

        def done():
            try:
                paths = json.loads(bytes(buf).decode("utf-8") or "[]")
            except ValueError:
                paths = []
            window.open_paths_from_other_instance([p for p in paths if isinstance(p, str)])
            sock.deleteLater()

        sock.disconnected.connect(done)

    server.newConnection.connect(on_conn)
    return server


def _pick_font(names):
    have = set(QFontDatabase.families())
    for n in names:
        if n in have:
            return n
    return QApplication.font().family()


def _log_crash(exc_type, exc, tb):
    try:
        from .session import data_dir
        with open(os.path.join(data_dir(), "error.log"), "a", encoding="utf-8") as f:
            f.write("".join(traceback.format_exception(exc_type, exc, tb)) + "\n")
    except Exception:
        pass
    sys.__excepthook__(exc_type, exc, tb)


def main():
    sys.excepthook = _log_crash
    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("momoeditor.app")
        except Exception:
            pass

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName("")
    app.setApplicationVersion(__version__)
    app.setWindowIcon(QIcon(os.path.join(RESOURCES, "icon.ico")))

    files = [os.path.abspath(a) for a in sys.argv[1:] if not a.startswith("-")]
    if _send_to_running(files):
        return 0

    from .mainwindow import MainWindow
    ui_font = _pick_font(UI_FONTS)
    f = app.font()
    f.setFamily(ui_font)
    f.setPointSize(10)
    app.setFont(f)

    window = MainWindow(RESOURCES, ui_font, files)
    _listen(window)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
