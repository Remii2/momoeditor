"""プログラムの色分け(シンタックスハイライト)。"""

import os
import re

from PySide6.QtCore import QRegularExpression
from PySide6.QtGui import QColor, QFont, QSyntaxHighlighter, QTextCharFormat


def _words(s):
    return r"\b(?:" + "|".join(sorted(set(s.split()), key=len, reverse=True)) + r")\b"


def _iwords(s):
    return r"(?i)\b(?:" + "|".join(sorted(set(s.split()), key=len, reverse=True)) + r")\b"


C_KEYWORDS = """
if else for while do switch case default break continue return goto try catch finally throw throws
new delete class struct enum union interface implements extends public private protected static
final abstract virtual override const let var function async await yield import export from as
package namespace using typedef sizeof typeof instanceof in of void int char short long float double
bool boolean byte unsigned signed auto register volatile extern inline template typename operator
friend this super self fn mut pub impl trait where mod crate use match loop move ref dyn type
func go defer chan map range select fallthrough readonly get set debugger with lambda val fun when
is object companion sealed data suspend internal open lateinit init constructor static_cast
dynamic_cast reinterpret_cast nullptr string String
"""
C_CONSTS = "true false null undefined NaN Infinity nil None True False"

PY_KEYWORDS = """and as assert async await break class continue def del elif else except finally for
from global if import in is lambda nonlocal not or pass raise return try while with yield match case"""
PY_BUILTINS = """print len range open int str float list dict set tuple bool type isinstance enumerate
zip map filter sorted sum min max abs input super object Exception ValueError TypeError KeyError
round reversed any all hasattr getattr setattr format repr iter next"""

PHP_KEYWORDS = """abstract and array as break callable case catch class clone const continue declare
default do echo else elseif empty enddeclare endfor endforeach endif endswitch endwhile extends final
finally fn for foreach function global goto if implements include include_once instanceof insteadof
interface isset list match namespace new or print private protected public readonly require
require_once return static switch throw trait try unset use var while xor yield"""

SQL_KEYWORDS = """select from where insert into values update set delete create table drop alter add
column index primary key foreign references join left right inner outer on group by order having
limit offset as and or not null is in like between distinct union all exists case when then else end
default auto_increment int integer varchar text date datetime timestamp boolean float double char
database use show describe if begin commit rollback grant"""

SHELL_KEYWORDS = """if then else elif fi for do done while until case esac function return in echo
exit set export local read shift break continue param foreach elseif switch try catch finally throw
call goto not exist errorlevel equ neq lss leq gtr geq"""


class Lang:
    """1つの言語の色分けルール。"""

    def __init__(self, key, name, exts=(), line=(), block=None, strings=("\"", "'"),
                 multiline=(), keywords="", consts="", builtins="", extras_first=(),
                 extras=(), prefix="", funcs=True, comment_line=None, comment_block=None,
                 filenames=()):
        self.key, self.name, self.exts, self.filenames = key, name, exts, filenames
        self.comment_line = comment_line if comment_line is not None else (line[0] if line else None)
        self.comment_block = comment_block or block
        self.ml = list(multiline)
        if block:
            self.ml.insert(0, (block[0], block[1], "comment"))
        groups = []  # (名前, 正規表現, 書式)
        for i, (start, end, fmt) in enumerate(self.ml):
            pre = prefix if fmt == "string" else ""
            groups.append(("ml{}".format(i),
                           pre + re.escape(start) + ".*?(?:" + re.escape(end) + "|$)", fmt))
        for i, pat in enumerate(extras_first):
            groups.append(("xf{}".format(i), pat[0], pat[1]))
        for i, c in enumerate(line):
            pat = c if c.startswith("(") else re.escape(c) + ".*"
            groups.append(("lc{}".format(i), pat, "comment"))
        for i, q in enumerate(strings):
            qq = re.escape(q)
            groups.append(("s{}".format(i),
                           prefix + qq + r"(?:\\.|[^" + qq + r"\\])*(?:" + qq + "|$)", "string"))
        for i, pat in enumerate(extras):
            groups.append(("x{}".format(i), pat[0], pat[1]))
        groups.append(("num", r"\b(?:0[xX][0-9a-fA-F_]+|0[bB][01_]+|\d[\d_]*(?:\.\d+)?(?:[eE][+-]?\d+)?)\w*", "number"))
        if keywords:
            groups.append(("kw", keywords, "keyword"))
        if consts:
            groups.append(("const", consts, "const"))
        if builtins:
            groups.append(("bi", builtins, "builtin"))
        if funcs:
            groups.append(("fn", r"\b[A-Za-z_][\w]*(?=\s*\()", "func"))
        # 各パターンの中には番号付きのグループがないので、
        # 一致したときの lastCapturedIndex() で、どのパターンか分かる
        pattern = "|".join("(?<{}>{})".format(n, p) for n, p, _ in groups)
        self.regex = QRegularExpression(pattern, QRegularExpression.UseUnicodePropertiesOption)
        if not self.regex.isValid():
            raise ValueError("{}: {}".format(key, self.regex.errorString()))
        if self.regex.captureCount() != len(groups):
            raise ValueError("{}: パターンの中に番号付きグループがあります".format(key))
        self.groups = [(n, f) for n, _, f in groups]
        self.ml_end = [QRegularExpression(re.escape(e)) for _, e, _ in self.ml]


