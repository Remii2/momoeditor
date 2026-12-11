"""行番号つきのエディタ本体。"""

import re

from PySide6.QtCore import QRect, QSize, Qt, Signal
from PySide6.QtGui import (QColor, QFont, QPainter, QTextCursor, QTextDocument, QTextFormat,
                           QTextOption)
from PySide6.QtWidgets import QFrame, QPlainTextEdit, QTextEdit, QWidget

from .highlighter import LANGS, Highlighter

BRACKETS = {"(": ")", "[": "]", "{": "}"}


def u16len(s):
    return len(s.encode("utf-16-le")) // 2


class LineNumberArea(QWidget):
    def __init__(self, editor):
        super().__init__(editor)
        self.editor = editor

    def sizeHint(self):
        return QSize(self.editor.line_area_width(), 0)

    def paintEvent(self, event):
        self.editor.paint_line_numbers(event)


class CodeEditor(QPlainTextEdit):
    zoom_requested = Signal(int)

    def __init__(self, theme, parent=None):
        super().__init__(parent)
        self.theme = theme
        self.tab_size = 4
        self.search_selections = []
        self.highlighter = Highlighter(self.document(), theme)
        self.line_area = LineNumberArea(self)

        self.setFrameShape(QFrame.NoFrame)
        self.viewport().setAutoFillBackground(False)
        self.setBackgroundVisible(False)
        self.setTabChangesFocus(False)
        self.document().setDocumentMargin(10)

        self.blockCountChanged.connect(self._update_margins)
        self.updateRequest.connect(self._update_line_area)
        self.cursorPositionChanged.connect(self.refresh_selections)
        self._update_margins()
        self.refresh_selections()

    # ---------- 見た目 ----------
    def set_theme(self, theme):
        self.theme = theme
        self.highlighter.set_theme(theme)
        self.refresh_selections()
        self.line_area.update()

    def set_lang(self, key):
        self.highlighter.set_lang(key)

    @property
    def lang(self):
        return self.highlighter.lang

    def set_editor_font(self, families, size):
        f = QFont()
        f.setFamilies(families)
        f.setPointSizeF(size)
        f.setStyleHint(QFont.Monospace)
        self.setFont(f)
        self.line_area.setFont(f)
        self.set_tab_size(self.tab_size)
        self._update_margins()

    def set_tab_size(self, n):
        self.tab_size = n
        self.setTabStopDistance(self.fontMetrics().horizontalAdvance(" ") * n)

    def set_wrap(self, on):
        self.setLineWrapMode(QPlainTextEdit.WidgetWidth if on else QPlainTextEdit.NoWrap)
        self.setWordWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)

    # ---------- 行番号 ----------
    def line_area_width(self):
        digits = max(3, len(str(self.blockCount())))
        return 22 + self.fontMetrics().horizontalAdvance("9") * digits

    def _update_margins(self, *_):
        self.setViewportMargins(self.line_area_width(), 0, 0, 0)

    def _update_line_area(self, rect, dy):
        if dy:
            self.line_area.scroll(0, dy)
        else:
            self.line_area.update(0, rect.y(), self.line_area.width(), rect.height())
        if rect.contains(self.viewport().rect()):
            self._update_margins()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        cr = self.contentsRect()
        self.line_area.setGeometry(QRect(cr.left(), cr.top(), self.line_area_width(), cr.height()))

    def paint_line_numbers(self, event):
        p = QPainter(self.line_area)
        width = self.line_area.width()
        current = self.textCursor().blockNumber()
        block = self.firstVisibleBlock()
        number = block.blockNumber()
        top = round(self.blockBoundingGeometry(block).translated(self.contentOffset()).top())
        bottom = top + round(self.blockBoundingRect(block).height())
        height = self.fontMetrics().height()
        normal, bold = QFont(self.font()), QFont(self.font())
        bold.setBold(True)
        soft, accent = QColor(self.theme.line_number), QColor(self.theme.line_number_current)
        while block.isValid() and top <= event.rect().bottom():
            if block.isVisible() and bottom >= event.rect().top():
                is_cur = number == current
                p.setFont(bold if is_cur else normal)
                p.setPen(accent if is_cur else soft)
                p.drawText(0, top, width - 12, height, Qt.AlignRight | Qt.AlignVCenter, str(number + 1))
            block = block.next()
            top = bottom
            bottom = top + round(self.blockBoundingRect(block).height())
            number += 1
        p.end()

    # ---------- 選択の強調 ----------
    def refresh_selections(self):
        sels = []
        cur = QTextEdit.ExtraSelection()
        cur.format.setBackground(QColor(*self.theme.current_line))
        cur.format.setProperty(QTextFormat.FullWidthSelection, True)
        cur.cursor = self.textCursor()
        cur.cursor.clearSelection()
        sels.append(cur)
        sels.extend(self.search_selections)
        self.setExtraSelections(sels)
        self.line_area.update()

    # ---------- キー操作 ----------
    def wheelEvent(self, event):
        if event.modifiers() & Qt.ControlModifier:
            self.zoom_requested.emit(1 if event.angleDelta().y() > 0 else -1)
            event.accept()
            return
        super().wheelEvent(event)

    def keyPressEvent(self, event):
        key, mods = event.key(), event.modifiers()
        plain = mods in (Qt.NoModifier, Qt.KeypadModifier)
        if key == Qt.Key_Tab and plain:
            c = self.textCursor()
            if c.hasSelection() and self._spans_lines(c):
                self.indent_lines()
            else:
                col = c.positionInBlock()
                c.insertText(" " * (self.tab_size - col % self.tab_size))
            return
        if key == Qt.Key_Backtab:
            self.indent_lines(outdent=True)
            return
        if key in (Qt.Key_Return, Qt.Key_Enter) and (plain or mods == Qt.ShiftModifier):
            self._newline_with_indent()
            return
        if key == Qt.Key_Home and mods in (Qt.NoModifier, Qt.ShiftModifier):
            self._smart_home(mods == Qt.ShiftModifier)
            return
        if key == Qt.Key_Backspace and plain:
            c = self.textCursor()
            if not c.hasSelection():
                before = c.block().text()[:c.positionInBlock()]
                if before and before.strip(" ") == "" and len(before) >= 1:
                    n = len(before) % self.tab_size or self.tab_size
                    n = min(n, len(before))
                    c.movePosition(QTextCursor.Left, QTextCursor.KeepAnchor, n)
                    c.removeSelectedText()
                    return
        super().keyPressEvent(event)

    def _spans_lines(self, c):
        doc = self.document()
        return doc.findBlock(c.selectionStart()) != doc.findBlock(c.selectionEnd())

    def _newline_with_indent(self):
        c = self.textCursor()
        line = c.block().text()
        col = c.positionInBlock()
        before, after = line[:col], line[col:]
        indent = re.match(r"[ \t]*", line).group(0)
        stripped = before.rstrip()
        extra = ""
        if stripped.endswith(tuple(BRACKETS)) or (self.lang.key == "python" and stripped.endswith(":")):
            extra = " " * self.tab_size
        c.beginEditBlock()
        if c.hasSelection():
            c.removeSelectedText()
        closing = after.lstrip()[:1]
        if extra and stripped and BRACKETS.get(stripped[-1]) == closing:
            c.insertText("\n" + indent + extra)
            keep = c.position()
            c.insertText("\n" + indent)
            c.setPosition(keep)
        else:
            c.insertText("\n" + indent + extra)
        c.endEditBlock()
        self.setTextCursor(c)
        self.ensureCursorVisible()

    def _smart_home(self, select):
        c = self.textCursor()
        text = c.block().text()
        first = len(text) - len(text.lstrip())
        target = 0 if c.positionInBlock() == first else first
        mode = QTextCursor.KeepAnchor if select else QTextCursor.MoveAnchor
        c.setPosition(c.block().position() + u16len(text[:target]), mode)
        self.setTextCursor(c)

    # ---------- 行の操作 ----------
    def _selected_blocks(self):
        c = self.textCursor()
        doc = self.document()
        b1 = doc.findBlock(c.selectionStart())
        b2 = doc.findBlock(c.selectionEnd())
        if c.hasSelection() and c.selectionEnd() == b2.position() and b2 != b1:
            b2 = b2.previous()
        return b1, b2

    def _blocks(self, b1, b2):
        b = b1
        while b.isValid():
            yield b
            if b == b2:
                break
            b = b.next()

    def _select_blocks(self, start_pos, b2):
        c = self.textCursor()
        c.setPosition(start_pos)
        c.setPosition(b2.position() + b2.length() - 1, QTextCursor.KeepAnchor)
        self.setTextCursor(c)

    def indent_lines(self, outdent=False):
        b1, b2 = self._selected_blocks()
        had_sel = self.textCursor().hasSelection()
        edit = QTextCursor(self.document())
        edit.beginEditBlock()
        for b in list(self._blocks(b1, b2)):
            cur = QTextCursor(b)
            if outdent:
                t = b.text()
                n = 0
                while n < self.tab_size and n < len(t) and t[n] == " ":
                    n += 1
                if n == 0 and t.startswith("\t"):
                    n = 1
                if n:
                    cur.movePosition(QTextCursor.Right, QTextCursor.KeepAnchor, n)
                    cur.removeSelectedText()
            else:
                if b.text().strip() or b1 == b2:
                    cur.insertText(" " * self.tab_size)
        edit.endEditBlock()
        if had_sel:
            self._select_blocks(b1.position(), b2)

    def toggle_comment(self):
        lang = self.lang
        b1, b2 = self._selected_blocks()
        blocks = list(self._blocks(b1, b2))
        edit = QTextCursor(self.document())
        if lang.comment_line:
            mark = lang.comment_line
            lines = [b for b in blocks if b.text().strip()]
            if not lines:
                return
            remove = all(b.text().lstrip().startswith(mark) for b in lines)
            indent = min(len(b.text()) - len(b.text().lstrip()) for b in lines)
            edit.beginEditBlock()
            for b in lines:
                t = b.text()
                cur = QTextCursor(b)
                if remove:
                    i = len(t) - len(t.lstrip())
                    n = len(mark) + (1 if t[i + len(mark):i + len(mark) + 1] == " " else 0)
                    cur.setPosition(b.position() + u16len(t[:i]))
                    cur.setPosition(b.position() + u16len(t[:i + n]), QTextCursor.KeepAnchor)
                    cur.removeSelectedText()
                else:
                    cur.setPosition(b.position() + u16len(t[:indent]))
                    cur.insertText(mark + " ")
            edit.endEditBlock()
        elif lang.comment_block:
            start, end = lang.comment_block
            first, last = blocks[0], blocks[-1]
            ft, lt = first.text(), last.text()
            edit.beginEditBlock()
            if ft.lstrip().startswith(start) and lt.rstrip().endswith(end):
                cur = QTextCursor(last)
                stripped = lt.rstrip()
                cut = len(end) + (1 if stripped[:-len(end)].endswith(" ") else 0)
                cur.setPosition(last.position() + u16len(stripped[:len(stripped) - cut]))
                cur.setPosition(last.position() + u16len(stripped), QTextCursor.KeepAnchor)
                cur.removeSelectedText()
                ft = first.text()
                i = len(ft) - len(ft.lstrip())
                n = len(start) + (1 if ft[i + len(start):i + len(start) + 1] == " " else 0)
                cur = QTextCursor(first)
                cur.setPosition(first.position() + u16len(ft[:i]))
                cur.setPosition(first.position() + u16len(ft[:i + n]), QTextCursor.KeepAnchor)
                cur.removeSelectedText()
            else:
                cur = QTextCursor(last)
                cur.movePosition(QTextCursor.EndOfBlock)
                cur.insertText(" " + end)
                i = len(ft) - len(ft.lstrip())
                cur = QTextCursor(first)
                cur.setPosition(first.position() + u16len(ft[:i]))
                cur.insertText(start + " ")
            edit.endEditBlock()

    def move_lines(self, up):
        b1, b2 = self._selected_blocks()
        doc = self.document()
        if up and not b1.previous().isValid():
            return
        if not up and not b2.next().isValid():
            return
        text = "\n".join(b.text() for b in self._blocks(b1, b2))
        start = b1.position()
        end = b2.position() + b2.length() - 1
        c = QTextCursor(doc)
        c.beginEditBlock()
        if up:
            prev = b1.previous()
            new_start = prev.position()
            c.setPosition(prev.position())
            c.setPosition(end, QTextCursor.KeepAnchor)
            c.insertText(text + "\n" + prev.text())
        else:
            nxt = b2.next()
            ntext = nxt.text()
            c.setPosition(start)
            c.setPosition(nxt.position() + nxt.length() - 1, QTextCursor.KeepAnchor)
            c.insertText(ntext + "\n" + text)
            new_start = start + u16len(ntext) + 1
        c.endEditBlock()
        sel = self.textCursor()
        sel.setPosition(new_start)
        sel.setPosition(new_start + u16len(text), QTextCursor.KeepAnchor)
        self.setTextCursor(sel)

    def duplicate_lines(self):
        b1, b2 = self._selected_blocks()
        text = "\n".join(b.text() for b in self._blocks(b1, b2))
        c = QTextCursor(self.document())
        c.setPosition(b2.position() + b2.length() - 1)
        c.insertText("\n" + text)
        start = b2.position() + b2.length()
        sel = self.textCursor()
        sel.setPosition(start)
        sel.setPosition(start + u16len(text), QTextCursor.KeepAnchor)
        self.setTextCursor(sel)

    def go_to_line(self, line):
        line = max(1, min(line, self.blockCount()))
        block = self.document().findBlockByNumber(line - 1)
        c = self.textCursor()
        c.setPosition(block.position())
        self.setTextCursor(c)
        self.centerCursor()

    # ---------- 検索 ----------
    def _find_args(self, query, case, regex, word):
        flags = QTextDocument.FindFlag(0)
        if case:
            flags |= QTextDocument.FindCaseSensitively
        if word and not regex:
            flags |= QTextDocument.FindWholeWords
        if regex:
            from PySide6.QtCore import QRegularExpression
            pat = query if not word else r"\b(?:" + query + r")\b"
            rx = QRegularExpression(pat)
            if not case:
                rx.setPatternOptions(QRegularExpression.CaseInsensitiveOption)
            if not rx.isValid():
                return None, flags
            return rx, flags
        return query, flags

    def highlight_matches(self, query, case=False, regex=False, word=False, limit=5000):
        """一致をすべて黄色にして、(件数, 今の位置) を返す。"""
        self.search_selections = []
        if not query:
            self.refresh_selections()
            return 0, 0
        target, flags = self._find_args(query, case, regex, word)
        if target is None:
            self.refresh_selections()
            return -1, 0
        doc = self.document()
        cur = self.textCursor()
        c = QTextCursor(doc)
        count, index = 0, 0
        fmt_color, cur_color = QColor(self.theme.found), QColor(self.theme.found_current)
        while count < limit:
            c = doc.find(target, c, flags)
            if c.isNull():
                break
            if c.selectionStart() == c.selectionEnd():
                c.movePosition(QTextCursor.NextCharacter)
                if c.atEnd():
                    break
                continue
            count += 1
            is_cur = c.selectionStart() == cur.selectionStart() and c.selectionEnd() == cur.selectionEnd()
            if is_cur:
                index = count
            sel = QTextEdit.ExtraSelection()
            sel.format.setBackground(cur_color if is_cur else fmt_color)
            sel.cursor = QTextCursor(c)
            self.search_selections.append(sel)
        self.refresh_selections()
        return count, index

    def find_next(self, query, case=False, regex=False, word=False, backward=False):
        target, flags = self._find_args(query, case, regex, word)
        if target is None or not query:
            return False
        if backward:
            flags |= QTextDocument.FindBackward
        doc = self.document()
        cur = self.textCursor()
        if backward:
            start = QTextCursor(doc)
            start.setPosition(cur.selectionStart())
        else:
            start = QTextCursor(doc)
            start.setPosition(cur.selectionEnd())
        found = doc.find(target, start, flags)
        if found.isNull() or found.selectionStart() == found.selectionEnd():
            wrap = QTextCursor(doc)
            if backward:
                wrap.movePosition(QTextCursor.End)
            found = doc.find(target, wrap, flags)
        if found.isNull() or found.selectionStart() == found.selectionEnd():
            return False
        self.setTextCursor(found)
        self.centerCursor() if not self._cursor_visible() else None
        return True

    def _cursor_visible(self):
        r = self.cursorRect()
        return self.viewport().rect().contains(r)

    @staticmethod
    def _py_pattern(query, case, regex, word):
        pat = query if regex else re.escape(query)
        if word:
            pat = r"\b(?:" + pat + r")\b"
        return re.compile(pat, 0 if case else re.IGNORECASE)

    @staticmethod
    def _py_repl(repl, regex):
        if not regex:
            return lambda m: repl
        return re.sub(r"\$(\d+)", r"\\\1", repl)

    def replace_current(self, query, repl, case=False, regex=False, word=False):
        c = self.textCursor()
        if c.hasSelection():
            try:
                rx = self._py_pattern(query, case, regex, word)
                selected = c.selectedText().replace(" ", "\n")
                m = rx.fullmatch(selected)
                if m:
                    new = rx.sub(self._py_repl(repl, regex), selected, count=1)
                    c.insertText(new)
            except re.error:
                return False
        return self.find_next(query, case, regex, word)

    def replace_all(self, query, repl, case=False, regex=False, word=False):
        try:
            rx = self._py_pattern(query, case, regex, word)
        except re.error:
            return 0
        text = self.toPlainText()
        new, n = rx.subn(self._py_repl(repl, regex), text)
        if n:
            pos = self.textCursor().position()
            scroll = self.verticalScrollBar().value()
            c = QTextCursor(self.document())
            c.beginEditBlock()
            c.select(QTextCursor.Document)
            c.insertText(new)
            c.endEditBlock()
            c.setPosition(min(pos, self.document().characterCount() - 1))
            self.setTextCursor(c)
            self.verticalScrollBar().setValue(scroll)
        return n


def available_langs():
    return [(k, v.name) for k, v in LANGS.items()]
