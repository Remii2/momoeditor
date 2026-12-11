"""色とデザイン(ライト = ピンク、ダーク = 夜のもも)。"""

from dataclasses import dataclass, field

UI_FONTS = ["HGMaruGothicMPRO", "Yu Gothic UI", "Meiryo UI", "Segoe UI"]
LOGO_FONTS = ["Arial Rounded MT Bold", "Segoe UI Black", "Yu Gothic UI"]
EDITOR_FONTS = {
    "mono": ["BIZ UDGothic", "Cascadia Mono", "Consolas", "MS Gothic"],
    "round": ["HGMaruGothicMPRO", "BIZ UDGothic", "Yu Gothic UI"],
}


@dataclass
class Theme:
    name: str
    dark: bool
    # 背景
    base: tuple            # 窓の地の色 (r, g, b)
    base_alpha: int        # すりガラスが使えるときの地の濃さ (0-255)
    blobs: list            # 背景のまるい色 [(x, y, 半径, (r,g,b,a)), ...] 位置と半径は 0-1
    # ガラスのパネル
    glass_top: tuple
    glass_bottom: tuple
    glass_border_top: tuple
    glass_border_bottom: tuple
    sheen: tuple
    # 文字とアクセント
    ink: str
    ink_soft: str
    accent: str
    accent2: str
    accent_ink: str
    chip: str
    chip_hover: str
    chip_border: str
    selection: str
    current_line: tuple
    found: str
    found_current: str
    menu_bg: str
    syntax: dict = field(default_factory=dict)
    accent_hover: tuple = ("#ff6fa8", "#ffb06e")
    # エディタ部分 (透けない)
    editor_bg: str = "#ffffff"
    item_selected: str = ""  # ファイル一覧で選んだ文字の色 (空なら accent)
    editor_selection: str = "#ffffff"
    line_number: str = "#999999"
    line_number_current: str = "#000000"


# 透明度: 地の色とパネルの濃さにかける倍率
# (表示名, 地とパネルの濃さの倍率, 背景のまるい色の濃さの倍率)
GLASS_LEVELS = {
    "solid": ("しっかり", 1.45, 1.0),
    "normal": ("ふつう", 1.0, 1.0),
    "clear": ("すけすけ", 0.28, 0.85),
}
DEFAULT_GLASS = "normal"


def with_glass(t, level):
    """透明度を変えたテーマを返す。"""
    from dataclasses import replace
    _, k, kb = GLASS_LEVELS.get(level, GLASS_LEVELS[DEFAULT_GLASS])

    def a(rgba, m):
        return (rgba[0], rgba[1], rgba[2], max(0, min(255, int(rgba[3] * m))))
    return replace(t, base_alpha=max(0, min(255, int(t.base_alpha * k))),
                   glass_top=a(t.glass_top, k), glass_bottom=a(t.glass_bottom, k),
                   blobs=[(x, y, r, a(c, kb)) for x, y, r, c in t.blobs])


LIGHT = Theme(
    name="light",
    dark=False,
    base=(255, 182, 214),
    base_alpha=135,
    blobs=[
        (0.05, 0.08, 0.50, (255, 70, 150, 175)),
        (0.95, 0.02, 0.45, (255, 128, 190, 160)),
        (0.88, 0.98, 0.55, (205, 110, 255, 140)),
        (0.08, 0.98, 0.45, (255, 150, 120, 130)),
        (0.55, 0.45, 0.32, (255, 95, 175, 100)),
    ],
    glass_top=(255, 240, 248, 150),
    glass_bottom=(255, 214, 234, 92),
    glass_border_top=(255, 255, 255, 250),
    glass_border_bottom=(255, 200, 228, 170),
    sheen=(255, 255, 255, 120),
    ink="#6a1846",
    ink_soft="#b0628c",
    accent="#ff2e88",
    accent2="#ff7cc0",
    accent_ink="#ffffff",
    chip="rgba(255, 255, 255, 105)",
    chip_hover="rgba(255, 255, 255, 205)",
    chip_border="rgba(255, 255, 255, 235)",
    selection="#ffadd2",
    current_line=(255, 255, 255, 80),
    found="#fff08a",
    found_current="#ffc061",
    menu_bg="rgba(255, 240, 248, 248)",
    syntax={  # 濃いピンクの上で読みやすい色
        "keyword": ("#b8005a", "bold"),
        "string": ("#00704f", ""),
        "comment": ("#8a3f72", "italic"),
        "number": ("#b84300", ""),
        "func": ("#1b52c4", ""),
        "const": ("#6420d0", "bold"),
        "builtin": ("#006b76", ""),
        "deco": ("#9a0f97", ""),
        "tag": ("#b8005a", ""),
        "attr": ("#b84300", ""),
        "prop": ("#1b52c4", ""),
        "var": ("#a03200", ""),
        "heading": ("#b8005a", "bold"),
        "link": ("#1b52c4", "underline"),
        "code": ("#00704f", ""),
        "quote": ("#8a3f72", "italic"),
        "bold": ("#5a0f3a", "bold"),
        "italic": ("#5a0f3a", "italic"),
        "op": ("#a8005e", ""),
    },
    accent_hover=("#ff4f9e", "#ff9ad0"),
    editor_bg="#ffb4d5",
    editor_selection="#fff3f9",
    line_number="#a44a7c",
    line_number_current="#b8005a",
)

