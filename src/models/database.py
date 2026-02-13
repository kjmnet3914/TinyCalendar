"""SQLite 데이터베이스 관리"""
import sqlite3
from pathlib import Path
from datetime import date, time, datetime
from typing import List, Optional

from src.models.event import Event
from src.models.subscription import Subscription

DB_PATH = Path(__file__).resolve().parent.parent.parent / "data" / "tinycalendar.db"


class Database:
    """일정 + 구독 DB CRUD"""

    def __init__(self):
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(DB_PATH))
        self.conn.row_factory = sqlite3.Row
        self._create_tables()
        self._migrate()

    # ── 스키마 ──────────────────────────────────────────
    def _create_tables(self):
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS subscriptions (
                id                INTEGER PRIMARY KEY AUTOINCREMENT,
                name              TEXT    NOT NULL,
                url               TEXT    NOT NULL UNIQUE,
                color             TEXT    DEFAULT '#5b9bd5',
                sync_interval_min INTEGER DEFAULT 30,
                enabled           INTEGER DEFAULT 1,
                last_sync         TEXT
            );
            CREATE TABLE IF NOT EXISTS events (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                title           TEXT    NOT NULL,
                description     TEXT    DEFAULT '',
                event_date      TEXT    NOT NULL,
                start_time      TEXT,
                end_time        TEXT,
                color           TEXT    DEFAULT '#e94560',
                is_all_day      INTEGER DEFAULT 1,
                repeat_type     TEXT    DEFAULT 'none',
                repeat_end_date TEXT,
                subscription_id INTEGER,
                created_at      TEXT    DEFAULT CURRENT_TIMESTAMP,
                updated_at      TEXT    DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (subscription_id) REFERENCES subscriptions(id)
            );
        """)
        self.conn.commit()

    def _migrate(self):
        """기존 DB에 subscription_id 컬럼이 없으면 추가"""
        cols = [r["name"] for r in self.conn.execute("PRAGMA table_info(events)")]
        if "subscription_id" not in cols:
            self.conn.execute("ALTER TABLE events ADD COLUMN subscription_id INTEGER")
            self.conn.commit()

    # ══════════════════════════════════════════════════
    #  일정 CRUD
    # ══════════════════════════════════════════════════
    def add_event(self, event: Event, subscription_id: int | None = None) -> int:
        cur = self.conn.execute(
            """INSERT INTO events
               (title, description, event_date, start_time, end_time,
                color, is_all_day, repeat_type, repeat_end_date, subscription_id)
               VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (*self._event_to_tuple(event), subscription_id),
        )
        self.conn.commit()
        return cur.lastrowid

    def update_event(self, event: Event):
        self.conn.execute(
            """UPDATE events
               SET title=?, description=?, event_date=?, start_time=?, end_time=?,
                   color=?, is_all_day=?, repeat_type=?, repeat_end_date=?,
                   updated_at=CURRENT_TIMESTAMP
               WHERE id=?""",
            (*self._event_to_tuple(event), event.id),
        )
        self.conn.commit()

    def delete_event(self, event_id: int):
        self.conn.execute("DELETE FROM events WHERE id=?", (event_id,))
        self.conn.commit()

    def get_events_for_date(self, d: date) -> List[Event]:
        rows = self.conn.execute(
            "SELECT * FROM events WHERE event_date=? ORDER BY is_all_day DESC, start_time",
            (d.isoformat(),),
        ).fetchall()
        return [self._row_to_event(r) for r in rows]

    def get_events_for_month(self, year: int, month: int) -> List[Event]:
        start = f"{year:04d}-{month:02d}-01"
        end = f"{year + (month // 12):04d}-{(month % 12) + 1:02d}-01"
        rows = self.conn.execute(
            "SELECT * FROM events WHERE event_date>=? AND event_date<? ORDER BY event_date, start_time",
            (start, end),
        ).fetchall()
        return [self._row_to_event(r) for r in rows]

    def get_all_events(self) -> List[Event]:
        rows = self.conn.execute(
            "SELECT * FROM events ORDER BY event_date, start_time"
        ).fetchall()
        return [self._row_to_event(r) for r in rows]

    def delete_events_by_subscription(self, sub_id: int):
        """구독 ID에 해당하는 모든 이벤트 삭제 (동기화 전 정리용)"""
        self.conn.execute("DELETE FROM events WHERE subscription_id=?", (sub_id,))
        self.conn.commit()

    def update_events_color_by_subscription(self, sub_id: int, color: str):
        """구독 ID에 해당하는 모든 이벤트 색상 일괄 변경"""
        self.conn.execute(
            "UPDATE events SET color=? WHERE subscription_id=?", (color, sub_id)
        )
        self.conn.commit()

    # ══════════════════════════════════════════════════
    #  구독 CRUD
    # ══════════════════════════════════════════════════
    def add_subscription(self, sub: Subscription) -> int:
        cur = self.conn.execute(
            """INSERT INTO subscriptions (name, url, color, sync_interval_min, enabled)
               VALUES (?,?,?,?,?)""",
            (sub.name, sub.url, sub.color, sub.sync_interval_min, int(sub.enabled)),
        )
        self.conn.commit()
        return cur.lastrowid

    def update_subscription(self, sub: Subscription):
        self.conn.execute(
            """UPDATE subscriptions
               SET name=?, url=?, color=?, sync_interval_min=?, enabled=?, last_sync=?
               WHERE id=?""",
            (sub.name, sub.url, sub.color, sub.sync_interval_min,
             int(sub.enabled), sub.last_sync, sub.id),
        )
        self.conn.commit()

    def delete_subscription(self, sub_id: int):
        self.delete_events_by_subscription(sub_id)
        self.conn.execute("DELETE FROM subscriptions WHERE id=?", (sub_id,))
        self.conn.commit()

    def get_all_subscriptions(self) -> List[Subscription]:
        rows = self.conn.execute("SELECT * FROM subscriptions ORDER BY name").fetchall()
        return [self._row_to_sub(r) for r in rows]

    def get_enabled_subscriptions(self) -> List[Subscription]:
        rows = self.conn.execute(
            "SELECT * FROM subscriptions WHERE enabled=1 ORDER BY name"
        ).fetchall()
        return [self._row_to_sub(r) for r in rows]

    def mark_synced(self, sub_id: int):
        self.conn.execute(
            "UPDATE subscriptions SET last_sync=? WHERE id=?",
            (datetime.now().isoformat(timespec="seconds"), sub_id),
        )
        self.conn.commit()

    # ══════════════════════════════════════════════════
    #  헬퍼
    # ══════════════════════════════════════════════════
    @staticmethod
    def _event_to_tuple(e: Event):
        return (
            e.title, e.description, e.event_date.isoformat(),
            e.start_time.isoformat() if e.start_time else None,
            e.end_time.isoformat() if e.end_time else None,
            e.color, int(e.is_all_day), e.repeat_type,
            e.repeat_end_date.isoformat() if e.repeat_end_date else None,
        )

    @staticmethod
    def _row_to_event(row) -> Event:
        return Event(
            id=row["id"], title=row["title"], description=row["description"],
            event_date=date.fromisoformat(row["event_date"]),
            start_time=time.fromisoformat(row["start_time"]) if row["start_time"] else None,
            end_time=time.fromisoformat(row["end_time"]) if row["end_time"] else None,
            color=row["color"], is_all_day=bool(row["is_all_day"]),
            repeat_type=row["repeat_type"],
            repeat_end_date=date.fromisoformat(row["repeat_end_date"]) if row["repeat_end_date"] else None,
            subscription_id=row["subscription_id"],
        )

    @staticmethod
    def _row_to_sub(row) -> Subscription:
        return Subscription(
            id=row["id"], name=row["name"], url=row["url"],
            color=row["color"], sync_interval_min=row["sync_interval_min"],
            enabled=bool(row["enabled"]), last_sync=row["last_sync"],
        )

    def close(self):
        self.conn.close()
