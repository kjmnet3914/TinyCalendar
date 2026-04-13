"""SQLite 데이터베이스 관리"""
import sqlite3
import logging
import threading
from pathlib import Path
from datetime import date, time, datetime
from typing import List, Optional

from src.models.event import Event
from src.models.account import Account

log = logging.getLogger(__name__)

DB_PATH = Path(__file__).resolve().parent.parent.parent / "data" / "tinycalendar.db"


class Database:
    """일정 + 계정 통합 DB (스레드 안전)"""

    def __init__(self):
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._create_tables()
        self._migrate()

    def _execute(self, sql, params=()):
        with self._lock:
            return self._conn.execute(sql, params)

    def _executescript(self, sql):
        with self._lock:
            return self._conn.executescript(sql)

    def _commit(self):
        with self._lock:
            self._conn.commit()

    # ── 스키마 ──────────────────────────────────────────
    def _create_tables(self):
        with self._lock:
            self._conn.executescript("""
                CREATE TABLE IF NOT EXISTS accounts (
                    id                INTEGER PRIMARY KEY AUTOINCREMENT,
                    name              TEXT    NOT NULL,
                    account_type      TEXT    NOT NULL DEFAULT 'ical',
                    url               TEXT    DEFAULT '',
                    username          TEXT    DEFAULT '',
                    password          TEXT    DEFAULT '',
                    default_calendar  TEXT    DEFAULT '',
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
                    account_id      INTEGER,
                    remote_uid      TEXT,
                    cancelled       INTEGER DEFAULT 0,
                    created_at      TEXT    DEFAULT CURRENT_TIMESTAMP,
                    updated_at      TEXT    DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (account_id) REFERENCES accounts(id)
                );
                CREATE INDEX IF NOT EXISTS idx_events_date
                    ON events(event_date);
                CREATE INDEX IF NOT EXISTS idx_events_account
                    ON events(account_id);
                CREATE INDEX IF NOT EXISTS idx_events_account_uid
                    ON events(account_id, remote_uid);
            """)
            self._conn.commit()

    def _migrate(self):
        """기존 DB → 통합 스키마 마이그레이션"""
        with self._lock:
            tables = [r[0] for r in self._conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()]

            evt_cols = [r["name"] for r in self._conn.execute(
                "PRAGMA table_info(events)")]
            for col, typedef in [
                ("account_id", "INTEGER"),
                ("remote_uid", "TEXT"),
                ("cancelled", "INTEGER DEFAULT 0"),
            ]:
                if col not in evt_cols:
                    try:
                        self._conn.execute(
                            f"ALTER TABLE events ADD COLUMN {col} {typedef}")
                    except sqlite3.OperationalError:
                        pass

            # ── 기존 subscriptions 테이블 → accounts 마이그레이션 ──
            if "subscriptions" in tables:
                log.info("subscriptions → accounts 마이그레이션 시작")
                rows = self._conn.execute(
                    "SELECT * FROM subscriptions").fetchall()
                for r in rows:
                    existing = self._conn.execute(
                        "SELECT id FROM accounts WHERE url=? AND account_type='ical'",
                        (r["url"],),
                    ).fetchone()
                    if existing:
                        new_id = existing["id"]
                    else:
                        cur = self._conn.execute(
                            """INSERT INTO accounts
                               (name, account_type, url, color, sync_interval_min,
                                enabled, last_sync)
                               VALUES (?, 'ical', ?, ?, ?, ?, ?)""",
                            (r["name"], r["url"], r["color"],
                             r["sync_interval_min"], int(r["enabled"]),
                             r["last_sync"]),
                        )
                        new_id = cur.lastrowid
                    if "subscription_id" in evt_cols:
                        self._conn.execute(
                            "UPDATE events SET account_id=? WHERE subscription_id=?",
                            (new_id, r["id"]),
                        )
                self._conn.execute("DROP TABLE subscriptions")
                log.info("subscriptions 테이블 마이그레이션 완료")

            # ── 기존 caldav_accounts 테이블 → accounts 마이그레이션 ──
            if "caldav_accounts" in tables:
                log.info("caldav_accounts → accounts 마이그레이션 시작")
                ca_cols = [r["name"] for r in self._conn.execute(
                    "PRAGMA table_info(caldav_accounts)")]
                rows = self._conn.execute(
                    "SELECT * FROM caldav_accounts").fetchall()
                for r in rows:
                    acc_type = r["server_type"]
                    color = r["color"] if "color" in ca_cols else "#5b9bd5"
                    existing = self._conn.execute(
                        "SELECT id FROM accounts WHERE url=? AND account_type=?",
                        (r["url"], acc_type),
                    ).fetchone()
                    if existing:
                        new_id = existing["id"]
                    else:
                        cur = self._conn.execute(
                            """INSERT INTO accounts
                               (name, account_type, url, username, password,
                                default_calendar, color, enabled)
                               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                            (r["name"], acc_type, r["url"], r["username"],
                             r["password"],
                             r["default_calendar"] if "default_calendar" in ca_cols else "",
                             color, int(r["enabled"])),
                        )
                        new_id = cur.lastrowid
                    if "caldav_account_id" in evt_cols:
                        self._conn.execute(
                            "UPDATE events SET account_id=?, remote_uid=caldav_uid "
                            "WHERE caldav_account_id=?",
                            (new_id, r["id"]),
                        )
                self._conn.execute("DROP TABLE caldav_accounts")
                log.info("caldav_accounts 테이블 마이그레이션 완료")

            self._conn.commit()

    # ══════════════════════════════════════════════════
    #  일정 CRUD
    # ══════════════════════════════════════════════════
    def add_event(self, event: Event) -> int:
        cur = self._execute(
            """INSERT INTO events
               (title, description, event_date, start_time, end_time,
                color, is_all_day, repeat_type, repeat_end_date,
                account_id, remote_uid)
               VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            (*self._event_to_tuple(event), event.account_id, event.remote_uid),
        )
        self._commit()
        return cur.lastrowid

    def update_event(self, event: Event):
        self._execute(
            """UPDATE events
               SET title=?, description=?, event_date=?, start_time=?, end_time=?,
                   color=?, is_all_day=?, repeat_type=?, repeat_end_date=?,
                   updated_at=CURRENT_TIMESTAMP
               WHERE id=?""",
            (*self._event_to_tuple(event), event.id),
        )
        self._commit()

    def delete_event(self, event_id: int):
        self._execute("DELETE FROM events WHERE id=?", (event_id,))
        self._commit()

    def get_event_by_id(self, event_id: int) -> Optional[Event]:
        row = self._execute(
            "SELECT * FROM events WHERE id=?", (event_id,)
        ).fetchone()
        return self._row_to_event(row) if row else None

    def get_events_for_date(self, d: date) -> List[Event]:
        rows = self._execute(
            "SELECT * FROM events WHERE event_date=? "
            "ORDER BY is_all_day DESC, start_time",
            (d.isoformat(),),
        ).fetchall()
        return [self._row_to_event(r) for r in rows]

    def get_events_for_month(self, year: int, month: int) -> List[Event]:
        start = f"{year:04d}-{month:02d}-01"
        if month == 12:
            end = f"{year + 1:04d}-01-01"
        else:
            end = f"{year:04d}-{month + 1:02d}-01"
        rows = self._execute(
            "SELECT * FROM events WHERE event_date>=? AND event_date<? "
            "ORDER BY event_date, start_time",
            (start, end),
        ).fetchall()
        return [self._row_to_event(r) for r in rows]

    def get_all_events(self) -> List[Event]:
        rows = self._execute(
            "SELECT * FROM events ORDER BY event_date, start_time"
        ).fetchall()
        return [self._row_to_event(r) for r in rows]

    def delete_events_by_account(self, account_id: int):
        self._execute(
            "DELETE FROM events WHERE account_id=?", (account_id,))
        # commit은 호출자(delete_account)에서 트랜잭션으로 처리

    def update_events_color_by_account(self, account_id: int, color: str):
        self._execute(
            "UPDATE events SET color=? WHERE account_id=?",
            (color, account_id),
        )
        self._commit()

    def get_events_by_account(self, account_id: int) -> List[Event]:
        rows = self._execute(
            "SELECT * FROM events WHERE account_id=?", (account_id,)
        ).fetchall()
        return [self._row_to_event(r) for r in rows]

    def toggle_cancelled(self, event_id: int):
        self._execute(
            "UPDATE events SET cancelled = 1 - cancelled WHERE id=?",
            (event_id,),
        )
        self._commit()

    def upsert_event(self, event: Event) -> int:
        """remote_uid 기준 upsert — 있으면 UPDATE, 없으면 INSERT."""
        if event.remote_uid and event.account_id:
            row = self._execute(
                "SELECT id FROM events WHERE remote_uid=? AND account_id=?",
                (event.remote_uid, event.account_id),
            ).fetchone()
            if row:
                self._execute(
                    """UPDATE events
                       SET title=?, description=?, event_date=?, start_time=?,
                           end_time=?, color=?, is_all_day=?, repeat_type=?,
                           repeat_end_date=?, updated_at=CURRENT_TIMESTAMP
                       WHERE id=?""",
                    (*self._event_to_tuple(event), row["id"]),
                )
                self._commit()
                return row["id"]
        return self.add_event(event)

    # ══════════════════════════════════════════════════
    #  계정 CRUD (통합)
    # ══════════════════════════════════════════════════
    def add_account(self, acc: Account) -> int:
        cur = self._execute(
            """INSERT INTO accounts
               (name, account_type, url, username, password,
                default_calendar, color, sync_interval_min, enabled)
               VALUES (?,?,?,?,?,?,?,?,?)""",
            (acc.name, acc.account_type, acc.url, acc.username,
             acc.password, acc.default_calendar, acc.color,
             acc.sync_interval_min, int(acc.enabled)),
        )
        self._commit()
        return cur.lastrowid

    def update_account(self, acc: Account):
        self._execute(
            """UPDATE accounts
               SET name=?, url=?, username=?, password=?, default_calendar=?,
                   color=?, sync_interval_min=?, enabled=?, last_sync=?
               WHERE id=?""",
            (acc.name, acc.url, acc.username, acc.password,
             acc.default_calendar, acc.color, acc.sync_interval_min,
             int(acc.enabled), acc.last_sync, acc.id),
        )
        self._commit()

    def delete_account(self, acc_id: int):
        """계정 + 소속 이벤트 트랜잭션 삭제."""
        with self._lock:
            try:
                self._conn.execute("BEGIN")
                self._conn.execute(
                    "DELETE FROM events WHERE account_id=?", (acc_id,))
                self._conn.execute(
                    "DELETE FROM accounts WHERE id=?", (acc_id,))
                self._conn.commit()
            except Exception:
                self._conn.rollback()
                raise

    def get_all_accounts(self) -> List[Account]:
        rows = self._execute(
            "SELECT * FROM accounts ORDER BY name").fetchall()
        return [self._row_to_account(r) for r in rows]

    def get_account_by_id(self, acc_id: int) -> Optional[Account]:
        row = self._execute(
            "SELECT * FROM accounts WHERE id=?", (acc_id,)
        ).fetchone()
        return self._row_to_account(row) if row else None

    def get_enabled_accounts(self) -> List[Account]:
        rows = self._execute(
            "SELECT * FROM accounts WHERE enabled=1 ORDER BY name"
        ).fetchall()
        return [self._row_to_account(r) for r in rows]

    def mark_synced(self, acc_id: int):
        self._execute(
            "UPDATE accounts SET last_sync=? WHERE id=?",
            (datetime.now().isoformat(timespec="seconds"), acc_id),
        )
        self._commit()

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
        keys = row.keys()
        account_id = row["account_id"] if "account_id" in keys else None
        remote_uid = row["remote_uid"] if "remote_uid" in keys else None
        if account_id is None and "subscription_id" in keys:
            account_id = row["subscription_id"]
        if account_id is None and "caldav_account_id" in keys:
            account_id = row["caldav_account_id"]
        if remote_uid is None and "caldav_uid" in keys:
            remote_uid = row["caldav_uid"]
        cancelled = row["cancelled"] == 1 if "cancelled" in keys else False
        return Event(
            id=row["id"], title=row["title"], description=row["description"],
            event_date=date.fromisoformat(row["event_date"]),
            start_time=time.fromisoformat(row["start_time"]) if row["start_time"] else None,
            end_time=time.fromisoformat(row["end_time"]) if row["end_time"] else None,
            color=row["color"], is_all_day=row["is_all_day"] == 1,
            repeat_type=row["repeat_type"],
            repeat_end_date=date.fromisoformat(row["repeat_end_date"]) if row["repeat_end_date"] else None,
            account_id=account_id,
            remote_uid=remote_uid,
            cancelled=cancelled,
        )

    @staticmethod
    def _row_to_account(row) -> Account:
        return Account(
            id=row["id"], name=row["name"],
            account_type=row["account_type"], url=row["url"],
            username=row["username"], password=row["password"],
            default_calendar=row["default_calendar"],
            color=row["color"], sync_interval_min=row["sync_interval_min"],
            enabled=row["enabled"] == 1, last_sync=row["last_sync"],
        )

    def close(self):
        with self._lock:
            self._conn.close()
