
import os

from PySide6.QtCore import (
    Qt, QObject, Signal, QTimer, QPropertyAnimation, QEasingCurve,
    QRectF, QPointF, QVariantAnimation, QEvent, Property,
)
from PySide6.QtGui import (
    QColor, QFont, QLinearGradient, QPainter, QPen, QBrush,
)
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QFrame,
    QGraphicsOpacityEffect, QSizePolicy, QLayout, QCheckBox, QComboBox,
    QSpinBox, QDoubleSpinBox, QToolButton,
)

# Controls that sit beside the title on the header row; everything else
# (radio groups, line edits, button rows, labels, containers) takes a
# full-width row below the title/desc so nothing clips in narrow grids.
_COMPACT_TYPES = (QCheckBox, QComboBox, QSpinBox, QDoubleSpinBox)
_SELF_SIZED_TYPES = (QPushButton, QToolButton)


class Bridge(QObject):
    progress = Signal(int, str)
    finished = Signal(bool, str)


def _lerp(a, b, t):
    t = max(0.0, min(1.0, float(t)))
    return a + (b - a) * t


def _lerp_color(a, b, t):
    t = max(0.0, min(1.0, float(t)))
    return QColor(
        int(round(a.red() + (b.red() - a.red()) * t)),
        int(round(a.green() + (b.green() - a.green()) * t)),
        int(round(a.blue() + (b.blue() - a.blue()) * t)),
    )


def _paint_badge(p, rect, number):
    r = rect.adjusted(0.75, 0.75, -0.75, -0.75)
    p.save()
    p.setBrush(QColor(255, 255, 255, 14))
    p.setPen(QPen(QColor("#f5f4ef"), 1.5))
    p.drawEllipse(r)
    f = QFont("Segoe UI")
    f.setPixelSize(max(9, int(round(rect.height() * 0.37))))
    f.setWeight(QFont.DemiBold)
    p.setFont(f)
    p.setPen(QColor("#ffffff"))
    p.drawText(rect, Qt.AlignCenter, str(number))
    p.restore()


class AnimatedCard(QFrame):
    BG_OFF = QColor("#0e0f11")
    BG_ON = QColor("#15171b")
    BORDER_OFF = QColor("#2a2d33")
    BORDER_ON = QColor("#62666e")
    RADIUS = 16.0
    HOVER_MS = 180

    def __init__(self, parent=None, number=None, accent=False):
        super().__init__(parent)
        self.setObjectName("card")
        self.setFrameShape(QFrame.NoFrame)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.setMinimumWidth(0)
        self._number = number
        self.accent = bool(accent)
        self._hover_t = 0.0
        self._target = 0.0
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(self.HOVER_MS)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self._anim.valueChanged.connect(self._on_anim)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 18, 22, 18)
        lay.setSpacing(14)

    def set_number(self, number):
        self._number = number
        self.update()

    def _on_anim(self, value):
        try:
            self._hover_t = float(value)
        except Exception:
            self._hover_t = 0.0
        self.update()

    def _animate_to(self, target):
        self._target = float(target)
        try:
            self._anim.stop()
            self._anim.setStartValue(float(self._hover_t))
            self._anim.setEndValue(self._target)
            self._anim.start()
        except Exception:
            self._hover_t = self._target
            self.update()

    def enterEvent(self, event):
        self._animate_to(1.0)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._animate_to(0.0)
        super().leaveEvent(event)

    def paintEvent(self, _event):
        w = self.width()
        h = self.height()
        if w <= 1 or h <= 1:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        t = self._hover_t
        rect = QRectF(0.5, 0.5, w - 1.0, h - 1.0)
        bg = _lerp_color(self.BG_OFF, self.BG_ON, t)
        border = _lerp_color(self.BORDER_OFF, self.BORDER_ON, t)
        p.setBrush(bg)
        p.setPen(QPen(border, 1.0))
        p.drawRoundedRect(rect, self.RADIUS - 0.5, self.RADIUS - 0.5)
        if w > 60:
            x0 = rect.left() + 20.0
            x1 = rect.right() - 20.0
            grad = QLinearGradient(x0, 0.0, x1, 0.0)
            a = int(24 + 26 * max(0.0, min(1.0, t)))
            grad.setColorAt(0.0, QColor(255, 255, 255, 0))
            grad.setColorAt(0.5, QColor(255, 255, 255, a))
            grad.setColorAt(1.0, QColor(255, 255, 255, 0))
            p.setPen(QPen(QBrush(grad), 1.0))
            y = rect.top() + 1.0
            p.drawLine(QPointF(x0, y), QPointF(x1, y))
        if self._number not in (None, "") and w > 90:
            badge = QRectF(w - 18.0 - 30.0, 18.0, 30.0, 30.0)
            _paint_badge(p, badge, self._number)
        p.end()


