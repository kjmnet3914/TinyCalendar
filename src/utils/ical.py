"""iCalendar (.ics) 가져오기 / 내보내기 / URL 구독"""
from datetime import date, time, datetime, timedelta
from pathlib import Path
from typing import List, Optional, Tuple
import uuid

import requests
from icalendar import Calendar, Event as VEvent

from src.models.event import Event

# ── 색상 매핑 (CATEGORIES → 앱 색상) ───────────────────
_DEFAULT_COLOR = "#e94560"


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  내보내기 (Export)
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
def export_events(events: List[Event], filepath: str) -> int:
    """Event 리스트를 .ics 파일로 내보내기. 내보낸 이벤트 수 반환."""
    cal = Calendar()
    cal.add("prodid", "-//TinyCalendar//KO")
    cal.add("version", "2.0")
    cal.add("calscale", "GREGORIAN")

    for evt in events:
        ve = VEvent()
        ve.add("uid", f"{uuid.uuid4()}@tinycalendar")
        ve.add("summary", evt.title)
        if evt.description:
            ve.add("description", evt.description)

        if evt.is_all_day:
            ve.add("dtstart", evt.event_date)
            ve.add("dtend", evt.event_date + timedelta(days=1))
        else:
            dt_start = datetime.combine(evt.event_date, evt.start_time or time(0, 0))
            dt_end = datetime.combine(evt.event_date, evt.end_time or time(23, 59))
            ve.add("dtstart", dt_start)
            ve.add("dtend", dt_end)

        ve.add("dtstamp", datetime.now())
        # 색상을 X-APPLE-CALENDAR-COLOR로 저장 (Apple/Google 호환)
        ve.add("x-apple-calendar-color", evt.color)

        cal.add_component(ve)

    Path(filepath).write_bytes(cal.to_ical())
    return len(events)


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  가져오기 (Import)
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
def parse_ics(data: bytes) -> List[Event]:
    """ICS 바이트 데이터를 파싱하여 Event 리스트 반환."""
    cal = Calendar.from_ical(data)
    results: List[Event] = []

    for component in cal.walk():
        if component.name != "VEVENT":
            continue

        evt = _vevent_to_event(component)
        if evt:
            results.append(evt)

    return results


def import_from_file(filepath: str) -> List[Event]:
    """로컬 .ics 파일에서 이벤트 가져오기."""
    data = Path(filepath).read_bytes()
    return parse_ics(data)


def import_from_url(url: str, timeout: int = 15) -> List[Event]:
    """원격 .ics URL에서 이벤트 가져오기 (Google Calendar, iCloud 등)."""
    # webcal:// → https:// 변환 (iCloud 등에서 사용)
    if url.startswith("webcal://"):
        url = "https://" + url[len("webcal://"):]
    headers = {
        "User-Agent": "TinyCalendar/1.0 (iCal client)",
        "Accept": "text/calendar, application/ics, text/plain, */*",
    }
    resp = requests.get(url, timeout=timeout, headers=headers)
    resp.raise_for_status()

    # 응답이 HTML인 경우 (로그인 페이지, 리다이렉트 등) 차단
    content_type = resp.headers.get("Content-Type", "")
    body_start = resp.content[:200].strip().lower()
    if b"<!doctype" in body_start or b"<html" in body_start:
        raise ValueError(
            f"서버가 iCalendar 데이터 대신 HTML 페이지를 반환했습니다.\n"
            f"URL이 공개 .ics 링크인지 확인하세요.\n"
            f"Content-Type: {content_type}"
        )

    return parse_ics(resp.content)


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  내부 헬퍼
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
def _vevent_to_event(ve) -> Optional[Event]:
    """VEVENT → Event 변환."""
    summary = str(ve.get("summary", "")).strip()
    if not summary:
        return None

    dtstart = ve.get("dtstart")
    if dtstart is None:
        return None
    dt = dtstart.dt

    # date vs datetime 판별
    if isinstance(dt, datetime):
        event_date = dt.date()
        start_time = dt.time()
        is_all_day = False
        # dtend
        dtend = ve.get("dtend")
        end_time = dtend.dt.time() if dtend and isinstance(dtend.dt, datetime) else None
    elif isinstance(dt, date):
        event_date = dt
        start_time = None
        end_time = None
        is_all_day = True
    else:
        return None

    desc = str(ve.get("description", "")).strip()

    # 색상 추출 시도
    color = _DEFAULT_COLOR
    x_color = ve.get("x-apple-calendar-color")
    if x_color:
        color = str(x_color).strip()

    return Event(
        title=summary,
        description=desc,
        event_date=event_date,
        start_time=start_time,
        end_time=end_time,
        color=color,
        is_all_day=is_all_day,
    )
