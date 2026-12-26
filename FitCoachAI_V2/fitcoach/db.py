"""Database layer for FitCoach AI.

Uses PostgreSQL when DATABASE_URL is configured (production) and SQLite otherwise
(local development). SQL and row access are kept compatible across both drivers.
"""
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone, timedelta

from fitcoach.config import (
    DATABASE_PATH,
    DATABASE_URL,
    SUBSCRIPTION_DAYS,
    SUBSCRIPTION_PLAN_LIMIT,
    FREE_MODE,
    COACH_IDS,
    ADMIN_IDS,
)


def now():
    return datetime.now(timezone.utc).isoformat()


def _is_postgres():
    return bool(DATABASE_URL)


class _Connection:
    """Small DB-API compatibility wrapper for the shared qmark SQL in this module."""

    def __init__(self, connection, postgres=False):
        self._connection = connection
        self._postgres = postgres

    def execute(self, sql, params=()):
        if self._postgres:
            sql = sql.replace("?", "%s")
        return self._connection.execute(sql, params)


@contextmanager
def db():
    """Yield a connection; commit on success and always close the underlying handle."""
    if _is_postgres():
        try:
            import psycopg
            from psycopg.rows import dict_row
        except ImportError as exc:
            raise RuntimeError(
                "DATABASE_URL is set but psycopg is not installed. "
                "Install requirements.txt before starting FitCoach AI."
            ) from exc

        with psycopg.connect(DATABASE_URL, row_factory=dict_row) as connection:
            yield _Connection(connection, postgres=True)
        return

    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DATABASE_PATH, timeout=30)
    connection.row_factory = sqlite3.Row
    try:
        connection.execute("PRAGMA busy_timeout = 30000")
        connection.execute("PRAGMA foreign_keys = ON")
        yield _Connection(connection)
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def init():
    """Create the complete schema in the selected backend and backfill accounts."""
    schema = """
    CREATE TABLE IF NOT EXISTS athletes(
      telegram_id INTEGER PRIMARY KEY, name TEXT, age INTEGER, sex TEXT,
      height REAL, weight REAL, goal TEXT, experience TEXT, equipment TEXT,
      days INTEGER, training_weekdays TEXT, recovery TEXT, limitations TEXT, medication TEXT, notes TEXT,
      created_at TEXT, updated_at TEXT
    );

    CREATE TABLE IF NOT EXISTS athlete_safety_status(
      athlete_id INTEGER PRIMARY KEY,
      pain_status TEXT NOT NULL DEFAULT 'unknown',
      pain_details TEXT NOT NULL DEFAULT '',
      updated_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS accounts(
      telegram_id INTEGER PRIMARY KEY,
      username TEXT,
      first_name TEXT,
      last_name TEXT,
      role TEXT NOT NULL DEFAULT 'athlete' CHECK(role IN ('athlete','coach','admin')),
      created_at TEXT NOT NULL,
      updated_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS wallet_transactions(
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      telegram_id INTEGER NOT NULL,
      amount INTEGER NOT NULL CHECK(amount != 0),
      currency TEXT NOT NULL DEFAULT 'IRT',
      transaction_type TEXT NOT NULL,
      description TEXT NOT NULL DEFAULT '',
      reference TEXT UNIQUE,
      created_by INTEGER,
      created_at TEXT NOT NULL,
      FOREIGN KEY(telegram_id) REFERENCES accounts(telegram_id)
    );

    CREATE TABLE IF NOT EXISTS coach_knowledge(
      id INTEGER PRIMARY KEY AUTOINCREMENT, coach_id INTEGER, source_file TEXT,
      sheet_name TEXT, row_num INTEGER, category TEXT, content TEXT, tags TEXT,
      created_at TEXT
    );

    CREATE TABLE IF NOT EXISTS programs(
      id INTEGER PRIMARY KEY AUTOINCREMENT, athlete_id INTEGER, coach_id INTEGER,
      kind TEXT, request TEXT, content TEXT, status TEXT, created_at TEXT,
      reviewed_at TEXT, review_note TEXT
    );

    -- Keep validated machine-readable prescriptions alongside the display text.
    -- Legacy programs remain valid and simply have no structure row.
    CREATE TABLE IF NOT EXISTS program_structures(
      program_id INTEGER PRIMARY KEY,
      payload TEXT NOT NULL,
      created_at TEXT NOT NULL,
      FOREIGN KEY(program_id) REFERENCES programs(id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS coach_athletes(
      athlete_id INTEGER PRIMARY KEY,
      coach_id INTEGER NOT NULL,
      created_at TEXT NOT NULL,
      updated_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS progress(
      id INTEGER PRIMARY KEY AUTOINCREMENT, athlete_id INTEGER, entry TEXT, created_at TEXT
    );

    CREATE TABLE IF NOT EXISTS access(
      athlete_id INTEGER PRIMARY KEY, plan_type TEXT, expires_at TEXT,
      plans_limit INTEGER, plans_used INTEGER DEFAULT 0, updated_at TEXT
    );

    CREATE TABLE IF NOT EXISTS payments(
      id INTEGER PRIMARY KEY AUTOINCREMENT, athlete_id INTEGER, plan_type TEXT,
      amount INTEGER, status TEXT, reference TEXT, created_at TEXT
    );

    CREATE TABLE IF NOT EXISTS conversations(
      id INTEGER PRIMARY KEY AUTOINCREMENT, athlete_id INTEGER, role TEXT,
      content TEXT, created_at TEXT
    );

    CREATE TABLE IF NOT EXISTS conversation_sessions(
      athlete_id INTEGER PRIMARY KEY,
      is_active INTEGER NOT NULL DEFAULT 0,
      updated_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS workout_logs(
      id INTEGER PRIMARY KEY AUTOINCREMENT, athlete_id INTEGER NOT NULL,
      exercise TEXT NOT NULL, sets INTEGER, reps TEXT, weight REAL,
      rir REAL, notes TEXT, created_at TEXT NOT NULL
    );

    -- One-to-one link from a performed exercise to the exact approved prescription.
    CREATE TABLE IF NOT EXISTS workout_log_prescriptions(
      workout_log_id INTEGER PRIMARY KEY,
      program_id INTEGER NOT NULL,
      exercise_index INTEGER NOT NULL,
      exercise_name TEXT NOT NULL,
      prescription_snapshot TEXT NOT NULL,
      created_at TEXT NOT NULL,
      FOREIGN KEY(workout_log_id) REFERENCES workout_logs(id) ON DELETE CASCADE,
      FOREIGN KEY(program_id) REFERENCES programs(id) ON DELETE RESTRICT
    );

    -- Actual performance is stored per set while legacy workout_logs remain readable.
    CREATE TABLE IF NOT EXISTS workout_log_sets(
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      workout_log_id INTEGER NOT NULL,
      set_number INTEGER NOT NULL,
      reps INTEGER NOT NULL,
      weight REAL NOT NULL,
      rir REAL,
      pain_report TEXT NOT NULL DEFAULT '',
      created_at TEXT NOT NULL,
      UNIQUE(workout_log_id, set_number),
      FOREIGN KEY(workout_log_id) REFERENCES workout_logs(id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS nutrition_logs(
      id INTEGER PRIMARY KEY AUTOINCREMENT, athlete_id INTEGER NOT NULL,
      meal TEXT NOT NULL, calories REAL DEFAULT 0, protein REAL DEFAULT 0,
      carbs REAL DEFAULT 0, fat REAL DEFAULT 0, notes TEXT, created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS body_measurements(
      id INTEGER PRIMARY KEY AUTOINCREMENT, athlete_id INTEGER NOT NULL,
      weight REAL, waist REAL, chest REAL, arm REAL, thigh REAL,
      body_fat REAL, notes TEXT, created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS athlete_body_photos(
      id INTEGER PRIMARY KEY AUTOINCREMENT, athlete_id INTEGER NOT NULL,
      telegram_file_id TEXT NOT NULL, view_type TEXT NOT NULL,
      analysis TEXT NOT NULL, consented_at TEXT NOT NULL, created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS body_measurement_details(
      id INTEGER PRIMARY KEY AUTOINCREMENT, athlete_id INTEGER NOT NULL,
      hip REAL, shoulder REAL, forearm REAL, calf REAL, neck REAL,
      created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS daily_checkins(
      id INTEGER PRIMARY KEY AUTOINCREMENT, athlete_id INTEGER NOT NULL,
      sleep_hours REAL, energy INTEGER, soreness INTEGER, adherence INTEGER,
      notes TEXT, created_at TEXT NOT NULL
    );


    -- Curated exercise library. Existing athlete/program data remains untouched.
    CREATE TABLE IF NOT EXISTS exercises(
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      slug TEXT NOT NULL UNIQUE,
      name_fa TEXT NOT NULL,
      name_en TEXT NOT NULL,
      description_fa TEXT NOT NULL DEFAULT '',
      description_en TEXT NOT NULL DEFAULT '',
      difficulty TEXT NOT NULL DEFAULT 'all' CHECK(difficulty IN ('beginner','intermediate','advanced','all')),
      exercise_type TEXT NOT NULL DEFAULT 'strength',
      movement_pattern TEXT NOT NULL,
      status TEXT NOT NULL DEFAULT 'draft' CHECK(status IN ('draft','approved','archived')),
      created_at TEXT NOT NULL,
      updated_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS muscles(
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      slug TEXT NOT NULL UNIQUE,
      name_fa TEXT NOT NULL,
      name_en TEXT NOT NULL,
      muscle_group TEXT NOT NULL DEFAULT 'other'
    );

    CREATE TABLE IF NOT EXISTS equipment(
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      slug TEXT NOT NULL UNIQUE,
      name_fa TEXT NOT NULL,
      name_en TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS exercise_muscles(
      exercise_id INTEGER NOT NULL,
      muscle_id INTEGER NOT NULL,
      role TEXT NOT NULL DEFAULT 'primary' CHECK(role IN ('primary','secondary','stabilizer')),
      PRIMARY KEY(exercise_id, muscle_id),
      FOREIGN KEY(exercise_id) REFERENCES exercises(id) ON DELETE CASCADE,
      FOREIGN KEY(muscle_id) REFERENCES muscles(id) ON DELETE RESTRICT
    );

    CREATE TABLE IF NOT EXISTS exercise_equipment(
      exercise_id INTEGER NOT NULL,
      equipment_id INTEGER NOT NULL,
      requirement TEXT NOT NULL DEFAULT 'required' CHECK(requirement IN ('required','optional')),
      PRIMARY KEY(exercise_id, equipment_id),
      FOREIGN KEY(exercise_id) REFERENCES exercises(id) ON DELETE CASCADE,
      FOREIGN KEY(equipment_id) REFERENCES equipment(id) ON DELETE RESTRICT
    );

    CREATE TABLE IF NOT EXISTS exercise_media(
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      exercise_id INTEGER NOT NULL,
      media_type TEXT NOT NULL CHECK(media_type IN ('image','video')),
      url TEXT NOT NULL,
      thumbnail_url TEXT NOT NULL DEFAULT '',
      storage_provider TEXT NOT NULL DEFAULT 'external',
      view_angle TEXT NOT NULL DEFAULT '',
      source_name TEXT NOT NULL DEFAULT '',
      source_url TEXT NOT NULL DEFAULT '',
      license TEXT NOT NULL DEFAULT '',
      attribution TEXT NOT NULL DEFAULT '',
      review_status TEXT NOT NULL DEFAULT 'pending' CHECK(review_status IN ('pending','approved','rejected')),
      sort_order INTEGER NOT NULL DEFAULT 0,
      created_at TEXT NOT NULL,
      FOREIGN KEY(exercise_id) REFERENCES exercises(id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS exercise_alternatives(
      exercise_id INTEGER NOT NULL,
      alternative_exercise_id INTEGER NOT NULL,
      relation TEXT NOT NULL DEFAULT 'substitute',
      PRIMARY KEY(exercise_id, alternative_exercise_id),
      CHECK(exercise_id != alternative_exercise_id),
      FOREIGN KEY(exercise_id) REFERENCES exercises(id) ON DELETE CASCADE,
      FOREIGN KEY(alternative_exercise_id) REFERENCES exercises(id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS exercise_instructions(
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      exercise_id INTEGER NOT NULL,
      language TEXT NOT NULL CHECK(language IN ('fa','en')),
      step_number INTEGER NOT NULL,
      instruction TEXT NOT NULL,
      UNIQUE(exercise_id, language, step_number),
      FOREIGN KEY(exercise_id) REFERENCES exercises(id) ON DELETE CASCADE
    );

    -- Append-only audit trail for explicit exercise catalog review decisions.
    CREATE TABLE IF NOT EXISTS exercise_review_events(
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      exercise_id INTEGER NOT NULL,
      reviewer_id BIGINT NOT NULL,
      decision TEXT NOT NULL CHECK(decision IN ('approved','archived')),
      note TEXT NOT NULL DEFAULT '',
      created_at TEXT NOT NULL,
      FOREIGN KEY(exercise_id) REFERENCES exercises(id) ON DELETE RESTRICT
    );
    CREATE INDEX IF NOT EXISTS idx_exercise_review_events_exercise
      ON exercise_review_events(exercise_id, id);


    CREATE INDEX IF NOT EXISTS idx_exercises_status_pattern
      ON exercises(status, movement_pattern);
    CREATE INDEX IF NOT EXISTS idx_exercise_media_exercise_review
      ON exercise_media(exercise_id, review_status, sort_order);
    CREATE INDEX IF NOT EXISTS idx_exercise_muscles_muscle
      ON exercise_muscles(muscle_id, exercise_id);
    CREATE INDEX IF NOT EXISTS idx_exercise_equipment_equipment
      ON exercise_equipment(equipment_id, exercise_id);

    CREATE INDEX IF NOT EXISTS idx_wallet_user_date
      ON wallet_transactions(telegram_id, created_at, id);
    CREATE INDEX IF NOT EXISTS idx_workout_athlete_date
      ON workout_logs(athlete_id,created_at);
    CREATE INDEX IF NOT EXISTS idx_workout_log_sets_log
      ON workout_log_sets(workout_log_id,set_number);
    CREATE INDEX IF NOT EXISTS idx_workout_log_prescriptions_program
      ON workout_log_prescriptions(program_id,exercise_index);
    CREATE INDEX IF NOT EXISTS idx_nutrition_athlete_date
      ON nutrition_logs(athlete_id,created_at);
    CREATE INDEX IF NOT EXISTS idx_measure_athlete_date
      ON body_measurements(athlete_id,created_at);
    CREATE INDEX IF NOT EXISTS idx_checkin_athlete_date
      ON daily_checkins(athlete_id,created_at);
    CREATE INDEX IF NOT EXISTS idx_body_photos_athlete_date
      ON athlete_body_photos(athlete_id,created_at);
    CREATE INDEX IF NOT EXISTS idx_measure_details_athlete_date
      ON body_measurement_details(athlete_id,created_at);
    CREATE INDEX IF NOT EXISTS idx_conversations_athlete_id
      ON conversations(athlete_id,id);
    CREATE INDEX IF NOT EXISTS idx_coach_athletes_coach
      ON coach_athletes(coach_id,athlete_id);
    """

    if _is_postgres():
        schema = schema.replace(
            "INTEGER PRIMARY KEY AUTOINCREMENT", "BIGSERIAL PRIMARY KEY"
        )
        for column in ("telegram_id", "athlete_id", "coach_id", "created_by", "exercise_id", "muscle_id", "equipment_id", "alternative_exercise_id", "program_id", "workout_log_id"):
            schema = schema.replace(f"{column} INTEGER", f"{column} BIGINT")
        schema = schema.replace("INTEGER PRIMARY KEY", "BIGINT PRIMARY KEY")

    with db() as connection:
        for statement in schema.split(";"):
            if statement.strip():
                connection.execute(statement)
        athlete_columns = (
            {row["name"] for row in connection.execute("PRAGMA table_info(athletes)").fetchall()}
            if not _is_postgres()
            else {
                row["column_name"] for row in connection.execute(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_name='athletes'"
                ).fetchall()
            }
        )
        if "training_weekdays" not in athlete_columns:
            connection.execute("ALTER TABLE athletes ADD COLUMN training_weekdays TEXT")
        connection.execute(
            """
            INSERT INTO accounts
              (telegram_id, role, created_at, updated_at)
            SELECT telegram_id, 'athlete', COALESCE(created_at, ?), COALESCE(updated_at, ?)
            FROM athletes WHERE 1=1
            ON CONFLICT DO NOTHING
            """,
            (now(), now()),
        )
        connection.execute(
            """
            INSERT INTO access
              (athlete_id,plan_type,expires_at,plans_limit,plans_used,updated_at)
            VALUES(?,?,?,?,?,?)
            ON CONFLICT DO NOTHING
            """,
            (0, "none", "1970-01-01T00:00:00+00:00", 0, 0, now()),
        )


