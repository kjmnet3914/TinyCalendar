"""한국 공휴일 관리 (holidays 패키지 래퍼)"""
import holidays
from datetime import date
from typing import Dict, Optional


class KoreanHolidays:
    """연도별 캐싱으로 한국 공휴일 조회"""

    def __init__(self):
        self._cache: Dict[int, holidays.KR] = {}

    def _get_year(self, year: int) -> holidays.KR:
        if year not in self._cache:
            self._cache[year] = holidays.KR(years=year, language="ko")
        return self._cache[year]

    def get_holiday_name(self, d: date) -> Optional[str]:
        return self._get_year(d.year).get(d)

    def is_holiday(self, d: date) -> bool:
        return self.get_holiday_name(d) is not None

    def get_month_holidays(self, year: int, month: int) -> Dict[int, str]:
        """해당 월의 공휴일 {일: 이름} 반환"""
        kr = self._get_year(year)
        return {d.day: name for d, name in kr.items()
                if d.year == year and d.month == month}
