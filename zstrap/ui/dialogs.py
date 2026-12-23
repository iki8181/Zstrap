
import threading, traceback

from PySide6.QtCore import (
    Qt, Signal, QTimer, QRectF,
)
from PySide6.QtGui import (
    QPixmap, QPainter, QColor, QFont, QPen, QLinearGradient, QBrush,
)
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QProgressBar, QMessageBox,
    QDialog,
)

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

_PANEL_BG = "#0e0f11"
_PANEL_BORDER = "#2a2d33"
_RING_TRACK = "#2a2d33"
_WHITE = "#f5f4ef"
_MUTED = "#9a9da5"
_DIM = "#7d8088"
_INK = "#08090a"


def _brand_pixmap(size):
    size = int(size)
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)
    rect = QRectF(0.5, 0.5, size - 1.0, size - 1.0)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(_WHITE))
    p.drawRoundedRect(rect, size * 0.26, size * 0.26)
    f = QFont("Segoe UI")
    f.setPixelSize(max(8, int(round(size * 0.56))))
    f.setWeight(QFont.Black)
    p.setFont(f)
    p.setPen(QColor(_INK))
    p.drawText(QRectF(0, 0, size, size), Qt.AlignCenter, "Z")
    p.end()
    return pm


class LaunchRing(QWidget):

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(56, 56)
        self._angle = 0
        self._logo = _brand_pixmap(26)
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
        r = QRectF(5, 5, self.width() - 10, self.height() - 10)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(_RING_TRACK), 3))
        p.drawEllipse(r)
        pen = QPen(QColor(_WHITE), 3)
        pen.setCapStyle(Qt.RoundCap)
        p.setPen(pen)
        p.drawArc(r, int((-self._angle) * 16), int(105 * 16))
        if not self._logo.isNull():
            p.drawPixmap(self.width() // 2 - 13, self.height() // 2 - 13, self._logo)
        p.end()


class LaunchDialog(QDialog):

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
        pm = _brand_pixmap(24)
        if not pm.isNull():
            logo.setPixmap(pm)
        logo.setFixedSize(24, 24)
        head.addWidget(logo)
        name = QLabel(APP_NAME)
        name.setStyleSheet(
            "font-size:15px;font-weight:700;color:%s;letter-spacing:0.3px;background:transparent;" % _WHITE
        )
        head.addWidget(name)
        ver = QLabel(self._brand)
        ver.setStyleSheet("font-size:11px;color:%s;padding-top:2px;background:transparent;" % _DIM)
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
        self.title.setStyleSheet("font-size:16px;font-weight:700;color:%s;background:transparent;" % _WHITE)
        self.detail = QLabel("Checking the installed build, updating if Roblox shipped a new one.")
        self.detail.setWordWrap(True)
        self.detail.setStyleSheet("font-size:12px;color:%s;background:transparent;" % _MUTED)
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
            "QProgressBar{background:#1a1c21;border:none;border-radius:2px;}"
            "QProgressBar::chunk{border-radius:2px;background:%s;}" % _WHITE
        )
        lay.addWidget(self.bar)

        self.br = Bridge()
        self.br.progress.connect(self._on_progress)
        self.br.finished.connect(self._done)
        threading.Thread(target=self._run, daemon=True).start()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        rect = QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0)
        p.setPen(QPen(QColor(_PANEL_BORDER), 1.0))
        p.setBrush(QColor(_PANEL_BG))
        p.drawRoundedRect(rect, 16, 16)
        x0 = rect.left() + 22.0
        x1 = rect.right() - 22.0
        grad = QLinearGradient(x0, 0.0, x1, 0.0)
        grad.setColorAt(0.0, QColor(255, 255, 255, 0))
        grad.setColorAt(0.5, QColor(255, 255, 255, 26))
        grad.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.setPen(QPen(QBrush(grad), 1.0))
        p.drawLine(x0, rect.top() + 1.0, x1, rect.top() + 1.0)
        p.end()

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