# ---------------------------------------------------------------------------
# Telegram account identity and append-only wallet ledger
# ---------------------------------------------------------------------------

def register_account(telegram_user, role="athlete"):
    """Upsert Telegram identity while preserving the immutable Telegram user ID."""
    if role not in {"athlete", "coach", "admin"}:
        raise ValueError("invalid account role")
    uid = int(telegram_user.id)
    timestamp = now()
    with db() as c:
        c.execute(
            """
            INSERT INTO accounts
              (telegram_id, username, first_name, last_name, role, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(telegram_id) DO UPDATE SET
              username=excluded.username,
              first_name=excluded.first_name,
              last_name=excluded.last_name,
              role=excluded.role,
              updated_at=excluded.updated_at
            """,
            (uid, telegram_user.username, telegram_user.first_name,
             telegram_user.last_name, role, timestamp, timestamp),
        )
        row = c.execute("SELECT * FROM accounts WHERE telegram_id=?", (uid,)).fetchone()
        return dict(row)


def account_info(uid):
    with db() as c:
        row = c.execute(
            "SELECT * FROM accounts WHERE telegram_id=?", (int(uid),)
        ).fetchone()
        return dict(row) if row else None


def wallet_balance(uid):
    """Wallet balance is derived from the immutable ledger; no mutable balance field."""
    with db() as c:
        row = c.execute(
            "SELECT COALESCE(SUM(amount), 0) AS balance "
            "FROM wallet_transactions WHERE telegram_id=?",
            (int(uid),),
        ).fetchone()
        return int(row["balance"])


