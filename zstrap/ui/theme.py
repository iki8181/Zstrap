import sys, os, re, json, time, shutil, zipfile, hashlib, subprocess, threading, traceback
import base64, ctypes, queue, stat, datetime, struct, math, random
import urllib.request, urllib.error
from ctypes import wintypes
from PySide6.QtCore import (Qt, QObject, Signal, QTimer, QPropertyAnimation, QEasingCurve,
                            QPoint, QRectF, QSize, QVariantAnimation, QEvent)
from PySide6.QtGui import (QIcon, QPixmap, QPainter, QColor, QLinearGradient, QRadialGradient,
                           QFont, QPen, QBrush, QFontMetrics, QPainterPath, QAction)
from PySide6.QtWidgets import (QApplication, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
                               QListWidget, QListWidgetItem, QStackedWidget, QTableWidget,
                               QTableWidgetItem, QHeaderView, QAbstractItemView, QLineEdit, QCheckBox,
                               QComboBox, QSpinBox, QProgressBar, QFileDialog, QMessageBox, QFrame,
                               QRadioButton, QButtonGroup, QDialog, QScrollArea, QSizePolicy, QSizeGrip,
                               QGraphicsOpacityEffect, QMenu, QStyledItemDelegate, QStyle)

from ..core.config import (
    APP_ICON,
    APP_NAME,
    APP_VER,
    _resource_path,
)

ACCENT = "#e4e2dc"
ACCENT_HI = "#efede8"

CREAM = "#d8d6d0"
CREAM_HI = "#e4e2dc"
CREAM_LINE = "#b9b7b1"
INK = "#0a0a0b"
INK_SOFT = "#2b2b2e"
MUTED_DARK = "#74736d"
STAGE = "#070809"
CARD_BG = "#0e1012"
CARD_BG_HI = "#16181c"
CARD_BORDER = "#2a2d33"
TEXT = "#f2f2ef"
TEXT_DIM = "#9b9ea6"

