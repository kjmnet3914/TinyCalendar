"""계정 관리 통합 다이얼로그 — iCal 구독 / Google / CalDAV"""
from PySide6.QtCore import Qt, QSettings, QThread, Signal, QTimer
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout,
    QLabel, QLineEdit, QPushButton, QFrame,
    QComboBox, QSpinBox, QScrollArea, QWidget, QMessageBox,
    QMenu, QWidgetAction, QSplitter, QSizePolicy, QProgressBar,
)

from src.models.account import Account, TYPE_ICAL, TYPE_GOOGLE, TYPE_ICLOUD, TYPE_CALDAV
from src.utils.caldav_client import CalDAVClient, PRESETS
from src.utils.google_client import (
    has_credentials, get_credentials_setup_guide,
    GoogleCalendarClient, CREDENTIALS_PATH,
)
from src.controllers.calendar_controller import CalendarController
from src.views.styles import COLORS, EVENT_COLORS

FONT = "Malgun Gothic"

ACCOUNT_TYPES = [
    (TYPE_ICAL,    "iCal 구독 (읽기전용)"),
    (TYPE_GOOGLE,  "Google Calendar"),
    (TYPE_ICLOUD,  "Apple iCloud"),
    (TYPE_CALDAV,  "CalDAV (사용자 지정)"),
]

TYPE_LABELS = {
    TYPE_ICAL: "iCal", TYPE_GOOGLE: "G",
    TYPE_ICLOUD: "iC", TYPE_CALDAV: "DAV",
}
TYPE_LABEL_COLORS = {
    TYPE_ICAL: "#5b9bd5", TYPE_GOOGLE: "#4285f4",
    TYPE_ICLOUD: "#a2aaad", TYPE_CALDAV: "#f39c12",
}

_STYLE = f"""
QDialog {{ background:{COLORS['bg_primary']}; color:{COLORS['text_primary']}; }}
QLabel {{ color:{COLORS['text_primary']}; font-family:"{FONT}"; }}
QLineEdit, QComboBox, QSpinBox {{
    background:{COLORS['bg_tertiary']}; color:{COLORS['text_primary']};
    border:1px solid {COLORS['border']}; border-radius:6px;
    padding:7px 10px; font-size:13px; font-family:"{FONT}";
}}
QLineEdit:focus, QComboBox:focus {{ border-color:{COLORS['accent']}; }}
QScrollArea {{ border:none; background:transparent; }}
QScrollBar:vertical {{ width:6px; background:transparent; }}
QScrollBar::handle:vertical {{ background:{COLORS['border']}; border-radius:3px; min-height:30px; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height:0; }}
"""


def _btn_style(color, bg="transparent", bold=False):
    w = "font-weight:bold;" if bold else ""
    return (
        f"QPushButton {{ color:{color}; background:{bg}; "
        f"border:1px solid {color}; border-radius:5px; "
        f"padding:6px 16px; font-size:13px; font-family:'{FONT}'; {w} }}"
        f"QPushButton:hover {{ background:{color}; color:white; }}")


class _SyncWorker(QThread):
    """비동기 동기화 워커."""
    progress = Signal(str, int, int)   # (계정이름, 현재인덱스, 전체수)
    done = Signal(list)                # 결과 리스트

    def __init__(self, ctrl, accounts, center_year):
        super().__init__()
        self._ctrl = ctrl
        self._accounts = accounts
        self._center_year = center_year

    def run(self):
        results = []
        total = len(self._accounts)
        for i, acc in enumerate(self._accounts):
            self.progress.emit(acc.name, i + 1, total)
            count, err = self._ctrl.sync_account(acc, self._center_year)
            results.append((acc.name, count, err))
        self.done.emit(results)


