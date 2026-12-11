"""検索バー、ファイル一覧、ようこそ画面。"""

import os

from PySide6.QtCore import QDir, QModelIndex, QSize, Qt, Signal
from PySide6.QtGui import QFont, QPixmap
from PySide6.QtWidgets import (QFileSystemModel, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QPushButton, QToolButton,
                               QTreeView, QVBoxLayout, QWidget)

from .glass import GlassPanel


def chip(text, tip="", checkable=False, parent=None):
    b = QToolButton(parent)
    b.setObjectName("chip")
    b.setText(text)
    b.setToolTip(tip)
    b.setCheckable(checkable)
    b.setCursor(Qt.PointingHandCursor)
    b.setFocusPolicy(Qt.NoFocus)
    return b


def pop_button(text, parent=None):
    b = QPushButton(text, parent)
    b.setObjectName("pop")
    b.setCursor(Qt.PointingHandCursor)
    return b


class FindBar(GlassPanel):
    """検索と置換。"""

    changed = Signal()          # 検索語や設定が変わった
    next_requested = Signal(bool)  # True なら前へ
    replace_requested = Signal()
    replace_all_requested = Signal()
    closed = Signal()

    def __init__(self, theme, parent=None):
        super().__init__(theme, radius=18, parent=parent)
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 8, 10, 8)
        root.setSpacing(6)

        row1 = QHBoxLayout()
        row1.setSpacing(5)
        self.toggle = chip("›", "置換を表示")
        self.toggle.setCheckable(True)
        self.toggle.toggled.connect(self._toggle_replace)
        self.find_edit = QLineEdit(placeholderText="検索")
        self.find_edit.setMinimumWidth(210)
        self.find_edit.textChanged.connect(self.changed)
        self.case = chip("Aa", "大文字と小文字を区別", True)
        self.word = chip("ab", "単語として検索", True)
        self.regex = chip(".*", "正規表現", True)
        for b in (self.case, self.word, self.regex):
            b.toggled.connect(self.changed)
        self.count = QLabel("")
        self.count.setObjectName("soft")
        self.count.setMinimumWidth(64)
        prev_b = chip("↑", "前へ (Shift+Enter / Shift+F3)")
        next_b = chip("↓", "次へ (Enter / F3)")
        close_b = chip("×", "閉じる (Esc)")
        prev_b.clicked.connect(lambda: self.next_requested.emit(True))
        next_b.clicked.connect(lambda: self.next_requested.emit(False))
        close_b.clicked.connect(self.closed)
        for w in (self.toggle, self.find_edit, self.case, self.word, self.regex, self.count,
                  prev_b, next_b, close_b):
            row1.addWidget(w)
        root.addLayout(row1)

        self.row2 = QWidget()
        row2 = QHBoxLayout(self.row2)
        row2.setContentsMargins(0, 0, 0, 0)
        row2.setSpacing(5)
        spacer = QWidget()
        spacer.setFixedWidth(self.toggle.sizeHint().width())
        self.replace_edit = QLineEdit(placeholderText="置換後の文字")
        rep = chip("置換", "1つ置換")
        rep_all = chip("すべて置換", "すべて置換")
        rep.clicked.connect(self.replace_requested)
        rep_all.clicked.connect(self.replace_all_requested)
        row2.addWidget(spacer)
        row2.addWidget(self.replace_edit, 1)
        row2.addWidget(rep)
        row2.addWidget(rep_all)
        root.addWidget(self.row2)
        self.row2.hide()

        self.find_edit.returnPressed.connect(lambda: self.next_requested.emit(False))
        self.replace_edit.returnPressed.connect(self.replace_requested)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.closed.emit()
            return
        if event.key() in (Qt.Key_Return, Qt.Key_Enter) and event.modifiers() & Qt.ShiftModifier:
            self.next_requested.emit(True)
            return
        super().keyPressEvent(event)

    def _toggle_replace(self, on):
        self.row2.setVisible(on)
        self.toggle.setText("⌄" if on else "›")
        self.adjustSize()
        if self.parentWidget():
            self.parentWidget().updateGeometry()
        self.changed.emit()

    def open(self, replace=False, text=""):
        if text:
            self.find_edit.setText(text)
        self.toggle.setChecked(replace or self.toggle.isChecked() and replace)
        self.show()
        self.raise_()
        if replace and self.find_edit.text():
            self.replace_edit.setFocus()
            self.replace_edit.selectAll()
        else:
            self.find_edit.setFocus()
            self.find_edit.selectAll()

    def options(self):
        return dict(case=self.case.isChecked(), regex=self.regex.isChecked(), word=self.word.isChecked())

    def set_count(self, count, index):
        if not self.find_edit.text():
            self.count.setText("")
        elif count < 0:
            self.count.setText("式がまちがい")
        elif count == 0:
            self.count.setText("見つからない")
        else:
            self.count.setText("{}/{}".format(index or "?", count))


