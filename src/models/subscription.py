"""구독 데이터 모델"""
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


@dataclass
class Subscription:
    """iCalendar URL 구독 항목"""
    id: Optional[int] = None
    name: str = ""
    url: str = ""
    color: str = "#5b9bd5"
    sync_interval_min: int = 30       # 동기화 주기 (분)
    enabled: bool = True
    last_sync: Optional[str] = None   # ISO 문자열
