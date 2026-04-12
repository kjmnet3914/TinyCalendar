"""계정 관리 통합 다이얼로그 — iCal 구독 / Google / CalDAV"""
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QFormLayout,
    QLabel, QLineEdit, QPushButton, QFrame,
    QComboBox, QSpinBox, QScrollArea, QWidget, QMessageBox,
    QMenu, QWidgetAction,
)

from src.models.account import Account, TYPE_ICAL, TYPE_GOOGLE, TYPE_ICLOUD, TYPE_CALDAV
from src.utils.caldav_client import CalDAVClient, PRESETS
from src.utils.google_client import (
    has_credentials, get_credentials_setup_guide,
    GoogleCalendarClient, CREDENTIALS_PATH,
)
from src.controllers.calendar_controller import CalendarController
from src.views.styles import COLORS, EVENT_COLORS


# 계정 타입 옵션
ACCOUNT_TYPES = [
    (TYPE_ICAL,    "📅 iCalendar 구독 (읽기전용)"),
    (TYPE_GOOGLE,  "🔵 Google Calendar"),
    (TYPE_ICLOUD,  "☁️ Apple iCloud"),
    (TYPE_CALDAV,  "🔧 CalDAV (사용자 지정)"),
]


class AccountDialog(QDialog):
    """외부 계정 통합 관리 다이얼로그"""

    def __init__(self, parent, ctrl: CalendarController,
                 center_year: int = None):
        super().__init__(parent)
        self._ctrl = ctrl
        self._center_year = center_year
        self.setWindowTitle("계정 관리")
        self.setMinimumSize(560, 580)
        self.setWindowFlag(Qt.WindowType.WindowContextHelpButtonHint, False)
        self._build_ui()
        self._refresh_list()

    def _build_ui(self):
        lay = QVBoxLayout(self)
        lay.setSpacing(12)
        lay.setContentsMargins(20, 20, 20, 20)

        title = QLabel("계정 관리")
        title.setFont(QFont("Malgun Gothic", 16, QFont.Weight.Bold))
        lay.addWidget(title)

        desc = QLabel("iCalendar 구독, Google Calendar, iCloud 등\n"
                       "외부 캘린더를 한 곳에서 관리합니다.")
        desc.setStyleSheet(f"color:{COLORS['text_secondary']}; font-size:12px;")
        lay.addWidget(desc)

        # ── 기존 계정 목록 ──
        list_label = QLabel("등록된 계정")
        list_label.setFont(QFont("Malgun Gothic", 12, QFont.Weight.Bold))
        lay.addWidget(list_label)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setMaximumHeight(200)
        self._list_widget = QWidget()
        self._list_layout = QVBoxLayout(self._list_widget)
        self._list_layout.setContentsMargins(0, 0, 0, 0)
        self._list_layout.setSpacing(6)
        self._list_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        scroll.setWidget(self._list_widget)
        lay.addWidget(scroll)

        # ── 구분선 ──
        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        line.setStyleSheet(f"color:{COLORS['border']};")
        lay.addWidget(line)

        # ── 새 계정 추가 ──
        add_label = QLabel("새 계정 추가")
        add_label.setFont(QFont("Malgun Gothic", 12, QFont.Weight.Bold))
        lay.addWidget(add_label)

        form = QFormLayout()
        form.setSpacing(8)

        # 계정 타입
        self._type_combo = QComboBox()
        for key, label in ACCOUNT_TYPES:
            self._type_combo.addItem(label, key)
        self._type_combo.currentIndexChanged.connect(self._on_type_changed)
        form.addRow("타입", self._type_combo)

        # 힌트
        self._hint_label = QLabel()
        self._hint_label.setWordWrap(True)
        self._hint_label.setStyleSheet(
            f"color:{COLORS['text_muted']}; font-size:11px; padding:4px 0;")
        form.addRow("", self._hint_label)

        # 별명
        self._name_edit = QLineEdit()
        self._name_edit.setPlaceholderText("표시 이름")
        form.addRow("이름", self._name_edit)

        # URL
        self._url_edit = QLineEdit()
        self._url_edit.setPlaceholderText("https://calendar.google.com/calendar/ical/...")
        form.addRow("URL", self._url_edit)

        # 사용자명 (CalDAV 전용)
        self._user_edit = QLineEdit()
        self._user_edit.setPlaceholderText("email@example.com")
        form.addRow("사용자명", self._user_edit)

        # 비밀번호 (CalDAV 전용)
        self._pass_edit = QLineEdit()
        self._pass_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self._pass_edit.setPlaceholderText("앱 비밀번호")
        form.addRow("비밀번호", self._pass_edit)

        # 동기화 주기
        self._interval_spin = QSpinBox()
        self._interval_spin.setRange(5, 1440)
        self._interval_spin.setValue(30)
        self._interval_spin.setSuffix(" 분")
        form.addRow("동기화 주기", self._interval_spin)

        lay.addLayout(form)

        # ── 색상 선택 ──
        color_row = QHBoxLayout()
        color_row.addWidget(QLabel("색상"))
        self._color_btns: list[QPushButton] = []
        self._selected_color_idx = 0
        for i, c in enumerate(EVENT_COLORS):
            btn = QPushButton()
            btn.setFixedSize(28, 28)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _, idx=i: self._pick_color(idx))
            self._color_btns.append(btn)
            color_row.addWidget(btn)
        color_row.addStretch()
        lay.addLayout(color_row)
        self._apply_color_styles()

        # 초기 힌트
        self._on_type_changed(0)

        # ── 버튼 행 ──
        btn_row = QHBoxLayout()
        test_btn = QPushButton("연결 테스트")
        test_btn.clicked.connect(self._test_connection)
        btn_row.addWidget(test_btn)

        add_btn = QPushButton("추가")
        add_btn.setObjectName("accentButton")
        add_btn.clicked.connect(self._add_account)
        btn_row.addWidget(add_btn)

        btn_row.addStretch()

        close_btn = QPushButton("닫기")
        close_btn.clicked.connect(self.accept)
        btn_row.addWidget(close_btn)
        lay.addLayout(btn_row)

    # ── 타입 변경 시 필드 표시/숨김 ─────────────────────
    def _on_type_changed(self, idx):
        acc_type = self._type_combo.currentData()
        is_ical = (acc_type == TYPE_ICAL)
        is_google = (acc_type == TYPE_GOOGLE)
        is_caldav = acc_type in (TYPE_ICLOUD, TYPE_CALDAV)

        # URL: iCal/CalDAV만
        self._url_edit.setVisible(not is_google)
        # 사용자명/비밀번호: CalDAV만
        self._user_edit.setVisible(is_caldav)
        self._pass_edit.setVisible(is_caldav)

        if is_ical:
            self._hint_label.setText(
                "공개 iCalendar URL (.ics)을 입력하세요.\n"
                "Google Calendar 공유 URL도 자동 변환됩니다.")
            self._url_edit.setPlaceholderText(
                "https://calendar.google.com/calendar/ical/...")
            self._url_edit.setReadOnly(False)
            self._url_edit.setStyleSheet("")
        elif is_google:
            self._hint_label.setText(
                "Google Calendar는 OAuth 2.0 인증을 사용합니다.\n"
                "'추가' 클릭 시 브라우저에서 Google 로그인 화면이 열립니다.\n\n"
                f"⚠️ OAuth 자격 증명 파일 필요: {CREDENTIALS_PATH}\n"
                f"{'✅ 파일 존재' if has_credentials() else '❌ 파일 없음'}")
        elif acc_type == TYPE_ICLOUD:
            self._hint_label.setText(PRESETS["icloud"]["hint"])
            self._url_edit.setText(PRESETS["icloud"]["url"])
            self._url_edit.setReadOnly(True)
            self._url_edit.setStyleSheet(
                f"color:{COLORS['text_muted']}; background:{COLORS['bg_primary']};")
        else:  # custom
            self._hint_label.setText(PRESETS["custom"]["hint"])
            self._url_edit.setText("")
            self._url_edit.setReadOnly(False)
            self._url_edit.setStyleSheet("")
            self._url_edit.setPlaceholderText("https://caldav.example.com/")

    # ── 계정 목록 ───────────────────────────────────────
    def _refresh_list(self):
        while self._list_layout.count():
            item = self._list_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        accounts = self._ctrl.get_accounts()
        if not accounts:
            empty = QLabel("등록된 계정이 없습니다.")
            empty.setStyleSheet(f"color:{COLORS['text_muted']}; padding:16px;")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self._list_layout.addWidget(empty)
            return

        for acc in accounts:
            card = self._make_card(acc)
            self._list_layout.addWidget(card)

    def _make_card(self, acc: Account) -> QFrame:
        card = QFrame()
        card.setObjectName("eventCard")
        cl = QHBoxLayout(card)
        cl.setContentsMargins(12, 8, 12, 8)

        # 표시/숨김 토글
        vis_btn = QPushButton("👁" if acc.enabled else "🚫")
        vis_btn.setFixedSize(28, 28)
        vis_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        vis_btn.setToolTip("표시/숨김 전환")
        vis_btn.setStyleSheet(
            f"QPushButton {{ background:transparent; border:none; font-size:14px; }}"
            f"QPushButton:hover {{ background:rgba(255,255,255,0.1); border-radius:14px; }}")
        vis_btn.clicked.connect(lambda _, a=acc: self._toggle_visibility(a))
        cl.addWidget(vis_btn)

        # 색상 버튼
        color_btn = QPushButton()
        color_btn.setFixedSize(24, 24)
        color_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        color_btn.setToolTip("색상 변경")
        color_btn.setStyleSheet(
            f"QPushButton {{ background:{acc.color}; border:2px solid rgba(255,255,255,0.15); border-radius:12px; }}"
            f"QPushButton:hover {{ border-color:white; }}")
        color_btn.clicked.connect(lambda _, a=acc, b=color_btn: self._change_color(a, b))
        cl.addWidget(color_btn)

        # 정보
        info = QVBoxLayout()
        type_label = {
            TYPE_ICAL: "📅", TYPE_GOOGLE: "🔵",
            TYPE_ICLOUD: "☁️", TYPE_CALDAV: "🔧",
        }.get(acc.account_type, "📅")
        ro = " (읽기전용)" if acc.is_readonly else ""
        name_text = f"{type_label} {acc.name}{ro}"
        name_lbl = QLabel(name_text)
        name_lbl.setFont(QFont("Malgun Gothic", 11, QFont.Weight.Bold))
        if not acc.enabled:
            name_lbl.setStyleSheet(f"color:{COLORS['text_muted']};")
        info.addWidget(name_lbl)

        url_text = acc.url[:50] + "..." if len(acc.url) > 50 else acc.url
        url_lbl = QLabel(url_text)
        url_lbl.setStyleSheet(f"color:{COLORS['text_muted']}; font-size:10px;")
        info.addWidget(url_lbl)

        sync_text = acc.last_sync[:19] if acc.last_sync else "아직 동기화 안됨"
        sync_lbl = QLabel(f"마지막: {sync_text} | 주기: {acc.sync_interval_min}분")
        sync_lbl.setStyleSheet(f"color:{COLORS['text_secondary']}; font-size:10px;")
        info.addWidget(sync_lbl)
        cl.addLayout(info, stretch=1)

        # 동기화 버튼
        sync_btn = QPushButton("동기화")
        sync_btn.setFixedWidth(60)
        sync_btn.setStyleSheet(
            f"QPushButton {{ color:#4fc3f7; background:{COLORS['bg_tertiary']}; "
            f"border:1px solid #4fc3f7; border-radius:4px; }}"
            f"QPushButton:hover {{ background:#4fc3f7; color:white; }}")
        sync_btn.clicked.connect(lambda _, a=acc: self._sync_account(a))
        cl.addWidget(sync_btn)

        # 삭제 버튼
        del_btn = QPushButton("삭제")
        del_btn.setFixedWidth(50)
        del_btn.setStyleSheet(
            f"QPushButton {{ color:{COLORS['accent']}; background:{COLORS['bg_tertiary']}; "
            f"border:1px solid {COLORS['accent']}; border-radius:4px; }}"
            f"QPushButton:hover {{ background:{COLORS['accent']}; color:white; }}")
        del_btn.clicked.connect(lambda _, a=acc: self._delete_account(a))
        cl.addWidget(del_btn)

        return card

    # ── 계정 동작 ───────────────────────────────────────
    def _toggle_visibility(self, acc: Account):
        acc.enabled = not acc.enabled
        self._ctrl.update_account(acc)
        self._refresh_list()

    def _change_color(self, acc: Account, btn: QPushButton):
        popup = QMenu(self)
        grid_widget = QWidget()
        grid_layout = QHBoxLayout(grid_widget)
        grid_layout.setContentsMargins(6, 6, 6, 6)
        grid_layout.setSpacing(4)
        for c in EVENT_COLORS:
            cbtn = QPushButton()
            cbtn.setFixedSize(26, 26)
            cbtn.setCursor(Qt.CursorShape.PointingHandCursor)
            is_current = (c == acc.color)
            cbtn.setStyleSheet(
                f"QPushButton {{ background:{c}; border-radius:13px; "
                f"border:{'3px solid white' if is_current else '2px solid transparent'}; }}"
                f"QPushButton:hover {{ border-color:rgba(255,255,255,0.7); }}")
            cbtn.clicked.connect(
                lambda _, color=c, p=popup: self._apply_color(acc, color, p))
            grid_layout.addWidget(cbtn)
        wa = QWidgetAction(popup)
        wa.setDefaultWidget(grid_widget)
        popup.addAction(wa)
        popup.exec(btn.mapToGlobal(btn.rect().bottomLeft()))

    def _apply_color(self, acc: Account, color: str, popup: QMenu):
        popup.close()
        acc.color = color
        self._ctrl.update_account(acc)
        self._ctrl.update_account_event_colors(acc.id, color)
        self._refresh_list()

    def _sync_account(self, acc: Account):
        try:
            count, err = self._ctrl.sync_account(
                acc, self._center_year)
            if err:
                QMessageBox.warning(self, "동기화 실패", f"❌ {err}")
            else:
                QMessageBox.information(
                    self, "동기화 완료",
                    f"✅ '{acc.name}' 동기화 완료!\n{count}개 이벤트")
            self._refresh_list()
        except Exception as e:
            QMessageBox.critical(self, "동기화 오류", f"오류: {e}")

    def _delete_account(self, acc: Account):
        r = QMessageBox.question(
            self, "삭제 확인",
            f"'{acc.name}' 계정과 관련 일정을 모두 삭제하시겠습니까?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if r == QMessageBox.StandardButton.Yes:
            self._ctrl.delete_account(acc.id)
            self._refresh_list()

    # ── 색상 선택 ───────────────────────────────────────
    def _pick_color(self, idx: int):
        self._selected_color_idx = idx
        self._apply_color_styles()

    def _apply_color_styles(self):
        for i, btn in enumerate(self._color_btns):
            c = EVENT_COLORS[i]
            if i == self._selected_color_idx:
                btn.setStyleSheet(
                    f"QPushButton {{ background:{c}; border:3px solid white; border-radius:14px; }}")
            else:
                btn.setStyleSheet(
                    f"QPushButton {{ background:{c}; border:2px solid transparent; border-radius:14px; }}"
                    f"QPushButton:hover {{ border-color:rgba(255,255,255,0.5); }}")

    # ── 연결 테스트 ─────────────────────────────────────
    def _test_connection(self):
        acc_type = self._type_combo.currentData()
        if acc_type == TYPE_ICAL:
            url = self._url_edit.text().strip()
            if not url:
                QMessageBox.warning(self, "알림", "URL을 입력하세요.")
                return
            try:
                from src.utils.ical import import_from_url
                events = import_from_url(self._normalize_url(url))
                QMessageBox.information(
                    self, "연결 성공",
                    f"✅ iCal URL 접속 성공!\n{len(events)}개 이벤트 발견")
            except Exception as e:
                QMessageBox.critical(self, "연결 실패", f"❌ {e}")
        elif acc_type == TYPE_GOOGLE:
            if not has_credentials():
                QMessageBox.warning(self, "OAuth 자격 증명 없음",
                                    get_credentials_setup_guide())
                return
            try:
                client = GoogleCalendarClient()
                client.connect()
                calendars = client.list_calendars()
                cal_list = "\n".join(f"  • {name}" for name, _ in calendars)
                QMessageBox.information(
                    self, "연결 성공",
                    f"✅ Google Calendar 연결 성공!\n\n"
                    f"캘린더 ({len(calendars)}개):\n{cal_list}")
            except Exception as e:
                QMessageBox.critical(self, "연결 실패", f"❌ {e}")
        else:
            acc = self._build_account()
            if not acc.url or not acc.username or not acc.password:
                QMessageBox.warning(self, "알림", "URL, 사용자명, 비밀번호를 모두 입력하세요.")
                return
            try:
                client = CalDAVClient(acc)
                client.connect()
                calendars = client.list_calendars()
                cal_list = "\n".join(f"  • {name}" for name, _ in calendars)
                QMessageBox.information(
                    self, "연결 성공",
                    f"✅ CalDAV 연결 성공!\n\n"
                    f"캘린더 ({len(calendars)}개):\n{cal_list}")
            except Exception as e:
                QMessageBox.critical(self, "연결 실패", f"❌ {e}")

    # ── 계정 추가 ───────────────────────────────────────
    def _build_account(self) -> Account:
        return Account(
            name=self._name_edit.text().strip(),
            account_type=self._type_combo.currentData(),
            url=self._url_edit.text().strip(),
            username=self._user_edit.text().strip(),
            password=self._pass_edit.text().strip(),
            color=EVENT_COLORS[self._selected_color_idx],
            sync_interval_min=self._interval_spin.value(),
        )

    @staticmethod
    def _normalize_url(url: str) -> str:
        """Google Calendar 웹 공유 URL → iCal URL 자동 변환."""
        import base64
        from urllib.parse import urlparse, parse_qs, quote

        parsed = urlparse(url)
        if parsed.hostname and "calendar.google.com" in parsed.hostname and "cid=" in url:
            qs = parse_qs(parsed.query)
            cid_list = qs.get("cid", [])
            if cid_list:
                try:
                    raw = cid_list[0]
                    raw += "=" * (-len(raw) % 4)
                    calendar_id = base64.b64decode(raw).decode("utf-8")
                    return (
                        f"https://calendar.google.com/calendar/ical/"
                        f"{quote(calendar_id, safe='@')}/public/basic.ics")
                except Exception:
                    pass
        return url

    def _add_account(self):
        acc_type = self._type_combo.currentData()
        name = self._name_edit.text().strip()

        if not name:
            QMessageBox.warning(self, "알림", "이름을 입력하세요.")
            return

        if acc_type == TYPE_ICAL:
            self._add_ical_account(name)
        elif acc_type == TYPE_GOOGLE:
            self._add_google_account(name)
        else:
            self._add_caldav_account(name)

    def _add_ical_account(self, name: str):
        url = self._url_edit.text().strip()
        if not url:
            QMessageBox.warning(self, "알림", "URL을 입력하세요.")
            return
        original_url = url
        url = self._normalize_url(url)
        if url != original_url:
            QMessageBox.information(
                self, "URL 자동 변환",
                f"웹 공유 URL이 iCal URL로 변환되었습니다.")

        acc = Account(
            name=name, account_type=TYPE_ICAL, url=url,
            color=EVENT_COLORS[self._selected_color_idx],
            sync_interval_min=self._interval_spin.value(),
        )
        try:
            acc_id = self._ctrl.add_account(acc)
            self._clear_form()
            QMessageBox.information(self, "추가 완료",
                                    f"'{name}' 구독이 추가되었습니다.\n첫 동기화를 실행합니다.")
            acc.id = acc_id
            self._sync_account(acc)
        except Exception as e:
            QMessageBox.critical(self, "오류", f"추가 실패: {e}")

    def _add_google_account(self, name: str):
        if not has_credentials():
            QMessageBox.warning(self, "OAuth 자격 증명 없음",
                                get_credentials_setup_guide())
            return
        try:
            client = GoogleCalendarClient()
            client.connect()
            calendars = client.list_calendars()
            acc = Account(
                name=name, account_type=TYPE_GOOGLE,
                url="https://www.googleapis.com/calendar/v3/",
                username="google-oauth", password="oauth-token",
                color=EVENT_COLORS[self._selected_color_idx],
            )
            acc_id = self._ctrl.add_account(acc)
            self._clear_form()
            QMessageBox.information(
                self, "추가 완료",
                f"✅ '{name}' Google 계정 추가!\n"
                f"캘린더 {len(calendars)}개 발견. 동기화 시작...")
            acc.id = acc_id
            self._sync_account(acc)
        except Exception as e:
            QMessageBox.critical(self, "추가 실패", f"오류: {e}")

    def _add_caldav_account(self, name: str):
        acc = self._build_account()
        if not acc.url or not acc.username or not acc.password:
            QMessageBox.warning(self, "알림", "URL, 사용자명, 비밀번호를 모두 입력하세요.")
            return
        try:
            client = CalDAVClient(acc)
            client.connect()
            calendars = client.list_calendars()
            if calendars:
                acc.default_calendar = calendars[0][1]
            acc_id = self._ctrl.add_account(acc)
            self._clear_form()
            QMessageBox.information(
                self, "추가 완료",
                f"'{name}' 계정 추가 완료!\n"
                f"캘린더 {len(calendars)}개. 동기화 시작...")
            acc.id = acc_id
            self._sync_account(acc)
        except Exception as e:
            QMessageBox.critical(self, "추가 실패", f"오류: {e}")

    def _clear_form(self):
        self._name_edit.clear()
        self._url_edit.clear()
        self._user_edit.clear()
        self._pass_edit.clear()
        self._selected_color_idx = (self._selected_color_idx + 1) % len(EVENT_COLORS)
        self._apply_color_styles()
        self._refresh_list()
