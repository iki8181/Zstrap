# -*- coding: utf-8 -*-
"""Colours, stylesheet, window chrome and animated widgets."""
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
                               QGraphicsOpacityEffect, QMenu)

from ..core.config import (
    APP_ICON,
    APP_NAME,
    APP_VER,
)


ACCENT = "#e11d2e"
ACCENT_HI = "#ff3b4d"

QSS = """
* { font-family: 'Segoe UI'; font-size: 13px; color: #f4f4f6; }
QWidget { background: transparent; }
QWidget#root, QDialog { background: #050506; }
QWidget#pageInner { background: transparent; }
QScrollArea#pageScroll { background: transparent; border: none; }
QScrollArea#pageScroll > QWidget { background: transparent; }
QScrollArea#pageScroll > QWidget > QWidget { background: transparent; }
QFrame#topbar { background: #070709; border-bottom: 1px solid #17171c; }
QFrame#bottombar { background: #070709; border-top: 1px solid #17171c; }
QFrame#sidebar { background: #060608; border-right: 1px solid #141418; }
QLabel#menucap { color: #55555e; font-size: 10px; font-weight: 700; letter-spacing: 2px; padding-left: 12px; }
QListWidget#nav { background: transparent; border: none; outline: 0; padding: 0; }
QListWidget#nav::item { padding: 10px 12px; border-radius: 9px; margin: 2px 0; color: #8f8f9a; border-left: 2px solid transparent; }
QListWidget#nav::item:selected { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #3b0c12, stop:1 #170609); color: #ffffff; border-left: 2px solid #e11d2e; }
QListWidget#nav::item:hover:!selected { background: #101014; color: #e9e9ee; }
QLabel#h1 { font-size: 26px; font-weight: 600; letter-spacing: 0.2px; }
QLabel#sub { color: #9a9aa5; font-size: 13px; }
QLabel#brand { font-size: 15px; font-weight: 700; letter-spacing: 1.6px; }
QLabel#ver { color: #5c5c66; font-size: 11px; letter-spacing: 1px; }
QLabel#chip { color: #ff6b78; font-size: 11px; letter-spacing: 1px; }
QFrame#card { background: #060608; border: 1px solid #1c1c22; border-radius: 12px; }
QFrame#card:hover { background: #08080b; border: 1px solid #2c2c36; }
QLabel#cardt { font-weight: 600; font-size: 13px; color: #ffffff; }
QLabel#cardd { color: #8c8c97; font-size: 12px; }
QPushButton { background: #121216; border: 1px solid #26262e; border-radius: 8px; padding: 8px 18px; color: #e9e9ee; }
QPushButton:hover { background: #191920; border: 1px solid #383842; }
QPushButton:pressed { background: #0d0d11; }
QPushButton#primary { background: #c9182a; border: 1px solid #e11d2e; color: #ffffff; font-weight: 600; }
QPushButton#primary:hover { background: #e11d2e; border: 1px solid #ff3b4d; }
QPushButton#primary:pressed { background: #a51422; }
QPushButton#danger { background: #190a0d; border: 1px solid #4a141c; color: #ff9aa4; }
QPushButton#danger:hover { background: #230d11; border: 1px solid #6b1a25; }
QPushButton#ovgear { background: #141417; border: 1px solid #2a2a31; border-radius: 9px; padding: 0; }
QPushButton#ovgear:hover { background: #1f1f24; border: 1px solid #e11d2e; }
QLineEdit, QSpinBox, QComboBox { background: #08080a; border: 1px solid #24242c; border-radius: 7px; padding: 7px 10px; }
QLineEdit:focus, QSpinBox:focus, QComboBox:focus { border: 1px solid #e11d2e; }
QComboBox QAbstractItemView { background: #121215; selection-background-color: #2a0d12; border: 1px solid #2a2a31; }
QTableWidget { background: #060608; alternate-background-color: #08080b; border: 1px solid #1c1c22; border-radius: 10px; gridline-color: #16161b; selection-background-color: #2a0d12; }
QTableWidget::item { padding: 6px; }
QHeaderView::section { background: #0a0a0d; border: none; border-bottom: 1px solid #1c1c22; padding: 8px; color: #7c7c87; font-weight: 600; }
QCheckBox::indicator { width: 46px; height: 26px; }
QRadioButton { padding: 5px 0; }
QRadioButton::indicator { width: 15px; height: 15px; border-radius: 8px; border: 1px solid #3a3a44; background: #08080a; }
QRadioButton::indicator:checked { border: 4px solid #e11d2e; background: #08080a; }
QProgressBar { background: #08080a; border: 1px solid #1c1c22; border-radius: 6px; height: 12px; text-align: center; color: #9a9aa4; }
QProgressBar::chunk { background: #e11d2e; border-radius: 5px; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 4px 2px; }
QScrollBar::handle:vertical { background: #2a2a33; border-radius: 4px; min-height: 28px; }
QScrollBar::handle:vertical:hover { background: #3c3c48; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QToolTip { background: #141417; color: #f2f2f4; border: 1px solid #2a2a31; }
"""


def app_icon():
    """Bundled zxoos_logo.ico, or a generated red Z when the file is missing."""
    if APP_ICON and os.path.isfile(APP_ICON):
        ic = QIcon(APP_ICON)
        if not ic.isNull():
            return ic
    pm = QPixmap(64, 64)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)
    p.setBrush(QColor(ACCENT))
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(2, 2, 60, 60, 14, 14)
    f = QFont("Segoe UI", 30)
    f.setBold(True)
    p.setFont(f)
    p.setPen(QColor("#ffffff"))
    p.drawText(pm.rect(), Qt.AlignCenter, "Z")
    p.end()
    return QIcon(pm)


