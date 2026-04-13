"""텍스트에서 일정 정보 추출 — Claude API 사용"""
import json
import logging
from datetime import date, time
from pathlib import Path
from typing import Optional

log = logging.getLogger(__name__)

# 데이터 경로
DATA_DIR = Path(__file__).resolve().parent.parent.parent / "data"
API_KEY_PATH = DATA_DIR / "anthropic_api_key.txt"
CUSTOM_RULES_PATH = DATA_DIR / "parse_rules.txt"

# 기본 규칙 (초기 파일 생성 시 사용)
_DEFAULT_RULES = """\
# 일정 추출 커스텀 규칙
# 아래에 자유롭게 규칙을 추가하세요. AI가 텍스트를 분석할 때 참고합니다.
# '#'으로 시작하는 줄은 무시됩니다.

반차-오전: 시작 09:00, 종료 13:00
반차-오후: 시작 13:00, 종료 18:00
연차/휴가(종일): 종일 일정으로 처리
휴가 승인 메일: 제목에 신청자 이름 포함 (예: "유승현 휴가(반차-오후)")
회의 안내: 장소 정보를 메모에 포함
"""

_SYSTEM_PROMPT = """\
당신은 텍스트에서 일정(이벤트) 정보를 추출하는 전문가입니다.
사용자가 메일, 메시지, 공지 등 텍스트를 보내면 일정 정보를 JSON으로 추출하세요.

규칙:
- 메일 발송일이 아닌, 실제 일정/행사/회의 날짜를 추출하세요.
- 여러 일정이 있으면 가장 중요한 첫 번째 일정을 추출하세요.
- 제목에서 "Re:", "Fw:", "FW:" 등 메일 접두사는 제거하세요.
- 날짜를 찾을 수 없으면 event_date를 null로 하세요.
- 시간을 찾을 수 없으면 start_time, end_time을 null로 하세요.
- 연도가 축약된 경우('26년) 2000을 더하세요.

제목 작성 규칙:
- 제목은 캘린더에서 한눈에 내용을 파악할 수 있도록 핵심만 간결하게 작성하세요.
- 메일 Subject를 그대로 쓰지 말고, 실제 일정 내용을 반영하세요.
- 사람 이름이 있으면 제목에 포함하세요.

시간 해석 규칙:
- "반차-오전": start_time="09:00", end_time="13:00"
- "반차-오후": start_time="13:00", end_time="18:00"
- "연차", "휴가" (종일): start_time=null, end_time=null (종일 일정)
- "조퇴": 별도 시간이 없으면 start_time=null로 두세요.

휴가/부재 관련:
- 휴가 승인, 부재 알림 등은 해당 직원의 부재 일정으로 등록하세요.
- 제목 예시: "유승현 휴가(반차-오후)", "김철수 연차"

반드시 아래 JSON 형식만 출력하세요. 다른 텍스트는 출력하지 마세요:
{
  "title": "일정 제목",
  "event_date": "YYYY-MM-DD",
  "start_time": "HH:MM",
  "end_time": "HH:MM",
  "description": "장소, 참석자 등 부가 정보 요약"
}
"""


def get_custom_rules() -> str:
    """커스텀 규칙 파일 읽기. 없으면 기본 규칙 파일 생성."""
    if not CUSTOM_RULES_PATH.exists():
        save_custom_rules(_DEFAULT_RULES)
    return CUSTOM_RULES_PATH.read_text(encoding="utf-8")


def save_custom_rules(text: str):
    """커스텀 규칙 저장."""
    CUSTOM_RULES_PATH.parent.mkdir(parents=True, exist_ok=True)
    CUSTOM_RULES_PATH.write_text(text, encoding="utf-8")


def _build_prompt() -> str:
    """시스템 프롬프트 + 커스텀 규칙 합성."""
    rules = get_custom_rules()
    # 주석 제거
    active_rules = "\n".join(
        line for line in rules.splitlines()
        if line.strip() and not line.strip().startswith("#")
    )
    if active_rules.strip():
        return _SYSTEM_PROMPT + "\n\n사용자 정의 추가 규칙:\n" + active_rules
    return _SYSTEM_PROMPT


def get_api_key() -> Optional[str]:
    """저장된 API 키를 읽는다."""
    if API_KEY_PATH.exists():
        key = API_KEY_PATH.read_text(encoding="utf-8").strip()
        if key:
            return key
    return None


def save_api_key(key: str):
    """API 키를 파일에 저장."""
    API_KEY_PATH.parent.mkdir(parents=True, exist_ok=True)
    API_KEY_PATH.write_text(key.strip(), encoding="utf-8")


def is_available() -> bool:
    """API 키가 설정되어 있는지 확인."""
    return bool(get_api_key())


def parse_event_text(text: str) -> dict:
    """Claude API로 텍스트에서 일정 정보를 추출.

    Returns:
        {
            "title": str,
            "event_date": date | None,
            "start_time": time | None,
            "end_time": time | None,
            "description": str,
        }
    Raises:
        RuntimeError: API 키가 없거나 호출 실패 시
    """
    api_key = get_api_key()
    if not api_key:
        raise RuntimeError("Anthropic API 키가 설정되지 않았습니다.")

    import anthropic
    import httpx
    with httpx.Client(verify=False) as http_client:
        client = anthropic.Anthropic(api_key=api_key, http_client=http_client)

        message = client.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=500,
            system=_build_prompt(),
            messages=[{"role": "user", "content": text.strip()}],
        )

    raw = message.content[0].text.strip()
    log.info("Claude API 응답: %s", raw)

    # JSON 파싱
    try:
        # ```json ... ``` 블록이 있으면 추출
        if "```" in raw:
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        data = json.loads(raw)
    except (json.JSONDecodeError, IndexError) as e:
        log.warning("JSON 파싱 실패: %s / 원본: %s", e, raw)
        raise RuntimeError(f"응답 파싱 실패: {raw[:200]}")

    # dict → 타입 변환
    result = {
        "title": data.get("title", ""),
        "event_date": None,
        "start_time": None,
        "end_time": None,
        "description": data.get("description", ""),
    }

    if data.get("event_date"):
        try:
            result["event_date"] = date.fromisoformat(data["event_date"])
        except ValueError:
            pass

    if data.get("start_time"):
        try:
            parts = data["start_time"].split(":")
            result["start_time"] = time(int(parts[0]), int(parts[1]))
        except (ValueError, IndexError):
            pass

    if data.get("end_time"):
        try:
            parts = data["end_time"].split(":")
            result["end_time"] = time(int(parts[0]), int(parts[1]))
        except (ValueError, IndexError):
            pass

    return result