_C_LIKE = dict(line=("//",), block=("/*", "*/"), keywords=_words(C_KEYWORDS), consts=_words(C_CONSTS))

LANGS = {}


def _add(lang):
    LANGS[lang.key] = lang


_add(Lang("plain", "テキスト", exts=("txt", "log", "text"), strings=(), funcs=False))
_add(Lang("python", "Python", exts=("py", "pyw", "pyi"), line=("#",), prefix=r"(?:(?<!\w)[rRbBuUfF]{1,2})?",
          multiline=(('"""', '"""', "string"), ("'''", "'''", "string")),
          keywords=_words(PY_KEYWORDS), consts=_words("True False None self cls"),
          builtins=_words(PY_BUILTINS), extras_first=((r"@[\w.]+", "deco"),)))
_add(Lang("javascript", "JavaScript / TypeScript",
          exts=("js", "mjs", "cjs", "jsx", "ts", "tsx", "mts", "cts", "vue", "svelte"),
          multiline=(("`", "`", "string"),), extras=((r"@\w+", "deco"),), **_C_LIKE))
_add(Lang("c", "C / C++ / C# / Java",
          exts=("c", "h", "cpp", "cc", "cxx", "hpp", "hh", "cs", "java", "kt", "kts", "swift", "dart",
                "scala", "groovy", "gradle", "m", "mm"),
          extras_first=((r"^\s*#\s*\w+", "deco"),), extras=((r"@\w+", "deco"),), **_C_LIKE))
_add(Lang("go", "Go", exts=("go",), multiline=(("`", "`", "string"),), **_C_LIKE))
_add(Lang("rust", "Rust", exts=("rs",), strings=("\"",),
          extras=((r"'(?:\\.|[^'\\])'", "string"), (r"'[A-Za-z_]\w*", "deco"), (r"\b\w+!", "func"),
                  (r"#!?\[[^\]]*\]", "deco")), **_C_LIKE))
_add(Lang("json", "JSON", exts=("json", "jsonc", "json5", "ipynb", "webmanifest"), strings=(),
          line=("//",), block=("/*", "*/"),
          extras=((r'"(?:\\.|[^"\\])*"(?=\s*:)', "prop"), (r'"(?:\\.|[^"\\])*"?', "string")),
          consts=_words("true false null"), funcs=False))
_HTML = dict(multiline=(("<!--", "-->", "comment"),),
             extras_first=((r"</?[A-Za-z][\w:.-]*|/?>|<!DOCTYPE[^>]*>?", "tag"),),
             extras=((r"[\w:@.-]+(?=\s*=)", "attr"), (r"&#?\w+;", "const")), funcs=False,
             comment_block=("<!--", "-->"))
_add(Lang("html", "HTML / XML", exts=("html", "htm", "xhtml", "xml", "svg", "xaml", "csproj", "plist"),
          **_HTML))
_add(Lang("php", "PHP", exts=("php", "phtml"), line=(r"(?<![:\w/])//.*", r"(?<![\w&'\"])#(?!\[).*"),
          block=("/*", "*/"), comment_line="//",
          multiline=(("<!--", "-->", "comment"),),
          extras_first=((r"<\?(?:php|=)?|\?>", "deco"), (r"\$\w+", "var"),
                        (r"</?[A-Za-z][\w:.-]*|/?>|<!DOCTYPE[^>]*>?", "tag")),
          extras=((r"[\w:@.-]+(?=\s*=[\"'])", "attr"),),
          keywords=_iwords(PHP_KEYWORDS), consts=_iwords("true false null")))
_add(Lang("css", "CSS", exts=("css", "scss", "sass", "less"), line=(), block=("/*", "*/"),
          extras_first=((r"#[0-9a-fA-F]{3,8}\b", "number"), (r"@[\w-]+", "keyword"),
                        (r"!important", "keyword"), (r"--[\w-]+", "var")),
          extras=((r"[\w-]+(?=\s*:(?!:)[^;{]*(?:;|$))", "prop"), (r"\.[A-Za-z_][\w-]*", "func"),
                  (r"#[A-Za-z_][\w-]*", "func"), (r"::?[\w-]+", "deco"), (r"[\w-]+(?=\()", "builtin")),
          funcs=False))
