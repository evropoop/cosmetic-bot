import sqlite3
import os
from datetime import datetime, timedelta
import json

DB_NAME = os.path.join(os.getenv("DATA_DIR", "."), "cosmetic_bot.db")


def get_connection():
    conn = sqlite3.connect(DB_NAME, timeout=30, check_same_thread=False)
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA busy_timeout=30000;")
    return conn


def init_db():
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS users (
        telegram_id INTEGER PRIMARY KEY,
        username TEXT,
        user_name TEXT,
        user_tags TEXT DEFAULT '[]',
        medical_note TEXT,
        free_scans_used INTEGER DEFAULT 0,
        scanner_tariff TEXT DEFAULT 'none',
        scanner_expires_at TEXT,
        scans_today INTEGER DEFAULT 0,
        scans_month INTEGER DEFAULT 0,
        maria_order_status TEXT DEFAULT 'none',
        last_activity_at TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        survey_done INTEGER DEFAULT 0,
        survey_completed_at TEXT,
        bad_bottles_in_a_row INTEGER DEFAULT 0
    )
    """)

    cursor.execute("PRAGMA table_info(users)")
    columns = [row[1] for row in cursor.fetchall()]
    for col in ["medical_note", "free_scans_used", "scanner_tariff", "scanner_expires_at",
                "scans_today", "scans_month", "maria_order_status", "last_activity_at",
                "channel_kicked_at"]:
        if col not in columns:
            cursor.execute(f"ALTER TABLE users ADD COLUMN {col} TEXT")
    if "scans_remaining" not in columns:
        cursor.execute("ALTER TABLE users ADD COLUMN scans_remaining INTEGER")

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS approved_products (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        telegram_id INTEGER NOT NULL,
        composition TEXT NOT NULL,
        status TEXT NOT NULL,
        category TEXT,
        stage TEXT,
        key_actives TEXT,
        created_at TEXT NOT NULL
    )
    """)

    cursor.execute("PRAGMA table_info(approved_products)")
    ap_cols = [row[1] for row in cursor.fetchall()]
    for col in ["category", "stage", "key_actives"]:
        if col not in ap_cols:
            cursor.execute(f"ALTER TABLE approved_products ADD COLUMN {col} TEXT")

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS payments (
        payment_id TEXT PRIMARY KEY,
        telegram_id INTEGER NOT NULL,
        amount INTEGER NOT NULL,
        tariff_type TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS leads (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        telegram_id INTEGER NOT NULL,
        username TEXT,
        tags TEXT,
        photos TEXT,
        status TEXT DEFAULT 'new',
        created_at TEXT NOT NULL
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS analyses (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        telegram_id INTEGER NOT NULL,
        composition TEXT NOT NULL,
        verdict TEXT NOT NULL,
        status TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS scans_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        telegram_id INTEGER NOT NULL,
        created_at TEXT NOT NULL
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS scheduled_notifications (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        telegram_id INTEGER NOT NULL,
        notification_type TEXT NOT NULL,
        scheduled_at TEXT NOT NULL,
        sent INTEGER DEFAULT 0,
        created_at TEXT NOT NULL
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS user_stages (
        telegram_id INTEGER NOT NULL,
        stage_key TEXT NOT NULL,
        completed INTEGER DEFAULT 0,
        PRIMARY KEY (telegram_id, stage_key)
    )
    """)

    conn.commit()
    conn.close()
    print("✅ База данных инициализирована")


# ================== ПОЛЬЗОВАТЕЛИ ==================
def get_user(telegram_id: int):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT telegram_id, username, user_name, user_tags, medical_note,
               free_scans_used, scanner_tariff, scanner_expires_at, scans_today, scans_month,
               maria_order_status, last_activity_at, survey_done, survey_completed_at,
               bad_bottles_in_a_row, scans_remaining
        FROM users WHERE telegram_id = ?
    """, (telegram_id,))
    row = cursor.fetchone()
    conn.close()
    if not row:
        return None
    return {
        "user_id": row[0], "telegram_id": row[0], "username": row[1],
        "user_name": row[2] or "", "user_tags": json.loads(row[3]) if row[3] else [],
        "medical_note": row[4], "free_scans_used": row[5] or 0,
        "scanner_tariff": row[6] or "none", "scanner_expires_at": row[7],
        "scans_today": row[8] or 0, "scans_month": row[9] or 0,
        "maria_order_status": row[10] or "none", "last_activity_at": row[11],
        "survey_done": row[12], "survey_completed_at": row[13],
        "bad_bottles_in_a_row": row[14] or 0,
        "scans_remaining": row[15],
    }


def get_or_create_user(telegram_id: int, username: str = None):
    user = get_user(telegram_id)
    if user:
        return user

    conn = get_connection()
    cursor = conn.cursor()
    now = datetime.now().isoformat()
    cursor.execute(
        "INSERT INTO users (telegram_id, username, scans_remaining, created_at, updated_at) VALUES (?, ?, 0, ?, ?)",
        (telegram_id, username, now, now)
    )
    conn.commit()
    conn.close()
    return {
        "user_id": telegram_id, "telegram_id": telegram_id, "username": username,
        "user_name": "", "user_tags": [], "medical_note": None,
        "free_scans_used": 0, "scanner_tariff": "none", "scanner_expires_at": None,
        "scans_today": 0, "scans_month": 0, "maria_order_status": "none",
        "last_activity_at": None, "survey_done": 0, "survey_completed_at": None,
        "bad_bottles_in_a_row": 0, "scans_remaining": 0,
    }


def set_maria_order_status(telegram_id: int, status: str):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE users SET maria_order_status = ? WHERE telegram_id = ?", (status, telegram_id))
    conn.commit()
    conn.close()


def update_user_name(telegram_id: int, name: str):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE users SET user_name = ?, updated_at = ? WHERE telegram_id = ?", (name, datetime.now().isoformat(), telegram_id))
    conn.commit()
    conn.close()


def get_user_name(telegram_id: int) -> str:
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT user_name FROM users WHERE telegram_id = ?", (telegram_id,))
    row = cursor.fetchone()
    conn.close()
    return row[0] if row and row[0] else ""


def update_user_tags(telegram_id: int, tags: list, medical_note: str = None):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "UPDATE users SET user_tags = ?, medical_note = COALESCE(?, medical_note), survey_done = 1, updated_at = ? WHERE telegram_id = ?",
        (json.dumps(tags, ensure_ascii=False), medical_note, datetime.now().isoformat(), telegram_id)
    )
    conn.commit()
    conn.close()


def clear_user_tags(telegram_id: int):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE users SET user_tags = '[]', medical_note = NULL, updated_at = ? WHERE telegram_id = ?", (datetime.now().isoformat(), telegram_id))
    conn.commit()
    conn.close()


def touch_user_activity(telegram_id: int):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE users SET last_activity_at = ? WHERE telegram_id = ?", (datetime.now().isoformat(), telegram_id))
    conn.commit()
    conn.close()


def get_last_activity(telegram_id: int):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT last_activity_at FROM users WHERE telegram_id = ?", (telegram_id,))
    row = cursor.fetchone()
    conn.close()
    if row and row[0]:
        try:
            return datetime.fromisoformat(row[0])
        except Exception:
            return None
    return None


def mark_survey_completed(telegram_id: int):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE users SET survey_completed_at = ?, updated_at = ? WHERE telegram_id = ?", (datetime.now().isoformat(), datetime.now().isoformat(), telegram_id))
    conn.commit()
    conn.close()


def increment_free_scans_used(telegram_id: int):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE users SET free_scans_used = free_scans_used + 1, updated_at = ? WHERE telegram_id = ?", (datetime.now().isoformat(), telegram_id))
    conn.commit()
    conn.close()


def increment_bad_bottles(telegram_id: int):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE users SET bad_bottles_in_a_row = bad_bottles_in_a_row + 1, updated_at = ? WHERE telegram_id = ?", (datetime.now().isoformat(), telegram_id))
    conn.commit()
    conn.close()


def reset_bad_bottles(telegram_id: int):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE users SET bad_bottles_in_a_row = 0, updated_at = ? WHERE telegram_id = ?", (datetime.now().isoformat(), telegram_id))
    conn.commit()
    conn.close()


# ================== ОДОБРЕННЫЕ СРЕДСТВА ==================
def save_approved_product(telegram_id: int, composition: str, status: str, category: str, stage: str, key_actives: str):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO approved_products (telegram_id, composition, status, category, stage, key_actives, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (telegram_id, composition, status, category, stage, key_actives, datetime.now().isoformat())
    )
    record_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return record_id


def get_approved_products(telegram_id: int):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT id, composition, status, category, stage, key_actives, created_at FROM approved_products WHERE telegram_id = ? ORDER BY id DESC",
        (telegram_id,)
    )
    rows = cursor.fetchall()
    conn.close()
    return [{"id": r[0], "composition": r[1], "status": r[2], "category": r[3], "stage": r[4], "key_actives": r[5], "created_at": r[6]} for r in rows]


def count_approved_products(telegram_id: int) -> int:
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM approved_products WHERE telegram_id = ?", (telegram_id,))
    row = cursor.fetchone()
    conn.close()
    return row[0] if row else 0


def delete_approved_product(record_id: int):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM approved_products WHERE id = ?", (record_id,))
    conn.commit()
    conn.close()


def get_completed_stages(telegram_id: int) -> list:
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT DISTINCT stage FROM approved_products WHERE telegram_id = ? AND status IN ('good', 'hydrophilic')",
        (telegram_id,)
    )
    rows = cursor.fetchall()
    conn.close()
    base_stages = ["Мягкое очищение", "Тонизация", "Базовый крем", "Защита SPF"]
    completed = []
    for r in rows:
        if r[0] in base_stages and r[0] not in completed:
            completed.append(r[0])
    return completed