def card(title, desc="", widget=None, number=None, accent=False, wide=False):
    """Build an AnimatedCard with a vertical body.

    The title/desc column always sits top-left and stretches. A compact
    control (checkbox/toggle, combo, spin box) shares the header row on the
    right; any other widget takes its own full-width row below the text.
    `wide=True` forces the below-row even for compact controls.
    """
    f = AnimatedCard(number=number, accent=accent)
    f.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
    f.setMinimumWidth(0)
    root = f.layout()
    header = QHBoxLayout()
    header.setContentsMargins(0, 0, 38 if number not in (None, "") else 0, 0)
    header.setSpacing(14)
    col = QVBoxLayout()
    col.setContentsMargins(0, 0, 0, 0)
    col.setSpacing(4)
    t = QLabel(str(title))
    t.setObjectName("cardt")
    t.setWordWrap(True)
    t.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
    t.setMinimumWidth(0)
    t.setStyleSheet("font-size:14px;font-weight:700;color:#e9e8e3;background:transparent;")
    t.setAlignment(Qt.AlignLeft | Qt.AlignTop)
    col.addWidget(t)
    d = None
    if desc:
        d = QLabel(str(desc))
        d.setObjectName("cardd")
        d.setWordWrap(True)
        d.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        d.setMinimumWidth(0)
        d.setStyleSheet("font-size:12px;color:#9a9da5;background:transparent;")
        d.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        col.addWidget(d)
    header.addLayout(col, 1)
    compact = (
        widget is not None
        and not wide
        and isinstance(widget, _COMPACT_TYPES)
    )
    if widget is not None and compact:
        header.addWidget(widget, 0, Qt.AlignVCenter | Qt.AlignRight)
    root.addLayout(header)
    if widget is not None and not compact:
        if isinstance(widget, _SELF_SIZED_TYPES):
            root.addWidget(widget, 0, Qt.AlignLeft)
        else:
            root.addWidget(widget, 0)
    try:
        root.addStretch(1)
    except Exception:
        pass
    f.title_label = t
    f.desc_label = d
    f.header_layout = header
    f.compact_widget = compact
    return f


class PillButton(QPushButton):
    _STYLES = {
        "primary": (
            "QPushButton#primary {"
            " background-color:#f5f4ef; color:#08090a; border:1px solid #f5f4ef;"
            " border-radius:12px; padding:0 20px; min-height:44px;"
            " font-size:13px; font-weight:700; }"
            "QPushButton#primary:hover { background-color:#f2f0eb; border-color:#f2f0eb; }"
            "QPushButton#primary:pressed { background-color:#dedcd4; border-color:#dedcd4; }"
            "QPushButton#primary:disabled { background-color:#2a2d33; border-color:#2a2d33; color:#6b6e76; }"
        ),
        "ghostpill": (
            "QPushButton#ghostpill {"
            " background-color:transparent; color:#f5f4ef; border:1px solid #3a3d44;"
            " border-radius:12px; padding:0 20px; min-height:44px;"
            " font-size:13px; font-weight:600; }"
            "QPushButton#ghostpill:hover { background-color:rgba(255,255,255,0.06); border-color:#62666e; }"
            "QPushButton#ghostpill:pressed { background-color:rgba(255,255,255,0.10); }"
            "QPushButton#ghostpill:disabled { color:#6b6e76; border-color:#2a2d33; }"
        ),
    }

    def __init__(self, text="", kind="primary", parent=None):
        super().__init__(text, parent)
        self._kind = kind if kind in self._STYLES else "primary"
        self.setObjectName(self._kind)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(44)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        self.setStyleSheet(self._STYLES[self._kind])

    def set_kind(self, kind):
        if kind not in self._STYLES:
            kind = "primary"
        self._kind = kind
        self.setObjectName(kind)
        self.setStyleSheet(self._STYLES[kind])


