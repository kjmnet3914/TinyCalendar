"""일정 데이터 모델"""
from dataclasses import dataclass, field
from datetime import date, time
from typing import Optional


@dataclass
class Event:
    """달력 일정 항목"""
    id: Optional[int] = None
    title: str = ""
    description: str = ""
    event_date: date = field(default_factory=date.today)
    start_time: Optional[time] = None
    end_time: Optional[time] = None
    color: str = "#e94560"
    is_all_day: bool = True
    repeat_type: str = "none"          # none, daily, weekly, monthly, yearly
    repeat_end_date: Optional[date] = None
    subscription_id: Optional[int] = None  # 구독 일정이면 구독 ID
    caldav_uid: Optional[str] = None       # CalDAV 서버 이벤트 UID
    caldav_account_id: Optional[int] = None  # CalDAV 계정 ID

    @property
    def is_subscription(self) -> bool:
        """구독에서 가져온 일정인지 여부"""
        return self.subscription_id is not None

    @property
    def is_caldav(self) -> bool:
        """CalDAV 서버 일정인지 여부"""
        return self.caldav_account_id is not None

    @property
    def time_str(self) -> str:
        """시간 표시 문자열"""
        if self.is_all_day:
            return "종일"
        parts = []
        if self.start_time:
            parts.append(self.start_time.strftime("%H:%M"))
        if self.end_time:
            parts.append(self.end_time.strftime("%H:%M"))
        return " - ".join(parts) if parts else ""
