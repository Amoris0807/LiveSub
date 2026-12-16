from __future__ import annotations

import ctypes
import sys
from typing import Optional

from PySide6.QtCore import QEvent, QSize, Qt, QTimer
from PySide6.QtGui import QFont, QGuiApplication, QScreen
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from .audio_capture import AudioDeviceError, LoopbackDevice, list_loopback_devices
from .catalog import LANGUAGE_LABELS, LANGUAGES, MODEL_ORDER, MODEL_SPECS
from .config import (
    APP_TITLE,
    APP_VERSION,
    AUTO_SPEED,
    SPEED_OPTIONS,
    Settings,
    load_settings,
    parse_hotwords,
    save_settings,
    speed_label,
)
from .engine import RecognitionEngine
from .overlay import SubtitleOverlay
from .theme import BRASS, MUTED_2, repolish
from .widgets import (
    AudioPanel,
    BrandMark,
    ChevronComboBox,
    HistoryPanel,
    PanelCard,
    StatusPill,
    SubtitleStage,
    ToggleSwitch,
)

IS_WINDOWS = sys.platform == "win32"

WM_HOTKEY = 0x0312
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_NOREPEAT = 0x4000
HOTKEY_START_ID = 0x4C01
HOTKEY_POSITION_ID = 0x4C02

if IS_WINDOWS:
    from ctypes import wintypes

    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _user32.RegisterHotKey.argtypes = [
        wintypes.HWND,
        ctypes.c_int,
        wintypes.UINT,
        wintypes.UINT,
    ]
    _user32.RegisterHotKey.restype = wintypes.BOOL
    _user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
    _user32.UnregisterHotKey.restype = wintypes.BOOL


def _format_speed(bytes_per_second: float) -> str:
    if bytes_per_second <= 0:
        return ""
    value = bytes_per_second / (1024 * 1024)
    if value >= 1:
        return f"{value:.1f} MB/s"
    return f"{bytes_per_second / 1024:.0f} KB/s"


