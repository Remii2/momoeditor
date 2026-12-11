"""リキッドグラス風の見た目: 窓のすりガラス、背景、ガラスのパネル。"""

import ctypes
import math
import random
import sys

from PySide6.QtCore import QEasingCurve, QPoint, QPointF, QPropertyAnimation, QRectF, Qt, QTimer
from PySide6.QtGui import (QBrush, QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPen,
                           QPixmap, QRadialGradient)
from PySide6.QtWidgets import QFrame, QGraphicsOpacityEffect, QLabel, QWidget

# Windows の DWM (画面の合成) の設定番号
DWMWA_USE_IMMERSIVE_DARK_MODE = 20
DWMWA_WINDOW_CORNER_PREFERENCE = 33
DWMWA_SYSTEMBACKDROP_TYPE = 38
DWMSBT_TRANSIENTWINDOW = 3  # Acrylic (すりガラス)


class _MARGINS(ctypes.Structure):
    _fields_ = [("left", ctypes.c_int), ("right", ctypes.c_int),
                ("top", ctypes.c_int), ("bottom", ctypes.c_int)]


def backdrop_supported():
    """Windows 11 22H2 以降なら、窓の後ろをすりガラスにできる。"""
    if sys.platform != "win32":
        return False
    try:
        return sys.getwindowsversion().build >= 22621
    except Exception:
        return False


def apply_backdrop(widget, dark):
    """窓をすりガラスにする。うまくいけば True。"""
    if sys.platform != "win32":
        return False
    try:
        hwnd = int(widget.winId())
        dwm = ctypes.windll.dwmapi
        val = ctypes.c_int(1 if dark else 0)
        dwm.DwmSetWindowAttribute(hwnd, DWMWA_USE_IMMERSIVE_DARK_MODE, ctypes.byref(val), 4)
        corner = ctypes.c_int(2)  # 角を丸く
        dwm.DwmSetWindowAttribute(hwnd, DWMWA_WINDOW_CORNER_PREFERENCE, ctypes.byref(corner), 4)
        if not backdrop_supported():
            return False
        margins = _MARGINS(-1, -1, -1, -1)
        dwm.DwmExtendFrameIntoClientArea(hwnd, ctypes.byref(margins))
        kind = ctypes.c_int(DWMSBT_TRANSIENTWINDOW)
        res = dwm.DwmSetWindowAttribute(hwnd, DWMWA_SYSTEMBACKDROP_TYPE, ctypes.byref(kind), 4)
        return res == 0
    except Exception:
        return False


def _c(rgba):
    return QColor(*rgba)


_FALLOFF = None


def _falloff():
    """ふんわり消えるカーブ (ガウス曲線)。直線で消すと境目に輪っかが見えるため。"""
    global _FALLOFF
    if _FALLOFF is None:
        end = math.exp(-4.0)
        _FALLOFF = [(i / 16, (math.exp(-4.0 * (i / 16) ** 2) - end) / (1 - end)) for i in range(17)]
    return _FALLOFF


def soft_gradient(grad, rgba, strength=1.0):
    """グラデーションに、なめらかに消えていく色を入れる。"""
    r, g, b, a = rgba
    for t, f in _falloff():
        grad.setColorAt(t, QColor(r, g, b, max(0, min(255, round(a * f * strength)))))
    return grad


_NOISE = None