class AccountDialog(QDialog):

    def __init__(self, parent, ctrl: CalendarController,
                 center_year: int = None):
        super().__init__(parent)
        self._ctrl = ctrl
        self._center_year = center_year
        self.setWindowTitle("계정 관리")
        self.setMinimumSize(1060, 520)
        # 독립 윈도우처럼 동작 (부모 크기 제약 무시)
        self.setWindowFlags(
            Qt.WindowType.Window
            | Qt.WindowType.WindowCloseButtonHint
            | Qt.WindowType.WindowMinMaxButtonsHint
        )
        self.setStyleSheet(_STYLE)
        self._editing_account = None  # 수정 중인 계정
        self._settings = QSettings("TinyCalendar", "AccountDialog")
        self._build_ui()
        self._restore_geometry()
        # 다이얼로그 표시 후 목록 로드 (응답없음 방지)
        QTimer.singleShot(0, self._refresh_list)

    # ══════════════════════════════════════════════════
    #  UI
    # ══════════════════════════════════════════════════
    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self._splitter = splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setHandleWidth(1)
        splitter.setStyleSheet(
            f"QSplitter::handle {{ background:{COLORS['border']}; }}")

        # ════ 왼쪽: 등록된 계정 ════
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(20, 18, 12, 18)
        ll.setSpacing(10)

        hdr = QHBoxLayout()
        t = QLabel("등록된 계정")
        t.setFont(QFont(FONT, 14, QFont.Weight.Bold))
        hdr.addWidget(t)
        hdr.addStretch()
        sync_all = QPushButton("전체 동기화")
        sync_all.setCursor(Qt.CursorShape.PointingHandCursor)
        sync_all.setStyleSheet(_btn_style("{COLORS['info']}"))
        sync_all.clicked.connect(self._sync_all)
        hdr.addWidget(sync_all)
        ll.addLayout(hdr)

        # 진행바 영역
        self._progress_wrap = QWidget()
        self._progress_wrap.setVisible(False)
        pw = QVBoxLayout(self._progress_wrap)
        pw.setContentsMargins(0, 0, 0, 0)
        pw.setSpacing(4)
        self._progress_label = QLabel()
        self._progress_label.setFont(QFont(FONT, 10))
        self._progress_label.setStyleSheet(f"color:{COLORS['text_secondary']};")
        pw.addWidget(self._progress_label)
        self._progress_bar = QProgressBar()
        self._progress_bar.setFixedHeight(6)
        self._progress_bar.setTextVisible(False)
        self._progress_bar.setStyleSheet(
            f"QProgressBar {{ background:{COLORS['bg_tertiary']}; border:none; border-radius:3px; }}"
            f"QProgressBar::chunk {{ background:{COLORS['info']}; border-radius:3px; }}")
        pw.addWidget(self._progress_bar)
        ll.addWidget(self._progress_wrap)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._list_widget = QWidget()
        self._list_layout = QVBoxLayout(self._list_widget)
        self._list_layout.setContentsMargins(0, 0, 4, 0)
        self._list_layout.setSpacing(6)
        self._list_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        scroll.setWidget(self._list_widget)
        ll.addWidget(scroll, stretch=1)

        # ════ 오른쪽: 새 계정 추가 ════
        right = QWidget()
        right.setStyleSheet(f"background:{COLORS['bg_secondary']};")
        rl = QVBoxLayout(right)
        rl.setContentsMargins(16, 18, 20, 18)
        rl.setSpacing(10)

        self._right_title = QLabel("새 계정 추가")
        self._right_title.setFont(QFont(FONT, 14, QFont.Weight.Bold))
        rl.addWidget(self._right_title)

        # 타입
        self._type_combo = QComboBox()
        self._type_combo.setMinimumHeight(34)
        for key, label in ACCOUNT_TYPES:
            self._type_combo.addItem(f"[{TYPE_LABELS.get(key, '')}]  {label}", key)
        self._type_combo.currentIndexChanged.connect(self._on_type_changed)
        rl.addWidget(self._add_field("타입", self._type_combo))

        # 힌트
        self._hint_label = QLabel()
        self._hint_label.setWordWrap(True)
        self._hint_label.setStyleSheet(
            f"color:{COLORS['text_muted']}; font-size:11px; padding:6px 8px; "
            f"background:{COLORS['bg_primary']}; border-radius:6px; font-family:'{FONT}';")
        rl.addWidget(self._hint_label)

        # 이름
        self._name_edit = QLineEdit()
        self._name_edit.setMinimumHeight(34)
        self._name_edit.setPlaceholderText("표시 이름")
        rl.addWidget(self._add_field("이름", self._name_edit))

        # URL
        self._url_wrap = QWidget()
        self._url_edit = QLineEdit()
        self._url_edit.setMinimumHeight(34)
        self._url_edit.setPlaceholderText("https://...")
        uw = QVBoxLayout(self._url_wrap)
        uw.setContentsMargins(0, 0, 0, 0)
        uw.addWidget(self._add_field("URL", self._url_edit))
        rl.addWidget(self._url_wrap)

        # 사용자명 + 비밀번호
        self._cred_wrap = QWidget()
        cw = QHBoxLayout(self._cred_wrap)
        cw.setContentsMargins(0, 0, 0, 0)
        cw.setSpacing(8)
        self._user_edit = QLineEdit()
        self._user_edit.setMinimumHeight(34)
        self._user_edit.setPlaceholderText("email@example.com")
        cw.addWidget(self._add_field("사용자명", self._user_edit))
        self._pass_edit = QLineEdit()
        self._pass_edit.setMinimumHeight(34)
        self._pass_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self._pass_edit.setPlaceholderText("앱 비밀번호")
        cw.addWidget(self._add_field("비밀번호", self._pass_edit))
        rl.addWidget(self._cred_wrap)

        # 색상 + 주기
        opt_row = QHBoxLayout()
        opt_row.setSpacing(6)
        self._color_btns: list[QPushButton] = []
        self._selected_color_idx = 0
        for i, c in enumerate(EVENT_COLORS):
            btn = QPushButton()
            btn.setFixedSize(24, 24)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _, idx=i: self._pick_color(idx))
            self._color_btns.append(btn)
            opt_row.addWidget(btn)
        self._apply_color_styles()
        opt_row.addSpacing(12)
        lbl = QLabel("주기")
        lbl.setStyleSheet(f"color:{COLORS['text_secondary']}; font-size:11px;")
        opt_row.addWidget(lbl)
        self._interval_spin = QSpinBox()
        self._interval_spin.setRange(5, 1440)
        self._interval_spin.setValue(30)
        self._interval_spin.setSuffix(" 분")
        self._interval_spin.setFixedWidth(80)
        self._interval_spin.setMinimumHeight(30)
        opt_row.addWidget(self._interval_spin)
        opt_row.addStretch()
        rl.addLayout(opt_row)

        rl.addStretch()

        # 버튼 행
        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        test_btn = QPushButton("테스트")
        test_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        test_btn.setStyleSheet(_btn_style(COLORS['text_secondary']))
        test_btn.clicked.connect(self._test_connection)
        btn_row.addWidget(test_btn)
        self._submit_btn = QPushButton("추가")
        self._submit_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._submit_btn.setStyleSheet(
            f"QPushButton {{ color:white; background:{COLORS['accent']}; border:none; "
            f"border-radius:5px; padding:7px 24px; font-size:13px; font-weight:bold; "
            f"font-family:'{FONT}'; }}"
            f"QPushButton:hover {{ background:{COLORS['accent_hover']}; }}")
        self._submit_btn.clicked.connect(self._on_submit)
        btn_row.addWidget(self._submit_btn)
        self._cancel_edit_btn = QPushButton("취소")
        self._cancel_edit_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._cancel_edit_btn.setStyleSheet(_btn_style(COLORS['text_secondary']))
        self._cancel_edit_btn.clicked.connect(self._cancel_edit)
        self._cancel_edit_btn.setVisible(False)
        btn_row.addWidget(self._cancel_edit_btn)
        btn_row.addStretch()
        close_btn = QPushButton("닫기")
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.setStyleSheet(_btn_style(COLORS['text_primary']))
        close_btn.clicked.connect(self.accept)
        btn_row.addWidget(close_btn)
        rl.addLayout(btn_row)

        splitter.addWidget(left)
        splitter.addWidget(right)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        root.addWidget(splitter)

        self._on_type_changed(0)

    @staticmethod
    def _add_field(label_text: str, widget: QWidget) -> QWidget:
        wrap = QWidget()
        lay = QVBoxLayout(wrap)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(2)
        lbl = QLabel(label_text)
        lbl.setFont(QFont(FONT, 10))
        lbl.setStyleSheet(f"color:{COLORS['text_secondary']};")
        lay.addWidget(lbl)
        lay.addWidget(widget)
        return wrap

    # ══════════════════════════════════════════════════
    #  타입 변경
    # ══════════════════════════════════════════════════
    def _on_type_changed(self, idx):
        t = self._type_combo.currentData()
        is_google = (t == TYPE_GOOGLE)
        is_caldav = t in (TYPE_ICLOUD, TYPE_CALDAV)

        self._url_wrap.setVisible(not is_google)
        self._cred_wrap.setVisible(is_caldav)

        if t == TYPE_ICAL:
            self._hint_label.setText(
                "공개 iCalendar URL (.ics)을 입력하세요.\n"
                "Google Calendar 공유 URL도 자동 변환됩니다.")
            self._url_edit.setPlaceholderText("https://calendar.google.com/calendar/ical/...")
            self._url_edit.setReadOnly(False)
            self._url_edit.setStyleSheet("")
        elif is_google:
            self._hint_label.setText(
                "OAuth 2.0 인증을 사용합니다.\n"
                "'추가' 클릭 시 브라우저에서 로그인이 열립니다.\n"
                f"자격 증명: {'있음' if has_credentials() else '없음'}")
        elif t == TYPE_ICLOUD:
            self._hint_label.setText(PRESETS["icloud"]["hint"])
            self._url_edit.setText(PRESETS["icloud"]["url"])
            self._url_edit.setReadOnly(True)
            self._url_edit.setStyleSheet(f"color:{COLORS['text_muted']};")
        else:
            self._hint_label.setText(PRESETS["custom"]["hint"])
            self._url_edit.setText("")
            self._url_edit.setReadOnly(False)
            self._url_edit.setStyleSheet("")
            self._url_edit.setPlaceholderText("https://caldav.example.com/")

    # ══════════════════════════════════════════════════
    #  계정 목록
    # ══════════════════════════════════════════════════
    def _refresh_list(self):
        while self._list_layout.count():
            item = self._list_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        accounts = self._ctrl.get_accounts()
        if not accounts:
            empty = QLabel("등록된 계정이 없습니다.\n오른쪽에서 새 계정을 추가하세요.")
            empty.setFont(QFont(FONT, 11))
            empty.setStyleSheet(f"color:{COLORS['text_muted']}; padding:40px 0;")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self._list_layout.addWidget(empty)
            return

        for acc in accounts:
            self._list_layout.addWidget(self._make_card(acc))

    def _make_card(self, acc: Account) -> QFrame:
        card = QFrame()
        card.setStyleSheet(
            f"QFrame {{ background:{COLORS['bg_secondary']}; "
            f"border-radius:8px; border:1px solid {COLORS['border']}; }}"
            f"QFrame:hover {{ border-color:rgba(255,255,255,0.2); }}")
        cl = QHBoxLayout(card)
        cl.setContentsMargins(12, 10, 12, 10)
        cl.setSpacing(10)

        # 색상 원
        color_btn = QPushButton()
        color_btn.setFixedSize(28, 28)
        color_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        color_btn.setToolTip("색상 변경")
        color_btn.setStyleSheet(
            f"QPushButton {{ background:{acc.color}; "
            f"border:2px solid rgba(255,255,255,0.2); border-radius:14px; }}"
            f"QPushButton:hover {{ border-color:white; }}")
        color_btn.clicked.connect(lambda _, a=acc, b=color_btn: self._change_color(a, b))
        cl.addWidget(color_btn)

        # 정보
        info = QVBoxLayout()
        info.setSpacing(2)

        badge = TYPE_LABELS.get(acc.account_type, "?")
        badge_c = TYPE_LABEL_COLORS.get(acc.account_type, COLORS['text_muted'])
        ro = " (읽기전용)" if acc.is_readonly else ""
        name_lbl = QLabel(f"<span style='color:{badge_c}; font-size:10px;'>[{badge}]</span>  {acc.name}{ro}")
        name_lbl.setFont(QFont(FONT, 12, QFont.Weight.Bold))
        name_lbl.setStyleSheet("border:none;" if acc.enabled else f"color:{COLORS['text_muted']}; border:none;")
        info.addWidget(name_lbl)

        sync_text = acc.last_sync[:19].replace("T", " ") if acc.last_sync else "동기화 안됨"
        sub_lbl = QLabel(f"{sync_text}  |  {acc.sync_interval_min}분 주기")
        sub_lbl.setFont(QFont(FONT, 10))
        sub_lbl.setStyleSheet(f"color:{COLORS['text_secondary']}; border:none;")
        info.addWidget(sub_lbl)
        cl.addLayout(info, stretch=1)

        # 버튼
        _card_btn_base = (
            f"padding:4px 12px; border-radius:4px; "
            f"font-size:13px; font-family:'{FONT}';")

        vis_btn = QPushButton("  표시  " if acc.enabled else "  숨김  ")
        vis_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        vc = "#2ecc71" if acc.enabled else COLORS['text_muted']
        vis_btn.setStyleSheet(
            f"QPushButton {{ color:{vc}; background:transparent; "
            f"border:1px solid {vc}; {_card_btn_base} }}"
            f"QPushButton:hover {{ background:rgba(255,255,255,0.05); }}")
        vis_btn.clicked.connect(lambda _, a=acc: self._toggle_visibility(a))
        cl.addWidget(vis_btn)

        edit_btn = QPushButton("  수정  ")
        edit_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        edit_btn.setStyleSheet(
            f"QPushButton {{ color:#f39c12; background:transparent; "
            f"border:1px solid #f39c12; {_card_btn_base} }}"
            f"QPushButton:hover {{ background:#f39c12; color:white; }}")
        edit_btn.clicked.connect(lambda _, a=acc: self._start_edit(a))
        cl.addWidget(edit_btn)

        sync_btn = QPushButton("  동기화  ")
        sync_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        sync_btn.setStyleSheet(
            f"QPushButton {{ color:{COLORS['info']}; background:transparent; "
            f"border:1px solid {COLORS['info']}; {_card_btn_base} }}"
            f"QPushButton:hover {{ background:{COLORS['info']}; color:white; }}")
        sync_btn.clicked.connect(lambda _, a=acc: self._sync_account(a))
        cl.addWidget(sync_btn)

        del_btn = QPushButton("  삭제  ")
        del_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        del_btn.setStyleSheet(
            f"QPushButton {{ color:{COLORS['accent']}; background:transparent; "
            f"border:1px solid {COLORS['accent']}; {_card_btn_base} }}"
            f"QPushButton:hover {{ background:{COLORS['accent']}; color:white; }}")
        del_btn.clicked.connect(lambda _, a=acc: self._delete_account(a))
        cl.addWidget(del_btn)

        return card

    # ══════════════════════════════════════════════════
    #  동작
    # ══════════════════════════════════════════════════
    def _toggle_visibility(self, acc: Account):
        acc.enabled = not acc.enabled
        self._ctrl.update_account(acc)
        self._refresh_list()

    def _change_color(self, acc: Account, btn: QPushButton):
        popup = QMenu(self)
        popup.setStyleSheet(
            f"QMenu {{ background:{COLORS['bg_secondary']}; "
            f"border:1px solid {COLORS['border']}; border-radius:8px; }}")
        gw = QWidget()
        gl = QHBoxLayout(gw)
        gl.setContentsMargins(8, 8, 8, 8)
        gl.setSpacing(5)
        for c in EVENT_COLORS:
            cb = QPushButton()
            cb.setFixedSize(28, 28)
            cb.setCursor(Qt.CursorShape.PointingHandCursor)
            cur = c == acc.color
            cb.setStyleSheet(
                f"QPushButton {{ background:{c}; border-radius:14px; "
                f"border:{'3px solid white' if cur else '2px solid transparent'}; }}"
                f"QPushButton:hover {{ border-color:rgba(255,255,255,0.7); }}")
            cb.clicked.connect(lambda _, color=c, p=popup: self._apply_color(acc, color, p))
            gl.addWidget(cb)
        wa = QWidgetAction(popup)
        wa.setDefaultWidget(gw)
        popup.addAction(wa)
        popup.exec(btn.mapToGlobal(btn.rect().bottomLeft()))

    def _apply_color(self, acc, color, popup):
        popup.close()
        acc.color = color
        self._ctrl.update_account(acc)
        self._ctrl.update_account_event_colors(acc.id, color)
        self._refresh_list()

    def _sync_account(self, acc: Account):
        """단일 계정 비동기 동기화."""
        self._start_sync([acc])

    def _sync_all(self):
        """전체 계정 비동기 동기화."""
        accounts = [a for a in self._ctrl.get_accounts() if a.enabled]
        if not accounts:
            QMessageBox.information(self, "알림", "동기화할 계정이 없습니다.")
            return
        self._start_sync(accounts)

    def _start_sync(self, accounts):
        """비동기 동기화 시작."""
        if hasattr(self, '_sync_worker') and self._sync_worker.isRunning():
            return
        self._progress_wrap.setVisible(True)
        self._progress_bar.setMaximum(len(accounts))
        self._progress_bar.setValue(0)
        self._progress_label.setText("동기화 준비 중...")

        self._sync_worker = _SyncWorker(
            self._ctrl, accounts, self._center_year)
        self._sync_worker.progress.connect(self._on_sync_progress)
        self._sync_worker.done.connect(self._on_sync_done)
        self._sync_worker.start()

    def _on_sync_progress(self, name, current, total):
        self._progress_bar.setValue(current)
        self._progress_label.setText(f"동기화 중... ({current}/{total})  {name}")

    def _on_sync_done(self, results):
        self._progress_wrap.setVisible(False)
        self._refresh_list()
        lines = []
        for name, count, err in results:
            if err:
                lines.append(f"  {name} : 실패 - {err}")
            else:
                lines.append(f"  {name} : {count}개")
        QMessageBox.information(self, "동기화 완료", "\n".join(lines))

    def _delete_account(self, acc: Account):
        if QMessageBox.question(
            self, "삭제", f"'{acc.name}' 계정과 일정을 삭제하시겠습니까?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        ) == QMessageBox.StandardButton.Yes:
            self._ctrl.delete_account(acc.id)
            self._refresh_list()

    # ── 수정 모드 ──────────────────────────────────
    def _start_edit(self, acc: Account):
        """계정 수정 모드 진입 — 오른쪽 폼에 기존 값 채움."""
        self._editing_account = acc
        self._right_title.setText("계정 수정")
        self._submit_btn.setText("저장")
        self._cancel_edit_btn.setVisible(True)
        self._type_combo.setEnabled(False)

        # 타입 콤보 선택
        for i in range(self._type_combo.count()):
            if self._type_combo.itemData(i) == acc.account_type:
                self._type_combo.setCurrentIndex(i)
                break

        self._name_edit.setText(acc.name)
        self._url_edit.setText(acc.url)
        self._user_edit.setText(acc.username)
        self._pass_edit.setText(acc.password)
        self._interval_spin.setValue(acc.sync_interval_min)

        # 색상 선택
        for i, c in enumerate(EVENT_COLORS):
            if c == acc.color:
                self._selected_color_idx = i
                break
        self._apply_color_styles()

    def _cancel_edit(self):
        """수정 모드 취소 → 추가 모드로 복원."""
        self._editing_account = None
        self._right_title.setText("새 계정 추가")
        self._submit_btn.setText("추가")
        self._cancel_edit_btn.setVisible(False)
        self._type_combo.setEnabled(True)
        self._clear_form()

    def _on_submit(self):
        """추가 또는 저장 분기."""
        if self._editing_account:
            self._save_edit()
        else:
            self._add_account()

    def _save_edit(self):
        """수정 내용 저장."""
        acc = self._editing_account
        name = self._name_edit.text().strip()
        if not name:
            QMessageBox.warning(self, "알림", "이름을 입력하세요.")
            return

        acc.name = name
        acc.url = self._url_edit.text().strip()
        acc.username = self._user_edit.text().strip()
        acc.password = self._pass_edit.text().strip()
        acc.color = EVENT_COLORS[self._selected_color_idx]
        acc.sync_interval_min = self._interval_spin.value()

        self._ctrl.update_account(acc)
        self._ctrl.update_account_event_colors(acc.id, acc.color)
        self._cancel_edit()
        self._refresh_list()

    # ── 색상 ────────────────────────────────────────
    def _pick_color(self, idx):
        self._selected_color_idx = idx
        self._apply_color_styles()

    def _apply_color_styles(self):
        for i, btn in enumerate(self._color_btns):
            c = EVENT_COLORS[i]
            sel = i == self._selected_color_idx
            btn.setStyleSheet(
                f"QPushButton {{ background:{c}; border-radius:12px; "
                f"border:{'3px solid white' if sel else '2px solid transparent'}; }}"
                + ("" if sel else f"QPushButton:hover {{ border-color:rgba(255,255,255,0.5); }}"))

    # ── 연결 테스트 ─────────────────────────────────
    def _test_connection(self):
        t = self._type_combo.currentData()
        if t == TYPE_ICAL:
            url = self._url_edit.text().strip()
            if not url:
                QMessageBox.warning(self, "알림", "URL을 입력하세요.")
                return
            try:
                from src.utils.ical import import_from_url
                evts = import_from_url(self._normalize_url(url))
                QMessageBox.information(self, "성공", f"iCal 접속 성공 : {len(evts)}개 이벤트")
            except Exception as e:
                QMessageBox.critical(self, "실패", str(e))
        elif t == TYPE_GOOGLE:
            if not has_credentials():
                QMessageBox.warning(self, "알림", get_credentials_setup_guide())
                return
            try:
                c = GoogleCalendarClient(); c.connect()
                cals = c.list_calendars()
                QMessageBox.information(self, "성공",
                    f"Google 연결 성공\n캘린더 {len(cals)}개:\n" +
                    "\n".join(f"  - {n}" for n, _ in cals))
            except Exception as e:
                QMessageBox.critical(self, "실패", str(e))
        else:
            acc = self._build_account()
            if not acc.url or not acc.username or not acc.password:
                QMessageBox.warning(self, "알림", "모든 필드를 입력하세요.")
                return
            try:
                c = CalDAVClient(acc); c.connect()
                cals = c.list_calendars()
                QMessageBox.information(self, "성공",
                    f"CalDAV 연결 성공\n캘린더 {len(cals)}개:\n" +
                    "\n".join(f"  - {n}" for n, _ in cals))
            except Exception as e:
                QMessageBox.critical(self, "실패", str(e))

    # ── 계정 추가 ───────────────────────────────────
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
    def _normalize_url(url):
        import base64
        from urllib.parse import urlparse, parse_qs, quote
        p = urlparse(url)
        if p.hostname and "calendar.google.com" in p.hostname and "cid=" in url:
            cid = parse_qs(p.query).get("cid", [""])[0]
            if cid:
                try:
                    cid += "=" * (-len(cid) % 4)
                    cal_id = base64.b64decode(cid).decode()
                    return f"https://calendar.google.com/calendar/ical/{quote(cal_id, safe='@')}/public/basic.ics"
                except Exception:
                    pass
        return url

    def _add_account(self):
        t = self._type_combo.currentData()
        name = self._name_edit.text().strip()
        if not name:
            QMessageBox.warning(self, "알림", "이름을 입력하세요.")
            return
        if t == TYPE_ICAL:
            self._add_ical(name)
        elif t == TYPE_GOOGLE:
            self._add_google(name)
        else:
            self._add_caldav(name)

    def _add_ical(self, name):
        url = self._url_edit.text().strip()
        if not url:
            QMessageBox.warning(self, "알림", "URL을 입력하세요.")
            return
        url = self._normalize_url(url)
        acc = Account(name=name, account_type=TYPE_ICAL, url=url,
                      color=EVENT_COLORS[self._selected_color_idx],
                      sync_interval_min=self._interval_spin.value())
        try:
            acc.id = self._ctrl.add_account(acc)
            self._clear_form()
            self._sync_account(acc)
        except Exception as e:
            QMessageBox.critical(self, "오류", str(e))

    def _add_google(self, name):
        if not has_credentials():
            QMessageBox.warning(self, "알림", get_credentials_setup_guide())
            return
        try:
            c = GoogleCalendarClient(); c.connect(); c.list_calendars()
            acc = Account(name=name, account_type=TYPE_GOOGLE,
                          url="https://www.googleapis.com/calendar/v3/",
                          username="google-oauth", password="oauth-token",
                          color=EVENT_COLORS[self._selected_color_idx])
            acc.id = self._ctrl.add_account(acc)
            self._clear_form()
            self._sync_account(acc)
        except Exception as e:
            QMessageBox.critical(self, "오류", str(e))

    def _add_caldav(self, name):
        acc = self._build_account()
        if not acc.url or not acc.username or not acc.password:
            QMessageBox.warning(self, "알림", "모든 필드를 입력하세요.")
            return
        try:
            c = CalDAVClient(acc); c.connect()
            cals = c.list_calendars()
            if cals:
                acc.default_calendar = cals[0][1]
            acc.id = self._ctrl.add_account(acc)
            self._clear_form()
            self._sync_account(acc)
        except Exception as e:
            QMessageBox.critical(self, "오류", str(e))

    def _clear_form(self):
        self._name_edit.clear()
        self._url_edit.clear()
        self._user_edit.clear()
        self._pass_edit.clear()
        self._selected_color_idx = (self._selected_color_idx + 1) % len(EVENT_COLORS)
        self._apply_color_styles()
        self._refresh_list()

    # ── 크기 저장/복원 ──────────────────────────────
    def _restore_geometry(self):
        geo = self._settings.value("geometry")
        if geo:
            self.restoreGeometry(geo)
        else:
            self.resize(1120, 580)
        splitter_state = self._settings.value("splitter")
        if splitter_state:
            self._splitter.restoreState(splitter_state)

    def closeEvent(self, ev):
        self._settings.setValue("geometry", self.saveGeometry())
        self._settings.setValue("splitter", self._splitter.saveState())
        super().closeEvent(ev)