def add_wallet_transaction(uid, amount, transaction_type, description="",
                           reference=None, created_by=None):
    """Append a wallet entry. A unique reference makes retries idempotent."""
    amount = int(amount)
    if amount == 0:
        raise ValueError("wallet transaction amount cannot be zero")
    if transaction_type not in {"topup", "purchase", "refund", "adjustment"}:
        raise ValueError("invalid wallet transaction type")
    with db() as c:
        cursor = c.execute(
            """
            INSERT INTO wallet_transactions
              (telegram_id, amount, currency, transaction_type, description,
               reference, created_by, created_at)
            VALUES (?, ?, 'TOMAN', ?, ?, ?, ?, ?)
            ON CONFLICT(reference) DO NOTHING
            RETURNING id
            """,
            (int(uid), amount, transaction_type, str(description)[:300],
             reference, created_by, now()),
        )
        row = cursor.fetchone()
        if row:
            return row["id"]
        existing = c.execute(
            "SELECT id FROM wallet_transactions WHERE reference=?", (reference,)
        ).fetchone()
        if existing:
            return existing["id"]
        raise RuntimeError("Wallet transaction was not inserted")


def wallet_history(uid, limit=10):
    limit = max(1, min(int(limit), 50))
    with db() as c:
        return [
            dict(row) for row in c.execute(
                """
                SELECT id, amount, currency, transaction_type, description, reference, created_at
                FROM wallet_transactions WHERE telegram_id=?
                ORDER BY id DESC LIMIT ?
                """,
                (int(uid), limit),
            ).fetchall()
        ]


# ---------------------------------------------------------------------------
# Athlete profile
# ---------------------------------------------------------------------------

def save_profile(uid, d):
    fields = [
        "name", "age", "sex", "height", "weight", "goal", "experience",
        "equipment", "days", "training_weekdays", "recovery", "limitations", "medication", "notes",
    ]
    with db() as c:
        old = c.execute(
            "SELECT telegram_id FROM athletes WHERE telegram_id=?", (uid,)
        ).fetchone()
        vals = [
            json.dumps(d.get(k), ensure_ascii=False) if k == "training_weekdays" and isinstance(d.get(k), (list, tuple))
            else d.get(k)
            for k in fields
        ]
        if old:
            c.execute(
                "UPDATE athletes SET "
                + ",".join(k + "=?" for k in fields)
                + ",updated_at=? WHERE telegram_id=?",
                vals + [now(), uid],
            )
        else:
            c.execute(
                "INSERT INTO athletes(telegram_id,"
                + ",".join(fields)
                + ",created_at,updated_at) VALUES("
                + ",".join("?" for _ in range(len(fields) + 1 + 2))
                + ")",
                [uid] + vals + [now(), now()],
            )


def profile(uid):
    with db() as c:
        row = c.execute(
            "SELECT * FROM athletes WHERE telegram_id=?", (uid,)
        ).fetchone()
        if not row:
            return None
        result = dict(row)
        try:
            result["training_weekdays"] = json.loads(result.get("training_weekdays") or "null")
        except (TypeError, ValueError):
            result["training_weekdays"] = None
        return result