def noise_pixmap():
    """とても細かい粒の模様。グラデーションの色の段差 (縞) を目立たなくする。"""
    global _NOISE
    if _NOISE is None:
        rnd = random.Random(20261212)
        size = 192
        n = size * size
        # 1 ピクセルずつ作ると遅いので、バイト列でまとめて作る
        level = rnd.randbytes(n).translate(bytes(0 if i < 128 else 255 for i in range(256)))
        alpha = rnd.randbytes(n).translate(bytes(i * 10 // 256 for i in range(256)))
        buf = bytearray(n * 4)  # 並び順は B, G, R, A
        buf[0::4] = level
        buf[1::4] = level
        buf[2::4] = level
        buf[3::4] = alpha
        img = QImage(bytes(buf), size, size, size * 4, QImage.Format_ARGB32).copy()
        _NOISE = QPixmap.fromImage(img)
    return _NOISE


def _bokeh(dark):
    """背景にちらばる、ふんわりした玉とリング。ガラスの屈折が分かりやすくなる。
    (x, y, 半径, 色, 濃さ, リングか) — 位置と半径は窓に対する割合。"""
    rnd = random.Random(1212)
    colors = ([(255, 110, 190), (160, 110, 255), (90, 210, 230), (255, 255, 255)] if dark else
              [(255, 255, 255), (255, 92, 170), (190, 120, 255), (255, 160, 120)])
    items = []
    for i in range(22):
        ring = i % 4 == 0
        items.append((rnd.uniform(0.0, 1.0), rnd.uniform(0.0, 1.0),
                      rnd.uniform(0.025, 0.09) if not ring else rnd.uniform(0.04, 0.11),
                      colors[i % len(colors)],
                      rnd.randint(60, 120) if not dark else rnd.randint(22, 50), ring))
    return items


class Backdrop(QWidget):
    """窓いっぱいの背景。パステルのまるい色と、ボケの玉をふんわり重ねる。
    描いた結果は画像として取っておき、ガラスのパネルが屈折させて映すのに使う。"""

    def __init__(self, theme, parent=None):
        super().__init__(parent)
        self.theme = theme
        self._translucent = False
        self._cache = None
        self._cache_key = None
        self.version = 0
        self.setAttribute(Qt.WA_StyledBackground, False)

    @property
    def translucent(self):
        return self._translucent

    @translucent.setter
    def translucent(self, on):
        if on != self._translucent:
            self._translucent = on
            self.invalidate()

    def invalidate(self):
        self._cache = None
        self.update()
        for panel in self.findChildren(GlassPanel):
            panel.update()

    def set_theme(self, theme):
        self.theme = theme
        self.invalidate()

    def resizeEvent(self, event):
        self._cache = None
        super().resizeEvent(event)

    def cache(self):
        """今の背景の画像。必要なときだけ描き直す。"""
        key = (self.width(), self.height(), self.devicePixelRatioF())
        if self._cache is None or self._cache_key != key:
            self._cache = self._render(key[2])
            self._cache_key = key
            self.version += 1
        return self._cache

    def _render(self, dpr):
        t = self.theme
        w, h = max(1, self.width()), max(1, self.height())
        pm = QPixmap(round(w * dpr), round(h * dpr))
        pm.setDevicePixelRatio(dpr)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(0, 0, w, h)
        alpha = t.base_alpha if self._translucent else 255
        p.fillRect(rect, QColor(t.base[0], t.base[1], t.base[2], alpha))
        size = max(w, h)
        for x, y, r, rgba in t.blobs:
            g = soft_gradient(QRadialGradient(QPointF(x * w, y * h), r * size), rgba)
            p.fillRect(rect, QBrush(g))
        for x, y, r, (cr, cg, cb), a, ring in _bokeh(t.dark):
            c = QPointF(x * w, y * h)
            rad = r * size
            if ring:
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(QColor(cr, cg, cb, a), max(2.0, rad * 0.08)))
                p.drawEllipse(c, rad, rad)
            else:
                g = QRadialGradient(c, rad)
                g.setColorAt(0.0, QColor(cr, cg, cb, a))
                g.setColorAt(0.75, QColor(cr, cg, cb, int(a * 0.8)))
                g.setColorAt(0.92, QColor(cr, cg, cb, int(a * 0.95)))
                g.setColorAt(1.0, QColor(cr, cg, cb, 0))
                p.setPen(Qt.NoPen)
                p.setBrush(QBrush(g))
                p.drawEllipse(c, rad, rad)
        p.drawTiledPixmap(rect.toAlignedRect(), noise_pixmap())
        p.end()
        return pm

    def paintEvent(self, event):
        p = QPainter(self)
        p.setCompositionMode(QPainter.CompositionMode_Source)
        p.drawPixmap(0, 0, self.cache())
        p.end()


class GlassPanel(QFrame):
    """ガラスのパネル。上がつやっと明るく、ふちが光る。"""

    # 屈折の強さ: ふちで後ろの景色がずれる最大のピクセル数
    REFRACT_EDGE = 26.0
    REFRACT_RINGS = 7

    def __init__(self, theme, radius=20, parent=None, solid=False):
        super().__init__(parent)
        self.theme = theme
        self.radius = radius
        self.solid = solid  # True なら透けないピンクの紙 (エディタ用)
        self._rkey = None
        self._rpix = None
        self.setAttribute(Qt.WA_StyledBackground, False)

    def set_theme(self, theme):
        self.theme = theme
        self._rkey = None
        self.update()

    def moveEvent(self, event):
        super().moveEvent(event)
        self.update()

    # ---------- 屈折 ----------
    def _backdrop(self):
        """後ろにある背景。ほかのパネルの上に乗っているときは屈折させない。"""
        w = self.parentWidget()
        while w is not None:
            if isinstance(w, GlassPanel):
                return None
            if isinstance(w, Backdrop):
                return w
            w = w.parentWidget()
        return None

    def _round_path(self, rect, inset):
        r = rect.adjusted(inset, inset, -inset, -inset)
        rad = max(min(self.radius, rect.height() / 2) - inset, 0.0)
        path = QPainterPath()
        if r.width() > 0 and r.height() > 0:
            path.addRoundedRect(r, rad, rad)
        return path

    def _refraction(self):
        """後ろの背景を、ぼかしてレンズのように曲げた画像。位置や大きさが変わったときだけ作る。"""
        bd = self._backdrop()
        if bd is None or self.width() < 4 or self.height() < 4:
            return None
        src = bd.cache()
        origin = self.mapTo(bd, QPoint(0, 0))
        dpr = self.devicePixelRatioF()
        key = (bd.version, origin.x(), origin.y(), self.width(), self.height(), dpr)
        if key == self._rkey:
            return self._rpix

        w, h = self.width(), self.height()
        margin = 24
        # 1) 後ろの背景を少し広めに切り出して、小さくしてぼかす
        aw, ah = w + margin * 2, h + margin * 2
        shrink = 6
        small = QPixmap(max(1, aw // shrink), max(1, ah // shrink))
        small.fill(Qt.transparent)
        sp = QPainter(small)
        sp.setRenderHint(QPainter.SmoothPixmapTransform)
        sp.scale(1 / shrink, 1 / shrink)
        sp.drawPixmap(QPointF(-(origin.x() - margin), -(origin.y() - margin)), src)
        sp.end()

        # 2) ぼかした背景を、ふちほど強く曲げて映す
        out = QPixmap(round(w * dpr), round(h * dpr))
        out.setDevicePixelRatio(dpr)
        out.fill(Qt.transparent)
        p = QPainter(out)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        rect = QRectF(0, 0, w, h)
        target = QRectF(-margin, -margin, aw, ah)
        cx, cy = w / 2, h / 2
        band = min(self.REFRACT_EDGE * 1.6, h * 0.45, w * 0.45)
        n = self.REFRACT_RINGS

        def draw_scaled(clip, shift):
            # 中心から外へ押し広げると、ふちでは内側の景色が映る (レンズのように)
            sx = cx / max(cx - min(shift, cx * 0.6), 1.0)
            sy = cy / max(cy - min(shift, cy * 0.6), 1.0)
            p.save()
            p.setClipPath(clip)
            p.translate(cx, cy)
            p.scale(sx, sy)
            p.translate(-cx, -cy)
            p.drawPixmap(target, small, QRectF(small.rect()))
            p.restore()

        # まんなか: ほんの少しだけ拡大
        draw_scaled(self._round_path(rect, band), 3.0)
        # ふちのリング: 外側ほど大きくずらす
        for i in range(n):
            outer = self._round_path(rect, band * i / n)
            inner = self._round_path(rect, band * (i + 1) / n)
            ring = outer.subtracted(inner)
            f = 1.0 - (i + 0.5) / n
            draw_scaled(ring, 3.0 + self.REFRACT_EDGE * f * f)
        p.end()
        self._rkey, self._rpix = key, out
        return out

    def paintEvent(self, event):
        t = self.theme
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.75, 0.75, -0.75, -0.75)
        rad = min(self.radius, r.height() / 2)
        path = QPainterPath()
        path.addRoundedRect(r, rad, rad)

        bt = t.glass_border_bottom
        if self.solid:
            # 透けない、単色のピンクの紙
            p.fillPath(path, QColor(t.editor_bg))
        else:
            refr = self._refraction()
            if refr is not None:
                p.save()
                p.setClipPath(path)
                p.drawPixmap(0, 0, refr)
                p.restore()
            fill = QLinearGradient(r.topLeft(), r.bottomLeft())
            fill.setColorAt(0.0, _c(t.glass_top))
            fill.setColorAt(1.0, _c(t.glass_bottom))
            p.save()
            if refr is not None:
                p.setOpacity(0.62)  # 屈折が見えるように、くもりを少し薄く
            p.fillPath(path, QBrush(fill))
            p.restore()

            # 左上のつや
            sheen = QRadialGradient(QPointF(r.left() + r.width() * 0.18, r.top()),
                                    max(r.width(), r.height()) * 0.7)
            p.fillPath(path, QBrush(soft_gradient(sheen, t.sheen)))

            # 細かい粒で、グラデーションの縞をなじませる
            p.save()
            p.setClipPath(path)
            p.setOpacity(0.7)
            p.drawTiledPixmap(r.toAlignedRect(), noise_pixmap())
            p.restore()

            # 下側に差し込む光 (ガラスの底で光が集まるように見せる)
            band = min(r.height() * 0.35, 60.0)
            glow = QLinearGradient(QPointF(0, r.bottom()), QPointF(0, r.bottom() - band))
            glow.setColorAt(0.0, QColor(bt[0], bt[1], bt[2], int(bt[3] * 0.35)))
            glow.setColorAt(1.0, QColor(bt[0], bt[1], bt[2], 0))
            p.fillPath(path, QBrush(glow))

        # 光るふち: 左上が一番明るく、右下にもう一度光が回り込む
        top = t.glass_border_top
        border = QLinearGradient(r.topLeft(), r.bottomRight())
        border.setColorAt(0.0, _c(top))
        border.setColorAt(0.45, QColor(top[0], top[1], top[2], int(top[3] * 0.25)))
        border.setColorAt(0.8, QColor(bt[0], bt[1], bt[2], int(bt[3] * 0.6)))
        border.setColorAt(1.0, _c(bt))
        p.setPen(QPen(QBrush(border), 1.5))
        p.drawPath(path)

        # 内側の細いハイライト (ガラスの厚み)
        inner = QPainterPath()
        ir = r.adjusted(2.2, 2.2, -2.2, -2.2)
        inner.addRoundedRect(ir, max(rad - 2.2, 0), max(rad - 2.2, 0))
        hi = QLinearGradient(ir.topLeft(), ir.bottomLeft())
        hi.setColorAt(0.0, QColor(top[0], top[1], top[2], int(top[3] * 0.65)))
        hi.setColorAt(0.18, QColor(top[0], top[1], top[2], 0))
        hi.setColorAt(0.85, QColor(top[0], top[1], top[2], 0))
        hi.setColorAt(1.0, QColor(top[0], top[1], top[2], int(top[3] * 0.3)))
        p.setPen(QPen(QBrush(hi), 1.0))
        p.drawPath(inner)
        p.end()


class Toast(QLabel):
    """画面の下にふわっと出る、お知らせ。"""

    def __init__(self, parent):
        super().__init__(parent)
        self.setAlignment(Qt.AlignCenter)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.effect = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self.effect)
        self.anim = QPropertyAnimation(self.effect, b"opacity", self)
        self.anim.setEasingCurve(QEasingCurve.OutCubic)
        self.timer = QTimer(self, singleShot=True, timeout=self._fade_out)
        self.hide()

    def set_theme(self, theme):
        self.setStyleSheet(
            "QLabel {{ color: white; font-weight: bold; padding: 9px 20px; border-radius: 17px;"
            " background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {}, stop:1 {}); }}".format(
                theme.accent, theme.accent2))

    def show_message(self, text, ms=1800):
        self.setText(text)
        self.adjustSize()
        par = self.parentWidget()
        self.move((par.width() - self.width()) // 2, par.height() - self.height() - 64)
        self.raise_()
        self.show()
        self.anim.stop()
        self.anim.setDuration(180)
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(1.0)
        self.anim.start()
        self.timer.start(ms)

    def _fade_out(self):
        self.anim.stop()
        self.anim.setDuration(400)
        self.anim.setStartValue(1.0)
        self.anim.setEndValue(0.0)
        self.anim.finished.connect(self._hide_once)
        self.anim.start()

    def _hide_once(self):
        try:
            self.anim.finished.disconnect(self._hide_once)
        except (RuntimeError, TypeError):
            pass
        if self.effect.opacity() < 0.05:
            self.hide()
