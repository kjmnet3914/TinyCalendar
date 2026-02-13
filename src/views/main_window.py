"""메인 윈도우 — 달력 + 사이드바"""
from datetime import date, datetime
from collections import defaultdict

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFont, QAction
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
    QLabel, QPushButton, QFrame, QScrollArea,
    QStatusBar, QSizePolicy, QMenu, QMessageBox, QWidgetAction,
    QFileDialog, QInputDialog, QMenuBar,
)

from src.controllers.calendar_controller import CalendarController
from src.models.event import Event
from src.views.calendar_widget import CalendarWidget
from src.views.event_dialog import EventDialog
from src.views.subscription_dialog import SubscriptionDialog
from src.views.styles import COLORS

MONTH_NAMES = [
    "", "1월", "2월", "3월", "4월", "5월", "6월",
    "7월", "8월", "9월", "10월", "11월", "12월",
]
WEEKDAY_KR = ["월", "화", "수", "목", "금", "토", "일"]


class MainWindow(QMainWindow):
    """TinyCalendar 메인 윈도우"""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("TinyCalendar")
        self.setMinimumSize(960, 660)
        self.resize(1060, 720)

        self._ctrl = CalendarController()
        self._year = date.today().year
        self._month = date.today().month
        self._selected = date.today()

        self._build_ui()
        self._refresh_all()

        # 백그라운드 동기화 타이머 (60초마다 체크)
        self._sync_timer = QTimer(self)
        self._sync_timer.timeout.connect(self._background_sync)
        self._sync_timer.start(60_000)  # 1분
        # 초기 동기화 (3초 후)
        QTimer.singleShot(3000, self._background_sync)

    # ══════════════════════════════════════════════════
    #  UI 구성
    # ══════════════════════════════════════════════════
    def _build_ui(self):
        # ── 메뉴바 ──
        self._build_menubar()

        central = QWidget()
        self.setCentralWidget(central)
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ── 왼쪽: 달력 영역 ──
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(16, 16, 16, 8)
        ll.setSpacing(12)

        # 네비게이션
        nav = QHBoxLayout()
        self._prev = QPushButton("◀")
        self._prev.setFixedSize(36, 36)
        self._prev.clicked.connect(self._go_prev)
        nav.addWidget(self._prev)

        # 년/월 클릭 가능 버튼
        nav.addStretch()
        self._year_btn = QPushButton()
        self._year_btn.setObjectName("monthLabel")
        self._year_btn.setStyleSheet(
            f"QPushButton {{ background:transparent; border:none; "
            f"font-size:22px; font-weight:bold; color:{COLORS['text_primary']}; padding:0 4px; }}"
            f"QPushButton:hover {{ color:{COLORS['accent']}; }}"
        )
        self._year_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._year_btn.clicked.connect(self._pick_year)
        nav.addWidget(self._year_btn)

        self._month_btn = QPushButton()
        self._month_btn.setObjectName("monthLabel")
        self._month_btn.setStyleSheet(
            f"QPushButton {{ background:transparent; border:none; "
            f"font-size:22px; font-weight:bold; color:{COLORS['text_primary']}; padding:0 4px; }}"
            f"QPushButton:hover {{ color:{COLORS['accent']}; }}"
        )
        self._month_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._month_btn.clicked.connect(self._pick_month)
        nav.addWidget(self._month_btn)
        nav.addStretch()

        self._next = QPushButton("▶")
        self._next.setFixedSize(36, 36)
        self._next.clicked.connect(self._go_next)
        nav.addWidget(self._next)

        nav.addSpacing(20)
        today_btn = QPushButton("오늘")
        today_btn.clicked.connect(self._go_today)
        nav.addWidget(today_btn)

        add_btn = QPushButton("+ 일정 추가")
        add_btn.setObjectName("accentButton")
        add_btn.clicked.connect(self._add_event)
        nav.addWidget(add_btn)

        ll.addLayout(nav)

        # 달력 그리드
        self._cal = CalendarWidget()
        self._cal.date_clicked.connect(self._on_date_clicked)
        self._cal.date_double_clicked.connect(self._on_date_dbl)
        self._cal.wheel_up.connect(self._go_prev)
        self._cal.wheel_down.connect(self._go_next)
        ll.addWidget(self._cal, stretch=1)
        root.addWidget(left, stretch=3)

        # ── 오른쪽: 사이드바 ──
        self._sidebar = QFrame()
        self._sidebar.setObjectName("sidebar")
        self._sidebar.setFixedWidth(280)
        sl = QVBoxLayout(self._sidebar)
        sl.setContentsMargins(16, 16, 16, 16)
        sl.setSpacing(8)

        self._side_title = QLabel()
        self._side_title.setObjectName("sidebarTitle")
        sl.addWidget(self._side_title)
        self._side_date = QLabel()
        self._side_date.setObjectName("sidebarDate")
        sl.addWidget(self._side_date)

        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        sep.setMaximumHeight(1)
        sep.setStyleSheet(f"background:{COLORS['border']};")
        sl.addWidget(sep)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        self._events_container = QWidget()
        self._events_layout = QVBoxLayout(self._events_container)
        self._events_layout.setContentsMargins(0, 0, 0, 0)
        self._events_layout.setSpacing(8)
        self._events_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        scroll.setWidget(self._events_container)
        sl.addWidget(scroll, stretch=1)

        root.addWidget(self._sidebar)

        # 상태바
        sb = QStatusBar()
        self.setStatusBar(sb)
        self._status_lbl = QLabel()
        sb.addWidget(self._status_lbl)

    # ══════════════════════════════════════════════════
    #  새로고침
    # ══════════════════════════════════════════════════
    def _refresh_all(self):
        self._year_btn.setText(f"{self._year}년")
        self._month_btn.setText(MONTH_NAMES[self._month])

        holidays_map = self._ctrl.get_month_holidays(self._year, self._month)
        events = self._ctrl.get_month_events(self._year, self._month)
        by_day = defaultdict(list)
        for e in events:
            by_day[e.event_date.day].append(e)

        self._cal.populate(self._year, self._month, self._selected,
                           holidays_map, dict(by_day))
        self._refresh_sidebar()
        self._update_status()

    def _refresh_sidebar(self):
        d = self._selected
        wd = WEEKDAY_KR[d.weekday()]
        self._side_title.setText(f"{d.month}월 {d.day}일 ({wd})")

        h = self._ctrl.get_holiday_name(d)
        self._side_date.setText(h if h else "")

        # 기존 카드 제거
        while self._events_layout.count():
            item = self._events_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        events = self._ctrl.get_events_for_date(d)
        if not events:
            empty = QLabel("일정이 없습니다.")
            empty.setStyleSheet(f"color:{COLORS['text_muted']}; padding:20px 0;")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self._events_layout.addWidget(empty)
            return

        for evt in events:
            card = self._make_event_card(evt)
            self._events_layout.addWidget(card)

    def _make_event_card(self, evt: Event) -> QFrame:
        card = QFrame()
        card.setObjectName("eventCard")
        card.setCursor(Qt.CursorShape.PointingHandCursor)
        cl = QVBoxLayout(card)
        cl.setContentsMargins(12, 10, 12, 10)
        cl.setSpacing(4)

        # 색상 마커 + 제목
        top = QHBoxLayout()
        dot = QLabel("●")
        dot.setStyleSheet(f"color:{evt.color}; font-size:14px;")
        dot.setFixedWidth(20)
        top.addWidget(dot)
        title = QLabel(evt.title)
        title.setFont(QFont("Malgun Gothic", 12, QFont.Weight.Bold))
        title.setStyleSheet(f"color:{COLORS['text_primary']};")
        top.addWidget(title, stretch=1)

        # 구독 일정 표시
        if evt.is_subscription:
            lock = QLabel("🔒")
            lock.setToolTip("구독 일정 (읽기 전용)")
            lock.setStyleSheet("font-size:12px; background:transparent;")
            top.addWidget(lock)

        cl.addLayout(top)

        # 시간
        time_str = evt.time_str
        if time_str:
            tl = QLabel(time_str)
            tl.setStyleSheet(f"color:{COLORS['text_secondary']}; font-size:11px; padding-left:20px;")
            cl.addWidget(tl)

        # 메모
        if evt.description:
            dl = QLabel(evt.description)
            dl.setWordWrap(True)
            dl.setStyleSheet(f"color:{COLORS['text_muted']}; font-size:11px; padding-left:20px;")
            dl.setMaximumHeight(40)
            cl.addWidget(dl)

        # 컨텍스트 메뉴 & 더블클릭
        card.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        card.customContextMenuRequested.connect(lambda pos, e=evt: self._card_menu(card, pos, e))
        if evt.is_subscription:
            card.mouseDoubleClickEvent = lambda ev, e=evt: self._open_subscription_source(e)
        else:
            card.mouseDoubleClickEvent = lambda ev, e=evt: self._edit_event(e)
        return card

    def _card_menu(self, card: QFrame, pos, evt: Event):
        menu = QMenu(self)
        if evt.is_subscription:
            open_act = QAction("🌐 원본 캘린더 열기", self)
            open_act.triggered.connect(lambda: self._open_subscription_source(evt))
            menu.addAction(open_act)
            menu.addSeparator()
            info_act = QAction("🔒 구독 일정 (읽기 전용)", self)
            info_act.setEnabled(False)
            menu.addAction(info_act)
        else:
            edit_act = QAction("수정", self)
            edit_act.triggered.connect(lambda: self._edit_event(evt))
            del_act = QAction("삭제", self)
            del_act.triggered.connect(lambda: self._delete_event(evt))
            menu.addAction(edit_act)
            menu.addAction(del_act)
        menu.exec(card.mapToGlobal(pos))

    def _open_subscription_source(self, evt: Event):
        """구독 일정의 원본 캘린더를 해당 날짜로 브라우저에서 연다."""
        from urllib.parse import quote, unquote
        import webbrowser

        sub = self._find_subscription(evt.subscription_id)
        if not sub:
            return

        d = evt.event_date
        url = sub.url
        # Google Calendar → 해당 날짜의 일별 뷰로 이동
        if "calendar.google.com/calendar/ical/" in url:
            try:
                parts = url.split("/ical/")[1].split("/")
                cal_id = unquote(parts[0])
                url = (f"https://calendar.google.com/calendar/r/day"
                       f"/{d.year}/{d.month}/{d.day}"
                       f"?cid={quote(cal_id, safe='@')}")
            except (IndexError, ValueError):
                pass
        # iCloud → 본인 iCloud 캘린더 웹 (날짜 딥링크 미지원)
        elif "caldav.icloud.com" in url or url.startswith("webcal://"):
            url = "https://www.icloud.com/calendar/"

        webbrowser.open(url)

    def _find_subscription(self, sub_id: int):
        """구독 ID로 Subscription 객체 조회."""
        if sub_id is None:
            return None
        for s in self._ctrl.get_subscriptions():
            if s.id == sub_id:
                return s
        return None

    def _update_status(self):
        t = date.today()
        wd = WEEKDAY_KR[t.weekday()]
        self._status_lbl.setText(f"  오늘: {t.year}년 {t.month}월 {t.day}일 ({wd})")

    # ══════════════════════════════════════════════════
    #  년/월 선택 팝업
    # ══════════════════════════════════════════════════
    def _pick_year(self):
        """년도 클릭 → ±10년 범위 메뉴"""
        menu = QMenu(self)
        menu.setStyleSheet(
            f"QMenu {{ min-width:80px; }}"
            f"QMenu::item {{ padding:6px 20px; }}"
        )
        for y in range(self._year - 10, self._year + 11):
            act = menu.addAction(f"{y}년")
            act.setData(y)
            if y == self._year:
                act.setEnabled(False)
                font = act.font()
                font.setBold(True)
                act.setFont(font)
        chosen = menu.exec(self._year_btn.mapToGlobal(
            self._year_btn.rect().bottomLeft()))
        if chosen and chosen.data() is not None:
            self._year = chosen.data()
            self._refresh_all()

    def _pick_month(self):
        """월 클릭 → 12개월 그리드 팝업"""
        popup = QMenu(self)
        # 그리드 위젯을 QMenu에 삽입
        grid_widget = QWidget()
        grid_layout = QGridLayout(grid_widget)
        grid_layout.setContentsMargins(8, 8, 8, 8)
        grid_layout.setSpacing(4)
        for i in range(12):
            m = i + 1
            btn = QPushButton(f"{m}월")
            btn.setFixedSize(60, 36)
            is_current = (m == self._month)
            if is_current:
                btn.setStyleSheet(
                    f"QPushButton {{ background:{COLORS['accent']}; color:white; "
                    f"border:none; border-radius:6px; font-weight:bold; font-size:13px; }}"
                )
            else:
                btn.setStyleSheet(
                    f"QPushButton {{ background:{COLORS['bg_tertiary']}; color:{COLORS['text_primary']}; "
                    f"border:none; border-radius:6px; font-size:13px; }}"
                    f"QPushButton:hover {{ background:{COLORS['bg_hover']}; }}"
                )
            btn.clicked.connect(lambda _, month=m, p=popup: self._jump_month(month, p))
            grid_layout.addWidget(btn, i // 4, i % 4)
        wa = QWidgetAction(popup)
        wa.setDefaultWidget(grid_widget)
        popup.addAction(wa)
        popup.exec(self._month_btn.mapToGlobal(
            self._month_btn.rect().bottomLeft()))

    def _jump_month(self, month: int, popup: QMenu):
        popup.close()
        self._month = month
        self._refresh_all()

    # ══════════════════════════════════════════════════
    #  네비게이션
    # ══════════════════════════════════════════════════
    def _go_prev(self):
        if self._month == 1:
            self._month, self._year = 12, self._year - 1
        else:
            self._month -= 1
        self._refresh_all()

    def _go_next(self):
        if self._month == 12:
            self._month, self._year = 1, self._year + 1
        else:
            self._month += 1
        self._refresh_all()

    def _go_today(self):
        t = date.today()
        self._year, self._month, self._selected = t.year, t.month, t
        self._refresh_all()

    def _on_date_clicked(self, d: date):
        self._selected = d
        if d.month != self._month or d.year != self._year:
            self._year, self._month = d.year, d.month
        self._cal.select_date(d)
        self._refresh_sidebar()

    def _on_date_dbl(self, d: date):
        self._on_date_clicked(d)
        self._add_event()

    # ══════════════════════════════════════════════════
    #  일정 CRUD
    # ══════════════════════════════════════════════════
    def _add_event(self):
        dlg = EventDialog(self, default_date=self._selected)
        if dlg.exec():
            evt = dlg.get_event()
            self._ctrl.add_event(evt)
            self._selected = evt.event_date
            self._year, self._month = evt.event_date.year, evt.event_date.month
            self._refresh_all()

    def _edit_event(self, evt: Event):
        dlg = EventDialog(self, event=evt)
        if dlg.exec():
            updated = dlg.get_event()
            self._ctrl.update_event(updated)
            self._refresh_all()

    def _delete_event(self, evt: Event):
        r = QMessageBox.question(
            self, "삭제 확인",
            f"'{evt.title}' 일정을 삭제하시겠습니까?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if r == QMessageBox.StandardButton.Yes:
            self._ctrl.delete_event(evt.id)
            self._refresh_all()

    # ══════════════════════════════════════════════════
    #  메뉴바 + iCalendar
    # ══════════════════════════════════════════════════
    def _build_menubar(self):
        mb = self.menuBar()
        mb.setStyleSheet(
            f"QMenuBar {{ background:{COLORS['bg_secondary']}; color:{COLORS['text_primary']}; "
            f"border-bottom:1px solid {COLORS['border']}; padding:2px; }}"
            f"QMenuBar::item {{ padding:6px 12px; border-radius:4px; }}"
            f"QMenuBar::item:selected {{ background:{COLORS['bg_hover']}; }}"
        )

        file_menu = mb.addMenu("파일")

        imp_file = QAction("iCal 파일 가져오기 (.ics)...", self)
        imp_file.triggered.connect(self._import_ics_file)
        file_menu.addAction(imp_file)

        file_menu.addSeparator()

        exp = QAction("일정 내보내기 (.ics)...", self)
        exp.triggered.connect(self._export_ics)
        file_menu.addAction(exp)

        # 구독 메뉴
        sub_menu = mb.addMenu("구독")

        manage = QAction("구독 관리...", self)
        manage.triggered.connect(self._manage_subscriptions)
        sub_menu.addAction(manage)

        sync_now = QAction("지금 전체 동기화", self)
        sync_now.triggered.connect(self._manual_sync_all)
        sub_menu.addAction(sync_now)

    def _import_ics_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "iCalendar 파일 가져오기",
            "", "iCalendar (*.ics);;모든 파일 (*)"
        )
        if not path:
            return
        try:
            count = self._ctrl.import_ics_file(path)
            QMessageBox.information(
                self, "가져오기 완료", f"{count}개 일정을 가져왔습니다."
            )
            self._refresh_all()
        except Exception as e:
            QMessageBox.critical(self, "가져오기 실패", f"오류: {e}")

    def _export_ics(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "일정 내보내기",
            "tinycalendar.ics", "iCalendar (*.ics)"
        )
        if not path:
            return
        try:
            count = self._ctrl.export_ics(path)
            QMessageBox.information(
                self, "내보내기 완료", f"{count}개 일정을 내보냈습니다.\n{path}"
            )
        except Exception as e:
            QMessageBox.critical(self, "내보내기 실패", f"오류: {e}")

    def _manage_subscriptions(self):
        dlg = SubscriptionDialog(self, self._ctrl)
        dlg.exec()
        self._refresh_all()

    def _manual_sync_all(self):
        results = self._ctrl.sync_all_subscriptions()
        if not results:
            QMessageBox.information(self, "동기화", "등록된 구독이 없습니다.")
            return
        lines = []
        for name, count, err in results:
            lines.append(f"❌ {name}: {err}" if err else f"✅ {name}: {count}개")
        QMessageBox.information(self, "동기화 결과", "\n".join(lines))
        self._refresh_all()

    def _background_sync(self):
        """백그라운드 자동 동기화 (1분마다 호출됨)"""
        try:
            subs = self._ctrl.get_subscriptions()
            synced_any = False
            now = datetime.now()
            for sub in subs:
                if not sub.enabled:
                    continue
                # 마지막 동기화 시간 확인
                if sub.last_sync:
                    last = datetime.fromisoformat(sub.last_sync)
                    elapsed = (now - last).total_seconds() / 60
                    if elapsed < sub.sync_interval_min:
                        continue
                # 동기화 실행
                self._ctrl.sync_subscription(sub)
                synced_any = True
            if synced_any:
                self._refresh_all()
        except Exception:
            pass  # 백그라운드 동기화 실패는 무시 (다음 주기에 재시도)

    # ── 종료 ────────────────────────────────────────────
    def closeEvent(self, ev):
        try:
            self._sync_timer.stop()
            self._ctrl.close()
        except Exception:
            pass
        super().closeEvent(ev)
