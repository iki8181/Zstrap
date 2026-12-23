
import sys, os, re, json, time, shutil, zipfile, hashlib, subprocess, threading, traceback
import base64, ctypes, queue, stat, datetime, struct, math, random
import urllib.request, urllib.error
from ctypes import wintypes
from PySide6.QtCore import (Qt, QObject, Signal, QTimer, QPropertyAnimation, QEasingCurve,
                            QPoint, QRectF, QSize, QVariantAnimation, QEvent)
from PySide6.QtGui import (QIcon, QPixmap, QPainter, QColor, QLinearGradient, QRadialGradient,
                           QFont, QPen, QBrush, QFontMetrics, QPainterPath, QAction)
from PySide6.QtWidgets import (QApplication, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel,
                               QPushButton, QListWidget, QListWidgetItem, QStackedWidget, QTableWidget,
                               QTableWidgetItem, QHeaderView, QAbstractItemView, QLineEdit, QCheckBox,
                               QComboBox, QSpinBox, QProgressBar, QFileDialog, QMessageBox, QFrame,
                               QRadioButton, QButtonGroup, QDialog, QScrollArea, QSizePolicy, QSizeGrip,
                               QGraphicsOpacityEffect, QMenu)

from ..core.config import (
    APP_DIR,
    APP_NAME,
    APP_VER,
    CHANNEL_RE,
    CUSTOM_FONT,
    DEFAULT_CHANNEL,
    EMOJI_PRESETS,
    HISTORY_FILE,
    MODS_DIR,
    VER_RE,
    ZSTRAP_FALLBACK_BUILD,
    _write_json,
    load_settings,
    log,
    save_settings,
)

from .theme import (
    AnimatedStack,
    GradientBG,
    NavListWidget,
    QSS,
    SidebarFrame,
    TitleBar,
    Toggle,
    WelcomeOverlay,
    app_icon,
    nav_icon,
)

from .widgets import (
    Bridge,
    card,
    open_path,
    page_header,
    stagger_in,
)

from ..core.system import (
    NamedMutex,
    _clear_ro,
)

from .overlay import (
    RobloxOverlay,
)

from .dialogs import (
    LaunchDialog,
)

from ..core.memory import (
    _IS_WIN,
    _u32,
    find_roblox_pid,
    find_roblox_pids,
    roblox_window_rect,
    running_build_string,
)

from ..core.flags import (
    build_flags,
    infer_value,
)

from ..core.presets import (
    PRESETS,
    get_preset,
)

from ..core.injector import (
    get_live_status,
    originals_count,
    revert_live,
    start_live_injector,
)

from ..core.offsets import (
    get_offsets,
    get_zstrap_build,
)

from ..core.deploy import (
    get_client_version,
    init_connectivity,
    install_version,
    installed_versions,
    is_installed,
    version_dir,
    version_in_use,
)

from ..core.dumper import (
    dump_offsets,
)

from ..core.integrations import (
    load_history,
)

from ..core.launch import (
    prepare_and_launch,
    resolve_target,
    set_default_launcher,
)