# ================== СТАДИИ ПРОТОКОЛА ==================
def get_user_stages(telegram_id: int) -> dict:
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT stage_key, completed FROM user_stages WHERE telegram_id = ?",
        (telegram_id,),
    )
    rows = cursor.fetchall()
    conn.close()

    result = {"cleansing": False, "toning": False, "cream": False, "spf": False}

    if not rows:
        completed_from_db = get_completed_stages(telegram_id)
        init_map = {
            "cleansing": "Мягкое очищение" in completed_from_db,
            "toning": "Тонизация" in completed_from_db,
            "cream": "Базовый крем" in completed_from_db,
            "spf": "Защита SPF" in completed_from_db,
        }
        for key, val in init_map.items():
            if val:
                set_user_stage(telegram_id, key, True)
                result[key] = True
        return result

    for key, completed in rows:
        if key in result:
            result[key] = bool(completed)
    return result


def set_user_stage(telegram_id: int, stage_key: str, completed: bool):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        """INSERT INTO user_stages (telegram_id, stage_key, completed)
           VALUES (?, ?, ?)
           ON CONFLICT(telegram_id, stage_key) DO UPDATE SET completed = excluded.completed""",
        (telegram_id, stage_key, 1 if completed else 0),
    )
    conn.commit()
    conn.close()