def get_pain_status(uid):
    """Return the separately stored current-pain declaration; old profiles default to unknown."""
    with db() as c:
        row = c.execute(
            "SELECT pain_status, pain_details FROM athlete_safety_status WHERE athlete_id=?",
            (int(uid),),
        ).fetchone()
    if not row:
        return {"status": "unknown", "details": ""}
    return {"status": row["pain_status"] or "unknown", "details": row["pain_details"] or ""}


def save_pain_status(uid, status, details=""):
    """Persist current pain status without deleting historical limitations or workout logs."""
    status = str(status or "unknown").strip().lower()
    if status not in {"unknown", "current", "resolved"}:
        raise ValueError("Invalid pain status")
    details = str(details or "").strip()[:900]
    with db() as c:
        c.execute(
            """
            INSERT INTO athlete_safety_status
              (athlete_id, pain_status, pain_details, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(athlete_id) DO UPDATE SET
              pain_status=excluded.pain_status,
              pain_details=excluded.pain_details,
              updated_at=excluded.updated_at
            """,
            (int(uid), status, details, now()),
        )


# ---------------------------------------------------------------------------
# Persistent coach chat
# ---------------------------------------------------------------------------

def start_conversation(uid):
    """Mark the athlete's coach chat as active without deleting previous history."""
    with db() as c:
        c.execute(
            """
            INSERT INTO conversation_sessions(athlete_id, is_active, updated_at)
            VALUES(?, 1, ?)
            ON CONFLICT(athlete_id) DO UPDATE SET
                is_active=1, updated_at=excluded.updated_at
            """,
            (uid, now()),
        )


def end_conversation(uid):
    """Close the current coach chat. Existing history remains available."""
    with db() as c:
        c.execute(
            """
            INSERT INTO conversation_sessions(athlete_id, is_active, updated_at)
            VALUES(?, 0, ?)
            ON CONFLICT(athlete_id) DO UPDATE SET
                is_active=0, updated_at=excluded.updated_at
            """,
            (uid, now()),
        )


def is_conversation_active(uid):
    with db() as c:
        row = c.execute(
            "SELECT is_active FROM conversation_sessions WHERE athlete_id=?",
            (uid,),
        ).fetchone()
        return bool(row["is_active"]) if row else False


def add_conversation_message(uid, role, content):
    """Save one user/assistant message. Only the two supported roles are accepted."""
    if role not in ("user", "assistant"):
        raise ValueError("role must be 'user' or 'assistant'")
    content = str(content or "").strip()
    if not content:
        return
    with db() as c:
        c.execute(
            "INSERT INTO conversations(athlete_id,role,content,created_at) "
            "VALUES(?,?,?,?)",
            (uid, role, content, now()),
        )


def get_conversation_history(uid, limit=12):
    """Return latest messages in chronological order."""
    limit = max(1, min(int(limit), 50))
    with db() as c:
        rows = c.execute(
            """
            SELECT role, content FROM conversations
            WHERE athlete_id=?
            ORDER BY id DESC LIMIT ?
            """,
            (uid, limit),
        ).fetchall()
    rows = list(reversed(rows))
    return [
        {"role": row["role"], "content": row["content"]}
        for row in rows
        if row["role"] in ("user", "assistant") and row["content"]
    ]


def clear_conversation_history(uid):
    """Delete chat messages for this athlete; does not change profile or other records."""
    with db() as c:
        c.execute("DELETE FROM conversations WHERE athlete_id=?", (uid,))


# ---------------------------------------------------------------------------
# Explicit athlete-to-coach ownership
# ---------------------------------------------------------------------------

def assign_athlete(athlete_id, coach_id):
    """Assign one athlete to an existing coach/admin; one owner per athlete."""
    athlete_id, coach_id = int(athlete_id), int(coach_id)
    with db() as c:
        athlete = c.execute(
            "SELECT role FROM accounts WHERE telegram_id=?", (athlete_id,)
        ).fetchone()
        coach = c.execute(
            "SELECT role FROM accounts WHERE telegram_id=?", (coach_id,)
        ).fetchone()
        if not athlete or athlete["role"] != "athlete":
            raise ValueError("athlete account not found")
        if not coach or coach["role"] not in {"coach", "admin"}:
            raise ValueError("coach account not found")
        timestamp = now()
        c.execute(
            "INSERT INTO coach_athletes(athlete_id,coach_id,created_at,updated_at) "
            "VALUES(?,?,?,?) ON CONFLICT(athlete_id) DO UPDATE SET "
            "coach_id=excluded.coach_id,updated_at=excluded.updated_at",
            (athlete_id, coach_id, timestamp, timestamp),
        )
    return True


def athlete_coach(athlete_id):
    with db() as c:
        row = c.execute(
            "SELECT coach_id FROM coach_athletes WHERE athlete_id=?",
            (int(athlete_id),),
        ).fetchone()
        return int(row["coach_id"]) if row else None


def list_coach_athletes(coach_id, limit=30):
    limit = max(1, min(int(limit), 100))
    with db() as c:
        return [
            dict(row) for row in c.execute(
                "SELECT a.telegram_id,a.username,a.first_name,a.last_name,"
                "p.name,p.goal,p.updated_at "
                "FROM coach_athletes ca "
                "JOIN accounts a ON a.telegram_id=ca.athlete_id "
                "LEFT JOIN athletes p ON p.telegram_id=a.telegram_id "
                "WHERE ca.coach_id=? AND a.role='athlete' "
                "ORDER BY a.updated_at DESC LIMIT ?",
                (int(coach_id), limit),
            ).fetchall()
        ]


# ---------------------------------------------------------------------------
# Coach knowledge and programs
# ---------------------------------------------------------------------------

def add_knowledge(coach_id, filename, sheet, row, category, content, tags=""):
    with db() as c:
        c.execute(
            "INSERT INTO coach_knowledge"
            "(coach_id,source_file,sheet_name,row_num,category,content,tags,created_at) "
            "VALUES(?,?,?,?,?,?,?,?)",
            (coach_id, filename, sheet, row, category, content, tags, now()),
        )


def search_knowledge(coach_id, query, limit=7):
    words = [w.lower() for w in query.split() if len(w) > 2]
    with db() as c:
        rows = c.execute(
            "SELECT * FROM coach_knowledge WHERE coach_id=? "
            "ORDER BY id DESC LIMIT 500",
            (coach_id,),
        ).fetchall()
    scored = []
    for row in rows:
        text = (
            (row["content"] or "")
            + " "
            + (row["tags"] or "")
            + " "
            + (row["category"] or "")
        ).lower()
        score = sum(1 for word in words if word in text)
        if score:
            scored.append((score, row["content"]))
    scored.sort(key=lambda item: item[0], reverse=True)
    return [item[1] for item in scored[:limit]]


