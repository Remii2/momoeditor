"""momoeditor のメイン画面。"""

import os
import subprocess
import sys
import time

from PySide6.QtCore import QByteArray, QEvent, QFileSystemWatcher, QPoint, Qt, QTimer, QUrl
from PySide6.QtGui import (QAction, QActionGroup, QDesktopServices, QFont, QIcon, QKeySequence,
                           QPixmap)
from PySide6.QtWidgets import (QApplication, QFileDialog, QHBoxLayout, QInputDialog, QLabel,
                               QMainWindow, QMenu, QMessageBox, QPushButton, QSplitter,
                               QStackedWidget, QTabBar, QToolButton, QVBoxLayout, QWidget)

from . import __version__, session
from .editor import CodeEditor
from .fileio import ENCODINGS, EOLS, FileError, read_text, write_text
from .glass import Backdrop, GlassPanel, Toast, apply_backdrop, backdrop_supported
from .highlighter import LANGS, detect_lang
from .panels import FindBar, PathBar, Sidebar, Welcome, chip
from .theme import (DEFAULT_GLASS, EDITOR_FONTS, GLASS_LEVELS, LOGO_FONTS, THEMES, stylesheet,
                    with_glass)
from .updater import Updater, cleanup_downloads, is_installed_app

MAX_RECENT = 15
BIG_CHARS = 1_500_000
BIG_LINES = 20_000
UPDATE_INTERVAL = 6 * 60 * 60  # 自動のアップデート確認は 6 時間に 1 回まで