QSS = """
* { font-family: 'Segoe UI'; font-size: 13.5px; color: #ececee; }
QWidget { background: transparent; }
QWidget#root { background: #070809; }
QDialog { background: #0b0c0e; }
QWidget#pageInner { background: transparent; }
QScrollArea#pageScroll { background: transparent; border: none; }
QScrollArea#pageScroll > QWidget { background: transparent; }
QScrollArea#pageScroll > QWidget > QWidget { background: transparent; }

QFrame#topbar { background: #d8d6d0; border-bottom: 1px solid #a9a7a1; }
QFrame#bottombar { background: #0a0b0d; border-top: 1px solid #1c1e22; }
QFrame#sidebar { background: #d8d6d0; border-right: 1px solid #a9a7a1; }
QFrame#sidebar QLabel { color: #0a0a0b; }
QFrame#sidebar QLabel#menucap { color: #4f4d48; font-size: 10.5px; font-weight: 700; letter-spacing: 1.6px; padding-left: 12px; }
QFrame#sidebar QLabel#brand { color: #0a0a0b; font-size: 14.5px; font-weight: 800; letter-spacing: 0.1px; }
QFrame#sidebar QLabel#ver { color: #5a5852; font-size: 11px; }
QFrame#topbar QLabel#brand { color: #0a0a0b; font-size: 14.5px; font-weight: 800; }
QFrame#topbar QLabel#ver { color: #5a5852; font-size: 11px; }
QLabel#chip { background: #0a0a0b; color: #e4e2dc; font-size: 11px; font-weight: 600; border-radius: 11px; padding: 4px 11px; }
QFrame#bottombar QLabel#sub { color: #8c8f96; font-size: 12.5px; }

QListWidget { background: #0d0f11; border: 1px solid #23262b; border-radius: 12px; outline: 0; padding: 4px; color: #e6e7ea; }
QListWidget::item { padding: 8px 10px; border-radius: 8px; }
QListWidget::item:selected { background: #22252b; color: #ffffff; }
QListWidget#nav { background: transparent; border: none; outline: 0; padding: 0; }
QListWidget#nav::item { padding: 0; margin: 0; border: none; background: transparent; color: #1d1d20; }
QListWidget#nav::item:selected { background: transparent; color: #ffffff; }
QListWidget#nav::item:hover:!selected { background: transparent; color: #0a0a0b; }

QLabel#h1 { font-size: 46px; font-weight: 800; color: #e9e8e3; letter-spacing: -0.8px; }
QLabel#h2 { font-size: 22px; font-weight: 700; color: #e9e8e3; letter-spacing: -0.2px; }
QLabel#sub { color: #9b9ea6; font-size: 13.5px; line-height: 1.45; }
QLabel#eyebrow { color: #8b8e96; font-size: 11px; font-weight: 700; letter-spacing: 1.8px; }

QFrame#card { background: transparent; border: none; }
QLabel#cardt { font-weight: 700; font-size: 15px; color: #e6e5e0; }
QLabel#cardd { color: #9b9ea6; font-size: 13px; }

QPushButton { background: #131518; border: 1px solid #30333a; border-radius: 10px; padding: 9px 16px; color: #ececee; font-weight: 600; min-height: 20px; }
QPushButton:hover { background: #1b1e22; border: 1px solid #5a5e66; }
QPushButton:pressed { background: #0e1012; }
QPushButton:disabled { color: #6a6d75; border-color: #22252a; }
QPushButton#primary { background: #dedcd6; border: 1px solid #dedcd6; color: #0a0a0b; font-weight: 800; }
QPushButton#primary:hover { background: #f2f0eb; border: 1px solid #f2f0eb; color: #000000; }
QPushButton#primary:pressed { background: #c9c7c1; border: 1px solid #c9c7c1; }
QPushButton#danger { background: #171214; border: 1px solid #4a2428; color: #f0a4a8; }
QPushButton#danger:hover { background: #211518; border: 1px solid #6b2f35; color: #ffc2c5; }
QPushButton#ovgear { background: #131518; border: 1px solid #30333a; border-radius: 8px; padding: 0; }
QPushButton#ovgear:hover { background: #1f2126; border: 1px solid #e4e2dc; }

QLineEdit, QSpinBox, QComboBox { background: #111316; border: 1px solid #2a2d33; border-radius: 10px; padding: 8px 12px; color: #f0f1f3; selection-background-color: #e4e2dc; selection-color: #0a0a0b; min-height: 20px; }
QLineEdit:focus, QSpinBox:focus, QComboBox:focus { border: 1px solid #e4e2dc; background: #14171a; }
QLineEdit::placeholder { color: #6f7279; }
QComboBox QAbstractItemView { background: #14161a; color: #f0f1f3; selection-background-color: #e4e2dc; selection-color: #0a0a0b; border: 1px solid #2a2d33; outline: 0; padding: 4px; }
QComboBox::drop-down { border: none; width: 24px; }

QTableWidget { background: #0d0f11; alternate-background-color: #101215; border: 1px solid #23262b; border-radius: 12px; gridline-color: #1b1e22; selection-background-color: #202329; selection-color: #ffffff; }
QTableWidget::item { padding: 8px 10px; color: #e6e7ea; }
QHeaderView::section { background: #121417; border: none; border-bottom: 1px solid #23262b; padding: 10px; color: #9b9ea6; font-weight: 700; font-size: 11.5px; letter-spacing: 0.6px; }
QTableCornerButton::section { background: #121417; border: none; }

QCheckBox { spacing: 8px; }
QCheckBox::indicator { width: 40px; height: 22px; }
QRadioButton { padding: 6px 0; color: #e6e7ea; }
QRadioButton::indicator { width: 16px; height: 16px; border-radius: 8px; border: 1.5px solid #555962; background: #101215; }
QRadioButton::indicator:checked { border: 5px solid #e4e2dc; background: #0a0a0b; }

QProgressBar { background: #111316; border: 1px solid #23262b; border-radius: 6px; height: 10px; text-align: center; color: #9b9ea6; }
QProgressBar::chunk { background: #e4e2dc; border-radius: 5px; }

QScrollBar:vertical { background: transparent; width: 10px; margin: 3px 2px; }
QScrollBar::handle:vertical { background: #2c2f35; border-radius: 4px; min-height: 28px; }
QScrollBar::handle:vertical:hover { background: #4a4e56; }
QScrollBar:horizontal { background: transparent; height: 10px; margin: 2px 3px; }
QScrollBar::handle:horizontal { background: #2c2f35; border-radius: 4px; min-width: 28px; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; width: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }

QToolTip { background: #17191c; color: #f0f1f3; border: 1px solid #3a3d44; padding: 4px; }
"""


