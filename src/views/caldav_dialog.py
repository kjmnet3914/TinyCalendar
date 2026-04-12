"""CalDAV 계정 관리 다이얼로그"""
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QFormLayout,
    QLabel, QLineEdit, QPushButton, QFrame,
    QComboBox, QScrollArea, QWidget, QMessageBox,
    QMenu, QWidgetAction,
)

from src.utils.caldav_client import CalDAVClient, CalDAVAccount, PRESETS
from src.utils.google_client import (
    has_credentials, get_credentials_setup_guide,
    GoogleCalendarClient, CREDENTIALS_PATH,
)
from src.controllers.calendar_controller import CalendarController
from src.views.styles import COLORS, EVENT_COLORS


class CalDAVDialog(QDialog):
    """CalDAV 계정 설정 다이얼로그"""

    def __init__(self, parent, ctrl: CalendarController,
                 center_year: int = None):
        super().__init__(parent)
        self._ctrl = ctrl
        self._db = ctrl.db
        self._center_year = center_year
        self.setWindowTitle("CalDAV 계정 관리")
        self.setMinimumSize(550, 550)
        self._build_ui()
        self._refresh_list()

    def _build_ui(self):
        lay = QVBoxLayout(self)
        lay.setSpacing(12)

        title = QLabel("CalDAV 계정 관리")
        title.setFont(QFont("Malgun Gothic", 16, QFont.Weight.Bold))
        lay.addWidget(title)

        desc = QLabel("Google Calendar, iCloud 등 CalDAV 서버에 연결하여\n"
                       "일정을 읽고 쓸 수 있습니다.")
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

        # 서버 유형
        self._type_combo = QComboBox()
        for key, preset in PRESETS.items():
            self._type_combo.addItem(preset["name"], key)
        self._type_combo.currentIndexChanged.connect(self._on_type_changed)
        form.addRow("서버", self._type_combo)

        # 힌트
        self._hint_label = QLabel()
        self._hint_label.setWordWrap(True)
        self._hint_label.setStyleSheet(
            f"color:{COLORS['text_muted']}; font-size:11px; padding:4px 0;")
        form.addRow("", self._hint_label)

        # 별명
        self._name_edit = QLineEdit()
        self._name_edit.setPlaceholderText("내 Google Calendar")
        form.addRow("별명", self._name_edit)

        # URL
        self._url_edit = QLineEdit()
        form.addRow("URL", self._url_edit)

        # 사용자명
        self._user_edit = QLineEdit()
        self._user_edit.setPlaceholderText("email@gmail.com")
        form.addRow("사용자명", self._user_edit)

        # 비밀번호
        self._pass_edit = QLineEdit()
        self._pass_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self._pass_edit.setPlaceholderText("앱 비밀번호")
        form.addRow("비밀번호", self._pass_edit)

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

        # 초기 힌트 설정
        self._on_type_changed(0)

        # ── 버튼 행 ──
        btn_row = QHBoxLayout()
        test_btn = QPushButton("연결 테스트")
        test_btn.clicked.connect(self._test_connection)
        btn_row.addWidget(test_btn)

        add_btn = QPushButton("계정 추가")
        add_btn.setObjectName("accentButton")
        add_btn.clicked.connect(self._add_account)
        btn_row.addWidget(add_btn)

        btn_row.addStretch()

        close_btn = QPushButton("닫기")
        close_btn.clicked.connect(self.accept)
        btn_row.addWidget(close_btn)
        lay.addLayout(btn_row)

    # ── 색상 선택 ────────────────────────────────────
    def _pick_color(self, idx: int):
        self._selected_color_idx = idx
        self._apply_color_styles()

    def _apply_color_styles(self):
        for i, btn in enumerate(self._color_btns):
            c = EVENT_COLORS[i]
            if i == self._selected_color_idx:
                btn.setStyleSheet(
                    f"QPushButton {{ background:{c}; border:3px solid white; border-radius:14px; }}"
                )
            else:
                btn.setStyleSheet(
                    f"QPushButton {{ background:{c}; border:2px solid transparent; border-radius:14px; }}"
                    f"QPushButton:hover {{ border-color:rgba(255,255,255,0.5); }}"
                )

    def _on_type_changed(self, idx):
        key = self._type_combo.currentData()
        preset = PRESETS[key]
        is_google = (key == "google")

        # Google은 OAuth로 인증하므로 URL/사용자명/비밀번호 숨기기
        self._url_edit.setVisible(not is_google)
        self._user_edit.setVisible(not is_google)
        self._pass_edit.setVisible(not is_google)
        # 부모 QFormLayout 레이블도 숨기기
        form = self._url_edit.parent().layout() if self._url_edit.parent() else None

        if is_google:
            self._hint_label.setText(
                "Google Calendar는 OAuth 2.0 인증을 사용합니다.\n"
                "'계정 추가' 클릭 시 브라우저에서 Google 로그인 화면이 열립니다.\n\n"
                f"⚠️ 선행 작업: OAuth 자격 증명 파일이 필요합니다.\n"
                f"파일 경로: {CREDENTIALS_PATH}\n"
                f"{'\u2705 파일 존재' if has_credentials() else '\u274c 파일 없음 - 아래 안내 참고'}"
            )
            self._url_edit.setText("")
        else:
            self._hint_label.setText(preset["hint"])
            self._url_edit.setText(preset["url"])
            if key != "custom":
                self._url_edit.setReadOnly(True)
                self._url_edit.setStyleSheet(
                    f"color:{COLORS['text_muted']}; background:{COLORS['bg_primary']};")
            else:
                self._url_edit.setReadOnly(False)
                self._url_edit.setStyleSheet("")
                self._url_edit.setPlaceholderText("https://caldav.example.com/")

    def _refresh_list(self):
        # 기존 위젯 제거
        while self._list_layout.count():
            item = self._list_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        accounts = self._db.get_all_caldav_accounts()
        if not accounts:
            empty = QLabel("등록된 CalDAV 계정이 없습니다.")
            empty.setStyleSheet(f"color:{COLORS['text_muted']}; padding:16px;")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self._list_layout.addWidget(empty)
            return

        for acc in accounts:
            card = self._make_card(acc)
            self._list_layout.addWidget(card)

    def _make_card(self, acc: CalDAVAccount) -> QFrame:
        card = QFrame()
        card.setObjectName("eventCard")
        if not acc.enabled:
            card.setStyleSheet("QFrame#eventCard { opacity: 0.5; }")
        cl = QHBoxLayout(card)
        cl.setContentsMargins(12, 8, 12, 8)

        # 표시/숨김 토글 버튼
        vis_btn = QPushButton("👁" if acc.enabled else "🚫")
        vis_btn.setFixedSize(28, 28)
        vis_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        vis_btn.setToolTip("표시/숨김 전환")
        vis_btn.setStyleSheet(
            f"QPushButton {{ background:transparent; border:none; font-size:14px; }}"
            f"QPushButton:hover {{ background:rgba(255,255,255,0.1); border-radius:14px; }}"
        )
        vis_btn.clicked.connect(lambda _, a=acc: self._toggle_visibility(a))
        cl.addWidget(vis_btn)

        # 색상 버튼 (클릭 → 색상 변경 팝업)
        color_btn = QPushButton()
        color_btn.setFixedSize(24, 24)
        color_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        color_btn.setToolTip("색상 변경")
        color_btn.setStyleSheet(
            f"QPushButton {{ background:{acc.color}; border:2px solid rgba(255,255,255,0.15); border-radius:12px; }}"
            f"QPushButton:hover {{ border-color:white; }}"
        )
        color_btn.clicked.connect(lambda _, a=acc, b=color_btn: self._change_color(a, b))
        cl.addWidget(color_btn)

        # 정보
        info = QVBoxLayout()
        name_text = f"{acc.name}  ({PRESETS.get(acc.server_type, {}).get('name', acc.server_type)})"
        name_lbl = QLabel(name_text)
        name_lbl.setFont(QFont("Malgun Gothic", 11, QFont.Weight.Bold))
        if not acc.enabled:
            name_lbl.setStyleSheet(f"color:{COLORS['text_muted']};")
        info.addWidget(name_lbl)

        user_lbl = QLabel(acc.username)
        user_lbl.setStyleSheet(f"color:{COLORS['text_muted']}; font-size:10px;")
        info.addWidget(user_lbl)
        cl.addLayout(info, stretch=1)

        # 동기화 버튼
        sync_btn = QPushButton("동기화")
        sync_btn.setFixedWidth(60)
        sync_btn.setStyleSheet(
            f"QPushButton {{ color:#4fc3f7; background:{COLORS['bg_tertiary']}; "
            f"border:1px solid #4fc3f7; border-radius:4px; }}"
            f"QPushButton:hover {{ background:#4fc3f7; color:white; }}"
        )
        sync_btn.clicked.connect(lambda _, a=acc: self._sync_account(a))
        cl.addWidget(sync_btn)

        # 삭제 버튼
        del_btn = QPushButton("삭제")
        del_btn.setFixedWidth(50)
        del_btn.setStyleSheet(
            f"QPushButton {{ color:{COLORS['accent']}; background:{COLORS['bg_tertiary']}; "
            f"border:1px solid {COLORS['accent']}; border-radius:4px; }}"
            f"QPushButton:hover {{ background:{COLORS['accent']}; color:white; }}"
        )
        del_btn.clicked.connect(lambda _, a=acc: self._delete_account(a))
        cl.addWidget(del_btn)

        return card

    def _change_color(self, acc: CalDAVAccount, btn: QPushButton):
        """기존 계정의 색상을 변경하는 팝업 메뉴."""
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
                f"QPushButton:hover {{ border-color:rgba(255,255,255,0.7); }}"
            )
            cbtn.clicked.connect(
                lambda _, color=c, p=popup: self._apply_new_color(acc, color, p)
            )
            grid_layout.addWidget(cbtn)

        wa = QWidgetAction(popup)
        wa.setDefaultWidget(grid_widget)
        popup.addAction(wa)
        popup.exec(btn.mapToGlobal(btn.rect().bottomLeft()))

    def _apply_new_color(self, acc: CalDAVAccount, color: str, popup: QMenu):
        """선택된 색상을 계정에 적용하고 DB 업데이트."""
        popup.close()
        acc.color = color
        self._db.update_caldav_account(acc)
        self._db.update_events_color_by_caldav_account(acc.id, color)
        self._refresh_list()

    def _toggle_visibility(self, acc: CalDAVAccount):
        """계정 표시/숨김 전환."""
        acc.enabled = not acc.enabled
        self._db.update_caldav_account(acc)
        self._refresh_list()

    def _build_account(self) -> CalDAVAccount:
        """현재 폼에서 CalDAVAccount 생성."""
        return CalDAVAccount(
            name=self._name_edit.text().strip(),
            server_type=self._type_combo.currentData(),
            url=self._url_edit.text().strip(),
            username=self._user_edit.text().strip(),
            password=self._pass_edit.text().strip(),
            color=EVENT_COLORS[self._selected_color_idx],
        )

    def _test_connection(self):
        key = self._type_combo.currentData()
        if key == "google":
            # Google은 OAuth 테스트
            self._test_google()
            return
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
                f"✅ CalDAV 서버에 연결되었습니다!\n\n"
                f"발견된 캘린더 ({len(calendars)}개):\n{cal_list}"
            )
        except Exception as e:
            QMessageBox.critical(self, "연결 실패", f"❌ {e}")

    def _test_google(self):
        """구글 OAuth 연결 테스트."""
        if not has_credentials():
            QMessageBox.warning(
                self, "OAuth 자격 증명 없음",
                get_credentials_setup_guide()
            )
            return
        try:
            client = GoogleCalendarClient()
            client.connect()
            calendars = client.list_calendars()
            cal_list = "\n".join(f"  • {name}" for name, _ in calendars)
            QMessageBox.information(
                self, "연결 성공",
                f"✅ Google Calendar API 연결 성공!\n\n"
                f"발견된 캘린더 ({len(calendars)}개):\n{cal_list}"
            )
        except Exception as e:
            QMessageBox.critical(self, "연결 실패", f"❌ {e}")

    def _add_account(self):
        key = self._type_combo.currentData()
        if key == "google":
            self._add_google_account()
            return

        acc = self._build_account()
        if not acc.name or not acc.url or not acc.username or not acc.password:
            QMessageBox.warning(self, "알림", "모든 필드를 입력하세요.")
            return
        try:
            client = CalDAVClient(acc)
            client.connect()
            calendars = client.list_calendars()
            if calendars:
                acc.default_calendar = calendars[0][1]

            self._db.add_caldav_account(acc)
            self._name_edit.clear()
            self._user_edit.clear()
            self._pass_edit.clear()
            self._selected_color_idx = (self._selected_color_idx + 1) % len(EVENT_COLORS)
            self._apply_color_styles()
            self._refresh_list()

            QMessageBox.information(
                self, "추가 완료",
                f"'{acc.name}' 계정이 추가되었습니다.\n"
                f"캘린더 {len(calendars)}개 발견.\n\n"
                f"동기화를 실행합니다..."
            )
            accounts = self._db.get_all_caldav_accounts()
            new_acc = [a for a in accounts if a.username == acc.username]
            if new_acc:
                self._sync_account(new_acc[-1])
        except Exception as e:
            QMessageBox.critical(self, "추가 실패", f"오류: {e}")

    def _add_google_account(self):
        """구글 OAuth 계정 추가."""
        name = self._name_edit.text().strip()
        if not name:
            QMessageBox.warning(self, "알림", "별명을 입력하세요.")
            return
        if not has_credentials():
            QMessageBox.warning(
                self, "OAuth 자격 증명 없음",
                get_credentials_setup_guide()
            )
            return

        try:
            # OAuth 인증 (브라우저 열림)
            client = GoogleCalendarClient()
            client.connect()
            calendars = client.list_calendars()

            acc = CalDAVAccount(
                name=name,
                server_type="google",
                url="https://www.googleapis.com/calendar/v3/",
                username="google-oauth",
                password="oauth-token",
                color=EVENT_COLORS[self._selected_color_idx],
            )
            self._db.add_caldav_account(acc)
            self._name_edit.clear()
            self._selected_color_idx = (self._selected_color_idx + 1) % len(EVENT_COLORS)
            self._apply_color_styles()
            self._refresh_list()

            QMessageBox.information(
                self, "추가 완료",
                f"✅ '{name}' Google 계정이 추가되었습니다!\n"
                f"캘린더 {len(calendars)}개 발견.\n\n"
                f"동기화를 실행합니다..."
            )
            accounts = self._db.get_all_caldav_accounts()
            new_acc = [a for a in accounts if a.name == name]
            if new_acc:
                self._sync_account(new_acc[-1])
        except Exception as e:
            QMessageBox.critical(self, "추가 실패", f"오류: {e}")

    def _delete_account(self, acc: CalDAVAccount):
        r = QMessageBox.question(
            self, "삭제 확인",
            f"'{acc.name}' 계정을 삭제하시겠습니까?\n"
            f"연관된 로컬 이벤트도 함께 삭제됩니다.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if r == QMessageBox.StandardButton.Yes:
            self._db.delete_events_by_caldav_account(acc.id)
            self._db.delete_caldav_account(acc.id)
            self._refresh_list()

    def _sync_account(self, acc: CalDAVAccount):
        """계정 동기화 실행."""
        try:
            count, err = self._ctrl.sync_caldav_account(
                acc, self._center_year)
            if err:
                QMessageBox.warning(self, "동기화 실패", f"❌ {err}")
            else:
                QMessageBox.information(
                    self, "동기화 완료",
                    f"✅ '{acc.name}' 동기화 완료!\n{count}개 이벤트 가져옴."
                )
        except Exception as e:
            QMessageBox.critical(self, "동기화 오류", f"오류: {e}")