class _CardGrid(QWidget):
    """Card grid that drops a column before its cards would clip."""

    def __init__(self, cards, max_cols=2, spacing=14, parent=None):
        super().__init__(parent)
        self._cards = list(cards)
        self._max = max(1, int(max_cols))
        self._cols = 0
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setSpacing(spacing)
        self._apply(self._max)

    def _apply(self, cols):
        cols = max(1, min(self._max, cols))
        if cols == self._cols:
            return
        self._cols = cols
        while self._grid.count():
            self._grid.takeAt(0)
        for i, c in enumerate(self._cards):
            self._grid.addWidget(c, i // cols, i % cols)
        for c in range(self._max):
            self._grid.setColumnStretch(c, 1 if c < cols else 0)

    def resizeEvent(self, e):
        w = e.size().width()
        for n in range(self._max, 0, -1):
            self._apply(n)
            if n == 1 or self._grid.minimumSize().width() <= w:
                break
        super().resizeEvent(e)


class Main(QWidget):
    build_ready = Signal(str)
    dumper_progress = Signal(int, str)
    dumper_done = Signal(object)
    ICONS = ("puzzle", "flag", "layers", "palette", "plug", "sliders-horizontal", "zap", "download",
             "history", "database", "info")
    PAGES = (("Mods", "_page_mods"), ("FastFlags", "_page_flags"), ("Presets", "_page_presets"),
             ("Appearance", "_page_graphics"),
             ("Integrations", "_page_integrations"), ("Behaviour", "_page_behaviour"),
             ("Installation", "_page_install"), ("Game History", "_page_history"),
             ("Dumper", "_page_dumper"), ("About", "_page_about"))
    DISCORD_URL = "https://discord.gg/q2yJPSuqwN" 

    def __init__(self):
        super().__init__()
        self.setObjectName("root")
        self.setWindowFlags(Qt.Window | Qt.FramelessWindowHint)
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(app_icon())
        self.resize(1120, 720)
        self.setMinimumSize(980, 680)
        self.s = load_settings()
        geo = self.s.get("window_geo")
        if isinstance(geo, list) and len(geo) == 4:
            try:
                x, y, gw, gh = (int(v) for v in geo)
                if gw >= 980 and gh >= 680:
                    self.move(x, y)
                    self.resize(gw, gh)
            except (TypeError, ValueError):
                pass
        self.br = Bridge()
        self.br.progress.connect(self._on_progress)
        self.br.finished.connect(self._on_finished)
        self.dumper_progress.connect(self._on_dump_progress)
        self.dumper_done.connect(self._on_dump_done)
        self._dumping = False
        self.busy = False
        self._risen = False
        self._pages_built = set()
        self.zs_build = ""

        self.bg = GradientBG(self)
        self.bg.lower()
        self._build_shell()
        self.setStyleSheet(QSS)
        self.build_ready.connect(self._on_build)

        self.live_t = QTimer(self)
        self.live_t.timeout.connect(self._refresh_live)
        self.live_t.start(1500)
        self._refresh_live()

        self.overlay = None
        self._ov_visible = True
        self._ov_pid = 0
        self._ov_injected_pid = 0
        self._ov_no_auto = 0
        self._welcomed = False
        self._launched_hidden = False
        self.ov_t = QTimer(self)
        self.ov_t.timeout.connect(self._overlay_tick)
        self.ov_t.start(800)

        self.setWindowOpacity(0.0)
        self._fade = QPropertyAnimation(self, b"windowOpacity", self)
        self._fade.setDuration(240)
        self._fade.setEasingCurve(QEasingCurve.OutQuint)
        self._fade.setStartValue(0.0)
        self._fade.setEndValue(1.0)


    def _build_shell(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(1, 1, 1, 1)
        outer.setSpacing(0)

        self.topbar = TitleBar(self)
        outer.addWidget(self.topbar)

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)

        side = SidebarFrame()
        side.setFixedWidth(236)
        side.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Expanding)
        sv = QVBoxLayout(side)
        sv.setContentsMargins(16, 18, 16, 14)
        sv.setSpacing(10)

        brand = QHBoxLayout()
        brand.setContentsMargins(2, 0, 0, 0)
        brand.setSpacing(10)
        logo = QLabel()
        pm = app_icon().pixmap(34, 34)
        if not pm.isNull():
            logo.setPixmap(pm)
        logo.setFixedSize(34, 34)
        brand.addWidget(logo)
        bcol = QVBoxLayout()
        bcol.setContentsMargins(0, 0, 0, 0)
        bcol.setSpacing(0)
        bname = QLabel(APP_NAME)
        bname.setObjectName("brand")
        bver = QLabel("v" + APP_VER)
        bver.setObjectName("ver")
        bcol.addWidget(bname)
        bcol.addWidget(bver)
        brand.addLayout(bcol)
        brand.addStretch(1)
        sv.addLayout(brand)
        sv.addSpacing(10)

        cap = QLabel("MENU")
        cap.setObjectName("menucap")
        sv.addWidget(cap)

        self.nav = NavListWidget()
        self.stack = AnimatedStack()
        self.stack.setObjectName("stage")
        for icon_name, (name, meth) in zip(self.ICONS, self.PAGES):
            self.nav.addItem(QListWidgetItem(nav_icon(icon_name), name))
            self.stack.addWidget(QWidget())
        self.nav.currentRowChanged.connect(self._on_nav)
        self.nav.setCurrentRow(1)
        sv.addWidget(self.nav, 1)

        self.live_lbl = QLabel("")
        self.live_lbl.setWordWrap(True)
        self.live_lbl.setStyleSheet("color:#d6d7da;font-size:11px;")
        sv.addWidget(self.live_lbl)

        body.addWidget(side)

        right = QVBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(0)
        right.addWidget(self.stack, 1)

        bar = QFrame()
        bar.setObjectName("bottombar")
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(20, 10, 14, 10)
        bl.setSpacing(8)
        self.status = QLabel("")
        self.status.setObjectName("sub")
        bl.addWidget(self.status, 1)
        b_save = QPushButton("Save")
        b_save.clicked.connect(self.save)
        b_launch = QPushButton("Launch Roblox")
        b_launch.setObjectName("primary")
        b_launch.setMinimumWidth(150)
        b_launch.clicked.connect(self.launch)
        for b in (b_save, b_launch):
            bl.addWidget(b)
        grip = QSizeGrip(bar)
        grip.setFixedSize(14, 14)
        bl.addWidget(grip, 0, Qt.AlignBottom | Qt.AlignRight)
        right.addWidget(bar)

        body.addLayout(right, 1)
        outer.addLayout(body, 1)

    def showEvent(self, e):
        super().showEvent(e)
        if self._risen:
            return
        self._risen = True
        self._fade.start()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.bg.setGeometry(self.rect())
        if getattr(self, "welcome", None) is not None and self.welcome.isVisible():
            self.welcome.setGeometry(self.rect())


    def _ensure_overlay(self):
        if self.overlay is not None:
            return self.overlay
        self.overlay = RobloxOverlay(
            self._ov_uninject, self._ov_reinject, self._ov_open, self._ov_hide,
            on_spoof=self._ov_set_spoof, spoof=self.s.get("overlay_spoof", False),
            on_auto=self._ov_set_auto, on_repeat=self._ov_set_repeat,
            auto=self.s.get("overlay_auto_inject", True),
            repeat=self.s.get("overlay_repeat_inject", True))
        pos = self.s.get("overlay_pos")
        if isinstance(pos, list) and len(pos) == 2:
            try:
                self.overlay.move(int(pos[0]), int(pos[1]))
                self.overlay._pinned = bool(self.s.get("overlay_pinned"))
            except (TypeError, ValueError):
                pass
        return self.overlay

    def _ov_set_auto(self, on):
        self.s["overlay_auto_inject"] = bool(on)
        save_settings(self.s)

    def _ov_set_repeat(self, on):
        self.s["overlay_repeat_inject"] = bool(on)
        save_settings(self.s)

    def _ov_set_spoof(self, on):
        on = bool(on)
        self.s["overlay_spoof"] = on
        save_settings(self.s)
        if self.overlay is not None:
            self.overlay.set_spoof(on)
        if hasattr(self, "t_spoof") and self.t_spoof.isChecked() != on:
            self.t_spoof.blockSignals(True)
            self.t_spoof.setChecked(on)
            self.t_spoof.blockSignals(False)

    def _ov_uninject(self):
        res = revert_live()
        self._ov_no_auto = self._ov_pid
        self._ov_injected_pid = 0
        self.br.finished.emit(True, "Uninjected - %d flag(s) restored." % res.get("restored", 0))

    def _ov_reinject(self):
        pid = find_roblox_pid()
        if not pid:
            return
        flags = build_flags(self.s) if (self.t_flags.isChecked() if hasattr(self, "t_flags") else True) else {}
        if not flags:
            return
        self._ov_no_auto = 0
        start_live_injector(pid, flags, repeat=self.s.get("overlay_repeat_inject", True))
        self._ov_injected_pid = pid
        self._ov_visible = True
        self.br.finished.emit(True, "Re-injected %d flag(s)." % len(flags))

    def _ov_open(self):
        self._launched_hidden = False
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _ov_hide(self):
        self._ov_visible = False
        if self.overlay is not None:
            self.overlay.hide()
            self.overlay.hide_mini()
        if hasattr(self, "t_ov"):
            self.t_ov.blockSignals(True)
            self.t_ov.setChecked(False)
            self.t_ov.blockSignals(False)
        self.status.setText("Overlay hidden. Toggle it again from Behaviour.")

    def _ov_toggle(self, on):
        self._ov_visible = bool(on)
        if not on and self.overlay is not None:
            self.overlay.hide()
            self.overlay.hide_mini()
        elif on:
            self._overlay_tick()

    def _save_all(self):
        if hasattr(self, "tbl"):
            self.s["flags"] = self._table_flags()
        if hasattr(self, "t_spoof"):
            self.s["overlay_spoof"] = self.t_spoof.isChecked()
        self.s["window_geo"] = [self.x(), self.y(), self.width(), self.height()]
        ov = self.overlay
        if ov is not None:
            self.s["overlay_pos"] = [ov.x(), ov.y()]
            self.s["overlay_pinned"] = bool(ov._pinned)
        try:
            self._collect(quiet=True)
        except Exception:
            log(traceback.format_exc())
        save_settings(self.s)

    def closeEvent(self, e):
        try:
            self._save_all()
        except Exception:
            log(traceback.format_exc())
        self.ov_t.stop()
        if self.overlay is not None:
            self.overlay.close()
        super().closeEvent(e)
        QApplication.quit()

    def _overlay_tick(self):
        pid = find_roblox_pid()
        self._ov_pid = pid
        ov = self.overlay
        if not pid:
            self._ov_injected_pid = 0
            self._ov_no_auto = 0
            if ov is not None:
                if ov.isVisible():
                    ov.hide()
                ov.hide_mini()
            if self._launched_hidden and not self.isVisible():
                QApplication.quit()
            return
        ov = self._ensure_overlay()
        self.ov_t.start(random.randint(700, 1300))
        if self.s.get("overlay_spoof", False) and not ov._spoof:
            ov.set_spoof(True)
        st = get_live_status()
        stage = st.get("stage", "idle")

        if (self.s.get("overlay_auto_inject", True) and pid != self._ov_injected_pid
                and pid != self._ov_no_auto
                and not originals_count(pid) and stage in ("idle", "ended", "reverted", "timeout")):
            flags = build_flags(self.s) if (self.t_flags.isChecked() if hasattr(self, "t_flags") else True) else {}
            if flags:
                start_live_injector(pid, flags, repeat=self.s.get("overlay_repeat_inject", True))
                self._ov_injected_pid = pid
                stage = "waiting"
        if stage == "active":
            ov.set_state("Injected - %d flag(s)" % st.get("written", 0), True)
        elif stage == "waiting":
            ov.set_state("Waiting for client...", True)
        elif stage == "mismatch":
            ov.set_state("Offsets mismatch - not injected", False)
        elif stage == "reverted":
            ov.set_state("Uninjected - originals restored", False)
        elif originals_count(pid):
            ov.set_state("Injected - %d flag(s)" % originals_count(pid), True)
        else:
            ov.set_state("Roblox detected - not injected", False)
        if not self._ov_visible:
            if ov._minimized:
                ov.hide_mini()
            return
        if ov._minimized:
            return
        if not ov._pinned:
            rc = roblox_window_rect(find_roblox_pids())
            if rc:
                left, top, right, bottom = rc
                x = right - ov.width() - 24
                y = top + 24
                ov.move(max(left, x), max(top, y))
        if not ov.isVisible():
            ov.show()
        ov.raise_()
        if _IS_WIN and _u32:
            try:
                _u32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                                              ctypes.c_int, ctypes.c_int, wintypes.UINT]
                _u32.SetWindowPos.restype = wintypes.BOOL
                _u32.SetWindowPos(int(ov.winId()), wintypes.HWND(-1), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)
            except Exception:
                pass

    def _refresh_live(self):
        try:
            st = get_live_status()
        except Exception:
            return
        stage, msg = st.get("stage", "idle"), st.get("message", "")
        if stage == "active":
            self.live_lbl.setText("\u25cf  live offsets: %s" % (st.get("running") or "active"))
            self.live_lbl.setStyleSheet(self._live_style("#f2f0eb", bold=True))
        elif stage in ("mismatch", "no_offsets", "timeout", "unavailable"):
            self.live_lbl.setText("\u25cf  live offsets off - JSON only")
            self.live_lbl.setStyleSheet(self._live_style("#d6d7da"))
        elif stage == "waiting":
            self.live_lbl.setText("\u25cf  waiting for Roblox...")
            self.live_lbl.setStyleSheet(self._live_style("#f0d27a"))
        else:
            self.live_lbl.setText("")
            self.live_lbl.setStyleSheet("")
        if msg:
            self.live_lbl.setToolTip(msg)

    def _live_style(self, color, bold=False):
        return "color:%s;font-size:11px;%s" % (color, "font-weight:700;" if bold else "")

    def _ensure_page(self, i):
        name, meth = self.PAGES[i]
        if name in self._pages_built:
            return
        self._pages_built.add(name)
        try:
            page = getattr(self, meth)()
        except Exception:
            log(traceback.format_exc())
            page = QWidget()
        old = self.stack.widget(i)
        self.stack.removeWidget(old)
        old.deleteLater()
        self.stack.insertWidget(i, page)

    def _ensure_all_pages(self):
        for i in range(len(self.PAGES)):
            self._ensure_page(i)

    def _on_nav(self, i):
        if i < 0:
            return
        self._ensure_page(i)
        self.stack.setCurrentIndex(i)
        if self.PAGES[i][0] == "Game History":
            self._load_history()
        elif self.PAGES[i][0] == "Dumper":
            self._refresh_dump_info()


    def _scroll_page(self, header):
        inner = QWidget()
        inner.setObjectName("pageInner")
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(40, 28, 40, 32)
        lay.setSpacing(16)
        if isinstance(header, QWidget):
            lay.addWidget(header)
        else:
            lay.addLayout(header)
        lay.addSpacing(4)
        sc = QScrollArea()
        sc.setObjectName("pageScroll")
        sc.setWidgetResizable(True)
        sc.setFrameShape(QFrame.NoFrame)
        sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        sc.setWidget(inner)
        return sc, lay

    def _card_grid(self, cards, cols=2, spacing=14):
        return _CardGrid(cards, max_cols=cols, spacing=spacing)

    def _stagger(self, container, items):
        # Animation is cosmetic: a helper mismatch must never stop the page from building.
        try:
            stagger_in(container, items)
        except Exception:
            pass

    def _page_mods(self):
        b_open = QPushButton("Open Mods Folder")
        b_open.setCursor(Qt.PointingHandCursor)
        b_open.setStyleSheet("QPushButton{background:#e4e2dc;color:#08090a;border:none;border-radius:18px;"
                             "padding:10px 20px;font-weight:700;}"
                             "QPushButton:hover{background:#e9e7df;}")
        b_open.clicked.connect(self.open_mods)
        w, lay = self._scroll_page(page_header(
            "Mods",
            "Files placed in the Modifications folder are copied over the Roblox client every time you launch. Removing a file restores the original.",
            action=b_open, eyebrow="01 / MODS"))
        self.t_mods = Toggle()
        self.t_mods.setChecked(self.s["apply_mods"])
        c1 = card("Apply mods on launch", "Copy everything from the Modifications folder into the client.", self.t_mods, number=1)
        self.c_emoji = QComboBox()
        self.emoji_keys = ["default"] + list(EMOJI_PRESETS)
        self.c_emoji.addItems(["Default", "Catmoji", "Windows 11", "Windows 10", "Windows 8.1"])
        self.c_emoji.setCurrentIndex(self.emoji_keys.index(self.s["emoji"]) if self.s["emoji"] in self.emoji_keys else 0)
        c2 = card("Emoji font", "Downloaded once from GitHub and verified by checksum.", self.c_emoji, number=2)
        fbox = QWidget()
        fl = QHBoxLayout(fbox)
        fl.setContentsMargins(0, 0, 0, 0)
        b_font = QPushButton("Choose font...")
        b_font.clicked.connect(self.font_choose)
        b_fontx = QPushButton("Remove")
        b_fontx.setObjectName("danger")
        b_fontx.clicked.connect(self.font_remove)
        fl.addWidget(b_font)
        fl.addWidget(b_fontx)
        c3 = card("Custom font", "Use any .ttf / .otf as the Roblox UI font.", fbox, number=3)
        self.mods_info = QLabel("")
        self.mods_info.setObjectName("sub")
        self.mods_info.setWordWrap(True)
        c4 = card("Modifications folder", "Files staged for the next launch.", self.mods_info, number=4)
        lay.addWidget(self._card_grid([c1, c2, c3, c4]))
        self._refresh_mods()
        lay.addStretch(1)
        self._stagger(w, [c1, c2, c3, c4])
        return w

    def _page_flags(self):
        w, lay = self._scroll_page(page_header(
            "FastFlags",
            "FFlags are injected live into the Roblox offsets the moment you add, edit or remove one while the client is running - and on launch through the live injector. No ClientAppSettings.json is written.",
            eyebrow="02 / FLAGS"))
        row = QHBoxLayout()
        self.f_search = QLineEdit()
        self.f_search.setPlaceholderText("Search flags...")
        self.f_search.textChanged.connect(self._filter_flags)
        row.addWidget(self.f_search, 1)
        for text, fn in (("Import JSON", self.flags_import), ("Export JSON", self.flags_export)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            row.addWidget(b)
        lay.addLayout(row)
        self.tbl = QTableWidget(0, 2)
        self.tbl.setHorizontalHeaderLabels(["Flag", "Value"])
        self.tbl.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tbl.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.tbl.verticalHeader().setVisible(False)
        self.tbl.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tbl.setEditTriggers(QAbstractItemView.DoubleClicked | QAbstractItemView.EditKeyPressed)
        self.tbl.setMinimumHeight(320)
        lay.addWidget(self.tbl, 1)
        add = QHBoxLayout()
        self.f_name = QLineEdit()
        self.f_name.setPlaceholderText("Flag name  (e.g. DFIntTaskSchedulerTargetFps)")
        self.f_val = QLineEdit()
        self.f_val.setPlaceholderText("Value")
        self.f_val.setFixedWidth(160)
        b_add = QPushButton("Add")
        b_add.setObjectName("primary")
        b_add.clicked.connect(self.flag_add)
        self.f_val.returnPressed.connect(self.flag_add)
        b_del = QPushButton("Delete selected")
        b_del.setObjectName("danger")
        b_del.clicked.connect(self.flag_delete)
        for x in (self.f_name, self.f_val, b_add, b_del):
            add.addWidget(x, 1 if x is self.f_name else 0)
        lay.addLayout(add)
        self._load_table()
        self.tbl.itemChanged.connect(lambda _it: self._auto_apply())
        return w

    def _page_presets(self):
        w, lay = self._scroll_page(page_header(
            "Presets",
            "Curated FastFlag packs. Only one preset can run at a time. Turn one on and its flags are merged into live injection and launch. Your own flags on the FastFlags tab override the preset.",
            eyebrow="03 / PRESETS"))
        self.preset_toggles = {}
        p_cards = []
        for p in PRESETS:
            t = Toggle()
            t.setChecked(self.s.get("preset", "") == p["id"])
            t.toggled.connect(lambda on, pid=p["id"]: self._set_preset(pid, on))
            self.preset_toggles[p["id"]] = t
            p_cards.append(card(p["name"], p["desc"], t))
        if p_cards:
            lay.addWidget(self._card_grid(p_cards))
        self.p_cap = QLabel("")
        self.p_cap.setObjectName("sub")
        lay.addWidget(self.p_cap)
        self.p_search = QLineEdit()
        self.p_search.setPlaceholderText("Filter flags...")
        self.p_search.textChanged.connect(self._filter_preset)
        lay.addWidget(self.p_search)
        self.ptbl = QTableWidget(0, 2)
        self.ptbl.setHorizontalHeaderLabels(["Flag", "Value"])
        self.ptbl.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.ptbl.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.ptbl.verticalHeader().setVisible(False)
        self.ptbl.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.ptbl.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.ptbl.setMinimumHeight(280)
        lay.addWidget(self.ptbl)
        lay.addStretch(1)
        self._fill_preset_table()
        self._stagger(w, p_cards)
        return w

    def _shown_preset_id(self):
        cur = self.s.get("preset", "")
        if get_preset(cur):
            return cur
        return PRESETS[0]["id"] if PRESETS else ""

    def _fill_preset_table(self, *_a):
        p = get_preset(self._shown_preset_id())
        self.ptbl.setRowCount(0)
        if not p:
            self.p_cap.setText("")
            return
        on = self.s.get("preset", "") == p["id"]
        self.p_cap.setText("%s flags (%d)%s" % (p["name"], len(p["flags"]), " - active" if on else ""))
        for k, v in p["flags"].items():
            r = self.ptbl.rowCount()
            self.ptbl.insertRow(r)
            a = QTableWidgetItem(k)
            b = QTableWidgetItem(str(v))
            a.setFlags(a.flags() & ~Qt.ItemIsEditable)
            b.setFlags(b.flags() & ~Qt.ItemIsEditable)
            self.ptbl.setItem(r, 0, a)
            self.ptbl.setItem(r, 1, b)
        if self.p_search.text():
            self._filter_preset(self.p_search.text())

    def _filter_preset(self, text):
        t = text.lower()
        for r in range(self.ptbl.rowCount()):
            self.ptbl.setRowHidden(r, t not in self.ptbl.item(r, 0).text().lower())

    def _set_preset(self, pid, on):
        p = get_preset(pid)
        if on and p:
            self.s["preset"] = pid
            for other, t in self.preset_toggles.items():
                if other != pid and t.isChecked():
                    t.blockSignals(True)
                    t.setChecked(False)
                    t.blockSignals(False)
            self.s["flags"] = dict(p["flags"])
            if hasattr(self, "tbl"):
                self._load_table()
        elif self.s.get("preset") == pid:
            self.s["preset"] = ""
        save_settings(self.s)
        self._fill_preset_table()
        self._auto_apply()

    def _page_graphics(self):
        w, lay = self._scroll_page(page_header(
            "Appearance",
            "Graphics presets that are turned into FastFlags on launch (subject to Roblox's flag allow-list). Custom flags on the FastFlags tab override these.",
            eyebrow="04 / APPEARANCE"))
        self.c_tex = QComboBox()
        self.c_tex.addItems(["Default", "Level 3 (Highest)", "Level 2", "Level 1", "Level 0 (Lowest)"])
        tq = self.s["texture_quality"]
        self.c_tex.setCurrentIndex(0 if tq == "default" else 4 - int(tq))
        c1 = card("Texture quality", "Override the in-game texture quality level, from 3 down to 0.", self.c_tex, number=1)
        self.sp_fps = QSpinBox()
        self.sp_fps.setRange(0, 1000)
        self.sp_fps.setSpecialValueText("Default")
        self.sp_fps.setValue(int(self.s["fps_limit"]))
        c2 = card("FPS limit", "Target frame rate (0 keeps Roblox's default).", self.sp_fps, number=2)
        self.c_rend = QComboBox()
        self.c_rend.addItems(["Default", "Direct3D 11", "Vulkan"])
        self.c_rend.setCurrentIndex({"default": 0, "d3d11": 1, "vulkan": 2}.get(self.s["renderer"], 0))
        c3 = card("Rendering mode", "Preferred graphics API.", self.c_rend, number=3)
        self.c_msaa = QComboBox()
        self.c_msaa.addItems(["Default", "1x", "2x", "4x"])
        self.c_msaa.setCurrentIndex({"default": 0, "1": 1, "2": 2, "4": 3}.get(str(self.s["msaa"]), 0))
        c4 = card("Anti-aliasing (MSAA)", "Force a multisample count.", self.c_msaa, number=4)
        self.t_dpi = Toggle()
        self.t_dpi.setChecked(self.s["disable_dpi_scale"])
        c5 = card("Disable DPI scaling", "Stops Windows display scaling from resizing the Roblox window.", self.t_dpi, number=5)
        cards = [c1, c2, c3, c4, c5]
        lay.addWidget(self._card_grid(cards))
        lay.addStretch(1)
        self._stagger(w, cards)
        return w

    def _page_integrations(self):
        w, lay = self._scroll_page(page_header(
            "Integrations",
            "Activity tracking reads the Roblox log to know which game you are in. It powers Discord Rich Presence and Game History.",
            eyebrow="05 / INTEGRATIONS"))
        self.t_act = Toggle()
        self.t_act.setChecked(self.s["enable_activity"])
        c1 = card("Enable activity tracking", "Starts a small background process while Roblox is running.", self.t_act, number=1)
        self.t_rpc = Toggle()
        self.t_rpc.setChecked(self.s["discord_rpc"])
        c2 = card("Discord Rich Presence", "Needs  pip install pypresence  and a Discord Application ID.", self.t_rpc, number=2)
        self.e_cid = QLineEdit(self.s["discord_client_id"])
        self.e_cid.setPlaceholderText("Discord Application ID")
        self.e_cid.setFixedWidth(220)
        c3 = card("Application ID", "Create an app at discord.com/developers so the status shows your own name.", self.e_cid, number=3)
        self.t_btn = Toggle()
        self.t_btn.setChecked(not self.s["hide_rpc_buttons"])
        c4 = card("Show join / game page buttons", "Adds buttons to your presence (off by default).", self.t_btn, number=4)
        lay.addWidget(self._card_grid([c1, c2, c3, c4]))
        cap = QLabel("Custom integrations (programs started together with Roblox)")
        cap.setObjectName("h2")
        cap.setWordWrap(True)
        lay.addWidget(cap)
        self.itbl = QTableWidget(0, 3)
        self.itbl.setHorizontalHeaderLabels(["Name", "Program", "Close with Roblox"])
        self.itbl.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.itbl.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.itbl.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.itbl.verticalHeader().setVisible(False)
        self.itbl.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.itbl.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.itbl.setMinimumHeight(160)
        lay.addWidget(self.itbl)
        row = QHBoxLayout()
        b_add = QPushButton("Add program...")
        b_add.clicked.connect(self.integration_add)
        b_del = QPushButton("Remove selected")
        b_del.setObjectName("danger")
        b_del.clicked.connect(self.integration_remove)
        row.addWidget(b_add)
        row.addWidget(b_del)
        row.addStretch(1)
        lay.addLayout(row)
        self.integrations = [dict(i) for i in self.s["integrations"] if isinstance(i, dict)]
        self._load_integrations()
        lay.addStretch(1)
        self._stagger(w, [c1, c2, c3, c4])
        return w

    def _page_behaviour(self):
        w, lay = self._scroll_page(page_header(
            "Behaviour",
            "How Zstrap starts Roblox.",
            eyebrow="06 / BEHAVIOUR"))
        self.t_flags = Toggle()
        self.t_flags.setChecked(self.s["apply_flags"])
        c1 = card("Manage FastFlags", "Flags are injected straight into the running client's offsets by the live injector - no ClientAppSettings.json, no extra apply step.", self.t_flags, number=1)
        self.t_live = Toggle()
        self.t_live.setChecked(self.s.get("live_inject", True))
        c2 = card("Live inject FastFlags into Roblox offsets",
                  "Writes your flags straight into the running client's flag table. Only runs on the exact build the offsets were dumped from, and only into pages that are already writable - a mismatch stays JSON-only instead of crashing the client.",
                  self.t_live, number=2)
        self.t_ov = Toggle()
        self.t_ov.setChecked(True)
        self.t_ov.toggled.connect(self._ov_toggle)
        c3 = card("Show overlay over Roblox",
                  "A small bar appears on top of the game while Roblox is detected, with Inject and Uninject buttons and the gear menu.",
                  self.t_ov, number=3)
        self.t_spoof = Toggle()
        self.t_spoof.setChecked(self.s.get("overlay_spoof", False))
        self.t_spoof.toggled.connect(self._ov_set_spoof)
        c4 = card("Overlay spoof mode",
                  "Hides the overlay from screen shares, recordings and screenshots (WDA_EXCLUDEFROMCAPTURE). You still see it on your own screen. Also in the gear menu.",
                  self.t_spoof, number=4)
        self.t_close = Toggle()
        self.t_close.setChecked(self.s["close_on_launch"])
        c5 = card("Close menu after launching", "", self.t_close, number=5)
        self.t_def = Toggle()
        self.t_def.setChecked(self.s["default_launcher"])
        c6 = card("Use Zstrap as the Roblox launcher", "Links from roblox.com open through Zstrap (this user only, no admin needed). Turn off to restore the previous handler.", self.t_def, number=6)
        cards = [c1, c2, c3, c4, c5, c6]
        lay.addWidget(self._card_grid(cards))
        lay.addStretch(1)
        self._stagger(w, cards)
        return w

    def _page_install(self):
        w, lay = self._scroll_page(page_header(
            "Installation",
            "Zstrap downloads and manages its own copy of Roblox, separate from the official install.",
            eyebrow="07 / INSTALLATION"))
        self.r_latest = QRadioButton("Always use the latest public version")
        self.r_zstrap = QRadioButton("Zstrap Modified - latest public version, kept updated and modified")
        self.r_custom = QRadioButton("Use a specific version")
        g = QButtonGroup(self)
        for r in (self.r_latest, self.r_zstrap, self.r_custom):
            r.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
            r.setMinimumWidth(0)
            g.addButton(r)
        mode = self.s.get("version_mode", "latest")
        (self.r_zstrap if mode == "zstrap" else self.r_custom if mode == "custom" else self.r_latest).setChecked(True)
        self.zs_lbl = QLabel(self.zs_build or "Press Refresh to check the latest Roblox release.")
        self.zs_lbl.setObjectName("sub")
        self.zs_lbl.setWordWrap(True)
        self.zs_lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        b_ref = QPushButton("Refresh")
        b_ref.setFixedWidth(90)
        b_ref.clicked.connect(self.refresh_build)
        zrow = QWidget()
        zl = QHBoxLayout(zrow)
        zl.setContentsMargins(0, 0, 0, 0)
        zl.addWidget(self.zs_lbl, 1)
        zl.addWidget(b_ref)
        c_build = card("Roblox build",
                       "When Roblox ships a new version it is downloaded and modified automatically before launch. FastFlag offsets are dumped from the running client, so live injection follows the update.",
                       zrow, number=1)
        src = QWidget()
        sl = QVBoxLayout(src)
        sl.setContentsMargins(0, 0, 0, 0)
        sl.setSpacing(8)
        sl.addWidget(self.r_latest)
        sl.addWidget(self.r_zstrap)
        row = QHBoxLayout()
        row.addWidget(self.r_custom)
        self.e_ver = QLineEdit(self.s["custom_version"])
        self.e_ver.setPlaceholderText("version-xxxxxxxxxxxxxxxx")
        row.addWidget(self.e_ver, 1)
        sl.addLayout(row)
        c_src = card("Update source", "Pick which Roblox build Zstrap installs and runs.", src, number=2)
        self.e_chan = QLineEdit(self.s["channel"])
        self.e_chan.setFixedWidth(180)
        c_chan = card("Deployment channel", "Leave on production unless you know you need another one. Unknown channels fall back to production.", self.e_chan, number=3)
        lay.addWidget(c_build)
        lay.addWidget(c_src)
        lay.addWidget(c_chan)
        self.bar = QProgressBar()
        self.bar.setValue(0)
        self.inst_lbl = QLabel("")
        self.inst_lbl.setObjectName("sub")
        b_inst = QPushButton("Download / Update now")
        b_inst.setObjectName("primary")
        b_inst.clicked.connect(self.install_now)
        install_box = QWidget()
        il = QVBoxLayout(install_box)
        il.setContentsMargins(0, 0, 0, 0)
        il.setSpacing(8)
        il.addWidget(self.inst_lbl)
        il.addWidget(self.bar)
        il.addWidget(b_inst)
        c_inst = card("Install location", APP_DIR + "\\Versions", install_box, number=4, accent=True)
        lay.addWidget(c_inst)
        self.vlist = QListWidget()
        self.vlist.setMinimumHeight(140)
        lay.addWidget(self.vlist)
        b_rm = QPushButton("Delete selected version")
        b_rm.setObjectName("danger")
        b_rm.clicked.connect(self.remove_version)
        lay.addWidget(b_rm)
        self._refresh_versions()
        lay.addStretch(1)
        self._stagger(w, [c_build, c_src, c_chan, c_inst])
        return w

    def _page_history(self):
        w, lay = self._scroll_page(page_header(
            "Game History",
            "Games you joined while activity tracking was on.",
            eyebrow="08 / HISTORY"))
        self.htbl = QTableWidget(0, 4)
        self.htbl.setHorizontalHeaderLabels(["Game", "Creator", "Joined", "Time played"])
        self.htbl.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.htbl.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.htbl.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.htbl.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.htbl.verticalHeader().setVisible(False)
        self.htbl.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.htbl.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.htbl.setMinimumHeight(360)
        lay.addWidget(self.htbl, 1)
        row = QHBoxLayout()
        b_ref = QPushButton("Refresh")
        b_ref.clicked.connect(self._load_history)
        b_clr = QPushButton("Clear history")
        b_clr.setObjectName("danger")
        b_clr.clicked.connect(self.history_clear)
        row.addWidget(b_ref)
        row.addWidget(b_clr)
        row.addStretch(1)
        lay.addLayout(row)
        return w

    def _page_dumper(self):
        w, lay = self._scroll_page(page_header(
            "Dumper",
            "Reads the FastFlag table from the running Roblox client and saves offsets for that exact build. Also runs on its own when the client updates.",
            eyebrow="09 / DUMPER"))

        self.d_client = QLabel("No Roblox process detected")
        self.d_client.setStyleSheet("font-size:15px;font-weight:700;color:#e9e8e3;")
        self.d_client.setWordWrap(True)
        self.d_build = QLabel("")
        self.d_build.setObjectName("sub")
        self.d_build.setWordWrap(True)
        self.d_build.setTextInteractionFlags(Qt.TextSelectableByMouse)
        b_det = QPushButton("Detect")
        b_det.clicked.connect(self._refresh_dump_info)
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        col = QVBoxLayout()
        col.setSpacing(3)
        col.addWidget(self.d_client)
        col.addWidget(self.d_build)
        row.addLayout(col, 1)
        row.addWidget(b_det)
        box = QWidget()
        box.setLayout(row)
        c_client = card("Running client", "RobloxPlayerBeta.exe", box, number=1)

        self.d_off = QLabel("")
        self.d_off.setStyleSheet("font-size:15px;font-weight:700;color:#e9e8e3;")
        self.d_off.setWordWrap(True)
        self.d_off_sub = QLabel("")
        self.d_off_sub.setObjectName("sub")
        self.d_off_sub.setWordWrap(True)
        col2 = QVBoxLayout()
        col2.setSpacing(3)
        col2.addWidget(self.d_off)
        col2.addWidget(self.d_off_sub)
        box2 = QWidget()
        box2.setLayout(col2)
        c_off = card("Offsets on disk", "Live injection uses these. A dump replaces them for the current build.", box2, number=2)
        lay.addWidget(self._card_grid([c_client, c_off]))

        self.d_btn = QPushButton("  Dump Offsets")
        self.d_btn.setObjectName("primary")
        self.d_btn.setMinimumHeight(40)
        self.d_btn.setCursor(Qt.PointingHandCursor)
        self.d_btn.clicked.connect(self.dump_now)
        self.d_bar = QProgressBar()
        self.d_bar.setRange(0, 100)
        self.d_bar.setValue(0)
        self.d_bar.setFixedHeight(8)
        self.d_bar.setTextVisible(False)
        self.d_bar.setVisible(False)
        self.d_status = QLabel("Dumps TaskSchedulerTargetFps, MaxClients and every other flag value straight from memory. Takes a few seconds.")
        self.d_status.setObjectName("sub")
        self.d_status.setWordWrap(True)
        act = QVBoxLayout()
        act.setContentsMargins(0, 0, 0, 0)
        act.setSpacing(8)
        act.addWidget(self.d_btn)
        act.addWidget(self.d_bar)
        act.addWidget(self.d_status)
        box3 = QWidget()
        box3.setLayout(act)
        c_dump = card("Dump", "Start Roblox, wait until it is on the main menu, then dump.", box3, number=3, accent=True)
        lay.addWidget(c_dump)

        c_save = card("Where it is saved", "Documents\\Zstraps\\offsets.hpp. Zstrap reads that same file back on load, and when Roblox updates the injector dumps the running build automatically and rewrites it to match.", number=4)
        lay.addWidget(c_save)
        lay.addStretch(1)
        self._refresh_dump_info()
        self._stagger(w, [c_client, c_off, c_dump, c_save])
        return w

    def _refresh_dump_info(self):
        pid = find_roblox_pid()
        if pid:
            self.d_client.setText("Roblox is running  (PID %d)" % pid)
            try:
                rb = running_build_string(pid)
            except Exception:
                rb = "unknown"
            self.d_build.setText("Installed build: %s" % (rb or "unknown"))
        else:
            self.d_client.setText("No Roblox process detected")
            self.d_build.setText("Start Roblox to dump its flag table.")
        try:
            st = get_offsets(allow_network=False)
        except Exception:
            st = None
        if st is not None and st.valid():
            self.d_off.setText("%s  -  %d flags" % (st.build or "unknown build", len(st.flags)))
            src = st.source or "local"
            self.d_off_sub.setText("Source: %s. Structs: ToFlag %s, ToValue %s." % (
                src, "0x%x" % int(st.structs.get("ToFlag") or 0), "0x%x" % int(st.structs.get("ToValue") or 0)))
        else:
            self.d_off.setText("No offsets available")
            self.d_off_sub.setText("Dump while Roblox is running, or drop offsets.hpp in Documents\\Zstraps.")

    def dump_now(self):
        if self._dumping:
            return
        pid = find_roblox_pid()
        if not pid:
            QMessageBox.warning(self, APP_NAME, "Roblox is not running. Start Roblox, wait for the main menu, then dump.")
            return
        self._dumping = True
        self.d_btn.setEnabled(False)
        self.d_bar.setVisible(True)
        self.d_bar.setValue(5)
        self.d_status.setText("Scanning client memory...")
        self._dump_t0 = time.time()

        def job():
            out = {"ok": False, "msg": "", "build": "", "count": 0, "secs": 0.0}
            try:
                old = get_offsets(allow_network=False)
                st = dump_offsets(pid, old_store=old,
                                  progress=lambda pct, msg: self.dumper_progress.emit(int(pct), str(msg)))
                if st is None:
                    out["msg"] = "Flag table not found. Make sure Roblox finished loading and try again."
                else:
                    out.update(ok=True, build=st.build or "unknown", count=len(st.flags),
                               secs=round(time.time() - self._dump_t0, 1))
            except Exception as e:
                out["msg"] = str(e)
            self.dumper_done.emit(out)

        threading.Thread(target=job, daemon=True, name="ZstrapDump").start()

    def _on_dump_progress(self, pct, msg):
        self.d_bar.setValue(max(0, min(100, pct)))
        self.d_status.setText(msg)
        self.status.setText(msg)

    def _on_dump_done(self, out):
        self._dumping = False
        self.d_btn.setEnabled(True)
        if out.get("ok"):
            self.d_bar.setValue(100)
            self.d_status.setText("Dumped %d flags for %s in %ss. Live injection is ready for this build." % (
                out.get("count", 0), out.get("build", ""), out.get("secs", 0)))
            self.status.setText("Offsets updated: %d flags." % out.get("count", 0))
            self._on_build(out.get("build", ""))
        else:
            self.d_bar.setVisible(False)
            self.d_status.setText(out.get("msg") or "Dump failed.")
            self.status.setText("Dump failed.")
        self._refresh_dump_info()

    def _open_discord(self):
        if os.name == "nt":
            try:
                os.startfile(self.DISCORD_URL)
                return
            except OSError:
                pass
        import webbrowser
        webbrowser.open(self.DISCORD_URL)

    def _page_about(self):
        w, lay = self._scroll_page(page_header(
            "About",
            "%s %s" % (APP_NAME, APP_VER),
            eyebrow="10 / ABOUT"))
        hold = QWidget()
        hl = QVBoxLayout(hold)
        hl.setContentsMargins(0, 40, 0, 0)
        hl.setSpacing(14)
        hl.setAlignment(Qt.AlignHCenter)
        ic = QLabel()
        pm = nav_icon("discord").pixmap(72, 72)
        ic.setPixmap(pm)
        ic.setAlignment(Qt.AlignCenter)
        hl.addWidget(ic)
        t = QLabel("Join the Zstrap Discord")
        t.setAlignment(Qt.AlignCenter)
        t.setStyleSheet("font-size:24px;font-weight:700;color:#e9e8e3;")
        hl.addWidget(t)
        d = QLabel("Updates, release notes, help and everything else.")
        d.setAlignment(Qt.AlignCenter)
        d.setObjectName("sub")
        hl.addWidget(d)
        btn = QPushButton("  Join Discord")
        btn.setObjectName("primary")
        btn.setIcon(nav_icon("discord"))
        btn.setIconSize(QSize(18, 18))
        btn.setMinimumHeight(42)
        btn.setMinimumWidth(220)
        btn.setCursor(Qt.PointingHandCursor)
        btn.clicked.connect(self._open_discord)
        hl.addSpacing(8)
        hl.addWidget(btn, 0, Qt.AlignHCenter)
        link = QLabel(self.DISCORD_URL.strip())
        link.setAlignment(Qt.AlignCenter)
        link.setStyleSheet("color:#8f8f9a;font-size:12px;")
        link.setTextInteractionFlags(Qt.TextSelectableByMouse)
        hl.addWidget(link)
        lay.addWidget(hold)
        lay.addStretch(1)
        return w


    def _refresh_mods(self):
        n = sum(len(f) for _r, _d, f in os.walk(MODS_DIR))
        self.mods_info.setText("%d file(s) in the Modifications folder." % n)

    def open_mods(self):
        os.makedirs(MODS_DIR, exist_ok=True)
        open_path(MODS_DIR)

    def font_choose(self):
        p, _ = QFileDialog.getOpenFileName(self, "Choose font", "", "Fonts (*.ttf *.otf)")
        if not p:
            return
        try:
            os.makedirs(os.path.dirname(CUSTOM_FONT), exist_ok=True)
            _clear_ro(CUSTOM_FONT)
            shutil.copyfile(p, CUSTOM_FONT)
            self.status.setText("Custom font set - applies on next launch.")
            self._refresh_mods()
        except OSError as e:
            QMessageBox.warning(self, APP_NAME, "Could not copy the font: %s" % e)

    def font_remove(self):
        try:
            if os.path.isfile(CUSTOM_FONT):
                _clear_ro(CUSTOM_FONT)
                os.remove(CUSTOM_FONT)
            self.status.setText("Custom font removed - the original is restored on next launch.")
            self._refresh_mods()
        except OSError as e:
            QMessageBox.warning(self, APP_NAME, str(e))

    def _load_table(self):
        self.tbl.blockSignals(True)
        self.tbl.setRowCount(0)
        for k, v in sorted(self.s["flags"].items()):
            self._add_row(k, str(v))
        self.tbl.blockSignals(False)

    def _auto_apply(self):
        if hasattr(self, "tbl"):
            self.s["flags"] = self._table_flags()
        save_settings(self.s)
        if hasattr(self, "t_flags") and not self.t_flags.isChecked():
            return
        flags = build_flags(self.s)
        pid = find_roblox_pid()
        if pid and flags:
            start_live_injector(pid, flags, repeat=self.s.get("overlay_repeat_inject", True))
            self._ov_no_auto = 0
            self._ov_injected_pid = pid
            self.status.setText("Flags saved - injecting %d flag(s) into Roblox..." % len(flags))
            self._ov_visible = True
        elif flags:
            self.status.setText("Flags saved - will inject when Roblox launches.")

    def _add_row(self, k, v):
        r = self.tbl.rowCount()
        self.tbl.insertRow(r)
        a = QTableWidgetItem(k)
        a.setFlags(a.flags() & ~Qt.ItemIsEditable)
        self.tbl.setItem(r, 0, a)
        self.tbl.setItem(r, 1, QTableWidgetItem(v))

    def _filter_flags(self, text):
        t = text.lower()
        for r in range(self.tbl.rowCount()):
            self.tbl.setRowHidden(r, t not in self.tbl.item(r, 0).text().lower())

    def flag_add(self):
        k, v = self.f_name.text().strip(), self.f_val.text().strip()
        if not k or not v:
            return
        if not re.fullmatch(r"[A-Za-z0-9_.]+", k):
            QMessageBox.warning(self, APP_NAME, "Flag names may only contain letters, digits, _ and .")
            return
        for r in range(self.tbl.rowCount()):
            if self.tbl.item(r, 0).text() == k:
                self.tbl.item(r, 1).setText(v)
                break
        else:
            self._add_row(k, v)
        self.f_name.clear()
        self.f_val.clear()
        self._auto_apply()

    def flag_delete(self):
        for r in sorted({i.row() for i in self.tbl.selectedIndexes()}, reverse=True):
            self.tbl.removeRow(r)
        self._auto_apply()

    def _table_flags(self):
        return {self.tbl.item(r, 0).text(): self.tbl.item(r, 1).text().strip()
                for r in range(self.tbl.rowCount()) if self.tbl.item(r, 1).text().strip()}

    def flags_import(self):
        p, _ = QFileDialog.getOpenFileName(self, "Import FastFlags", "", "JSON (*.json)")
        if not p:
            return
        try:
            with open(p, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            assert isinstance(data, dict)
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, "Not a valid flag JSON: %s" % e)
            return
        cur = self._table_flags()
        cur.update({str(k): str(v) for k, v in data.items()})
        self.s["flags"] = cur
        self._load_table()
        self._auto_apply()

    def flags_export(self):
        p, _ = QFileDialog.getSaveFileName(self, "Export FastFlags", "ClientAppSettings.json", "JSON (*.json)")
        if p:
            with open(p, "w", encoding="utf-8") as fh:
                json.dump({k: infer_value(v) for k, v in self._table_flags().items()}, fh, indent=2)


    def _load_integrations(self):
        self.itbl.setRowCount(0)
        for it in self.integrations:
            r = self.itbl.rowCount()
            self.itbl.insertRow(r)
            self.itbl.setItem(r, 0, QTableWidgetItem(it.get("name", "")))
            self.itbl.setItem(r, 1, QTableWidgetItem(it.get("location", "")))
            self.itbl.setItem(r, 2, QTableWidgetItem("Yes" if it.get("autoclose") else "No"))

    def integration_add(self):
        p, _ = QFileDialog.getOpenFileName(self, "Choose program", "", "Programs (*.exe *.bat *.cmd *.lnk);;All files (*)")
        if not p:
            return
        close = QMessageBox.question(self, APP_NAME, "Close this program when Roblox closes?") == QMessageBox.Yes
        self.integrations.append({"name": os.path.splitext(os.path.basename(p))[0], "location": p, "args": "", "autoclose": close})
        self._load_integrations()

    def integration_remove(self):
        for r in sorted({i.row() for i in self.itbl.selectedIndexes()}, reverse=True):
            del self.integrations[r]
        self._load_integrations()


    def _load_history(self):
        h = load_history()
        self.htbl.setRowCount(0)
        for e in h:
            r = self.htbl.rowCount()
            self.htbl.insertRow(r)
            joined = datetime.datetime.fromtimestamp(e.get("joined", 0)).strftime("%Y-%m-%d %H:%M") if e.get("joined") else ""
            mins = max(0, (e.get("left", 0) - e.get("joined", 0)) // 60)
            kind = "" if e.get("server_type", "public") == "public" else "  (%s)" % e["server_type"]
            for c, v in enumerate((e.get("name", "") + kind, e.get("creator", ""), joined, "%d min" % mins)):
                self.htbl.setItem(r, c, QTableWidgetItem(v))

    def history_clear(self):
        if QMessageBox.question(self, APP_NAME, "Clear the game history?") == QMessageBox.Yes:
            try:
                _write_json(HISTORY_FILE, [])
            except OSError:
                pass
            self._load_history()

    def _collect(self, quiet=False):
        self._ensure_all_pages()
        s = self.s
        s["flags"] = self._table_flags()
        idx = self.c_tex.currentIndex()
        s["texture_quality"] = "default" if idx == 0 else str(4 - idx)
        s["fps_limit"] = self.sp_fps.value()
        s["renderer"] = ["default", "d3d11", "vulkan"][self.c_rend.currentIndex()]
        s["msaa"] = ["default", "1", "2", "4"][self.c_msaa.currentIndex()]
        s["disable_dpi_scale"] = self.t_dpi.isChecked()
        s["emoji"] = self.emoji_keys[self.c_emoji.currentIndex()]
        s["apply_flags"] = self.t_flags.isChecked()
        s["apply_mods"] = self.t_mods.isChecked()
        s["close_on_launch"] = self.t_close.isChecked()
        s["enable_activity"] = self.t_act.isChecked()
        s["discord_rpc"] = self.t_rpc.isChecked()
        s["discord_client_id"] = re.sub(r"\D", "", self.e_cid.text())
        s["hide_rpc_buttons"] = not self.t_btn.isChecked()
        s["integrations"] = self.integrations
        if self.r_zstrap.isChecked():
            s["version_mode"] = "zstrap"
        elif self.r_custom.isChecked():
            s["version_mode"] = "custom"
        else:
            s["version_mode"] = "latest"
        s["custom_version"] = self.e_ver.text().strip()
        s["live_inject"] = self.t_live.isChecked()
        s["overlay_spoof"] = self.t_spoof.isChecked()
        chan = self.e_chan.text().strip().lower() or DEFAULT_CHANNEL
        if not CHANNEL_RE.match(chan):
            if not quiet:
                QMessageBox.warning(self, APP_NAME, "Channel may only contain letters, digits, - and _.")
            return False
        s["channel"] = chan
        if s["version_mode"] == "custom" and not VER_RE.match(s["custom_version"]):
            if not quiet:
                QMessageBox.warning(self, APP_NAME, "Version must look like version-0123456789abcdef.")
            return False
        want_def = self.t_def.isChecked()
        if want_def != bool(s["default_launcher"]):
            try:
                set_default_launcher(s, want_def)
                s["default_launcher"] = want_def
            except Exception as e:
                if not quiet:
                    QMessageBox.warning(self, APP_NAME, "Could not change the launcher: %s" % e)
                self.t_def.setChecked(bool(s["default_launcher"]))
        return True

    def refresh_build(self):
        if not hasattr(self, "zs_lbl"):
            return
        self.zs_lbl.setText("Checking the latest Roblox release...")

        def run():
            try:
                v = get_client_version(self.s.get("channel") or DEFAULT_CHANNEL)[0]
                txt = "%s  -  %s" % (v, "installed, up to date" if is_installed(v) else "update available, installs on launch")
            except Exception as e:
                txt = "lookup failed: %s" % e
            self.build_ready.emit(txt)

        threading.Thread(target=run, daemon=True, name="ZstrapBuild").start()

    def _on_build(self, v):
        self.zs_build = v
        if hasattr(self, "zs_lbl"):
            self.zs_lbl.setText(v)

    def save(self):
        if self._collect():
            save_settings(self.s)
            self.status.setText("Saved.")

    def _refresh_versions(self):
        if not hasattr(self, "vlist"):
            return
        self.vlist.clear()
        for v in installed_versions():
            self.vlist.addItem(v + ("   (current)" if v == self.s.get("installed") else ""))


    def _on_progress(self, p, t):
        if hasattr(self, "bar"):
            self.bar.setValue(p)
            self.inst_lbl.setText(t)
        self.status.setText(t)

    def _on_finished(self, ok, msg):
        self.busy = False
        self._refresh_versions()
        self.status.setText(msg if msg else ("Done." if ok else "Failed."))
        if ok and getattr(self, "_pending_hide", False):
            self._pending_hide = False
            self._launched_hidden = True
            self._ov_visible = True
            self.hide()
            self._overlay_tick()
        if not ok:
            QMessageBox.warning(self, APP_NAME, msg)

    def _worker(self, fn):
        if self.busy:
            return False
        self.busy = True

        def run():
            try:
                msg = fn()
                self.br.finished.emit(True, msg or "")
            except Exception as e:
                log(traceback.format_exc())
                self.br.finished.emit(False, str(e))
        threading.Thread(target=run, daemon=True).start()
        return True

    def install_now(self):
        if not self._collect():
            return
        save_settings(self.s)

        def job():
            mutex = NamedMutex("Bootstrapper")
            mutex.acquire()
            try:
                err = init_connectivity()
                if err:
                    raise err
                ver, _chan = resolve_target(self.s, None)
                install_version(ver, lambda p, t: self.br.progress.emit(p, t))
                self.s["installed"] = ver
                save_settings(self.s)
                return "Installed %s" % ver
            finally:
                mutex.release()
        self._worker(job)

    def remove_version(self):
        it = self.vlist.currentItem()
        if not it:
            return
        v = it.text().split()[0]
        if version_in_use(v):
            QMessageBox.warning(self, APP_NAME, "%s is currently running." % v)
            return
        if QMessageBox.question(self, APP_NAME, "Delete %s?" % v) == QMessageBox.Yes:
            shutil.rmtree(version_dir(v), ignore_errors=True)
            self._refresh_versions()

    def launch(self):
        if not self._collect():
            return
        save_settings(self.s)
        dlg = LaunchDialog(self.s, None)
        if dlg.exec() == QDialog.Accepted and self.s["close_on_launch"]:
            self._launched_hidden = True
            self._ov_visible = True
            self.hide()
            self._overlay_tick()
