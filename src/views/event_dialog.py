"""일정 추가/수정 다이얼로그"""
from datetime import date, time
from typing import List, Optional

from PySide6.QtCore import Qt, QDate, QTime
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout,
    QLabel, QLineEdit, QTextEdit, QPushButton,
    QCheckBox, QTimeEdit, QDateEdit, QWidget, QMessageBox,
    QComboBox, QFrame,
)

from src.models.event import Event
from src.views.styles import EVENT_COLORS, COLORS


class EventDialog(QDialog):
    """일정 추가 / 수정 다이얼로그"""

    def __init__(self, parent=None, event: Event | None = None,
                 default_date: date | None = None,
                 caldav_accounts: list | None = None):
        super().__init__(parent)
        self.setWindowTitle("일정 수정" if event else "일정 추가")
        self.setMinimumWidth(420)
        self.setWindowFlag(Qt.WindowType.WindowContextHelpButtonHint, False)
        self._event = event
        self._selected_color = event.color if event else EVENT_COLORS[0]
        self._default_date = default_date or date.today()
        self._color_btns: list = []
        self._caldav_accounts = caldav_accounts or []
        self._server_selected = False  # 서버 계정이 선택되었는지
        self._build_ui()
        if event:
            self._populate(event)

    # ── UI 구성 ─────────────────────────────────────────
    def _build_ui(self):
        lay = QVBoxLayout(self)
        lay.setSpacing(12)
        lay.setContentsMargins(24, 24, 24, 24)

        # ── 제목 ──
        lay.addWidget(QLabel("제목"))
        self._title = QLineEdit()
        self._title.setPlaceholderText("일정 제목을 입력하세요")
        lay.addWidget(self._title)

        # ── 날짜 ──
        lay.addWidget(QLabel("날짜"))
        self._date = QDateEdit()
        self._date.setCalendarPopup(True)
        self._date.setDate(QDate(self._default_date.year,
                                 self._default_date.month,
                                 self._default_date.day))
        lay.addWidget(self._date)

        # ── 시간 (종일 체크 포함, 한 줄 배치) ──
        time_row = QHBoxLayout()
        self._all_day = QCheckBox("종일")
        self._all_day.setChecked(False)
        self._all_day.toggled.connect(self._toggle_time)
        time_row.addWidget(self._all_day)
        time_row.addSpacing(12)

        self._start = QTimeEdit()
        self._start.setDisplayFormat("HH:mm")
        self._start.setTime(QTime(9, 0))
        time_row.addWidget(QLabel("시작"))
        time_row.addWidget(self._start)
        time_row.addSpacing(8)

        self._end = QTimeEdit()
        self._end.setDisplayFormat("HH:mm")
        self._end.setTime(QTime(10, 0))
        time_row.addWidget(QLabel("종료"))
        time_row.addWidget(self._end)
        time_row.addStretch()
        lay.addLayout(time_row)

        # ── 구분선 ──
        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        sep.setMaximumHeight(1)
        sep.setStyleSheet(f"background:{COLORS['border']};")
        lay.addWidget(sep)

        # ── 저장 위치 (신규 추가 시에만 표시) ──
        if not self._event:
            self._target_combo = QComboBox()
            self._target_combo.addItem("💾 로컬 (이 PC에만 저장)", None)
            for acc in self._caldav_accounts:
                if not acc.enabled:
                    continue
                icon = "☁️" if acc.server_type == "icloud" else "📅"
                self._target_combo.addItem(
                    f"{icon} {acc.name} ({acc.server_type})", acc.id
                )
            self._target_combo.currentIndexChanged.connect(self._on_target_changed)
            target_row = QHBoxLayout()
            target_row.addWidget(QLabel("저장 위치"))
            target_row.addWidget(self._target_combo, stretch=1)
            lay.addLayout(target_row)
        else:
            self._target_combo = None
            # 수정 시: 서버 일정이면 표시
            if self._event.is_caldav:
                info = QLabel("☁️ 서버 동기화 일정")
                info.setStyleSheet(
                    f"color:{COLORS['text_secondary']}; font-size:12px; "
                    f"background:{COLORS['bg_tertiary']}; padding:6px 10px; border-radius:4px;"
                )
                lay.addWidget(info)

        # ── 색상 ──
        self._color_label = QLabel("색상")
        lay.addWidget(self._color_label)
        self._color_row = QHBoxLayout()
        for color in EVENT_COLORS:
            btn = QPushButton()
            btn.setFixedSize(28, 28)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _, c=color: self._pick_color(c))
            self._color_row.addWidget(btn)
            self._color_btns.append((btn, color))
        self._color_row.addStretch()
        lay.addLayout(self._color_row)
        self._pick_color(self._selected_color)

        # ── 메모 ──
        lay.addWidget(QLabel("메모"))
        self._desc = QTextEdit()
        self._desc.setPlaceholderText("메모 (선택)")
        self._desc.setMaximumHeight(80)
        lay.addWidget(self._desc)

        # ── 버튼 ──
        bl = QHBoxLayout()
        bl.addStretch()
        cancel = QPushButton("취소")
        cancel.clicked.connect(self.reject)
        bl.addWidget(cancel)
        save = QPushButton("저장")
        save.setObjectName("accentButton")
        save.clicked.connect(self._on_save)
        bl.addWidget(save)
        lay.addLayout(bl)

    # ── 슬롯 ────────────────────────────────────────────
    def _toggle_time(self, checked: bool):
        """종일 체크 시 시간 필드 비활성화."""
        self._start.setEnabled(not checked)
        self._end.setEnabled(not checked)
        # 비활성화 시 시각적 구분
        style = (f"color:{COLORS['text_muted']};" if checked
                 else f"color:{COLORS['text_primary']};")
        self._start.setStyleSheet(style if checked else "")
        self._end.setStyleSheet(style if checked else "")

    def _pick_color(self, color: str):
        if self._server_selected:
            return  # 서버 계정 선택 시 색상 변경 불가
        self._selected_color = color
        for btn, c in self._color_btns:
            sel = "white" if c == color else "transparent"
            btn.setStyleSheet(
                f"QPushButton {{ background:{c}; border:2px solid {sel}; border-radius:14px; }}"
                f"QPushButton:hover {{ border-color:white; }}"
            )

    def _on_target_changed(self, idx):
        """저장 위치 변경 시 해당 계정의 색상 자동 적용 + 색상 선택 잠금."""
        if not self._target_combo:
            return
        acc_id = self._target_combo.currentData()
        if acc_id is not None:
            self._server_selected = True
            for acc in self._caldav_accounts:
                if acc.id == acc_id:
                    self._selected_color = acc.color
                    # 색상 버튼 업데이트 (잠금 표시)
                    for btn, c in self._color_btns:
                        is_sel = c == acc.color
                        btn.setStyleSheet(
                            f"QPushButton {{ background:{c}; "
                            f"border:2px solid {'white' if is_sel else 'transparent'}; "
                            f"border-radius:14px; opacity:0.4; }}"
                        )
                        btn.setEnabled(False)
                    break
            self._color_label.setText("색상 (서버 기본)")
        else:
            self._server_selected = False
            self._color_label.setText("색상")
            for btn, c in self._color_btns:
                btn.setEnabled(True)
            self._pick_color(self._selected_color)

    def _populate(self, e: Event):
        self._title.setText(e.title)
        self._date.setDate(QDate(e.event_date.year, e.event_date.month, e.event_date.day))
        self._all_day.setChecked(e.is_all_day)
        if e.start_time:
            self._start.setTime(QTime(e.start_time.hour, e.start_time.minute))
        if e.end_time:
            self._end.setTime(QTime(e.end_time.hour, e.end_time.minute))
        self._pick_color(e.color)
        self._desc.setPlainText(e.description)

    def _on_save(self):
        if not self._title.text().strip():
            QMessageBox.warning(self, "알림", "제목을 입력하세요.")
            self._title.setFocus()
            return
        # 시간 유효성 검사
        if not self._all_day.isChecked():
            s = self._start.time()
            e = self._end.time()
            if s >= e:
                QMessageBox.warning(self, "알림", "종료 시간이 시작 시간보다 늦어야 합니다.")
                self._end.setFocus()
                return
        self.accept()

    # ── 결과 ────────────────────────────────────────────
    @property
    def selected_account_id(self) -> Optional[int]:
        """선택된 CalDAV 계정 ID (로컬이면 None)."""
        if self._target_combo:
            return self._target_combo.currentData()
        return None

    def get_event(self) -> Event:
        qd = self._date.date()
        d = date(qd.year(), qd.month(), qd.day())
        st = et = None
        if not self._all_day.isChecked():
            s = self._start.time()
            e = self._end.time()
            st = time(s.hour(), s.minute())
            et = time(e.hour(), e.minute())
        evt = Event(
            id=self._event.id if self._event else None,
            title=self._title.text().strip(),
            description=self._desc.toPlainText().strip(),
            event_date=d, start_time=st, end_time=et,
            color=self._selected_color,
            is_all_day=self._all_day.isChecked(),
        )
        # 원본 이벤트의 CalDAV/구독 정보 유지
        if self._event:
            evt.caldav_uid = self._event.caldav_uid
            evt.caldav_account_id = self._event.caldav_account_id
            evt.subscription_id = self._event.subscription_id
        return evt
