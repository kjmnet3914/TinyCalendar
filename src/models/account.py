"""외부 계정 통합 모델 — iCal 구독 / Google / CalDAV"""
from dataclasses import dataclass, field
from typing import Optional


# 계정 타입 상수
TYPE_ICAL = "ical"           # iCalendar URL 구독 (읽기전용)
TYPE_GOOGLE = "google"       # Google Calendar API (양방향)
TYPE_ICLOUD = "icloud"       # iCloud CalDAV (양방향)
TYPE_CALDAV = "custom"       # 커스텀 CalDAV (양방향)

# 읽기전용 타입
READONLY_TYPES = {TYPE_ICAL}


@dataclass
class Account:
    """외부 캘린더 계정"""
    id: Optional[int] = None
    name: str = ""
    account_type: str = TYPE_ICAL       # ical, google, icloud, custom
    url: str = ""
    username: str = ""
    password: str = ""                   # 앱 비밀번호 (CalDAV), OAuth는 별도
    default_calendar: str = ""           # CalDAV 기본 캘린더 경로
    color: str = "#5b9bd5"
    sync_interval_min: int = 30
    enabled: bool = True
    last_sync: Optional[str] = None      # ISO 문자열

    @property
    def is_readonly(self) -> bool:
        """읽기전용 계정 여부 (iCal 구독)"""
        return self.account_type in READONLY_TYPES

    @property
    def is_caldav(self) -> bool:
        """CalDAV 프로토콜 사용 여부 (iCloud/커스텀)"""
        return self.account_type in {TYPE_ICLOUD, TYPE_CALDAV}

    @property
    def is_google(self) -> bool:
        return self.account_type == TYPE_GOOGLE
