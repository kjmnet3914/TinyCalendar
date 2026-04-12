"""CalDAV 클라이언트 — 서버 일정 읽기/쓰기/삭제"""
import logging
from datetime import date, datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))
from typing import List, Optional, Tuple
from dataclasses import dataclass

import caldav
from icalendar import Calendar as iCalendar, Event as iEvent, vText

from src.models.event import Event

log = logging.getLogger(__name__)

# ── CalDAV 서버 프리셋 ──────────────────────────────────
PRESETS = {
    "google": {
        "name": "Google Calendar",
        "url": "https://www.googleapis.com/caldav/v2/",
        "hint": "앱 비밀번호 필요 (Google 계정 → 보안 → 2단계 인증 → 앱 비밀번호)",
    },
    "icloud": {
        "name": "Apple iCloud",
        "url": "https://caldav.icloud.com/",
        "hint": "앱 전용 비밀번호 필요 (appleid.apple.com → 로그인 및 보안 → 앱 전용 비밀번호)",
    },
    "custom": {
        "name": "사용자 지정",
        "url": "",
        "hint": "CalDAV 서버 URL을 직접 입력하세요",
    },
}


@dataclass
class CalDAVAccount:
    """CalDAV 계정 정보"""
    id: Optional[int] = None
    name: str = ""
    server_type: str = "google"   # google, icloud, custom
    url: str = ""
    username: str = ""
    password: str = ""            # 앱 비밀번호
    default_calendar: str = ""    # 기본 캘린더 경로
    color: str = "#5b9bd5"        # 이벤트 표시 색상
    enabled: bool = True