def _brand_badge(pm_size, radius_ratio=0.3):
    """Black rounded badge with a white Z — the house mark."""
    pm = QPixmap(pm_size, pm_size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)
    r = max(2.0, pm_size * radius_ratio)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#0a0a0b"))
    p.drawRoundedRect(QRectF(0.5, 0.5, pm_size - 1, pm_size - 1), r, r)
    f = QFont("Segoe UI", int(pm_size * 0.5))
    f.setWeight(QFont.Black)
    p.setFont(f)
    p.setPen(QColor("#ffffff"))
    p.drawText(pm.rect(), Qt.AlignCenter, "Z")
    p.end()
    return pm


def app_icon():
    if APP_ICON and os.path.isfile(APP_ICON):
        ic = QIcon(APP_ICON)
        if not ic.isNull():
            return ic
    return QIcon(_brand_badge(64))


def brand_pixmap(size=26):
    return _brand_badge(size)


def nav_icon(name):
    p = _resource_path(os.path.join("icons", name + ".png"))
    return QIcon(p) if p else QIcon()


def tinted_icon(path, color="#ffffff", size=64):
    pm = QPixmap(path)
    if pm.isNull():
        return QIcon()
    pm = pm.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    out = QPixmap(pm.size())
    out.fill(Qt.transparent)
    p = QPainter(out)
    p.drawPixmap(0, 0, pm)
    p.setCompositionMode(QPainter.CompositionMode_SourceIn)
    p.fillRect(out.rect(), QColor(color))
    p.end()
    return QIcon(out)


def _mix(c1, c2, t):
    t = max(0.0, min(1.0, float(t)))
    return QColor(int(c1.red() + (c2.red() - c1.red()) * t),
                  int(c1.green() + (c2.green() - c1.green()) * t),
                  int(c1.blue() + (c2.blue() - c1.blue()) * t))