class Sidebar(QWidget):
    """フォルダのファイル一覧と、最近のファイル。"""

    open_file = Signal(str)
    open_folder_requested = Signal()
    close_folder_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 12, 8, 12)
        lay.setSpacing(6)

        head = QHBoxLayout()
        self.title = QLabel("📁 エクスプローラー")
        f = self.title.font()
        f.setBold(True)
        self.title.setFont(f)
        head.addWidget(self.title, 1)
        self.open_btn = chip("開く", "フォルダを開く (Ctrl+K → Ctrl+O)")
        self.open_btn.clicked.connect(self.open_folder_requested)
        head.addWidget(self.open_btn)
        lay.addLayout(head)

        self.folder_row = QWidget()
        fr = QHBoxLayout(self.folder_row)
        fr.setContentsMargins(0, 0, 0, 0)
        fr.setSpacing(4)
        self.folder_label = QLabel("")
        self.folder_label.setObjectName("soft")
        self.folder_label.setWordWrap(True)
        fr.addWidget(self.folder_label, 1)
        self.close_btn = chip("×", "フォルダを閉じる (Ctrl+K → F)")
        self.close_btn.clicked.connect(self.close_folder_requested)
        fr.addWidget(self.close_btn)
        lay.addWidget(self.folder_row)

        # ファイルの一覧は、フォルダを開いたときに初めて用意する。
        # 先に作ると、裏でパソコン中のドライブを読みに行って起動が遅くなるため。
        self.model = None
        self.tree = QTreeView()
        self.tree.setHeaderHidden(True)
        self.tree.setAnimated(True)
        self.tree.setIndentation(14)
        self.tree.setIconSize(QSize(16, 16))
        self.tree.clicked.connect(self._clicked)
        self.tree.activated.connect(self._clicked)
        lay.addWidget(self.tree, 3)

        self.empty = QWidget()
        el = QVBoxLayout(self.empty)
        el.setContentsMargins(0, 20, 0, 20)
        msg = QLabel("フォルダを開くと、\nここにファイルが並びます ✿")
        msg.setAlignment(Qt.AlignCenter)
        msg.setObjectName("soft")
        btn = pop_button("フォルダを開く")
        btn.clicked.connect(self.open_folder_requested)
        el.addWidget(msg)
        el.addWidget(btn, 0, Qt.AlignHCenter)
        lay.addWidget(self.empty)

        recent_title = QLabel("🕘 最近のファイル")
        recent_title.setFont(f)
        lay.addWidget(recent_title)
        self.recent = QListWidget()
        self.recent.itemClicked.connect(lambda it: self.open_file.emit(it.data(Qt.UserRole)))
        lay.addWidget(self.recent, 1)

        self.folder = None
        self.set_folder(None)

    def set_folder(self, folder):
        if folder and os.path.isdir(folder):
            self.folder = folder
            if self.model is None:
                self.model = QFileSystemModel(self)
                self.model.setFilter(QDir.AllDirs | QDir.Files | QDir.NoDotAndDotDot)
                self.model.setReadOnly(True)
                self.model.setRootPath(folder)
                self.tree.setModel(self.model)
                for col in (1, 2, 3):
                    self.tree.hideColumn(col)
            self.model.setRootPath(folder)
            self.tree.setRootIndex(self.model.index(folder))
            self.folder_label.setText(os.path.basename(folder.rstrip("\\/")) or folder)
            self.folder_label.setToolTip(folder)
            self.tree.show()
            self.empty.hide()
            self.folder_row.show()
        else:
            self.folder = None
            self.tree.hide()
            self.folder_row.hide()
            self.empty.show()
            if self.model is not None:
                # フォルダの見張りをやめて、ファイル一覧を片付ける
                self.tree.setModel(None)
                self.model.deleteLater()
                self.model = None

    def set_recent(self, paths):
        self.recent.clear()
        for p in paths[:12]:
            it = QListWidgetItem(os.path.basename(p))
            it.setToolTip(p)
            it.setData(Qt.UserRole, p)
            self.recent.addItem(it)

    def select_path(self, path):
        if self.model and self.folder and path and \
                os.path.normcase(path).startswith(os.path.normcase(self.folder)):
            idx = self.model.index(path)
            if idx.isValid():
                self.tree.setCurrentIndex(idx)

    def _clicked(self, index: QModelIndex):
        if self.model is None:
            return
        path = self.model.filePath(index)
        if path and os.path.isfile(path):
            self.open_file.emit(path)