def reset_user_stages(telegram_id: int):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM user_stages WHERE telegram_id = ?", (telegram_id,))
    conn.commit()
    conn.close()


# ================== ПЛАТЕЖИ ==================
def save_payment(payment_id: str, telegram_id: int, amount: int, tariff_type: str):
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "INSERT INTO payments (payment_id, telegram_id, amount, tariff_type, created_at) VALUES (?, ?, ?, ?, ?)",
            (payment_id, telegram_id, amount, tariff_type, datetime.now().isoformat())
        )
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False
    finally:
        conn.close()


TARIFF_RANKS = {
    "none": 0,
    "free": 0,
    "trial_99": 1,
    "audit_1000": 2,
    "protocol_2500": 3,
    "pdf_4900": 4,
}

TARIFF_SCAN_LIMITS = {
    "trial_99": 7,
    "audit_1000": 50,
    "protocol_2500": 150,
}


def add_user_scans(telegram_id: int, tariff: str, scan_count: int) -> int:
    """Начисляет пакет проверок пользователю (суммируется с остатком)."""
    get_or_create_user(telegram_id)
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT scanner_tariff, scans_remaining, scanner_expires_at FROM users WHERE telegram_id = ?",
        (telegram_id,)
    )
    row = cursor.fetchone()

    now = datetime.now()
    current_tariff = "none"
    current_scans = 0
    has_legacy_active = False

    if row:
        current_tariff = row[0] or "none"
        current_scans = row[1] if row[1] is not None else 0
        if row[1] is None and row[2]:
            try:
                has_legacy_active = datetime.fromisoformat(row[2]) > now
            except Exception:
                pass

    new_remaining = max(0, current_scans) + scan_count

    if (current_scans > 0 or has_legacy_active) and TARIFF_RANKS.get(current_tariff, 0) > TARIFF_RANKS.get(tariff, 0):
        target_tariff = current_tariff
    else:
        target_tariff = tariff

    cursor.execute(
        "UPDATE users SET scanner_tariff = ?, scans_remaining = ?, scanner_expires_at = NULL, updated_at = ? WHERE telegram_id = ?",
        (target_tariff, new_remaining, now.isoformat(), telegram_id)
    )
    conn.commit()
    conn.close()
    return new_remaining


