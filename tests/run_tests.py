"""momoeditor の自動テスト。

使い方:  .venv\\Scripts\\python tests\\run_tests.py
画面は出さずに (offscreen) 動かします。前回の続きなどの記録は、本物とは別の場所を使います。
"""

import os
import shutil
import sys
import tempfile
import time
import traceback

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from PySide6.QtCore import QStandardPaths, QTimer  # noqa: E402
from PySide6.QtGui import QTextCursor  # noqa: E402
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox  # noqa: E402

app = QApplication(sys.argv)
app.setApplicationName("momoeditor-tests")

from momoeditor import app as momo_app  # noqa: E402
from momoeditor import fileio, session  # noqa: E402
from momoeditor.editor import CodeEditor  # noqa: E402
from momoeditor.highlighter import LANGS, detect_lang  # noqa: E402
from momoeditor.mainwindow import MainWindow  # noqa: E402
from momoeditor.theme import DARK, LIGHT  # noqa: E402
from momoeditor import updater  # noqa: E402

# テスト中は、本物の GitHub にアップデートを問い合わせない
MainWindow._auto_check_update = lambda self: None

TMP = tempfile.mkdtemp(prefix="momo-tests-")
# GitHub のサーバーなどは遅いことがあるので、速さの基準をゆるめる
SLOW = 3.0 if os.environ.get("CI") else 1.0
RESULTS = []


def wait(ms):
    end = time.time() + ms / 1000
    while time.time() < end:
        app.processEvents()
        time.sleep(0.01)


def test(fn):
    name = fn.__name__
    try:
        fn()
        RESULTS.append((True, name, ""))
    except Exception:
        RESULTS.append((False, name, traceback.format_exc()))
    return fn


def path(name):
    return os.path.join(TMP, name)


def write(name, data):
    p = path(name)
    with open(p, "wb") as f:
        f.write(data)
    return p


# ---------- ダイアログはテスト中は自動で答える ----------
ANSWERS = {"close": "discard", "save_as": None, "warnings": []}


def fake_exec(box):
    want = ANSWERS["close"]
    for b in box.buttons():
        text = b.text()
        if (want == "save" and text == "保存する") or (want == "discard" and text == "保存しない") or \
                (want == "cancel" and text == "キャンセル"):
            box._clicked = b
            return 0
    box._clicked = None
    return 0


QMessageBox.exec = fake_exec
QMessageBox.clickedButton = lambda box: getattr(box, "_clicked", None)
QMessageBox.warning = staticmethod(lambda *a, **k: ANSWERS["warnings"].append(a[2] if len(a) > 2 else ""))
QMessageBox.information = staticmethod(lambda *a, **k: ANSWERS["warnings"].append(a[2] if len(a) > 2 else ""))
QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (ANSWERS["save_as"] or "", ""))


def clear_session():
    try:
        os.remove(session.session_path())
    except OSError:
        pass


clear_session()


def new_window(keep_session=False):
    if not keep_session:
        clear_session()
    w = MainWindow(momo_app.RESOURCES, "Yu Gothic UI", [])
    w.resize(1100, 700)
    w.show()
    wait(50)
    return w


def close_window(w):
    for t in w.tabs:
        t.editor.document().setModified(False)
    w.close()
    w.deleteLater()
    wait(30)


# =====================================================================
# ファイルの読み書き
# =====================================================================
@test
def read_utf8_crlf():
    p = write("a.txt", "あいう\r\nえお\r\n".encode("utf-8"))
    text, enc, eol, _ = fileio.read_text(p)
    assert (text, enc, eol) == ("あいう\nえお\n", "utf-8", "CRLF"), (text, enc, eol)


@test
def read_utf8_bom_lf():
    p = write("b.txt", b"\xef\xbb\xbf" + "abc\nd".encode("utf-8"))
    text, enc, eol, _ = fileio.read_text(p)
    assert (text, enc, eol) == ("abc\nd", "utf-8-bom", "LF")


@test
def read_sjis():
    p = write("c.txt", "日本語のテキスト\r\n".encode("cp932"))
    text, enc, _, _ = fileio.read_text(p)
    assert enc == "cp932" and text == "日本語のテキスト\n"


@test
def read_utf16_from_notepad():
    p = write("u16.txt", "メモ帳の Unicode\r\n".encode("utf-16"))
    text, enc, eol, _ = fileio.read_text(p)
    assert text == "メモ帳の Unicode\n" and enc.startswith("utf-16") and eol == "CRLF", (text, enc)


@test
def read_empty_file():
    p = write("empty.txt", b"")
    text, enc, eol, _ = fileio.read_text(p)
    assert text == "" and enc == "utf-8"


@test
def read_binary_is_refused():
    p = write("bin.dat", b"\x00\x01\x02PNG\x00" * 10)
    try:
        fileio.read_text(p)
    except fileio.FileError:
        return
    raise AssertionError("バイナリが開けてしまった")


@test
def read_missing_file():
    try:
        fileio.read_text(path("nothing-here.txt"))
    except fileio.FileError:
        return
    raise AssertionError("存在しないファイルでエラーにならない")


