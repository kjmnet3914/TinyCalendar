"""메인 윈도우 — 달력 + 사이드바"""
import logging
from datetime import date, datetime
from collections import defaultdict

log = logging.getLogger(__name__)

from PySide6.QtCore import Qt, QTimer, QThread, Signal, QObject
from PySide6.QtGui import QFont, QAction
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
    QLabel, QPushButton, QFrame, QScrollArea,
    QStatusBar, QSizePolicy, QMenu, QMessageBox, QWidgetAction,
    QFileDialog, QInputDialog, QMenuBar, QApplication,
)

from src.controllers.calendar_controller import CalendarController
from src.models.event import Event
from src.views.calendar_widget import CalendarWidget
from src.views.event_dialog import EventDialog
from src.views.subscription_dialog import SubscriptionDialog
from src.views.caldav_dialog import CalDAVDialog
from src.views.styles import COLORS

MONTH_NAMES = [
    "", "1월", "2월", "3월", "4월", "5월", "6월",
    "7월", "8월", "9월", "10월", "11월", "12월",
]
WEEKDAY_KR = ["월", "화", "수", "목", "금", "토", "일"]


class SyncWorker(QThread):
    """비동기 동기화 워커 — UI 멈춤 방지."""
    progress = Signal(str)           # 진행 상태 메시지
    finished_result = Signal(list)   # 결과 리스트

    def __init__(self, ctrl, year, month):
        super().__init__()
        self._ctrl = ctrl
        self._year = year
        self._month = month

    def run(self):
        lines = []
        # 1) CalDAV 동기화 (표시 월 ±1개월)
        self.progress.emit("⛳ CalDAV 동기화 중...")
        try:
            caldav_results = self._ctrl.sync_all_caldav(
                center_year=self._year, center_month=self._month)
            for name, count, err in caldav_results:
                lines.append(f"❌ {name}: {err}" if err else f"✅ {name}: {count}개")
        except Exception as e:
            lines.append(f"❌ CalDAV: {e}")

        # 2) 구독 동기화
        self.progress.emit("⛳ 구독 동기화 중...")
        try:
            sub_results = self._ctrl.sync_all_subscriptions()
            for name, count, err in sub_results:
                lines.append(f"❌ {name}: {err}" if err else f"✅ {name}: {count}개")
        except Exception as e:
            lines.append(f"❌ 구독: {e}")

        self.finished_result.emit(lines)