def decrement_paid_scan(telegram_id: int):
    """Списывает 1 платную проверку. Возвращает новый остаток или None для старых безлимитных подписок."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT scans_remaining FROM users WHERE telegram_id = ?", (telegram_id,))
    row = cursor.fetchone()
    if not row or row[0] is None:
        conn.close()
        return None
    new_val = max(0, int(row[0]) - 1)
    cursor.execute(
        "UPDATE users SET scans_remaining = ?, updated_at = ? WHERE telegram_id = ?",
        (new_val, datetime.now().isoformat(), telegram_id)
    )
    conn.commit()
    conn.close()
    return new_val


def update_user_subscription(telegram_id: int, tariff: str, days: int = 30):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT scanner_tariff, scanner_expires_at FROM users WHERE telegram_id = ?",
        (telegram_id,)
    )
    row = cursor.fetchone()

    now = datetime.now()
    base_date = now
    current_tariff = "none"

    if row:
        current_tariff = row[0] or "none"
        exp_str = row[1]
        if exp_str:
            try:
                current_exp = datetime.fromisoformat(exp_str)
                # Если текущая подписка еще активна — стакаем (прибавляем к остатку)
                if current_exp > now:
                    base_date = current_exp
            except Exception:
                pass

    new_expires_dt = base_date + timedelta(days=days)
    expires_at = new_expires_dt.isoformat()

    if base_date > now and TARIFF_RANKS.get(current_tariff, 0) > TARIFF_RANKS.get(tariff, 0):
        target_tariff = current_tariff
    else:
        target_tariff = tariff

    cursor.execute(
        "UPDATE users SET scanner_tariff = ?, scanner_expires_at = ? WHERE telegram_id = ?",
        (target_tariff, expires_at, telegram_id)
    )
    conn.commit()
    conn.close()
    return expires_at


def has_active_subscription(user: dict) -> bool:
    tariff = user.get("scanner_tariff")
    if tariff in ["audit_1000", "protocol_2500", "trial_99"]:
        scans_rem = user.get("scans_remaining")
        if scans_rem is not None:
            return scans_rem > 0
        # Обратная совместимость для подписок по дате, купленных до перехода на количество проверок
        exp = user.get("scanner_expires_at")
        if exp:
            try:
                return datetime.fromisoformat(exp) > datetime.now()
            except Exception:
                return False
    elif tariff == "pdf_4900":
        scans_rem = user.get("scans_remaining")
        if scans_rem is not None and scans_rem > 0:
            return True
        exp = user.get("scanner_expires_at")
        if exp:
            try:
                return datetime.fromisoformat(exp) > datetime.now()
            except Exception:
                return False
    return False


# ================== RENEWAL ==================
def schedule_renewal_notification(telegram_id: int, tariff_type: str, expires_at_iso: str):
    """Планирует renewal_X за 24 часа до окончания подписки."""
    if tariff_type == "audit_1000":
        renewal_type = "renewal_audit"
    elif tariff_type == "trial_99":
        renewal_type = "renewal_trial"
    else:
        renewal_type = "renewal_protocol"
    try:
        expires_dt = datetime.fromisoformat(expires_at_iso)
    except Exception:
        return
    # Не планируем если до окончания <25ч — напоминание бесполезно
    if (expires_dt - datetime.now()).total_seconds() < 25 * 3600:
        return
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "DELETE FROM scheduled_notifications WHERE telegram_id = ? AND notification_type IN ('renewal_audit', 'renewal_protocol', 'renewal_trial') AND sent = 0",
        (telegram_id,)
    )
    scheduled_at = expires_dt - timedelta(hours=24)
    cursor.execute(
        "INSERT INTO scheduled_notifications (telegram_id, notification_type, scheduled_at, created_at) VALUES (?, ?, ?, ?)",
        (telegram_id, renewal_type, scheduled_at.isoformat(), datetime.now().isoformat())
    )
    conn.commit()
    conn.close()
    print(f"📅 Renewal scheduled: {renewal_type} for {telegram_id} at {scheduled_at.isoformat()}")


def has_pending_notifications(telegram_id: int) -> bool:
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM scheduled_notifications WHERE telegram_id = ? AND sent = 0", (telegram_id,))
    count = cursor.fetchone()[0]
    conn.close()
    return count > 0


def get_last_scheduled_at(telegram_id: int):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT MAX(created_at) FROM scheduled_notifications WHERE telegram_id = ?", (telegram_id,))
    row = cursor.fetchone()
    conn.close()
    return row[0] if row and row[0] else None


# ================== FAIR USE ==================
def log_scan(telegram_id: int):
    conn = get_connection()
    cursor = conn.cursor()
    now = datetime.now().isoformat()
    cursor.execute("INSERT INTO scans_log (telegram_id, created_at) VALUES (?, ?)", (telegram_id, now))
    cursor.execute("UPDATE users SET scans_today = scans_today + 1, scans_month = scans_month + 1 WHERE telegram_id = ?", (telegram_id,))
    conn.commit()
    conn.close()


def check_rate_limit(telegram_id: int):
    now = datetime.now()
    conn = get_connection()
    cursor = conn.cursor()

    one_min_ago = (now - timedelta(minutes=1)).isoformat()
    cursor.execute("SELECT COUNT(*) FROM scans_log WHERE telegram_id = ? AND created_at > ?", (telegram_id, one_min_ago))
    if cursor.fetchone()[0] >= 3:
        conn.close()
        return "minute"

    cursor.execute("SELECT scans_today FROM users WHERE telegram_id = ?", (telegram_id,))
    row = cursor.fetchone()
    if row and row[0] >= 40:
        conn.close()
        return "day"

    cursor.execute("SELECT scans_month FROM users WHERE telegram_id = ?", (telegram_id,))
    row = cursor.fetchone()
    if row and row[0] >= 500:
        conn.close()
        return "month"

    conn.close()
    return None


# ================== ИСТОРИЯ И ЛИДЫ ==================
def save_analysis(telegram_id: int, composition: str, verdict: str, status: str):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO analyses (telegram_id, composition, verdict, status, created_at) VALUES (?, ?, ?, ?, ?)",
        (telegram_id, composition, verdict, status, datetime.now().isoformat())
    )
    conn.commit()
    conn.close()


def save_lead(telegram_id: int, username: str, tags: list, photos: list):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO leads (telegram_id, username, tags, photos, created_at) VALUES (?, ?, ?, ?, ?)",
        (telegram_id, username, json.dumps(tags, ensure_ascii=False), json.dumps(photos), datetime.now().isoformat())
    )
    conn.commit()
    conn.close()


# ================== CHANNEL ACCESS ==================
def get_expired_subscriptions():
    """Telegram IDs с истёкшей подпиской, которых ещё не кикали."""
    conn = get_connection()
    cursor = conn.cursor()
    now = datetime.now().isoformat()
    cursor.execute("""
        SELECT telegram_id FROM users
        WHERE scanner_expires_at IS NOT NULL
          AND scanner_expires_at < ?
          AND (channel_kicked_at IS NULL OR channel_kicked_at < scanner_expires_at)
    """, (now,))
    rows = cursor.fetchall()
    conn.close()
    return [r[0] for r in rows]


def mark_channel_kicked(telegram_id: int):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "UPDATE users SET channel_kicked_at = ? WHERE telegram_id = ?",
        (datetime.now().isoformat(), telegram_id)
    )
    conn.commit()
    conn.close()


def clear_channel_kicked(telegram_id: int):
    """Сброс флага кика при оплате/продлении."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "UPDATE users SET channel_kicked_at = NULL WHERE telegram_id = ?",
        (telegram_id,)
    )
    conn.commit()
    conn.close()