@test
def write_roundtrip_all_encodings():
    for enc in fileio.ENCODINGS:
        for eol in ("CRLF", "LF"):
            p = path("rt-{}-{}.txt".format(enc, eol))
            fileio.write_text(p, "一行目\n二行目\n", enc, eol)
            text, enc2, eol2, _ = fileio.read_text(p)
            assert text == "一行目\n二行目\n", (enc, eol, text)
            assert eol2 == eol, (enc, eol, eol2)
            assert enc2 == enc, (enc, enc2)


@test
def write_sjis_with_emoji_gives_friendly_error():
    try:
        fileio.write_text(path("emoji.txt"), "もも🍑", "cp932", "CRLF")
    except fileio.FileError as e:
        assert "UTF-8" in str(e)
        return
    raise AssertionError("エラーにならない")


@test
def write_failure_keeps_original():
    p = write("keep.txt", b"original")
    try:
        fileio.write_text(p, "x", "cp932", "LF")  # 正常
        fileio.write_text(p, "🍑", "cp932", "LF")  # 失敗するはず
    except fileio.FileError:
        pass
    with open(p, "rb") as f:
        assert f.read() == b"x"
    leftovers = [n for n in os.listdir(TMP) if n.startswith(".momo-")]
    assert not leftovers, leftovers


@test
def write_into_missing_folder_is_error():
    try:
        fileio.write_text(path("no/such/dir/x.txt"), "x", "utf-8", "LF")
    except fileio.FileError:
        return
    raise AssertionError("エラーにならない")


# =====================================================================
# 色分け
# =====================================================================
SAMPLES = {
    "python": 'x = """複数行の\n文字列 🍑\n"""\n@deco\ndef f(a):  # コメント\n    return f"{a}" + \'b\'\n',
    "javascript": "const s = `テンプレート\n${a}`;\n/* ブロック\nコメント */\nfunction g() { return 1; } // ok\n",
    "c": "#include <stdio.h>\nint main() { /* x */ printf(\"%d\", 1); }\n",
    "go": "package main\nfunc main() { s := `raw\nstring` }\n",
    "rust": "fn main<'a>() { let c = 'x'; println!(\"hi\"); } #[derive(Debug)]\n",
    "json": '{\n  "key": "value", "n": 1.5, "b": true, "z": null\n}\n',
    "html": '<!DOCTYPE html>\n<!-- 複数行\nコメント -->\n<a href="x">&amp;</a>\n',
    "php": '<?php\n$a = "x"; // c\n# hash\necho $a; ?>\n<a href="http://example.com">x</a>\n',
    "css": "/* c */\n.a:hover, #id { color: #fff; margin: 0 2px !important; --v: 1; }\n",
    "markdown": "# 見出し\n- **太字** と *斜体* と `code`\n```\nコード\n```\n> 引用 [link](http://x)\n",
    "sql": "SELECT * FROM t WHERE a = 'x' -- c\n/* b */\n",
    "config": "[section]\nkey = value # c\n; c2\nflag: true\n",
    "shell": "#!/bin/sh\necho $HOME # c\nREM バッチのコメント\nset X=%PATH%\n<# ps\nblock #>\n",
    "plain": "ただのテキスト 🍑\n",
}


@test
def all_languages_highlight_without_errors():
    assert set(SAMPLES) == set(LANGS), set(LANGS) ^ set(SAMPLES)
    for theme in (LIGHT, DARK):
        for key, text in SAMPLES.items():
            ed = CodeEditor(theme)
            ed.setPlainText(text * 3)
            ed.set_lang(key)
            ed.highlighter.rehighlight()
            ed.deleteLater()


@test
def multiline_states_reset_correctly():
    ed = CodeEditor(LIGHT)
    ed.set_lang("python")
    ed.setPlainText('a = """\n中\n"""\nb = 1\n')
    states = [ed.document().findBlockByNumber(i).userState() for i in range(4)]
    assert states[0] > 0 and states[1] > 0 and states[2] == 0 and states[3] == 0, states


@test
def detect_lang_by_extension():
    cases = {"a.py": "python", "b.TSX": "javascript", "c.md": "markdown", "d.html": "html",
             "e.php": "php", ".gitignore": "config", "f.ps1": "shell", "g.unknown": "plain",
             "h": "plain", None: "plain", "i.json": "json", "j.yml": "config"}
    for name, want in cases.items():
        got = detect_lang(name)
        assert got == want, (name, got, want)


# =====================================================================
# エディタの操作
# =====================================================================
def editor_with(text, lang="python"):
    ed = CodeEditor(LIGHT)
    ed.set_lang(lang)
    ed.setPlainText(text)
    return ed


def select(ed, start, end=None):
    c = ed.textCursor()
    c.setPosition(start)
    if end is not None:
        c.setPosition(end, QTextCursor.KeepAnchor)
    ed.setTextCursor(c)


def lines(ed):
    return ed.toPlainText().split("\n")


@test
def indent_and_outdent_selection():
    ed = editor_with("a\nb\nc")
    select(ed, 0, 3)
    ed.indent_lines()
    assert lines(ed) == ["    a", "    b", "c"], lines(ed)
    ed.indent_lines(outdent=True)
    assert lines(ed) == ["a", "b", "c"], lines(ed)
    ed.undo()
    assert lines(ed) == ["    a", "    b", "c"], "まとめて元に戻せない"