class MainWindow(QMainWindow):
    """TinyCalendar 메인 윈도우"""

    def __init__(self):
        super().__init__()
        self.setMinimumSize(960, 660)
        self.resize(1060, 720)

        self._ctrl = CalendarController()
        self._year = date.today().year
        self._month = date.today().month
        self._selected = date.today()

        self._build_ui()
        self._synced_years = set()   # 동기화된 연도 범위
        self._refresh_all()

        # 백그라운드 동기화 타이머 (60초마다 체크)
        self._sync_timer = QTimer(self)
        self._sync_timer.timeout.connect(self._background_sync)
        self._sync_timer.start(60_000)  # 1분
        # 초기 동기화 (3초 후)
        QTimer.singleShot(3000, self._initial_sync)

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

        # 사이드바 하단 일정 추가 버튼
        side_add = QPushButton("+ 일정 추가")
        side_add.setObjectName("accentButton")
        side_add.setCursor(Qt.CursorShape.PointingHandCursor)
        side_add.clicked.connect(self._add_event)
        sl.addWidget(side_add)

        root.addWidget(self._sidebar)

        # 상태바 (작업 진행/완료 표시 전용)
        sb = QStatusBar()
        self.setStatusBar(sb)
        self._status_lbl = QLabel("준비 완료")
        self._status_lbl.setStyleSheet("padding-left:8px;")
        sb.addWidget(self._status_lbl, 1)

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
        self._update_title()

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
        elif evt.is_caldav:
            cloud = QLabel("☁️")
            cloud.setToolTip("CalDAV 서버 일정 (수정 가능)")
            cloud.setStyleSheet("font-size:12px; background:transparent;")
            top.addWidget(cloud)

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

    def _update_title(self):
        """타이틀바에 오늘 날짜 표시."""
        t = date.today()
        wd = WEEKDAY_KR[t.weekday()]
        self.setWindowTitle(
            f"TinyCalendar — {t.year}년 {t.month}월 {t.day}일 ({wd})"
        )

    def _set_status(self, msg: str):
        """상태바 메시지 설정 (마지막 작업 항상 유지)."""
        self._status_lbl.setText(f"  {msg}")
        QApplication.processEvents()  # 즉시 UI 반영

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
            # 연도 변경 시 동기화 체크
            QTimer.singleShot(500, lambda: self._sync_for_year(self._year))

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
        old_year = self._year
        if self._month == 1:
            self._month, self._year = 12, self._year - 1
        else:
            self._month -= 1
        self._refresh_all()
        if self._year != old_year:
            QTimer.singleShot(500, lambda: self._sync_for_year(self._year))

    def _go_next(self):
        old_year = self._year
        if self._month == 12:
            self._month, self._year = 1, self._year + 1
        else:
            self._month += 1
        self._refresh_all()
        if self._year != old_year:
            QTimer.singleShot(500, lambda: self._sync_for_year(self._year))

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
        accounts = self._ctrl.get_caldav_accounts()
        dlg = EventDialog(self, default_date=self._selected,
                          caldav_accounts=accounts)
        if dlg.exec():
            evt = dlg.get_event()
            acc_id = dlg.selected_account_id
            if acc_id is not None:
                self._set_status(f"⛳ '{evt.title}' 서버에 저장 중...")
                evt.caldav_account_id = acc_id
                self._ctrl.add_event_to_server(evt, acc_id)
                self._set_status(f"✅ '{evt.title}' 서버 저장 완료")
            else:
                self._ctrl.add_event(evt)
                self._set_status(f"✅ '{evt.title}' 일정 추가 완료")
            self._selected = evt.event_date
            self._year, self._month = evt.event_date.year, evt.event_date.month
            self._refresh_all()

    def _edit_event(self, evt: Event):
        dlg = EventDialog(self, event=evt)
        if dlg.exec():
            updated = dlg.get_event()
            self._set_status(f"⛳ '{updated.title}' 수정 중...")
            self._ctrl.update_event(updated)
            self._set_status(f"✅ '{updated.title}' 수정 완료")
            self._refresh_all()

    def _delete_event(self, evt: Event):
        r = QMessageBox.question(
            self, "삭제 확인",
            f"'{evt.title}' 일정을 삭제하시겠습니까?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if r == QMessageBox.StandardButton.Yes:
            self._ctrl.delete_event(evt.id)
            self._set_status(f"✅ '{evt.title}' 삭제 완료")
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

        # 동기화 (최상단, 하위메뉴 없음)
        sync_act = QAction("🔄 동기화", self)
        sync_act.triggered.connect(self._manual_sync_all)
        mb.addAction(sync_act)

        # 파일
        file_menu = mb.addMenu("파일")

        imp_file = QAction("iCal 파일 가져오기 (.ics)...", self)
        imp_file.triggered.connect(self._import_ics_file)
        file_menu.addAction(imp_file)

        file_menu.addSeparator()

        exp = QAction("일정 내보내기 (.ics)...", self)
        exp.triggered.connect(self._export_ics)
        file_menu.addAction(exp)

        # 구독 관리 (직접 클릭)
        sub_act = QAction("구독 관리", self)
        sub_act.triggered.connect(self._manage_subscriptions)
        mb.addAction(sub_act)

        # CalDAV 관리 (직접 클릭)
        caldav_act = QAction("CalDAV 관리", self)
        caldav_act.triggered.connect(self._manage_caldav)
        mb.addAction(caldav_act)

    def _import_ics_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "iCalendar 파일 가져오기",
            "", "iCalendar (*.ics);;모든 파일 (*)"
        )
        if not path:
            return
        try:
            self._set_status("⛳ ICS 파일 가져오는 중...")
            count = self._ctrl.import_ics_file(path)
            self._set_status(f"✅ {count}개 일정 가져오기 완료")
            QMessageBox.information(
                self, "가져오기 완료", f"{count}개 일정을 가져왔습니다."
            )
            self._refresh_all()
        except Exception as e:
            self._set_status(f"❌ 가져오기 실패")
            QMessageBox.critical(self, "가져오기 실패", f"오류: {e}")

    def _export_ics(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "일정 내보내기",
            "tinycalendar.ics", "iCalendar (*.ics)"
        )
        if not path:
            return
        try:
            self._set_status("⛳ ICS 내보내는 중...")
            count = self._ctrl.export_ics(path)
            self._set_status(f"✅ {count}개 일정 내보내기 완료")
            QMessageBox.information(
                self, "내보내기 완료", f"{count}개 일정을 내보냈습니다.\n{path}"
            )
        except Exception as e:
            self._set_status(f"❌ 내보내기 실패")
            QMessageBox.critical(self, "내보내기 실패", f"오류: {e}")

    def _manage_subscriptions(self):
        dlg = SubscriptionDialog(self, self._ctrl)
        dlg.exec()
        self._refresh_all()

    def _manage_caldav(self):
        dlg = CalDAVDialog(self, self._ctrl, center_year=self._year)
        dlg.exec()
        self._refresh_all()

    def _manual_sync_all(self):
        """통합 수동 동기화 (구독 + CalDAV, 표시 월 ±1개월) — 비동기."""
        if hasattr(self, '_sync_worker') and self._sync_worker.isRunning():
            self._set_status("⚠️ 동기화 이미 진행 중...")
            return
        yr, mo = self._year, self._month
        rng = self._calc_range_str(yr, mo)
        self._set_status(f"⛳ 동기화 중... ({rng})")
        self._sync_worker = SyncWorker(self._ctrl, yr, mo)
        self._sync_worker.progress.connect(self._set_status)
        self._sync_worker.finished_result.connect(
            lambda lines, rng=rng: self._on_sync_done(lines, rng))
        self._sync_worker.start()

    def _on_sync_done(self, lines, rng):
        """동기화 완료 콜백 (UI 스레드에서 호출됨)."""
        if not lines:
            self._set_status("ℹ️ 동기화할 계정/구독 없음")
        else:
            self._set_status(f"✅ 동기화 완료 ({len(lines)}개 항목) — {rng}")
        self._synced_years.add(self._year)
        self._refresh_all()

    @staticmethod
    def _calc_range_str(yr, mo):
        """동기화 범위 문자열 계산."""
        if mo == 1:
            s_yr, s_mo = yr - 1, 12
        else:
            s_yr, s_mo = yr, mo - 1
        if mo == 12:
            e_yr, e_mo = yr + 1, 1
        else:
            e_yr, e_mo = yr, mo + 1
        return f"{s_yr}/{s_mo:02d} ~ {e_yr}/{e_mo:02d}"

    def _initial_sync(self):
        """초기 동기화 (앱 시작 3초 후) — DB가 비어있을 때만."""
        accs = self._ctrl.get_caldav_accounts()
        if accs:
            has_data = any(
                self._ctrl.has_caldav_events(a.id)
                for a in accs if a.enabled
            )
            if not has_data:
                self._manual_sync_all()  # 비동기 동기화
                return
        self._background_sync()

    def _sync_for_year(self, year: int):
        """특정 연도로 이동 시 CalDAV 동기화. 이미 동기화된 연도면 스킵."""
        if year in self._synced_years:
            return
        self._manual_sync_all()  # 비동기 동기화

    def _background_sync(self):
        """백그라운드 자동 동기화 (1분마다 호출됨)"""
        try:
            subs = self._ctrl.get_subscriptions()
            synced_any = False
            now = datetime.now()
            for sub in subs:
                if not sub.enabled:
                    continue
                if sub.last_sync:
                    last = datetime.fromisoformat(sub.last_sync)
                    elapsed = (now - last).total_seconds() / 60
                    if elapsed < sub.sync_interval_min:
                        continue
                self._set_status(f"⛳ 구독 동기화: {sub.name}...")
                self._ctrl.sync_subscription(sub)
                synced_any = True
            if synced_any:
                self._set_status("✅ 구독 동기화 완료")
                self._refresh_all()
        except Exception:
            log.exception("백그라운드 구독 동기화 중 오류 발생")

    # ── 종료 ────────────────────────────────────────────
    def closeEvent(self, ev):
        try:
            self._sync_timer.stop()
            self._ctrl.close()
        except Exception:
            log.exception("종료 중 오류 발생")
        super().closeEvent(ev)