class NumberBadge(QWidget):
    def __init__(self, number="", size=30, parent=None):
        super().__init__(parent)
        self._number = number
        self._size = max(16, int(size))
        self.setFixedSize(self._size, self._size)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)

    def set_number(self, number):
        self._number = number
        self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        _paint_badge(p, QRectF(0.0, 0.0, float(self.width()), float(self.height())), self._number)
        p.end()


class PageHero(QWidget):
    SLIDE_PX = 12
    REVEAL_MS = 260

    def __init__(self, title, sub="", action=None, eyebrow=None, parent=None):
        super().__init__(parent)
        self._played = False
        self._reveal = 1.0
        self._anim = None
        self._fx = None
        self._kick = None
        self._outer = QVBoxLayout(self)
        self._outer.setContentsMargins(0, 0, 0, 0)
        self._outer.setSpacing(0)
        self._inner = QWidget(self)
        self._inner.setObjectName("heroInner")
        self._outer.addWidget(self._inner)
        row = QHBoxLayout(self._inner)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(20)
        left = QVBoxLayout()
        left.setContentsMargins(0, 0, 0, 0)
        left.setSpacing(8)
        self.eyebrow_label = None
        if eyebrow:
            eb = QLabel(str(eyebrow).upper())
            eb.setObjectName("eyebrow")
            ef = QFont("Segoe UI")
            ef.setPixelSize(11)
            ef.setWeight(QFont.Bold)
            ef.setLetterSpacing(QFont.AbsoluteSpacing, 1.6)
            eb.setFont(ef)
            eb.setStyleSheet("font-size:11px;font-weight:700;color:#7d8088;background:transparent;")
            left.addWidget(eb, 0, Qt.AlignLeft)
            self.eyebrow_label = eb
        self.title_label = QLabel(str(title))
        self.title_label.setObjectName("h1")
        hf = QFont("Segoe UI")
        hf.setPixelSize(44)
        hf.setWeight(QFont.Black)
        hf.setLetterSpacing(QFont.AbsoluteSpacing, -0.8)
        self.title_label.setFont(hf)
        self.title_label.setStyleSheet(
            "font-size:44px;font-weight:900;color:#e9e8e3;background:transparent;"
        )
        self.title_label.setWordWrap(True)
        left.addWidget(self.title_label)
        self.sub_label = QLabel(str(sub or ""))
        self.sub_label.setObjectName("sub")
        self.sub_label.setWordWrap(True)
        self.sub_label.setStyleSheet("font-size:14px;color:#9a9da5;background:transparent;")
        if sub:
            left.addWidget(self.sub_label)
        else:
            self.sub_label.hide()
        row.addLayout(left, 1)
        self.action_widget = None
        if action is not None:
            act = action
            if isinstance(action, QLayout):
                wrap = QWidget()
                wrap_lay = QVBoxLayout(wrap)
                wrap_lay.setContentsMargins(0, 0, 0, 0)
                wrap_lay.addLayout(action)
                act = wrap
            if isinstance(act, QWidget):
                self.action_widget = act
                row.addWidget(act, 0, Qt.AlignBottom | Qt.AlignRight)

    def _get_reveal(self):
        return self._reveal

    def _set_reveal(self, value):
        try:
            v = max(0.0, min(1.0, float(value)))
        except Exception:
            v = 1.0
        self._reveal = v
        try:
            if self._fx is not None:
                self._fx.setOpacity(v)
            m = int(round((1.0 - v) * self.SLIDE_PX))
            self._outer.setContentsMargins(0, m, 0, 0)
        except Exception:
            pass

    reveal = Property(float, _get_reveal, _set_reveal)

    def showEvent(self, event):
        super().showEvent(event)
        if self._played:
            return
        self._played = True
        try:
            self._fx = QGraphicsOpacityEffect(self._inner)
            self._fx.setOpacity(0.0)
            self._inner.setGraphicsEffect(self._fx)
            self._set_reveal(0.0)
            self._kick = QTimer(self)
            self._kick.setSingleShot(True)
            self._kick.timeout.connect(self._start_reveal)
            self._kick.start(0)
        except Exception:
            self._cleanup_reveal()

    def _start_reveal(self):
        try:
            if not self.isVisible():
                self._cleanup_reveal()
                return
            anim = QPropertyAnimation(self, b"reveal", self)
            anim.setDuration(self.REVEAL_MS)
            anim.setStartValue(0.0)
            anim.setEndValue(1.0)
            anim.setEasingCurve(QEasingCurve.OutCubic)
            anim.finished.connect(self._cleanup_reveal)
            self._anim = anim
            anim.start()
        except Exception:
            self._cleanup_reveal()

    def _cleanup_reveal(self):
        try:
            a = self._anim
            self._anim = None
            if a is not None:
                try:
                    a.stop()
                except Exception:
                    pass
            self._reveal = 1.0
            if self._fx is not None:
                try:
                    self._fx.setOpacity(1.0)
                except Exception:
                    pass
            self._inner.setGraphicsEffect(None)
            self._fx = None
            self._outer.setContentsMargins(0, 0, 0, 0)
        except Exception:
            pass