DARK = Theme(
    name="dark",
    dark=True,
    base=(32, 16, 40),
    base_alpha=175,
    blobs=[
        (0.08, 0.10, 0.45, (255, 64, 150, 110)),
        (0.95, 0.05, 0.40, (255, 140, 60, 70)),
        (0.85, 0.95, 0.50, (120, 90, 255, 110)),
        (0.10, 0.95, 0.42, (40, 200, 190, 70)),
        (0.50, 0.50, 0.30, (255, 80, 200, 40)),
    ],
    glass_top=(70, 40, 85, 150),
    glass_bottom=(40, 22, 52, 120),
    glass_border_top=(255, 255, 255, 80),
    glass_border_bottom=(255, 255, 255, 25),
    sheen=(255, 255, 255, 30),
    ink="#ffe6f2",
    ink_soft="#b892aa",
    accent="#ff5fa2",
    accent2="#ff9a5c",
    accent_ink="#ffffff",
    chip="rgba(255, 255, 255, 22)",
    chip_hover="rgba(255, 255, 255, 50)",
    chip_border="rgba(255, 255, 255, 50)",
    selection="#7a2f5c",
    current_line=(255, 95, 162, 28),
    found="#7a6a1c",
    found_current="#a0582a",
    menu_bg="rgba(48, 26, 60, 245)",
    syntax={
        "keyword": ("#ff7ab6", "bold"),
        "string": ("#7ee0b5", ""),
        "comment": ("#9a83ad", "italic"),
        "number": ("#ffb36b", ""),
        "func": ("#7cc4ff", ""),
        "const": ("#c3a4ff", "bold"),
        "builtin": ("#6fe3ea", ""),
        "deco": ("#f08cff", ""),
        "tag": ("#ff7ab6", ""),
        "attr": ("#ffb36b", ""),
        "prop": ("#7cc4ff", ""),
        "var": ("#ffa07a", ""),
        "heading": ("#ff7ab6", "bold"),
        "link": ("#7cc4ff", "underline"),
        "code": ("#7ee0b5", ""),
        "quote": ("#9a83ad", "italic"),
        "bold": ("#ffe6f2", "bold"),
        "italic": ("#ffe6f2", "italic"),
        "op": ("#ff9ccb", ""),
    },
    editor_bg="#3a1645",
    item_selected="#ffffff",
    editor_selection="#8a3068",
    line_number="#a77d99",
    line_number_current="#ff7ab6",
)

THEMES = {"light": LIGHT, "dark": DARK}


