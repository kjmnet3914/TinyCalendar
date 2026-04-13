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
    account_id: Optional[int] = None   # 외부 계정 ID (None=로컬)
    remote_uid: Optional[str] = None   # 서버 이벤트 UID
    cancelled: bool = False            # 취소된 일정 (취소선 표시)

    @property
    def is_local(self) -> bool:
        """로컬 일정인지 여부"""
        return self.account_id is None

    @property
    def is_external(self) -> bool:
        """외부 계정 일정인지 여부"""
        return self.account_id is not None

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
