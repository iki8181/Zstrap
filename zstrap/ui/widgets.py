# -*- coding: utf-8 -*-
"""Small shared widgets and helpers."""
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


class Bridge(QObject):
    progress = Signal(int, str)
    finished = Signal(bool, str)


def card(title, desc, widget=None):
    f = QFrame()
    f.setObjectName("card")
    lay = QHBoxLayout(f)
    lay.setContentsMargins(16, 12, 16, 12)
    lay.setSpacing(12)
    col = QVBoxLayout()
    col.setSpacing(3)
    t = QLabel(title)
    t.setObjectName("cardt")
    d = QLabel(desc)
    d.setObjectName("cardd")
    d.setWordWrap(True)
    col.addWidget(t)
    if desc:
        col.addWidget(d)
    lay.addLayout(col, 1)
    if widget is not None:
        lay.addWidget(widget, 0, Qt.AlignVCenter)
    return f


def page_header(title, sub):
    box = QVBoxLayout()
    box.setSpacing(4)
    h = QLabel(title)
    h.setObjectName("h1")
    s = QLabel(sub)
    s.setObjectName("sub")
    s.setWordWrap(True)
    box.addWidget(h)
    box.addWidget(s)
    return box


def open_path(p):
    if os.name == "nt":
        os.startfile(p)
