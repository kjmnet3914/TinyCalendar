"""구독 관리 다이얼로그"""
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout,
    QLabel, QLineEdit, QPushButton, QFrame,
    QSpinBox, QScrollArea, QWidget, QMessageBox,
    QMenu, QWidgetAction,
)

from src.models.subscription import Subscription
from src.views.styles import COLORS, EVENT_COLORS


class SubscriptionDialog(QDialog):
    """구독 관리 다이얼로그 — 추가/삭제/수동 동기화"""

    def __init__(self, parent, controller):
        super().__init__(parent)
        self.setWindowTitle("iCalendar 구독 관리")
        self.setMinimumSize(520, 400)
        self.setWindowFlag(Qt.WindowType.WindowContextHelpButtonHint, False)
        self._ctrl = controller
        self._build_ui()
        self._refresh_list()

    def _build_ui(self):
        lay = QVBoxLayout(self)
        lay.setSpacing(12)
        lay.setContentsMargins(20, 20, 20, 20)

        # 헤더
        hdr = QLabel("등록된 구독")
        hdr.setFont(QFont("Malgun Gothic", 14, QFont.Weight.Bold))
        lay.addWidget(hdr)

        # 구독 목록 스크롤
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        self._list_widget = QWidget()
        self._list_layout = QVBoxLayout(self._list_widget)
        self._list_layout.setContentsMargins(0, 0, 0, 0)
        self._list_layout.setSpacing(6)
        self._list_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        scroll.setWidget(self._list_widget)
        lay.addWidget(scroll, stretch=1)

        # 구분선
        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        sep.setMaximumHeight(1)
        sep.setStyleSheet(f"background:{COLORS['border']};")
        lay.addWidget(sep)

        # 새 구독 추가 영역
        add_label = QLabel("새 구독 추가")
        add_label.setFont(QFont("Malgun Gothic", 12, QFont.Weight.Bold))
        lay.addWidget(add_label)

        # 이름
        name_row = QHBoxLayout()
        name_row.addWidget(QLabel("이름"))
        self._name_edit = QLineEdit()
        self._name_edit.setPlaceholderText("내 Google Calendar")
        name_row.addWidget(self._name_edit, stretch=1)
        lay.addLayout(name_row)

        # URL
        url_row = QHBoxLayout()
        url_row.addWidget(QLabel("URL"))
        self._url_edit = QLineEdit()
        self._url_edit.setPlaceholderText("https://calendar.google.com/calendar/ical/...")
        url_row.addWidget(self._url_edit, stretch=1)
        lay.addLayout(url_row)

        # 색상 선택
        color_row = QHBoxLayout()
        color_row.addWidget(QLabel("색상"))
        self._color_btns: list[QPushButton] = []
        self._selected_color_idx = len(EVENT_COLORS) - 1  # 마지막 색상 기본 선택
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

        # 주기
        interval_row = QHBoxLayout()
        interval_row.addWidget(QLabel("동기화 주기"))
        self._interval_spin = QSpinBox()
        self._interval_spin.setRange(5, 1440)
        self._interval_spin.setValue(30)
        self._interval_spin.setSuffix(" 분")
        interval_row.addWidget(self._interval_spin)
        interval_row.addStretch()

        # 추가 버튼
        add_btn = QPushButton("구독 추가")
        add_btn.setObjectName("accentButton")
        add_btn.clicked.connect(self._add_subscription)
        interval_row.addWidget(add_btn)
        lay.addLayout(interval_row)

        # 하단 버튼
        bottom = QHBoxLayout()
        sync_all = QPushButton("전체 동기화")
        sync_all.clicked.connect(self._sync_all)
        bottom.addWidget(sync_all)
        bottom.addStretch()
        close_btn = QPushButton("닫기")
        close_btn.clicked.connect(self.accept)
        bottom.addWidget(close_btn)
        lay.addLayout(bottom)

    # ── 목록 ────────────────────────────────────────────
    def _refresh_list(self):
        while self._list_layout.count():
            item = self._list_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        subs = self._ctrl.get_subscriptions()
        if not subs:
            empty = QLabel("등록된 구독이 없습니다.")
            empty.setStyleSheet(f"color:{COLORS['text_muted']}; padding:16px 0;")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self._list_layout.addWidget(empty)
            return

        for sub in subs:
            card = self._make_card(sub)
            self._list_layout.addWidget(card)

    def _make_card(self, sub: Subscription) -> QFrame:
        card = QFrame()
        card.setObjectName("eventCard")
        cl = QHBoxLayout(card)
        cl.setContentsMargins(12, 8, 12, 8)

        # 표시/숨김 토글 버튼
        vis_btn = QPushButton("👁" if sub.enabled else "🚫")
        vis_btn.setFixedSize(28, 28)
        vis_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        vis_btn.setToolTip("표시/숨김 전환")
        vis_btn.setStyleSheet(
            f"QPushButton {{ background:transparent; border:none; font-size:14px; }}"
            f"QPushButton:hover {{ background:rgba(255,255,255,0.1); border-radius:14px; }}"
        )
        vis_btn.clicked.connect(lambda _, s=sub: self._toggle_visibility(s))
        cl.addWidget(vis_btn)

        # 색상 버튼 (클릭 → 색상 변경 팝업)
        color_btn = QPushButton()
        color_btn.setFixedSize(24, 24)
        color_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        color_btn.setToolTip("색상 변경")
        color_btn.setStyleSheet(
            f"QPushButton {{ background:{sub.color}; border:2px solid rgba(255,255,255,0.15); border-radius:12px; }}"
            f"QPushButton:hover {{ border-color:white; }}"
        )
        color_btn.clicked.connect(lambda _, s=sub, b=color_btn: self._change_sub_color(s, b))
        cl.addWidget(color_btn)

        # 이름 + URL + 마지막 동기화
        info = QVBoxLayout()
        name = QLabel(sub.name)
        name.setFont(QFont("Malgun Gothic", 11, QFont.Weight.Bold))
        if not sub.enabled:
            name.setStyleSheet(f"color:{COLORS['text_muted']};")
        info.addWidget(name)

        url_lbl = QLabel(sub.url[:50] + "..." if len(sub.url) > 50 else sub.url)
        url_lbl.setStyleSheet(f"color:{COLORS['text_muted']}; font-size:10px;")
        info.addWidget(url_lbl)

        sync_text = sub.last_sync[:19] if sub.last_sync else "아직 동기화 안됨"
        sync_lbl = QLabel(f"마지막: {sync_text} | 주기: {sub.sync_interval_min}분")
        sync_lbl.setStyleSheet(f"color:{COLORS['text_secondary']}; font-size:10px;")
        info.addWidget(sync_lbl)
        cl.addLayout(info, stretch=1)

        # 동기화 버튼
        sync_btn = QPushButton("동기화")
        sync_btn.setFixedWidth(70)
        sync_btn.clicked.connect(lambda _, s=sub: self._sync_one(s))
        cl.addWidget(sync_btn)

        # 삭제 버튼
        del_btn = QPushButton("삭제")
        del_btn.setFixedWidth(50)
        del_btn.setStyleSheet(
            f"QPushButton {{ color:{COLORS['accent']}; background:{COLORS['bg_tertiary']}; "
            f"border:1px solid {COLORS['accent']}; border-radius:4px; }}"
            f"QPushButton:hover {{ background:{COLORS['accent']}; color:white; }}"
        )
        del_btn.clicked.connect(lambda _, s=sub: self._delete_sub(s))
        cl.addWidget(del_btn)

        return card

    def _change_sub_color(self, sub: Subscription, btn: QPushButton):
        """기존 구독의 색상을 변경하는 팝업 메뉴."""
        popup = QMenu(self)
        grid_widget = QWidget()
        grid_layout = QHBoxLayout(grid_widget)
        grid_layout.setContentsMargins(6, 6, 6, 6)
        grid_layout.setSpacing(4)

        for c in EVENT_COLORS:
            cbtn = QPushButton()
            cbtn.setFixedSize(26, 26)
            cbtn.setCursor(Qt.CursorShape.PointingHandCursor)
            is_current = (c == sub.color)
            cbtn.setStyleSheet(
                f"QPushButton {{ background:{c}; border-radius:13px; "
                f"border:{'3px solid white' if is_current else '2px solid transparent'}; }}"
                f"QPushButton:hover {{ border-color:rgba(255,255,255,0.7); }}"
            )
            cbtn.clicked.connect(
                lambda _, color=c, p=popup: self._apply_sub_color(sub, color, p)
            )
            grid_layout.addWidget(cbtn)

        wa = QWidgetAction(popup)
        wa.setDefaultWidget(grid_widget)
        popup.addAction(wa)
        popup.exec(btn.mapToGlobal(btn.rect().bottomLeft()))

    def _apply_sub_color(self, sub: Subscription, color: str, popup: QMenu):
        """선택된 색상을 구독에 적용하고 DB 업데이트."""
        popup.close()
        sub.color = color
        self._ctrl.update_subscription(sub)
        self._ctrl.update_subscription_event_colors(sub.id, color)
        self._refresh_list()

    def _toggle_visibility(self, sub: Subscription):
        """구독 표시/숨김 전환."""
        sub.enabled = not sub.enabled
        self._ctrl.db.update_subscription(sub)
        self._refresh_list()

    # ── 동작 ────────────────────────────────────────────
    @staticmethod
    def _normalize_google_url(url: str) -> str:
        """Google Calendar 웹 공유 URL → iCal URL 자동 변환.

        웹 URL 예시:
          https://calendar.google.com/calendar/u/0?cid=dDZrMm52a2x1dDZj...
        → iCal URL:
          https://calendar.google.com/calendar/ical/<id>/public/basic.ics
        """
        import base64
        from urllib.parse import urlparse, parse_qs

        parsed = urlparse(url)
        # Google Calendar 웹 공유 링크인지 검사
        if "calendar.google.com" in parsed.hostname and "cid=" in url:
            qs = parse_qs(parsed.query)
            cid_list = qs.get("cid", [])
            if cid_list:
                try:
                    # cid는 base64로 인코딩된 캘린더 ID
                    raw = cid_list[0]
                    # base64 패딩 보정
                    raw += "=" * (-len(raw) % 4)
                    calendar_id = base64.b64decode(raw).decode("utf-8")
                    from urllib.parse import quote
                    return (
                        f"https://calendar.google.com/calendar/ical/"
                        f"{quote(calendar_id, safe='@')}/public/basic.ics"
                    )
                except Exception:
                    pass  # 디코딩 실패 시 원본 유지
        return url

    def _add_subscription(self):
        name = self._name_edit.text().strip()
        url = self._url_edit.text().strip()
        if not name or not url:
            QMessageBox.warning(self, "알림", "이름과 URL을 입력하세요.")
            return

        # Google 웹 URL → iCal URL 자동 변환
        original_url = url
        url = self._normalize_google_url(url)
        if url != original_url:
            QMessageBox.information(
                self, "URL 자동 변환",
                f"웹 공유 URL이 iCalendar URL로 변환되었습니다.\n\n"
                f"변환 전:\n{original_url[:80]}...\n\n"
                f"변환 후:\n{url[:80]}..."
            )

        chosen_color = EVENT_COLORS[self._selected_color_idx]
        sub = Subscription(
            name=name, url=url,
            color=chosen_color,
            sync_interval_min=self._interval_spin.value(),
        )
        try:
            self._ctrl.add_subscription(sub)
            self._name_edit.clear()
            self._url_edit.clear()
            # 다음 구독은 자동으로 다른 색상 선택
            self._selected_color_idx = (self._selected_color_idx + 1) % len(EVENT_COLORS)
            self._apply_color_styles()
            self._refresh_list()
            QMessageBox.information(self, "추가 완료", f"'{name}' 구독이 추가되었습니다.\n첫 동기화를 실행합니다.")
            # 바로 첫 동기화
            subs = self._ctrl.get_subscriptions()
            new_sub = [s for s in subs if s.url == url]
            if new_sub:
                self._sync_one(new_sub[0])
        except Exception as e:
            QMessageBox.critical(self, "오류", f"구독 추가 실패: {e}")

    def _apply_sub_color(self, sub: Subscription, color: str, popup: QMenu):
        """선택된 색상을 구독에 적용하고 DB 업데이트."""
        popup.close()
        sub.color = color
        self._ctrl.update_subscription(sub)
        # 해당 구독의 기존 이벤트 색상도 일괄 업데이트
        self._ctrl.update_subscription_event_colors(sub.id, color)
        self._refresh_list()

    def _sync_one(self, sub: Subscription):
        count, err = self._ctrl.sync_subscription(sub)
        if err:
            QMessageBox.warning(self, "동기화 실패", f"'{sub.name}': {err}")
        else:
            QMessageBox.information(self, "동기화 완료", f"'{sub.name}': {count}개 일정 동기화됨")
        self._refresh_list()

    def _sync_all(self):
        results = self._ctrl.sync_all_subscriptions()
        lines = []
        for name, count, err in results:
            if err:
                lines.append(f"❌ {name}: {err}")
            else:
                lines.append(f"✅ {name}: {count}개")
        msg = "\n".join(lines) if lines else "동기화할 구독이 없습니다."
        QMessageBox.information(self, "전체 동기화 결과", msg)
        self._refresh_list()

    def _delete_sub(self, sub: Subscription):
        r = QMessageBox.question(
            self, "삭제 확인",
            f"'{sub.name}' 구독과 관련된 모든 일정을 삭제하시겠습니까?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if r == QMessageBox.StandardButton.Yes:
            self._ctrl.delete_subscription(sub.id)
            self._refresh_list()

    # ── 색상 선택 ────────────────────────────────────────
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