def create_program_with_quota(uid, coach_id, kind, request, content, status, structured_content=None):
    """Atomically charge one plan and persist its completed program."""
    with db() as c:
        # Internal coach/admin accounts can create personal plans without an athlete subscription.
        # Regular athletes remain subject to the normal subscription and quota checks.
        is_staff = int(uid) in COACH_IDS or int(uid) in ADMIN_IDS
        if not FREE_MODE and not is_staff:
            timestamp = datetime.now(timezone.utc)
            access = c.execute(
                "SELECT expires_at FROM access WHERE athlete_id=?", (int(uid),)
            ).fetchone()
            if not access:
                return None, False, "برای ساخت برنامه، ابتدا دسترسی خریداری یا توسط مربی فعال شود."
            try:
                expiry = datetime.fromisoformat(access["expires_at"])
                if expiry.tzinfo is None:
                    expiry = expiry.replace(tzinfo=timezone.utc)
            except (TypeError, ValueError):
                return None, False, "دسترسی فعال نیست."
            if expiry < timestamp:
                return None, False, "اشتراک پایان یافته است."
            cursor = c.execute(
                "UPDATE access SET plans_used=plans_used+1,updated_at=? "
                "WHERE athlete_id=? AND expires_at=? AND plans_used < plans_limit",
                (timestamp.isoformat(), int(uid), access["expires_at"]),
            )
            if cursor.rowcount != 1:
                return None, False, "سقف برنامه‌های این دوره تمام شده است یا دسترسی تغییر کرده؛ دوباره تلاش کن."
        row = c.execute(
            "INSERT INTO programs"
            "(athlete_id,coach_id,kind,request,content,status,created_at) "
            "VALUES(?,?,?,?,?,?,?) RETURNING id",
            (uid, coach_id, kind, request, content, status, now()),
        ).fetchone()
        program_id = row["id"]
        if structured_content is not None:
            if kind != "workout":
                raise ValueError("structured prescriptions are only supported for workout programs")
            payload = _serialize_program_structure(structured_content)
            c.execute(
                "INSERT INTO program_structures(program_id,payload,created_at) VALUES(?,?,?)",
                (program_id, payload, now()),
            )
        return program_id, True, "ok"


def _serialize_program_structure(value):
    """Validate and compact a machine-readable workout plan before persistence."""
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except (TypeError, ValueError) as exc:
            raise ValueError("structured workout prescription must be valid JSON") from exc
    if not isinstance(value, dict) or not isinstance(value.get("weekly_schedule"), list):
        raise ValueError("structured workout prescription must contain a weekly schedule")
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def get_program_structure(program_id):
    """Return a parsed prescription; legacy or invalid records safely return None."""
    with db() as c:
        row = c.execute(
            "SELECT payload FROM program_structures WHERE program_id=?",
            (int(program_id),),
        ).fetchone()
    if not row:
        return None
    try:
        payload = json.loads(row["payload"])
    except (TypeError, ValueError):
        return None
    return payload if isinstance(payload, dict) else None


def update_program_content(pid, athlete_id, content, pain_report="", structured_content=None):
    """Replace an athlete's own program after a validated pain-based revision."""
    with db() as c:
        cursor = c.execute(
            "UPDATE programs SET content=?, request=COALESCE(request,'') || ? "
            "WHERE id=? AND athlete_id=? AND kind='workout' AND status='approved'",
            (str(content), "\nگزارش درد و بازبینی پس از تولید: " + str(pain_report)[:900],
             int(pid), int(athlete_id)),
        )
        if cursor.rowcount != 1:
            return False
        # A pain-based revision must replace the machine-readable prescription
        # together with the display text. Never leave a stale plan executable.
        if structured_content is None:
            c.execute("DELETE FROM program_structures WHERE program_id=?", (int(pid),))
        else:
            payload = _serialize_program_structure(structured_content)
            c.execute(
                """
                INSERT INTO program_structures(program_id,payload,created_at)
                VALUES(?,?,?)
                ON CONFLICT(program_id) DO UPDATE SET
                  payload=excluded.payload,
                  created_at=excluded.created_at
                """,
                (int(pid), payload, now()),
            )
        return True


def create_program(uid, coach_id, kind, request, content, status):
    with db() as c:
        row = c.execute(
            "INSERT INTO programs"
            "(athlete_id,coach_id,kind,request,content,status,created_at) "
            "VALUES(?,?,?,?,?,?,?) RETURNING id",
            (uid, coach_id, kind, request, content, status, now()),
        ).fetchone()
        return row["id"]


def get_program(pid):
    with db() as c:
        row = c.execute("SELECT * FROM programs WHERE id=?", (pid,)).fetchone()
        return dict(row) if row else None


def pending(coach_id):
    with db() as c:
        return [
            dict(row)
            for row in c.execute(
                "SELECT * FROM programs WHERE coach_id=? AND status='pending' "
                "ORDER BY id",
                (coach_id,),
            ).fetchall()
        ]


def review(pid, status, note="", coach_id=None):
    """Transition a pending program once; optionally enforce its owning coach."""
    if status not in {"approved", "rejected"}:
        raise ValueError("invalid review status")
    where = "id=? AND status='pending'"
    params = [status, now(), str(note)[:1000], int(pid)]
    if coach_id is not None:
        where += " AND coach_id=?"
        params.append(int(coach_id))
    with db() as c:
        cursor = c.execute(
            "UPDATE programs SET status=?,reviewed_at=?,review_note=? WHERE " + where,
            tuple(params),
        )
        return cursor.rowcount == 1


# ---------------------------------------------------------------------------
# Progress and subscription access
# ---------------------------------------------------------------------------

def add_progress(uid, entry):
    with db() as c:
        c.execute(
            "INSERT INTO progress(athlete_id,entry,created_at) VALUES(?,?,?)",
            (uid, entry, now()),
        )


def get_progress(uid):
    with db() as c:
        return [
            row["entry"]
            for row in c.execute(
                "SELECT entry FROM progress WHERE athlete_id=? "
                "ORDER BY id DESC LIMIT 10",
                (uid,),
            ).fetchall()
        ]


def access_info(uid):
    with db() as c:
        row = c.execute(
            "SELECT * FROM access WHERE athlete_id=?", (uid,)
        ).fetchone()
        return dict(row) if row else None


def grant(uid, days=SUBSCRIPTION_DAYS, limit=SUBSCRIPTION_PLAN_LIMIT, plan="subscription"):
    expiry = (datetime.now(timezone.utc) + timedelta(days=days)).isoformat()
    with db() as c:
        c.execute(
            "INSERT INTO access"
            "(athlete_id,plan_type,expires_at,plans_limit,plans_used,updated_at) "
            "VALUES(?,?,?,?,0,?) "
            "ON CONFLICT(athlete_id) DO UPDATE SET "
            "plan_type=excluded.plan_type,expires_at=excluded.expires_at,"
            "plans_limit=excluded.plans_limit,plans_used=0,"
            "updated_at=excluded.updated_at",
            (uid, plan, expiry, limit, now()),
        )


def check_plan_access(uid):
    """Read-only preflight: reject ineligible requests before spending AI tokens."""
    if FREE_MODE:
        return True, "حالت رایگان آزمایشی فعال است."
    with db() as c:
        row = c.execute(
            "SELECT expires_at, plans_limit, plans_used FROM access WHERE athlete_id=?",
            (uid,),
        ).fetchone()
    if not row:
        return False, "برای ساخت برنامه، ابتدا دسترسی خریداری یا توسط مربی فعال شود."
    try:
        expiry = datetime.fromisoformat(row["expires_at"])
        if expiry.tzinfo is None:
            expiry = expiry.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return False, "دسترسی فعال نیست."
    if expiry < datetime.now(timezone.utc):
        return False, "اشتراک پایان یافته است. برنامه‌های قبلی همچنان قابل مشاهده‌اند."
    if row["plans_used"] >= row["plans_limit"]:
        return False, "سقف برنامه‌های این دوره تمام شده است."
    return True, "ok"