# ================== RETENTION ==================
def schedule_retention_notifications(telegram_id: int):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM scheduled_notifications WHERE telegram_id = ? AND sent = 0", (telegram_id,))
    if cursor.fetchone()[0] > 0:
        conn.close()
        return

    now = datetime.now()
    schedule = [
        ("2h", now + timedelta(hours=2)),
        ("24h", now + timedelta(hours=24)),
        ("48h", now + timedelta(hours=48)),
        ("5d", now + timedelta(days=5)),
        ("7d", now + timedelta(days=7)),
        ("14d", now + timedelta(days=14)),
        ("30d", now + timedelta(days=30)),
        ("42d", now + timedelta(days=42)),
        ("60d", now + timedelta(days=60)),
        ("90d", now + timedelta(days=90)),
        ("120d", now + timedelta(days=120)),
        ("150d", now + timedelta(days=150)),
        ("180d", now + timedelta(days=180)),
    ]
    for ntype, when in schedule:
        cursor.execute(
            "INSERT INTO scheduled_notifications (telegram_id, notification_type, scheduled_at, created_at) VALUES (?, ?, ?, ?)",
            (telegram_id, ntype, when.isoformat(), now.isoformat())
        )
    conn.commit()
    conn.close()


def cancel_retention_notifications(telegram_id: int):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM scheduled_notifications WHERE telegram_id = ? AND sent = 0", (telegram_id,))
    conn.commit()
    conn.close()


