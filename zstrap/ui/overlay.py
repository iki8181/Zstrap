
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

from ..core.memory import (
    _IS_WIN,
    _u32,
    find_roblox_pids,
    roblox_window_rect,
)

from ..core.config import (
    _resource_path,
)

from .theme import (
    tinted_icon,
)


_WH_KEYBOARD_LL = 13
_WM_HK_DOWN = (0x0100, 0x0104)
_WM_HK_UP = (0x0101, 0x0105)
_VK_RCTRL, _VK_LCTRL, _VK_RSHIFT, _VK_LSHIFT, _VK_RALT, _VK_LALT = 0xA3, 0xA2, 0xA1, 0xA0, 0xA5, 0xA4


class _KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("vkCode", wintypes.DWORD), ("scanCode", wintypes.DWORD), ("flags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


def _norm_key(vk, flags):
    ext = bool(flags & 0x01)
    if vk == 0xA3 or (vk == 0x11 and ext):
        return _VK_RCTRL
    if vk == 0xA2 or vk == 0x11:
        return _VK_LCTRL
    if vk == 0xA1:
        return _VK_RSHIFT
    if vk == 0xA0 or vk == 0x10:
        return _VK_LSHIFT
    if vk == 0xA5 or (vk == 0x12 and ext):
        return _VK_RALT
    if vk == 0xA4 or vk == 0x12:
        return _VK_LALT
    return None


def _combo_down(down):
    if not down:
        return False
    return (_VK_RALT in down) or (_VK_RCTRL in down and _VK_RSHIFT in down)


class OverlayMini(QWidget):

    def __init__(self, spoof=False):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool |
                         Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self._spoof = bool(spoof)
        text = "Overlay has minimized, Press RAlt."
        fm = QFontMetrics(QFont("Segoe UI", 9))
        self.setFixedSize(max(240, fm.horizontalAdvance(text) + 44), 32)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.lbl = QLabel(text)
        self.lbl.setAlignment(Qt.AlignCenter)
        self.lbl.setStyleSheet("color:#f2f3f5;font-size:12px;font-weight:600;background:transparent;")
        lay.addWidget(self.lbl)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        r = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        p.setPen(QPen(QColor(245, 244, 239, 120), 1))
        p.setBrush(QColor(10, 10, 12, 228))
        p.drawRoundedRect(r, 16, 16)
        p.end()

    def set_spoof(self, on):
        self._spoof = bool(on)
        if not (_IS_WIN and _u32):
            return
        try:
            _u32.SetWindowDisplayAffinity.argtypes = [wintypes.HWND, wintypes.DWORD]
            _u32.SetWindowDisplayAffinity.restype = wintypes.BOOL
            ok = _u32.SetWindowDisplayAffinity(int(self.winId()), 0x00000011 if on else 0x00000000)
            if not ok and on:
                _u32.SetWindowDisplayAffinity(int(self.winId()), 0x00000001)
        except Exception:
            pass


class RobloxOverlay(QWidget):
    hotkey_trigger = Signal()

    def __init__(self, on_uninject, on_reinject, on_open, on_hide, on_spoof=None, spoof=False,
                 on_auto=None, on_repeat=None, auto=True, repeat=True):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool |
                         Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setFixedSize(452, 72)
        self._drag = None
        self._pinned = False
        self._minimized = False
        self._mini = None
        self._hotkey_down = False
        self._hotkey_n = 0
        self._hotkey_timer = QTimer(self)
        self._hotkey_timer.timeout.connect(self._hotkey_poll)
        self._hook = None
        self._hook_proc = None
        self._hook_down = set()
        self._hook_fired = False
        self.hotkey_trigger.connect(self._on_hotkey, Qt.QueuedConnection)
        self._on_uninject, self._on_reinject = on_uninject, on_reinject
        self._on_open, self._on_hide, self._on_spoof = on_open, on_hide, on_spoof
        self._on_auto, self._on_repeat = on_auto, on_repeat
        self._auto, self._repeat = bool(auto), bool(repeat)
        self._spoof = bool(spoof)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 10, 12, 10)
        lay.setSpacing(8)
        self.gear = QPushButton()
        self.gear.setObjectName("ovgear")
        self.gear.setFixedSize(38, 38)
        self.gear.setCursor(Qt.PointingHandCursor)
        png = _resource_path("zxo_settings.png")
        if png:
            self.gear.setIcon(tinted_icon(png, "#f2f2f4", 48))
            self.gear.setIconSize(QSize(24, 24))
        else:
            self.gear.setText("\u2699")
        self.gear.clicked.connect(self._menu)
        lay.addWidget(self.gear)
        col = QVBoxLayout()
        col.setSpacing(1)
        self.title = QLabel("ZSTRAP")
        self.title.setStyleSheet("color:#f5f4ef;font-size:10px;font-weight:800;letter-spacing:2px;background:transparent;")
        self.state = QLabel("Monitoring Roblox")
        self.state.setStyleSheet("color:#e9e8e3;font-size:12px;background:transparent;")
        col.addWidget(self.title)
        col.addWidget(self.state)
        lay.addLayout(col, 1)
        btn_qss = ("QPushButton{background:#121216;border:1px solid #2c2c36;color:#e9e9ee;border-radius:6px;"
                   "padding:6px 10px;font-size:10px;font-weight:700;letter-spacing:1px;}"
                   "QPushButton:hover{background:#f5f4ef;border:1px solid #f5f4ef;color:#0a0a0b;}"
                   "QPushButton:disabled{background:#0e0e11;border:1px solid #1d1d22;color:#4c4c55;}")
        self.b_inj = QPushButton("INJECT")
        self.b_inj.setCursor(Qt.PointingHandCursor)
        self.b_inj.setStyleSheet(btn_qss)
        self.b_inj.clicked.connect(self._inject)
        lay.addWidget(self.b_inj)

        self.b_un = QPushButton("UNINJECT")
        self.b_un.setCursor(Qt.PointingHandCursor)
        self.b_un.setStyleSheet("QPushButton{background:#1a1c20;border:1px solid #3a3d44;color:#d6d7da;"
                                "border-radius:6px;padding:6px 10px;font-size:10px;font-weight:700;letter-spacing:1px;}"
                                "QPushButton:hover{background:#f5f4ef;border:1px solid #f5f4ef;color:#0a0a0b;}"
                                "QPushButton:disabled{background:#0e0e11;border:1px solid #1d1d22;color:#4c4c55;}")
        self.b_un.clicked.connect(self._uninject)
        lay.addWidget(self.b_un)

        self.b_min = QPushButton("\u2212")
        self.b_min.setObjectName("ovmin")
        self.b_min.setFixedSize(24, 30)
        self.b_min.setCursor(Qt.PointingHandCursor)
        self.b_min.setToolTip("Minimize overlay  (Right Ctrl + Shift to bring it back)")
        self.b_min.setStyleSheet(
            "QPushButton{background:transparent;border:none;color:#8d9097;font-size:16px;font-weight:600;padding:0;}"
            "QPushButton:hover{background:#1f2126;border-radius:6px;color:#e9e8e3;}")
        self.b_min.clicked.connect(self.minimize)
        lay.addWidget(self.b_min)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        r = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        p.setPen(QPen(QColor(245, 244, 239, 110), 1))
        p.setBrush(QColor(8, 8, 10, 236))
        p.drawRoundedRect(r, 12, 12)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#f5f4ef"))
        p.drawRoundedRect(QRectF(1, 16, 3, self.height() - 32), 1.5, 1.5)
        p.end()

    def _menu(self):
        m = QMenu(self)
        m.setStyleSheet(
            "QMenu{background:#0a0a0d;border:1px solid #2a2a33;border-radius:10px;padding:6px;}"
            "QMenu::item{padding:8px 22px 8px 16px;border-radius:6px;color:#e9e9ee;}"
            "QMenu::item:selected{background:#2a2d33;color:#e9e8e3;}"
            "QMenu::separator{height:1px;background:#1e1e26;margin:6px 8px;}"
            "QMenu::indicator{width:12px;height:12px;}")
        a1 = QAction("Auto inject on detect", m)
        a1.setCheckable(True)
        a1.setChecked(self._auto)
        a1.toggled.connect(self._set_auto)
        m.addAction(a1)
        a2 = QAction("Repeat inject (watchdog)", m)
        a2.setCheckable(True)
        a2.setChecked(self._repeat)
        a2.toggled.connect(self._set_repeat)
        m.addAction(a2)
        m.addSeparator()
        a3 = QAction("Spoof mode (hidden from capture)", m)
        a3.setCheckable(True)
        a3.setChecked(self._spoof)
        a3.toggled.connect(self._toggle_spoof)
        m.addAction(a3)
        m.addSeparator()
        m.addAction("Minimize overlay", self.minimize)
        m.addAction("Open Zstrap", self._on_open)
        m.addAction("Hide overlay", self._on_hide)
        m.setMinimumWidth(268)
        gp = self.gear.mapToGlobal(QPoint(0, self.gear.height() + 6))
        scr = self.screen().availableGeometry() if self.screen() else None
        size = m.sizeHint()
        if scr is not None:
            gp.setX(min(gp.x(), scr.right() - size.width() - 8))
            if gp.y() + size.height() > scr.bottom():
                gp.setY(self.mapToGlobal(QPoint(0, 0)).y() - size.height() - 6)
        m.exec(gp)

    def _set_auto(self, on):
        self._auto = bool(on)
        if self._on_auto:
            self._on_auto(bool(on))

    def _set_repeat(self, on):
        self._repeat = bool(on)
        if self._on_repeat:
            self._on_repeat(bool(on))

    def _toggle_spoof(self, on):
        self.set_spoof(on)
        if self._on_spoof:
            self._on_spoof(bool(on))

    def set_spoof(self, on):
        self._spoof = bool(on)
        if self._mini is not None:
            self._mini.set_spoof(self._spoof)
        if not (_IS_WIN and _u32):
            return
        try:
            hwnd = int(self.winId())
            _u32.SetWindowDisplayAffinity.argtypes = [wintypes.HWND, wintypes.DWORD]
            _u32.SetWindowDisplayAffinity.restype = wintypes.BOOL
            ok = _u32.SetWindowDisplayAffinity(hwnd, 0x00000011 if on else 0x00000000)
            if not ok and on:
                _u32.SetWindowDisplayAffinity(hwnd, 0x00000001)
        except Exception:
            pass

    def minimize(self):
        self._minimized = True
        self._drag = None
        self.hide()
        if self._mini is None:
            self._mini = OverlayMini(spoof=self._spoof)
        self._mini.set_spoof(self._spoof)
        self._place_mini()
        self._mini.show()
        self._mini.raise_()
        self._hotkey_down = False
        self._hook_down.clear()
        self._hook_fired = False
        self._install_hook()
        self._hotkey_timer.start(80)

    def restore(self):
        self._minimized = False
        self._hotkey_timer.stop()
        self._remove_hook()
        if self._mini is not None and self._mini.isVisible():
            self._mini.hide()
        self.set_spoof(self._spoof)
        self.show()
        self.raise_()

    def hide_mini(self):
        self._minimized = False
        self._hotkey_timer.stop()
        self._remove_hook()
        if self._mini is not None and self._mini.isVisible():
            self._mini.hide()

    def _on_hotkey(self):
        if self._minimized:
            self.restore()

    def _install_hook(self):
        if self._hook or not _IS_WIN:
            return
        try:
            u = ctypes.WinDLL("user32", use_last_error=True)
            k = ctypes.WinDLL("kernel32", use_last_error=True)
            k.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
            k.GetModuleHandleW.restype = ctypes.c_void_p
            proc_type = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
            self._hook_proc = proc_type(self._ll_keyboard)
            u.SetWindowsHookExW.argtypes = [ctypes.c_int, proc_type, ctypes.c_void_p, wintypes.DWORD]
            u.SetWindowsHookExW.restype = ctypes.c_void_p
            h = u.SetWindowsHookExW(_WH_KEYBOARD_LL, self._hook_proc, k.GetModuleHandleW(None), 0)
            self._hook = h or None
        except Exception:
            self._hook = None

    def _remove_hook(self):
        if not self._hook or not _IS_WIN:
            self._hook = None
            return
        try:
            u = ctypes.WinDLL("user32", use_last_error=True)
            u.UnhookWindowsHookEx.argtypes = [ctypes.c_void_p]
            u.UnhookWindowsHookEx.restype = wintypes.BOOL
            u.UnhookWindowsHookEx(self._hook)
        except Exception:
            pass
        self._hook = None

    def _ll_keyboard(self, nCode, wParam, lParam):
        try:
            if nCode >= 0 and self._minimized and lParam:
                kb = ctypes.cast(ctypes.c_void_p(lParam), ctypes.POINTER(_KBDLLHOOKSTRUCT)).contents
                key = _norm_key(int(kb.vkCode), int(kb.flags))
                if key is not None:
                    if wParam in _WM_HK_DOWN:
                        self._hook_down.add(key)
                        if not self._hook_fired and _combo_down(self._hook_down):
                            self._hook_fired = True
                            self.hotkey_trigger.emit()
                    elif wParam in _WM_HK_UP:
                        self._hook_down.discard(key)
                        if not _combo_down(self._hook_down):
                            self._hook_fired = False
        except Exception:
            pass
        try:
            u = ctypes.WinDLL("user32", use_last_error=True)
            u.CallNextHookEx.argtypes = [ctypes.c_void_p, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
            u.CallNextHookEx.restype = ctypes.c_ssize_t
            return u.CallNextHookEx(None, nCode, wParam, lParam)
        except Exception:
            return 0

    def _place_mini(self):
        if self._mini is None:
            return
        try:
            rc = roblox_window_rect(find_roblox_pids())
        except Exception:
            rc = None
        w, h = self._mini.width(), self._mini.height()
        if rc:
            left, top, right, bottom = rc
            x = (left + right) // 2 - w // 2
            y = bottom - h - 26
        else:
            scr = QApplication.primaryScreen().availableGeometry()
            x = scr.center().x() - w // 2
            y = scr.bottom() - h - 24
        self._mini.move(x, y)

    def _hotkey_poll(self):
        if not self._minimized:
            self._hotkey_timer.stop()
            return
        try:
            u = ctypes.WinDLL("user32", use_last_error=True)
            u.GetAsyncKeyState.argtypes = [ctypes.c_int]
            u.GetAsyncKeyState.restype = ctypes.c_short
            a3 = bool(u.GetAsyncKeyState(0xA3) & 0x8000)
            ctrl = bool(u.GetAsyncKeyState(0x11) & 0x8000)
            lctrl = bool(u.GetAsyncKeyState(0xA2) & 0x8000)
            rctrl = a3 or (ctrl and not lctrl)
            rshift = bool(u.GetAsyncKeyState(0xA1) & 0x8000)
            a5 = bool(u.GetAsyncKeyState(0xA5) & 0x8000)
            menu = bool(u.GetAsyncKeyState(0x12) & 0x8000)
            lalt = bool(u.GetAsyncKeyState(0xA4) & 0x8000)
            ralt = a5 or (menu and not lalt)
            down = ralt or (rctrl and rshift)
        except Exception:
            down = False
        if down and not self._hotkey_down:
            self._hotkey_down = True
            self.restore()
            return
        self._hotkey_down = down
        self._hotkey_n += 1
        if self._hotkey_n % 12 == 0:
            self._place_mini()
        if self._mini is not None and not self._mini.isVisible():
            self._mini.show()

    def closeEvent(self, e):
        self._hotkey_timer.stop()
        self._remove_hook()
        if self._mini is not None:
            self._mini.close()
            self._mini = None
        super().closeEvent(e)

    def _inject(self):
        self.state.setText("Injecting...")
        threading.Thread(target=self._on_reinject, daemon=True, name="ZstrapOvInject").start()

    def _uninject(self):
        self.state.setText("Uninjecting...")
        threading.Thread(target=self._on_uninject, daemon=True, name="ZstrapUninject").start()

    def set_state(self, text, active):
        self.state.setText(text)
        self.b_un.setEnabled(active)



    def showEvent(self, e):
        super().showEvent(e)
        QApplication.instance().installEventFilter(self)

    def hideEvent(self, e):
        super().hideEvent(e)
        QApplication.instance().removeEventFilter(self)

    def _grab_point(self, obj):
        if obj is None or not isinstance(obj, QWidget):
            return None
        if obj is self or self.isAncestorOf(obj):
            return obj.mapToGlobal(QPoint(0, 0))
        return None

    def eventFilter(self, obj, ev):
        if not self.isVisible():
            return False
        t = ev.type()
        if t == QEvent.MouseButtonPress and ev.button() == Qt.LeftButton:
            p = self._grab_point(obj)
            if p is not None:
                self._drag = ev.globalPosition().toPoint() - self.frameGeometry().topLeft()
                self._pinned = True
                return False
        elif t == QEvent.MouseMove and self._drag is not None:
            if ev.buttons() & Qt.LeftButton:
                self.move(ev.globalPosition().toPoint() - self._drag)
                return False
        elif t == QEvent.MouseButtonRelease:
            self._drag = None
        return False