class PathBar(QWidget):
    """エディタの上に、開いているファイルの場所を表示する。クリックでメニュー。"""

    copy_requested = Signal()
    reveal_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 2, 10, 4)
        lay.setSpacing(6)
        self.icon = QLabel("📄")
        self.label = QLabel("")
        self.label.setCursor(Qt.PointingHandCursor)
        self.label.setTextInteractionFlags(Qt.NoTextInteraction)
        self.label.setMinimumWidth(40)
        self.label.mousePressEvent = self._clicked
        lay.addWidget(self.icon)
        lay.addWidget(self.label, 1)
        self._path = ""
        self._placeholder = ""

    def set_color(self, color):
        self.label.setStyleSheet("color: {};".format(color))

    def set_path(self, path, placeholder=""):
        self._path = path or ""
        self._placeholder = placeholder
        self.icon.setText("📄" if path else "📝")
        self.label.setToolTip((path + "\nクリックでコピーやフォルダを開けます") if path else "")
        self._elide()

    def path(self):
        return self._path

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._elide()

    def _elide(self):
        text = self._path or self._placeholder
        width = max(40, self.label.width())
        self.label.setText(self.label.fontMetrics().elidedText(text, Qt.ElideMiddle, width))

    def _clicked(self, event):
        if not self._path:
            return
        from PySide6.QtWidgets import QMenu
        m = QMenu(self)
        m.setAttribute(Qt.WA_TranslucentBackground)
        m.setWindowFlags(m.windowFlags() | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        m.addAction("📋 パスをコピー", self.copy_requested.emit)
        m.addAction("📂 エクスプローラーで表示", self.reveal_requested.emit)
        m.exec(self.label.mapToGlobal(self.label.rect().bottomLeft()))
        m.deleteLater()


class Welcome(QWidget):
    """タブが1つもないときの画面。"""

    new_clicked = Signal()
    open_clicked = Signal()
    folder_clicked = Signal()

    SHORTCUTS = [
        ("Ctrl+N", "新しいタブ"), ("Ctrl+O", "ファイルを開く"),
        ("Ctrl+S", "保存"), ("Ctrl+W", "タブを閉じる"),
        ("Ctrl+F", "検索"), ("Ctrl+H", "置換"),
        ("Ctrl+B", "ファイル一覧"), ("Ctrl+/", "コメント切り替え"),
        ("Ctrl+G", "行へ移動"), ("Alt+↑↓", "行を移動"),
        ("Ctrl+Tab", "タブ切り替え"), ("Ctrl+ホイール", "文字の大きさ"),
    ]

    def __init__(self, icon_path, logo_font, version, parent=None):
        super().__init__(parent)
        outer = QVBoxLayout(self)
        outer.addStretch(1)

        icon = QLabel()
        pm = QPixmap(icon_path)
        if not pm.isNull():
            dpr = self.devicePixelRatioF()
            pm = pm.scaled(int(120 * dpr), int(120 * dpr), Qt.KeepAspectRatio, Qt.SmoothTransformation)
            pm.setDevicePixelRatio(dpr)
            icon.setPixmap(pm)
        icon.setAlignment(Qt.AlignCenter)
        outer.addWidget(icon)

        self.title = QLabel("momoeditor")
        tf = QFont()
        tf.setFamilies(logo_font)
        tf.setPointSize(30)
        tf.setBold(True)
        self.title.setFont(tf)
        self.title.setAlignment(Qt.AlignCenter)
        outer.addWidget(self.title)

        sub = QLabel("ももいろの、かわいいエディタ  ·  v{}".format(version))
        sub.setObjectName("soft")
        sub.setAlignment(Qt.AlignCenter)
        outer.addWidget(sub)
        outer.addSpacing(18)

        row = QHBoxLayout()
        row.addStretch(1)
        for text, sig in (("✿ 新しいファイル", self.new_clicked), ("♡ ファイルを開く", self.open_clicked),
                          ("📁 フォルダを開く", self.folder_clicked)):
            b = pop_button(text)
            b.clicked.connect(sig)
            row.addWidget(b)
        row.addStretch(1)
        outer.addLayout(row)
        outer.addSpacing(22)

        grid_holder = QHBoxLayout()
        grid_holder.addStretch(1)
        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(6)
        for i, (key, label) in enumerate(self.SHORTCUTS):
            r, c = divmod(i, 2)
            k = QLabel(key)
            k.setStyleSheet("font-weight: bold;")
            k.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            v = QLabel(label)
            v.setObjectName("soft")
            grid.addWidget(k, r, c * 2)
            grid.addWidget(v, r, c * 2 + 1)
        grid_holder.addLayout(grid)
        grid_holder.addStretch(1)
        outer.addLayout(grid_holder)
        outer.addStretch(2)

    def set_accent(self, color):
        self.title.setStyleSheet("color: {};".format(color))