def stylesheet(t: Theme, ui_font_css: str, resources: str) -> str:
    """アプリ全体の Qt スタイルシート。"""
    res = resources.replace("\\", "/")
    return """
* {{ color: {ink}; }}
QWidget {{ background: transparent; }}
QToolTip {{ background: {menu_bg}; color: {ink}; border: 1px solid {chip_border};
            border-radius: 8px; padding: 4px 8px; }}

/* ぷっくりボタン */
QPushButton#pop {{
    color: {accent_ink}; font-weight: bold; padding: 7px 18px; border-radius: 15px; border: none;
    min-height: 18px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {accent}, stop:1 {accent2});
}}
QPushButton#pop:hover {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {hover1}, stop:1 {hover2});
}}
QPushButton#pop:pressed {{ padding-top: 8px; padding-bottom: 6px; }}

/* ガラスの丸ボタン */
QToolButton#chip, QPushButton#chip {{
    background: {chip}; border: 1px solid {chip_border}; border-radius: 14px;
    padding: 4px 10px; font-size: 13px; min-height: 20px; min-width: 14px;
}}
QToolButton#chip:hover, QPushButton#chip:hover {{ background: {chip_hover}; }}
QToolButton#chip:pressed, QPushButton#chip:pressed {{ background: {chip_border}; }}
QToolButton#chip:checked {{
    color: {accent_ink}; border: none;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {accent}, stop:1 {accent2});
}}
QToolButton#chip::menu-indicator {{ image: none; width: 0; }}

/* ステータスバーの平らなボタン */
QPushButton#flat {{ background: transparent; border: none; border-radius: 10px; padding: 3px 9px; }}
QPushButton#flat:hover {{ background: {chip_hover}; }}
QLabel#soft {{ color: {ink_soft}; }}

/* タブ */
QTabBar {{ qproperty-drawBase: 0; }}
QTabBar::tab {{
    background: {chip}; border: 1px solid {chip_border}; border-radius: 13px;
    padding: 5px 10px 5px 14px; margin: 3px 3px; min-width: 60px; max-width: 220px;
}}
QTabBar::tab:hover {{ background: {chip_hover}; }}
QTabBar::tab:selected {{
    color: {accent_ink}; border: none; font-weight: bold;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {accent}, stop:1 {accent2});
}}
QTabBar::close-button {{ image: url({res}/close.svg); subcontrol-position: right; margin-left: 4px; }}
QTabBar::close-button:selected {{ image: url({res}/close-white.svg); }}
QTabBar::close-button:hover {{ image: url({res}/close-hover.svg); }}
QTabBar QToolButton {{ background: {chip_hover}; border-radius: 10px; border: none; }}

/* 入力欄 */
QLineEdit {{
    background: {chip_hover}; border: 1px solid {chip_border}; border-radius: 12px;
    padding: 5px 10px; selection-background-color: {selection}; selection-color: {ink};
}}
QLineEdit:focus {{ border: 2px solid {accent}; padding: 4px 9px; }}

/* エディタ */
QPlainTextEdit {{ background: transparent; border: none;
                  selection-background-color: {editor_selection}; selection-color: {ink}; }}

/* ファイル一覧 */
QTreeView, QListWidget {{ background: transparent; border: none; outline: none; }}
QTreeView::item, QListWidget::item {{ padding: 4px 4px; border-radius: 9px; }}
QTreeView::item:hover, QListWidget::item:hover {{ background: {chip}; }}
QTreeView::item:selected, QListWidget::item:selected {{ background: {chip_hover}; color: {item_selected};
    font-weight: bold; }}
QTreeView::branch {{ background: transparent; }}

/* スクロールバー */
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 6px 2px 6px 0; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 0 6px 2px 6px; }}
QScrollBar::handle {{ background: {chip_border}; border-radius: 4px; min-height: 30px; min-width: 30px; }}
QScrollBar::handle:hover {{ background: {accent}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

/* メニュー */
QMenu {{ background: {menu_bg}; border: 1px solid {chip_border}; border-radius: 14px; padding: 6px; }}
QMenu::item {{ padding: 6px 26px 6px 14px; border-radius: 9px; }}
QMenu::item:selected {{ background: {selection}; }}
QMenu::item:disabled {{ color: {ink_soft}; }}
QMenu::separator {{ height: 1px; background: {chip_border}; margin: 5px 10px; }}
QMenu::indicator {{ width: 14px; height: 14px; margin-left: 4px; }}

QSplitter::handle {{ background: transparent; }}

/* ダイアログ */
QMessageBox, QInputDialog, QDialog {{ background: {menu_bg}; }}
QMessageBox QPushButton, QInputDialog QPushButton, QDialog QPushButton {{
    background: {chip_hover}; border: 1px solid {chip_border}; border-radius: 12px;
    padding: 6px 16px; min-width: 70px;
}}
QMessageBox QPushButton:default, QDialog QPushButton:default {{
    color: {accent_ink}; border: none; font-weight: bold;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {accent}, stop:1 {accent2});
}}
QSpinBox {{ background: {chip_hover}; border: 1px solid {chip_border}; border-radius: 10px; padding: 4px 8px; }}
""".format(font=ui_font_css, res=res, hover1=t.accent_hover[0], hover2=t.accent_hover[1],
           item_selected=t.item_selected or t.accent,
           **{k: getattr(t, k) for k in (
        "ink", "ink_soft", "accent", "accent2", "accent_ink", "chip", "chip_hover",
        "chip_border", "selection", "menu_bg", "editor_selection")})
