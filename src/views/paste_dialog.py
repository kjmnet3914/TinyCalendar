"""텍스트 붙여넣기 → Claude API로 일정 자동 생성"""
from datetime import date, time

from PySide6.QtCore import Qt, QDate, QTime, QTimer, QThread, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout,
    QLabel, QTextEdit, QLineEdit, QPushButton,
    QCheckBox, QTimeEdit, QDateEdit, QFrame,
    QMessageBox, QProgressBar, QApplication, QComboBox,
)

from src.models.event import Event
from src.models.account import Account
from src.utils.text_parser import parse_event_text, is_available, save_api_key, get_api_key
from src.views.styles import COLORS

FONT = "Malgun Gothic"

_STYLE = f"""
QDialog {{ background:{COLORS['bg_primary']}; color:{COLORS['text_primary']}; }}
QLabel {{ color:{COLORS['text_primary']}; font-family:"{FONT}"; }}
QTextEdit, QLineEdit, QDateEdit, QTimeEdit {{
    background:{COLORS['bg_tertiary']}; color:{COLORS['text_primary']};
    border:1px solid {COLORS['border']}; border-radius:6px;
    padding:6px 10px; font-size:13px; font-family:"{FONT}";
}}
QTextEdit:focus, QLineEdit:focus {{ border-color:{COLORS['accent']}; }}
"""


class _ParseWorker(QThread):
    """비동기 Claude API 호출."""
    done = Signal(dict)    # 파싱 결과
    error = Signal(str)    # 에러 메시지

    def __init__(self, text):
        super().__init__()
        self._text = text

    def run(self):
        try:
            result = parse_event_text(self._text)
            self.done.emit(result)
        except Exception as e:
            self.error.emit(str(e))


