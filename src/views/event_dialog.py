"""일정 추가/수정 다이얼로그"""
from datetime import date, time

from PySide6.QtCore import Qt, QDate, QTime
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout,
    QLabel, QLineEdit, QTextEdit, QPushButton,
    QCheckBox, QTimeEdit, QDateEdit, QWidget, QMessageBox,
)

from src.models.event import Event
from src.views.styles import EVENT_COLORS, COLORS


class EventDialog(QDialog):
    """일정 추가 / 수정 다이얼로그"""

    def __init__(self, parent=None, event: Event | None = None,
                 default_date: date | None = None):
        super().__init__(parent)
        self.setWindowTitle("일정 수정" if event else "일정 추가")
        self.setMinimumWidth(420)
        self.setWindowFlag(Qt.WindowType.WindowContextHelpButtonHint, False)
        self._event = event
        self._selected_color = event.color if event else EVENT_COLORS[0]
        self._default_date = default_date or date.today()
        self._color_btns: list = []
        self._build_ui()
        if event:
            self._populate(event)

    # ── UI 구성 ─────────────────────────────────────────
    def _build_ui(self):
        lay = QVBoxLayout(self)
        lay.setSpacing(12)
        lay.setContentsMargins(24, 24, 24, 24)

        # 제목
        lay.addWidget(QLabel("제목"))
        self._title = QLineEdit()
        self._title.setPlaceholderText("일정 제목을 입력하세요")
        lay.addWidget(self._title)

        # 날짜
        lay.addWidget(QLabel("날짜"))
        self._date = QDateEdit()
        self._date.setCalendarPopup(True)
        self._date.setDate(QDate(self._default_date.year,
                                 self._default_date.month,
                                 self._default_date.day))
        lay.addWidget(self._date)

        # 종일 체크
        self._all_day = QCheckBox("종일")
        self._all_day.setChecked(True)
        self._all_day.toggled.connect(self._toggle_time)
        lay.addWidget(self._all_day)

        # 시간
        self._time_widget = QWidget()
        tl = QHBoxLayout(self._time_widget)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.addWidget(QLabel("시작"))
        self._start = QTimeEdit()
        self._start.setDisplayFormat("HH:mm")
        self._start.setTime(QTime(9, 0))
        tl.addWidget(self._start)
        tl.addWidget(QLabel("종료"))
        self._end = QTimeEdit()
        self._end.setDisplayFormat("HH:mm")
        self._end.setTime(QTime(10, 0))
        tl.addWidget(self._end)
        self._time_widget.hide()
        lay.addWidget(self._time_widget)

        # 색상
        lay.addWidget(QLabel("색상"))
        cl = QHBoxLayout()
        for color in EVENT_COLORS:
            btn = QPushButton()
            btn.setFixedSize(28, 28)
            btn.clicked.connect(lambda _, c=color: self._pick_color(c))
            cl.addWidget(btn)
            self._color_btns.append((btn, color))
        cl.addStretch()
        lay.addLayout(cl)
        self._pick_color(self._selected_color)

        # 메모
        lay.addWidget(QLabel("메모"))
        self._desc = QTextEdit()
        self._desc.setPlaceholderText("메모 (선택)")
        self._desc.setMaximumHeight(80)
        lay.addWidget(self._desc)

        # 버튼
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
        self._time_widget.setVisible(not checked)

    def _pick_color(self, color: str):
        self._selected_color = color
        for btn, c in self._color_btns:
            sel = "white" if c == color else "transparent"
            btn.setStyleSheet(
                f"QPushButton {{ background:{c}; border:2px solid {sel}; border-radius:14px; }}"
                f"QPushButton:hover {{ border-color:white; }}"
            )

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
        self.accept()

    # ── 결과 ────────────────────────────────────────────
    def get_event(self) -> Event:
        qd = self._date.date()
        d = date(qd.year(), qd.month(), qd.day())
        st = et = None
        if not self._all_day.isChecked():
            s = self._start.time()
            e = self._end.time()
            st = time(s.hour(), s.minute())
            et = time(e.hour(), e.minute())
        return Event(
            id=self._event.id if self._event else None,
            title=self._title.text().strip(),
            description=self._desc.toPlainText().strip(),
            event_date=d, start_time=st, end_time=et,
            color=self._selected_color,
            is_all_day=self._all_day.isChecked(),
        )
