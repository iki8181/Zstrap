# -*- coding: utf-8 -*-
"""Launch dialog for protocol / version / player arguments."""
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


class LaunchDialog(QDialog):
    """Small progress window used when Roblox is started from a roblox-player: link."""
    def __init__(self, s, ls):
        super().__init__()
        self.s, self.ls = s, ls
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(app_icon())
        self.setFixedSize(400, 130)
        self.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(8)
        head = QLabel("%s  v%s" % (APP_NAME, APP_VER))
        head.setObjectName("brand")
        self.lbl = QLabel("Preparing Roblox...")
        self.lbl.setObjectName("sub")
        self.bar = QProgressBar()
        lay.addWidget(head)
        lay.addWidget(self.lbl)
        lay.addWidget(self.bar)
        self.br = Bridge()
        self.br.progress.connect(lambda p, t: (self.bar.setValue(p), self.lbl.setText(t)))
        self.br.finished.connect(self._done)
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        try:
            prepare_and_launch(self.s, self.ls, lambda p, t: self.br.progress.emit(p, t))
            self.br.finished.emit(True, "")
        except Exception as e:
            log(traceback.format_exc())
            self.br.finished.emit(False, str(e))

    def _done(self, ok, err):
        if ok:
            QTimer.singleShot(700, self.accept)
        else:
            QMessageBox.critical(self, APP_NAME, "Could not start Roblox:\n%s" % err)
            self.reject()