class CalDAVClient:
    """CalDAV 서버와 통신하는 클라이언트"""

    def __init__(self, account: CalDAVAccount):
        self._account = account
        self._client: Optional[caldav.DAVClient] = None
        self._principal = None

    def connect(self) -> bool:
        """서버에 연결. 성공 시 True 반환."""
        try:
            self._client = caldav.DAVClient(
                url=self._account.url,
                username=self._account.username,
                password=self._account.password,
            )
            self._principal = self._client.principal()
            log.info("CalDAV 연결 성공: %s", self._account.name)
            return True
        except Exception as e:
            log.error("CalDAV 연결 실패 [%s]: %s", self._account.name, e)
            raise ConnectionError(f"CalDAV 연결 실패: {e}")

    def list_calendars(self) -> List[Tuple[str, str]]:
        """사용 가능한 캘린더 목록 반환. [(이름, URL)]"""
        if not self._principal:
            self.connect()
        calendars = self._principal.calendars()
        return [(str(c.name), str(c.url)) for c in calendars]

    def get_calendar(self, cal_url: str = None):
        """특정 캘린더 가져오기. URL 없으면 VEVENT 지원 캘린더."""
        if not self._principal:
            self.connect()
        if cal_url:
            return self._client.calendar(url=cal_url)
        calendars = self._principal.calendars()
        if not calendars:
            raise ValueError("사용 가능한 캘린더가 없습니다.")
        # default_calendar 설정이 있으면 해당 캘린더 반환
        if self._account.default_calendar:
            for c in calendars:
                if str(c.url) == self._account.default_calendar:
                    return c
        # VEVENT를 지원하는 캘린더 우선 선택 (미리 알림/작업 제외)
        for c in calendars:
            name = str(c.name).lower()
            if "미리 알림" in name or "작업" in name or "reminder" in name or "task" in name:
                continue
            return c
        return calendars[0]

    def fetch_events(self, start: date, end: date,
                     cal_url: str = None) -> List[Event]:
        """지정 기간의 이벤트 가져오기."""
        cal = self.get_calendar(cal_url)
        results = cal.date_search(
            start=datetime.combine(start, datetime.min.time()),
            end=datetime.combine(end, datetime.max.time()),
            expand=True,
        )
        events = []
        for item in results:
            try:
                evt = self._caldav_to_event(item)
                if evt:
                    events.append(evt)
            except Exception as e:
                log.warning("CalDAV 이벤트 파싱 실패: %s", e)
        return events

    def fetch_all_events(self, start: date, end: date) -> List[Event]:
        """모든 캘린더에서 이벤트 가져오기."""
        if not self._principal:
            self.connect()
        all_events = []
        for cal in self._principal.calendars():
            cal_name = str(cal.name)
            log.info("CalDAV 캘린더 검색: %s", cal_name)
            try:
                results = cal.date_search(
                    start=datetime.combine(start, datetime.min.time()),
                    end=datetime.combine(end, datetime.max.time()),
                    expand=True,
                )
                for item in results:
                    try:
                        evt = self._caldav_to_event(item)
                        if evt:
                            # UID 저장
                            ical = __import__('icalendar').Calendar.from_ical(item.data)
                            for comp in ical.walk():
                                if comp.name == "VEVENT" and comp.get("uid"):
                                    evt.caldav_uid = str(comp.get("uid"))
                                    break
                            all_events.append(evt)
                    except Exception as e:
                        log.warning("이벤트 파싱 실패 [%s]: %s", cal_name, e)
                log.info("  → %s: %d개 이벤트", cal_name, len(results))
            except Exception as e:
                log.warning("캘린더 검색 실패 [%s]: %s", cal_name, e)
        return all_events

    def create_event(self, evt: Event, cal_url: str = None) -> str:
        """서버에 새 이벤트 생성. UID 반환."""
        cal = self.get_calendar(cal_url)
        vcal = self._event_to_vcal(evt)
        created = cal.save_event(vcal)
        log.info("CalDAV 이벤트 생성: %s", evt.title)
        return str(created.id) if created.id else ""

    def _find_event_on_server(self, uid: str, cal_url: str = None):
        """서버에서 UID로 이벤트 객체를 찾는다. 여러 방법 시도."""
        cal = self.get_calendar(cal_url)

        # 방법 1: event_by_uid (표준)
        try:
            return cal.event_by_uid(uid)
        except Exception:
            pass

        # 방법 2: URL 직접 구성 (iCloud 형식: uid.ics)
        try:
            event_url = f"{cal.url}{uid}.ics"
            return cal.event_by_url(event_url)
        except Exception:
            pass

        # 방법 3: 전체 검색으로 UID 매칭
        try:
            from datetime import datetime as dt
            results = cal.events()
            for item in results:
                raw = str(item.data) if item.data else ""
                if uid in raw:
                    return item
        except Exception:
            pass

        return None

    def update_event(self, evt: Event, uid: str,
                     cal_url: str = None) -> bool:
        """서버 이벤트 수정."""
        try:
            event = self._find_event_on_server(uid, cal_url)
            if not event:
                return False
            vcal = self._event_to_vcal(evt, uid=uid)
            event.data = vcal
            event.save()
            log.info("CalDAV 이벤트 수정: %s", evt.title)
            return True
        except Exception as e:
            log.error("CalDAV 이벤트 수정 실패: %s", e)
            return False

    def delete_event(self, uid: str, cal_url: str = None) -> bool:
        """서버 이벤트 삭제."""
        try:
            event = self._find_event_on_server(uid, cal_url)
            if not event:
                return False
            event.delete()
            log.info("CalDAV 이벤트 삭제: uid=%s", uid)
            return True
        except Exception as e:
            log.error("CalDAV 이벤트 삭제 실패: %s", e)
            return False

    # ── 변환 헬퍼 ──────────────────────────────────────
    @staticmethod
    def _caldav_to_event(item) -> Optional[Event]:
        """CalDAV 이벤트 → Event 모델 변환."""
        ical = iCalendar.from_ical(item.data)
        for comp in ical.walk():
            if comp.name != "VEVENT":
                continue
            dtstart = comp.get("dtstart")
            if not dtstart:
                continue
            dt = dtstart.dt
            evt = Event(
                title=str(comp.get("summary", "")),
                description=str(comp.get("description", "")),
            )
            if isinstance(dt, datetime):
                # 타임존 있으면 KST로 변환
                if dt.tzinfo is not None:
                    dt = dt.astimezone(KST)
                evt.event_date = dt.date()
                evt.start_time = dt.time().replace(tzinfo=None)
                evt.is_all_day = False
                dtend = comp.get("dtend")
                if dtend and isinstance(dtend.dt, datetime):
                    edt = dtend.dt
                    if edt.tzinfo is not None:
                        edt = edt.astimezone(KST)
                    evt.end_time = edt.time().replace(tzinfo=None)
            else:
                evt.event_date = dt
                evt.is_all_day = True
            return evt
        return None

    @staticmethod
    def _event_to_vcal(evt: Event, uid: str = None) -> str:
        """Event 모델 → iCalendar VCALENDAR 문자열 변환."""
        cal = iCalendar()
        cal.add("prodid", "-//TinyCalendar//CalDAV//KO")
        cal.add("version", "2.0")

        vevent = iEvent()
        if uid:
            vevent.add("uid", uid)
        vevent.add("summary", evt.title)
        if evt.description:
            vevent["description"] = vText(evt.description)
        vevent.add("dtstamp", datetime.now())

        if evt.is_all_day:
            vevent.add("dtstart", evt.event_date)
            vevent.add("dtend", evt.event_date + timedelta(days=1))
        else:
            if evt.start_time:
                vevent.add("dtstart",
                           datetime.combine(evt.event_date, evt.start_time,
                                            tzinfo=KST))
            if evt.end_time:
                vevent.add("dtend",
                           datetime.combine(evt.event_date, evt.end_time,
                                            tzinfo=KST))

        cal.add_component(vevent)
        return cal.to_ical().decode("utf-8")
