"""AI 파싱 규칙 편집 다이얼로그"""
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout,
    QLabel, QTextEdit, QPushButton, QMessageBox,
)

from src.utils.text_parser import get_custom_rules, save_custom_rules, is_available, get_api_key, save_api_key
from src.views.styles import COLORS

FONT = "Malgun Gothic"

_STYLE = f"""
QDialog {{ background:{COLORS['bg_primary']}; color:{COLORS['text_primary']}; }}
QLabel {{ color:{COLORS['text_primary']}; font-family:"{FONT}"; }}
QTextEdit, QLineEdit {{
    background:{COLORS['bg_tertiary']}; color:{COLORS['text_primary']};
    border:1px solid {COLORS['border']}; border-radius:6px;
    padding:8px 10px; font-size:13px; font-family:"Consolas", "{FONT}";
    line-height:1.5;
}}
QTextEdit:focus {{ border-color:{COLORS['accent']}; }}
"""


class RulesDialog(QDialog):
    """AI 파싱 규칙 및 API 키 설정."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("AI 파싱 설정")
        self.setMinimumSize(600, 500)
        self.resize(680, 560)
        self.setWindowFlag(Qt.WindowType.WindowContextHelpButtonHint, False)
        self.setStyleSheet(_STYLE)
        self._build_ui()

    def _build_ui(self):
        lay = QVBoxLayout(self)
        lay.setSpacing(14)
        lay.setContentsMargins(24, 20, 24, 20)

        # ── API 키 ──
        key_title = QLabel("Anthropic API 키")
        key_title.setFont(QFont(FONT, 13, QFont.Weight.Bold))
        lay.addWidget(key_title)

        key_row = QHBoxLayout()
        self._key_edit = QTextEdit()
        self._key_edit.setMaximumHeight(38)
        self._key_edit.setPlaceholderText("sk-ant-...")
        current_key = get_api_key() or ""
        if current_key:
            # 마스킹: 앞 10자 + ... + 뒤 4자
            masked = current_key[:10] + "..." + current_key[-4:]
            self._key_edit.setPlainText(masked)
        self._key_edit.setStyleSheet(
            self._key_edit.styleSheet() + f"font-family:Consolas;")
        key_row.addWidget(self._key_edit)

        key_status = QLabel("설정됨" if is_available() else "미설정")
        key_status.setFont(QFont(FONT, 11))
        key_status.setStyleSheet(
            f"color:{'#2ecc71' if is_available() else COLORS['accent']}; "
            f"padding:0 8px;")
        key_row.addWidget(key_status)
        lay.addLayout(key_row)

        key_hint = QLabel("키를 변경하려면 새 키를 입력하세요. console.anthropic.com 에서 발급")
        key_hint.setFont(QFont(FONT, 10))
        key_hint.setStyleSheet(f"color:{COLORS['text_muted']};")
        lay.addWidget(key_hint)

        # ── 구분선 ──
        from PySide6.QtWidgets import QFrame
        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        line.setFixedHeight(1)
        line.setStyleSheet(f"background:{COLORS['border']};")
        lay.addWidget(line)

        # ── 커스텀 규칙 ──
        rules_title = QLabel("커스텀 파싱 규칙")
        rules_title.setFont(QFont(FONT, 13, QFont.Weight.Bold))
        lay.addWidget(rules_title)

        rules_desc = QLabel(
            "아래 규칙은 AI가 텍스트를 분석할 때 참고합니다.\n"
            "자연어로 자유롭게 작성하세요. '#'으로 시작하는 줄은 무시됩니다.")
        rules_desc.setFont(QFont(FONT, 10))
        rules_desc.setStyleSheet(f"color:{COLORS['text_secondary']};")
        lay.addWidget(rules_desc)

        self._rules_edit = QTextEdit()
        self._rules_edit.setPlainText(get_custom_rules())
        self._rules_edit.setMinimumHeight(200)
        lay.addWidget(self._rules_edit, stretch=1)

        # ── 버튼 ──
        btn_row = QHBoxLayout()

        reset_btn = QPushButton("기본값 복원")
        reset_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        reset_btn.setStyleSheet(
            f"QPushButton {{ color:{COLORS['text_muted']}; background:transparent; "
            f"border:1px solid {COLORS['border']}; border-radius:6px; "
            f"padding:8px 16px; font-size:12px; font-family:'{FONT}'; }}"
            f"QPushButton:hover {{ border-color:{COLORS['text_secondary']}; }}")
        reset_btn.clicked.connect(self._reset_rules)
        btn_row.addWidget(reset_btn)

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

        save_btn = QPushButton("저장")
        save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        save_btn.setStyleSheet(
            f"QPushButton {{ color:white; background:{COLORS['accent']}; "
            f"border:none; border-radius:6px; padding:8px 24px; "
            f"font-size:13px; font-weight:bold; font-family:'{FONT}'; }}"
            f"QPushButton:hover {{ background:{COLORS['accent_hover']}; }}")
        save_btn.clicked.connect(self._save)
        btn_row.addWidget(save_btn)

        lay.addLayout(btn_row)

    def _reset_rules(self):
        from src.utils.text_parser import _DEFAULT_RULES
        r = QMessageBox.question(
            self, "기본값 복원",
            "커스텀 규칙을 기본값으로 되돌리시겠습니까?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if r == QMessageBox.StandardButton.Yes:
            self._rules_edit.setPlainText(_DEFAULT_RULES)

    def _save(self):
        # API 키 저장 (변경된 경우만)
        key_text = self._key_edit.toPlainText().strip()
        if key_text and key_text.startswith("sk-") and "..." not in key_text:
            save_api_key(key_text)

        # 규칙 저장
        save_custom_rules(self._rules_edit.toPlainText())

        QMessageBox.information(self, "저장 완료", "설정이 저장되었습니다.")
        self.accept()