_add(Lang("markdown", "Markdown", exts=("md", "markdown", "mdx"), strings=(),
          multiline=(("```", "```", "code"),),
          extras_first=((r"^#{1,6}\s.*", "heading"), (r"^\s*>.*", "quote"),
                        (r"^\s*(?:[-*+]|\d+[.)])(?=\s)", "keyword"), (r"^(?:---|\*\*\*|___)\s*$", "op")),
          extras=((r"`[^`]+`", "code"), (r"\*\*[^*]+\*\*|__[^_]+__", "bold"),
                  (r"(?<![*\w])\*[^*\s][^*]*\*(?!\*)|(?<![_\w])_[^_\s][^_]*_(?!\w)", "italic"),
                  (r"!?\[[^\]]*\]\([^)]*\)", "link"), (r"https?://\S+", "link")),
          funcs=False, comment_block=("<!--", "-->")))
_add(Lang("sql", "SQL", exts=("sql",), line=("--", "#"), block=("/*", "*/"), comment_line="--",
          strings=("'", "\"", "`"), keywords=_iwords(SQL_KEYWORDS), consts=_iwords("true false null")))
_add(Lang("config", "設定ファイル (INI / YAML / TOML)",
          exts=("ini", "cfg", "conf", "toml", "yaml", "yml", "env", "properties", "gitignore",
                "gitattributes", "editorconfig", "reg"),
          filenames=(".gitignore", ".gitattributes", ".editorconfig", ".env"),
          line=(r"(?:^\s*[#;].*|(?<=\s)#.*)",), comment_line="#",
          extras_first=((r"^\s*\[[^\]]*\]", "tag"), (r"^\s*-(?=\s)", "op"),
                        (r"^\s*[\w.\-\"' ]+?(?=\s*[=:](?:\s|$))", "prop")),
          consts=_iwords("true false yes no on off null none"), funcs=False))
_add(Lang("shell", "シェル / バッチ / PowerShell",
          exts=("sh", "bash", "zsh", "ps1", "psm1", "psd1", "bat", "cmd"),
          line=(r"(?:(?<![\w$])#.*|(?i)^\s*@?rem\b.*|^\s*::.*)",), comment_line="#",
          block=("<#", "#>"),
          extras_first=((r"\$\{?[\w:]+\}?|%[\w~]+%|%%\w|![\w]+!", "var"),),
          keywords=_iwords(SHELL_KEYWORDS), consts=_iwords("true false null")))

LANG_NAMES = [(k, v.name) for k, v in LANGS.items()]


def detect_lang(path):
    if not path:
        return "plain"
    name = os.path.basename(path).lower()
    for key, lang in LANGS.items():
        if name in lang.filenames:
            return key
    ext = name.rsplit(".", 1)[-1] if "." in name else ""
    for key, lang in LANGS.items():
        if ext in lang.exts:
            return key
    return "plain"


def _u16len(s):
    return len(s.encode("utf-16-le")) // 2


class Highlighter(QSyntaxHighlighter):
    def __init__(self, document, theme, lang="plain"):
        super().__init__(document)
        self.lang = LANGS.get(lang, LANGS["plain"])
        self.formats = {}
        self.set_theme(theme, rehighlight=False)

    def set_theme(self, theme, rehighlight=True):
        self.formats = {}
        for name, (color, style) in theme.syntax.items():
            f = QTextCharFormat()
            f.setForeground(QColor(color))
            if "bold" in style:
                f.setFontWeight(QFont.Bold)
            if "italic" in style:
                f.setFontItalic(True)
            if "underline" in style:
                f.setFontUnderline(True)
            self.formats[name] = f
        if rehighlight:
            self.rehighlight()

    def set_lang(self, key):
        self.lang = LANGS.get(key, LANGS["plain"])
        self.rehighlight()

    def highlightBlock(self, text):
        lang = self.lang
        self.setCurrentBlockState(0)
        if lang.key == "plain" or not text:
            prev = self.previousBlockState()
            if prev > 0 and lang.key != "plain":
                self.setCurrentBlockState(prev)
            return
        pos = 0
        prev = self.previousBlockState()
        if prev > 0 and prev - 1 < len(lang.ml):
            _, end, fmt = lang.ml[prev - 1]
            m = lang.ml_end[prev - 1].match(text)
            if not m.hasMatch():
                self.setFormat(0, _u16len(text), self.formats.get(fmt, QTextCharFormat()))
                self.setCurrentBlockState(prev)
                return
            pos = m.capturedEnd()
            self.setFormat(0, pos, self.formats.get(fmt, QTextCharFormat()))

        groups, formats = lang.groups, self.formats
        it = lang.regex.globalMatch(text, pos)
        while it.hasNext():
            m = it.next()
            gi = m.lastCapturedIndex()
            if gi < 1:
                continue
            name, fmt = groups[gi - 1]
            if fmt:
                self.setFormat(m.capturedStart(gi), m.capturedLength(gi), formats[fmt])
            if name[0] == "m" and name[1] == "l":
                i = int(name[2:])
                s, e, _ = lang.ml[i]
                cap = m.captured(gi)
                if len(cap) < len(s) + len(e) or not cap.endswith(e):
                    self.setCurrentBlockState(i + 1)
