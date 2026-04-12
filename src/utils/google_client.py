"""Google Calendar API 클라이언트 — OAuth 2.0 인증 + 일정 CRUD"""
import json
import logging
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import List, Optional, Tuple

from src.models.event import Event

log = logging.getLogger(__name__)

# 토큰 저장 경로
DATA_DIR = Path(__file__).resolve().parent.parent.parent / "data"
TOKEN_PATH = DATA_DIR / "google_token.json"
CREDENTIALS_PATH = DATA_DIR / "google_credentials.json"

# Google Calendar API 범위
SCOPES = ["https://www.googleapis.com/auth/calendar"]


def has_credentials() -> bool:
    """OAuth 자격 증명 파일이 있는지 확인."""
    return CREDENTIALS_PATH.exists()


def get_credentials_setup_guide() -> str:
    """OAuth 자격 증명 설정 안내문."""
    return (
        "Google Calendar 연동을 위해 OAuth 자격 증명이 필요합니다.\n\n"
        "설정 방법:\n"
        "1. https://console.cloud.google.com 접속\n"
        "2. 프로젝트 생성 (또는 기존 프로젝트 선택)\n"
        "3. 'API 및 서비스' → '라이브러리' → 'Google Calendar API' 사용 설정\n"
        "4. 'API 및 서비스' → '사용자 인증 정보' → '+ 사용자 인증 정보 만들기'\n"
        "   → 'OAuth 클라이언트 ID' → 애플리케이션 유형: '데스크톱 앱'\n"
        "5. 생성된 JSON 다운로드\n"
        f"6. 다운로드한 파일을 다음 경로에 저장:\n   {CREDENTIALS_PATH}\n"
    )


def authenticate() -> object:
    """OAuth 2.0 인증 수행. credentials 객체 반환."""
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow

    creds = None

    # 기존 토큰이 있으면 로드
    if TOKEN_PATH.exists():
        try:
            creds = Credentials.from_authorized_user_file(str(TOKEN_PATH), SCOPES)
        except Exception:
            pass

    # 토큰이 없거나 만료됨
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            try:
                creds.refresh(Request())
            except Exception:
                creds = None

        if not creds:
            if not CREDENTIALS_PATH.exists():
                raise FileNotFoundError(
                    f"OAuth 자격 증명 파일이 없습니다.\n"
                    f"경로: {CREDENTIALS_PATH}\n\n"
                    + get_credentials_setup_guide()
                )
            flow = InstalledAppFlow.from_client_secrets_file(
                str(CREDENTIALS_PATH), SCOPES
            )
            creds = flow.run_local_server(
                port=8090,
                open_browser=True,
                timeout_seconds=300,
                success_message="✅ Google Calendar 인증 완료! 이 창을 닫아도 됩니다.",
            )

        # 토큰 저장
        TOKEN_PATH.parent.mkdir(parents=True, exist_ok=True)
        TOKEN_PATH.write_text(creds.to_json())
        log.info("Google OAuth 토큰 저장 완료")

    return creds