def page_header(title, sub="", action=None, eyebrow=None):
    return PageHero(title, sub, action=action, eyebrow=eyebrow)


def _clear_effect(widget, effect):
    try:
        if widget.graphicsEffect() is effect:
            widget.setGraphicsEffect(None)
    except Exception:
        pass


def stagger_in(container, widgets, step=35, dur=220):
    timers = []
    anims = []
    try:
        items = list(widgets or [])
    except Exception:
        return
    owner = container if isinstance(container, QObject) else None
    for i, w in enumerate(items):
        try:
            if w is None or w.graphicsEffect() is not None:
                continue
            eff = QGraphicsOpacityEffect(w)
            eff.setOpacity(0.0)
            w.setGraphicsEffect(eff)
        except Exception:
            continue
        timer_owner = owner if owner is not None else w
        t = QTimer(timer_owner)
        t.setSingleShot(True)

        def _go(w=w, eff=eff):
            try:
                try:
                    from shiboken6 import isValid
                    if not isValid(w) or not isValid(eff):
                        return
                except ImportError:
                    pass
                if w.graphicsEffect() is not eff:
                    return
                anim = QPropertyAnimation(eff, b"opacity", w)
                anim.setDuration(max(1, int(dur)))
                anim.setStartValue(0.0)
                anim.setEndValue(1.0)
                anim.setEasingCurve(QEasingCurve.OutCubic)
                anim.finished.connect(lambda w=w, eff=eff: _clear_effect(w, eff))
                anims.append(anim)
                anim.start()
            except Exception:
                _clear_effect(w, eff)

        t.timeout.connect(_go)
        timers.append(t)
        try:
            t.start(max(0, int(i * step)))
        except Exception:
            _clear_effect(w, eff)
    try:
        setattr(container, "_stagger_timers", timers)
        setattr(container, "_stagger_anims", anims)
    except Exception:
        pass


def open_path(p):
    if os.name == "nt":
        os.startfile(p)