class PasteDialog(QDialog):
    """텍스트를 붙여넣으면 Claude API가 일정 정보를 추출하는 다이얼로그."""

    def __init__(self, parent=None, default_date: date = None,
                 writable_accounts: list = None):
        super().__init__(parent)
        self.setWindowTitle("텍스트로 일정 추가")
        self.setMinimumSize(580, 560)
        self.resize(620, 600)
        self.setWindowFlag(Qt.WindowType.WindowContextHelpButtonHint, False)
        self.setStyleSheet(_STYLE)
        self._default_date = default_date or date.today()
        self._writable_accounts = writable_accounts or []
        self._build_ui()

    def _build_ui(self):
        lay = QVBoxLayout(self)
        lay.setSpacing(12)
        lay.setContentsMargins(24, 20, 24, 20)

        # API 키 미설정 시 안내
        if not is_available():
            self._build_api_key_ui(lay)
            return

        # 안내
        guide = QLabel("메일, 메시지 등 텍스트를 아래에 붙여넣고\n"
                        "'AI 분석' 버튼을 누르세요.")
        guide.setFont(QFont(FONT, 11))
        guide.setStyleSheet(f"color:{COLORS['text_secondary']};")
        lay.addWidget(guide)

        # 텍스트 입력
        self._text_edit = QTextEdit()
        self._text_edit.setPlaceholderText(
            "여기에 텍스트를 붙여넣으세요...\n\n"
            "예: 메일 내용, 카톡 메시지, 공지사항 등")
        self._text_edit.setMinimumHeight(150)
        lay.addWidget(self._text_edit)

        # 분석 버튼 + 진행바
        parse_row = QHBoxLayout()
        parse_row.addStretch()

        self._progress_label = QLabel()
        self._progress_label.setFont(QFont(FONT, 10))
        self._progress_label.setStyleSheet(f"color:{COLORS['text_secondary']};")
        parse_row.addWidget(self._progress_label)

        self._progress_bar = QProgressBar()
        self._progress_bar.setFixedSize(120, 6)
        self._progress_bar.setTextVisible(False)
        self._progress_bar.setRange(0, 0)  # 무한 진행
        self._progress_bar.setStyleSheet(
            f"QProgressBar {{ background:{COLORS['bg_tertiary']}; border:none; border-radius:3px; }}"
            f"QProgressBar::chunk {{ background:{COLORS['info']}; border-radius:3px; }}")
        self._progress_bar.setVisible(False)
        parse_row.addWidget(self._progress_bar)

        parse_btn = QPushButton("AI 분석")
        parse_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        parse_btn.setStyleSheet(
            f"QPushButton {{ color:white; background:{COLORS['info']}; border:none; "
            f"border-radius:6px; padding:8px 24px; font-size:13px; "
            f"font-weight:bold; font-family:'{FONT}'; }}"
            f"QPushButton:hover {{ background:#29b6f6; }}")
        parse_btn.clicked.connect(self._parse)
        self._parse_btn = parse_btn
        parse_row.addWidget(parse_btn)
        lay.addLayout(parse_row)

        # 구분선
        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        line.setFixedHeight(1)
        line.setStyleSheet(f"background:{COLORS['border']};")
        lay.addWidget(line)

        # 추출 결과
        preview_label = QLabel("추출 결과")
        preview_label.setFont(QFont(FONT, 12, QFont.Weight.Bold))
        lay.addWidget(preview_label)

        # 제목
        title_row = QHBoxLayout()
        tl = QLabel("제목")
        tl.setFixedWidth(50)
        tl.setFont(QFont(FONT, 11))
        tl.setStyleSheet(f"color:{COLORS['text_secondary']};")
        title_row.addWidget(tl)
        self._title_edit = QLineEdit()
        self._title_edit.setPlaceholderText("AI가 추출한 제목이 여기에 표시됩니다")
        title_row.addWidget(self._title_edit)
        lay.addLayout(title_row)

        # 날짜
        date_row = QHBoxLayout()
        dl = QLabel("날짜")
        dl.setFixedWidth(50)
        dl.setFont(QFont(FONT, 11))
        dl.setStyleSheet(f"color:{COLORS['text_secondary']};")
        date_row.addWidget(dl)
        self._date_edit = QDateEdit()
        self._date_edit.setCalendarPopup(True)
        self._date_edit.setDate(QDate(self._default_date.year,
                                       self._default_date.month,
                                       self._default_date.day))
        date_row.addWidget(self._date_edit)
        date_row.addStretch()
        lay.addLayout(date_row)

        # 시간
        time_row = QHBoxLayout()
        self._all_day = QCheckBox("종일")
        self._all_day.setChecked(True)
        self._all_day.toggled.connect(self._toggle_time)
        time_row.addWidget(self._all_day)
        time_row.addSpacing(12)
        sl = QLabel("시작")
        sl.setFont(QFont(FONT, 11))
        sl.setStyleSheet(f"color:{COLORS['text_secondary']};")
        time_row.addWidget(sl)
        self._start_edit = QTimeEdit()
        self._start_edit.setDisplayFormat("HH:mm")
        self._start_edit.setTime(QTime(9, 0))
        self._start_edit.setEnabled(False)
        time_row.addWidget(self._start_edit)
        time_row.addSpacing(8)
        el = QLabel("종료")
        el.setFont(QFont(FONT, 11))
        el.setStyleSheet(f"color:{COLORS['text_secondary']};")
        time_row.addWidget(el)
        self._end_edit = QTimeEdit()
        self._end_edit.setDisplayFormat("HH:mm")
        self._end_edit.setTime(QTime(10, 0))
        self._end_edit.setEnabled(False)
        time_row.addWidget(self._end_edit)
        time_row.addStretch()
        lay.addLayout(time_row)

        # 메모
        memo_row = QHBoxLayout()
        ml = QLabel("메모")
        ml.setFixedWidth(50)
        ml.setFont(QFont(FONT, 11))
        ml.setStyleSheet(f"color:{COLORS['text_secondary']};")
        memo_row.addWidget(ml, alignment=Qt.AlignmentFlag.AlignTop)
        self._memo_edit = QTextEdit()
        self._memo_edit.setMaximumHeight(60)
        self._memo_edit.setPlaceholderText("추가 메모")
        memo_row.addWidget(self._memo_edit)
        lay.addLayout(memo_row)

        # 저장 위치
        target_row = QHBoxLayout()
        tgl = QLabel("저장 위치")
        tgl.setFixedWidth(50)
        tgl.setFont(QFont(FONT, 11))
        tgl.setStyleSheet(f"color:{COLORS['text_secondary']};")
        target_row.addWidget(tgl)
        self._target_combo = QComboBox()
        self._target_combo.setMinimumHeight(30)
        self._target_combo.addItem("[PC] 로컬 (이 PC에만 저장)", None)
        for acc in self._writable_accounts:
            icon = "[iC]" if acc.account_type == "icloud" else "[S]"
            self._target_combo.addItem(
                f"{icon} {acc.name} ({acc.account_type})", acc.id)
        target_row.addWidget(self._target_combo, stretch=1)
        lay.addLayout(target_row)

        # 버튼
        btn_row = QHBoxLayout()
        btn_row.addStretch()
        cancel_btn = QPushButton("취소")
        cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        cancel_btn.setStyleSheet(
            f"QPushButton {{ color:{COLORS['text_primary']}; background:{COLORS['bg_secondary']}; "
            f"border:1px solid {COLORS['border']}; border-radius:6px; "
            f"padding:8px 24px; font-size:13px; font-family:'{FONT}'; }}"
            f"QPushButton:hover {{ background:{COLORS['bg_hover']}; }}")
        cancel_btn.clicked.connect(self.reject)
        btn_row.addWidget(cancel_btn)
        save_btn = QPushButton("일정 등록")
        save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        save_btn.setStyleSheet(
            f"QPushButton {{ color:white; background:{COLORS['accent']}; "
            f"border:none; border-radius:6px; padding:8px 24px; "
            f"font-size:13px; font-weight:bold; font-family:'{FONT}'; }}"
            f"QPushButton:hover {{ background:{COLORS['accent_hover']}; }}")
        save_btn.clicked.connect(self._on_save)
        btn_row.addWidget(save_btn)
        lay.addLayout(btn_row)

        # 클립보드 자동 붙여넣기
        QTimer.singleShot(100, self._try_clipboard)

    def _build_api_key_ui(self, lay):
        """API 키 미설정 시 설정 UI."""
        lay.addStretch()

        icon = QLabel("AI")
        icon.setFont(QFont(FONT, 24, QFont.Weight.Bold))
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon.setStyleSheet(f"color:{COLORS['info']};")
        lay.addWidget(icon)

        title = QLabel("Anthropic API 키가 필요합니다")
        title.setFont(QFont(FONT, 14, QFont.Weight.Bold))
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(title)

        desc = QLabel(
            "텍스트에서 일정을 자동 추출하려면\n"
            "Anthropic API 키가 필요합니다.\n\n"
            "console.anthropic.com 에서 발급받을 수 있습니다.")
        desc.setFont(QFont(FONT, 11))
        desc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        desc.setStyleSheet(f"color:{COLORS['text_secondary']};")
        lay.addWidget(desc)

        lay.addSpacing(16)

        key_row = QHBoxLayout()
        key_row.addStretch()
        self._key_edit = QLineEdit()
        self._key_edit.setPlaceholderText("sk-ant-...")
        self._key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self._key_edit.setFixedWidth(350)
        self._key_edit.setMinimumHeight(36)
        key_row.addWidget(self._key_edit)

        save_key_btn = QPushButton("저장")
        save_key_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        save_key_btn.setStyleSheet(
            f"QPushButton {{ color:white; background:{COLORS['info']}; border:none; "
            f"border-radius:6px; padding:8px 20px; font-size:13px; "
            f"font-family:'{FONT}'; }}"
            f"QPushButton:hover {{ background:#29b6f6; }}")
        save_key_btn.clicked.connect(self._save_api_key)
        key_row.addWidget(save_key_btn)
        key_row.addStretch()
        lay.addLayout(key_row)

        lay.addStretch()

        close_btn = QPushButton("닫기")
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.setStyleSheet(
            f"QPushButton {{ color:{COLORS['text_primary']}; background:{COLORS['bg_secondary']}; "
            f"border:1px solid {COLORS['border']}; border-radius:6px; "
            f"padding:8px 24px; font-size:13px; font-family:'{FONT}'; }}"
            f"QPushButton:hover {{ background:{COLORS['bg_hover']}; }}")
        close_btn.clicked.connect(self.reject)
        lay.addWidget(close_btn, alignment=Qt.AlignmentFlag.AlignRight)

    def _save_api_key(self):
        key = self._key_edit.text().strip()
        if not key.startswith("sk-"):
            QMessageBox.warning(self, "알림", "올바른 API 키 형식이 아닙니다.\nsk-ant-... 형태여야 합니다.")
            return
        save_api_key(key)
        QMessageBox.information(self, "저장 완료",
                                "API 키가 저장되었습니다.\n다시 열면 사용할 수 있습니다.")
        self.reject()

    def _try_clipboard(self):
        clipboard = QApplication.clipboard()
        text = clipboard.text()
        if text and len(text.strip()) > 10:
            self._text_edit.setPlainText(text)

    def _parse(self):
        text = self._text_edit.toPlainText().strip()
        if not text:
            QMessageBox.warning(self, "알림", "텍스트를 입력하세요.")
            return

        # UI 상태: 분석 중
        self._parse_btn.setEnabled(False)
        self._progress_bar.setVisible(True)
        self._progress_label.setText("AI 분석 중...")

        self._worker = _ParseWorker(text)
        self._worker.done.connect(self._on_parse_done)
        self._worker.error.connect(self._on_parse_error)
        self._worker.start()

    def _on_parse_done(self, result):
        self._parse_btn.setEnabled(True)
        self._progress_bar.setVisible(False)
        self._progress_label.setText("분석 완료")

        if result.get("title"):
            self._title_edit.setText(result["title"])

        if result.get("event_date"):
            d = result["event_date"]
            self._date_edit.setDate(QDate(d.year, d.month, d.day))

        if result.get("start_time"):
            self._all_day.setChecked(False)
            t = result["start_time"]
            self._start_edit.setTime(QTime(t.hour, t.minute))
            if result.get("end_time"):
                t2 = result["end_time"]
                self._end_edit.setTime(QTime(t2.hour, t2.minute))
        else:
            self._all_day.setChecked(True)

        if result.get("description"):
            self._memo_edit.setPlainText(result["description"])

    def _on_parse_error(self, msg):
        self._parse_btn.setEnabled(True)
        self._progress_bar.setVisible(False)
        self._progress_label.setText("")
        QMessageBox.critical(self, "분석 실패", msg)

    def _toggle_time(self, checked):
        self._start_edit.setEnabled(not checked)
        self._end_edit.setEnabled(not checked)

    def _on_save(self):
        if not self._title_edit.text().strip():
            QMessageBox.warning(self, "알림", "제목을 입력하세요.")
            self._title_edit.setFocus()
            return
        if not self._all_day.isChecked():
            if self._start_edit.time() >= self._end_edit.time():
                QMessageBox.warning(self, "알림",
                                    "종료 시간이 시작 시간보다 늦어야 합니다.")
                self._end_edit.setFocus()
                return
        self.accept()

    @property
    def selected_account_id(self):
        return self._target_combo.currentData()

    def get_event(self) -> Event:
        qd = self._date_edit.date()
        d = date(qd.year(), qd.month(), qd.day())
        st = et = None
        if not self._all_day.isChecked():
            s = self._start_edit.time()
            e = self._end_edit.time()
            st = time(s.hour(), s.minute())
            et = time(e.hour(), e.minute())
        return Event(
            title=self._title_edit.text().strip(),
            description=self._memo_edit.toPlainText().strip(),
            event_date=d,
            start_time=st,
            end_time=et,
            is_all_day=self._all_day.isChecked(),
        )
