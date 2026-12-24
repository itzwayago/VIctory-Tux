"""Qt desktop shell for the Linux launcher. Uses the same config and commands as the CLI."""
import json
import os
import shlex
import shutil
import sys
from pathlib import Path

from tux_art import coastline, icon_svg

MINT = "#70e8c5"
DIM = "#9ca7b8"
WHITE = "#f4f6fb"
STYLE = """
QWidget { color: #eef1f7; font-size: 14px; }
QWidget#shell, QStackedWidget, QScrollArea, QWidget#page {background:#0e1118; border:0;}
QFrame#rail {background:#141822; border-right:1px solid #252b36;}
QFrame#card {background:#191e29; border:1px solid #2a303d; border-radius:14px;}
QFrame#rule {background:#2b3240;border:none;}
QLabel {background:transparent; border:none;}
QLabel#heading {font-size:27px;font-weight:700;letter-spacing:-.7px;}
QLabel#section {font-size:17px;font-weight:650;}
QLabel#micro {color:#8290a4;font-weight:650;font-size:11px;letter-spacing:1.45px;}
QLabel#meta {color:#a0aabd;font-size:13px;}
QLabel#setting {font-weight:550;font-size:14px;}
QLabel#stat {font-size:23px;font-weight:700;}
QPushButton, QComboBox, QLineEdit, QPlainTextEdit {border:1px solid #333a49;border-radius:8px;
  padding:8px 12px;color:#e9edf6;background:#212735;selection-color:#0a1c17;selection-background-color:#70e8c5;}
QLineEdit, QPlainTextEdit {background:#11151e;}
QPushButton {font-weight:600;font-size:13px;}
QPushButton:hover, QComboBox:hover {background:#2a3241;border-color:#485567;}
QPushButton:pressed {background:#354256;}
QPushButton:focus, QComboBox:focus, QLineEdit:focus, QPlainTextEdit:focus {border:1px solid #66dbb9;}
QPushButton:disabled,QComboBox:disabled {background:#191e28;border-color:#262c39;color:#788194;}
QPushButton#primary {background:#70e8c5; color:#0a2723; border:0; border-radius:10px;font-size:15px; padding:11px 22px;}
QPushButton#primary:hover {background:#93f5d9;}
QPushButton#primary:pressed {background:#50cba9;}
QPushButton#primary:disabled {background:#30483f;color:#83b6a7;}
QPushButton#ghost {background:rgba(20,21,36,178);border:1px solid rgba(255,255,255,70);color:#fff;border-radius:10px;padding:10px 20px;font-size:14px;}
QPushButton#ghost:hover {background:#393148;}
QPushButton#ghost:disabled {color:#9095a5;}
QPushButton#link {background:transparent;border:0;color:#73e8c6;padding:6px 2px;font-weight:600;}
QPushButton#link:hover {color:#b3ffe9;}
QPushButton#stop {background:#442731;border:1px solid #864350;color:#ffc2cb;}
QPushButton#stop:disabled {border-color:#282f3e;color:#727d90;background:#191d27;}
QPushButton#nav {border:1px solid transparent;color:#aab5c7;background:transparent;text-align:left;padding:11px 14px;font-size:14px;font-weight:550;border-radius:9px;}
QPushButton#nav:hover {color:white;background:#202632;}
QPushButton#nav:checked {background:#203a37;color:#7af2ce;font-weight:650;}
QPushButton#nav:focus, QPushButton#link:focus {border:1px solid #4d8074;}
QComboBox {padding:7px 30px 7px 12px;font-size:13px;font-weight:500;min-height:18px;}
QComboBox::drop-down {width:0px; border:0;}
QComboBox QAbstractItemView {background:#212734;color:#eaf1f7;selection-background-color:#355750;selection-color:white;border:1px solid #414958;outline:0;padding:5px;}
QScrollBar:vertical {background:transparent;width:7px;margin:2px 0;}
QScrollBar::handle:vertical {background:#394454;border-radius:3px;min-height:34px;}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0;}
QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical {background:transparent;}
QDialog,QMessageBox {background:#161b25;}
QToolTip {color:#fff;background:#293347;border:1px solid #43536b;padding:5px;}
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

    def section(parent, title, action=None):
        row = layout(gap=8)
        row.addWidget(label(title, "section"))
        row.addStretch()
        if action:
            row.addWidget(action)
        parent.addLayout(row)

    def panel(parent):
        f = W.QFrame()
        f.setObjectName("card")
        box = layout(f, True, (18, 2, 18, 2))
        parent.addWidget(f)
        return box

    def row(parent, glyph, title, hint="", widgets=(), small=False):
        if parent.count():
            parent.addWidget(rule())
        line = layout(padding=(0, 9 if small else 12, 0, 9 if small else 12), gap=13)
        if glyph:
            line.addWidget(icon(glyph, "#9faec1", 19))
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
            p.setBrush(G.QColor(MINT if self.isChecked() else "#424c5c"))
            p.drawRoundedRect(C.QRectF(2, 3, 40, 22), 11, 11)
            p.setBrush(G.QColor("#102b27" if self.isChecked() else "#e2e8ef"))
            p.drawEllipse(C.QPointF(31 if self.isChecked() else 13, 14), 8, 8)
            if self.hasFocus():
                p.setPen(G.QPen(G.QColor(MINT), 1))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(C.QRectF(.5, 1, 43, 26), 12, 12)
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
            self.setFixedHeight(106)

        def paintEvent(self, event):
            p = G.QPainter(self)
            p.setRenderHint(G.QPainter.RenderHint.Antialiasing)
            on = self.isChecked()
            hover = self.underMouse() or self.hasFocus()
            p.setPen(G.QPen(G.QColor(MINT if on else "#586475" if hover else "#2b3240"), 1.5 if on else 1))
            p.setBrush(G.QColor("#19332f" if on else "#222938" if hover else "#191e29"))
            p.drawRoundedRect(C.QRectF(1, 1, self.width()-2, self.height()-2), 13, 13)
            p.drawPixmap(15, 14, image(self.glyph, MINT if on else "#aebcd1", 23))
            p.setPen(G.QPen(G.QColor(MINT if on else "#4b5364"), 1.3))
            p.setBrush(G.QColor(MINT) if on else Qt.BrushStyle.NoBrush)
            p.drawEllipse(C.QPointF(self.width()-21, 22), 7, 7)
            if on:
                p.drawPixmap(self.width()-26, 17, image("check", "#102820", 10))
            for text, y, size, weight, tint in ((self.title, 64, 15, 650, WHITE), (self.hint, 86, 12, 400, "#adbdc7" if on else DIM)):
                f = self.font()
                f.setPixelSize(size)
                f.setWeight(G.QFont.Weight.DemiBold if weight > 400 else G.QFont.Weight.Normal)
                p.setFont(f)
                p.setPen(G.QColor(tint))
                p.drawText(15, y, G.QFontMetrics(f).elidedText(text, Qt.TextElideMode.ElideRight, self.width()-23))
            p.end()

    class Hero(W.QFrame):
        def __init__(self):
            super().__init__()
            self.art = QSvgRenderer(C.QByteArray(coastline()))
            self.setFixedHeight(268)
            self.cache = None

        def paintEvent(self, event):
            ratio = self.devicePixelRatioF()
            key = self.width(), self.height(), ratio
            if not self.cache or self.cache[0] != key:
                pix = G.QPixmap(round(self.width()*ratio), round(self.height()*ratio))
                pix.setDevicePixelRatio(ratio)
                pix.fill(Qt.GlobalColor.transparent)
                p = G.QPainter(pix)
                p.setRenderHint(G.QPainter.RenderHint.Antialiasing)
                clip = G.QPainterPath()
                clip.addRoundedRect(C.QRectF(self.rect()), 17, 17)
                p.setClipPath(clip)
                self.art.render(p, C.QRectF(self.rect()))
                p.end()
                self.cache = key, pix
            p = G.QPainter(self)
            p.drawPixmap(0, 0, self.cache[1])
            p.setRenderHint(G.QPainter.RenderHint.Antialiasing)
            f = self.font()
            f.setPixelSize(11)
            f.setWeight(G.QFont.Weight.Bold)
            f.setLetterSpacing(G.QFont.SpacingType.AbsoluteSpacing, 2.4)
            p.setFont(f)
            p.fillRect(37, 58, 24, 2, G.QColor(MINT))
            p.setPen(G.QColor("#e2e4fa"))
            p.drawText(72, 63, "LINUX   /   PROTON")
            p.save()
            p.translate(28, 140)
            p.shear(-.16, 0)
            f.setPixelSize(66)
            f.setWeight(G.QFont.Weight.Black)
            f.setLetterSpacing(G.QFont.SpacingType.AbsoluteSpacing, -3.2)
            p.setFont(f)
            p.setPen(G.QColor("#fcfcff"))
            p.drawText(0, 0, "VIctory")
            p.setPen(G.QColor(MINT))
            p.drawText(G.QFontMetrics(f).horizontalAdvance("VIctory")+9, 0, "Tux")
            p.restore()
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
            body = layout(frame)
            rail = W.QFrame()
            self.rail = rail
            self.rail_labels = []
            rail.setObjectName("rail")
            rail.setFixedWidth(204)
            body.addWidget(rail)
            self.stack = W.QStackedWidget()
            body.addWidget(self.stack, 1)
            side = layout(rail, True, (14, 26, 14, 20), 5)
            brand = layout(padding=(9, 0, 0, 0), gap=10)
            brand.addWidget(icon("tux", size=34))
            title = label("VIctory-Tux")
            title.setStyleSheet("font-size:19px; font-weight:750; letter-spacing:-.7px;")
            self.rail_labels.append(title)
            brand.addWidget(title)
            brand.addStretch()
            side.addLayout(brand)
            entries = [
                ("play", "Play", "home"), ("graphics", "Graphics", "tune"), ("controls", "Controls", "controls"),
                ("benchmarks", "Benchmarks", "stats"), ("system", "System", "cpu"), ("console", "Console", "terminal"),
            ]
            self.entries = entries
            for index, (key, title, glyph) in enumerate(entries):
                if index in (0, 3):
                    side.addSpacing(25 if index == 0 else 20)
                    heading = label("LAUNCHER" if index == 0 else "TOOLS", "micro")
                    heading.setContentsMargins(14, 0, 0, 7)
                    self.rail_labels.append(heading)
                    side.addWidget(heading)
                b = button("  "+title, lambda k=key: self.goto(k), glyph, "nav", DIM)
                b.setCheckable(True)
                b.setFixedHeight(45)
                b.setAccessibleName(title)
                self.nav[key] = b
                side.addWidget(b)
                G.QShortcut(G.QKeySequence(f"Ctrl+{index+1}"), self, activated=lambda k=key: self.goto(k))
            side.addStretch()
            self.health = button("  Check setup", lambda: self.goto("system"), "warn", "nav", "#efb877")
            side.addWidget(self.health)
            side.addWidget(rule())
            issue = "https://github.com/itzwayago/VIctory-Tux"
            self.github = button("  GitHub", lambda: self.url(issue), "github", "nav", DIM)
            self.github.setToolTip("GitHub")
            self.github.setAccessibleName("GitHub")
            self.health.setAccessibleName("System readiness")
            side.addWidget(self.github)
            release = layout(padding=(12, 4, 2, 0), gap=7)
            dot = label("●")
            dot.setStyleSheet("color:#73e8c6; font-size:11px;")
            release.addWidget(dot)
            release.addWidget(label(version.lstrip("v").split("-")[0] + "  ·  Nightly " + version.rsplit(".", 1)[-1].zfill(2), "meta"))
            release.addStretch()
            side.addLayout(release)
            self.issue = issue
            self.rail_labels.extend([dot, release.itemAt(1).widget()])
            for key in PAGES:
                scroll = W.QScrollArea()
                scroll.setWidgetResizable(True)
                scroll.setFrameShape(W.QFrame.Shape.NoFrame)
                root = W.QWidget()
                root.setObjectName("page")
                root.setMinimumWidth(745)
                content = layout(root, True, (29, 26, 29, 25), 13)
                getattr(self, "page_"+key)(content)
                if key != "console":
                    content.addStretch()
                scroll.setWidget(root)
                self.stack.addWidget(scroll)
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
            self.nav[key].setFocus(Qt.FocusReason.OtherFocusReason)
            for name, title, glyph in self.entries:
                b = self.nav[name]
                b.setChecked(key == name)
                b.setIcon(G.QIcon(image(glyph, MINT if key == name else DIM, 19)))
                b.setIconSize(C.QSize(19, 19))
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
            area.addSpacing(5)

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
                    disabled |= key in ("fps_cap", "wine_reserved_pages") and self.cfg.profile == "safe"
                    disabled |= key == "split_pacing" and not m.split_available(self.cfg)
                    if key == "split_pacing" and disabled:
                        item.setChecked(False)
                    disabled |= key == "scale_mode" and self.cfg.upscaler in ("off", "auto")
                    disabled |= key == "fg_type" and not (self.cfg.frame_gen == "on" or
                                (self.cfg.frame_gen == "auto" and self.cfg.profile == "framegen"))
                    item.setEnabled(not disabled)
                    item.blockSignals(False)
            self.preview.setText(shlex.join(["play.sh", *m.build_play_args(self.cfg)]))
            self.preview.setCursorPosition(0)
            selection = next((p[1] for p in PROFILES if p[0] == self.cfg.profile), "Balanced")
            self.profile_note.setText("Profile  /  " + selection)

        def save(self):
            self.save_timer.stop()
            if not m.save_config(self.cfg, self.settings_root):
                self.console.appendPlainText("Settings could not be saved. Check folder permissions.")
                self.health.setText("  Save failed")
                self.health.setToolTip("Check write permissions in the runtime directory.")

        def page_play(self, area):
            self.hero = Hero()
            buttons = layout(self.hero, padding=(36, 0, 0, 50), gap=11)
            buttons.setAlignment(A.AlignBottom | A.AlignLeft)
            self.launch = button("  Launch game", self.launch_click, "play", "primary", "#102820")
            self.launch.setFixedSize(177, 46)
            self.dry = button("  Dry run", lambda: self.play(dry=True), "terminal", "ghost")
            self.dry.setFixedSize(126, 46)
            self.jobs.append(self.dry)
            buttons.addWidget(self.launch)
            buttons.addWidget(self.dry)
            area.addWidget(self.hero)
            area.addSpacing(9)
            section(area, "Launch profile")
            bar = layout(gap=10)
            for key, name, hint, glyph in PROFILES:
                b = Profile(name, hint, glyph)
                b.clicked.connect(lambda _, k=key: self.change("profile", k))
                bar.addWidget(b, 1)
                self.profile_buttons[key] = b
            area.addLayout(bar)
            area.addSpacing(6)
            section(area, "Quick settings", button("All graphics settings   →", lambda: self.goto("graphics"), kind="link"))
            box = panel(area)
            self.option(box, "upscaler", "Upscaler", "", "display", UPSCALERS, True)
            self.option(box, "frame_gen", "Frame generation", "", "layers", AUTO, True)
            self.option(box, "mnk", "Mouse & keyboard", "", "keyboard", small=True)
            self.option(box, "bench", "Capture frame times", "", "wave", small=True)
            self.play_status = label("", "meta", True)
            self.play_status.hide()
            area.addWidget(self.play_status)

        def page_graphics(self, area):
            self.profile_note = label("", "meta")
            self.heading(area, "Graphics", "Choose how the game renders and presents each frame.", self.profile_note)
            section(area, "Rendering")
            box = panel(area)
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
            self.option(box, "split_pacing", "Split frame pacing", "Experimental. Choose a cap and turn off frame generation.", "clock")
            section(area, "Lighting & textures")
            box = panel(area)
            self.option(box, "rt_shadows", "Ray tracing", "Enable the hardware ray tracing path.", "spark")
            self.option(box, "lighting", "Ambient lighting", "Control the ambient fill in shadowed areas.", "layers", AUTO)
            self.option(box, "gpu_detile", "GPU detiling", "Experimental texture conversion. Turn off if surfaces look wrong.", "cpu")
            self.more = button("Advanced options    +", self.expand_options, kind="link")
            area.addWidget(self.more, 0, A.AlignLeft)
            self.advanced = W.QWidget()
            self.advanced.setVisible(False)
            area.addWidget(self.advanced)
            box = panel(layout(self.advanced, True))
            self.option(box, "wine_reserved_pages", "Reserve pages on Wine", "Experimental. Commit memory as views are mapped. Test separately.")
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
            section(area, "Input")
            box = panel(area)
            self.option(box, "mnk", "Mouse & keyboard", "Use your runtime’s bindings.ini file.", "keyboard")
            row(box, "controls", "Key bindings", "Changes apply to your next launch.", [button("Edit bindings", self.edit_bindings)])
            section(area, "Linux integration")
            box = panel(area)
            self.option(box, "gamemode", "GameMode", "Use gamemoderun when available.", "fast")
            self.option(box, "mangohud", "MangoHud", "Show performance information over the game.", "stats")
            self.option(box, "gamescope", "Gamescope", "Run inside a Gamescope session.", "display")
            self.option(box, "sharp_1440p", "Gamescope FSR sharpening", "Also enables Gamescope. Sets the sharpening level to 3.", "focus")
            section(area, "Additional launch flags")
            self.extra = W.QLineEdit(self.cfg.extra_args)
            self.extra.setPlaceholderText("For example, --gs-windowed")
            self.extra.setAccessibleName("Additional launch flags")
            self.extra.textEdited.connect(lambda v: self.change("extra_args", v))
            area.addWidget(self.extra)
            area.addWidget(label("Flags are passed directly to play.sh. To see the complete command, open Console.", "meta", True))


        def page_benchmarks(self, area):
            self.heading(area, "Benchmarks", "Measure rendered frames before frame generation.",
                         button("Open logs", self.open_logs, "folder"))
            box = panel(area)
            self.option(box, "bench", "Capture frame times", "Save a local CSV for each game session. No uploads.", "wave")
            section(area, "Frame report")
            box = panel(area)
            self.last_capture = None
            self.capture_name = label("No capture selected", "meta")
            pick = layout(padding=(0, 14, 0, 14), gap=10)
            pick.addWidget(icon("file", MINT, 21))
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
            section(area, "Run a comparison")
            box = panel(area)
            row(box, "clock", "Use a repeatable route", "Warm the shader cache, load the same save and drive for two minutes.")
            row(box, "layers", "Change one setting", "Keep frame generation off and repeat the route at the same resolution.")
            row(box, "external", "Share a result", "Include your GPU, driver and Proton version. Remove private paths.",
                [button("Report on GitHub", lambda: self.url(self.issue+"/issues/new?template=benchmark-report.yml"), "external")])

        def page_system(self, area):
            self.heading(area, "System", "Manage the runtime, Proton and optional libraries.",
                         button("Check again", self.refresh, "refresh"))
            section(area, "Folders")
            paths = panel(area)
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
            section(area, "Hardware")
            box = panel(area)
            self.option(box, "gpu_profile", "GPU memory profile", "Driver tuning only. Vulkan selects the physical GPU.", "cpu",
                        [("Automatic", "auto"),("AMD Radeon", "amd"),("NVIDIA ≤ 8 GB","nvidia-8gb"),
                         ("NVIDIA 12 GB","nvidia-12gb"),("NVIDIA ≥ 16 GB","nvidia-16gb"),("Generic","generic")])
            info = self.info
            row(box, "display", info["gpu"], "  ·  ".join(t for t in (info["vram"], info["cpu_ram"]) if t != "—"),
                [label("Proton  /  "+info["proton"], "meta")])
            section(area, "Installation checks")
            self.checks = {}
            checks = panel(area)
            actions = (
                ("victory.exe","Runtime","Install runtime",self.install),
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
            section(area, "Launch command")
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
            b = button("Dry run", lambda: self.play(dry=True), "terminal")
            self.jobs.append(b)
            strip.addWidget(b)
            area.addLayout(strip)

        def refresh(self):
            checks = m.inspect_runtime(self.rt(), Path(self.cfg.game_dir or m.default_game_dir()).expanduser())
            if self.cfg.proton_dir:
                path = Path(self.cfg.proton_dir).expanduser()
                from proton_runner import usable
                checks["Proton"] = (usable(path), str(path))
            required = ("victory.exe", "Game EXE", "Proton", "d3dcompiler_47")
            missing = []
            for name, (ok, info) in checks.items():
                status = self.checks[name]
                optional = name not in required
                status.setText("Installed" if ok else "Optional" if optional else "Missing")
                status.setToolTip(info)
                status.setStyleSheet("color:"+ (MINT if ok else DIM if optional else "#f9bc83"))
                if not ok and not optional:
                    missing.append(name)
            self.health.setText("" if self.width() < 1020 else ("  Check setup" if missing else "  System ready"))
            self.health.setToolTip("Missing " + ", ".join(missing) if missing else "Required files detected")
            self.health.setIcon(G.QIcon(image("warn" if missing else "check", "#f4b77a" if missing else MINT, 18)))
            self.missing = missing

        def resizeEvent(self, event):
            super().resizeEvent(event)
            if not hasattr(self, "nav") or not self.nav:
                return
            compact = self.width() < 1020
            self.rail.setFixedWidth(72 if compact else 204)
            for key, title, _ in self.entries:
                b = self.nav[key]
                b.setText("" if compact else "  "+title)
                b.setToolTip(title)
            for widget in self.rail_labels:
                widget.setVisible(not compact)
            self.github.setText("" if compact else "  GitHub")
            self.health.setText("" if compact else ("  Check setup" if self.missing else "  System ready"))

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
                "Use winetricks in this prefix or add your own copy to runtime/bin.")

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
            dest = self.rt() / "bindings.ini"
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
            self.launch.setIcon(G.QIcon(image("terminal" if active else "play", "#102820", 17)))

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
    win.nav[page].setFocus()
    if screenshot_out:
        out = Path(screenshot_out)
        out.parent.mkdir(parents=True, exist_ok=True)

        def capture():
            app.processEvents()
            app.exit(0 if win.grab().save(str(out)) else 1)

        C.QTimer.singleShot(200, capture)
    return app.exec()