def consume_plan(uid):
    """Atomically consume one plan slot; safe under concurrent requests."""
    if FREE_MODE:
        return True, "حالت رایگان آزمایشی فعال است."
    timestamp = datetime.now(timezone.utc)
    with db() as c:
        row = c.execute(
            "SELECT expires_at, plans_limit, plans_used FROM access WHERE athlete_id=?",
            (uid,),
        ).fetchone()
        if not row:
            return False, "برای ساخت برنامه، ابتدا دسترسی خریداری یا توسط مربی فعال شود."
        try:
            expiry = datetime.fromisoformat(row["expires_at"])
            if expiry.tzinfo is None:
                expiry = expiry.replace(tzinfo=timezone.utc)
        except (TypeError, ValueError):
            return False, "دسترسی فعال نیست."
        if expiry < timestamp:
            return False, "اشتراک پایان یافته است. برنامه‌های قبلی همچنان قابل مشاهده‌اند."
        cursor = c.execute(
            "UPDATE access SET plans_used=plans_used+1,updated_at=? "
            "WHERE athlete_id=? AND expires_at=? AND plans_used < plans_limit",
            (timestamp.isoformat(), uid, row["expires_at"]),
        )
        if cursor.rowcount != 1:
            return False, "سقف برنامه‌های این دوره تمام شده است یا دسترسی تغییر کرده؛ دوباره تلاش کن."
    return True, "ok"


def stats():
    with db() as c:
        return (
            c.execute("SELECT COUNT(*) AS total FROM athletes").fetchone()["total"],
            c.execute("SELECT COUNT(*) AS total FROM programs").fetchone()["total"],
            c.execute("SELECT COUNT(*) AS total FROM coach_knowledge").fetchone()["total"],
        )


# ---------------------------------------------------------------------------
# Training, nutrition, measurements, check-ins
# ---------------------------------------------------------------------------

def add_workout(uid, exercise, sets, reps, weight, rir, notes=""):
    with db() as c:
        c.execute(
            "INSERT INTO workout_logs"
            "(athlete_id,exercise,sets,reps,weight,rir,notes,created_at) "
            "VALUES(?,?,?,?,?,?,?,?)",
            (uid, exercise, sets, reps, weight, rir, notes, now()),
        )


def list_approved_workout_programs(uid, limit=10):
    """Return only this athlete's approved workout programs with structured prescriptions."""
    limit = max(1, min(int(limit), 20))
    with db() as c:
        rows = c.execute(
            """
            SELECT p.id,p.created_at,p.content,ps.payload
            FROM programs p
            JOIN program_structures ps ON ps.program_id=p.id
            WHERE p.athlete_id=? AND p.kind='workout' AND p.status='approved'
            ORDER BY p.id DESC LIMIT ?
            """,
            (int(uid), limit),
        ).fetchall()
    result = []
    for row in rows:
        try:
            structure = json.loads(row["payload"])
        except (TypeError, ValueError):
            continue
        if isinstance(structure, dict) and isinstance(structure.get("weekly_schedule"), list):
            result.append({
                "id": int(row["id"]),
                "created_at": row["created_at"],
                "content": row["content"],
                "structure": structure,
            })
    return result


def get_workout_program_exercises(uid, program_id):
    """Flatten the exact approved prescription in its stable stored order."""
    programs = list_approved_workout_programs(uid, limit=20)
    program = next((item for item in programs if item["id"] == int(program_id)), None)
    if not program:
        return None
    exercises = []
    index = 0
    for day in program["structure"].get("weekly_schedule", []):
        if not isinstance(day, dict):
            continue
        for exercise in day.get("exercises", []):
            if not isinstance(exercise, dict):
                continue
            exercises.append({
                "exercise_index": index,
                "day": str(day.get("day") or day.get("focus") or ""),
                "exercise": exercise,
            })
            index += 1
    return {"program": program, "exercises": exercises}


def add_structured_workout_log(uid, program_id, exercise_index, sets, notes=""):
    """Save a performed exercise and its per-set results against an approved plan."""
    if not isinstance(sets, list) or not 1 <= len(sets) <= 30:
        raise ValueError("one to thirty set records are required")
    normalized = []
    for position, item in enumerate(sets, start=1):
        if not isinstance(item, dict):
            raise ValueError("invalid set record")
        reps = int(item.get("reps"))
        weight = float(item.get("weight"))
        rir_value = item.get("rir")
        rir = None if rir_value is None else float(rir_value)
        pain_report = str(item.get("pain_report") or "")[:250]
        if not 1 <= reps <= 100 or not 0 <= weight <= 1000:
            raise ValueError("set reps or weight is outside the accepted range")
        if rir is not None and not 0 <= rir <= 5:
            raise ValueError("set RIR must be between zero and five")
        normalized.append({
            "set_number": position, "reps": reps, "weight": weight,
            "rir": rir, "pain_report": pain_report,
        })

    with db() as c:
        row = c.execute(
            """
            SELECT ps.payload FROM programs p
            JOIN program_structures ps ON ps.program_id=p.id
            WHERE p.id=? AND p.athlete_id=? AND p.kind='workout' AND p.status='approved'
            """,
            (int(program_id), int(uid)),
        ).fetchone()
        if not row:
            raise ValueError("approved structured workout program not found for athlete")
        try:
            structure = json.loads(row["payload"])
        except (TypeError, ValueError) as exc:
            raise ValueError("stored workout prescription is invalid") from exc
        exercises = []
        for day in structure.get("weekly_schedule", []):
            if isinstance(day, dict):
                exercises.extend(
                    exercise for exercise in day.get("exercises", [])
                    if isinstance(exercise, dict)
                )
        index = int(exercise_index)
        if not 0 <= index < len(exercises):
            raise ValueError("exercise index is not part of this prescription")
        exercise = exercises[index]
        exercise_name = str(exercise.get("name") or "").strip()
        if not exercise_name:
            raise ValueError("prescribed exercise has no stable name")
        created_at = now()
        reps_summary = ",".join(str(item["reps"]) for item in normalized)
        cursor = c.execute(
            """
            INSERT INTO workout_logs
              (athlete_id,exercise,sets,reps,weight,rir,notes,created_at)
            VALUES(?,?,?,?,?,?,?,?) RETURNING id
            """,
            (int(uid), exercise_name, len(normalized), reps_summary, None, None,
             str(notes or "")[:500], created_at),
        )
        log_id = int(cursor.fetchone()["id"])
        c.execute(
            """
            INSERT INTO workout_log_prescriptions
              (workout_log_id,program_id,exercise_index,exercise_name,prescription_snapshot,created_at)
            VALUES(?,?,?,?,?,?)
            """,
            (log_id, int(program_id), index, exercise_name,
             json.dumps(exercise, ensure_ascii=False, separators=(",", ":")), created_at),
        )
        for item in normalized:
            c.execute(
                """
                INSERT INTO workout_log_sets
                  (workout_log_id,set_number,reps,weight,rir,pain_report,created_at)
                VALUES(?,?,?,?,?,?,?)
                """,
                (log_id, item["set_number"], item["reps"], item["weight"],
                 item["rir"], item["pain_report"], created_at),
            )
    return log_id