def _tint_pixmap(pm, color, w=18, h=18):
    if pm.isNull():
        return pm
    pm = pm.scaled(w, h, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    out = QPixmap(pm.size())
    out.fill(Qt.transparent)
    p = QPainter(out)
    p.drawPixmap(0, 0, pm)
    p.setCompositionMode(QPainter.CompositionMode_SourceIn)
    p.fillRect(out.rect(), QColor(color))
    p.end()
    return out


def _sidebar_gradient(h):
    g = QLinearGradient(0, 0, 0, max(1, h))
    g.setColorAt(0.00, QColor("#dedcd6"))
    g.setColorAt(0.55, QColor("#c9c7c1"))
    g.setColorAt(0.86, QColor("#8f8d87"))
    g.setColorAt(1.00, QColor("#070708"))
    return g


def _paint_hatch(p, rect, line=QColor(10, 10, 10, 42), step=11, gradient=True):
    w, h = rect.width(), rect.height()
    if gradient:
        p.fillRect(rect, _sidebar_gradient(h))
    else:
        p.fillRect(rect, QColor(CREAM))
    p.setPen(QPen(line, 1))
    off = -h
    while off < w + h:
        p.drawLine(off, h, off + h, 0)
        off += step


def _paint_topgrad(p, rect, line=QColor(10, 10, 10, 42), step=11):
    w, h = rect.width(), rect.height()
    g = QLinearGradient(0, 0, 0, max(1, h))
    g.setColorAt(0.0, QColor("#e2e0da"))
    g.setColorAt(1.0, QColor("#c2c0ba"))
    p.fillRect(rect, g)
    p.setPen(QPen(line, 1))
    off = -h
    while off < w + h:
        p.drawLine(off, h, off + h, 0)
        off += step


class NavDelegate(QStyledItemDelegate):

    def sizeHint(self, opt, idx):
        return QSize(0, 44)

    def paint(self, p, opt, idx):
        p.save()
        p.setRenderHint(QPainter.Antialiasing, True)
        r = opt.rect.adjusted(6, 2, -6, -2)
        row = idx.row()
        nav = self.parent()
        sel_row = getattr(nav, "_sel_row", row)
        hover_row = getattr(nav, "_hover_row", -1)
        hover_val = getattr(nav, "_hover_val", 0.0)
        out_row = getattr(nav, "_out_row", -1)
        out_val = getattr(nav, "_out_val", 0.0)
        t_hov = hover_val if (row == hover_row and row != sel_row) else 0.0
        perm = 1.0 if row == sel_row else 0.0
        fade = out_val if (row == out_row and row != sel_row) else 0.0
        t_sel = max(perm, fade)

        if t_hov > 0.001:
            c = QColor(10, 10, 11)
            c.setAlpha(int(30 * min(1.0, t_hov)))
            p.setPen(Qt.NoPen)
            p.setBrush(c)
            p.drawRoundedRect(QRectF(r), 14, 14)

        if t_sel > 0.001:
            c = QColor(10, 10, 10)
            c.setAlpha(int(255 * min(1.0, t_sel)))
            p.setPen(Qt.NoPen)
            p.setBrush(c)
            p.drawRoundedRect(QRectF(r), 14, 14)

        num = "%02d" % (row + 1)
        nf = QFont(p.font())
        nf.setPointSizeF(8.6)
        nf.setWeight(QFont.Bold)
        p.setFont(nf)
        p.setPen(_mix(QColor("#4e4c47"), QColor("#f0eee9"), t_sel))
        p.drawText(r.adjusted(12, 0, 0, 0), Qt.AlignVCenter | Qt.AlignLeft, num)

        ic = idx.data(Qt.DecorationRole)
        if isinstance(ic, QIcon) and not ic.isNull():
            pm = ic.pixmap(18, 18)
            color = _mix(QColor("#0a0a0a"), QColor("#ffffff"), t_sel)
            pm = _tint_pixmap(pm, color, 18, 18)
            x = r.left() + 38
            y = r.center().y() - 9
            p.drawPixmap(x, y, pm)

        color = _mix(QColor("#050505"), QColor("#ffffff"), t_sel)
        p.setPen(color)
        f = QFont(p.font())
        f.setPointSizeF(10.2)
        f.setWeight(QFont.Bold if t_sel > 0.5 else QFont.DemiBold)
        p.setFont(f)
        p.drawText(r.adjusted(66, 0, -10, 0), Qt.AlignVCenter | Qt.AlignLeft, idx.data(Qt.DisplayRole) or "")
        p.restore()


class NavListWidget(QListWidget):

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("nav")
        self.setItemDelegate(NavDelegate(self))
        self.setIconSize(QSize(18, 18))
        self.setUniformItemSizes(True)
        self.setFrameShape(QFrame.NoFrame)
        self.setMouseTracking(True)
        self.setSpacing(2)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.viewport().setAttribute(Qt.WA_TranslucentBackground, True)
        self.setStyleSheet("QListWidget#nav{background:transparent;border:none;outline:0;padding:0;}")
        self._hover_row = -1
        self._hover_val = 0.0
        self._sel_row = -1
        self._sel_val = 1.0
        self._out_row = -1
        self._out_val = 0.0
        self._hover_anim = QVariantAnimation(self)
        self._hover_anim.setDuration(170)
        self._hover_anim.setEasingCurve(QEasingCurve.OutCubic)
        self._hover_anim.valueChanged.connect(self._hover_step)
        self._out_anim = QVariantAnimation(self)
        self._out_anim.setDuration(240)
        self._out_anim.setEasingCurve(QEasingCurve.OutCubic)
        self._out_anim.valueChanged.connect(self._out_step)
        self.currentRowChanged.connect(self._row_changed)

    def _hover_step(self, v):
        self._hover_val = float(v)
        self.viewport().update()

    def _out_step(self, v):
        self._out_val = float(v)
        self.viewport().update()

    def _row_changed(self, row):
        prev = self._sel_row
        if prev >= 0 and prev != row:
            self._out_row = prev
            self._out_val = 1.0
            self._out_anim.stop()
            self._out_anim.setStartValue(1.0)
            self._out_anim.setEndValue(0.0)
            self._out_anim.start()
        self._sel_row = row
        self._sel_val = 1.0
        self.viewport().update()

    def _set_hover(self, row):
        if row == self._hover_row:
            return
        old = self._hover_val
        self._hover_row = row
        self._hover_anim.stop()
        self._hover_anim.setStartValue(old)
        self._hover_anim.setEndValue(1.0 if row >= 0 else 0.0)
        self._hover_anim.start()
        self.viewport().update()

    def mouseMoveEvent(self, e):
        self._set_hover(self.indexAt(e.position().toPoint()).row())
        super().mouseMoveEvent(e)

    def leaveEvent(self, e):
        self._set_hover(-1)
        super().leaveEvent(e)


class SidebarFrame(QFrame):
    """Gradient panel: server grey fading to black, with strong diagonal hatch."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("sidebar")

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, False)
        _paint_hatch(p, self.rect())
        p.setPen(QPen(QColor("#a9a7a1"), 1))
        p.drawLine(self.width() - 1, 0, self.width() - 1, self.height())
        p.end()


class GradientBG(QWidget):

    def paintEvent(self, _e):
        p = QPainter(self)
        w, h = self.width(), max(1, self.height())
        p.fillRect(self.rect(), QColor(STAGE))
        r = QRadialGradient(w * 0.78, -h * 0.12, max(w, h) * 0.9)
        r.setColorAt(0.0, QColor(255, 255, 255, 16))
        r.setColorAt(0.5, QColor(255, 255, 255, 6))
        r.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.fillRect(self.rect(), r)
        g = QLinearGradient(0, 0, 0, h)
        g.setColorAt(0.0, QColor(0, 0, 0, 0))
        g.setColorAt(1.0, QColor(0, 0, 0, 60))
        p.fillRect(self.rect(), g)
        p.end()


class WinBtn(QPushButton):

    def __init__(self, kind, parent=None):
        super().__init__(parent)
        self.kind = kind
        self.setObjectName("close" if kind == "close" else "win")
        self.setText("")
        self.setFixedSize(34, 28)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Close" if kind == "close" else "Minimise")
        self.setStyleSheet("QPushButton{background:transparent;border:none;padding:0;min-height:0;}")
        self._hover = False
        self._hov = 0.0
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(140)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self._anim.valueChanged.connect(self._step)

    def _step(self, v):
        self._hov = float(v)
        self.update()

    def _go(self, on):
        self._anim.stop()
        self._anim.setStartValue(self._hov)
        self._anim.setEndValue(1.0 if on else 0.0)
        self._anim.start()

    def enterEvent(self, e):
        self._go(True)

    def leaveEvent(self, e):
        self._go(False)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        w, h = self.width(), self.height()
        t = self._hov
        if t > 0.01:
            if self.kind == "close":
                c = QColor(10, 10, 11)
                c.setAlpha(int(255 * t))
            else:
                c = QColor(10, 10, 11)
                c.setAlpha(int(20 * t))
            p.setPen(Qt.NoPen)
            p.setBrush(c)
            p.drawRoundedRect(QRectF(0, 0, w, h), 9, 9)
        stroke = _mix(QColor("#1a1a1c"), QColor("#ffffff") if self.kind == "close" else QColor("#0a0a0b"), t)
        pen = QPen(stroke, 1.6)
        pen.setCapStyle(Qt.RoundCap)
        p.setPen(pen)
        cx, cy = w / 2.0, h / 2.0
        if self.kind == "min":
            p.drawLine(QPoint(int(cx - 5), int(cy)), QPoint(int(cx + 5), int(cy)))
        else:
            p.drawLine(QPoint(int(cx - 4), int(cy - 4)), QPoint(int(cx + 4), int(cy + 4)))
            p.drawLine(QPoint(int(cx - 4), int(cy + 4)), QPoint(int(cx + 4), int(cy - 4)))
        p.end()


class Toggle(QCheckBox):

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(44, 24)
        self.setCursor(Qt.PointingHandCursor)
        self._t = 1.0 if self.isChecked() else 0.0
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(210)
        self._anim.setEasingCurve(QEasingCurve.OutBack)
        self._anim.valueChanged.connect(self._step)
        self.toggled.connect(self._slide)

    def _step(self, v):
        self._t = float(v)
        self.update()

    def _slide(self, on):
        self._anim.stop()
        self._anim.setStartValue(self._t)
        self._anim.setEndValue(1.0 if on else 0.0)
        self._anim.start()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        w, h = self.width(), self.height()
        r = h / 2.0
        off, on = QColor("#2a2d33"), QColor("#e4e2dc")
        t = max(0.0, min(1.0, self._t))
        p.setPen(Qt.NoPen)
        p.setBrush(_mix(off, on, t))
        p.drawRoundedRect(QRectF(0, 0, w, h), r, r)
        kr = r - 3.0
        kx = r + t * (w - 2 * r)
        kx = max(r, min(w - r, kx))
        p.setBrush(_mix(QColor("#9a9da5"), QColor("#0a0a0b"), t))
        p.drawEllipse(QPoint(int(round(kx)), int(round(r))), int(round(kr)), int(round(kr)))
        p.end()


class _ChipLabel(QLabel):

    def setText(self, text):
        super().setText(text or "")
        self.setVisible(bool(text))


class TitleBar(QFrame):

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("topbar")
        self.setFixedHeight(54)
        self._drag = None
        h = QHBoxLayout(self)
        h.setContentsMargins(16, 8, 10, 8)
        h.setSpacing(10)
        logo = QLabel()
        logo.setPixmap(brand_pixmap(26))
        logo.setFixedSize(26, 26)
        h.addWidget(logo)
        name = QLabel(APP_NAME)
        name.setObjectName("brand")
        h.addWidget(name)
        ver = QLabel("v" + APP_VER)
        ver.setObjectName("ver")
        h.addWidget(ver)
        h.addStretch(1)
        self.status = _ChipLabel("")
        self.status.setObjectName("chip")
        self.status.setVisible(False)
        h.addWidget(self.status)
        h.addSpacing(4)
        bm = WinBtn("min")
        bc = WinBtn("close")
        bm.clicked.connect(self.window().showMinimized)
        bc.clicked.connect(self.window().close)
        h.addWidget(bm)
        h.addWidget(bc)

    def paintEvent(self, _e):
        p = QPainter(self)
        _paint_topgrad(p, self.rect())
        p.setPen(QPen(QColor("#8f8d87"), 1))
        p.drawLine(0, self.height() - 1, self.width(), self.height() - 1)
        p.end()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag = e.globalPosition().toPoint() - self.window().frameGeometry().topLeft()
            e.accept()

    def mouseMoveEvent(self, e):
        if self._drag is not None and e.buttons() & Qt.LeftButton:
            self.window().move(e.globalPosition().toPoint() - self._drag)
            e.accept()

    def mouseReleaseEvent(self, e):
        self._drag = None

    def mouseDoubleClickEvent(self, e):
        w = self.window()
        w.showNormal() if w.isMaximized() else w.showMaximized()
        e.accept()


class AnimatedStack(QStackedWidget):

    def __init__(self, parent=None):
        super().__init__(parent)
        self._busy = False
        self._anim = None
        self._slide = None
        self._eff = None
        self._new = None

    def _finish(self):
        if self._new is not None and self._eff is not None:
            try:
                self._new.setGraphicsEffect(None)
            except RuntimeError:
                pass
        self._busy = False
        self._anim = None
        self._slide = None
        self._eff = None
        self._new = None

    def setCurrentIndex(self, i):
        if i < 0 or i >= self.count():
            return
        if i == self.currentIndex() and not self._busy:
            return
        old = self.currentIndex()
        direction = 1 if i >= old else -1
        if self._busy:
            for a in (self._anim, self._slide):
                if a is not None:
                    try:
                        a.stop()
                    except RuntimeError:
                        pass
            self._finish()
        new = self.widget(i)
        if new is None:
            return
        w = max(1, self.width())
        eff = QGraphicsOpacityEffect(new)
        eff.setOpacity(0.0)
        new.setGraphicsEffect(eff)
        self._busy = True
        self._new = new
        self._eff = eff
        super().setCurrentIndex(i)
        new.move(direction * min(26, max(12, w // 40)), 0)
        a = QPropertyAnimation(eff, b"opacity", self)
        a.setDuration(230)
        a.setStartValue(0.0)
        a.setEndValue(1.0)
        a.setEasingCurve(QEasingCurve.OutCubic)
        s = QPropertyAnimation(new, b"pos", self)
        s.setDuration(260)
        s.setStartValue(QPoint(direction * min(26, max(12, w // 40)), 0))
        s.setEndValue(QPoint(0, 0))
        s.setEasingCurve(QEasingCurve.OutCubic)
        a.finished.connect(self._finish)
        self._anim = a
        self._slide = s
        a.start()
        s.start()


class WelcomeOverlay(QWidget):

    def __init__(self, parent, version):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self._ver = version
        self._p = 0.0
        self._icon = brand_pixmap(92)
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(1100)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self._anim.valueChanged.connect(self._tick)
        self._anim.finished.connect(self._leave)
        self._fade = QGraphicsOpacityEffect(self)
        self._fade.setOpacity(1.0)
        self.setGraphicsEffect(self._fade)
        self.show()
        self.raise_()
        self._anim.start()

    def _tick(self, v):
        self._p = float(v)
        self.update()

    def _leave(self):
        a = QPropertyAnimation(self._fade, b"opacity", self)
        a.setDuration(380)
        a.setStartValue(1.0)
        a.setEndValue(0.0)
        a.setEasingCurve(QEasingCurve.InCubic)
        a.finished.connect(self.deleteLater)
        a.start()
        self._out = a

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        w, h = self.width(), self.height()
        g = QRadialGradient(w / 2, h * 0.45, max(w, h) * 0.75)
        g.setColorAt(0.0, QColor("#1a1c20"))
        g.setColorAt(0.55, QColor("#0b0c0e"))
        g.setColorAt(1.0, QColor("#000000"))
        p.fillRect(self.rect(), g)
        cy = h * 0.44 - 40 * self._p
        if not self._icon.isNull():
            p.drawPixmap(int(w / 2 - 46), int(cy - 60), self._icon)
        f = QFont("Segoe UI", 34)
        f.setWeight(QFont.Black)
        f.setLetterSpacing(QFont.AbsoluteSpacing, 9)
        p.setFont(f)
        p.setPen(QColor("#ffffff"))
        p.drawText(QRectF(0, cy + 40, w, 48), Qt.AlignCenter, "ZSTRAP")
        f2 = QFont("Segoe UI", 11)
        f2.setLetterSpacing(QFont.AbsoluteSpacing, 3)
        p.setFont(f2)
        p.setPen(QColor(255, 255, 255, 150))
        p.drawText(QRectF(0, cy + 92, w, 24), Qt.AlignCenter, "WELCOME BACK  \u2022  v%s" % self._ver)
        bw = 230
        bx = (w - bw) / 2
        by = cy + 132
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 32))
        p.drawRoundedRect(QRectF(bx, by, bw, 3), 1.5, 1.5)
        p.setBrush(QColor("#e4e2dc"))
        p.drawRoundedRect(QRectF(bx, by, bw * self._p, 3), 1.5, 1.5)
        p.end()
