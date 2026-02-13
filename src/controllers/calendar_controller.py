"""달력 비즈니스 로직 컨트롤러"""
import logging
from datetime import date, datetime
from typing import Dict, List, Optional, Tuple

from src.models.database import Database
from src.models.event import Event
from src.models.subscription import Subscription
from src.utils.holidays import KoreanHolidays
from src.utils.ical import import_from_file, import_from_url, export_events

log = logging.getLogger(__name__)


class CalendarController:
    """뷰와 모델 사이의 중재자"""

    def __init__(self):
        self.db = Database()
        self.holidays = KoreanHolidays()

    # ── 일정 조회 ───────────────────────────────────────
    def get_month_events(self, year: int, month: int) -> List[Event]:
        return self.db.get_events_for_month(year, month)

    def get_events_for_date(self, d: date) -> List[Event]:
        return self.db.get_events_for_date(d)

    def get_all_events(self) -> List[Event]:
        return self.db.get_all_events()

    def get_month_holidays(self, year: int, month: int) -> Dict[int, str]:
        return self.holidays.get_month_holidays(year, month)

    def get_holiday_name(self, d: date) -> Optional[str]:
        return self.holidays.get_holiday_name(d)

    # ── 일정 CRUD ───────────────────────────────────────
    def add_event(self, event: Event) -> int:
        return self.db.add_event(event)

    def update_event(self, event: Event):
        self.db.update_event(event)

    def delete_event(self, event_id: int):
        self.db.delete_event(event_id)

    # ── iCalendar 파일 ──────────────────────────────────
    def import_ics_file(self, filepath: str) -> int:
        events = import_from_file(filepath)
        for evt in events:
            self.db.add_event(evt)
        return len(events)

    def export_ics(self, filepath: str) -> int:
        events = self.get_all_events()
        return export_events(events, filepath)

    # ── 구독 관리 ───────────────────────────────────────
    def get_subscriptions(self) -> List[Subscription]:
        return self.db.get_all_subscriptions()

    def add_subscription(self, sub: Subscription) -> int:
        sub_id = self.db.add_subscription(sub)
        return sub_id

    def delete_subscription(self, sub_id: int):
        self.db.delete_subscription(sub_id)

    def update_subscription(self, sub: Subscription):
        self.db.update_subscription(sub)

    def update_subscription_event_colors(self, sub_id: int, color: str):
        """구독에 속한 모든 이벤트의 색상을 일괄 변경."""
        self.db.update_events_color_by_subscription(sub_id, color)

    # ── 구독 동기화 ─────────────────────────────────────
    def sync_subscription(self, sub: Subscription) -> Tuple[int, str]:
        """단일 구독 동기화. (가져온 이벤트 수, 오류 메시지) 반환."""
        try:
            events = import_from_url(sub.url)
            # 기존 이벤트 삭제 후 새로 삽입 (전체 교체)
            self.db.delete_events_by_subscription(sub.id)
            for evt in events:
                evt.color = sub.color  # 구독 색상 적용
                self.db.add_event(evt, subscription_id=sub.id)
            self.db.mark_synced(sub.id)
            return len(events), ""
        except Exception as e:
            log.warning("구독 동기화 실패 [%s]: %s", sub.name, e)
            return 0, str(e)

    def sync_all_subscriptions(self) -> List[Tuple[str, int, str]]:
        """활성화된 모든 구독 동기화. [(이름, 이벤트수, 오류)] 반환."""
        results = []
        for sub in self.db.get_enabled_subscriptions():
            count, err = self.sync_subscription(sub)
            results.append((sub.name, count, err))
        return results

    def close(self):
        self.db.close()
