# -*- coding: utf-8 -*-
"""Launch splash shown while Roblox is checked, updated, modified and started."""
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
    APP_NAME,
    APP_VER,
    log,
)

from .widgets import (
    Bridge,
)

from .theme import (
    app_icon,
)

from ..core.launch import (
    prepare_and_launch,
)


class LaunchRing(QWidget):
    """Logo inside a track ring with a red arc sweeping around it."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(56, 56)
        self._angle = 0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(16)

    def stop(self):
        self._timer.stop()

    def _tick(self):
        self._angle = (self._angle + 5) % 360
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        r = QRectF(4, 4, self.width() - 8, self.height() - 8)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor("#24262c"), 3))
        p.drawEllipse(r)
        pen = QPen(QColor("#e5484d"), 3)
        pen.setCapStyle(Qt.RoundCap)
        p.setPen(pen)
        p.drawArc(r, int((-self._angle) * 16), int(105 * 16))
        pm = app_icon().pixmap(30, 30)
        if not pm.isNull():
            p.drawPixmap(self.width() // 2 - 15, self.height() // 2 - 15, pm)
        p.end()


class LaunchDialog(QDialog):
    """Frameless splash: checks Roblox, installs/modifies on update, then starts it."""

    def __init__(self, s, ls):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Dialog)
        self.s, self.ls = s, ls
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(app_icon())
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setFixedSize(440, 178)
        self._drag = None
        self._brand = "v" + APP_VER

        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 18, 22, 16)
        lay.setSpacing(10)

        head = QHBoxLayout()
        head.setSpacing(10)
        logo = QLabel()
        pm = app_icon().pixmap(24, 24)
        if not pm.isNull():
            logo.setPixmap(pm)
        logo.setFixedSize(24, 24)
        head.addWidget(logo)
        name = QLabel(APP_NAME)
        name.setStyleSheet("font-size:15px;font-weight:700;color:#ffffff;letter-spacing:0.3px;")
        head.addWidget(name)
        ver = QLabel(self._brand)
        ver.setStyleSheet("font-size:11px;color:#8a8a94;padding-top:2px;")
        head.addWidget(ver)
        head.addStretch(1)
        lay.addLayout(head)

        mid = QHBoxLayout()
        mid.setSpacing(16)
        self.ring = LaunchRing()
        mid.addWidget(self.ring)
        col = QVBoxLayout()
        col.setSpacing(4)
        self.title = QLabel("Preparing Roblox")
        self.title.setStyleSheet("font-size:16px;font-weight:600;color:#f2f3f5;")
        self.detail = QLabel("Checking the installed build, updating if Roblox shipped a new one.")
        self.detail.setWordWrap(True)
        self.detail.setStyleSheet("font-size:12px;color:#9a9aa5;")
        col.addStretch(1)
        col.addWidget(self.title)
        col.addWidget(self.detail)
        col.addStretch(1)
        mid.addLayout(col, 1)
        lay.addLayout(mid, 1)

        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.bar.setValue(0)
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(5)
        self.bar.setStyleSheet(
            "QProgressBar{background:#17171d;border:none;border-radius:2px;}"
            "QProgressBar::chunk{border-radius:2px;background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #ff3b4d,stop:1 #c9182a);}")
        lay.addWidget(self.bar)

        self.br = Bridge()
        self.br.progress.connect(self._on_progress)
        self.br.finished.connect(self._done)
        threading.Thread(target=self._run, daemon=True).start()

    # ---------------- window paint
    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        r = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        p.setPen(QColor("#24262c"))
        p.setBrush(QColor("#101114"))
        p.drawRoundedRect(r, 12, 12)
        p.end()

    # ---------------- drag
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag = e.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if self._drag is not None and e.buttons() & Qt.LeftButton:
            self.move(e.globalPosition().toPoint() - self._drag)

    def mouseReleaseEvent(self, _e):
        self._drag = None

    def reject(self):
        return

    # ---------------- work
    def _run(self):
        try:
            prepare_and_launch(self.s, self.ls, lambda p, t: self.br.progress.emit(p, t))
            self.br.finished.emit(True, "")
        except Exception as e:
            log(traceback.format_exc())
            self.br.finished.emit(False, str(e))

    def _on_progress(self, p, t):
        self.bar.setValue(max(0, min(100, int(p))))
        if t:
            self.title.setText(str(t))
            self.detail.setText(self._detail_for(str(t)))

    def _detail_for(self, title):
        low = title.lower()
        if "connect" in low:
            return "Finding a Roblox deployment mirror."
        if "download" in low or "install" in low or "extract" in low:
            return "Roblox shipped a new build. Downloading and installing it, then applying Zstrap modifications."
        if "version" in low or "check" in low:
            return "Checking the latest Roblox release."
        if "modif" in low or "emoji" in low:
            return "Applying content mods and preparing FastFlag offsets for this build."
        if "start" in low:
            return "Starting the client. The overlay and live FastFlag injector take it from here."
        if "done" in low:
            return "Ready."
        return "Preparing the Roblox client."

    def _done(self, ok, err):
        self.ring.stop()
        if ok:
            self.bar.setValue(100)
            self.title.setText("Roblox started")
            self.detail.setText("Overlay and live FastFlags are active.")
            QTimer.singleShot(450, self.accept)
        else:
            QMessageBox.critical(self, APP_NAME, "Could not start Roblox:\n%s" % err)
            self.done(0)

    def done(self, r):
        self.ring.stop()
        super().done(r)
