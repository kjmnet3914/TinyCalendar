"""달력 비즈니스 로직 컨트롤러"""
import logging
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional, Tuple

from src.models.database import Database
from src.models.event import Event
from src.models.account import Account, TYPE_ICAL, TYPE_GOOGLE, READONLY_TYPES
from src.utils.holidays import KoreanHolidays
from src.utils.ical import import_from_file, import_from_url, export_events

log = logging.getLogger(__name__)


class CalendarController:
    """뷰와 모델 사이의 중재자"""

    def __init__(self):
        self.db = Database()
        self.holidays = KoreanHolidays()
        self._hidden_ids: set = set()
        self._refresh_hidden_cache()

    # ── 비활성 캐시 ─────────────────────────────────────
    def _refresh_hidden_cache(self):
        """비활성 계정 ID 캐시 갱신."""
        self._hidden_ids = {
            a.id for a in self.db.get_all_accounts() if not a.enabled
        }

    # ── 일정 조회 ───────────────────────────────────────
    def _filter_hidden(self, events: List[Event]) -> List[Event]:
        """비활성 계정의 이벤트 필터링 (캐시 사용)."""
        return [
            e for e in events
            if e.account_id is None or e.account_id not in self._hidden_ids
        ]

    def get_month_events(self, year: int, month: int) -> List[Event]:
        return self._filter_hidden(self.db.get_events_for_month(year, month))

    def get_events_for_date(self, d: date) -> List[Event]:
        return self._filter_hidden(self.db.get_events_for_date(d))

    def get_all_events(self) -> List[Event]:
        return self.db.get_all_events()

    def get_month_holidays(self, year: int, month: int) -> Dict[int, str]:
        return self.holidays.get_month_holidays(year, month)

    def get_holiday_name(self, d: date) -> Optional[str]:
        return self.holidays.get_holiday_name(d)

    # ── 일정 CRUD ───────────────────────────────────────
    def add_event(self, event: Event) -> int:
        return self.db.add_event(event)

    def add_event_to_server(self, event: Event, account_id: int) -> int:
        """서버에 이벤트 생성 후 로컬 DB에도 저장."""
        accounts = self.db.get_all_accounts()
        acc = next((a for a in accounts if a.id == account_id), None)
        if not acc or acc.is_readonly:
            return self.db.add_event(event)

        event.account_id = account_id
        event.color = acc.color

        try:
            client = self._get_client(acc)
            client.connect()
            uid = client.create_event(event)
            event.remote_uid = uid
            log.info("서버 이벤트 생성 완료: %s (uid=%s)", event.title, uid)
        except Exception as e:
            log.warning("서버 이벤트 생성 실패: %s (로컬에만 저장)", e)

        return self.db.add_event(event)

    def update_event(self, event: Event):
        self.db.update_event(event)
        if event.is_external and event.remote_uid:
            self._push_update(event)

    def toggle_cancelled(self, event_id: int):
        self.db.toggle_cancelled(event_id)

    def delete_event(self, event_id: int):
        row = self.db.conn.execute(
            "SELECT * FROM events WHERE id=?", (event_id,)
        ).fetchone()
        if row:
            evt = self.db._row_to_event(row)
            if evt.is_external and evt.remote_uid:
                self._push_delete(evt)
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

    # ── 계정 관리 (통합) ────────────────────────────────
    def get_accounts(self) -> List[Account]:
        return self.db.get_all_accounts()

    def get_writable_accounts(self) -> List[Account]:
        """쓰기 가능한 활성 계정만 반환."""
        return [a for a in self.db.get_all_accounts()
                if a.enabled and not a.is_readonly]

    def add_account(self, acc: Account) -> int:
        acc_id = self.db.add_account(acc)
        self._refresh_hidden_cache()
        return acc_id

    def update_account(self, acc: Account):
        self.db.update_account(acc)
        self._refresh_hidden_cache()

    def update_account_event_colors(self, acc_id: int, color: str):
        self.db.update_events_color_by_account(acc_id, color)

    def delete_account(self, acc_id: int):
        self.db.delete_account(acc_id)
        self._refresh_hidden_cache()

    def has_account_events(self, account_id: int) -> bool:
        return bool(self.db.get_events_by_account(account_id))

    def get_account_by_id(self, acc_id: int) -> Optional[Account]:
        for a in self.db.get_all_accounts():
            if a.id == acc_id:
                return a
        return None

    # ── 동기화 (통합) ───────────────────────────────────
    def sync_account(self, acc: Account,
                     center_year: int = None,
                     center_month: int = None) -> Tuple[int, str]:
        """단일 계정 동기화. (가져온 이벤트 수, 오류 메시지) 반환."""
        try:
            if acc.account_type == TYPE_ICAL:
                return self._sync_ical(acc)
            elif acc.account_type == TYPE_GOOGLE:
                return self._sync_google(acc, center_year, center_month)
            else:
                return self._sync_caldav(acc, center_year, center_month)
        except Exception as e:
            log.warning("동기화 실패 [%s]: %s", acc.name, e)
            return 0, str(e)

    def sync_all(self, center_year: int = None,
                 center_month: int = None) -> List[Tuple[str, int, str]]:
        """활성화된 모든 계정 동기화."""
        results = []
        for acc in self.db.get_enabled_accounts():
            count, err = self.sync_account(acc, center_year, center_month)
            results.append((acc.name, count, err))
        return results

    # ── 동기화: iCal 구독 ──────────────────────────────
    def _sync_ical(self, acc: Account) -> Tuple[int, str]:
        """iCal URL 구독 동기화 — 전체 교체."""
        events = import_from_url(acc.url)
        self.db.delete_events_by_account(acc.id)
        for evt in events:
            evt.color = acc.color
            evt.account_id = acc.id
            self.db.add_event(evt)
        self.db.mark_synced(acc.id)
        return len(events), ""

    # ── 동기화: CalDAV ─────────────────────────────────
    @staticmethod
    def _calc_sync_range(center_year=None, center_month=None):
        """동기화 범위: 중심 월 ±1개월 (3개월)"""
        yr = center_year or date.today().year
        mo = center_month or date.today().month
        if mo == 1:
            s_yr, s_mo = yr - 1, 12
        else:
            s_yr, s_mo = yr, mo - 1
        start = date(s_yr, s_mo, 1)
        if mo == 12:
            e_yr, e_mo = yr + 1, 1
        else:
            e_yr, e_mo = yr, mo + 1
        if e_mo == 12:
            end = date(e_yr, 12, 31)
        else:
            end = date(e_yr, e_mo + 1, 1) - timedelta(days=1)
        return start, end

    def _sync_caldav(self, acc: Account,
                     center_year=None, center_month=None) -> Tuple[int, str]:
        """CalDAV 계정 동기화 (iCloud, 커스텀)."""
        from src.utils.caldav_client import CalDAVClient
        client = CalDAVClient(acc)
        client.connect()
        start, end = self._calc_sync_range(center_year, center_month)
        events = client.fetch_all_events(start, end)
        log.info("CalDAV [%s] %s~%s: %d개 이벤트", acc.name, start, end, len(events))
        for evt in events:
            evt.account_id = acc.id
            evt.color = acc.color
            self.db.upsert_event(evt)
        self.db.mark_synced(acc.id)
        return len(events), ""

    def _sync_google(self, acc: Account,
                     center_year=None, center_month=None) -> Tuple[int, str]:
        """Google Calendar API 동기화."""
        from src.utils.google_client import GoogleCalendarClient
        client = GoogleCalendarClient()
        client.connect()
        start, end = self._calc_sync_range(center_year, center_month)
        events = client.fetch_all_events(start, end)
        log.info("Google [%s] %s~%s: %d개 이벤트", acc.name, start, end, len(events))
        for evt in events:
            evt.account_id = acc.id
            evt.color = acc.color
            self.db.upsert_event(evt)
        self.db.mark_synced(acc.id)
        return len(events), ""

    # ── 서버 반영 (수정/삭제) ───────────────────────────
    def _get_client(self, acc: Account):
        """계정 타입에 맞는 클라이언트 반환."""
        if acc.is_google:
            from src.utils.google_client import GoogleCalendarClient
            return GoogleCalendarClient()
        else:
            from src.utils.caldav_client import CalDAVClient
            return CalDAVClient(acc)

    def _push_update(self, event: Event):
        """서버에 이벤트 수정 반영."""
        try:
            acc = self.get_account_by_id(event.account_id)
            if not acc or acc.is_readonly:
                return
            client = self._get_client(acc)
            client.connect()
            if acc.is_google:
                client.update_event(event, event.remote_uid)
            else:
                for cal_name, cal_url in client.list_calendars():
                    if client.update_event(event, event.remote_uid, cal_url):
                        log.info("CalDAV 수정 성공 [%s] 캘린더: %s", event.title, cal_name)
                        return
                log.warning("CalDAV 이벤트를 찾을 수 없음: uid=%s", event.remote_uid)
        except Exception as e:
            log.warning("서버 수정 실패: %s", e)

    def _push_delete(self, event: Event):
        """서버에서 이벤트 삭제."""
        try:
            acc = self.get_account_by_id(event.account_id)
            if not acc or acc.is_readonly:
                return
            client = self._get_client(acc)
            client.connect()
            if acc.is_google:
                client.delete_event(event.remote_uid)
            else:
                for cal_name, cal_url in client.list_calendars():
                    if client.delete_event(event.remote_uid, cal_url):
                        log.info("CalDAV 삭제 성공 [uid=%s]", event.remote_uid)
                        return
                log.warning("CalDAV 이벤트를 찾을 수 없음: uid=%s", event.remote_uid)
        except Exception as e:
            log.warning("서버 삭제 실패: %s", e)

    def close(self):
        self.db.close()
