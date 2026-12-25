"""Qt desktop shell for the Linux launcher. Uses the same config and commands as the CLI."""
import json
import os
import shlex
import shutil
import sys
from pathlib import Path

from tux_art import CREAM, SUN, icon_svg, lettering, poster

DIM = "#a5abb0"
WHITE = "#f7f3e8"
OK = "#58d3b4"
DARK = "#1c1300"
STYLE = """
QWidget { color: #f7f3e8; font-size: 14px; }
QWidget#shell, QFrame#bar, QFrame#dock {background:#0a0d12; border:0;}
QStackedWidget, QScrollArea, QWidget#page {background:#12161c; border:0;}
QWidget#play {background:#0a0d12; border:0;}
QFrame#glass {background:rgba(10,13,18,205); border:0; border-radius:8px;}
QFrame#rule {background:#262b32;border:none;}
QLabel {background:transparent; border:none;}
QLabel#heading {font-size:34px;font-weight:800;letter-spacing:-1px;}
QLabel#section {font-size:16px;font-weight:700;}
QLabel#meta {color:#a5abb0;font-size:13px;}
QLabel#setting {font-weight:600;font-size:14px;}
QLabel#stat {font-size:30px;font-weight:800;letter-spacing:-.6px;}
QLabel#state {font-size:22px;font-weight:700;}
QLabel#lead {color:#d9d6cc;font-size:14px;}
QPushButton, QComboBox, QLineEdit, QPlainTextEdit {border:1px solid transparent;border-radius:8px;
  padding:8px 13px;color:#f7f3e8;background:#232931;selection-color:#1c1300;selection-background-color:#ffc21a;}
QLineEdit, QPlainTextEdit {background:#0a0d12;}
QPushButton {font-weight:650;font-size:13px;}
QPushButton:hover, QComboBox:hover {background:#303842;}
QPushButton:pressed {background:#3b4550;}
QPushButton:focus, QComboBox:focus, QLineEdit:focus, QPlainTextEdit:focus {border:1px solid #ffc21a;}
QPushButton:disabled,QComboBox:disabled {background:#1a1f26;color:#737a82;}
QPushButton#primary {background:#ffc21a;color:#1c1300;font-size:14px;font-weight:750;padding:9px 18px;}
QPushButton#launch {background:#ffc21a;color:#1c1300;font-size:18px;font-weight:800;padding:0 22px;}
QPushButton#primary:hover, QPushButton#launch:hover {background:#ffd45c;}
QPushButton#primary:pressed, QPushButton#launch:pressed {background:#e6a900;}
QPushButton#launch:focus, QPushButton#primary:focus {border:2px solid #fff1d6;}
QPushButton#link {background:transparent;color:#ffc21a;padding:6px 2px;}
QPushButton#link:hover {color:#ffdf85;}
QPushButton#stop {background:#4a1f1a;color:#ffc4b8;}
QPushButton#stop:hover {background:#642a22;}
QPushButton#stop:disabled {color:#737a82;background:#1a1f26;}
QPushButton#nav {color:#a5abb0;background:transparent;border-radius:8px;padding:9px 13px;font-size:14px;font-weight:650;}
QPushButton#nav:hover {color:#f7f3e8;background:#1a1f26;}
QPushButton#nav:checked {color:#f7f3e8;background:#232931;}
QPushButton#nav:focus, QPushButton#link:focus {border:1px solid #ffc21a;}
QPushButton#health {color:#d9d6cc;background:transparent;padding:9px 11px;font-weight:600;}
QPushButton#health:hover {background:#1a1f26;}
QComboBox {padding:7px 30px 7px 13px;font-size:13px;font-weight:600;min-height:18px;}
QComboBox::drop-down {width:0px; border:0;}
QComboBox QAbstractItemView {background:#232931;color:#f7f3e8;selection-background-color:#ffc21a;selection-color:#1c1300;border:0;outline:0;padding:5px;}
QScrollBar:vertical {background:transparent;width:9px;margin:2px;}
QScrollBar::handle:vertical {background:#3b434d;border-radius:2px;min-height:34px;}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0;}
QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical {background:transparent;}
QDialog,QMessageBox {background:#12161c;}
QToolTip {color:#f7f3e8;background:#232931;border:0;padding:6px;}
"""

PAGES = ("play", "graphics", "controls", "benchmarks", "system", "console")
PROFILES = (
    ("balanced", "Balanced", "Series S · Quality", "speed"),
    ("perf", "Performance", "Series S · Balanced", "fast"),
    ("framegen", "Frame gen", "FSR 3 / DLSS", "layers"),
    ("1440p", "1440p", "Series X · Quality", "focus"),
    ("safe", "Diagnostics", "Safe settings", "shield"),
)
UPSCALERS = (("Automatic", "auto"), ("NVIDIA DLSS", "dlss"), ("AMD FSR", "fsr"),
             ("FidelityFX PC", "pc-fsr"), ("Off", "off"))
ENGINES = (("Tux engine", "tux"), ("Classic", "classic"))
AUTO = (("Profile default", "auto"), ("On", "on"), ("Off", "off"))


