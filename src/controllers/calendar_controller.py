"""달력 비즈니스 로직 컨트롤러"""
import logging
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional, Tuple

from src.models.database import Database
from src.models.event import Event
from src.models.subscription import Subscription
from src.utils.holidays import KoreanHolidays
from src.utils.ical import import_from_file, import_from_url, export_events
from src.utils.caldav_client import CalDAVClient, CalDAVAccount

log = logging.getLogger(__name__)


class CalendarController:
    """뷰와 모델 사이의 중재자"""

    def __init__(self):
        self.db = Database()
        self.holidays = KoreanHolidays()
        self._hidden_sub_ids: set = set()
        self._hidden_caldav_ids: set = set()
        self._refresh_hidden_cache()

    # ── 비활성 캐시 ─────────────────────────────────────
    def _refresh_hidden_cache(self):
        """비활성 구독/CalDAV 계정 ID 캐시 갱신."""
        self._hidden_sub_ids = {
            s.id for s in self.db.get_all_subscriptions() if not s.enabled
        }
        self._hidden_caldav_ids = {
            a.id for a in self.db.get_all_caldav_accounts() if not a.enabled
        }

    # ── 일정 조회 ───────────────────────────────────────
    def _filter_hidden(self, events: List[Event]) -> List[Event]:
        """비활성 구독/CalDAV 계정의 이벤트 필터링 (캐시 사용)."""
        return [
            e for e in events
            if (e.subscription_id is None or e.subscription_id not in self._hidden_sub_ids)
            and (e.caldav_account_id is None or e.caldav_account_id not in self._hidden_caldav_ids)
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
        """CalDAV/Google 서버에 이벤트 생성 후 로컬 DB에도 저장."""
        accounts = self.db.get_all_caldav_accounts()
        acc = next((a for a in accounts if a.id == account_id), None)
        if not acc:
            return self.db.add_event(event)

        event.caldav_account_id = account_id
        event.color = acc.color

        try:
            if acc.server_type == "google":
                from src.utils.google_client import GoogleCalendarClient
                client = GoogleCalendarClient()
                client.connect()
                uid = client.create_event(event)
                event.caldav_uid = uid
                log.info("Google 이벤트 생성 완료: %s (uid=%s)", event.title, uid)
            else:
                client = CalDAVClient(acc)
                client.connect()
                uid = client.create_event(event)
                event.caldav_uid = uid
                log.info("CalDAV 이벤트 생성 완료: %s (uid=%s)", event.title, uid)
        except Exception as e:
            log.warning("서버 이벤트 생성 실패: %s (로컬에만 저장)", e)

        return self.db.add_event(event)

    def update_event(self, event: Event):
        self.db.update_event(event)
        # CalDAV 이벤트이면 서버에도 반영
        if event.is_caldav and event.caldav_uid:
            self._push_caldav_update(event)

    def delete_event(self, event_id: int):
        # CalDAV 이벤트이면 서버에서도 삭제
        row = self.db.conn.execute(
            "SELECT * FROM events WHERE id=?", (event_id,)
        ).fetchone()
        if row:
            evt = self.db._row_to_event(row)
            if evt.is_caldav and evt.caldav_uid:
                self._push_caldav_delete(evt)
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
        self._refresh_hidden_cache()
        return sub_id

    def delete_subscription(self, sub_id: int):
        self.db.delete_subscription(sub_id)
        self._refresh_hidden_cache()

    def update_subscription(self, sub: Subscription):
        self.db.update_subscription(sub)
        self._refresh_hidden_cache()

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

    # ── CalDAV / Google 동기화 ─────────────────────────
    def sync_caldav_account(self, acc: CalDAVAccount,
                            center_year: int = None,
                            center_month: int = None) -> Tuple[int, str]:
        """CalDAV/Google 계정의 이벤트를 가져와 로컬 DB에 저장.
        동기화 범위: 중심 월 ±1개월 (3개월)
        """
        if acc.server_type == "google":
            return self._sync_google_account(acc, center_year, center_month)
        return self._sync_caldav_account(acc, center_year, center_month)

    @staticmethod
    def _calc_sync_range(center_year=None, center_month=None):
        """동기화 범위 계산: 중심 월 ±1개월 (3개월)"""
        yr = center_year or date.today().year
        mo = center_month or date.today().month
        # 시작: 전월 1일
        if mo == 1:
            s_yr, s_mo = yr - 1, 12
        else:
            s_yr, s_mo = yr, mo - 1
        start = date(s_yr, s_mo, 1)
        # 끝: 다음달 마지막날
        if mo == 12:
            e_yr, e_mo = yr + 1, 1
        else:
            e_yr, e_mo = yr, mo + 1
        # 다음다음달 1일 - 1일 = 다음달 마지막
        if e_mo == 12:
            end = date(e_yr, 12, 31)
        else:
            end = date(e_yr, e_mo + 1, 1) - timedelta(days=1)
        return start, end

    def _sync_caldav_account(self, acc: CalDAVAccount,
                              center_year: int = None,
                              center_month: int = None) -> Tuple[int, str]:
        """CalDAV 계정 동기화 (iCloud, 커스텀)."""
        try:
            client = CalDAVClient(acc)
            client.connect()

            start, end = self._calc_sync_range(center_year, center_month)

            events = client.fetch_all_events(start, end)
            log.info("CalDAV [%s] %s~%s 범위에서 %d개 이벤트 발견",
                     acc.name, start, end, len(events))

            # upsert: 있으면 업데이트, 없으면 삽입 (기존 데이터 보존)
            for evt in events:
                evt.caldav_account_id = acc.id
                evt.color = acc.color
                self.db.upsert_caldav_event(evt)

            log.info("CalDAV 동기화 완료 [%s]: %d개", acc.name, len(events))
            return len(events), ""
        except Exception as e:
            log.warning("CalDAV 동기화 실패 [%s]: %s", acc.name, e)
            return 0, str(e)

    def _sync_google_account(self, acc: CalDAVAccount,
                              center_year: int = None,
                              center_month: int = None) -> Tuple[int, str]:
        """Google Calendar API로 동기화."""
        try:
            from src.utils.google_client import GoogleCalendarClient
            client = GoogleCalendarClient()
            client.connect()

            start, end = self._calc_sync_range(center_year, center_month)

            events = client.fetch_all_events(start, end)
            log.info("Google [%s] %s~%s 범위에서 %d개 이벤트 발견",
                     acc.name, start, end, len(events))

            # upsert: 있으면 업데이트, 없으면 삽입 (기존 데이터 보존)
            for evt in events:
                evt.caldav_account_id = acc.id
                evt.color = acc.color
                self.db.upsert_caldav_event(evt)

            log.info("Google 동기화 완료 [%s]: %d개", acc.name, len(events))
            return len(events), ""
        except Exception as e:
            log.warning("Google 동기화 실패 [%s]: %s", acc.name, e)
            return 0, str(e)

    def sync_all_caldav(self, center_year: int = None,
                        center_month: int = None) -> List[Tuple[str, int, str]]:
        """모든 CalDAV 계정 동기화."""
        results = []
        for acc in self.db.get_all_caldav_accounts():
            if acc.enabled:
                count, err = self.sync_caldav_account(
                    acc, center_year, center_month)
                results.append((acc.name, count, err))
        return results

    def _push_caldav_update(self, event: Event):
        """CalDAV/Google 서버에 이벤트 수정 반영."""
        try:
            accounts = self.db.get_all_caldav_accounts()
            acc = next((a for a in accounts if a.id == event.caldav_account_id), None)
            if not acc:
                return

            if acc.server_type == "google":
                from src.utils.google_client import GoogleCalendarClient
                client = GoogleCalendarClient()
                client.connect()
                client.update_event(event, event.caldav_uid)
            else:
                client = CalDAVClient(acc)
                client.connect()
                # 모든 캘린더를 순회하여 이벤트 찾기
                for cal_name, cal_url in client.list_calendars():
                    if client.update_event(event, event.caldav_uid, cal_url):
                        log.info("CalDAV 수정 성공 [%s] 캘린더: %s", event.title, cal_name)
                        return
                log.warning("CalDAV 이벤트를 찾을 수 없음: uid=%s", event.caldav_uid)
        except Exception as e:
            log.warning("서버 수정 실패: %s", e)

    def _push_caldav_delete(self, event: Event):
        """CalDAV/Google 서버에서 이벤트 삭제."""
        try:
            accounts = self.db.get_all_caldav_accounts()
            acc = next((a for a in accounts if a.id == event.caldav_account_id), None)
            if not acc:
                return

            if acc.server_type == "google":
                from src.utils.google_client import GoogleCalendarClient
                client = GoogleCalendarClient()
                client.connect()
                client.delete_event(event.caldav_uid)
            else:
                client = CalDAVClient(acc)
                client.connect()
                # 모든 캘린더를 순회하여 이벤트 찾기
                for cal_name, cal_url in client.list_calendars():
                    if client.delete_event(event.caldav_uid, cal_url):
                        log.info("CalDAV 삭제 성공 [uid=%s] 캘린더: %s", event.caldav_uid, cal_name)
                        return
                log.warning("CalDAV 이벤트를 찾을 수 없음: uid=%s", event.caldav_uid)
        except Exception as e:
            log.warning("서버 삭제 실패: %s", e)

    # ── CalDAV 계정 관리 ─────────────────────────────────
    def get_caldav_accounts(self) -> list[CalDAVAccount]:
        return self.db.get_all_caldav_accounts()

    def add_caldav_account(self, acc: CalDAVAccount) -> int:
        acc_id = self.db.add_caldav_account(acc)
        self._refresh_hidden_cache()
        return acc_id

    def update_caldav_account(self, acc: CalDAVAccount):
        self.db.update_caldav_account(acc)
        self._refresh_hidden_cache()

    def update_caldav_event_colors(self, account_id: int, color: str):
        self.db.update_events_color_by_caldav_account(account_id, color)

    def delete_caldav_account(self, acc_id: int):
        self.db.delete_events_by_caldav_account(acc_id)
        self.db.delete_caldav_account(acc_id)
        self._refresh_hidden_cache()

    def has_caldav_events(self, account_id: int) -> bool:
        return bool(self.db.get_events_by_caldav_account(account_id))

    def close(self):
        self.db.close()