class GoogleCalendarClient:
    """Google Calendar API 클라이언트"""

    def __init__(self):
        self._service = None

    def connect(self):
        """Google Calendar API에 연결."""
        from googleapiclient.discovery import build
        creds = authenticate()
        self._service = build("calendar", "v3", credentials=creds)
        log.info("Google Calendar API 연결 성공")

    def list_calendars(self) -> List[Tuple[str, str]]:
        """캘린더 목록 반환. [(이름, ID)]"""
        if not self._service:
            self.connect()
        result = self._service.calendarList().list().execute()
        calendars = result.get("items", [])
        return [(c.get("summary", ""), c.get("id", "")) for c in calendars]

    def fetch_events(self, start: date, end: date,
                     calendar_id: str = "primary") -> List[Event]:
        """지정 기간의 이벤트 가져오기."""
        if not self._service:
            self.connect()

        time_min = datetime.combine(start, datetime.min.time()).isoformat() + "Z"
        time_max = datetime.combine(end, datetime.max.time()).isoformat() + "Z"

        all_events = []
        page_token = None

        while True:
            result = self._service.events().list(
                calendarId=calendar_id,
                timeMin=time_min,
                timeMax=time_max,
                singleEvents=True,
                orderBy="startTime",
                pageToken=page_token,
            ).execute()

            for item in result.get("items", []):
                try:
                    evt = self._api_to_event(item)
                    if evt:
                        all_events.append(evt)
                except Exception as e:
                    log.warning("Google 이벤트 파싱 실패: %s", e)

            page_token = result.get("nextPageToken")
            if not page_token:
                break

        return all_events

    def fetch_all_events(self, start: date, end: date) -> List[Event]:
        """모든 캘린더에서 이벤트 가져오기."""
        calendars = self.list_calendars()
        all_events = []
        for cal_name, cal_id in calendars:
            log.info("Google 캘린더 검색: %s", cal_name)
            try:
                events = self.fetch_events(start, end, cal_id)
                log.info("  → %s: %d개 이벤트", cal_name, len(events))
                all_events.extend(events)
            except Exception as e:
                log.warning("캘린더 검색 실패 [%s]: %s", cal_name, e)
        return all_events

    def create_event(self, evt: Event,
                     calendar_id: str = "primary") -> str:
        """서버에 새 이벤트 생성. 이벤트 ID 반환."""
        if not self._service:
            self.connect()
        body = self._event_to_api(evt)
        result = self._service.events().insert(
            calendarId=calendar_id, body=body
        ).execute()
        log.info("Google 이벤트 생성: %s", evt.title)
        return result.get("id", "")

    def update_event(self, evt: Event, event_id: str,
                     calendar_id: str = "primary") -> bool:
        """서버 이벤트 수정."""
        if not self._service:
            self.connect()
        body = self._event_to_api(evt)
        try:
            self._service.events().update(
                calendarId=calendar_id, eventId=event_id, body=body
            ).execute()
            log.info("Google 이벤트 수정: %s", evt.title)
            return True
        except Exception as e:
            log.error("Google 이벤트 수정 실패: %s", e)
            return False

    def delete_event(self, event_id: str,
                     calendar_id: str = "primary") -> bool:
        """서버 이벤트 삭제."""
        if not self._service:
            self.connect()
        try:
            self._service.events().delete(
                calendarId=calendar_id, eventId=event_id
            ).execute()
            log.info("Google 이벤트 삭제: id=%s", event_id)
            return True
        except Exception as e:
            log.error("Google 이벤트 삭제 실패: %s", e)
            return False

    # ── 변환 헬퍼 ──────────────────────────────────────
    @staticmethod
    def _api_to_event(item: dict) -> Optional[Event]:
        """Google Calendar API 이벤트 → Event 모델."""
        summary = item.get("summary", "")
        description = item.get("description", "")

        start_info = item.get("start", {})
        end_info = item.get("end", {})

        evt = Event(
            title=summary,
            description=description,
        )

        # 이벤트 ID를 caldav_uid에 저장 (재활용)
        evt.caldav_uid = item.get("id", "")

        KST = timezone(timedelta(hours=9))
        if "date" in start_info:
            # 종일 이벤트
            evt.event_date = date.fromisoformat(start_info["date"])
            evt.is_all_day = True
        elif "dateTime" in start_info:
            # 시간 지정 이벤트 — KST로 변환
            dt = datetime.fromisoformat(start_info["dateTime"])
            dt_kst = dt.astimezone(KST)
            evt.event_date = dt_kst.date()
            evt.start_time = dt_kst.time().replace(tzinfo=None)
            evt.is_all_day = False

            if "dateTime" in end_info:
                end_dt = datetime.fromisoformat(end_info["dateTime"])
                end_kst = end_dt.astimezone(KST)
                evt.end_time = end_kst.time().replace(tzinfo=None)

        return evt

    @staticmethod
    def _event_to_api(evt: Event) -> dict:
        """Event 모델 → Google Calendar API 이벤트."""
        KST = timezone(timedelta(hours=9))
        body = {
            "summary": evt.title,
            "description": evt.description or "",
        }

        if evt.is_all_day:
            body["start"] = {"date": evt.event_date.isoformat()}
            body["end"] = {"date": (evt.event_date + timedelta(days=1)).isoformat()}
        else:
            if evt.start_time:
                start_dt = datetime.combine(evt.event_date, evt.start_time, tzinfo=KST)
                body["start"] = {"dateTime": start_dt.isoformat(), "timeZone": "Asia/Seoul"}
            if evt.end_time:
                end_dt = datetime.combine(evt.event_date, evt.end_time, tzinfo=KST)
                body["end"] = {"dateTime": end_dt.isoformat(), "timeZone": "Asia/Seoul"}

        return body