def get_workout_log_details(log_id, athlete_id=None):
    """Return linked prescription and per-set results; None for legacy/unlinked logs."""
    query = (
        "SELECT wl.id,wl.athlete_id,wl.exercise,wl.created_at,lp.program_id,"
        "lp.exercise_index,lp.prescription_snapshot "
        "FROM workout_logs wl JOIN workout_log_prescriptions lp "
        "ON lp.workout_log_id=wl.id WHERE wl.id=?"
    )
    params = [int(log_id)]
    if athlete_id is not None:
        query += " AND wl.athlete_id=?"
        params.append(int(athlete_id))
    with db() as c:
        row = c.execute(query, tuple(params)).fetchone()
        if not row:
            return None
        sets = c.execute(
            "SELECT set_number,reps,weight,rir,pain_report FROM workout_log_sets "
            "WHERE workout_log_id=? ORDER BY set_number",
            (int(log_id),),
        ).fetchall()
    try:
        prescription = json.loads(row["prescription_snapshot"])
    except (TypeError, ValueError):
        prescription = None
    return {
        "log_id": int(row["id"]),
        "athlete_id": int(row["athlete_id"]),
        "exercise": row["exercise"],
        "program_id": int(row["program_id"]),
        "exercise_index": int(row["exercise_index"]),
        "prescription": prescription,
        "sets": [dict(item) for item in sets],
    }



def get_exercise_progression_history(uid, program_id, exercise_index, limit=6):
    """Return recent set-level sessions for one exact approved prescription."""
    limit = max(1, min(int(limit), 10))
    with db() as c:
        rows = c.execute(
            """
            SELECT recent.id,recent.created_at,recent.notes,recent.exercise_name,
                   recent.prescription_snapshot,ws.set_number,ws.reps,ws.weight,
                   ws.rir,ws.pain_report
            FROM (
                SELECT wl.id,wl.created_at,wl.notes,lp.exercise_name,
                       lp.prescription_snapshot
                FROM workout_logs wl
                JOIN workout_log_prescriptions lp ON lp.workout_log_id=wl.id
                JOIN programs p ON p.id=lp.program_id
                WHERE wl.athlete_id=? AND lp.program_id=? AND lp.exercise_index=?
                  AND p.athlete_id=? AND p.kind='workout' AND p.status='approved'
                ORDER BY wl.created_at DESC,wl.id DESC
                LIMIT ?
            ) recent
            JOIN workout_log_sets ws ON ws.workout_log_id=recent.id
            ORDER BY recent.created_at DESC,recent.id DESC,ws.set_number ASC
            """,
            (int(uid), int(program_id), int(exercise_index), int(uid), limit),
        ).fetchall()

    sessions = []
    by_id = {}
    for row in rows:
        log_id = int(row["id"])
        if log_id not in by_id:
            try:
                prescription = json.loads(row["prescription_snapshot"])
            except (TypeError, ValueError):
                prescription = None
            session = {
                "log_id": log_id,
                "created_at": row["created_at"],
                "notes": row["notes"] or "",
                "exercise": row["exercise_name"],
                "prescription": prescription,
                "sets": [],
            }
            by_id[log_id] = session
            sessions.append(session)
        by_id[log_id]["sets"].append({
            "set_number": int(row["set_number"]),
            "reps": int(row["reps"]),
            "weight": float(row["weight"]),
            "rir": None if row["rir"] is None else float(row["rir"]),
            "pain_report": row["pain_report"] or "",
        })
    return sessions



def add_nutrition(uid, meal, calories, protein, carbs, fat, notes=""):
    with db() as c:
        c.execute(
            "INSERT INTO nutrition_logs"
            "(athlete_id,meal,calories,protein,carbs,fat,notes,created_at) "
            "VALUES(?,?,?,?,?,?,?,?)",
            (uid, meal, calories, protein, carbs, fat, notes, now()),
        )


def add_measurement(
    uid, weight, waist=None, chest=None, arm=None, thigh=None,
    body_fat=None, notes=""
):
    with db() as c:
        c.execute(
            "INSERT INTO body_measurements"
            "(athlete_id,weight,waist,chest,arm,thigh,body_fat,notes,created_at) "
            "VALUES(?,?,?,?,?,?,?,?,?)",
            (uid, weight, waist, chest, arm, thigh, body_fat, notes, now()),
        )


def add_checkin(uid, sleep, energy, soreness, adherence, notes=""):
    with db() as c:
        c.execute(
            "INSERT INTO daily_checkins"
            "(athlete_id,sleep_hours,energy,soreness,adherence,notes,created_at) "
            "VALUES(?,?,?,?,?,?,?)",
            (uid, sleep, energy, soreness, adherence, notes, now()),
        )


def recent_rows(table, uid, limit=30):
    allowed = {
        "workout_logs", "nutrition_logs", "body_measurements", "daily_checkins"
    }
    if table not in allowed:
        raise ValueError("invalid table")
    with db() as c:
        return [
            dict(row)
            for row in c.execute(
                f"SELECT * FROM {table} WHERE athlete_id=? "
                "ORDER BY id DESC LIMIT ?",
                (uid, limit),
            ).fetchall()
        ]




