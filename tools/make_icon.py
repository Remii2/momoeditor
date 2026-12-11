"""momoeditor のアイコン(桃)を描いて PNG と ICO に書き出すスクリプト。

使い方:  python tools/make_icon.py
"""

import struct
import sys
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QPointF, QRectF, Qt
from PySide6.QtGui import (QBrush, QColor, QGuiApplication, QImage, QLinearGradient,
                           QPainter, QPainterPath, QPen, QRadialGradient)

OUT = Path(__file__).resolve().parent.parent / "momoeditor" / "resources"


def draw_peach(size: int) -> QImage:
    img = QImage(size, size, QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    s = size / 256.0
    p.scale(s, s)

    # 実 (ハートを丸くしたような形)
    body = QPainterPath()
    body.moveTo(128, 70)
    body.cubicTo(90, 34, 22, 52, 24, 128)
    body.cubicTo(26, 196, 82, 236, 128, 236)
    body.cubicTo(174, 236, 230, 196, 232, 128)
    body.cubicTo(234, 52, 166, 34, 128, 70)
    grad = QRadialGradient(QPointF(96, 110), 170)
    grad.setColorAt(0.0, QColor("#ffe0ea"))
    grad.setColorAt(0.45, QColor("#ff9ec0"))
    grad.setColorAt(1.0, QColor("#ff4f8b"))
    p.fillPath(body, QBrush(grad))

    # ほっぺのような赤み
    blush = QRadialGradient(QPointF(170, 170), 70)
    blush.setColorAt(0.0, QColor(255, 90, 120, 120))
    blush.setColorAt(1.0, QColor(255, 90, 120, 0))
    p.fillPath(body, QBrush(blush))

    # まんなかの筋
    crease = QPainterPath()
    crease.moveTo(128, 74)
    crease.cubicTo(116, 120, 118, 180, 132, 228)
    p.setPen(QPen(QColor(230, 60, 110, 150), 6, Qt.SolidLine, Qt.RoundCap))
    p.drawPath(crease)

    # つやつやのハイライト
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(255, 255, 255, 170))
    p.drawEllipse(QRectF(56, 96, 34, 52))
    p.setBrush(QColor(255, 255, 255, 220))
    p.drawEllipse(QRectF(64, 104, 14, 20))

    # 葉っぱ
    leaf = QPainterPath()
    leaf.moveTo(132, 66)
    leaf.cubicTo(150, 22, 206, 14, 226, 30)
    leaf.cubicTo(206, 66, 164, 82, 132, 66)
    lg = QLinearGradient(QPointF(132, 66), QPointF(226, 30))
    lg.setColorAt(0.0, QColor("#4cc38a"))
    lg.setColorAt(1.0, QColor("#a6ec9a"))
    p.fillPath(leaf, QBrush(lg))
    p.setPen(QPen(QColor(40, 150, 100, 160), 4, Qt.SolidLine, Qt.RoundCap))
    p.drawLine(QPointF(140, 62), QPointF(206, 34))

    # 枝
    p.setPen(QPen(QColor("#8a5a44"), 9, Qt.SolidLine, Qt.RoundCap))
    p.drawLine(QPointF(126, 74), QPointF(118, 40))
    p.end()
    return img


def png_bytes(img: QImage) -> bytes:
    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QIODevice.WriteOnly)
    img.save(buf, "PNG")
    return bytes(ba)


def write_ico(path: Path, sizes):
    """PNG 形式の画像を複数サイズ入れた ICO ファイルを書く。"""
    images = [png_bytes(draw_peach(s)) for s in sizes]
    header = struct.pack("<HHH", 0, 1, len(sizes))
    offset = 6 + 16 * len(sizes)
    entries = b""
    for s, data in zip(sizes, images):
        dim = 0 if s >= 256 else s
        entries += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
    path.write_bytes(header + entries + b"".join(images))


def main():
    app = QGuiApplication(sys.argv)  # noqa: F841 (描画に必要)
    OUT.mkdir(parents=True, exist_ok=True)
    draw_peach(256).save(str(OUT / "icon.png"))
    draw_peach(512).save(str(OUT / "icon-512.png"))
    write_ico(OUT / "icon.ico", [16, 24, 32, 48, 64, 128, 256])
    print("書き出しました:", OUT)


if __name__ == "__main__":
    main()