def make_menu(title="", parent=None):
    m = QMenu(title, parent)
    m.setAttribute(Qt.WA_TranslucentBackground)
    m.setWindowFlags(m.windowFlags() | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
    return m


class Tab:
    """開いているファイル1つ分。"""

    def __init__(self, editor, path=None, encoding="utf-8", eol="CRLF", mtime=None, title=None):
        self.editor = editor
        self.path = path
        self.encoding = encoding
        self.eol = eol
        self.mtime = mtime
        self.title = title

    @property
    def name(self):
        return os.path.basename(self.path) if self.path else (self.title or "無題")

    @property
    def modified(self):
        return self.editor.document().isModified()


class MainWindow(QMainWindow):
    def __init__(self, resources, ui_font, files=()):
        super().__init__()
        self.resources = resources
        self.ui_font = ui_font
        data = session.load()
        self.settings = dict(session.DEFAULT_SETTINGS)
        self.settings.update(data.get("settings", {}))
        self.recent = [p for p in data.get("recent", []) if isinstance(p, str)]
        self.closed_paths = []
        self.tabs = []
        self.untitled_counter = 0
        self.theme = self._make_theme()
        self.translucent = backdrop_supported()
        self._backdrop_applied = False

        self.setWindowTitle("momoeditor")
        self.setWindowIcon(QIcon(os.path.join(resources, "icon.ico")))
        self.setAcceptDrops(True)
        if self.translucent:
            self.setAttribute(Qt.WA_TranslucentBackground)

        self._build_ui()
        self._build_actions()
        self.watcher = QFileSystemWatcher(self)
        self.watcher.fileChanged.connect(self._file_changed_outside)

        self.session_timer = QTimer(self, singleShot=True, interval=1500, timeout=self.save_session)
        self.autosave_timer = QTimer(self, singleShot=True, interval=1200, timeout=self.autosave)
        # 検索バーを開いたまま打っているときは、打ち終わってから一致を探し直す
        self.find_timer = QTimer(self, singleShot=True, interval=180, timeout=self._find_changed)

        self.updater = Updater(__version__, self)
        self.updater.checked.connect(self._update_checked)
        self.updater.check_failed.connect(self._update_check_failed)
        self.updater.progress.connect(self._update_progress)
        self.updater.downloaded.connect(self._update_downloaded)
        self.updater.download_failed.connect(self._update_download_failed)
        self.update_info = None
        self._manual_check = False

        self.apply_theme()
        self._restore(data)
        for f in files:
            self.open_path(f)
        self._update_empty()
        QApplication.instance().applicationStateChanged.connect(self._app_state_changed)
        QTimer.singleShot(3000, self._auto_check_update)
        QTimer.singleShot(15000, cleanup_downloads)

    # =========================================================
    # 画面づくり
    # =========================================================
    def _build_ui(self):
        self.backdrop = Backdrop(self.theme)
        self.setCentralWidget(self.backdrop)
        root = QVBoxLayout(self.backdrop)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(10)

        # --- 上のバー ---
        self.top = GlassPanel(self.theme, radius=24)
        top = QHBoxLayout(self.top)
        top.setContentsMargins(14, 6, 8, 6)
        top.setSpacing(6)
        logo_icon = QLabel()
        pm = QPixmap(os.path.join(self.resources, "icon.png"))
        dpr = self.devicePixelRatioF()
        pm = pm.scaled(int(28 * dpr), int(28 * dpr), Qt.KeepAspectRatio, Qt.SmoothTransformation)
        pm.setDevicePixelRatio(dpr)
        logo_icon.setPixmap(pm)
        self.logo = QLabel()
        lf = QFont()
        lf.setFamilies(LOGO_FONTS)
        lf.setPointSize(14)
        lf.setBold(True)
        self.logo.setFont(lf)
        top.addWidget(logo_icon)
        top.addWidget(self.logo)
        top.addSpacing(8)

        self.tabbar = QTabBar()
        self.tabbar.setTabsClosable(True)
        self.tabbar.setMovable(True)
        self.tabbar.setExpanding(False)
        self.tabbar.setDocumentMode(True)
        self.tabbar.setElideMode(Qt.ElideNone)
        self.tabbar.setUsesScrollButtons(True)
        self.tabbar.setDrawBase(False)
        self.tabbar.setFocusPolicy(Qt.NoFocus)
        self.tabbar.currentChanged.connect(self._tab_changed)
        self.tabbar.tabCloseRequested.connect(self.close_tab)
        self.tabbar.tabMoved.connect(self._tab_moved)
        self.tabbar.installEventFilter(self)
        self.tabbar.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tabbar.customContextMenuRequested.connect(self._tab_menu)
        tab_holder = QWidget()
        th = QHBoxLayout(tab_holder)
        th.setContentsMargins(0, 0, 0, 0)
        th.setSpacing(0)
        th.addWidget(self.tabbar, 1)
        th.addStretch(0)
        top.addWidget(tab_holder, 1)

        self.btn_new = chip("＋", "新しいタブ (Ctrl+N)")
        self.btn_new.clicked.connect(lambda: self.new_tab())
        top.addWidget(self.btn_new)
        top.addSpacing(10)
        self.btn_open = chip("📂 開く", "ファイルを開く (Ctrl+O)")
        self.btn_save = chip("💾 保存", "保存 (Ctrl+S)")
        self.btn_find = chip("🔍", "検索 (Ctrl+F)")
        self.btn_side = chip("📁", "ファイル一覧 (Ctrl+B)", checkable=True)
        self.btn_theme = chip("🌙", "ライト / ダーク切り替え")
        self.btn_glass = chip("💧 透明度", "ガラスの透明度を選ぶ")
        self.btn_glass.setPopupMode(QToolButton.InstantPopup)
        self.btn_menu = chip("☰", "メニュー")
        self.btn_open.clicked.connect(self.open_dialog)
        self.btn_save.clicked.connect(lambda: self.save())
        self.btn_find.clicked.connect(lambda: self.open_find(False))
        self.btn_side.toggled.connect(self.set_sidebar_visible)
        self.btn_theme.clicked.connect(self.toggle_theme)
        for b in (self.btn_open, self.btn_save, self.btn_find, self.btn_side, self.btn_glass,
                  self.btn_theme, self.btn_menu):
            top.addWidget(b)
        root.addWidget(self.top)

        # --- まんなか ---
        self.splitter = QSplitter(Qt.Horizontal)
        self.splitter.setHandleWidth(10)
        self.splitter.setChildrenCollapsible(False)
        self.side_panel = GlassPanel(self.theme, radius=22)
        sl = QVBoxLayout(self.side_panel)
        sl.setContentsMargins(0, 0, 0, 0)
        self.sidebar = Sidebar()
        self.sidebar.open_file.connect(self.open_path)
        self.sidebar.open_folder_requested.connect(self.open_folder_dialog)
        self.sidebar.close_folder_requested.connect(self.close_folder)
        sl.addWidget(self.sidebar)
        self.side_panel.setMinimumWidth(180)

        self.editor_panel = GlassPanel(self.theme, radius=22, solid=True)
        el = QVBoxLayout(self.editor_panel)
        el.setContentsMargins(6, 8, 6, 8)
        el.setSpacing(0)
        self.pathbar = PathBar()
        self.pathbar.copy_requested.connect(lambda: self.copy_path())
        self.pathbar.reveal_requested.connect(lambda: self.reveal_in_explorer())
        el.addWidget(self.pathbar)
        self.stack = QStackedWidget()
        self.welcome = Welcome(os.path.join(self.resources, "icon-512.png"), LOGO_FONTS, __version__)
        self.welcome.new_clicked.connect(lambda: self.new_tab())
        self.welcome.open_clicked.connect(self.open_dialog)
        self.welcome.folder_clicked.connect(self.open_folder_dialog)
        self.stack.addWidget(self.welcome)
        el.addWidget(self.stack)
        self.findbar = FindBar(self.theme, self.editor_panel)
        self.findbar.hide()
        self.findbar.changed.connect(self._find_changed)
        self.findbar.next_requested.connect(self.find_next)
        self.findbar.replace_requested.connect(self.replace_one)
        self.findbar.replace_all_requested.connect(self.replace_all)
        self.findbar.closed.connect(self.close_find)
        self.editor_panel.installEventFilter(self)

        self.splitter.addWidget(self.side_panel)
        self.splitter.addWidget(self.editor_panel)
        self.splitter.setStretchFactor(0, 0)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setSizes([250, 900])
        root.addWidget(self.splitter, 1)

        # --- 下のステータスバー ---
        self.status = GlassPanel(self.theme, radius=18)
        st = QHBoxLayout(self.status)
        st.setContentsMargins(14, 3, 8, 3)
        st.setSpacing(2)
        self.st_pos = QLabel("")
        self.st_chars = QLabel("")
        self.st_chars.setObjectName("soft")
        st.addWidget(self.st_pos)
        st.addSpacing(12)
        st.addWidget(self.st_chars)
        st.addStretch(1)
        self.st_lang = self._flat("", "言語を選ぶ")
        self.st_enc = self._flat("", "文字コード")
        self.st_eol = self._flat("", "改行コード")
        self.st_wrap = self._flat("", "折り返し (Alt+Z)")
        self.st_auto = self._flat("", "自動保存")
        self.st_zoom = self._flat("", "文字の大きさ (クリックで元に戻す)")
        self.st_update = QPushButton("")
        self.st_update.setObjectName("pop")
        self.st_update.setCursor(Qt.PointingHandCursor)
        self.st_update.setFocusPolicy(Qt.NoFocus)
        self.st_update.setStyleSheet("QPushButton#pop { padding: 2px 12px; min-height: 16px; border-radius: 11px; }")
        self.st_update.clicked.connect(self._update_clicked)
        self.st_update.hide()
        st.addWidget(self.st_update)
        st.addSpacing(6)
        self.st_lang.clicked.connect(self._lang_menu)
        self.st_enc.clicked.connect(self._encoding_menu)
        self.st_eol.clicked.connect(self._eol_menu)
        self.st_wrap.clicked.connect(self.toggle_wrap)
        self.st_auto.clicked.connect(self.toggle_autosave)
        self.st_zoom.clicked.connect(lambda: self.zoom(0))
        for b in (self.st_lang, self.st_enc, self.st_eol, self.st_wrap, self.st_auto, self.st_zoom):
            st.addWidget(b)
        root.addWidget(self.status)

        self.toast = Toast(self.backdrop)

    def _flat(self, text, tip):
        b = QPushButton(text)
        b.setObjectName("flat")
        b.setToolTip(tip)
        b.setCursor(Qt.PointingHandCursor)
        b.setFocusPolicy(Qt.NoFocus)
        return b

    def _act(self, text, slot, shortcut=None, checkable=False):
        a = QAction(text, self)
        if shortcut:
            if isinstance(shortcut, (list, tuple)):
                a.setShortcuts([QKeySequence(s) for s in shortcut])
            else:
                a.setShortcut(QKeySequence(shortcut))
            a.setShortcutContext(Qt.WindowShortcut)
        a.setCheckable(checkable)
        a.triggered.connect(slot)
        self.addAction(a)
        return a

    def _build_actions(self):
        A = self._act
        self.a_new = A("新しいタブ", lambda: self.new_tab(), ["Ctrl+N", "Ctrl+T"])
        self.a_open = A("ファイルを開く…", self.open_dialog, "Ctrl+O")
        self.a_folder = A("フォルダを開く…", self.open_folder_dialog, "Ctrl+K, Ctrl+O")
        self.a_close_folder = A("フォルダを閉じる", self.close_folder, "Ctrl+K, F")
        self.a_save = A("保存", lambda: self.save(), "Ctrl+S")
        self.a_save_as = A("名前を付けて保存…", lambda: self.save_as(), "Ctrl+Shift+S")
        self.a_save_all = A("すべて保存", self.save_all, "Ctrl+K, S")
        self.a_close = A("タブを閉じる", lambda: self.close_tab(self.tabbar.currentIndex()), ["Ctrl+W", "Ctrl+F4"])
        self.a_reopen = A("閉じたタブを開き直す", self.reopen_closed, "Ctrl+Shift+T")
        self.a_close_all = A("すべてのタブを閉じる", lambda: self.close_tabs(list(self.tabs)), "Ctrl+K, W")
        self.a_copy_path = A("ファイルのパスをコピー", lambda: self.copy_path(), "Ctrl+K, P")
        self.a_reveal = A("エクスプローラーで表示", lambda: self.reveal_in_explorer(), "Ctrl+K, R")
        self.a_check_update = A("アップデートを確認", lambda: self.check_update(manual=True))
        self.a_auto_update = A("起動時にアップデートを確認する", self.toggle_update_check, checkable=True)
        self.a_auto_update.setChecked(bool(self.settings.get("update_check", True)))
        self.a_next = A("次のタブ", lambda: self.cycle_tab(1), ["Ctrl+Tab", "Ctrl+PgDown"])
        self.a_prev = A("前のタブ", lambda: self.cycle_tab(-1), ["Ctrl+Shift+Tab", "Ctrl+PgUp"])
        self.a_quit = A("終了", self.close, "Ctrl+Q")

        self.a_find = A("検索", lambda: self.open_find(False), "Ctrl+F")
        self.a_replace = A("置換", lambda: self.open_find(True), "Ctrl+H")
        self.a_find_next = A("次を検索", lambda: self.find_next(False), "F3")
        self.a_find_prev = A("前を検索", lambda: self.find_next(True), "Shift+F3")
        self.a_esc = A("検索を閉じる", self.close_find, "Esc")
        self.a_goto = A("行へ移動…", self.go_to_line, "Ctrl+G")
        self.a_comment = A("コメントの切り替え", lambda: self._ed_call("toggle_comment"), "Ctrl+/")
        self.a_up = A("行を上へ移動", lambda: self._ed_call("move_lines", True), "Alt+Up")
        self.a_down = A("行を下へ移動", lambda: self._ed_call("move_lines", False), "Alt+Down")
        self.a_dup = A("行を下にコピー", lambda: self._ed_call("duplicate_lines"), "Shift+Alt+Down")

        self.a_side = A("ファイル一覧", lambda: self.btn_side.toggle(), "Ctrl+B")
        self.a_wrap = A("右端で折り返す", self.toggle_wrap, "Alt+Z", checkable=True)
        self.a_auto = A("自動保存", self.toggle_autosave, checkable=True)
        self.a_zoom_in = A("文字を大きく", lambda: self.zoom(1), ["Ctrl++", "Ctrl+=", "Ctrl+;"])
        self.a_zoom_out = A("文字を小さく", lambda: self.zoom(-1), "Ctrl+-")
        self.a_zoom_reset = A("文字の大きさを元に戻す", lambda: self.zoom(0), "Ctrl+0")
        self.a_theme = A("ダークモード", self.toggle_theme, checkable=True)

        menu = make_menu("", self)
        fm = make_menu("ファイル", menu)
        for a in (self.a_new, self.a_open, self.a_folder, self.a_close_folder, None, self.a_save, self.a_save_as,
                  self.a_save_all, None, self.a_close, self.a_close_all, self.a_reopen, None,
                  self.a_copy_path, self.a_reveal, None, self.a_quit):
            fm.addSeparator() if a is None else fm.addAction(a)
        em = make_menu("編集", menu)
        for a in (self.a_find, self.a_replace, self.a_find_next, self.a_find_prev, None, self.a_goto,
                  self.a_comment, self.a_up, self.a_down, self.a_dup):
            em.addSeparator() if a is None else em.addAction(a)
        vm = make_menu("表示", menu)
        for a in (self.a_side, self.a_wrap, self.a_theme, None, self.a_zoom_in, self.a_zoom_out,
                  self.a_zoom_reset):
            vm.addSeparator() if a is None else vm.addAction(a)
        font_menu = make_menu("エディタの文字", vm)
        grp = QActionGroup(self)
        for key, label in (("mono", "等幅 (BIZ UDゴシック)"), ("round", "まるもじ (HG丸ゴシック)")):
            a = QAction(label, self, checkable=True)
            a.setChecked(self.settings["font"] == key)
            a.triggered.connect(lambda _=False, k=key: self.set_font_kind(k))
            grp.addAction(a)
            font_menu.addAction(a)
        vm.addMenu(font_menu)
        glass_menu = make_menu("透明度", vm)
        self.glass_actions = {}
        grp3 = QActionGroup(self)
        for key, (label, _k, _kb) in GLASS_LEVELS.items():
            a = QAction(label, self, checkable=True)
            a.setChecked(self.settings.get("glass", DEFAULT_GLASS) == key)
            a.triggered.connect(lambda _=False, k=key: self.set_glass(k))
            grp3.addAction(a)
            glass_menu.addAction(a)
            self.glass_actions[key] = a
        vm.addMenu(glass_menu)
        # 上のバーの「💧 透明度」ボタンからも、同じ選択肢を選べる
        top_glass = make_menu("", self)
        for a in self.glass_actions.values():
            top_glass.addAction(a)
        self.btn_glass.setMenu(top_glass)
        tab_menu = make_menu("タブの幅", vm)
        grp2 = QActionGroup(self)
        for n in (2, 4, 8):
            a = QAction("スペース {} 個".format(n), self, checkable=True)
            a.setChecked(self.settings["tab_size"] == n)
            a.triggered.connect(lambda _=False, k=n: self.set_tab_size(k))
            grp2.addAction(a)
            tab_menu.addAction(a)
        vm.addMenu(tab_menu)
        sm = make_menu("保存", menu)
        sm.addAction(self.a_auto)
        menu.addMenu(fm)
        menu.addMenu(em)
        menu.addMenu(vm)
        menu.addMenu(sm)
        menu.addSeparator()
        menu.addAction(self.a_check_update)
        menu.addAction(self.a_auto_update)
        menu.addSeparator()
        about = QAction("momoeditor について", self)
        about.triggered.connect(self._about)
        menu.addAction(about)
        self.btn_menu.setMenu(menu)
        self.btn_menu.setPopupMode(QToolButton.InstantPopup)

    # =========================================================
    # 見た目
    # =========================================================
    def apply_theme(self):
        t = self.theme
        app = QApplication.instance()
        app.setStyleSheet(stylesheet(t, '"{}"'.format(self.ui_font), self.resources))
        for w in (self.backdrop, self.top, self.side_panel, self.editor_panel, self.status, self.findbar):
            w.set_theme(t)
        self.backdrop.translucent = self._backdrop_applied
        for tab in self.tabs:
            tab.editor.set_theme(t)
        self.toast.set_theme(t)
        self.welcome.set_accent(t.line_number_current)
        self.pathbar.set_color(t.line_number)
        self.logo.setText('<span style="color:{}">momo</span><span style="color:{}">editor</span>'.format(
            t.accent, t.ink))
        self.btn_theme.setText("☀" if t.dark else "🌙")
        self.a_theme.setChecked(t.dark)
        if self._backdrop_applied or self.isVisible():
            self._backdrop_applied = apply_backdrop(self, t.dark) and self.translucent
            self.backdrop.translucent = self._backdrop_applied
        self.update()

    def showEvent(self, event):
        super().showEvent(event)
        if not self._backdrop_applied:
            self._backdrop_applied = apply_backdrop(self, self.theme.dark) and self.translucent
            self.backdrop.translucent = self._backdrop_applied
            self.backdrop.update()

    def _make_theme(self):
        base = THEMES.get(self.settings.get("theme"), THEMES["light"])
        return with_glass(base, self.settings.get("glass", DEFAULT_GLASS))

    def toggle_theme(self):
        self.settings["theme"] = "light" if self.theme.dark else "dark"
        self.theme = self._make_theme()
        self.apply_theme()
        self._schedule_session()

    def set_glass(self, level):
        self.settings["glass"] = level if level in GLASS_LEVELS else DEFAULT_GLASS
        self.theme = self._make_theme()
        self.apply_theme()
        a = getattr(self, "glass_actions", {}).get(self.settings["glass"])
        if a and not a.isChecked():
            a.setChecked(True)
        self._schedule_session()

    def _editor_font(self):
        return EDITOR_FONTS.get(self.settings["font"], EDITOR_FONTS["mono"])

    def _apply_editor_settings(self, editor):
        editor.tab_size = self.settings["tab_size"]
        editor.set_editor_font(self._editor_font(), self.settings["font_size"])
        editor.set_wrap(self.settings["wrap"])

    def set_font_kind(self, kind):
        self.settings["font"] = kind
        for tab in self.tabs:
            self._apply_editor_settings(tab.editor)
        self._schedule_session()

    def set_tab_size(self, n):
        self.settings["tab_size"] = n
        for tab in self.tabs:
            tab.editor.set_tab_size(n)
        self._schedule_session()

    def zoom(self, step):
        size = self.settings["font_size"]
        size = 12.0 if step == 0 else max(7.0, min(40.0, size + step))
        self.settings["font_size"] = size
        for tab in self.tabs:
            tab.editor.set_editor_font(self._editor_font(), size)
        self._update_status()
        self._schedule_session()

    def toggle_wrap(self):
        self.settings["wrap"] = not self.settings["wrap"]
        for tab in self.tabs:
            tab.editor.set_wrap(self.settings["wrap"])
        self._update_status()
        self._schedule_session()

    def toggle_autosave(self):
        self.settings["autosave"] = not self.settings["autosave"]
        self._update_status()
        self.toast.show_message("自動保存を{}にしました".format("オン" if self.settings["autosave"] else "オフ"))
        self._schedule_session()

    def set_sidebar_visible(self, on):
        self.settings["sidebar"] = on
        self.side_panel.setVisible(on)
        if self.btn_side.isChecked() != on:
            self.btn_side.setChecked(on)
        self._schedule_session()

    # =========================================================
    # タブ
    # =========================================================
    def current(self):
        i = self.tabbar.currentIndex()
        return self.tabs[i] if 0 <= i < len(self.tabs) else None

    def _ed_call(self, name, *args):
        tab = self.current()
        if tab:
            getattr(tab.editor, name)(*args)

    def new_tab(self, content="", path=None, encoding="utf-8", eol="CRLF", lang=None, modified=False,
                mtime=None, title=None, activate=True):
        editor = CodeEditor(self.theme)
        self._apply_editor_settings(editor)
        if title is None and not path:
            self.untitled_counter += 1
            title = "無題-{}".format(self.untitled_counter)
        tab = Tab(editor, path, encoding, eol, mtime, title)
        editor.setPlainText(content)
        big = len(content) > BIG_CHARS or content.count("\n") > BIG_LINES
        if big and not lang:
            # とても大きいファイルは、色分けすると開くのが遅くなるのでオフにする
            lang = "plain"
            QTimer.singleShot(0, lambda: self.toast.show_message(
                "大きなファイルなので色分けをオフにしました (右下から変えられます)", 3500))
        editor.set_lang(lang or detect_lang(path))
        editor.document().setModified(modified)
        editor.document().modificationChanged.connect(lambda _m, t=tab: self._refresh_tab(t))
        editor.textChanged.connect(lambda t=tab: self._text_changed(t))
        editor.cursorPositionChanged.connect(self._update_status)
        editor.zoom_requested.connect(self.zoom)
        editor.viewport().installEventFilter(self)
        self.tabs.append(tab)
        self.stack.addWidget(editor)
        idx = self.tabbar.addTab(tab.name)
        self._refresh_tab(tab)
        if path:
            self._watch(path)
        if activate:
            self.tabbar.setCurrentIndex(idx)
            editor.setFocus()
        self._update_empty()
        self._schedule_session()
        return tab

    def _refresh_tab(self, tab):
        if tab not in self.tabs:
            return
        i = self.tabs.index(tab)
        self.tabbar.setTabText(i, ("● " if tab.modified else "") + tab.name)
        self.tabbar.setTabToolTip(i, tab.path or "まだ保存していません")
        if tab is self.current():
            self._update_title()
            self._update_pathbar()

    def _tab_changed(self, i):
        tab = self.current()
        if tab:
            self.stack.setCurrentWidget(tab.editor)
            tab.editor.setFocus()
            self.sidebar.select_path(tab.path)
            if self.findbar.isVisible():
                self._find_changed()
        self._update_title()
        self._update_pathbar()
        self._update_status()
        self._schedule_session()

    def _tab_moved(self, frm, to):
        self.tabs.insert(to, self.tabs.pop(frm))
        self._schedule_session()

    def cycle_tab(self, step):
        n = self.tabbar.count()
        if n:
            self.tabbar.setCurrentIndex((self.tabbar.currentIndex() + step) % n)

    def close_tab(self, i):
        if not (0 <= i < len(self.tabs)):
            return False
        tab = self.tabs[i]
        if tab.modified:
            self.tabbar.setCurrentIndex(i)
            box = QMessageBox(self)
            box.setWindowTitle("momoeditor")
            box.setIcon(QMessageBox.Question)
            box.setText("「{}」は保存されていません。\n保存しますか？".format(tab.name))
            b_save = box.addButton("保存する", QMessageBox.AcceptRole)
            b_drop = box.addButton("保存しない", QMessageBox.DestructiveRole)
            box.addButton("キャンセル", QMessageBox.RejectRole)
            box.setDefaultButton(b_save)
            box.exec()
            clicked = box.clickedButton()
            if clicked is b_save:
                if not self.save(tab):
                    return False
            elif clicked is not b_drop:
                return False
        if tab.path:
            self.closed_paths.append(tab.path)
        self.tabs.pop(i)
        self.tabbar.removeTab(i)
        self.stack.removeWidget(tab.editor)
        tab.editor.deleteLater()
        if tab.path and not any(t.path == tab.path for t in self.tabs):
            self.watcher.removePath(tab.path)
        self._update_empty()
        self._schedule_session()
        return True

    def close_tabs(self, tabs):
        """いくつかのタブをまとめて閉じる。保存の確認で「キャンセル」したら、そこでやめる。"""
        for tab in list(tabs):
            if tab in self.tabs and not self.close_tab(self.tabs.index(tab)):
                return False
        return True

    def _tab_menu(self, pos):
        i = self.tabbar.tabAt(pos)
        if i < 0:
            return
        tab = self.tabs[i]
        m = make_menu("", self)
        m.addAction("閉じる", lambda: self.close_tab(self.tabs.index(tab)) if tab in self.tabs else None)
        a = m.addAction("ほかのタブを閉じる", lambda: self.close_tabs([t for t in self.tabs if t is not tab]))
        a.setEnabled(len(self.tabs) > 1)
        a = m.addAction("右側のタブを閉じる",
                        lambda: self.close_tabs(self.tabs[self.tabs.index(tab) + 1:] if tab in self.tabs else []))
        a.setEnabled(i < len(self.tabs) - 1)
        a = m.addAction("保存済みのタブを閉じる", lambda: self.close_tabs([t for t in self.tabs if not t.modified]))
        a.setEnabled(any(not t.modified for t in self.tabs))
        m.addAction("すべてのタブを閉じる", lambda: self.close_tabs(list(self.tabs)))
        m.addSeparator()
        a = m.addAction("📋 パスをコピー", lambda: self.copy_path(tab))
        a.setEnabled(bool(tab.path))
        a = m.addAction("📂 エクスプローラーで表示", lambda: self.reveal_in_explorer(tab))
        a.setEnabled(bool(tab.path))
        m.exec(self.tabbar.mapToGlobal(pos))
        m.deleteLater()

    def copy_path(self, tab=None):
        tab = tab or self.current()
        if tab and tab.path:
            QApplication.clipboard().setText(tab.path)
            self.toast.show_message("パスをコピーしました ♡")

    def reveal_in_explorer(self, tab=None):
        tab = tab or self.current()
        if not tab or not tab.path:
            return
        if sys.platform == "win32" and os.path.exists(tab.path):
            subprocess.Popen('explorer /select,"{}"'.format(os.path.normpath(tab.path)))
        else:
            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(tab.path)))

    def _update_pathbar(self):
        tab = self.current()
        self.pathbar.setVisible(tab is not None)
        if tab:
            self.pathbar.set_path(tab.path or "", "{} (まだ保存していません)".format(tab.name))

    def reopen_closed(self):
        while self.closed_paths:
            p = self.closed_paths.pop()
            if os.path.isfile(p):
                self.open_path(p)
                return

    def _update_empty(self):
        empty = not self.tabs
        if empty:
            self.stack.setCurrentWidget(self.welcome)
            self.findbar.hide()
        self.tabbar.setVisible(not empty)
        for b in (self.btn_save, self.btn_find):
            b.setEnabled(not empty)
        self._update_title()
        self._update_pathbar()
        self._update_status()

    def _update_title(self):
        tab = self.current()
        if tab:
            self.setWindowTitle("{}{} — momoeditor".format("● " if tab.modified else "", tab.name))
        else:
            self.setWindowTitle("momoeditor")

    # =========================================================
    # ファイル
    # =========================================================
    def _start_dir(self):
        tab = self.current()
        if tab and tab.path:
            return os.path.dirname(tab.path)
        return self.sidebar.folder or os.path.expanduser("~")

    def open_dialog(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "ファイルを開く", self._start_dir(),
                                                "すべてのファイル (*.*)")
        for p in paths:
            self.open_path(p)

    def open_folder_dialog(self):
        folder = QFileDialog.getExistingDirectory(self, "フォルダを開く", self._start_dir())
        if folder:
            self.set_folder(folder)

    def set_folder(self, folder):
        self.sidebar.set_folder(folder)
        if folder:
            self.set_sidebar_visible(True)
        self.a_close_folder.setEnabled(bool(self.sidebar.folder))
        self._schedule_session()

    def close_folder(self):
        """開いているフォルダを閉じる (開いているタブはそのまま)。"""
        if not self.sidebar.folder:
            return
        self.set_folder(None)
        self.toast.show_message("フォルダを閉じました")

    def open_path(self, path):
        path = os.path.normpath(os.path.abspath(path))
        if os.path.isdir(path):
            self.set_folder(path)
            return None
        for i, tab in enumerate(self.tabs):
            if tab.path and os.path.normcase(tab.path) == os.path.normcase(path):
                self.tabbar.setCurrentIndex(i)
                return tab
        try:
            text, enc, eol, mtime = read_text(path)
        except FileError as e:
            self.toast.show_message("{}: {}".format(os.path.basename(path), e), 3000)
            if not os.path.exists(path):  # 消えたファイルは「最近のファイル」から外す
                self.recent = [p for p in self.recent if os.path.normcase(p) != os.path.normcase(path)]
                self.sidebar.set_recent(self.recent)
            return None
        cur = self.current()
        reuse = cur and not cur.path and not cur.modified and not cur.editor.toPlainText()
        tab = self.new_tab(text, path, enc, eol, mtime=mtime)
        if reuse:
            self.close_tab(self.tabs.index(cur))
        self._add_recent(path)
        return tab

    def _add_recent(self, path):
        self.recent = [p for p in self.recent if os.path.normcase(p) != os.path.normcase(path)]
        self.recent.insert(0, path)
        del self.recent[MAX_RECENT:]
        self.sidebar.set_recent(self.recent)

    def save(self, tab=None, quiet=False):
        tab = tab or self.current()
        if not tab:
            return False
        if not tab.path:
            return self.save_as(tab)
        try:
            self.watcher.removePath(tab.path)
            tab.mtime = write_text(tab.path, tab.editor.toPlainText(), tab.encoding, tab.eol)
        except FileError as e:
            if quiet:  # 自動保存のときは、窓を出さずにお知らせだけ
                self.toast.show_message("「{}」を保存できませんでした".format(tab.name), 3000)
            else:
                QMessageBox.warning(self, "momoeditor", str(e))
            return False
        finally:
            self._watch(tab.path)
        tab.editor.document().setModified(False)
        if not quiet:
            self.toast.show_message("保存しました ♡")
        self._schedule_session()
        return True

    def save_as(self, tab=None):
        tab = tab or self.current()
        if not tab:
            return False
        start = tab.path or os.path.join(self._start_dir(), tab.name + ".txt")
        path, _ = QFileDialog.getSaveFileName(self, "名前を付けて保存", start, "すべてのファイル (*.*)")
        if not path:
            return False
        old = tab.path
        tab.path = os.path.normpath(path)
        if not self.save(tab):
            tab.path = old
            return False
        if old and old != tab.path and not any(t.path == old for t in self.tabs):
            self.watcher.removePath(old)
        if not old or detect_lang(old) != detect_lang(tab.path):
            tab.editor.set_lang(detect_lang(tab.path))
        self._refresh_tab(tab)
        self._add_recent(tab.path)
        self._update_status()
        return True

    def save_all(self):
        n = 0
        for tab in list(self.tabs):
            if tab.modified and (tab.path or self.save_as(tab)):
                if tab.path and self.save(tab, quiet=True):
                    n += 1
        self.toast.show_message("{} 個のファイルを保存しました ♡".format(n) if n else "保存するものはありません")

    def autosave(self):
        if not self.settings["autosave"]:
            return
        for tab in self.tabs:
            if tab.path and tab.modified:
                self.save(tab, quiet=True)

    def _watch(self, path):
        if path and os.path.exists(path) and path not in self.watcher.files():
            self.watcher.addPath(path)

    def _file_changed_outside(self, path):
        for tab in self.tabs:
            if not tab.path or os.path.normcase(tab.path) != os.path.normcase(path):
                continue
            if not os.path.exists(path):
                self.toast.show_message("「{}」がほかの場所で消されました".format(tab.name), 3000)
                continue
            try:
                mtime = os.path.getmtime(path)
            except OSError:
                continue
            if tab.mtime is not None and abs(mtime - tab.mtime) < 0.001:
                continue
            if tab.modified:
                self.toast.show_message("「{}」がほかのアプリで変更されました".format(tab.name), 3000)
                tab.mtime = mtime
                continue
            try:
                text, enc, eol, mtime = read_text(path)
            except FileError:
                continue
            ed = tab.editor
            pos, scroll = ed.textCursor().position(), ed.verticalScrollBar().value()
            ed.setPlainText(text)
            ed.document().setModified(False)
            c = ed.textCursor()
            c.setPosition(min(pos, ed.document().characterCount() - 1))
            ed.setTextCursor(c)
            ed.verticalScrollBar().setValue(scroll)
            tab.encoding, tab.eol, tab.mtime = enc, eol, mtime
            self.toast.show_message("「{}」を読み込み直しました".format(tab.name))
        QTimer.singleShot(300, lambda: self._watch(path))

    def _drop_files(self, paths):
        for p in paths:
            self.open_path(p)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        self._drop_files(paths)

    def open_paths_from_other_instance(self, paths):
        for p in paths:
            self.open_path(p)
        if self.isMinimized():
            self.showNormal()
        self.raise_()
        self.activateWindow()

    # =========================================================
    # 検索
    # =========================================================
    def open_find(self, replace):
        tab = self.current()
        if not tab:
            return
        c = tab.editor.textCursor()
        sel = c.selectedText() if c.hasSelection() and " " not in c.selectedText() else ""
        self.findbar.open(replace, sel)
        self._place_findbar()
        self._find_changed()

    def close_find(self):
        if not self.findbar.isVisible():
            return
        self.findbar.hide()
        tab = self.current()
        if tab:
            tab.editor.highlight_matches("")
            tab.editor.setFocus()

    def _find_changed(self):
        tab = self.current()
        if not tab or not self.findbar.isVisible():
            return
        q = self.findbar.find_edit.text()
        count, index = tab.editor.highlight_matches(q, **self.findbar.options())
        self.findbar.set_count(count, index)
        self._place_findbar()

    def find_next(self, backward=False):
        tab = self.current()
        if not tab:
            return
        if not self.findbar.isVisible() or not self.findbar.find_edit.text():
            self.open_find(False)
            return
        tab.editor.find_next(self.findbar.find_edit.text(), backward=backward, **self.findbar.options())
        self._find_changed()

    def replace_one(self):
        tab = self.current()
        if tab:
            tab.editor.replace_current(self.findbar.find_edit.text(), self.findbar.replace_edit.text(),
                                       **self.findbar.options())
            self._find_changed()

    def replace_all(self):
        tab = self.current()
        if tab and self.findbar.find_edit.text():
            n = tab.editor.replace_all(self.findbar.find_edit.text(), self.findbar.replace_edit.text(),
                                       **self.findbar.options())
            self._find_changed()
            self.toast.show_message("{} か所を置換しました".format(n))

    def _place_findbar(self):
        fb = self.findbar
        fb.adjustSize()
        w = min(fb.sizeHint().width(), self.editor_panel.width() - 24)
        fb.resize(w, fb.sizeHint().height())
        # パスの表示に重ならないように、その下に置く
        top = self.pathbar.geometry().bottom() + 6 if self.pathbar.isVisible() else 10
        fb.move(self.editor_panel.width() - w - 14, top)

    def go_to_line(self):
        tab = self.current()
        if not tab:
            return
        ed = tab.editor
        n, ok = QInputDialog.getInt(self, "行へ移動", "行番号 (1〜{}):".format(ed.blockCount()),
                                    ed.textCursor().blockNumber() + 1, 1, ed.blockCount())
        if ok:
            ed.go_to_line(n)

    # =========================================================
    # ステータスバー
    # =========================================================
    def _update_status(self):
        tab = self.current()
        s = self.settings
        self.st_wrap.setText("折り返し {}".format("ON" if s["wrap"] else "OFF"))
        self.st_auto.setText("自動保存 {}".format("ON ✓" if s["autosave"] else "OFF"))
        self.st_zoom.setText("{}pt".format(int(s["font_size"]) if s["font_size"] == int(s["font_size"]) else s["font_size"]))
        self.a_wrap.setChecked(s["wrap"])
        self.a_auto.setChecked(s["autosave"])
        has = tab is not None
        for w in (self.st_pos, self.st_chars, self.st_lang, self.st_enc, self.st_eol):
            w.setVisible(has)
        if not has:
            return
        c = tab.editor.textCursor()
        line, col = c.blockNumber() + 1, c.positionInBlock() + 1
        sel = len(c.selectedText())
        self.st_pos.setText("♡ {} 行  {} 列".format(line, col) + ("  ({} 文字選択)".format(sel) if sel else ""))
        self.st_chars.setText("{:,} 文字".format(tab.editor.document().characterCount() - 1))
        self.st_lang.setText(tab.editor.lang.name)
        self.st_enc.setText(ENCODINGS.get(tab.encoding, tab.encoding))
        self.st_eol.setText(tab.eol)

    def _popup(self, menu, button):
        pos = button.mapToGlobal(button.rect().topLeft())
        menu.exec(QPoint(pos.x(), pos.y() - menu.sizeHint().height() - 4))
        menu.deleteLater()  # 開くたびに作るメニューなので、使い終わったら片付ける

    def _lang_menu(self):
        tab = self.current()
        if not tab:
            return
        m = make_menu("", self)
        for key, lang in LANGS.items():
            a = m.addAction(lang.name)
            a.setCheckable(True)
            a.setChecked(tab.editor.lang.key == key)
            a.triggered.connect(lambda _=False, k=key: (tab.editor.set_lang(k), self._update_status(),
                                                         self._schedule_session()))
        self._popup(m, self.st_lang)

    def _encoding_menu(self):
        tab = self.current()
        if not tab:
            return
        m = make_menu("", self)
        m.addSection("保存するときの文字コード")
        for key, label in ENCODINGS.items():
            a = m.addAction(label)
            a.setCheckable(True)
            a.setChecked(tab.encoding == key)
            a.triggered.connect(lambda _=False, k=key: self._set_encoding(tab, k))
        if tab.path:
            m.addSeparator()
            for key in ("utf-8", "cp932", "utf-16-le"):
                a = m.addAction("{} で開き直す".format(ENCODINGS[key]))
                a.triggered.connect(lambda _=False, k=key: self._reopen_with(tab, k))
        self._popup(m, self.st_enc)

    def _set_encoding(self, tab, enc):
        if tab.encoding != enc:
            tab.encoding = enc
            tab.editor.document().setModified(True)
        self._update_status()

    def _reopen_with(self, tab, enc):
        if tab.modified:
            QMessageBox.information(self, "momoeditor", "先に保存するか、変更を取り消してください。")
            return
        try:
            with open(tab.path, "rb") as f:
                raw = f.read()
            codec = {"utf-8": "utf-8-sig", "cp932": "cp932", "utf-16-le": "utf-16"}[enc]
            text = raw.decode(codec, errors="replace")
        except OSError as e:
            QMessageBox.warning(self, "momoeditor", str(e))
            return
        tab.editor.setPlainText(text.replace("\r\n", "\n").replace("\r", "\n"))
        tab.editor.document().setModified(False)
        tab.encoding = enc
        self._update_status()

    def _eol_menu(self):
        tab = self.current()
        if not tab:
            return
        m = make_menu("", self)
        for key, label in EOLS.items():
            a = m.addAction(label)
            a.setCheckable(True)
            a.setChecked(tab.eol == key)
            a.triggered.connect(lambda _=False, k=key: self._set_eol(tab, k))
        self._popup(m, self.st_eol)

    def _set_eol(self, tab, eol):
        if tab.eol != eol:
            tab.eol = eol
            tab.editor.document().setModified(True)
        self._update_status()

    def _about(self):
        QMessageBox.about(self, "momoeditor について",
                          "<b>momoeditor</b> v{}<br><br>ももいろの、かわいいテキストエディタ ♡<br>"
                          "作者: Reo<br>"
                          "Python と PySide6 (Qt) で作られています。".format(__version__))

    # =========================================================
    # アップデート
    # =========================================================
    def toggle_update_check(self):
        self.settings["update_check"] = not self.settings.get("update_check", True)
        self.a_auto_update.setChecked(self.settings["update_check"])
        self.toast.show_message("起動時のアップデート確認を{}にしました".format(
            "オン" if self.settings["update_check"] else "オフ"))
        self._schedule_session()

    def _auto_check_update(self):
        if getattr(self, "_closed", False) or not self.settings.get("update_check", True):
            return
        last = float(self.settings.get("last_update_check", 0) or 0)
        if time.time() - last < UPDATE_INTERVAL:
            return
        self.check_update(manual=False)

    def check_update(self, manual=False):
        self._manual_check = manual
        if manual:
            self.toast.show_message("アップデートを確認しています…")
        self.updater.check()

    def _update_checked(self, info):
        self.settings["last_update_check"] = time.time()
        self._schedule_session()
        if info is None:
            if self._manual_check:
                self.toast.show_message("最新版を使っています ♡ (v{})".format(__version__))
            return
        if not self._manual_check and self.settings.get("skip_version") == info["version"]:
            return
        self.update_info = info
        self.st_update.setText("🎁 v{} に更新".format(info["version"]))
        self.st_update.setEnabled(True)
        self.st_update.show()
        if self._manual_check:
            self._update_clicked()
        else:
            self.toast.show_message("新しいバージョン v{} があります ♡ (右下から更新できます)".format(
                info["version"]), 4000)

    def _update_check_failed(self, message):
        if self._manual_check:
            QMessageBox.information(
                self, "momoeditor",
                "アップデートを確認できませんでした。\nインターネットにつながっているか確かめてください。\n\n({})".format(message))

    def _update_clicked(self):
        info = self.update_info
        if not info:
            return
        box = QMessageBox(self)
        box.setWindowTitle("momoeditor のアップデート")
        box.setIcon(QMessageBox.Information)
        box.setText("新しいバージョン v{} があります (今は v{})。".format(info["version"], __version__))
        notes = "\n".join(info["notes"].splitlines()[:12])
        installed = is_installed_app()
        detail = ("更新すると、momoeditor をいったん閉じて新しいバージョンに入れ替え、自動で開き直します。\n"
                  "開いていたタブや、保存していない内容もそのまま残ります。" if installed else
                  "ソースから動かしているので、ダウンロードページを開きます。")
        box.setInformativeText((notes + "\n\n" if notes else "") + detail)
        b_update = box.addButton("更新する" if installed else "ダウンロードページを開く", QMessageBox.AcceptRole)
        box.addButton("あとで", QMessageBox.RejectRole)
        b_skip = box.addButton("このバージョンはスキップ", QMessageBox.ActionRole)
        box.setDefaultButton(b_update)
        box.exec()
        clicked = box.clickedButton()
        if clicked is b_skip:
            self.settings["skip_version"] = info["version"]
            self.st_update.hide()
            self._schedule_session()
            return
        if clicked is not b_update:
            return
        if not installed:
            QDesktopServices.openUrl(QUrl(info["page"]))
            return
        self.st_update.setEnabled(False)
        self.st_update.setText("ダウンロード中… 0%")
        self.updater.download(info)

    def _update_progress(self, got, total):
        if total > 0:
            self.st_update.setText("ダウンロード中… {}%".format(got * 100 // total))

    def _update_downloaded(self, path):
        self.st_update.setText("インストールしています…")
        if Updater.start_installer(path):
            # インストーラーが入れ替えられるように閉じる (内容は前回の続きとして残る)
            self.close()
        else:
            self._update_download_failed("インストーラーを起動できませんでした")

    def _update_download_failed(self, message):
        if self.update_info:
            self.st_update.setText("🎁 v{} に更新".format(self.update_info["version"]))
        self.st_update.setEnabled(True)
        QMessageBox.warning(self, "momoeditor", "アップデートできませんでした。\n{}".format(message))

    # =========================================================
    # イベント
    # =========================================================
    def _text_changed(self, tab):
        if tab is self.current():
            self._update_status()
            if self.findbar.isVisible():
                self.find_timer.start()
        self._schedule_session()
        if self.settings["autosave"] and tab.path:
            self.autosave_timer.start()

    def _app_state_changed(self, state):
        if state != Qt.ApplicationActive:
            self.autosave()
            self.save_session()

    def eventFilter(self, obj, event):
        if not hasattr(self, "findbar"):
            return super().eventFilter(obj, event)
        et = event.type()
        if obj is self.tabbar and et == QEvent.MouseButtonRelease and event.button() == Qt.MiddleButton:
            i = self.tabbar.tabAt(event.position().toPoint())
            if i >= 0:
                self.close_tab(i)
                return True
        if obj is self.editor_panel and et == QEvent.Resize and self.findbar.isVisible():
            self._place_findbar()
        if et in (QEvent.DragEnter, QEvent.DragMove) and event.mimeData().hasUrls() and \
                all(u.isLocalFile() for u in event.mimeData().urls()):
            event.acceptProposedAction()
            return True
        if et == QEvent.Drop and event.mimeData().hasUrls() and \
                all(u.isLocalFile() for u in event.mimeData().urls()):
            self._drop_files([u.toLocalFile() for u in event.mimeData().urls()])
            event.acceptProposedAction()
            return True
        return super().eventFilter(obj, event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.findbar.isVisible():
            self._place_findbar()

    def closeEvent(self, event):
        # 保存していない内容も含めて覚えておき、次に開いたときに元に戻す
        self.autosave()
        self.updater.cancel()
        self.session_timer.stop()
        self.autosave_timer.stop()
        self.find_timer.stop()
        self.save_session()
        self._closed = True
        event.accept()

    # =========================================================
    # セッション(前回の続き)
    # =========================================================
    def _schedule_session(self):
        if hasattr(self, "session_timer") and not getattr(self, "_closed", False):
            self.session_timer.start()

    def save_session(self):
        tabs = []
        for tab in self.tabs:
            ed = tab.editor
            item = {
                "path": tab.path, "title": tab.title, "encoding": tab.encoding, "eol": tab.eol,
                "lang": ed.lang.key, "modified": tab.modified,
                "cursor": ed.textCursor().position(), "scroll": ed.verticalScrollBar().value(),
            }
            if tab.modified or not tab.path:
                item["content"] = ed.toPlainText()
            tabs.append(item)
        data = {
            "version": 1,
            "settings": self.settings,
            "tabs": tabs,
            "active": self.tabbar.currentIndex(),
            "recent": self.recent,
            "folder": self.sidebar.folder,
            "geometry": bytes(self.saveGeometry().toBase64()).decode(),
            "splitter": bytes(self.splitter.saveState().toBase64()).decode(),
            "untitled": self.untitled_counter,
        }
        session.save(data)

    @staticmethod
    def _restore_scroll(editor, value):
        try:
            editor.verticalScrollBar().setValue(value)
        except RuntimeError:  # すぐにタブが閉じられていたとき
            pass

    def _restore(self, data):
        geo = data.get("geometry")
        if geo:
            self.restoreGeometry(QByteArray.fromBase64(geo.encode()))
        else:
            self.resize(1180, 760)
        spl = data.get("splitter")
        if spl:
            self.splitter.restoreState(QByteArray.fromBase64(spl.encode()))
        self.untitled_counter = int(data.get("untitled", 0) or 0)
        self.sidebar.set_recent(self.recent)
        folder = data.get("folder")
        if folder and os.path.isdir(folder):
            self.sidebar.set_folder(folder)
        self.a_close_folder.setEnabled(bool(self.sidebar.folder))
        self.btn_side.setChecked(bool(self.settings.get("sidebar", True)))
        self.side_panel.setVisible(bool(self.settings.get("sidebar", True)))

        for item in data.get("tabs", []):
            path = item.get("path")
            if item.get("modified") or "content" in item:
                mtime = os.path.getmtime(path) if path and os.path.exists(path) else None
                tab = self.new_tab(item.get("content", ""), path, item.get("encoding", "utf-8"),
                                   item.get("eol", "CRLF"), item.get("lang"),
                                   modified=bool(item.get("modified")), mtime=mtime,
                                   title=item.get("title"), activate=False)
            elif path:
                try:
                    text, enc, eol, mtime = read_text(path)
                except FileError:
                    continue
                tab = self.new_tab(text, path, enc, eol, item.get("lang"), mtime=mtime, activate=False)
            else:
                continue
            c = tab.editor.textCursor()
            c.setPosition(min(int(item.get("cursor", 0)), tab.editor.document().characterCount() - 1))
            tab.editor.setTextCursor(c)
            scroll = int(item.get("scroll", 0))
            QTimer.singleShot(0, lambda e=tab.editor, s=scroll: self._restore_scroll(e, s))
        active = int(data.get("active", 0) or 0)
        if self.tabs:
            self.tabbar.setCurrentIndex(max(0, min(active, len(self.tabs) - 1)))
            self._tab_changed(self.tabbar.currentIndex())