def create_window(m, api, app):
    if api == "PySide6":
        from PySide6 import QtCore as C, QtGui as G, QtWidgets as W
        from PySide6.QtSvg import QSvgRenderer
    else:
        from PyQt6 import QtCore as C, QtGui as G, QtWidgets as W
        from PyQt6.QtSvg import QSvgRenderer

    Qt = C.Qt
    A = Qt.AlignmentFlag
    pointer = Qt.CursorShape.PointingHandCursor
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    version = (m.SCRIPT_DIR / "launcher-version.txt").read_text().strip()
    icons = {}

    def image(name, color=DIM, size=19):
        key = name, color, size
        if key not in icons:
            pix = G.QPixmap(size * 3, size * 3)
            pix.fill(Qt.GlobalColor.transparent)
            p = G.QPainter(pix)
            QSvgRenderer(C.QByteArray(icon_svg(name, color))).render(p)
            p.end()
            pix.setDevicePixelRatio(3)
            icons[key] = pix
        return icons[key]

    def icon(name, color=DIM, size=19):
        item = W.QLabel()
        item.setPixmap(image(name, color, size))
        item.setFixedSize(size, size)
        return item

    def label(text, kind="", wrap=False):
        item = W.QLabel()
        item.setTextFormat(Qt.TextFormat.PlainText)
        item.setText(text)
        item.setObjectName(kind)
        item.setWordWrap(wrap)
        return item

    def layout(parent=None, vertical=False, padding=0, gap=0):
        obj = (W.QVBoxLayout if vertical else W.QHBoxLayout)(parent)
        obj.setContentsMargins(*((padding,) * 4 if isinstance(padding, int) else padding))
        obj.setSpacing(gap)
        return obj

    def button(title, fn, glyph=None, kind="", color=WHITE):
        b = W.QPushButton(("  " if glyph and not title.startswith(" ") else "") + title)
        b.setObjectName(kind)
        b.setCursor(pointer)
        if glyph:
            b.setIcon(G.QIcon(image(glyph, color, 17)))
            b.setIconSize(C.QSize(17, 17))
        b.clicked.connect(lambda _checked=False: fn())
        return b

    def rule():
        f = W.QFrame()
        f.setObjectName("rule")
        f.setFixedHeight(1)
        return f

    def panel(parent, title, action=None, ruled=False):
        if ruled or parent.count() > 2:
            parent.addWidget(rule())
        line = layout(padding=(0, 6, 0, 10), gap=24)
        side = layout(vertical=True, padding=(0, 13, 0, 0), gap=8)
        head = label(title, "section", True)
        head.setFixedWidth(170)
        side.addWidget(head)
        if action:
            side.addWidget(action, 0, A.AlignLeft)
        side.addStretch()
        line.addLayout(side)
        box = layout(vertical=True)
        line.addLayout(box, 1)
        parent.addLayout(line)
        return box

    def row(parent, glyph, title, hint="", widgets=(), small=False):
        if parent.count():
            parent.addWidget(rule())
        line = layout(padding=(0, 9 if small else 12, 0, 9 if small else 12), gap=13)
        if glyph:
            line.addWidget(icon(glyph, DIM, 19))
        texts = layout(vertical=True, gap=3)
        texts.addWidget(label(title, "setting"))
        if hint:
            texts.addWidget(label(hint, "meta", True))
        line.addLayout(texts, 1)
        for w in widgets:
            line.addWidget(w)
        parent.addLayout(line)

    class Combo(W.QComboBox):
        def paintEvent(self, event):
            super().paintEvent(event)
            p = G.QPainter(self)
            p.drawPixmap(self.width()-25, (self.height()-14)//2, image("down", DIM, 14))
            p.end()

        def wheelEvent(self, event):
            event.ignore()

    class Toggle(W.QAbstractButton):
        def __init__(self):
            super().__init__()
            self.setCheckable(True)
            self.setFixedSize(44, 28)
            self.setCursor(pointer)

        def paintEvent(self, event):
            p = G.QPainter(self)
            p.setRenderHint(G.QPainter.RenderHint.Antialiasing)
            p.setPen(Qt.PenStyle.NoPen)
            if not self.isEnabled():
                p.setOpacity(.38)
            p.setBrush(G.QColor(SUN if self.isChecked() else "#3b434d"))
            p.drawRoundedRect(C.QRectF(2, 3, 40, 22), 7, 7)
            p.setBrush(G.QColor(DARK if self.isChecked() else WHITE))
            p.drawRoundedRect(C.QRectF(23 if self.isChecked() else 5, 6, 16, 16), 4.5, 4.5)
            if self.hasFocus():
                p.setPen(G.QPen(G.QColor(CREAM), 1.5))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(C.QRectF(1, 1.5, 42, 25), 8, 8)
            p.end()

    class Profile(W.QAbstractButton):
        def __init__(self, title, hint, glyph):
            super().__init__()
            self.title, self.hint, self.glyph = title, hint, glyph
            self.setCheckable(True)
            self.setAccessibleName(title)
            self.setToolTip(hint)
            self.setCursor(pointer)
            self.setSizePolicy(W.QSizePolicy.Policy.Expanding, W.QSizePolicy.Policy.Fixed)
            self.setFixedHeight(88)

        def paintEvent(self, event):
            p = G.QPainter(self)
            p.setRenderHint(G.QPainter.RenderHint.Antialiasing)
            on = self.isChecked()
            fill = G.QColor(SUN) if on else G.QColor(48, 56, 66, 240) if self.underMouse() else G.QColor(10, 13, 18, 205)
            p.setPen(G.QPen(G.QColor(CREAM), 2) if self.hasFocus() else Qt.PenStyle.NoPen)
            p.setBrush(fill)
            p.drawRoundedRect(C.QRectF(1, 1, self.width()-2, self.height()-2), 8, 8)
            p.drawPixmap(self.width()-37, 14, image(self.glyph, DARK if on else DIM, 22))
            for text, y, size, weight, tint in ((self.title, 52, 16, 650, DARK if on else WHITE), (self.hint, 73, 12, 400, "#4d3700" if on else DIM)):
                f = self.font()
                f.setPixelSize(size)
                f.setWeight(G.QFont.Weight.DemiBold if weight > 400 else G.QFont.Weight.Normal)
                p.setFont(f)
                p.setPen(G.QColor(tint))
                p.drawText(15, y, G.QFontMetrics(f).elidedText(text, Qt.TextElideMode.ElideRight, self.width()-23))
            p.end()

    class Wordmark(W.QWidget):
        def __init__(self, lines, height):
            super().__init__()
            art, ratio = lettering(lines)
            self.art = QSvgRenderer(C.QByteArray(art))
            self.setFixedSize(round(height*ratio), height)
            self.setAccessibleName("VIctory-Tux")

        def paintEvent(self, event):
            p = G.QPainter(self)
            p.setRenderHint(G.QPainter.RenderHint.Antialiasing)
            self.art.render(p, C.QRectF(self.rect()))
            p.end()

    class Seafront(W.QWidget):
        """The Play page: the poster covers it and keeps Tux whole at any window shape."""
        art = QSvgRenderer(C.QByteArray(poster()))

        def __init__(self):
            super().__init__()
            self.cache = None

        def paintEvent(self, event):
            ratio = self.devicePixelRatioF()
            key = self.width(), self.height(), ratio
            if not self.cache or self.cache[0] != key:
                pix = G.QPixmap(round(self.width()*ratio), round(self.height()*ratio))
                pix.setDevicePixelRatio(ratio)
                pix.fill(G.QColor("#0a0d12"))
                p = G.QPainter(pix)
                p.setRenderHint(G.QPainter.RenderHint.Antialiasing)
                scale = max(self.width()/1200, self.height()/640)
                self.art.render(p, C.QRectF(self.width()-1200*scale, 0, 1200*scale, 640*scale))
                p.end()
                self.cache = key, pix
            p = G.QPainter(self)
            p.drawPixmap(0, 0, self.cache[1])
            p.end()

    class Window(W.QMainWindow):
        def __init__(self):
            super().__init__()
            self.setWindowTitle(f"VIctory-Tux  /  {version}")
            self.setWindowIcon(G.QIcon(image("tux", size=64)))
            self.resize(1200, 776)
            self.setMinimumSize(840, 550)
            self.settings_root = m.default_runtime_dir()
            self.cfg = m.load_config(self.settings_root)
            if self.cfg.sharp_1440p:
                self.cfg.gamescope = True
            self.info = m.detect_system_info()
            self.proc = None
            self.controls = {}
            self.paths = {}
            self.profile_buttons = {}
            self.nav = {}
            self.jobs = []
            self.current = "play"
            self.save_timer = C.QTimer(self)
            self.save_timer.setSingleShot(True)
            self.save_timer.timeout.connect(self.save)
            frame = W.QWidget()
            frame.setObjectName("shell")
            self.setCentralWidget(frame)
            frame.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
            frame.setFocus()  # not the first tab: nothing looks selected until the keyboard is used
            body = layout(frame, True)
            bar = W.QFrame()
            bar.setObjectName("bar")
            bar.setFixedHeight(62)
            body.addWidget(bar)
            self.stack = W.QStackedWidget()
            body.addWidget(self.stack, 1)
            top = layout(bar, padding=(20, 0, 16, 0), gap=4)
            top.addWidget(icon("tux", size=34))
            top.addSpacing(16)
            entries = [
                ("play", "Play", "home"), ("graphics", "Graphics", "tune"), ("controls", "Controls", "controls"),
                ("benchmarks", "Benchmarks", "stats"), ("system", "System", "cpu"), ("console", "Console", "terminal"),
            ]
            self.entries = entries
            for index, (key, title, glyph) in enumerate(entries):
                b = button(title, lambda k=key: self.goto(k), glyph, "nav", DIM)
                b.setCheckable(True)
                b.setFixedHeight(40)
                b.setAccessibleName(title)
                b.setFocusPolicy(Qt.FocusPolicy.TabFocus)
                self.nav[key] = b
                top.addWidget(b)
                G.QShortcut(G.QKeySequence(f"Ctrl+{index+1}"), self, activated=lambda k=key: self.goto(k))
            top.addStretch()
            self.version = label(version.lstrip("v").split("-")[0] + " Nightly " + version.rsplit(".", 1)[-1].zfill(2), "meta")
            top.addWidget(self.version)
            issue = "https://github.com/itzwayago/VIctory-Tux"
            self.issue = issue
            self.github = button("", lambda: self.url(issue), "github", "nav", DIM)
            self.github.setToolTip("GitHub")
            self.github.setAccessibleName("GitHub")
            top.addWidget(self.github)
            # The dock stays under every page, so the game can start from anywhere.
            dock = W.QFrame()
            dock.setObjectName("dock")
            dock.setFixedHeight(84)
            base = layout(dock, padding=(24, 0, 20, 0), gap=12)
            facts = layout(vertical=True, gap=3)
            facts.setAlignment(A.AlignVCenter)
            self.dock_title = label("", "section")
            self.dock_note = label("", "meta")
            for item in (self.dock_title, self.dock_note):
                item.setSizePolicy(W.QSizePolicy.Policy.Ignored, W.QSizePolicy.Policy.Preferred)
                facts.addWidget(item)
            base.addLayout(facts, 1)
            self.health = button("Check setup", lambda: self.goto("system"), "warn", "health", SUN)
            self.health.setAccessibleName("System readiness")
            base.addWidget(self.health)
            self.dry = button("Dry run", lambda: self.play(dry=True), "terminal")
            self.dry.setFixedHeight(52)
            self.jobs.append(self.dry)
            base.addWidget(self.dry)
            self.launch = button("Launch game", self.launch_click, "play", "launch", DARK)
            self.launch.setFixedSize(212, 52)
            base.addWidget(self.launch)
            for key in PAGES:
                scroll = W.QScrollArea()
                scroll.setWidgetResizable(True)
                scroll.setFrameShape(W.QFrame.Shape.NoFrame)
                root = Seafront() if key == "play" else W.QWidget()
                root.setObjectName("play" if key == "play" else "page")
                root.setMinimumWidth(745)
                content = layout(root, True, (40, 34, 40, 26) if key == "play" else (40, 30, 40, 26), 10)
                getattr(self, "page_"+key)(content)
                if key not in ("play", "console"):
                    content.addStretch()
                scroll.setWidget(root)
                self.stack.addWidget(scroll)
            body.addWidget(dock)
            self.sync()
            self.refresh()
            self.goto("play")

        def url(self, link):
            if not G.QDesktopServices.openUrl(C.QUrl(link)):
                self.alert("Could not open "+link)

        def alert(self, message):
            W.QMessageBox.warning(self, "VIctory-Tux", message)

        def rt(self):
            return Path(self.cfg.runtime_dir or m.default_runtime_dir()).expanduser()

        def goto(self, key):
            self.current = key
            self.stack.setCurrentIndex(PAGES.index(key))
            for name, title, glyph in self.entries:
                b = self.nav[name]
                b.setChecked(key == name)
                b.setIcon(G.QIcon(image(glyph, SUN if key == name else DIM, 17)))
            if key == "system":
                self.refresh()

        def heading(self, area, title, subtitle, action=None):
            top = layout(gap=8)
            titles = layout(vertical=True, gap=5)
            titles.addWidget(label(title, "heading"))
            titles.addWidget(label(subtitle, "meta", True))
            top.addLayout(titles, 1)
            if action:
                top.addWidget(action)
            area.addLayout(top)
            area.addSpacing(8)

        def choice(self, field, title, values):
            item = Combo()
            item.setFixedWidth(193)
            item.setAccessibleName(title)
            item.setCursor(pointer)
            for title, key in values:
                item.addItem(title, key)
            item.currentIndexChanged.connect(lambda _: self.change(field, item.currentData()))
            self.controls.setdefault(field, []).append(item)
            return item

        def toggle(self, field, title):
            item = Toggle()
            item.setAccessibleName(title)
            item.toggled.connect(lambda v: self.change(field, v))
            self.controls.setdefault(field, []).append(item)
            return item

        def option(self, box, field, title, hint, glyph=None, choices=None, small=False):
            widget = self.choice(field, title, choices) if choices else self.toggle(field, title)
            row(box, glyph, title, hint, (widget,), small)

        def change(self, field, value):
            if field == "gamescope" and not value:
                self.cfg.sharp_1440p = False
            if field == "sharp_1440p" and value:
                self.cfg.gamescope = True
            setattr(self.cfg, field, value)
            self.sync()
            if field == "engine":
                self.refresh()
            self.save_timer.start(250)

        def sync(self):
            for key, btn in self.profile_buttons.items():
                btn.setChecked(key == self.cfg.profile)
            for key, items in self.controls.items():
                for item in items:
                    item.blockSignals(True)
                    value = getattr(self.cfg, key)
                    if isinstance(item, Combo):
                        item.setCurrentIndex(max(0, item.findData(value)))
                    else:
                        item.setChecked(value)
                    disabled = (key in ("gpu_detile", "frame_gen", "fg_type", "upscaler", "scale_mode") and self.cfg.profile == "safe")
                    disabled |= key in ("fps_cap", "wine_reserved_pages", "previous_shaders", "keep_targets") and self.cfg.profile == "safe"
                    disabled |= key == "split_pacing" and not m.split_available(self.cfg)
                    if key == "split_pacing" and disabled:
                        item.setChecked(False)
                    disabled |= key == "scale_mode" and self.cfg.upscaler in ("off", "auto")
                    disabled |= key == "fg_type" and not (self.cfg.frame_gen == "on" or
                                (self.cfg.frame_gen == "auto" and self.cfg.profile == "framegen"))
                    item.setEnabled(not disabled)
                    item.blockSignals(False)
            self.tux_only.setVisible(self.cfg.engine == "tux")
            self.classic_only.setVisible(self.cfg.engine == "classic")
            self.preview.setText(shlex.join(["play.sh", *m.build_play_args(self.cfg)]))
            self.preview.setCursorPosition(0)
            selection = next((p[1] for p in PROFILES if p[0] == self.cfg.profile), "Balanced")
            self.profile_note.setText("Profile: " + selection)
            self.dock_title.setText(selection)
            chosen = [next(t for t, v in choices if v == getattr(self.cfg, field))
                      for field, choices in (("upscaler", UPSCALERS), ("frame_gen", AUTO))]
            cap = self.cfg.fps_cap
            limit = {"auto": "Profile default", "off": "Uncapped"}.get(cap, cap + " FPS")
            engine = next(t for t, v in ENGINES if v == self.cfg.engine)
            self.dock_note.setText(f"{engine}  ·  Upscaler: {chosen[0]}  ·  Frame generation: {chosen[1]}  ·  Frame rate: {limit}")

        def save(self):
            self.save_timer.stop()
            if not m.save_config(self.cfg, self.settings_root):
                self.console.appendPlainText("Settings could not be saved. Check folder permissions.")
                self.health.setText("Save failed")
                self.health.setToolTip("Check write permissions in the runtime directory.")

        def page_play(self, area):
            area.addWidget(Wordmark([("VICTORY", CREAM), ("TUX", SUN)], 176), 0, A.AlignLeft)
            area.addSpacing(16)
            self.state = label("", "state")
            self.state_note = label("", "lead", True)
            self.state_note.setFixedWidth(400)
            area.addWidget(self.state)
            area.addWidget(self.state_note)
            self.play_status = label("", "lead", True)
            self.play_status.setFixedWidth(400)
            self.play_status.hide()
            area.addWidget(self.play_status)
            area.addStretch()
            area.addSpacing(16)
            bar = layout(gap=8)
            for key, name, hint, glyph in PROFILES:
                b = Profile(name, hint, glyph)
                b.clicked.connect(lambda _, k=key: self.change("profile", k))
                bar.addWidget(b, 1)
                self.profile_buttons[key] = b
            area.addLayout(bar)
            quick = W.QFrame()
            quick.setObjectName("glass")
            line = layout(quick, padding=(16, 9, 14, 9), gap=10)
            for field, title, choices in (("upscaler", "Upscaler", UPSCALERS), ("frame_gen", "Frame generation", AUTO)):
                line.addWidget(label(title, "setting"))
                item = self.choice(field, title, choices)
                item.setFixedWidth(140)
                line.addWidget(item)
                line.addStretch()
            line.addWidget(label("Record frame times", "setting"))
            line.addWidget(self.toggle("bench", "Capture frame times"))
            area.addWidget(quick)

        def page_graphics(self, area):
            self.profile_note = label("", "meta")
            self.heading(area, "Graphics", "Choose how the game renders and presents each frame.", self.profile_note)
            box = panel(area, "Rendering")
            self.option(box, "engine", "Engine", "Tux runs ray tracing on NVIDIA and AMD. Classic is the runtime of Nightly 04.", "box", ENGINES)
            self.option(box, "upscaler", "Upscaler", "Automatic follows the active hardware profile.", "display", UPSCALERS)
            self.option(box, "scale_mode", "Upscaling quality", "Select an upscaler to override the profile.", "focus", [
                ("Profile default","auto"), ("Quality","quality"), ("Balanced","balanced"),
                ("Performance","performance"), ("Ultra performance","ultraperformance")])
            self.option(box, "frame_gen", "Frame generation", "Generate additional frames between rendered frames.", "layers", AUTO)
            self.option(box, "fg_type", "Frame generator", "Requires matching SDK libraries.", "box", [
                ("Automatic", "auto"), ("FSR 3", "fsr"), ("DLSS-G", "dlss")])
            self.option(box, "fps_cap", "Frame rate target", "Set the same limit for the game and frame clock.", "speed",
                        [("Profile default", "auto"), ("Uncapped", "off")] +
                        [(f"{rate} FPS", str(rate)) for rate in (30, 40, 45, 50, 60, 72, 90, 120)])
            self.tux_only = W.QWidget()
            box = panel(layout(self.tux_only, True), "Tux engine", ruled=True)
            self.option(box, "ray_tracing", "Ray tracing", "Turn off if the game stops at start. Some interiors may look wrong.", "spark")
            self.option(box, "simple_loops", "Simpler shader loops", "Try this if the driver hangs or crashes. Builds shaders again.", "cpu")
            area.addWidget(self.tux_only)
            self.classic_only = W.QWidget()
            page, area = area, layout(self.classic_only, True)
            page.addWidget(self.classic_only)
            box = panel(area, "Lighting & textures", ruled=True)
            self.option(box, "rt_shadows", "Ray tracing", "Enable the hardware ray tracing path.", "spark")
            self.option(box, "lighting", "Ambient lighting", "Control the ambient fill in shadowed areas.", "layers", AUTO)
            self.option(box, "gpu_detile", "GPU detiling", "Experimental texture conversion. Turn off if surfaces look wrong.", "cpu")
            self.more = button("Advanced options    +", self.expand_options, kind="link")
            area.addWidget(self.more, 0, A.AlignLeft)
            self.advanced = W.QWidget()
            self.advanced.setVisible(False)
            area.addWidget(self.advanced)
            box = panel(layout(self.advanced, True), "Experiments and fixes")
            self.option(box, "split_pacing", "Split frame pacing", "Choose a cap and turn off frame generation.")
            self.option(box, "wine_reserved_pages", "Reserve pages on Wine", "Experimental. Commit memory as views are mapped. Test separately.")
            self.option(box, "previous_shaders", "Previous shader translation", "For comparisons. Builds shaders as Nightly 03 did, in a separate cache.")
            self.option(box, "keep_targets", "Keep render targets in VRAM", "Experimental. Asks the driver to move textures out first when memory runs short.")
            self.option(box, "skip_probes", "Skip distant probes", "Only applies with ambient lighting on and ray tracing off.")
            self.option(box, "sampled_evict", "Sampled eviction", "Experimental. Can cause flickering foliage.")
            self.option(box, "face_fix", "Face texture fix", "Keep an additional compute pass enabled.")

        def expand_options(self):
            visible = self.advanced.isHidden()
            self.advanced.setVisible(visible)
            self.more.setText("Advanced options    −" if visible else "Advanced options    +")
            if visible:
                C.QTimer.singleShot(0, lambda: self.stack.widget(1).ensureWidgetVisible(self.advanced))

        def page_controls(self, area):
            self.heading(area, "Controls", "Manage keyboard input, overlays and Linux session options.")
            box = panel(area, "Input")
            self.option(box, "mnk", "Mouse & keyboard", "Use the key bindings below.", "keyboard")
            row(box, "controls", "Key bindings", "Changes apply to your next launch.", [button("Edit bindings", self.edit_bindings)])
            box = panel(area, "Linux integration")
            self.option(box, "gamemode", "GameMode", "Use gamemoderun when available.", "fast")
            self.option(box, "mangohud", "MangoHud", "Show performance information over the game.", "stats")
            self.option(box, "gamescope", "Gamescope", "Run inside a Gamescope session.", "display")
            self.option(box, "sharp_1440p", "Gamescope FSR sharpening", "Also enables Gamescope. Sets the sharpening level to 3.", "focus")
            box = panel(area, "Additional launch flags")
            box.addSpacing(8)
            self.extra = W.QLineEdit(self.cfg.extra_args)
            self.extra.setPlaceholderText("For example, --gs-windowed")
            self.extra.setAccessibleName("Additional launch flags")
            self.extra.textEdited.connect(lambda v: self.change("extra_args", v))
            box.addWidget(self.extra)
            box.addSpacing(6)
            box.addWidget(label("Flags are passed directly to play.sh. To see the complete command, open Console.", "meta", True))


        def page_benchmarks(self, area):
            self.heading(area, "Benchmarks", "Measure rendered frames before frame generation.",
                         button("Open logs", self.open_logs, "folder"))
            box = panel(area, "Recording")
            self.option(box, "bench", "Capture frame times", "Save a local CSV for each game session. No uploads.", "wave")
            box = panel(area, "Frame report")
            self.last_capture = None
            self.capture_name = label("No capture selected", "meta")
            pick = layout(padding=(0, 14, 0, 14), gap=10)
            pick.addWidget(icon("file", OK, 21))
            self.capture_name.setTextFormat(C.Qt.TextFormat.PlainText)
            self.capture_name.setMinimumWidth(60)
            self.capture_name.setSizePolicy(W.QSizePolicy.Policy.Ignored, W.QSizePolicy.Policy.Preferred)
            pick.addWidget(self.capture_name, 1)
            pick.addWidget(button("Open capture", self.report, "folder"))
            self.compare = button("Compare with baseline", self.compare_capture, "layers")
            self.compare.setEnabled(False)
            pick.addWidget(self.compare)
            box.addLayout(pick)
            box.addWidget(rule())
            self.stats = {}
            stats = layout(padding=(0,18,0,18), gap=11)
            for key, name in (("avg_fps","Average FPS"), ("low_1pct_fps","1% low"), ("p99_ms","P99 · ms"), ("over_50ms","Over 50 ms")):
                c = layout(vertical=True, gap=4)
                c.addWidget(label(name,"meta"))
                self.stats[key] = label("—", "stat")
                c.addWidget(self.stats[key])
                stats.addLayout(c, 1)
            box.addLayout(stats)
            box.addWidget(rule())
            footer = layout(padding=(0, 10, 0, 10), gap=10)
            self.duration = label("Open a Tux CSV or LARP frame times in µs. Reports use the last 120 seconds.", "meta", True)
            footer.addWidget(self.duration, 1)
            self.copy = button("Copy JSON", self.copy_report, "copy")
            self.copy.setEnabled(False)
            footer.addWidget(self.copy)
            box.addLayout(footer)
            box = panel(area, "Run a comparison")
            row(box, "clock", "Use a repeatable route", "Warm the shader cache, load the same save and drive for two minutes.")
            row(box, "layers", "Change one setting", "Keep frame generation off and repeat the route at the same resolution.")
            row(box, "external", "Share a result", "Include your GPU, driver and Proton version. Remove private paths.",
                [button("Report on GitHub", lambda: self.url(self.issue+"/issues/new?template=benchmark-report.yml"), "external")])

        def page_system(self, area):
            self.heading(area, "System", "Manage the runtime, Proton and optional libraries.",
                         button("Check again", self.refresh, "refresh"))
            paths = panel(area, "Folders")
            for field, title in (("game_dir", "Game"), ("runtime_dir", "Runtime"), ("proton_dir", "Proton")):
                edit = W.QLineEdit(getattr(self.cfg, field))
                edit.setAccessibleName(title+" directory")
                edit.setPlaceholderText("Detect automatically")
                edit.setMinimumWidth(330)
                edit.setCursorPosition(0)
                edit.editingFinished.connect(self.commit_paths)
                self.paths[field] = edit
                browse = button("Browse", lambda k=field: self.browse(k), "folder")
                row(paths, None, title, widgets=[edit, browse], small=True)
            box = panel(area, "Hardware")
            self.option(box, "gpu_profile", "GPU memory profile", "Driver tuning only. Vulkan selects the physical GPU.", "cpu",
                        [("Automatic", "auto"),("AMD Radeon", "amd"),("NVIDIA ≤ 8 GB","nvidia-8gb"),
                         ("NVIDIA 12 GB","nvidia-12gb"),("NVIDIA ≥ 16 GB","nvidia-16gb"),("Generic","generic")])
            info = self.info
            row(box, "display", info["gpu"], "  ·  ".join(t for t in (info["vram"], info["cpu_ram"]) if t != "—"),
                [label("Proton  /  "+info["proton"], "meta")])
            self.checks = {}
            checks = panel(area, "Installation checks")
            actions = (
                ("Runtime","Runtime","Install runtime",self.install),
                ("Game EXE","Game files","Browse",lambda: self.browse("game_dir")),
                ("Proton","Proton / Wine","Browse",lambda: self.browse("proton_dir")),
                ("d3dcompiler_47","D3D compiler","Details",self.compiler_help),
                ("FSR 3.1 FG","FidelityFX","Fetch FSR",lambda: self.sdks("fsr")),
                ("DLSS DLLs","Streamline","Fetch DLSS",lambda: self.sdks("dlss")),
            )
            for key, title, text, action in actions:
                status = label("", "meta")
                self.checks[key] = status
                b = button(text, action)
                b.setMinimumWidth(139)
                self.jobs.append(b)
                row(checks, "box", title, widgets=[status, b], small=True)
            line = layout(gap=9)
            for text, fn in (("Prepare shaders", lambda: self.play(preload=True)), ("Desktop shortcut", self.shortcut)):
                b = button(text, fn)
                self.jobs.append(b)
                line.addWidget(b)
            line.addStretch()
            area.addLayout(line)

        def page_console(self, area):
            self.heading(area, "Console", "Check the launch command and view output from this session.",
                         button("Open logs", self.open_logs, "folder"))
            area.addWidget(label("Launch command", "section"))
            self.preview = W.QLineEdit()
            self.preview.setAccessibleName("Launch command")
            self.preview.setReadOnly(True)
            area.addWidget(self.preview)
            self.console = W.QPlainTextEdit()
            self.console.setReadOnly(True)
            self.console.setMaximumBlockCount(4000)
            self.console.setFont(G.QFontDatabase.systemFont(G.QFontDatabase.SystemFont.FixedFont))
            self.console.setMinimumHeight(290)
            self.console.setPlaceholderText("Run a dry check to verify paths, GPU settings and Proton without starting the game.")
            area.addWidget(self.console, 1)
            strip = layout(gap=10)
            strip.addWidget(button("Clear", self.console.clear))
            strip.addWidget(button("Copy output", lambda: app.clipboard().setText(self.console.toPlainText()), "copy"))
            strip.addStretch()
            self.stop = button("Stop", self.stop_process, "stop", "stop")
            self.stop.setEnabled(False)
            strip.addWidget(self.stop)
            area.addLayout(strip)

        def refresh(self):
            checks = m.inspect_runtime(self.rt(), Path(self.cfg.game_dir or m.default_game_dir()).expanduser(),
                                       m.engine_exe(self.cfg))
            if self.cfg.proton_dir:
                path = Path(self.cfg.proton_dir).expanduser()
                from proton_runner import usable
                checks["Proton"] = (usable(path), str(path))
            required = ("Runtime", "Game EXE", "Proton", "d3dcompiler_47")
            missing = []
            for name, (ok, info) in checks.items():
                status = self.checks[name]
                optional = name not in required
                status.setText("Installed" if ok else "Optional" if optional else "Missing")
                status.setToolTip(info)
                status.setStyleSheet("color:"+ (OK if ok else DIM if optional else "#f9bc83"))
                if not ok and not optional:
                    missing.append(name)
            self.health.setText("Check setup" if missing else "System ready")
            self.health.setToolTip("Missing " + ", ".join(missing) if missing else "Required files detected")
            self.health.setIcon(G.QIcon(image("warn" if missing else "check", SUN if missing else OK, 17)))
            names = {"Runtime": "the runtime", "Game EXE": "your game files", "d3dcompiler_47": "the D3D compiler"}
            self.state.setText("Finish setup to play" if missing else "Ready to play")
            self.state_note.setText("Still needed: " + ", ".join(names.get(n, n) for n in missing) + "." if missing
                                    else "Runtime, Proton and game files found.")
            self.missing = missing

        def resizeEvent(self, event):
            super().resizeEvent(event)
            if not hasattr(self, "nav") or not self.nav:
                return
            compact = self.width() < 940
            for key, title, _ in self.entries:
                b = self.nav[key]
                b.setText("" if compact else "  "+title)
                b.setToolTip(title if compact else "")
            self.version.setVisible(not compact)

        def commit_paths(self):
            changed = False
            for key, text in self.paths.items():
                value = text.text().strip()
                if value != getattr(self.cfg, key):
                    changed = True
                    setattr(self.cfg, key, value)
            if changed:
                self.save()
                self.refresh()

        def browse(self, key):
            edit = self.paths[key]
            name = W.QFileDialog.getExistingDirectory(self, edit.accessibleName(), edit.text() or str(Path.home()))
            if name:
                edit.setText(name)
                self.commit_paths()

        def compiler_help(self):
            W.QMessageBox.information(self, "D3D compiler",
                "The launcher looks for d3dcompiler_47.dll in runtime/bin or the Wine prefix’s system32 folder. "
                "To fetch the tested version from Microsoft, install cabextract and run linux/fetch-compiler.sh.")

        def open_logs(self):
            folder = self.rt() / "logs"
            try:
                folder.mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                self.alert(str(exc))
                return
            if not G.QDesktopServices.openUrl(C.QUrl.fromLocalFile(str(folder.resolve()))):
                self.alert("Could not open "+str(folder))

        def edit_bindings(self):
            tux = self.cfg.engine == "tux"
            dest = self.rt() / ("bindings-tux.ini" if tux else "bindings.ini")
            if tux and not dest.exists():
                W.QMessageBox.information(self, "Key bindings",
                    "The Tux engine writes its key bindings the first time the game starts. "
                    "In the game, press F10 and open Key bindings.")
                return
            dialog = W.QDialog(self)
            dialog.setWindowTitle("Key bindings")
            dialog.resize(640, 520)
            area = layout(dialog, True, 18, 12)
            area.addWidget(label("Key bindings", "section"))
            editor = W.QPlainTextEdit()
            try:
                editor.setPlainText((dest if dest.exists() else m.BINDINGS_INI).read_text(encoding="utf-8"))
            except (OSError, UnicodeError) as exc:
                self.alert(str(exc))
                return
            area.addWidget(editor)
            bar = layout(gap=9)
            bar.addStretch()
            bar.addWidget(button("Cancel", dialog.reject))
            bar.addWidget(button("Save bindings", dialog.accept, kind="primary"))
            area.addLayout(bar)
            if dialog.exec():
                try:
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    stream = C.QSaveFile(str(dest))
                    data = editor.toPlainText().encode()
                    if not stream.open(C.QIODevice.OpenModeFlag.WriteOnly) or stream.write(data) != len(data) or not stream.commit():
                        raise OSError(stream.errorString())
                except OSError as exc:
                    self.alert(str(exc))

        def report(self):
            self.select_capture(False)

        def compare_capture(self):
            if self.last_capture:
                self.select_capture(True)

        def select_capture(self, baseline):
            if self.proc is not None:
                return
            title = "Choose a baseline" if baseline else "Choose a capture"
            file, _ = W.QFileDialog.getOpenFileName(self, title, str(self.rt() / "logs"),
                                                   "Frame times (*.csv *.txt *.log *.us);;All files (*)")
            if file:
                current = self.last_capture if baseline else file
                command = [sys.executable, str(m.REPO_ROOT/"tools"/"report.py"), current, "--last", "120"]
                if baseline:
                    command.extend(["--baseline", file])
                self.start(command, report=(current, file if baseline else None))

        def copy_report(self):
            app.clipboard().setText(self.report_text)
            self.copy.setText("Copied")
            C.QTimer.singleShot(1700, lambda: self.copy.setText("Copy JSON"))

        def show_report(self, text, selection):
            report = json.loads(text)
            data = report["session"]
            for key, item in self.stats.items():
                item.setText(str(data[key]) if data[key] is not None else "—")
            current, baseline = selection
            formats = {"tux-csv": "Tux CSV", "larp-us": "LARP µs"}
            name = Path(current).name
            detail = f"{formats[data['format']]}  ·  {data['frames']:,} frames  ·  {data['duration_s']:.1f} s"
            if data["short_capture"]:
                detail += "  ·  Short capture"
            if baseline:
                name += f"  vs  {Path(baseline).name}"
                detail += f"  vs  {formats[report['baseline']['format']]}  ·  FPS {report['avg_fps_delta_pct']:+.1f}%"
                if "p99_ms_delta_pct" in report:
                    detail += f"  ·  P99 {report['p99_ms_delta_pct']:+.1f}%"
            self.last_capture = current
            self.compare.setEnabled(not data["short_capture"])
            self.duration.setText(detail)
            self.report_text = json.dumps(report, indent=2)
            self.capture_name.setText(name)
            self.capture_name.setToolTip(name)
            self.copy.setEnabled(True)

        def install(self):
            self.start(["bash", str(m.INSTALL_SH), f"--runtime={self.rt()}", "--skip-upscalers", "--no-desktop", "--no-winetricks"])

        def sdks(self, backend):
            self.start(["bash", str(m.FETCH_UPSCALERS_SH), "--"+backend, f"--dest={self.rt()/'bin'}"])

        def shortcut(self):
            self.start(["bash", str(m.INSTALL_SH), "--desktop-only", f"--runtime={self.rt()}"])

        def launch_click(self):
            if self.proc is not None:
                self.goto("console")
            else:
                self.play()

        def play(self, dry=False, preload=False):
            self.commit_paths()
            self.refresh()
            if self.missing and not dry and not os.environ.get("VICTORY_PLAY_SH"):
                self.goto("system")
                self.alert("Complete the required setup first. Missing " + ", ".join(self.missing) + ".")
                return
            self.save()
            args = m.build_play_args(self.cfg, dry_run=dry, preload=preload)
            self.start(["bash", str(m.detect_play_sh()), *args], env=m.build_launch_env(self.cfg))

        def busy(self, active):
            for b in self.jobs:
                b.setEnabled(not active)
            self.stop.setEnabled(active)
            self.launch.setText("  View console" if active else "  Launch game")
            self.launch.setIcon(G.QIcon(image("terminal" if active else "play", DARK, 17)))

        def start(self, command, env=None, report=None):
            if self.proc is not None:
                self.goto("console")
                return
            self.report_file = report
            self.output = ""
            if not report:
                self.goto("console")
                self.console.appendPlainText("$ " + shlex.join(command) + "\n")
            self.proc = C.QProcess(self)
            self.proc.setProcessChannelMode(C.QProcess.ProcessChannelMode.MergedChannels)
            if env is not None:
                qenv = C.QProcessEnvironment()
                for key, value in env.items():
                    qenv.insert(key, value)
                self.proc.setProcessEnvironment(qenv)
            self.proc.readyReadStandardOutput.connect(self.read_output)
            self.proc.finished.connect(self.finished)
            self.proc.errorOccurred.connect(self.process_error)
            self.busy(True)
            self.proc.start(command[0], command[1:])

        def read_output(self):
            if self.proc is None:
                return
            chunk = bytes(self.proc.readAllStandardOutput()).decode("utf-8", "replace")
            if self.report_file:
                self.output += chunk
            else:
                self.console.moveCursor(G.QTextCursor.MoveOperation.End)
                self.console.insertPlainText(chunk)
                self.console.ensureCursorVisible()

        def process_error(self, error):
            if error == C.QProcess.ProcessError.FailedToStart and self.proc:
                self.console.appendPlainText(self.proc.errorString())
                self.finished(-1, None)
                self.goto("console")

        def finished(self, code, _status):
            if self.proc is None:
                return
            self.read_output()
            self.proc.deleteLater()
            self.proc = None
            self.busy(False)
            if self.report_file:
                try:
                    if code:
                        raise ValueError(self.output.strip() or "Report command failed.")
                    self.show_report(self.output, self.report_file)
                except (ValueError, KeyError, TypeError) as exc:
                    self.alert(str(exc))
            else:
                self.console.appendPlainText(f"Process finished with exit code {code}.")
                self.play_status.setText(f"Process exited with code {code}. See Console for details." if code else "")
                self.play_status.setVisible(bool(code))
            self.refresh()

        def stop_process(self):
            if self.proc:
                proc = self.proc
                proc.terminate()
                C.QTimer.singleShot(3000, lambda: proc.kill() if self.proc is proc else None)

        def closeEvent(self, event):
            if self.proc:
                event.ignore()
                self.goto("console")
                self.console.appendPlainText("Stop the running process or wait for it to finish before closing.")
                return
            if self.save_timer.isActive():
                self.save()
            super().closeEvent(event)

    return Window()


def run(m, api, screenshot_out, page):
    if api == "PySide6":
        from PySide6 import QtCore as C, QtGui as G, QtWidgets as W
    else:
        from PyQt6 import QtCore as C, QtGui as G, QtWidgets as W
    app = W.QApplication(sys.argv[:1])
    if screenshot_out and sys.platform == "win32" and app.platformName() == "offscreen":
        fonts = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
        for font in ("segoeui.ttf", "segoeuib.ttf", "segoeuiz.ttf", "seguibl.ttf", "seguisym.ttf", "consola.ttf"):
            G.QFontDatabase.addApplicationFont(str(fonts / font))
        app.setFont(G.QFont("Segoe UI", 10))
    win = create_window(m, api, app)
    win.goto(page)
    win.show()
    if screenshot_out:
        out = Path(screenshot_out)
        out.parent.mkdir(parents=True, exist_ok=True)

        def capture():
            app.processEvents()
            app.exit(0 if win.grab().save(str(out)) else 1)

        C.QTimer.singleShot(200, capture)
    return app.exec()