@test
def outdent_does_nothing_without_indent():
    ed = editor_with("abc")
    select(ed, 1)
    ed.indent_lines(outdent=True)
    assert ed.toPlainText() == "abc"


@test
def toggle_comment_python_and_emoji():
    ed = editor_with("🍑 = 1\n    x = 2")
    select(ed, 0, len(ed.toPlainText().encode("utf-16-le")) // 2)
    ed.toggle_comment()
    assert lines(ed) == ["# 🍑 = 1", "#     x = 2"], lines(ed)
    select(ed, 0, len(ed.toPlainText().encode("utf-16-le")) // 2)
    ed.toggle_comment()
    assert lines(ed) == ["🍑 = 1", "    x = 2"], lines(ed)


@test
def toggle_comment_html_block():
    ed = editor_with("  <p>hi</p>", "html")
    select(ed, 3)
    ed.toggle_comment()
    assert ed.toPlainText() == "  <!-- <p>hi</p> -->", ed.toPlainText()
    ed.toggle_comment()
    assert ed.toPlainText() == "  <p>hi</p>", ed.toPlainText()


@test
def toggle_comment_on_blank_line_is_safe():
    ed = editor_with("\n\n")
    select(ed, 0)
    ed.toggle_comment()
    assert ed.toPlainText() == "\n\n"


@test
def move_lines_at_edges():
    ed = editor_with("1\n2\n3")
    select(ed, 0)
    ed.move_lines(True)  # 1行目をさらに上へ: 何も起きない
    assert lines(ed) == ["1", "2", "3"]
    select(ed, 4)
    ed.move_lines(False)  # 最後の行をさらに下へ: 何も起きない
    assert lines(ed) == ["1", "2", "3"]
    ed.move_lines(True)
    assert lines(ed) == ["1", "3", "2"], lines(ed)
    ed.undo()
    assert lines(ed) == ["1", "2", "3"], lines(ed)


@test
def move_lines_with_emoji():
    ed = editor_with("🍑a\nb\nc")
    select(ed, 0)
    ed.move_lines(False)
    assert lines(ed) == ["b", "🍑a", "c"], lines(ed)
    assert ed.textCursor().selectedText() == "🍑a", ed.textCursor().selectedText()


@test
def duplicate_lines():
    ed = editor_with("a\nb")
    select(ed, 0)
    ed.duplicate_lines()
    assert lines(ed) == ["a", "a", "b"], lines(ed)


@test
def auto_indent_and_brackets():
    ed = editor_with("    if x:")
    select(ed, len("    if x:"))
    ed._newline_with_indent()
    assert lines(ed) == ["    if x:", "        "], lines(ed)
    ed = editor_with("f(){}", "javascript")
    select(ed, 4)
    ed._newline_with_indent()
    assert lines(ed) == ["f(){", "    ", "}"], lines(ed)
    assert ed.textCursor().blockNumber() == 1


@test
def tab_inserts_to_next_stop():
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QKeyEvent
    ed = editor_with("ab")
    select(ed, 2)
    ed.keyPressEvent(QKeyEvent(QKeyEvent.KeyPress, Qt.Key_Tab, Qt.NoModifier, "\t"))
    assert ed.toPlainText() == "ab  ", repr(ed.toPlainText())
    ed.keyPressEvent(QKeyEvent(QKeyEvent.KeyPress, Qt.Key_Backspace, Qt.NoModifier, "\b"))
    assert ed.toPlainText() == "ab ", repr(ed.toPlainText())


@test
def smart_home():
    ed = editor_with("    abc")
    select(ed, 6)
    ed._smart_home(False)
    assert ed.textCursor().position() == 4
    ed._smart_home(False)
    assert ed.textCursor().position() == 0


@test
def go_to_line_out_of_range():
    ed = editor_with("a\nb\nc")
    ed.go_to_line(999)
    assert ed.textCursor().blockNumber() == 2
    ed.go_to_line(-5)
    assert ed.textCursor().blockNumber() == 0


@test
def find_count_case_word_regex():
    ed = editor_with("Cat cat category CAT")
    assert ed.highlight_matches("cat")[0] == 4
    assert ed.highlight_matches("cat", case=True)[0] == 2
    assert ed.highlight_matches("cat", word=True)[0] == 3
    assert ed.highlight_matches(r"c\w+", regex=True)[0] == 4
    assert ed.highlight_matches("(", regex=True)[0] == -1, "まちがった式で -1 にならない"
    assert ed.highlight_matches("", regex=True)[0] == 0


@test
def find_zero_length_regex_does_not_hang():
    ed = editor_with("a\nb\nc\n" * 100)
    t = time.time()
    count, _ = ed.highlight_matches("^", regex=True)
    assert time.time() - t < 2 * SLOW, "時間がかかりすぎ"
    assert ed.find_next("x*", regex=True) in (True, False)


@test
def find_next_wraps_and_backward():
    ed = editor_with("one two one")
    select(ed, 0)
    assert ed.find_next("one")
    assert ed.textCursor().selectionStart() == 0
    assert ed.find_next("one")
    assert ed.textCursor().selectionStart() == 8
    assert ed.find_next("one")  # 最後まで行ったら最初へ
    assert ed.textCursor().selectionStart() == 0
    assert ed.find_next("one", backward=True)
    assert ed.textCursor().selectionStart() == 8
    assert not ed.find_next("zzz")


@test
def replace_current_and_all():
    ed = editor_with("a1 a2 a3")
    select(ed, 0)
    ed.find_next("a(\\d)", regex=True)
    ed.replace_current("a(\\d)", "b$1", regex=True)
    assert ed.toPlainText() == "b1 a2 a3", ed.toPlainText()
    n = ed.replace_all("A", "c")
    assert n == 2 and ed.toPlainText() == "b1 c2 c3", ed.toPlainText()
    ed.undo()
    assert ed.toPlainText() == "b1 a2 a3", "すべて置換を元に戻せない"
    assert ed.replace_all("(", "x", regex=True) == 0
    assert ed.replace_all("$", "\\", regex=False) == 0


@test
def replace_with_special_chars_non_regex():
    ed = editor_with("price")
    n = ed.replace_all("price", r"$1 \n \1")
    assert n == 1 and ed.toPlainText() == r"$1 \n \1", ed.toPlainText()


# =====================================================================
# メイン画面
# =====================================================================
@test
def open_same_file_twice_makes_one_tab():
    w = new_window()
    p = write("same.txt", b"x")
    w.open_path(p)
    w.open_path(p.upper())
    assert len(w.tabs) == 1, len(w.tabs)
    close_window(w)


@test
def open_errors_do_not_crash():
    w = new_window()
    assert w.open_path(path("missing.txt")) is None
    assert w.open_path(write("bin2.dat", b"\x00\x00\x01")) is None
    assert not w.tabs
    close_window(w)


@test
def open_folder_path_sets_sidebar():
    w = new_window()
    os.makedirs(path("proj"), exist_ok=True)
    w.open_path(path("proj"))
    assert w.sidebar.folder and os.path.samefile(w.sidebar.folder, path("proj"))
    close_window(w)


@test
def empty_untitled_tab_is_replaced_by_opened_file():
    w = new_window()
    w.new_tab()
    w.open_path(write("r.txt", b"r"))
    assert len(w.tabs) == 1 and w.tabs[0].path
    close_window(w)


@test
def close_dirty_tab_choices():
    w = new_window()
    p = write("dirty.txt", b"old")
    tab = w.open_path(p)
    tab.editor.insertPlainText("new ")
    ANSWERS["close"] = "cancel"
    assert not w.close_tab(0) and len(w.tabs) == 1
    ANSWERS["close"] = "save"
    assert w.close_tab(0) and not w.tabs
    assert open(p, "rb").read() == b"new old"
    tab = w.open_path(p)
    tab.editor.insertPlainText("zzz")
    ANSWERS["close"] = "discard"
    assert w.close_tab(0)
    assert open(p, "rb").read() == b"new old"
    ANSWERS["close"] = "discard"
    close_window(w)


@test
def save_as_untitled_and_language_detect():
    w = new_window()
    tab = w.new_tab("print(1)\n")
    ANSWERS["save_as"] = path("saved.py")
    assert w.save_as(tab)
    ANSWERS["save_as"] = None
    assert tab.path and tab.editor.lang.key == "python" and not tab.modified
    assert open(path("saved.py"), "rb").read() == b"print(1)\r\n"
    close_window(w)


@test
def save_as_cancel_keeps_tab():
    w = new_window()
    tab = w.new_tab()
    tab.editor.insertPlainText("x")
    ANSWERS["save_as"] = None
    assert not w.save(tab)
    assert tab.path is None and tab.modified
    close_window(w)


@test
def save_error_does_not_crash_and_autosave_is_quiet():
    w = new_window()
    os.makedirs(path("gone"), exist_ok=True)
    p = os.path.join(path("gone"), "f.txt")
    with open(p, "w") as f:
        f.write("a")
    tab = w.open_path(p)
    shutil.rmtree(path("gone"))
    tab.editor.insertPlainText("b")
    ANSWERS["warnings"].clear()
    w.settings["autosave"] = True
    w.autosave()
    assert not ANSWERS["warnings"], "自動保存の失敗でダイアログが出た: {}".format(ANSWERS["warnings"])
    w.settings["autosave"] = False
    assert not w.save(tab)
    assert ANSWERS["warnings"], "手動保存の失敗が知らされない"
    close_window(w)


@test
def encoding_and_eol_change_are_saved():
    w = new_window()
    p = write("enc.txt", "テスト\n".encode("utf-8"))
    tab = w.open_path(p)
    w._set_encoding(tab, "cp932")
    w._set_eol(tab, "CRLF")
    assert tab.modified
    assert w.save(tab)
    assert open(p, "rb").read() == "テスト\r\n".encode("cp932")
    close_window(w)


@test
def reopen_with_encoding():
    w = new_window()
    p = write("mojibake.txt", "シフトJIS".encode("cp932"))
    tab = w.open_path(p)
    assert tab.encoding == "cp932"
    w._reopen_with(tab, "utf-8")
    assert tab.encoding == "utf-8"
    w._reopen_with(tab, "cp932")
    assert tab.editor.toPlainText() == "シフトJIS"
    close_window(w)


@test
def external_change_reloads_clean_tab():
    w = new_window()
    p = write("ext.txt", b"v1")
    tab = w.open_path(p)
    wait(300)
    time.sleep(0.05)
    with open(p, "wb") as f:
        f.write(b"v2 from outside")
    wait(int(1200 * SLOW))
    assert tab.editor.toPlainText() == "v2 from outside", tab.editor.toPlainText()
    assert not tab.modified
    # 2回目の変更も拾えるか (監視が外れていないか)
    with open(p, "wb") as f:
        f.write(b"v3")
    wait(int(1200 * SLOW))
    assert tab.editor.toPlainText() == "v3", tab.editor.toPlainText()
    close_window(w)


@test
def external_change_keeps_dirty_tab():
    w = new_window()
    p = write("ext2.txt", b"v1")
    tab = w.open_path(p)
    tab.editor.insertPlainText("mine ")
    wait(300)
    with open(p, "wb") as f:
        f.write(b"theirs")
    wait(int(1200 * SLOW))
    assert tab.editor.toPlainText() == "mine v1", "編集中の内容が上書きされた"
    close_window(w)


@test
def own_save_does_not_trigger_reload_message():
    w = new_window()
    p = write("own.txt", b"a")
    tab = w.open_path(p)
    tab.editor.insertPlainText("b")
    w.save(tab, quiet=True)
    wait(800)
    assert tab.editor.toPlainText() == "ba"
    assert not (w.toast.isVisible() and "読み込み直し" in w.toast.text()), w.toast.text()
    close_window(w)


@test
def session_restores_tabs_unsaved_text_and_settings():
    w = new_window()
    p = write("sess.md", "# x\n".encode("utf-8"))
    t1 = w.open_path(p)
    t2 = w.new_tab()
    t2.editor.insertPlainText("まだ保存していない 🍑")
    w.toggle_theme()
    w.zoom(3)
    w.tabbar.setCurrentIndex(0)
    select(t1.editor, 2)
    w.close()  # 本物と同じく、未保存のまま閉じる
    w.deleteLater()
    wait(30)

    w2 = new_window(keep_session=True)
    assert len(w2.tabs) == 2, len(w2.tabs)
    assert w2.tabs[0].path and os.path.samefile(w2.tabs[0].path, p)
    assert w2.tabs[1].editor.toPlainText() == "まだ保存していない 🍑"
    assert w2.tabs[1].modified
    assert w2.theme.dark and w2.settings["font_size"] == 15.0
    assert w2.tabs[0].editor.textCursor().position() == 2
    assert w2.tabbar.currentIndex() == 0
    w2.toggle_theme()
    w2.zoom(0)
    for _ in range(len(w2.tabs)):
        w2.close_tab(0)
    close_window(w2)


@test
def session_survives_broken_file():
    with open(session.session_path(), "w", encoding="utf-8") as f:
        f.write("{ this is not json")
    w = new_window(keep_session=True)
    assert not w.tabs
    close_window(w)


@test
def session_skips_deleted_files():
    p = write("del.txt", b"x")
    w = new_window()
    w.open_path(p)
    w.save_session()
    close_window(w)
    os.remove(p)
    w2 = new_window(keep_session=True)
    assert not w2.tabs
    close_window(w2)


@test
def tabs_move_cycle_and_reopen():
    w = new_window()
    a = w.open_path(write("ta.txt", b"a"))
    b = w.open_path(write("tb.txt", b"b"))
    c = w.open_path(write("tc.txt", b"c"))
    w.tabbar.moveTab(0, 2)
    assert [t.name for t in w.tabs] == ["tb.txt", "tc.txt", "ta.txt"], [t.name for t in w.tabs]
    w.tabbar.setCurrentIndex(0)
    w.cycle_tab(-1)
    assert w.current() is a
    assert w.stack.currentWidget() is a.editor
    w.close_tab(w.tabs.index(a))
    w.reopen_closed()
    assert w.current().name == "ta.txt"
    close_window(w)


@test
def find_bar_flow_in_window():
    w = new_window()
    tab = w.new_tab("apple banana apple")
    w.open_find(True)
    w.findbar.find_edit.setText("apple")
    wait(20)
    assert w.findbar.count.text().endswith("/2"), w.findbar.count.text()
    w.findbar.replace_edit.setText("peach")
    w.replace_all()
    assert tab.editor.toPlainText() == "peach banana peach"
    w.close_find()
    assert not w.findbar.isVisible()
    w.close_tab(0)
    w.open_find(False)  # タブがないときに検索しても落ちない
    w.find_next(False)
    close_window(w)


@test
def zoom_bounds_and_wrap_toggle():
    w = new_window()
    w.new_tab("x")
    for _ in range(100):
        w.zoom(1)
    assert w.settings["font_size"] == 40.0
    for _ in range(100):
        w.zoom(-1)
    assert w.settings["font_size"] == 7.0
    w.zoom(0)
    before = w.settings["wrap"]
    w.toggle_wrap()
    assert w.settings["wrap"] != before
    w.toggle_wrap()
    close_window(w)


@test
def autosave_saves_after_typing():
    w = new_window()
    p = write("auto.txt", b"a")
    tab = w.open_path(p)
    w.settings["autosave"] = True
    tab.editor.insertPlainText("z")
    wait(1800)
    w.settings["autosave"] = False
    assert open(p, "rb").read() == b"za", open(p, "rb").read()
    assert not tab.modified
    close_window(w)


@test
def large_file_opens_quickly():
    line = "def function_{0}(x):  # コメント {0}\n    return x * {0} + 'text'\n"
    p = path("big.py")
    with open(p, "w", encoding="utf-8") as f:
        for i in range(25000):
            f.write(line.format(i))
    w = new_window()
    t = time.time()
    tab = w.open_path(p)
    wait(10)
    elapsed = time.time() - t
    assert tab is not None
    assert elapsed < 1.5 * SLOW, "5万行のファイルを開くのに {:.1f} 秒かかった".format(elapsed)
    assert tab.editor.lang.key == "plain", "大きなファイルで色分けがオフにならない"
    t = time.time()
    tab.editor.insertPlainText("x")
    wait(10)
    assert time.time() - t < 0.5 * SLOW, "大きなファイルで1文字入れるのが遅い"
    close_window(w)


@test
def normal_size_code_is_highlighted_quickly():
    line = "def function_{0}(x):  # コメント {0}\n    return x * {0} + 'text'\n"
    p = path("mid.py")
    with open(p, "w", encoding="utf-8") as f:
        for i in range(2500):
            f.write(line.format(i))
    w = new_window()
    t = time.time()
    tab = w.open_path(p)
    wait(10)
    elapsed = time.time() - t
    assert tab.editor.lang.key == "python"
    assert elapsed < 1.0 * SLOW, "5000行のファイルを開くのに {:.1f} 秒かかった".format(elapsed)
    close_window(w)


@test
def utf16_file_opens_and_saves_in_window():
    w = new_window()
    p = write("u16w.txt", b"\xff\xfe" + "あ\r\nい".encode("utf-16-le"))
    tab = w.open_path(p)
    assert tab.encoding == "utf-16-le" and tab.editor.toPlainText() == "あ\nい"
    tab.editor.insertPlainText("🍑")
    assert w.save(tab)
    assert open(p, "rb").read() == b"\xff\xfe" + "🍑あ\r\nい".encode("utf-16-le")
    close_window(w)


@test
def long_single_line():
    w = new_window()
    p = write("long.txt", ("あいうえお" * 40000).encode("utf-8"))
    t = time.time()
    tab = w.open_path(p)
    wait(10)
    assert tab is not None and time.time() - t < 3.0 * SLOW
    close_window(w)


@test
def noise_texture_is_valid():
    from momoeditor import glass
    glass._NOISE = None
    t = time.time()
    pm = glass.noise_pixmap()
    assert time.time() - t < 0.05 * SLOW, "粒の模様を作るのが遅い"
    img = pm.toImage()
    assert pm.width() == 192 and pm.height() == 192
    alphas = {img.pixelColor(x, 5).alpha() for x in range(192)}
    assert max(alphas) <= 9 and len(alphas) > 3, alphas


@test
def sidebar_without_folder_is_lazy_and_safe():
    w = new_window()
    assert w.sidebar.model is None, "フォルダを開く前からファイル一覧を読み込んでいる"
    w.sidebar.select_path(path("x.txt"))  # 落ちない
    os.makedirs(path("lazy"), exist_ok=True)
    p = os.path.join(path("lazy"), "a.txt")
    with open(p, "w") as f:
        f.write("a")
    w.set_folder(path("lazy"))
    assert w.sidebar.model is not None
    wait(300)
    w.open_path(p)
    w.sidebar.select_path(p)
    close_window(w)


@test
def close_folder_keeps_tabs_and_is_remembered():
    w = new_window()
    assert not w.a_close_folder.isEnabled(), "フォルダがないのに「閉じる」が押せる"
    w.close_folder()  # 開いていなくても落ちない
    os.makedirs(path("closeme"), exist_ok=True)
    p = os.path.join(path("closeme"), "keep.txt")
    with open(p, "w") as f:
        f.write("k")
    w.set_folder(path("closeme"))
    w.open_path(p)
    assert w.a_close_folder.isEnabled() and w.sidebar.folder_row.isVisible()
    w.sidebar.close_btn.click()
    assert w.sidebar.folder is None and w.sidebar.model is None, "フォルダが閉じていない"
    assert w.sidebar.empty.isVisible() and not w.sidebar.tree.isVisible()
    assert len(w.tabs) == 1, "フォルダを閉じたらタブまで閉じた"
    assert not w.a_close_folder.isEnabled()
    w.save_session()
    close_window(w)
    w2 = new_window(keep_session=True)
    assert w2.sidebar.folder is None, "閉じたフォルダが次に開いたとき戻ってきた"
    w2.set_folder(path("closeme"))  # もう一度開ける
    assert w2.sidebar.model is not None and w2.sidebar.tree.isVisible()
    close_window(w2)


@test
def missing_recent_file_is_removed():
    w = new_window()
    p = write("gone-soon.txt", b"x")
    w.open_path(p)
    w.close_tab(0)
    os.remove(p)
    assert any(os.path.normcase(r) == os.path.normcase(p) for r in w.recent)
    w.open_path(p)
    assert not any(os.path.normcase(r) == os.path.normcase(p) for r in w.recent)
    close_window(w)


@test
def find_highlight_updates_after_typing():
    w = new_window()
    tab = w.new_tab()
    tab.editor.insertPlainText("aaa")
    w.open_find(False)
    w.findbar.find_edit.setText("a")
    wait(20)
    assert w.findbar.count.text().endswith("/3"), w.findbar.count.text()
    tab.editor.insertPlainText("a")
    wait(400)
    assert w.findbar.count.text().endswith("/4"), w.findbar.count.text()
    close_window(w)


@test
def typing_with_find_open_is_fast():
    line = "def function_{0}(x):\n    return x * {0}\n"
    w = new_window()
    tab = w.new_tab("".join(line.format(i) for i in range(2500)), lang="python")
    w.open_find(False)
    w.findbar.find_edit.setText("return")
    wait(20)
    t = time.time()
    for _ in range(20):
        tab.editor.insertPlainText("x")
        app.processEvents()
    per = (time.time() - t) / 20 * 1000
    assert per < 20 * SLOW, "検索バーを開いたまま打つと 1 文字 {:.0f} ms".format(per)
    close_window(w)


# =====================================================================
# パス表示・タブの右クリック・透明度ボタン
# =====================================================================
@test
def path_bar_shows_current_file():
    w = new_window()
    assert not w.pathbar.isVisible(), "タブがないのにパスが出ている"
    p = write("pathbar.txt", b"x")
    w.open_path(p)
    assert w.pathbar.isVisible() and os.path.samefile(w.pathbar.path(), p)
    t = w.new_tab()
    assert w.pathbar.path() == "" and "まだ保存していません" in w.pathbar.label.text()
    t.editor.insertPlainText("y")
    ANSWERS["save_as"] = path("pathbar2.txt")
    w.save_as(t)
    ANSWERS["save_as"] = None
    assert os.path.samefile(w.pathbar.path(), path("pathbar2.txt"))
    w.copy_path()
    assert os.path.samefile(QApplication.clipboard().text(), path("pathbar2.txt"))
    close_window(w)


def three_tabs(w):
    return [w.open_path(write("ct{}.txt".format(i), b"x")) for i in range(4)]


@test
def close_other_right_saved_and_all_tabs():
    w = new_window()
    a, b, c, d = three_tabs(w)
    w.close_tabs([t for t in w.tabs if t is not b])
    assert w.tabs == [b]
    a, c, d = (w.open_path(path("ct0.txt")), w.open_path(path("ct2.txt")), w.open_path(path("ct3.txt")))
    w.close_tabs(w.tabs[w.tabs.index(a) + 1:])
    assert w.tabs == [b, a], [t.name for t in w.tabs]
    a.editor.insertPlainText("dirty")
    w.close_tabs([t for t in w.tabs if not t.modified])
    assert w.tabs == [a]
    ANSWERS["close"] = "cancel"
    w.new_tab()
    assert not w.close_tabs(list(w.tabs)), "キャンセルしたのに閉じ続けた"
    assert a in w.tabs
    ANSWERS["close"] = "discard"
    assert w.close_tabs(list(w.tabs)) and not w.tabs
    close_window(w)


@test
def glass_button_and_menu_stay_in_sync():
    w = new_window()
    menu_items = [a.text() for a in w.btn_glass.menu().actions()]
    assert menu_items == ["しっかり", "ふつう", "すけすけ"], menu_items
    w.glass_actions["clear"].trigger()
    assert w.settings["glass"] == "clear" and w.glass_actions["clear"].isChecked()
    w.set_glass("normal")
    assert w.glass_actions["normal"].isChecked()
    close_window(w)


# =====================================================================
# アップデート
# =====================================================================
@test
def version_compare():
    assert updater.parse_version("v0.2.10") == (0, 2, 10)
    assert updater.is_newer("0.2.0", "0.1.9")
    assert updater.is_newer("v0.1.10", "0.1.9")
    assert updater.is_newer("1.0", "0.9.9")
    assert not updater.is_newer("0.1.0", "0.1.0")
    assert not updater.is_newer("0.1", "0.1.0")
    assert not updater.is_newer("0.0.9", "0.1.0")
    assert not updater.is_newer("garbage", "0.1.0")


def fake_release(version, data=None, digest=True, prerelease=False):
    """手元のファイルで、GitHub の Releases の返事をまねる。"""
    import hashlib, json
    from PySide6.QtCore import QUrl
    data = data if data is not None else b"MZ fake installer " + version.encode()
    exe = write("momoeditor-setup-{}.exe".format(version), data)
    body = {
        "tag_name": "v" + version, "draft": False, "prerelease": prerelease,
        "body": "新しい機能 ♡", "html_url": "https://example.invalid/release",
        "assets": [
            {"name": "other.zip", "browser_download_url": "x", "size": 1},
            {"name": os.path.basename(exe), "size": len(data),
             "browser_download_url": QUrl.fromLocalFile(exe).toString(),
             "digest": ("sha256:" + hashlib.sha256(data).hexdigest()) if digest else None},
        ],
    }
    j = write("latest-{}.json".format(version), json.dumps(body).encode("utf-8"))
    return QUrl.fromLocalFile(j).toString(), exe


def run_check(url, current="0.1.0"):
    u = updater.Updater(current, latest_url=url)
    box = {}
    u.checked.connect(lambda info: box.setdefault("info", info))
    u.check_failed.connect(lambda msg: box.setdefault("error", msg))
    u.check()
    end = time.time() + 5
    while not box and time.time() < end:
        wait(20)
    return u, box


@test
def update_check_finds_newer_version():
    url, _ = fake_release("0.9.0")
    _, box = run_check(url)
    info = box.get("info")
    assert info and info["version"] == "0.9.0" and info["name"] == "momoeditor-setup-0.9.0.exe", box
    assert len(info["sha256"]) == 64


@test
def update_check_ignores_same_old_and_prerelease():
    url, _ = fake_release("0.1.0")
    assert run_check(url)[1].get("info", "x") is None
    url, _ = fake_release("0.0.5")
    assert run_check(url)[1].get("info", "x") is None
    url, _ = fake_release("0.9.1", prerelease=True)
    assert run_check(url)[1].get("info", "x") is None


@test
def update_check_failure_is_reported():
    from PySide6.QtCore import QUrl
    _, box = run_check(QUrl.fromLocalFile(path("no-such.json")).toString())
    assert "error" in box, box


def run_download(info):
    u = updater.Updater("0.1.0")
    box = {}
    u.downloaded.connect(lambda p: box.setdefault("path", p))
    u.download_failed.connect(lambda m: box.setdefault("error", m))
    u.download(info)
    end = time.time() + 5
    while not box and time.time() < end:
        wait(20)
    return box


@test
def update_download_verifies_sha256():
    data = os.urandom(300_000)
    url, exe = fake_release("0.9.2", data=data)
    info = run_check(url)[1]["info"]
    box = run_download(info)
    assert "path" in box, box
    assert open(box["path"], "rb").read() == data
    os.remove(box["path"])
    # 指紋がちがう (すり替えられた) ときは中止して、ファイルも残さない
    info = dict(info, sha256="0" * 64)
    box = run_download(info)
    assert "error" in box and "本物" in box["error"], box
    assert not os.path.exists(os.path.join(os.path.dirname(box.get("path", exe)), info["name"] + ".part"))
    # 指紋が公開されていないときも中止する
    box = run_download(dict(info, sha256=""))
    assert "error" in box, box


@test
def update_download_cancel_is_silent():
    url, _ = fake_release("0.9.3", data=os.urandom(2_000_000))
    info = run_check(url)[1]["info"]
    u = updater.Updater("0.1.0")
    box = {}
    u.downloaded.connect(lambda p: box.setdefault("path", p))
    u.download_failed.connect(lambda m: box.setdefault("error", m))
    u.download(info)
    u.cancel()
    wait(300)
    assert not box, "やめたのにエラーや完了が知らされた: {}".format(box)
    part = os.path.join(updater.download_folder(), info["name"] + ".part")
    assert not os.path.exists(part), "途中のファイルが残っている"


@test
def update_downloads_are_cleaned_up():
    folder = updater.download_folder()
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, "momoeditor-setup-0.0.1.exe"), "wb") as f:
        f.write(b"old")
    updater.cleanup_downloads()
    assert not os.path.exists(folder), os.listdir(folder)
    updater.cleanup_downloads()  # 2回目も落ちない