def build_athlete_training_context(uid):
    """Build a compact, evidence-based snapshot of recent athlete activity for the AI."""
    workouts = recent_rows("workout_logs", uid, 20)
    meals = recent_rows("nutrition_logs", uid, 14)
    measurements = recent_rows("body_measurements", uid, 5)
    checkins = recent_rows("daily_checkins", uid, 7)
    progress = get_progress(uid)

    lines = [
        "این بخش از سوابق ثبت‌شده واقعی ورزشکار ساخته شده است؛ داده ثبت‌نشده را حدس نزن.",
        "ثبت غذا ممکن است ناقص باشد و لزوماً نماینده کل دریافت روزانه نیست."
    ]

    if workouts:
        lines.append("\nتمرین‌های ثبت‌شده اخیر (جدیدترین ابتدا):")
        for row in workouts[:12]:
            details = get_workout_log_details(row["id"], athlete_id=uid)
            if details:
                prescription = details.get("prescription") or {}
                lines.append(
                    "- {date}: {exercise} | برنامه #{program_id} | تجویز: {target_sets} ست × {target_reps} تکرار".format(
                        date=row.get("created_at") or "زمان نامشخص",
                        exercise=row.get("exercise") or "حرکت نامشخص",
                        program_id=details["program_id"],
                        target_sets=prescription.get("sets", "نامشخص"),
                        target_reps=prescription.get("reps", "نامشخص"),
                    )
                )
                for item in details["sets"]:
                    lines.append(
                        "  ست {number}: {reps} تکرار، {weight} کیلوگرم، RIR {rir}، درد/ناراحتی: {pain}".format(
                            number=item["set_number"],
                            reps=item["reps"],
                            weight=item["weight"],
                            rir=item["rir"] if item["rir"] is not None else "نامشخص",
                            pain=item.get("pain_report") or "ثبت نشده",
                        )
                    )
                if row.get("notes"):
                    lines.append("  یادداشت جلسه: " + str(row["notes"])[:180])
            else:
                lines.append(
                    "- {date}: {exercise} | ست: {sets} | تکرار: {reps} | "
                    "وزنه: {weight} کیلوگرم | RIR: {rir} | یادداشت: {notes}".format(
                        date=row.get("created_at") or "زمان نامشخص",
                        exercise=row.get("exercise") or "حرکت نامشخص",
                        sets=row.get("sets") if row.get("sets") is not None else "نامشخص",
                        reps=row.get("reps") or "نامشخص",
                        weight=row.get("weight") if row.get("weight") is not None else "نامشخص",
                        rir=row.get("rir") if row.get("rir") is not None else "نامشخص",
                        notes=(row.get("notes") or "ندارد")[:180],
                    )
                )
    else:
        lines.append("\nتمرین ثبت‌شده‌ای در دسترس نیست؛ درباره عملکرد گذشته نتیجه‌گیری نکن.")

    if meals:
        logged_calories = sum(float(row.get("calories") or 0) for row in meals)
        logged_protein = sum(float(row.get("protein") or 0) for row in meals)
        lines.append(
            "\nتغذیه: {count} وعده اخیر ثبت شده؛ مجموع صرفاً همین ورودی‌ها: "
            "{calories:.0f} کیلوکالری و {protein:.1f} گرم پروتئین. "
            "این اعداد را دریافت کامل روزانه تلقی نکن.".format(
                count=len(meals), calories=logged_calories, protein=logged_protein
            )
        )
        for row in meals[:5]:
            lines.append(
                "- {date}: {meal} | کالری {calories} | پروتئین {protein} گرم".format(
                    date=row.get("created_at") or "زمان نامشخص",
                    meal=(row.get("meal") or "وعده نامشخص")[:80],
                    calories=row.get("calories") if row.get("calories") is not None else "نامشخص",
                    protein=row.get("protein") if row.get("protein") is not None else "نامشخص",
                )
            )
    else:
        lines.append("\nگزارش تغذیه‌ای ثبت نشده است.")

    if measurements:
        lines.append("\nاندازه‌گیری‌های اخیر بدن (جدیدترین ابتدا):")
        for row in measurements:
            parts = [
                f"وزن {row.get('weight')} کیلوگرم" if row.get("weight") is not None else None,
                f"کمر {row.get('waist')} سانتی‌متر" if row.get("waist") is not None else None,
                f"سینه {row.get('chest')} سانتی‌متر" if row.get("chest") is not None else None,
                f"بازو {row.get('arm')} سانتی‌متر" if row.get("arm") is not None else None,
                f"ران {row.get('thigh')} سانتی‌متر" if row.get("thigh") is not None else None,
            ]
            lines.append("- " + (row.get("created_at") or "زمان نامشخص") + ": " + "، ".join(x for x in parts if x))
    else:
        lines.append("\nاندازه‌گیری دوره‌ای بدن ثبت نشده است.")

    if checkins:
        avg_sleep = sum(float(row.get("sleep_hours") or 0) for row in checkins) / len(checkins)
        avg_energy = sum(float(row.get("energy") or 0) for row in checkins) / len(checkins)
        avg_soreness = sum(float(row.get("soreness") or 0) for row in checkins) / len(checkins)
        avg_adherence = sum(float(row.get("adherence") or 0) for row in checkins) / len(checkins)
        max_soreness = max(int(row.get("soreness") or 0) for row in checkins)
        lines.append(
            "\nچک‌این‌های اخیر ({count} مورد): میانگین خواب {sleep:.1f} ساعت، "
            "انرژی {energy:.1f}/5، کوفتگی {soreness:.1f}/5، پایبندی {adherence:.1f}/5؛ "
            "بیشترین کوفتگی ثبت‌شده {max_soreness}/5.".format(
                count=len(checkins), sleep=avg_sleep, energy=avg_energy,
                soreness=avg_soreness, adherence=avg_adherence,
                max_soreness=max_soreness,
            )
        )
        for row in checkins[:3]:
            if row.get("notes"):
                lines.append("- یادداشت چک‌این: " + str(row["notes"])[:180])
    else:
        lines.append("\nچک‌این روزانه ثبت نشده است.")

    if progress:
        lines.append("\nیادداشت‌های ثبت پیشرفت:")
        lines.extend("- " + str(item)[:250] for item in progress[:5])

    with db() as c:
        previous = c.execute(
            "SELECT content,created_at FROM programs "
            "WHERE athlete_id=? AND kind='workout' AND status='approved' "
            "ORDER BY id DESC LIMIT 1",
            (int(uid),),
        ).fetchone()
    if previous:
        lines.append(
            "\nآخرین برنامه تمرینی تأییدشده برای جلوگیری از تکرار کورکورانه و بررسی تداوم:"
        )
        lines.append(str(previous["content"] or "")[:3500])

    return "\n".join(lines)[:14000]



def save_body_photo(uid, telegram_file_id, view_type, analysis, consented_at):
    """Store Telegram's file reference and analysis; raw image bytes are never persisted."""
    allowed_views = {"front", "side", "back"}
    if view_type not in allowed_views:
        raise ValueError("invalid body photo view")
    with db() as c:
        row = c.execute(
            "INSERT INTO athlete_body_photos"
            "(athlete_id,telegram_file_id,view_type,analysis,consented_at,created_at) "
            "VALUES(?,?,?,?,?,?) RETURNING id",
            (int(uid), str(telegram_file_id), view_type, str(analysis)[:12000],
             str(consented_at), now()),
        ).fetchone()
        return row["id"]


def latest_body_assessment(uid):
    """Return the latest non-diagnostic image summary and latest circumference details."""
    with db() as c:
        photos = c.execute(
            "SELECT view_type,analysis,created_at FROM athlete_body_photos "
            "WHERE athlete_id=? ORDER BY id DESC LIMIT 3", (int(uid),)
        ).fetchall()
        measures = c.execute(
            "SELECT * FROM body_measurement_details WHERE athlete_id=? "
            "ORDER BY id DESC LIMIT 1", (int(uid),)
        ).fetchone()
    lines = []
    if photos:
        lines.append("خلاصه تحلیل‌های تصویری اخیر (غیرتشخیصی):")
        for row in reversed(list(photos)):
            lines.append(f"- {row['view_type']}: {row['analysis']}")
    if measures:
        labels = {"hip":"دور باسن","shoulder":"دور سرشانه","forearm":"دور ساعد",
                  "calf":"دور ساق","neck":"دور گردن"}
        lines.append("اندازه‌های تکمیلی بدن (سانتی‌متر):")
        for key,label in labels.items():
            if measures[key] is not None:
                lines.append(f"- {label}: {measures[key]}")
    return "\n".join(lines) if lines else ""


def add_extended_measurements(uid, hip=None, shoulder=None, forearm=None, calf=None, neck=None):
    with db() as c:
        row = c.execute(
            "INSERT INTO body_measurement_details"
            "(athlete_id,hip,shoulder,forearm,calf,neck,created_at) "
            "VALUES(?,?,?,?,?,?,?) RETURNING id",
            (int(uid), hip, shoulder, forearm, calf, neck, now()),
        ).fetchone()
        return row["id"]


def delete_athlete_data(uid):
    with db() as c:
        for table in (
            "athletes", "progress", "access", "programs", "conversations",
            "conversation_sessions", "workout_logs", "nutrition_logs",
            "body_measurements", "body_measurement_details", "athlete_body_photos", "daily_checkins", "coach_athletes", "athlete_safety_status",
        ):
            if table == "athletes":
                c.execute("DELETE FROM athletes WHERE telegram_id=?", (uid,))
            else:
                c.execute(f"DELETE FROM {table} WHERE athlete_id=?", (uid,))