def delay_retention_notifications(telegram_id: int, hours: int = 72):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id, scheduled_at FROM scheduled_notifications WHERE telegram_id = ? AND sent = 0", (telegram_id,))
    rows = cursor.fetchall()
    for notif_id, scheduled_at in rows:
        dt = datetime.fromisoformat(scheduled_at)
        new_dt = dt + timedelta(hours=hours)
        cursor.execute("UPDATE scheduled_notifications SET scheduled_at = ? WHERE id = ?", (new_dt.isoformat(), notif_id))
    conn.commit()
    conn.close()


def get_due_notifications():
    conn = get_connection()
    cursor = conn.cursor()
    now = datetime.now().isoformat()
    cursor.execute("SELECT id, telegram_id, notification_type FROM scheduled_notifications WHERE sent = 0 AND scheduled_at <= ? ORDER BY scheduled_at ASC", (now,))
    rows = cursor.fetchall()
    conn.close()
    return [{"id": r[0], "telegram_id": r[1], "type": r[2]} for r in rows]


def mark_notification_sent(notif_id: int):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE scheduled_notifications SET sent = 1 WHERE id = ?", (notif_id,))
    conn.commit()
    conn.close()


def reschedule_notification(notif_id: int, new_time: datetime):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE scheduled_notifications SET scheduled_at = ? WHERE id = ?", (new_time.isoformat(), notif_id))
    conn.commit()
    conn.close()


def schedule_single_notification(telegram_id: int, notif_type: str, when: datetime):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM scheduled_notifications WHERE telegram_id = ? AND notification_type = ? AND sent = 0", (telegram_id, notif_type))
    cursor.execute(
        "INSERT INTO scheduled_notifications (telegram_id, notification_type, scheduled_at, created_at) VALUES (?, ?, ?, ?)",
        (telegram_id, notif_type, when.isoformat(), datetime.now().isoformat())
    )
    conn.commit()
    conn.close()


def cancel_single_notification(telegram_id: int, notif_type: str):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "DELETE FROM scheduled_notifications WHERE telegram_id = ? AND notification_type = ? AND sent = 0",
        (telegram_id, notif_type)
    )
    conn.commit()
    conn.close()


def check_payment_exists(payment_id: str) -> bool:
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT 1 FROM payments WHERE payment_id = ?", (payment_id,))
    row = cursor.fetchone()
    conn.close()
    return row is not None