class MainWindow(QMainWindow):
    """LiveSub control desk: audio routing, model lifecycle and overlay controls."""

    def __init__(self, auto_init: bool = True, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(APP_TITLE)
        self.setMinimumSize(1160, 780)
        self.resize(1280, 860)

        self.settings: Settings = load_settings()
        if self.settings.course_mode:
            # Course mode is a "ready to study" preset: automatic speed,
            # context caption and a Chinese lecture prompt are the defaults.
            self.settings.speed_auto = True
            self.settings.overlay_context = True
            if self.settings.language == "auto":
                self.settings.language = "zh"
        self.engine = RecognitionEngine(self)
        self.engine.set_hotwords(self.settings.hotwords)
        self.engine.set_course_mode(self.settings.course_mode, self.settings.course_topic)

        self._state = "idle"
        self._devices: list[LoopbackDevice] = []
        self._session_seconds = 0
        self._capture_error_text = ""

        self._model_phase = "missing"
        self._model_token = 0
        self._model_target_key = self.settings.model_key
        self._model_error = ""
        self._model_progress_value = 0.0
        self._loaded_device = ""
        self._loaded_note = ""
        self._start_after_model = False
        self._detected_speed_percent: Optional[int] = None

        self._hotkeys_registered = False
        self._hotkey_start_ok = False
        self._hotkey_position_ok = False
        self._titlebar_applied = False

        self._session_timer = QTimer(self)
        self._session_timer.setInterval(1000)
        self._session_timer.timeout.connect(self._on_session_tick)

        self._build_overlay()
        self._build_ui()
        self._connect_engine()
        self._connect_ui()
        self._load_screens()
        self._load_devices(announce=False)
        self.audio_panel.set_speed(
            AUTO_SPEED if self.settings.speed_auto else self.settings.speed_percent
        )
        self._update_overlay_controls()
        self._update_status_pill()
        self._sync_controls()
        self._set_status("LiveSub 已就绪，正在检查本机模型…", "idle")

        if auto_init:
            QTimer.singleShot(260, self._initial_model_check)

    # ------------------------------------------------------------------ build
    def _build_overlay(self) -> None:
        s = self.settings
        self.overlay = SubtitleOverlay(
            font_size=s.font_size,
            opacity=s.opacity,
            width_percent=s.width_percent,
            anchor_x=s.overlay_x,
            anchor_y=s.overlay_y,
            screen_name=s.overlay_screen,
        )
        self.overlay.anchor_changed.connect(self._on_overlay_anchor_changed)
        self.overlay.positioning_changed.connect(self._on_overlay_positioning_changed)
        self.overlay.set_overlay_enabled(s.show_overlay)
        self.overlay.set_context_enabled(s.overlay_context)

    def _build_ui(self) -> None:
        central = QWidget()
        central.setObjectName("root")
        self.setCentralWidget(central)
        outer = QVBoxLayout(central)
        outer.setContentsMargins(28, 20, 28, 12)
        outer.setSpacing(14)

        outer.addLayout(self._build_header())

        body = QHBoxLayout()
        body.setSpacing(16)
        left = QVBoxLayout()
        left.setSpacing(14)
        self.stage = SubtitleStage()
        self.audio_panel = AudioPanel()
        self.history = HistoryPanel()
        left.addWidget(self.stage)
        left.addWidget(self.audio_panel)
        left.addWidget(self.history, 1)
        body.addLayout(left, 1)

        right = QScrollArea()
        right.setObjectName("rightScroll")
        right.setWidgetResizable(True)
        right.setFrameShape(QFrame.Shape.NoFrame)
        right.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        right.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        right.setMinimumWidth(374)
        right.setMaximumWidth(392)
        right.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        content = QWidget()
        content.setObjectName("rightContent")
        column = QVBoxLayout(content)
        column.setContentsMargins(0, 0, 4, 0)
        column.setSpacing(13)
        column.addWidget(self._build_audio_card())
        column.addWidget(self._build_engine_card())
        column.addWidget(self._build_overlay_card())
        column.addStretch(1)
        right.setWidget(content)
        body.addWidget(right)
        outer.addLayout(body, 1)
        outer.addWidget(self._build_footer())
        self._apply_course_ui()

    def _build_header(self) -> QHBoxLayout:
        header = QHBoxLayout()
        header.setSpacing(12)
        header.addWidget(BrandMark(44), 0, Qt.AlignmentFlag.AlignVCenter)

        titles = QVBoxLayout()
        titles.setSpacing(1)
        top = QHBoxLayout()
        top.setSpacing(8)
        brand_title = QLabel("LiveSub")
        brand_title.setObjectName("brandTitle")
        version = QLabel(f"v{APP_VERSION}")
        version.setObjectName("versionTag")
        top.addWidget(brand_title, 0, Qt.AlignmentFlag.AlignBaseline)
        top.addWidget(version, 0, Qt.AlignmentFlag.AlignBaseline)
        top.addStretch(1)
        titles.addLayout(top)
        self.tagline = QLabel("让电脑里正在播放的一切，都长出字幕")
        self.tagline.setObjectName("brandTag")
        titles.addWidget(self.tagline)
        header.addLayout(titles)
        header.addStretch(1)

        self.course_badge = QFrame()
        self.course_badge.setObjectName("courseBadge")
        badge_layout = QHBoxLayout(self.course_badge)
        badge_layout.setContentsMargins(12, 5, 8, 5)
        badge_layout.setSpacing(8)
        self.course_title = QLabel("网课模式")
        self.course_title.setObjectName("courseTitle")
        self.course_sub = QLabel("倍速精听")
        self.course_sub.setObjectName("courseSub")
        self.course_mode_toggle = ToggleSwitch()
        self.course_mode_toggle.set_checked_silent(self.settings.course_mode)
        self.course_mode_toggle.setToolTip(
            "网课特化：自动检测并还原倍速、显示上一句、保留课堂术语；结束后可导出 Markdown 课堂笔记"
        )
        badge_layout.addWidget(self.course_title)
        badge_layout.addWidget(self.course_sub)
        badge_layout.addWidget(self.course_mode_toggle, 0, Qt.AlignmentFlag.AlignVCenter)
        header.addWidget(self.course_badge, 0, Qt.AlignmentFlag.AlignVCenter)

        self.status_pill = StatusPill("待机", "idle")
        header.addWidget(self.status_pill, 0, Qt.AlignmentFlag.AlignVCenter)
        return header

    def _build_audio_card(self) -> PanelCard:
        card = PanelCard("声音来源", "WASAPI 回环")
        b = card.root
        row = QHBoxLayout()
        row.setSpacing(8)
        self.device_combo = ChevronComboBox()
        self.device_combo.setToolTip("选择要抓取的系统音频输出设备")
        self.refresh_devices_button = QPushButton("刷新")
        self.refresh_devices_button.setObjectName("secondaryButton")
        self.refresh_devices_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.refresh_devices_button.setStyleSheet("padding: 7px 10px; font-size: 11px;")
        self.refresh_devices_button.setToolTip("重新扫描当前可用的音频输出设备")
        row.addWidget(self.device_combo, 1)
        row.addWidget(self.refresh_devices_button)
        b.addLayout(row)

        hint = QLabel("直接抓取电脑正在播放的声音：耳机、扬声器和外接屏都适用。")
        hint.setObjectName("hintLabel")
        hint.setWordWrap(True)
        b.addWidget(hint)

        value_row = QHBoxLayout()
        label = QLabel("人声灵敏度")
        label.setObjectName("fieldLabel")
        self.sensitivity_value = QLabel(f"{self.settings.sensitivity} / 10")
        self.sensitivity_value.setObjectName("valueLabel")
        value_row.addWidget(label)
        value_row.addStretch(1)
        value_row.addWidget(self.sensitivity_value)
        b.addLayout(value_row)

        self.sensitivity_slider = QSlider(Qt.Orientation.Horizontal)
        self.sensitivity_slider.setRange(1, 10)
        self.sensitivity_slider.setSingleStep(1)
        self.sensitivity_slider.setPageStep(1)
        self.sensitivity_slider.setValue(self.settings.sensitivity)
        self.sensitivity_slider.setToolTip("数值越高，越轻的人声也会被识别")
        b.addWidget(self.sensitivity_slider)

        hint2 = QLabel("数值越高，越轻的人声也会被捕捉；环境嘈杂时建议调低。")
        hint2.setObjectName("hintLabel")
        hint2.setWordWrap(True)
        b.addWidget(hint2)

        speed_row = QHBoxLayout()
        speed_row.setSpacing(8)
        speed_title = QLabel("播放倍速")
        speed_title.setObjectName("fieldLabel")
        self.speed_combo = ChevronComboBox()
        self.speed_combo.setMinimumWidth(150)
        self.speed_combo.addItem("自动检测（推荐）", AUTO_SPEED)
        for percent in SPEED_OPTIONS:
            text = "1× 原速" if percent == 100 else speed_label(percent)
            self.speed_combo.addItem(text, percent)
        initial_speed = AUTO_SPEED if self.settings.speed_auto else self.settings.speed_percent
        speed_index = self.speed_combo.findData(initial_speed)
        self.speed_combo.setCurrentIndex(max(0, speed_index))
        self.speed_combo.setToolTip(
            "自动检测会按语速判断约 1.5×–3× 的倍速并还原语速；1.25× 等细微差异可手动选择"
        )
        speed_row.addWidget(speed_title)
        speed_row.addStretch(1)
        speed_row.addWidget(self.speed_combo)
        b.addLayout(speed_row)

        speed_hint = QLabel(
            "默认自动检测播放倍速：WSOLA 先把声音还原到接近常速，再交给 AI。也可以手动指定，方便按自己的听感校准。"
        )
        speed_hint.setObjectName("hintLabel")
        speed_hint.setWordWrap(True)
        b.addWidget(speed_hint)
        return card

    def _build_engine_card(self) -> PanelCard:
        card = PanelCard("AI 引擎", "本地 WHISPER")
        b = card.root

        self.model_combo = ChevronComboBox()
        for key in MODEL_ORDER:
            spec = MODEL_SPECS[key]
            self.model_combo.addItem(f"{spec.title} · {spec.size_mb} MB", key)
        index = self.model_combo.findData(self.settings.model_key)
        self.model_combo.setCurrentIndex(max(0, index))
        self.model_combo.setToolTip("模型越大越准确，但需要更多显存和下载空间")
        b.addWidget(self.model_combo)

        self.model_blurb = QLabel(MODEL_SPECS[self.settings.model_key].blurb)
        self.model_blurb.setObjectName("modelBlurb")
        self.model_blurb.setWordWrap(True)
        b.addWidget(self.model_blurb)

        lang_row = QHBoxLayout()
        lang_row.setSpacing(8)
        lang_label = QLabel("识别语言")
        lang_label.setObjectName("fieldLabel")
        self.language_combo = ChevronComboBox()
        self.language_combo.setMinimumWidth(156)
        for code, text in LANGUAGES:
            self.language_combo.addItem(text, code)
        lang_index = self.language_combo.findData(self.settings.language)
        self.language_combo.setCurrentIndex(max(0, lang_index))
        lang_row.addWidget(lang_label)
        lang_row.addStretch(1)
        lang_row.addWidget(self.language_combo)
        b.addLayout(lang_row)

        self.hotword_edit = QLineEdit()
        self.hotword_edit.setObjectName("hotwordEdit")
        self.hotword_edit.setPlaceholderText("DeepSeek, LiveSub, 项目代号…")
        self.hotword_edit.setMaxLength(200)
        self.hotword_edit.setClearButtonEnabled(True)
        self.hotword_edit.setText("，".join(self.settings.hotwords))
        self.hotword_edit.setToolTip(
            "填写人名、品牌、专业术语（逗号或换行分隔，最多 24 个）。"
            "识别时作为 Whisper 热词偏置，提高专有名词拼写；下一句生效。"
        )
        b.addWidget(self.hotword_edit)
        hot_hint = QLabel(
            "专有名词 · 热词：逗号分隔，最多 24 个。边看边加，下一句生效。"
        )
        hot_hint.setObjectName("hintLabel")
        hot_hint.setWordWrap(True)
        b.addWidget(hot_hint)

        self.course_context_box = QWidget()
        course_layout = QVBoxLayout(self.course_context_box)
        course_layout.setContentsMargins(0, 2, 0, 2)
        course_layout.setSpacing(4)
        self.course_topic_label = QLabel("课程主题（可选）")
        self.course_topic_label.setObjectName("fieldLabel")
        self.course_topic_edit = QLineEdit()
        self.course_topic_edit.setObjectName("courseEdit")
        self.course_topic_edit.setPlaceholderText("例如：高等数学 · 傅里叶变换")
        self.course_topic_edit.setMaxLength(60)
        self.course_topic_edit.setClearButtonEnabled(True)
        self.course_topic_edit.setText(self.settings.course_topic)
        self.course_topic_edit.setToolTip(
            "填写课程名或当前章节（最多 60 字）。它会加入转写提示，帮助 AI 保留课堂术语和上下文。"
        )
        self.course_topic_hint = QLabel(
            "网课模式专属：提示 AI 按课堂讲解保留术语、公式读法与例子；下一句生效。"
        )
        self.course_topic_hint.setObjectName("hintLabel")
        self.course_topic_hint.setWordWrap(True)
        course_layout.addWidget(self.course_topic_label)
        course_layout.addWidget(self.course_topic_edit)
        course_layout.addWidget(self.course_topic_hint)
        self.course_context_box.setVisible(False)
        b.addWidget(self.course_context_box)

        gpu_row = QHBoxLayout()
        gpu_row.setSpacing(8)
        gpu_col = QVBoxLayout()
        gpu_col.setSpacing(1)
        gpu_title = QLabel("GPU 加速")
        gpu_title.setObjectName("fieldLabel")
        gpu_hint = QLabel("显卡不可用时自动回退 CPU")
        gpu_hint.setObjectName("hintLabel")
        gpu_col.addWidget(gpu_title)
        gpu_col.addWidget(gpu_hint)
        self.gpu_toggle = ToggleSwitch()
        self.gpu_toggle.set_checked_silent(self.settings.prefer_gpu)
        self.gpu_toggle.setToolTip("使用 NVIDIA 显卡加速识别；关闭后只用 CPU")
        gpu_row.addLayout(gpu_col)
        gpu_row.addStretch(1)
        gpu_row.addWidget(self.gpu_toggle, 0, Qt.AlignmentFlag.AlignVCenter)
        b.addLayout(gpu_row)

        self.model_detail = QLabel("正在检查模型…")
        self.model_detail.setObjectName("modelDetail")
        self.model_detail.setWordWrap(True)
        self.model_detail.setTextFormat(Qt.TextFormat.PlainText)
        b.addWidget(self.model_detail)

        self.model_progress = QProgressBar()
        self.model_progress.setRange(0, 1000)
        self.model_progress.setValue(0)
        self.model_progress.setTextVisible(False)
        self.model_progress.setFixedHeight(8)
        self.model_progress.hide()
        b.addWidget(self.model_progress)

        self.progress_label = QLabel("")
        self.progress_label.setObjectName("progressLabel")
        self.progress_label.setTextFormat(Qt.TextFormat.PlainText)
        self.progress_label.hide()
        b.addWidget(self.progress_label)

        self.model_action_button = QPushButton("加载模型")
        self.model_action_button.setObjectName("secondaryButton")
        self.model_action_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.model_action_button.setMinimumHeight(36)
        b.addWidget(self.model_action_button)

        tail = QLabel("模型保存在本机，下载一次即可离线使用。")
        tail.setObjectName("hintLabel")
        tail.setWordWrap(True)
        b.addWidget(tail)
        return card

    def _slider_row(
        self, layout: QVBoxLayout, title: str, minimum: int, maximum: int, value: int, suffix: str
    ) -> tuple[QSlider, QLabel]:
        row = QHBoxLayout()
        label = QLabel(title)
        label.setObjectName("fieldLabel")
        value_label = QLabel(f"{value}{suffix}")
        value_label.setObjectName("valueLabel")
        row.addWidget(label)
        row.addStretch(1)
        row.addWidget(value_label)
        layout.addLayout(row)
        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setRange(minimum, maximum)
        slider.setSingleStep(1)
        slider.setPageStep(max(1, (maximum - minimum) // 10))
        slider.setValue(value)
        layout.addWidget(slider)
        return slider, value_label

    def _build_overlay_card(self) -> PanelCard:
        card = PanelCard("字幕悬浮窗", "始终置顶")
        b = card.root

        show_row = QHBoxLayout()
        show_col = QVBoxLayout()
        show_col.setSpacing(1)
        show_title = QLabel("显示字幕悬浮窗")
        show_title.setObjectName("fieldLabel")
        show_hint = QLabel("透明置顶、鼠标穿透，不挡播放器操作")
        show_hint.setObjectName("hintLabel")
        show_col.addWidget(show_title)
        show_col.addWidget(show_hint)
        self.show_overlay_toggle = ToggleSwitch()
        self.show_overlay_toggle.set_checked_silent(self.settings.show_overlay)
        show_row.addLayout(show_col)
        show_row.addStretch(1)
        show_row.addWidget(self.show_overlay_toggle, 0, Qt.AlignmentFlag.AlignVCenter)
        b.addLayout(show_row)

        context_row = QHBoxLayout()
        context_col = QVBoxLayout()
        context_col.setSpacing(1)
        context_title = QLabel("显示上一句字幕")
        context_title.setObjectName("fieldLabel")
        context_hint = QLabel("多一句上下文，长对话读起来更连贯")
        context_hint.setObjectName("hintLabel")
        context_col.addWidget(context_title)
        context_col.addWidget(context_hint)
        self.overlay_context_toggle = ToggleSwitch()
        self.overlay_context_toggle.set_checked_silent(self.settings.overlay_context)
        context_row.addLayout(context_col)
        context_row.addStretch(1)
        context_row.addWidget(
            self.overlay_context_toggle, 0, Qt.AlignmentFlag.AlignVCenter
        )
        b.addLayout(context_row)

        screen_label = QLabel("字幕显示屏幕")
        screen_label.setObjectName("fieldLabel")
        b.addWidget(screen_label)
        self.screen_combo = ChevronComboBox()
        b.addWidget(self.screen_combo)

        self.position_button = QPushButton("调整字幕位置")
        self.position_button.setObjectName("secondaryButton")
        self.position_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.position_button.setMinimumHeight(36)
        self.position_button.setToolTip("拖动字幕条到视频字幕的位置，松开鼠标即保存")
        b.addWidget(self.position_button)

        self.font_slider, self.font_value = self._slider_row(
            b, "字幕字号", 20, 84, self.settings.font_size, " px"
        )
        self.opacity_slider, self.opacity_value = self._slider_row(
            b, "背景浓度", 25, 95, self.settings.opacity, "%"
        )
        self.width_slider, self.width_value = self._slider_row(
            b, "字幕最大宽度", 35, 98, self.settings.width_percent, "%"
        )

        tail = QLabel("设置会立即生效；没有新字幕时，悬浮窗会在约 7 秒后自动隐藏。")
        tail.setObjectName("hintLabel")
        tail.setWordWrap(True)
        b.addWidget(tail)
        return card

    def _build_footer(self) -> QFrame:
        footer = QFrame()
        footer.setObjectName("statusBar")
        row = QHBoxLayout(footer)
        row.setContentsMargins(2, 2, 2, 0)
        row.setSpacing(12)
        self.status_text = QLabel("")
        self.status_text.setObjectName("statusBarText")
        self.status_text.setTextFormat(Qt.TextFormat.PlainText)
        self.status_text.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.footer_hotkey = QLabel("Ctrl+Alt+S 开始 / 停止  ·  Ctrl+Alt+P 移动字幕")
        self.footer_hotkey.setObjectName("shortcutHint")
        self.footer_hotkey.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(self.status_text, 1)
        row.addWidget(self.footer_hotkey, 0)
        return footer

    # ------------------------------------------------------------------ wiring
    def _connect_engine(self) -> None:
        e = self.engine
        e.state_changed.connect(self._on_state_changed)
        e.status_message.connect(self._set_status)
        e.level_changed.connect(self.audio_panel.set_level)
        e.device_ready.connect(self._on_device_ready)
        e.speed_detected.connect(self._on_speed_detected)
        e.partial_text.connect(self._on_partial_text)
        e.final_text.connect(self._on_final_text)
        e.capture_error.connect(self._on_capture_error)
        e.stopped.connect(self._on_stopped)

        e.model_download_started.connect(self._on_model_download_started)
        e.model_progress.connect(self._on_model_progress)
        e.model_download_finished.connect(self._on_model_download_finished)
        e.model_download_failed.connect(self._on_model_download_failed)
        e.model_download_cancelled.connect(self._on_model_download_cancelled)
        e.model_load_started.connect(self._on_model_load_started)
        e.model_loaded.connect(self._on_model_loaded)
        e.model_load_failed.connect(self._on_model_load_failed)
        e.model_needs_download.connect(self._on_model_needs_download)

    def _connect_ui(self) -> None:
        self.audio_panel.start_button.clicked.connect(self._toggle_listening)
        self.refresh_devices_button.clicked.connect(self._on_refresh_devices_clicked)
        self.device_combo.currentIndexChanged.connect(self._on_device_changed)
        self.sensitivity_slider.valueChanged.connect(self._on_sensitivity_changed)
        self.speed_combo.currentIndexChanged.connect(self._on_speed_changed)
        self.model_combo.currentIndexChanged.connect(self._on_model_combo_changed)
        self.language_combo.currentIndexChanged.connect(self._on_language_changed)
        self.hotword_edit.editingFinished.connect(self._on_hotwords_changed)
        self.course_mode_toggle.toggled.connect(self._on_course_mode_toggled)
        self.course_topic_edit.editingFinished.connect(self._on_course_topic_changed)
        self.gpu_toggle.toggled.connect(self._on_gpu_toggled)
        self.model_action_button.clicked.connect(self._on_model_action_clicked)
        self.show_overlay_toggle.toggled.connect(self._on_show_overlay_toggled)
        self.overlay_context_toggle.toggled.connect(self._on_overlay_context_toggled)
        self.position_button.clicked.connect(self._toggle_positioning)
        self.screen_combo.currentIndexChanged.connect(self._on_screen_changed)
        self.font_slider.valueChanged.connect(self._on_style_control_changed)
        self.opacity_slider.valueChanged.connect(self._on_style_control_changed)
        self.width_slider.valueChanged.connect(self._on_style_control_changed)

    # ------------------------------------------------------------------ helpers
    def _save(self) -> None:
        self.settings = self.settings.sanitized()
        save_settings(self.settings)

    def _set_status(self, text: str, tone: str = "idle") -> None:
        full = str(text or "")
        self.status_text.setToolTip(full)
        compact = self.fontMetrics().elidedText(full, Qt.TextElideMode.ElideRight, 760)
        self.status_text.setText(compact)
        self.status_text.setProperty("tone", tone if tone in ("ok", "warn", "error") else "idle")
        repolish(self.status_text)

    def _recording_busy(self) -> bool:
        return self._state in ("starting", "listening", "stopping")

    def _model_busy(self) -> bool:
        return self._model_phase in ("download", "loading")

    def _update_status_pill(self) -> None:
        if self._state == "listening":
            self.status_pill.set_status("正在配字幕", "live")
        elif self._state == "starting":
            self.status_pill.set_status("正在启动", "info")
        elif self._state == "stopping":
            self.status_pill.set_status("正在收尾", "info")
        elif self._model_phase == "download":
            self.status_pill.set_status("正在下载模型", "info")
        elif self._model_phase == "loading":
            self.status_pill.set_status("正在加载模型", "info")
        elif self._model_phase == "ready":
            self.status_pill.set_status("模型就绪", "ok")
        elif self._model_phase == "error":
            self.status_pill.set_status("模型加载失败", "error")
        else:
            self.status_pill.set_status("需要下载模型", "warn")

    def _sync_controls(self) -> None:
        busy = self._recording_busy()
        model_busy = self._model_busy()
        can_edit_model = (not busy) and (not model_busy)

        self.device_combo.setEnabled((not busy) and bool(self._devices))
        self.refresh_devices_button.setEnabled((not busy) and self._state == "idle")
        self.sensitivity_slider.setEnabled(True)
        self.speed_combo.setEnabled(not busy)

        self.model_combo.setEnabled(can_edit_model)
        self.language_combo.setEnabled(can_edit_model)
        self.gpu_toggle.setEnabled(can_edit_model)
        self.course_mode_toggle.setEnabled(not busy)
        self.course_topic_edit.setEnabled((not busy) and self.settings.course_mode)

        self._sync_start_button()
        self._sync_model_action_button()
        self._update_overlay_controls()

    def _sync_start_button(self) -> None:
        button = self.audio_panel.start_button
        if self._state == "starting":
            self.audio_panel.set_button("正在启动…", False, True)
        elif self._state == "listening":
            self.audio_panel.set_button("停止配字幕", True, True)
        elif self._state == "stopping":
            self.audio_panel.set_button("正在收尾…", False, True)
        elif self._model_phase in ("download", "loading"):
            if self._start_after_model:
                text = "模型就绪后自动开始…"
            elif self._model_phase == "download":
                text = "模型下载中…"
            else:
                text = "模型加载中…"
            self.audio_panel.set_button(text, False, False)
        else:
            self.audio_panel.set_button(
                "开始网课精听" if self.settings.course_mode else "开始配字幕", True, False
            )

    def _sync_model_action_button(self) -> None:
        button = self.model_action_button
        phase = self._model_phase
        key = self.settings.model_key
        disk_ready = model_ready_safe(key)
        if phase == "download":
            button.setText("取消下载")
            button.setEnabled(True)
        elif phase == "loading":
            button.setText("加载中…")
            button.setEnabled(False)
        elif phase == "ready":
            button.setText("模型已就绪")
            button.setEnabled(False)
        elif phase == "error":
            button.setText("重试加载" if disk_ready else "重试下载")
            button.setEnabled(True)
        else:
            button.setText("加载模型" if disk_ready else "下载并加载模型")
            button.setEnabled(True)

    def _update_overlay_controls(self) -> None:
        enabled = bool(self.settings.show_overlay)
        self.position_button.setEnabled(enabled)
        self.overlay_context_toggle.setEnabled(enabled)
        self.screen_combo.setEnabled(enabled and self.screen_combo.count() > 0)
        if self.overlay.positioning:
            self.position_button.setText("完成定位")
        else:
            self.position_button.setText("调整字幕位置")

    def _update_model_panel(self) -> None:
        key = self.settings.model_key
        spec = MODEL_SPECS.get(key)
        if spec is None:
            return
        phase = self._model_phase
        self.model_blurb.setText(spec.blurb)
        self.model_detail.setToolTip("")
        if phase == "download":
            self.model_detail.setText("正在下载模型文件…")
        elif phase == "loading":
            self.model_detail.setText("正在加载模型到显存 / 内存…")
        elif phase == "ready":
            self.model_detail.setText(f"已就绪 · {self._loaded_device or '本地模型'}")
            if self._loaded_note:
                self.model_detail.setToolTip(self._loaded_note)
        elif phase == "error":
            self.model_detail.setText(self._model_error or "模型准备失败")
            self.model_detail.setToolTip(self._model_error)
        else:
            if model_ready_safe(key):
                self.model_detail.setText("模型文件已在本机 · 点击下方按钮加载")
            else:
                self.model_detail.setText(f"尚未下载 · 约 {spec.size_mb} MB")

        downloading = phase == "download"
        self.model_progress.setVisible(downloading)
        self.progress_label.setVisible(downloading)
        if not downloading:
            self.progress_label.clear()
        if downloading:
            self.model_progress.setValue(int(max(0.0, min(1.0, self._model_progress_value)) * 1000))
        self._sync_model_action_button()

    # ------------------------------------------------------------------- devices
    def _load_devices(self, announce: bool = False) -> bool:
        error = ""
        try:
            devices = list_loopback_devices()
        except AudioDeviceError as exc:
            devices = []
            error = str(exc)
        self._devices = devices
        self.device_combo.blockSignals(True)
        self.device_combo.clear()
        if not devices:
            self.device_combo.addItem("没有检测到音频输出设备", "")
            self.device_combo.setEnabled(False)
            self.device_combo.blockSignals(False)
            self._sync_controls()
            if announce:
                self._set_status(error or "没有检测到可用的音频输出设备", "error")
            return False

        for i, device in enumerate(devices):
            self.device_combo.addItem(device.label, device.id)
            self.device_combo.setItemData(i, device.label, Qt.ItemDataRole.ToolTipRole)
        id_index = next(
            (
                i
                for i, device in enumerate(devices)
                if self.settings.device_id and device.id == self.settings.device_id
            ),
            None,
        )
        name_index = next(
            (
                i
                for i, device in enumerate(devices)
                if self.settings.device_name and device.name == self.settings.device_name
            ),
            None,
        )
        target = id_index if id_index is not None else (name_index if name_index is not None else 0)
        self.device_combo.setCurrentIndex(target)
        self.device_combo.setEnabled(not self._recording_busy())
        self.device_combo.setToolTip(devices[target].label)
        self.device_combo.blockSignals(False)

        selected = devices[target]
        self.settings.device_id = selected.id
        self.settings.device_name = selected.name
        self._save()
        if announce:
            self._set_status(f"已刷新声音来源，找到 {len(devices)} 个音频输出设备", "ok")
        self._sync_controls()
        return True

    def _selected_device(self) -> Optional[LoopbackDevice]:
        data = self.device_combo.currentData()
        for device in self._devices:
            if device.id == data:
                return device
        return None

    def _on_device_changed(self, _index: int) -> None:
        if self._recording_busy():
            return
        device = self._selected_device()
        if device is None:
            return
        self.settings.device_id = device.id
        self.settings.device_name = device.name
        self.device_combo.setToolTip(device.label)
        self._save()
        self._set_status(f"声音来源已切换为「{device.name}」", "info")

    def _on_refresh_devices_clicked(self) -> None:
        if self._recording_busy():
            return
        self._load_devices(announce=True)

    def _on_sensitivity_changed(self, value: int) -> None:
        self.settings.sensitivity = int(value)
        self.sensitivity_value.setText(f"{int(value)} / 10")
        self._save()

    def _on_speed_changed(self, _index: int) -> None:
        if self._recording_busy():
            return
        value = self.speed_combo.currentData()
        if not isinstance(value, int) or (
            value != AUTO_SPEED and value not in SPEED_OPTIONS
        ):
            return
        self._detected_speed_percent = None
        if value == AUTO_SPEED:
            self.settings.speed_auto = True
        else:
            self.settings.speed_auto = False
            self.settings.speed_percent = int(value)
        self._save()
        self.audio_panel.set_speed(
            AUTO_SPEED if self.settings.speed_auto else self.settings.speed_percent
        )
        if self.settings.speed_auto:
            self._set_status(
                "播放倍速已设为自动检测：开始时按语速判断并还原，播完自动生效",
                "info",
            )
        elif self.settings.speed_percent > 100:
            self._set_status(
                f"播放倍速已设为 {speed_label(self.settings.speed_percent)}，开始配字幕后启用 WSOLA 语速还原",
                "info",
            )
        else:
            self._set_status("播放倍速已设为原速，倍速适配关闭", "info")

    # ------------------------------------------------------------------- models
    def _initial_model_check(self) -> None:
        key = self.settings.model_key
        spec = MODEL_SPECS[key]
        if model_ready_safe(key):
            self._begin_model_request(auto_download=False, announce=True)
        else:
            self._begin_model_request(auto_download=False, announce=False)
            self._set_status(
                f"首次使用：先下载语音模型「{spec.title}」（约 {spec.size_mb} MB），之后即可离线配字幕",
                "warn",
            )

    def _begin_model_request(self, auto_download: bool, announce: bool = True) -> int:
        key = self.settings.model_key
        spec = MODEL_SPECS.get(key)
        if spec is None:
            return -1
        disk_ready = model_ready_safe(key)
        token = self.engine.prepare_model(
            key,
            self.settings.language,
            self.settings.prefer_gpu,
            auto_download=bool(auto_download and not disk_ready),
        )
        self._model_token = token
        self._model_target_key = key
        self._model_error = ""
        self._loaded_device = ""
        self._loaded_note = ""
        if token < 0:
            self._model_phase = "error"
            self._model_error = "模型选择有误"
        elif disk_ready:
            self._model_phase = "loading"
            if announce:
                self._set_status(f"正在加载语音模型「{spec.title}」…", "info")
        elif auto_download:
            self._model_phase = "download"
            self._model_progress_value = 0.0
            if announce:
                self._set_status(
                    f"正在下载语音模型「{spec.title}」（{spec.size_mb} MB）…", "info"
                )
        else:
            self._model_phase = "missing"
        self._update_model_panel()
        self._sync_controls()
        self._update_status_pill()
        return token

    def _on_model_combo_changed(self, _index: int) -> None:
        if self._recording_busy():
            return
        key = self.model_combo.currentData()
        if not isinstance(key, str) or key not in MODEL_SPECS:
            return
        if key == self.settings.model_key and self._model_phase in ("download", "loading"):
            return
        self.settings.model_key = key
        self._save()
        self._start_after_model = False
        spec = MODEL_SPECS[key]
        self.model_blurb.setText(spec.blurb)
        if model_ready_safe(key):
            self._begin_model_request(auto_download=False, announce=True)
        else:
            self._begin_model_request(auto_download=False, announce=False)
            self._set_status(
                f"「{spec.title}」尚未下载（约 {spec.size_mb} MB），点击「下载并加载模型」获取",
                "warn",
            )

    def _on_language_changed(self, _index: int) -> None:
        lang = self.language_combo.currentData()
        if not isinstance(lang, str) or lang not in LANGUAGE_LABELS:
            return
        self.settings.language = lang
        self._save()
        self.engine.set_language(lang)
        self._set_status(f"识别语言已切换为「{LANGUAGE_LABELS[lang]}」", "info")

    def _on_hotwords_changed(self) -> None:
        terms = parse_hotwords(self.hotword_edit.text())
        normalized = "，".join(terms)
        if normalized != self.hotword_edit.text():
            self.hotword_edit.setText(normalized)
        if terms == self.settings.hotwords:
            return
        self.settings.hotwords = terms
        self.engine.set_hotwords(terms)
        self._save()
        self._sync_course_notes_context()
        if terms:
            preview = "、".join(terms[:4]) + ("…" if len(terms) > 4 else "")
            self._set_status(
                f"专有名词热词已更新（{len(terms)} 个）：{preview}，下一句识别生效",
                "info",
            )
        else:
            self._set_status("专有名词热词表已清空", "info")

    # --------------------------------------------------------------- course mode
    def _sync_course_notes_context(self) -> None:
        self.history.set_notes_context(
            "LiveSub 网课笔记", self.settings.course_topic, self.settings.hotwords
        )

    def _update_course_badge(self) -> None:
        active = bool(self.settings.course_mode)
        self.course_badge.setProperty("active", active)
        self.course_title.setProperty("active", active)
        repolish(self.course_badge)
        repolish(self.course_title)
        self.course_sub.setText("倍速精听 · 已开启" if active else "倍速精听")
        self.tagline.setText(
            "网课精听：倍速不漏重点，课后一键整理笔记"
            if active
            else "让电脑里正在播放的一切，都长出字幕"
        )

    def _apply_course_ui(self) -> None:
        active = bool(self.settings.course_mode)
        self.course_mode_toggle.blockSignals(True)
        self.course_mode_toggle.set_checked_silent(active)
        self.course_mode_toggle.blockSignals(False)
        self.course_context_box.setVisible(active)
        self.course_topic_edit.setText(self.settings.course_topic)
        self.stage.set_course_mode(active)
        self.history.set_course_mode(active)
        self._sync_course_notes_context()
        self._update_course_badge()

    def _on_course_mode_toggled(self, checked: bool) -> None:
        if self._recording_busy():
            self.course_mode_toggle.blockSignals(True)
            self.course_mode_toggle.set_checked_silent(not bool(checked))
            self.course_mode_toggle.blockSignals(False)
            self._set_status("正在配字幕时不能切换网课模式，请先停止", "warn")
            return
        self.settings.course_mode = bool(checked)
        if checked:
            self.settings.speed_auto = True
            self.settings.overlay_context = True
            if self.settings.language == "auto":
                self.settings.language = "zh"
            self.engine.set_language(self.settings.language)
            self._detected_speed_percent = None
            self.speed_combo.blockSignals(True)
            index = self.speed_combo.findData(AUTO_SPEED)
            if index >= 0:
                self.speed_combo.setCurrentIndex(index)
            self.speed_combo.blockSignals(False)
            self.overlay_context_toggle.blockSignals(True)
            self.overlay_context_toggle.set_checked_silent(True)
            self.overlay_context_toggle.blockSignals(False)
            self.overlay.set_context_enabled(True)
            lang_index = self.language_combo.findData(self.settings.language)
            if lang_index >= 0:
                self.language_combo.blockSignals(True)
                self.language_combo.setCurrentIndex(lang_index)
                self.language_combo.blockSignals(False)
            self.audio_panel.set_speed(AUTO_SPEED)
        else:
            self.audio_panel.set_speed(
                AUTO_SPEED if self.settings.speed_auto else self.settings.speed_percent
            )
        self.engine.set_course_mode(self.settings.course_mode, self.settings.course_topic)
        self._save()
        self._apply_course_ui()
        self._sync_controls()
        if checked:
            topic_note = (
                f"；课程主题「{self.settings.course_topic}」"
                if self.settings.course_topic
                else ""
            )
            self._set_status(
                "网课模式已开启：自动检测倍速 + 显示上一句 + 课堂提示词"
                f"{topic_note}；结束后可导出课堂笔记",
                "ok",
            )
        else:
            self._set_status("网课模式已关闭，字幕与导出保持普通模式", "info")

    def _on_course_topic_changed(self) -> None:
        topic = " ".join(self.course_topic_edit.text().split())[:60]
        if topic != self.course_topic_edit.text():
            self.course_topic_edit.setText(topic)
        if topic == self.settings.course_topic:
            return
        self.settings.course_topic = topic
        self.engine.set_course_mode(self.settings.course_mode, topic)
        self._sync_course_notes_context()
        self._save()
        if topic:
            self._set_status(
                f"课程主题已设为「{topic}」，会用于后续课堂识别的上下文提示", "info"
            )
        else:
            self._set_status("已清除课程主题", "info")

    def _on_gpu_toggled(self, checked: bool) -> None:
        if self._recording_busy():
            return
        self.settings.prefer_gpu = bool(checked)
        self._save()
        key = self.settings.model_key
        if model_ready_safe(key) and self._model_phase not in ("download", "loading"):
            self._set_status("正在切换推理设备并重新加载模型…", "info")
            self._begin_model_request(auto_download=False, announce=False)
        else:
            self._set_status("GPU 加速设置已保存，加载模型时生效", "info")

    def _on_model_action_clicked(self) -> None:
        phase = self._model_phase
        if phase == "download":
            self.engine.cancel_download()
            self.model_action_button.setEnabled(False)
            self.model_action_button.setText("正在取消…")
            self._set_status("正在取消模型下载…", "info")
            return
        if phase in ("download", "loading"):
            return
        self._start_after_model = False
        auto = not model_ready_safe(self.settings.model_key)
        self._begin_model_request(auto_download=auto, announce=True)

    def _on_model_download_started(self, token: int, _key: str) -> None:
        if token != self._model_token:
            return
        self._model_phase = "download"
        self._model_progress_value = 0.0
        self.progress_label.setText("正在连接下载镜像…")
        self._update_model_panel()
        self._update_status_pill()
        self._sync_controls()

    def _on_model_progress(
        self, token: int, downloaded: int, total: int, filename: str, speed: float
    ) -> None:
        if token != self._model_token or self._model_phase != "download":
            return
        if total <= 0:
            return
        fraction = max(0.0, min(1.0, downloaded / float(total)))
        self._model_progress_value = fraction
        self.model_progress.setValue(int(fraction * 1000))
        parts = [
            f"下载中 {int(fraction * 100)}%",
            f"{downloaded / 1048576:.0f} / {total / 1048576:.0f} MB",
        ]
        speed_text = _format_speed(speed)
        if speed_text:
            parts.append(speed_text)
        self.progress_label.setText(" · ".join(parts))
        self.progress_label.setToolTip(filename)

    def _on_model_download_finished(self, token: int, _key: str) -> None:
        if token != self._model_token:
            return
        self._model_phase = "loading"
        self._model_progress_value = 1.0
        self._update_model_panel()
        self._update_status_pill()
        self._sync_controls()
        self._set_status("模型下载完成，正在加载…", "info")

    def _on_model_download_failed(self, token: int, _key: str, message: str) -> None:
        if token != self._model_token:
            return
        self._model_phase = "error"
        self._model_error = f"模型下载失败：{message}"
        self._start_after_model = False
        self._update_model_panel()
        self._update_status_pill()
        self._sync_controls()
        self._set_status(f"模型下载失败：{message}", "error")

    def _on_model_download_cancelled(self, token: int, _key: str) -> None:
        if token != self._model_token:
            return
        self._model_phase = "missing"
        self._model_error = ""
        self._start_after_model = False
        self._update_model_panel()
        self._update_status_pill()
        self._sync_controls()
        self._set_status("已取消模型下载，需要时可以继续", "idle")

    def _on_model_load_started(self, token: int, _key: str) -> None:
        if token != self._model_token:
            return
        self._model_phase = "loading"
        self._update_model_panel()
        self._update_status_pill()
        self._sync_controls()
        self._set_status("正在加载语音模型…", "info")

    def _on_model_loaded(self, token: int, _key: str, device: str, note: str) -> None:
        if token != self._model_token:
            return
        self._model_phase = "ready"
        self._model_error = ""
        self._loaded_device = device or ""
        self._loaded_note = note or ""
        self._model_progress_value = 0.0
        self._update_model_panel()
        self._update_status_pill()
        self._sync_controls()
        if note:
            self._set_status(f"模型已就绪，但 GPU 未能启用，已回退到 CPU：{note}", "warn")
        else:
            label = device or "本地模型"
            self._set_status(f"语音模型已就绪（{label}），可以开始配字幕", "ok")
        if self._start_after_model:
            self._start_after_model = False
            QTimer.singleShot(0, self._start_listening)

    def _on_model_load_failed(self, token: int, _key: str, message: str) -> None:
        if token != self._model_token:
            return
        self._model_phase = "error"
        self._model_error = f"模型加载失败：{message}"
        self._start_after_model = False
        self._update_model_panel()
        self._update_status_pill()
        self._sync_controls()
        self._set_status(f"模型加载失败：{message}", "error")

    def _on_model_needs_download(self, token: int, _key: str) -> None:
        if token != self._model_token:
            return
        if self._model_phase in ("download", "loading", "ready"):
            return
        self._model_phase = "missing"
        self._update_model_panel()
        self._update_status_pill()
        self._sync_controls()

    # ------------------------------------------------------------------- capture
    def _toggle_listening(self) -> None:
        if self._state in ("starting", "listening"):
            self._stop_listening()
        elif self._state == "idle":
            self._start_listening()

    def _model_usable(self) -> bool:
        key = self.settings.model_key
        return (
            self._model_phase == "ready"
            and self.engine.loaded_key == key
            and bool(self.engine.transcriber.loaded)
        )

    def _start_listening(self) -> None:
        if self._state != "idle":
            return
        if self.overlay.positioning:
            self.overlay.set_positioning(False)

        if self._model_busy():
            if not self._start_after_model:
                self._start_after_model = True
                self._set_status("模型准备好后会自动开始配字幕", "info")
            self._sync_controls()
            return

        if not self._model_usable():
            self._start_after_model = True
            key = self.settings.model_key
            spec = MODEL_SPECS[key]
            auto = not model_ready_safe(key)
            self._begin_model_request(auto_download=auto, announce=False)
            if self._model_phase == "download":
                self._set_status(
                    f"先下载「{spec.title}」（{spec.size_mb} MB），完成后会自动开始配字幕",
                    "info",
                )
            else:
                self._set_status("模型加载完成后会自动开始配字幕", "info")
            self._sync_controls()
            return

        device = self._selected_device()
        if device is None:
            self._set_status("没有检测到可用的音频输出设备，请连接耳机或扬声器后刷新", "error")
            return

        self._capture_error_text = ""
        self._session_seconds = 0
        self._detected_speed_percent = None
        self.audio_panel.set_speed(
            AUTO_SPEED if self.settings.speed_auto else self.settings.speed_percent
        )
        self.audio_panel.set_elapsed(0)
        self.audio_panel.waveform.clear()
        self.stage.set_listening()
        self.overlay.set_session_active(True)
        if self.settings.course_mode:
            self._set_status(
                f"网课模式 · 正在准备聆听「{device.name}」（自动倍速 / 课堂提示）…",
                "info",
            )
        else:
            self._set_status(f"正在启动字幕 · 准备聆听「{device.name}」…", "info")
        ok = self.engine.start_listening(
            device.id,
            device.name,
            self.settings.sensitivity,
            AUTO_SPEED if self.settings.speed_auto else self.settings.speed_percent,
        )
        if not ok:
            self.stage.set_idle()
            self.overlay.set_session_active(False)
            self.audio_panel.set_recording(False)
            self._set_status("语音模型尚未就绪，请稍等片刻再开始", "warn")
            self._sync_controls()
            return
        self._session_timer.start()

    def _stop_listening(self) -> None:
        if self._state in ("starting", "listening"):
            self._set_status("正在收尾，保留最后一句字幕…", "info")
            self.engine.stop_listening()

    def _on_session_tick(self) -> None:
        if self._state == "listening":
            self._session_seconds += 1
            self.audio_panel.set_elapsed(self._session_seconds)

    def _on_state_changed(self, state: str) -> None:
        self._state = state
        if state == "starting":
            self.audio_panel.set_recording(True)
        elif state == "listening":
            self._session_timer.start()
        else:
            if state == "idle":
                self._session_timer.stop()
            self.audio_panel.set_recording(state != "idle")
        self._update_status_pill()
        self._sync_controls()

    def _on_device_ready(self, device_id: str, device_name: str, warning: str) -> None:
        if device_id:
            index = self.device_combo.findData(device_id)
            if index >= 0 and index != self.device_combo.currentIndex():
                self.device_combo.blockSignals(True)
                self.device_combo.setCurrentIndex(index)
                self.device_combo.blockSignals(False)
                device = self._selected_device()
                if device is not None:
                    self.settings.device_id = device.id
                    self.settings.device_name = device.name
                    self._save()
        self.device_combo.setToolTip(device_name)
        if self.settings.speed_auto:
            if self._detected_speed_percent:
                speed_suffix = (
                    f" · 自动倍速适配 {speed_label(self._detected_speed_percent)}"
                )
            else:
                speed_suffix = " · 自动检测播放倍速"
        elif self.settings.speed_percent > 100:
            speed_suffix = f" · 倍速适配 {speed_label(self.settings.speed_percent)}"
        else:
            speed_suffix = ""
        prefix = "网课模式 · 正在配字幕" if self.settings.course_mode else "正在配字幕"
        if warning:
            self._set_status(f"{warning}，已开始配字幕{speed_suffix}", "warn")
        else:
            self._set_status(
                f"{prefix} · 正在聆听「{device_name}」{speed_suffix}", "ok"
            )

    def _on_speed_detected(self, percent: int, confidence: float, syllable_hz: float) -> None:
        if percent <= 100 or not self._recording_busy():
            return
        self._detected_speed_percent = int(percent)
        self.audio_panel.set_speed(int(percent))
        if self.settings.course_mode:
            self.stage.hint.setText(
                f"自动检测到约 {speed_label(percent)} 倍速，已还原语速；继续听讲，术语与重点会自动记录。"
            )
        else:
            self.stage.hint.setText(
                f"自动检测到约 {speed_label(percent)} 倍速，已还原语速再识别。"
            )
        self._set_status(
            f"自动检测到 {speed_label(percent)} 倍速 · 已启用 WSOLA 语速还原（语速 {syllable_hz:.1f} 音节/秒）",
            "ok",
        )

    def _on_partial_text(self, _uid: int, text: str, start: float, _end: float) -> None:
        text = text.strip()
        if not text:
            return
        self.stage.set_partial(text, start)
        if not self.overlay.positioning:
            self.overlay.set_partial(text)

    def _on_final_text(
        self, _uid: int, text: str, language: str, start: float, end: float
    ) -> None:
        text = text.strip()
        if not text:
            return
        previous = ""
        if self.settings.overlay_context and self.history.entries:
            previous = self.history.entries[-1][2]
        self.stage.set_final(text, start)
        self.history.append_entry(start, end, text, language)
        if not self.overlay.positioning:
            self.overlay.set_final(text, previous)

    def _on_capture_error(self, message: str) -> None:
        self._capture_error_text = message
        self.stage.set_idle()
        self.audio_panel.set_recording(False)
        self.overlay.set_session_active(False)
        self._set_status(message, "error")

    def _on_stopped(self) -> None:
        self._session_timer.stop()
        self._start_after_model = False
        self._detected_speed_percent = None
        self.audio_panel.set_speed(
            AUTO_SPEED if self.settings.speed_auto else self.settings.speed_percent
        )
        self.stage.set_idle()
        self.overlay.set_session_active(False)
        self.audio_panel.set_recording(False)
        self.audio_panel.set_elapsed(self._session_seconds)
        self._state = "idle"
        self._update_status_pill()
        self._sync_controls()
        if self._capture_error_text:
            self._set_status(self._capture_error_text, "error")
            self._capture_error_text = ""
            return
        count = len(self.history.entries)
        if count:
            if self.settings.course_mode:
                self._set_status(
                    f"网课结束 · 共记录 {count} 条，可在左下角导出课堂笔记或 SRT",
                    "ok",
                )
            else:
                self._set_status(f"已停止 · 共记录 {count} 条字幕，可在左下角导出 SRT", "ok")
        else:
            self._set_status("已停止 · 这次没有识别到语音", "idle")

    # ------------------------------------------------------------------- overlay
    def _load_screens(self) -> None:
        screens = QGuiApplication.screens()
        primary = QGuiApplication.primaryScreen()
        target_index = 0
        wanted = self.settings.overlay_screen
        if not wanted and primary is not None:
            wanted = primary.name()
        self.screen_combo.blockSignals(True)
        self.screen_combo.clear()
        for i, screen in enumerate(screens):
            geo = screen.geometry()
            prefix = "主屏 · " if screen is primary else ""
            self.screen_combo.addItem(
                f"{prefix}{screen.name()} · {geo.width()}×{geo.height()}", screen.name()
            )
            if screen.name() == wanted:
                target_index = i
        if self.screen_combo.count() == 0:
            self.screen_combo.addItem("未检测到显示器", "")
        else:
            self.screen_combo.setCurrentIndex(target_index)
        self.screen_combo.blockSignals(False)
        chosen = self.screen_combo.currentData()
        if chosen and chosen != self.settings.overlay_screen:
            self.settings.overlay_screen = chosen
            self._save()
            self.overlay.set_screen(chosen)

    def _on_screen_changed(self, _index: int) -> None:
        name = self.screen_combo.currentData()
        if not isinstance(name, str) or not name:
            return
        self.settings.overlay_screen = name
        self._save()
        self.overlay.set_screen(name)
        self._set_status("字幕显示屏幕已切换", "info")

    def _on_show_overlay_toggled(self, checked: bool) -> None:
        self.settings.show_overlay = bool(checked)
        self._save()
        self.overlay.set_overlay_enabled(bool(checked))
        self._update_overlay_controls()
        self._set_status("字幕悬浮窗已开启" if checked else "字幕悬浮窗已关闭", "info")

    def _on_overlay_context_toggled(self, checked: bool) -> None:
        self.settings.overlay_context = bool(checked)
        self._save()
        self.overlay.set_context_enabled(bool(checked))
        self._set_status(
            "字幕悬浮窗将同时显示上一句" if checked else "字幕悬浮窗只显示当前一句",
            "info",
        )

    def _toggle_positioning(self) -> None:
        if not self.settings.show_overlay:
            self.show_overlay_toggle.setChecked(True)
        self.overlay.set_positioning(not self.overlay.positioning)

    def _on_overlay_positioning_changed(self, active: bool) -> None:
        self._update_overlay_controls()
        if active:
            self._set_status("拖动字幕条到视频字幕的位置，松开鼠标即保存", "info")
        else:
            self._set_status("字幕位置已保存", "ok")

    def _on_overlay_anchor_changed(self, x: float, y: float, screen_name: str) -> None:
        self.settings.overlay_x = max(0.0, min(1.0, float(x)))
        self.settings.overlay_y = max(0.0, min(1.0, float(y)))
        if screen_name:
            self.settings.overlay_screen = screen_name
            self.screen_combo.blockSignals(True)
            index = self.screen_combo.findData(screen_name)
            if index >= 0:
                self.screen_combo.setCurrentIndex(index)
            self.screen_combo.blockSignals(False)
        self._save()
        self._set_status("字幕悬浮窗位置已保存", "ok")

    def _on_style_control_changed(self, _value: int) -> None:
        font_size = int(self.font_slider.value())
        opacity = int(self.opacity_slider.value())
        width_percent = int(self.width_slider.value())
        self.settings.font_size = font_size
        self.settings.opacity = opacity
        self.settings.width_percent = width_percent
        self.font_value.setText(f"{font_size} px")
        self.opacity_value.setText(f"{opacity}%")
        self.width_value.setText(f"{width_percent}%")
        self.overlay.apply_style(font_size, opacity, width_percent)
        self._save()

    # ------------------------------------------------------------------- hotkeys
    def _register_hotkeys(self) -> None:
        if not IS_WINDOWS or self._hotkeys_registered:
            return
        hwnd = int(self.winId())
        self._hotkey_start_ok = bool(
            _user32.RegisterHotKey(
                hwnd,
                HOTKEY_START_ID,
                MOD_CONTROL | MOD_ALT | MOD_NOREPEAT,
                ord("S"),
            )
        )
        self._hotkey_position_ok = bool(
            _user32.RegisterHotKey(
                hwnd,
                HOTKEY_POSITION_ID,
                MOD_CONTROL | MOD_ALT | MOD_NOREPEAT,
                ord("P"),
            )
        )
        self._hotkeys_registered = self._hotkey_start_ok or self._hotkey_position_ok
        parts: list[str] = []
        if self._hotkey_start_ok:
            parts.append("Ctrl+Alt+S 开始 / 停止")
        if self._hotkey_position_ok:
            parts.append("Ctrl+Alt+P 移动字幕")
        if parts:
            self.footer_hotkey.setText("  ·  ".join(parts))
        else:
            self.footer_hotkey.setText("快捷键已被其他程序占用")

    def _unregister_hotkeys(self) -> None:
        if not IS_WINDOWS or not self._hotkeys_registered:
            return
        hwnd = int(self.winId())
        if self._hotkey_start_ok:
            _user32.UnregisterHotKey(hwnd, HOTKEY_START_ID)
        if self._hotkey_position_ok:
            _user32.UnregisterHotKey(hwnd, HOTKEY_POSITION_ID)
        self._hotkeys_registered = False
        self._hotkey_start_ok = False
        self._hotkey_position_ok = False

    def _apply_dark_titlebar(self) -> None:
        if not IS_WINDOWS or self._titlebar_applied:
            return
        try:
            dwmapi = ctypes.WinDLL("dwmapi")
            dwmapi.DwmSetWindowAttribute.argtypes = [
                wintypes.HWND,
                wintypes.DWORD,
                ctypes.c_void_p,
                wintypes.DWORD,
            ]
            dwmapi.DwmSetWindowAttribute.restype = ctypes.c_long
            value = ctypes.c_int(1)
            dwmapi.DwmSetWindowAttribute(
                int(self.winId()), 20, ctypes.byref(value), ctypes.sizeof(value)
            )
            self._titlebar_applied = True
        except Exception:
            pass

    def nativeEvent(self, event_type, message):  # noqa: N802 - Qt API
        if IS_WINDOWS and self._hotkeys_registered:
            try:
                msg = wintypes.MSG.from_address(int(message))
                if msg.message == WM_HOTKEY:
                    if msg.wParam == HOTKEY_START_ID:
                        self._toggle_listening()
                        return True, 0
                    if msg.wParam == HOTKEY_POSITION_ID:
                        self._toggle_positioning()
                        return True, 0
            except Exception:
                pass
        return False, 0

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        if not self._hotkeys_registered:
            QTimer.singleShot(0, self._register_hotkeys)
        QTimer.singleShot(0, self._apply_dark_titlebar)

    def closeEvent(self, event) -> None:  # noqa: N802
        self._session_timer.stop()
        self._unregister_hotkeys()
        self._save()
        try:
            self.overlay.close()
        finally:
            self.engine.shutdown()
        super().closeEvent(event)
        event.accept()


def model_ready_safe(model_key: str) -> bool:
    try:
        from .transcriber import model_ready

        return bool(model_ready(model_key))
    except Exception:
        return False
