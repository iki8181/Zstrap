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
                               QGraphicsOpacityEffect, QMenu, QStyledItemDelegate, QStyle)

from ..core.config import (
    APP_ICON,
    APP_NAME,
    APP_VER,
    _resource_path,
)


ACCENT = "#e5484d"
ACCENT_HI = "#ff5c63"

QSS = """
* { font-family: 'Segoe UI'; font-size: 13px; color: #e7e8ea; }
QWidget { background: transparent; }
QWidget#root, QDialog { background: #0b0c0e; }
QWidget#pageInner { background: transparent; }
QScrollArea#pageScroll { background: transparent; border: none; }
QScrollArea#pageScroll > QWidget { background: transparent; }
QScrollArea#pageScroll > QWidget > QWidget { background: transparent; }
QFrame#topbar { background: #0e0f11; border-bottom: 1px solid #1b1d21; }
QFrame#bottombar { background: #0e0f11; border-top: 1px solid #1b1d21; }
QFrame#sidebar { background: #0d0e10; border-right: 1px solid #1b1d21; }
QLabel#menucap { color: #6b6e76; font-size: 10px; font-weight: 600; letter-spacing: 1.4px; padding-left: 10px; }
QListWidget#nav { background: transparent; border: none; outline: 0; padding: 0; }
QListWidget#nav::item { padding: 0; margin: 0; border: none; background: transparent; color: #9a9ca3; }
QListWidget#nav::item:selected { background: transparent; color: #f2f3f5; }
QListWidget#nav::item:hover:!selected { background: transparent; color: #d4d6da; }
QLabel#h1 { font-size: 21px; font-weight: 600; color: #f5f6f7; }
QLabel#sub { color: #8d9097; font-size: 12px; }
QLabel#brand { font-size: 13px; font-weight: 600; letter-spacing: 0.2px; }
QLabel#ver { color: #6b6e76; font-size: 11px; }
QLabel#chip { color: #e5484d; font-size: 11px; }
QFrame#card { background: #121316; border: 1px solid #212329; border-radius: 8px; }
QFrame#card:hover { background: #141519; border: 1px solid #2b2e35; }
QLabel#cardt { font-weight: 600; font-size: 13px; color: #f0f1f3; }
QLabel#cardd { color: #8d9097; font-size: 12px; }
QPushButton { background: #17181c; border: 1px solid #2a2d34; border-radius: 6px; padding: 6px 14px; color: #e7e8ea; }
QPushButton:hover { background: #1d1f24; border: 1px solid #383c44; }
QPushButton:pressed { background: #121316; }
QPushButton#primary { background: #cf2f3a; border: 1px solid #e5484d; color: #ffffff; font-weight: 600; }
QPushButton#primary:hover { background: #e5484d; border: 1px solid #ff5c63; }
QPushButton#primary:pressed { background: #b02630; }
QPushButton#danger { background: #1a1113; border: 1px solid #4a2025; color: #ef8f95; }
QPushButton#danger:hover { background: #241417; border: 1px solid #6b2a31; }
QPushButton#ovgear { background: #17181c; border: 1px solid #2a2d34; border-radius: 6px; padding: 0; }
QPushButton#ovgear:hover { background: #1f2126; border: 1px solid #e5484d; }
QLineEdit, QSpinBox, QComboBox { background: #0f1013; border: 1px solid #262930; border-radius: 6px; padding: 6px 9px; }
QLineEdit:focus, QSpinBox:focus, QComboBox:focus { border: 1px solid #e5484d; }
QComboBox QAbstractItemView { background: #15161a; selection-background-color: #241417; border: 1px solid #2a2d34; }
QTableWidget { background: #0f1013; alternate-background-color: #111216; border: 1px solid #212329; border-radius: 8px; gridline-color: #1b1d22; selection-background-color: #241417; }
QTableWidget::item { padding: 5px; }
QHeaderView::section { background: #121316; border: none; border-bottom: 1px solid #212329; padding: 7px; color: #82858c; font-weight: 600; }
QCheckBox::indicator { width: 40px; height: 22px; }
QRadioButton { padding: 4px 0; }
QRadioButton::indicator { width: 14px; height: 14px; border-radius: 7px; border: 1px solid #3a3d45; background: #0f1013; }
QRadioButton::indicator:checked { border: 4px solid #e5484d; background: #0f1013; }
QProgressBar { background: #0f1013; border: 1px solid #212329; border-radius: 5px; height: 10px; text-align: center; color: #8d9097; }
QProgressBar::chunk { background: #e5484d; border-radius: 4px; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 3px 2px; }
QScrollBar::handle:vertical { background: #2a2d34; border-radius: 4px; min-height: 26px; }
QScrollBar::handle:vertical:hover { background: #3a3d45; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QToolTip { background: #17181c; color: #e7e8ea; border: 1px solid #2a2d34; }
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


def nav_icon(name):
    """Bundled white line icon for the sidebar, or an empty icon."""
    p = _resource_path(os.path.join("icons", name + ".png"))
    return QIcon(p) if p else QIcon()


class NavDelegate(QStyledItemDelegate):
    """Sidebar row: icon, label, quiet selected state."""

    def paint(self, p, opt, idx):
        p.save()
        p.setRenderHint(QPainter.Antialiasing, True)
        r = opt.rect
        selected = bool(opt.state & QStyle.State_Selected)
        hover = bool(opt.state & QStyle.State_MouseOver) and not selected
        if selected:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#1b1d22"))
            p.drawRoundedRect(r.adjusted(0, 2, 0, -2), 6, 6)
            p.setBrush(QColor("#e5484d"))
            p.drawRoundedRect(QRectF(r.left() + 1, r.top() + 9, 2, r.height() - 18), 1, 1)
        elif hover:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#141519"))
            p.drawRoundedRect(r.adjusted(0, 2, 0, -2), 6, 6)

        ic = idx.data(Qt.DecorationRole)
        if isinstance(ic, QIcon) and not ic.isNull():
            pm = ic.pixmap(16, 16)
            x = r.left() + 12
            y = r.center().y() - 8
            if not selected:
                faded = QPixmap(pm.size())
                faded.fill(Qt.transparent)
                tp = QPainter(faded)
                tp.setOpacity(0.6)
                tp.drawPixmap(0, 0, pm)
                tp.end()
                pm = faded
            p.drawPixmap(x, y, pm)

        p.setPen(QColor("#f2f3f5") if selected else QColor("#9a9ca3"))
        f = QFont(p.font())
        f.setPointSizeF(9.6)
        f.setBold(False)
        p.setFont(f)
        p.drawText(r.adjusted(38, 0, -10, 0), Qt.AlignVCenter | Qt.AlignLeft, idx.data(Qt.DisplayRole) or "")
        p.restore()


class GradientBG(QWidget):
    """Dark base with a deep red wash toward the top, kept behind the content."""

    def paintEvent(self, _e):
        p = QPainter(self)
        w, h = self.width(), max(1, self.height())
        g = QLinearGradient(0, h, 0, 0)
        g.setColorAt(0.00, QColor("#0b0c0e"))
        g.setColorAt(0.34, QColor("#12070a"))
        g.setColorAt(0.62, QColor("#2a070d"))
        g.setColorAt(0.84, QColor("#4d0a14"))
        g.setColorAt(1.00, QColor("#6b0e1a"))
        p.fillRect(self.rect(), g)
        r = QRadialGradient(w * 0.62, -h * 0.08, max(w, h) * 0.85)
        r.setColorAt(0.0, QColor(255, 66, 82, 44))
        r.setColorAt(0.55, QColor(225, 29, 46, 14))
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
        self.setFixedSize(32, 24)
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
        self.setFixedSize(40, 22)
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
        self.setFixedHeight(46)
        self._drag = None
        h = QHBoxLayout(self)
        h.setContentsMargins(12, 6, 6, 6)
        h.setSpacing(10)
        logo = QLabel()
        pm = app_icon().pixmap(22, 22)
        if not pm.isNull():
            logo.setPixmap(pm)
        logo.setFixedSize(22, 22)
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
        h.addSpacing(4)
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
        a.setDuration(120)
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