class GradientBG(QWidget):
    """Full red field, black at the bottom, fading up. Flat, modern, no texture."""

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        w, h = self.width(), max(1, self.height())
        g = QLinearGradient(0, h, 0, 0)
        g.setColorAt(0.00, QColor("#000000"))
        g.setColorAt(0.18, QColor("#120205"))
        g.setColorAt(0.42, QColor("#3a070e"))
        g.setColorAt(0.68, QColor("#6d0c16"))
        g.setColorAt(0.88, QColor("#a3131f"))
        g.setColorAt(1.00, QColor("#d81e2f"))
        p.fillRect(self.rect(), g)
        r = QRadialGradient(w * 0.5, -h * 0.12, max(w, h) * 0.95)
        r.setColorAt(0.0, QColor(255, 70, 84, 70))
        r.setColorAt(0.6, QColor(225, 29, 46, 18))
        r.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.fillRect(self.rect(), r)
        p.end()


class WinBtn(QPushButton):
    """Minimise / close control, drawn by hand so the glyph never depends on a font."""

    def __init__(self, kind, parent=None):
        super().__init__(parent)
        self.kind = kind
        self.setObjectName("close" if kind == "close" else "win")
        self.setText("")
        self.setFixedSize(36, 28)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Close" if kind == "close" else "Minimise")
        self.setStyleSheet("QPushButton{background:transparent;border:none;padding:0;}")
        self._hover = False

    def enterEvent(self, e):
        self._hover = True
        self.update()

    def leaveEvent(self, e):
        self._hover = False
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        w, h = self.width(), self.height()
        if self._hover:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#c9182a") if self.kind == "close" else QColor("#1e1e24"))
            p.drawRoundedRect(QRectF(0, 0, w, h), 7, 7)
        pen = QPen(QColor("#ffffff") if (self._hover and self.kind == "close") else QColor("#b9b9c2"), 1.6)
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
    """Pill switch with a round knob that slides. Checked = red track, knob right."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(46, 26)
        self.setCursor(Qt.PointingHandCursor)
        self._t = 1.0 if self.isChecked() else 0.0
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(170)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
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
        off, on = QColor("#2a2a31"), QColor(ACCENT)
        t = max(0.0, min(1.0, self._t))
        track = QColor(int(off.red() + (on.red() - off.red()) * t),
                       int(off.green() + (on.green() - off.green()) * t),
                       int(off.blue() + (on.blue() - off.blue()) * t))
        p.setPen(Qt.NoPen)
        p.setBrush(track)
        p.drawRoundedRect(QRectF(0, 0, w, h), r, r)
        kr = r - 3.0
        kx = r + t * (w - 2 * r)
        p.setBrush(QColor("#ffffff"))
        p.drawEllipse(QPoint(int(round(kx)), int(round(r))), int(round(kr)), int(round(kr)))
        p.end()


class TitleBar(QFrame):
    """Custom header: icon, product name, version, window controls."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("topbar")
        self.setFixedHeight(52)
        self._drag = None
        h = QHBoxLayout(self)
        h.setContentsMargins(14, 8, 8, 8)
        h.setSpacing(10)
        logo = QLabel()
        pm = app_icon().pixmap(26, 26)
        if not pm.isNull():
            logo.setPixmap(pm)
        logo.setFixedSize(26, 26)
        h.addWidget(logo)
        name = QLabel(APP_NAME)
        name.setObjectName("brand")
        h.addWidget(name)
        ver = QLabel("v" + APP_VER)
        ver.setObjectName("ver")
        h.addWidget(ver)
        h.addStretch(1)
        self.status = QLabel("")
        self.status.setObjectName("chip")
        h.addWidget(self.status)
        h.addSpacing(6)
        bm = WinBtn("min")
        bc = WinBtn("close")
        bm.clicked.connect(self.window().showMinimized)
        bc.clicked.connect(self.window().close)
        h.addWidget(bm)
        h.addWidget(bc)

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
    """Page switch with a quick fade so the UI never snaps."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._busy = False

    def setCurrentIndex(self, i):
        if i == self.currentIndex() or i < 0 or i >= self.count() or self._busy:
            return super().setCurrentIndex(i)
        new = self.widget(i)
        eff = QGraphicsOpacityEffect(new)
        eff.setOpacity(0.0)
        new.setGraphicsEffect(eff)
        self._busy = True
        super().setCurrentIndex(i)
        a = QPropertyAnimation(eff, b"opacity", self)
        a.setDuration(190)
        a.setStartValue(0.0)
        a.setEndValue(1.0)
        a.setEasingCurve(QEasingCurve.OutCubic)

        def done():
            new.setGraphicsEffect(None)
            self._busy = False

        a.finished.connect(done)
        self._anim = a
        a.start()


class WelcomeOverlay(QWidget):
    """Intro card shown once when the bench opens."""

    def __init__(self, parent, version):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self._ver = version
        self._p = 0.0
        self._icon = app_icon().pixmap(92, 92)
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
        g.setColorAt(0.0, QColor("#8f111c"))
        g.setColorAt(0.55, QColor("#2a0509"))
        g.setColorAt(1.0, QColor("#000000"))
        p.fillRect(self.rect(), g)
        cy = h * 0.44 - 40 * self._p
        if not self._icon.isNull():
            p.drawPixmap(int(w / 2 - 46), int(cy - 60), self._icon)
        f = QFont("Segoe UI", 34)
        f.setWeight(QFont.DemiBold)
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
        p.setBrush(QColor("#ff3b4d"))
        p.drawRoundedRect(QRectF(bx, by, bw * self._p, 3), 1.5, 1.5)
        p.end()


def tinted_icon(path, color="#ffffff", size=64):
    """Recolour a monochrome PNG (the gear ships black) so it reads on dark chrome."""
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
