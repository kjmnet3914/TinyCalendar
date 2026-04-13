"""월간 달력 그리드 위젯"""
from datetime import date, timedelta
from typing import Dict, List, Optional

from PySide6.QtCore import Qt, Signal, QDate
from PySide6.QtGui import QFont, QWheelEvent
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
    QLabel, QFrame, QSizePolicy,
)

from src.models.event import Event
from src.views.styles import COLORS

DAY_NAMES = ["일", "월", "화", "수", "목", "금", "토"]


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  DayCell — 개별 날짜 셀
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
class DayCell(QFrame):
    """달력의 하루를 표시하는 셀"""
    clicked = Signal(object)
    double_clicked = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._date: Optional[date] = None
        self._is_today = False
        self._is_selected = False
        self._is_current_month = True
        self._holiday_name = ""
        self._events: List[Event] = []
        self._event_labels: list = []

        self.setMinimumHeight(72)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._build_ui()

    def _build_ui(self):
        lay = QVBoxLayout(self)
        lay.setContentsMargins(5, 4, 5, 4)
        lay.setSpacing(1)

        self._date_label = QLabel("")
        self._date_label.setFont(QFont("Malgun Gothic", 11, QFont.Weight.Bold))
        lay.addWidget(self._date_label)

        self._holiday_label = QLabel("")
        self._holiday_label.setFont(QFont("Malgun Gothic", 7))
        self._holiday_label.setWordWrap(True)
        self._holiday_label.hide()
        lay.addWidget(self._holiday_label)

        self._events_widget = QWidget()
        self._events_layout = QVBoxLayout(self._events_widget)
        self._events_layout.setContentsMargins(0, 0, 0, 0)
        self._events_layout.setSpacing(1)
        lay.addWidget(self._events_widget)
        lay.addStretch()

    # ── 데이터 설정 ─────────────────────────────────────
    def set_data(self, d: Optional[date], is_today: bool, is_selected: bool,
                 is_current_month: bool, holiday_name: str,
                 events: List[Event], day_of_week: int):
        self._date = d
        self._is_today = is_today
        self._is_selected = is_selected
        self._is_current_month = is_current_month
        self._holiday_name = holiday_name
        self._events = events
        self._refresh()

    def set_selected(self, selected: bool):
        self._is_selected = selected
        self._apply_frame_style()

    # ── 렌더링 ──────────────────────────────────────────
    def _refresh(self):
        # 기존 이벤트 라벨 제거
        for lbl in self._event_labels:
            lbl.deleteLater()
        self._event_labels.clear()

        if self._date is None:
            self._date_label.setText("")
            self._holiday_label.hide()
            self.setCursor(Qt.CursorShape.ArrowCursor)
            self._apply_frame_style()
            return

        self.setCursor(Qt.CursorShape.PointingHandCursor)
        day_str = str(self._date.day)
        self._date_label.setText(day_str)

        # 날짜 번호 스타일
        if self._is_today:
            self._date_label.setStyleSheet(
                f"background:{COLORS['today_bg']}; color:white; "
                f"border-radius:14px; min-width:28px; max-width:28px; "
                f"min-height:28px; max-height:28px; font-size:12px; font-weight:bold;"
            )
            self._date_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        else:
            if not self._is_current_month:
                tc = COLORS["text_muted"]
            elif self._date.weekday() == 6 or self._holiday_name:  # 일요일
                tc = COLORS["sunday"]
            elif self._date.weekday() == 5:  # 토요일
                tc = COLORS["saturday"]
            else:
                tc = COLORS["text_primary"]
            self._date_label.setStyleSheet(
                f"color:{tc}; font-size:12px; font-weight:bold; background:transparent; padding:2px 4px;"
            )
            self._date_label.setAlignment(Qt.AlignmentFlag.AlignLeft)

        # 공휴일
        if self._holiday_name and self._is_current_month:
            self._holiday_label.setText(self._holiday_name)
            self._holiday_label.setStyleSheet(
                f"color:{COLORS['holiday']}; background:transparent; font-size:8px;"
            )
            self._holiday_label.show()
        else:
            self._holiday_label.hide()

        # 이벤트 인디케이터 (최대 3개)
        for evt in self._events[:3]:
            lbl = QLabel(f"● {evt.title}")
            lbl.setFont(QFont("Malgun Gothic", 8))
            if evt.cancelled:
                lbl.setStyleSheet(
                    f"color:{COLORS['text_muted']}; background:transparent; "
                    f"text-decoration:line-through;")
            else:
                lbl.setStyleSheet(f"color:{evt.color}; background:transparent;")
            lbl.setMaximumHeight(16)
            self._events_layout.addWidget(lbl)
            self._event_labels.append(lbl)

        if len(self._events) > 3:
            more = QLabel(f"  +{len(self._events) - 3}개")
            more.setFont(QFont("Malgun Gothic", 7))
            more.setStyleSheet(f"color:{COLORS['text_muted']}; background:transparent;")
            self._events_layout.addWidget(more)
            self._event_labels.append(more)

        self._apply_frame_style()

    def _apply_frame_style(self):
        if self._date is None:
            # 빈 셀도 배경 유지 (톤 맞춤)
            self.setStyleSheet(
                f"DayCell {{ background:{COLORS['bg_secondary']}; border-radius:6px; border:none; }}"
            )
            return

        if self._is_selected:
            self.setStyleSheet(
                f"DayCell {{ background:rgba(15,52,96,0.45); "
                f"border:2px solid {COLORS['bg_selected']}; border-radius:6px; }}"
            )
        elif not self._is_current_month:
            self.setStyleSheet(
                f"DayCell {{ background:#12121f; border-radius:6px; border:none; }}"
                f"DayCell:hover {{ background:#1a1a30; }}"
            )
        else:
            self.setStyleSheet(
                f"DayCell {{ background:{COLORS['bg_secondary']}; border-radius:6px; border:none; }}"
                f"DayCell:hover {{ background:{COLORS['bg_hover']}; }}"
            )

    # ── 이벤트 ──────────────────────────────────────────
    def mousePressEvent(self, ev):
        if self._date and ev.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self._date)
        super().mousePressEvent(ev)

    def mouseDoubleClickEvent(self, ev):
        if self._date and ev.button() == Qt.MouseButton.LeftButton:
            self.double_clicked.emit(self._date)
        super().mouseDoubleClickEvent(ev)


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  CalendarWidget — 월간 그리드
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
class CalendarWidget(QWidget):
    """7×6 월간 달력 그리드"""
    date_clicked = Signal(object)
    date_double_clicked = Signal(object)
    wheel_up = Signal()    # 휠 위로 → 이전 달
    wheel_down = Signal()  # 휠 아래로 → 다음 달

    ROWS = 6
    COLS = 7

    def __init__(self, parent=None):
        super().__init__(parent)
        self._cells: List[DayCell] = []
        self._build_ui()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(4)

        # 요일 헤더
        hdr = QHBoxLayout()
        hdr.setSpacing(0)
        for i, name in enumerate(DAY_NAMES):
            lbl = QLabel(name)
            lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lbl.setFont(QFont("Malgun Gothic", 10, QFont.Weight.Bold))
            if i == 0:
                lbl.setStyleSheet(f"color:{COLORS['sunday']};")
            elif i == 6:
                lbl.setStyleSheet(f"color:{COLORS['saturday']};")
            else:
                lbl.setStyleSheet(f"color:{COLORS['text_secondary']};")
            hdr.addWidget(lbl, stretch=1)
        root.addLayout(hdr)

        # 날짜 그리드
        grid = QGridLayout()
        grid.setSpacing(3)
        for r in range(self.ROWS):
            for c in range(self.COLS):
                cell = DayCell()
                cell.clicked.connect(self.date_clicked.emit)
                cell.double_clicked.connect(self.date_double_clicked.emit)
                grid.addWidget(cell, r, c)
                self._cells.append(cell)
        root.addLayout(grid, stretch=1)

    # ── 데이터 채우기 ───────────────────────────────────
    def populate(self, year: int, month: int, selected: date,
                 holidays_map: Dict[int, str],
                 events_by_day: Dict[int, List[Event]]):
        """월간 그리드를 채운다."""
        today = date.today()

        # 1일의 요일 (일=0 기준)
        first = date(year, month, 1)
        start_col = (first.weekday() + 1) % 7  # Mon=0→Sun=0 변환

        # 이전 달 채우기
        if start_col > 0:
            prev_date = first - timedelta(days=start_col)
        else:
            prev_date = first

        idx = 0
        current = prev_date
        for _ in range(self.ROWS * self.COLS):
            cell = self._cells[idx]
            is_cur = (current.month == month and current.year == year)
            is_today = (current == today)
            is_sel = (current == selected)
            h_name = holidays_map.get(current.day, "") if is_cur else ""
            evts = events_by_day.get(current.day, []) if is_cur else []
            dow = (current.weekday() + 1) % 7  # sun=0

            cell.set_data(current, is_today, is_sel, is_cur, h_name, evts, dow)
            current += timedelta(days=1)
            idx += 1

    def clear_selection(self):
        for cell in self._cells:
            cell.set_selected(False)

    def select_date(self, d: date):
        for cell in self._cells:
            cell.set_selected(cell._date == d)

    # ── 마우스 휠 → 월 이동 ─────────────────────────────
    def wheelEvent(self, ev: QWheelEvent):
        delta = ev.angleDelta().y()
        if delta > 0:
            self.wheel_up.emit()
        elif delta < 0:
            self.wheel_down.emit()
        ev.accept()