@test
def update_installer_arguments():
    args = updater.Updater.install_args()
    assert "/SILENT" in args and "/UPDATE=1" in args and "/VERYSILENT" not in args


@test
def update_badge_and_skip():
    w = new_window()
    info = {"version": "9.9.9", "notes": "", "page": "x", "name": "a.exe", "url": "x", "size": 1, "sha256": "a"}
    w._manual_check = False
    w._update_checked(info)
    assert w.st_update.isVisible() and "9.9.9" in w.st_update.text()
    assert w.settings["last_update_check"] > 0
    w.settings["skip_version"] = "9.9.9"
    w.st_update.hide()
    w._update_checked(info)
    assert not w.st_update.isVisible(), "スキップしたバージョンを知らせている"
    w.settings["skip_version"] = ""
    close_window(w)


@test
def theme_toggle_twice_returns():
    w = new_window()
    w.new_tab("x")
    first = w.theme.name
    w.toggle_theme()
    w.toggle_theme()
    assert w.theme.name == first
    close_window(w)


def main():
    data = QStandardPaths.writableLocation(QStandardPaths.AppDataLocation)
    if "momoeditor-tests" in data and os.path.isdir(data):
        shutil.rmtree(data, ignore_errors=True)
    # テストはファイル読み込み時に登録済み。ここでは結果を出すだけ
    ok = sum(1 for r in RESULTS if r[0])
    for passed, name, err in RESULTS:
        print(("OK  " if passed else "NG  ") + name)
        if not passed:
            print("    " + err.strip().splitlines()[-1])
    print("\n{} / {} 件 成功".format(ok, len(RESULTS)))
    shutil.rmtree(TMP, ignore_errors=True)
    return 0 if ok == len(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
