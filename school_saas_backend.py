import base64
import binascii
import json
import os
import re
import secrets
import sqlite3
import threading
import uuid
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from functools import wraps

from flask import (
    Flask,
    Response,
    g,
    has_request_context,
    jsonify,
    request,
    send_from_directory,
    session,
)
from flask.sessions import SecureCookieSessionInterface
from werkzeug.security import check_password_hash, generate_password_hash

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("SCHOOL_SAAS_DB_PATH") or os.path.join(
    BASE_DIR,
    "school_saas.db",
)
SECRET_KEY_PATH = os.path.join(BASE_DIR, ".school_saas_secret")
CLOUDFLARE_WORKERS = os.environ.get("CLOUDFLARE_WORKERS") == "1"


def get_worker_environment():
    if not has_request_context():
        return None
    return request.environ.get("workers.env")


def get_runtime_setting(name, default=None):
    worker_environment = get_worker_environment()
    if worker_environment is not None:
        value = getattr(worker_environment, name, None)
        if value is not None:
            return value
    return os.environ.get(name, default)


def get_d1_binding():
    worker_environment = get_worker_environment()
    if worker_environment is None:
        return None
    return getattr(worker_environment, "DB", None)


def uses_postgres():
    return bool(get_runtime_setting("DATABASE_URL"))


def uses_d1():
    return bool(get_d1_binding())

app = Flask(__name__)
secret_key = os.environ.get("SECRET_KEY")
if not secret_key and not CLOUDFLARE_WORKERS:
    if os.environ.get("FLASK_ENV") == "production":
        raise RuntimeError("Set SECRET_KEY in the production environment.")
    try:
        with open(SECRET_KEY_PATH, "r", encoding="utf-8") as secret_file:
            secret_key = secret_file.read().strip()
    except FileNotFoundError:
        secret_key = secrets.token_urlsafe(48)
        with open(SECRET_KEY_PATH, "x", encoding="utf-8") as secret_file:
            secret_file.write(secret_key)

app.config.update(
    SECRET_KEY=secret_key,
    MAX_CONTENT_LENGTH=3 * 1024 * 1024,
    PERMANENT_SESSION_LIFETIME=timedelta(days=30),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=(
        os.environ.get(
            "SESSION_COOKIE_SECURE",
            "true" if CLOUDFLARE_WORKERS else "",
        ).lower()
        == "true"
    ),
)
app.config["JSON_SORT_KEYS"] = False


class WorkerSessionInterface(SecureCookieSessionInterface):
    def get_signing_serializer(self, app):
        if CLOUDFLARE_WORKERS:
            worker_secret = get_runtime_setting("SECRET_KEY")
            if not worker_secret:
                raise RuntimeError("Set SECRET_KEY in Cloudflare Worker secrets.")
            app.secret_key = worker_secret
        return super().get_signing_serializer(app)

    def save_session(self, app, session, response):
        if CLOUDFLARE_WORKERS:
            app.config["SESSION_COOKIE_SECURE"] = (
                str(get_runtime_setting("SESSION_COOKIE_SECURE", "true")).lower()
                == "true"
            )
        return super().save_session(app, session, response)


app.session_interface = WorkerSessionInterface()


_worker_database_initialized = False
_worker_database_init_lock = threading.Lock()


@app.before_request
def initialize_worker_database():
    global _worker_database_initialized
    if not CLOUDFLARE_WORKERS or not request.path.startswith("/api/"):
        return
    if _worker_database_initialized:
        return
    with _worker_database_init_lock:
        if not _worker_database_initialized:
            init_db()
            _worker_database_initialized = True


@app.after_request
def prevent_api_response_caching(response):
    if request.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


class PostgresCursor:
    def __init__(self, cursor, lastrowid=None):
        self._cursor = cursor
        self.lastrowid = lastrowid

    def fetchone(self):
        return self._cursor.fetchone()

    def fetchall(self):
        return self._cursor.fetchall()


class PostgresConnection:
    def __init__(self, connection):
        self._connection = connection

    def execute(self, query, parameters=()):
        query = query.replace("?", "%s")
        returns_id = (
            re.match(r"\s*INSERT\b", query, re.IGNORECASE)
            and not re.search(r"\bRETURNING\b", query, re.IGNORECASE)
        )
        if returns_id:
            query = query.rstrip().rstrip(";") + " RETURNING id"

        cursor = self._connection.execute(query, parameters)
        lastrowid = None
        if returns_id:
            row = cursor.fetchone()
            lastrowid = row["id"] if row is not None else None
        return PostgresCursor(cursor, lastrowid)

    def executemany(self, query, parameters):
        cursor = self._connection.cursor()
        cursor.executemany(query.replace("?", "%s"), parameters)
        return PostgresCursor(cursor)

    def commit(self):
        self._connection.commit()

    def close(self):
        self._connection.close()


class D1Cursor:
    def __init__(self, rows, lastrowid=None):
        self._rows = rows
        self.lastrowid = lastrowid

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return self._rows


class D1Connection:
    def __init__(self, database):
        self._database = database

    @staticmethod
    def _run_sync(promise):
        from pyodide.ffi import run_sync

        return run_sync(promise)

    @staticmethod
    def _cursor_from_result(result):
        rows = result.get("results", [])
        last_row_id = result.get("meta", {}).get("last_row_id")
        lastrowid = int(last_row_id) if last_row_id else None
        return D1Cursor(rows or [], lastrowid)

    def execute(self, query, parameters=()):
        statement = self._database.prepare(query)
        if parameters:
            statement = statement.bind(*parameters)
        result = self._run_sync(statement.all())
        return self._cursor_from_result(result)

    def executemany(self, query, parameters):
        statements = [
            self._database.prepare(query).bind(*values)
            for values in parameters
        ]
        if not statements:
            return D1Cursor([])
        results = self._run_sync(self._database.batch(statements))
        return self._cursor_from_result(results[-1])

    def commit(self):
        # D1 statements commit individually; batch() is transactional.
        return None

    def close(self):
        return None


def connect_database():
    if CLOUDFLARE_WORKERS:
        d1 = get_d1_binding()
        if d1 is None:
            raise RuntimeError("Bind a Cloudflare D1 database as DB.")
        return D1Connection(d1)

    database_url = get_runtime_setting("DATABASE_URL")
    if database_url:
        import psycopg
        from psycopg.rows import dict_row

        connection = psycopg.connect(
            database_url,
            prepare_threshold=None,
            row_factory=dict_row,
        )
        connection.execute("SET search_path TO timetable, public")
        return PostgresConnection(connection)
    if os.environ.get("VERCEL") == "1":
        raise RuntimeError("Set DATABASE_URL to the Supabase PostgreSQL connection string.")

    os.makedirs(os.path.dirname(os.path.abspath(DB_PATH)), exist_ok=True)
    return sqlite3.connect(DB_PATH)


def get_db():
    db = getattr(g, "_database", None)
    if db is None:
        db = connect_database()
        if not uses_postgres() and not uses_d1():
            db.row_factory = sqlite3.Row
        g._database = db
    return db


@app.teardown_appcontext
def close_db(exception):
    db = g.pop("_database", None)
    if db is not None:
        db.close()


def init_db():
    if CLOUDFLARE_WORKERS:
        if not uses_d1():
            raise RuntimeError("Bind a Cloudflare D1 database as DB.")
        db = connect_database()
        try:
            row = db.execute(
                "SELECT name FROM sqlite_master WHERE type = ? AND name = ?",
                ("table", "schools"),
            ).fetchone()
            if row is None:
                raise RuntimeError(
                    "Cloudflare D1 schema is missing. Apply the migrations in "
                    "cloudflare/migrations before deploying the Worker."
                )
        finally:
            db.close()
        seed_plans()
        return

    if uses_postgres():
        db = connect_database()
        try:
            row = db.execute(
                "SELECT to_regclass('timetable.schools') AS table_name"
            ).fetchone()
            if row is None or row["table_name"] is None:
                raise RuntimeError(
                    "Supabase schema is missing. Apply the migration in "
                    "supabase/migrations before starting the app."
                )
            db.commit()
        finally:
            db.close()
        seed_plans()
        return

    os.makedirs(os.path.dirname(os.path.abspath(DB_PATH)), exist_ok=True)
    db = sqlite3.connect(DB_PATH)
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS schools (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            school_name TEXT NOT NULL,
            school_address TEXT,
            contact_name TEXT,
            contact_email TEXT,
            phone TEXT,
            academic_session TEXT,
            logo_url TEXT,
            setup_complete INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            school_id INTEGER NOT NULL,
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            full_name TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'admin',
            status TEXT NOT NULL DEFAULT 'active',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (school_id) REFERENCES schools(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS classes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            school_id INTEGER NOT NULL,
            name TEXT NOT NULL,
            level TEXT NOT NULL,
            arm TEXT,
            capacity INTEGER DEFAULT 0,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (school_id) REFERENCES schools(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS teachers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            school_id INTEGER NOT NULL,
            full_name TEXT NOT NULL,
            email TEXT,
            phone TEXT,
            qualification TEXT,
            max_weekly_workload INTEGER DEFAULT 0,
            max_daily_workload INTEGER DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'active',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (school_id) REFERENCES schools(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS subjects (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            school_id INTEGER NOT NULL,
            name TEXT NOT NULL,
            code TEXT,
            weekly_lessons INTEGER DEFAULT 0,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (school_id) REFERENCES schools(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS school_settings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            school_id INTEGER NOT NULL UNIQUE,
            country TEXT DEFAULT 'Nigeria',
            academic_session TEXT,
            working_days TEXT DEFAULT '["Mon","Tue","Wed","Thu","Fri"]',
            open_time TEXT DEFAULT '08:00',
            close_time TEXT DEFAULT '15:00',
            period_duration INTEGER DEFAULT 40,
            lunch_start TEXT DEFAULT '12:30',
            lunch_end TEXT DEFAULT '13:15',
            break_slots TEXT DEFAULT '[]',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (school_id) REFERENCES schools(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS class_subject_requirements (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            school_id INTEGER NOT NULL,
            class_id INTEGER NOT NULL,
            subject_id INTEGER NOT NULL,
            lessons_per_week INTEGER NOT NULL DEFAULT 1,
            teacher_id INTEGER,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(school_id, class_id, subject_id),
            FOREIGN KEY (school_id) REFERENCES schools(id) ON DELETE CASCADE,
            FOREIGN KEY (class_id) REFERENCES classes(id) ON DELETE CASCADE,
            FOREIGN KEY (subject_id) REFERENCES subjects(id) ON DELETE CASCADE,
            FOREIGN KEY (teacher_id) REFERENCES teachers(id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS teacher_subject_assignments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            school_id INTEGER NOT NULL,
            teacher_id INTEGER NOT NULL,
            subject_id INTEGER NOT NULL,
            class_id INTEGER,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(school_id, teacher_id, subject_id, class_id),
            FOREIGN KEY (school_id) REFERENCES schools(id) ON DELETE CASCADE,
            FOREIGN KEY (teacher_id) REFERENCES teachers(id) ON DELETE CASCADE,
            FOREIGN KEY (subject_id) REFERENCES subjects(id) ON DELETE CASCADE,
            FOREIGN KEY (class_id) REFERENCES classes(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS teacher_availability (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            school_id INTEGER NOT NULL,
            teacher_id INTEGER NOT NULL,
            day_of_week TEXT NOT NULL,
            start_time TEXT NOT NULL,
            end_time TEXT NOT NULL,
            is_available INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(school_id, teacher_id, day_of_week, start_time, end_time),
            FOREIGN KEY (school_id) REFERENCES schools(id) ON DELETE CASCADE,
            FOREIGN KEY (teacher_id) REFERENCES teachers(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS timetable_entries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            school_id INTEGER NOT NULL,
            class_id INTEGER NOT NULL,
            day_of_week TEXT NOT NULL,
            period_index INTEGER NOT NULL,
            subject_id INTEGER,
            teacher_id INTEGER,
            start_time TEXT,
            end_time TEXT,
            status TEXT NOT NULL DEFAULT 'scheduled',
            locked INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(school_id, class_id, day_of_week, period_index),
            FOREIGN KEY (school_id) REFERENCES schools(id) ON DELETE CASCADE,
            FOREIGN KEY (class_id) REFERENCES classes(id) ON DELETE CASCADE,
            FOREIGN KEY (subject_id) REFERENCES subjects(id) ON DELETE SET NULL,
            FOREIGN KEY (teacher_id) REFERENCES teachers(id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS plans (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT NOT NULL UNIQUE,
            name TEXT NOT NULL,
            description TEXT,
            monthly_price_ngn INTEGER NOT NULL,
            annual_price_ngn INTEGER NOT NULL,
            max_classes INTEGER,
            teacher_management INTEGER DEFAULT 0,
            excel_exports INTEGER DEFAULT 0,
            timetable_history INTEGER DEFAULT 0,
            is_active INTEGER DEFAULT 1,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS subscriptions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            school_id INTEGER NOT NULL,
            plan_code TEXT NOT NULL,
            billing_cycle TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'trial',
            start_date TEXT,
            end_date TEXT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (school_id) REFERENCES schools(id) ON DELETE CASCADE,
            FOREIGN KEY (plan_code) REFERENCES plans(code)
        );

        CREATE TABLE IF NOT EXISTS timetable_versions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            school_id INTEGER NOT NULL,
            version_label TEXT NOT NULL,
            generated_by INTEGER,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (school_id) REFERENCES schools(id) ON DELETE CASCADE,
            FOREIGN KEY (generated_by) REFERENCES users(id)
        );

        CREATE TABLE IF NOT EXISTS global_activities (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            school_id INTEGER,
            activity_type TEXT NOT NULL,
            description TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (school_id) REFERENCES schools(id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS payments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            school_id INTEGER NOT NULL,
            amount_minor INTEGER NOT NULL CHECK (amount_minor > 0),
            currency TEXT NOT NULL,
            note TEXT,
            recorded_by TEXT NOT NULL,
            received_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (school_id) REFERENCES schools(id) ON DELETE CASCADE
        );
        """
    )
    school_columns = {
        row[1] for row in db.execute("PRAGMA table_info(schools)").fetchall()
    }
    if "setup_complete" not in school_columns:
        db.execute(
            "ALTER TABLE schools ADD COLUMN setup_complete INTEGER NOT NULL DEFAULT 1"
        )
    db.commit()
    db.close()

    seed_plans()


def parse_working_days(raw_value):
    if not raw_value:
        return ["Mon", "Tue", "Wed", "Thu", "Fri"]
    if isinstance(raw_value, str):
        try:
            import json
            parsed = json.loads(raw_value)
            if isinstance(parsed, list):
                return parsed
        except Exception:
            pass
        return [day.strip() for day in raw_value.split(",") if day.strip()]
    if isinstance(raw_value, list):
        return raw_value
    return ["Mon", "Tue", "Wed", "Thu", "Fri"]


def get_school_setting(db, school_id):
    row = db.execute("SELECT * FROM school_settings WHERE school_id = ?", (school_id,)).fetchone()
    if row is None:
        db.execute(
            "INSERT INTO school_settings (school_id, country, academic_session, working_days, open_time, close_time, period_duration, lunch_start, lunch_end, break_slots) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                school_id,
                "Nigeria",
                None,
                json.dumps(["Mon", "Tue", "Wed", "Thu", "Fri"]),
                "08:00",
                "15:00",
                40,
                "12:30",
                "13:15",
                json.dumps([]),
            ),
        )
        db.commit()
        row = db.execute("SELECT * FROM school_settings WHERE school_id = ?", (school_id,)).fetchone()
    return row


def seed_plans():
    db = connect_database()
    now = datetime.utcnow().isoformat(timespec="seconds")
    rows = [
        (
            "starter",
            "STARTER",
            "Basic timetable generation for smaller schools.",
            0,
            30000,
            10,
            0,
            0,
            0,
            1,
            now,
        ),
        (
            "professional",
            "PROFESSIONAL",
            "Expanded teacher, class and export capabilities.",
            0,
            60000,
            999,
            1,
            1,
            1,
            1,
            now,
        ),
        (
            "premium",
            "PREMIUM",
            "Advanced scheduling and priority support for larger schools.",
            0,
            120000,
            999,
            1,
            1,
            1,
            1,
            now,
        ),
    ]

    db.executemany(
        """
        INSERT INTO plans (
            code, name, description, monthly_price_ngn, annual_price_ngn, max_classes,
            teacher_management, excel_exports, timetable_history, is_active, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(code) DO UPDATE SET
            name = excluded.name,
            description = excluded.description,
            monthly_price_ngn = excluded.monthly_price_ngn,
            annual_price_ngn = excluded.annual_price_ngn,
            max_classes = excluded.max_classes,
            teacher_management = excluded.teacher_management,
            excel_exports = excluded.excel_exports,
            timetable_history = excluded.timetable_history,
            is_active = excluded.is_active
        """,
        [(row[0], row[1], row[2], row[3], row[4], row[5], row[6], row[7], row[8], row[9], row[10]) for row in rows],
    )
    db.commit()
    db.close()


def require_auth():
    user_id = session.get("user_id")
    if not user_id:
        return None

    db = get_db()
    user = db.execute(
        "SELECT * FROM users WHERE id = ?",
        (user_id,),
    ).fetchone()

    if user is None:
        session.clear()
        return None

    return dict(user)


def has_active_subscription(db, school_id):
    subscription = db.execute(
        """
        SELECT status, end_date
        FROM subscriptions
        WHERE school_id = ?
        ORDER BY created_at DESC, id DESC
        LIMIT 1
        """,
        (school_id,),
    ).fetchone()
    if not subscription or subscription["status"] != "active":
        return False
    now = datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
    return not subscription["end_date"] or subscription["end_date"] > now


def require_school_access(required_role=None, require_subscription=False):
    user = require_auth()
    if not user:
        return None, (jsonify({"error": "Authentication required."}), 401)

    if user["status"] != "active":
        return None, (jsonify({"error": "This school account is blocked.", "blocked": True}), 403)

    if required_role is not None and user["role"] not in required_role:
        return None, (jsonify({"error": "You do not have permission to perform this action."}), 403)

    if require_subscription and not has_active_subscription(get_db(), user["school_id"]):
        return None, (jsonify({
            "error": "An active subscription is required to use timetable features.",
            "subscription_required": True,
        }), 403)

    return user, None


def require_builder():
    if not session.get("builder_admin"):
        return None, (jsonify({"error": "Builder access is not allowed."}), 403)
    return session.get("builder_email"), None


def public_user(user):
    return {
        "id": user["id"],
        "email": "" if user["email"].endswith("@anonymous.local") else user["email"],
        "role": user["role"],
    }


def row_to_dict(row):
    if row is None:
        return None
    return dict(row)


def record_global_activity(db, school_id, activity_type, description):
    db.execute(
        """
        INSERT INTO global_activities (school_id, activity_type, description)
        VALUES (?, ?, ?)
        """,
        (school_id, activity_type, description),
    )


@app.route("/api/health", methods=["GET"])
def health_check():
    get_db().execute("SELECT 1").fetchone()
    if uses_d1():
        database = "Cloudflare D1"
    elif uses_postgres():
        database = "Supabase PostgreSQL"
    else:
        database = DB_PATH
    return jsonify({"status": "ok", "database": database})


@app.route("/", methods=["GET"])
@app.route("/builder", methods=["GET"])
def serve_application():
    if CLOUDFLARE_WORKERS:
        from pyodide.ffi import run_sync

        assets = request.environ["workers.env"].ASSETS
        asset_response = run_sync(
            assets.fetch("https://assets.local/index.html")
        )
        return Response(
            run_sync(asset_response.bytes()),
            status=asset_response.status,
            headers=asset_response.headers,
        )
    return send_from_directory(BASE_DIR, "index.html")


@app.route("/api/auth/session", methods=["GET"])
def current_session():
    if session.get("builder_admin"):
        return jsonify({
            "authenticated": True,
            "user": {
                "id": "builder",
                "email": session.get("builder_email", ""),
                "role": "builder",
            },
            "builder_admin": True,
        })

    user = require_auth()
    if not user:
        return jsonify({"authenticated": False})
    if user["status"] != "active":
        return jsonify({"error": "This school account is blocked.", "blocked": True}), 403

    db = get_db()
    school = db.execute(
        "SELECT id, school_name, logo_url, setup_complete FROM schools WHERE id = ?",
        (user["school_id"],),
    ).fetchone()
    if school is None:
        session.clear()
        return jsonify({"error": "The school profile could not be found."}), 404

    subscription = db.execute(
        """
        SELECT plan_code, billing_cycle, status, start_date, end_date
        FROM subscriptions
        WHERE school_id = ?
        ORDER BY created_at DESC, id DESC
        LIMIT 1
        """,
        (user["school_id"],),
    ).fetchone()
    if subscription and subscription["status"] == "active" and subscription["end_date"]:
        if subscription["end_date"] <= datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"):
            subscription = dict(subscription)
            subscription["status"] = "expired"
    return jsonify({
        "authenticated": True,
        "user": public_user(user),
        "school": dict(school),
        "subscription": row_to_dict(subscription),
    })


@app.route("/api/auth/anonymous", methods=["POST"])
def create_anonymous_school():
    if session.get("builder_admin"):
        session.clear()
    existing_user = require_auth()
    if existing_user:
        if existing_user["status"] != "active":
            return jsonify({"error": "This school account is blocked.", "blocked": True}), 403
        return current_session()

    db = get_db()
    school_cursor = db.execute(
        "INSERT INTO schools (school_name, setup_complete) VALUES (?, 0)",
        ("New school",),
    )
    school_id = school_cursor.lastrowid
    email = f"anonymous-{uuid.uuid4().hex}@anonymous.local"
    # Anonymous schools never sign in with a password, so store an unusable hash.
    # This also avoids hashlib.scrypt, which Cloudflare Python Workers do not provide.
    password_hash = "!"
    user_cursor = db.execute(
        """
        INSERT INTO users (school_id, email, password_hash, full_name, role)
        VALUES (?, ?, ?, ?, 'admin')
        """,
        (school_id, email, password_hash, "School administrator"),
    )
    user = db.execute(
        "SELECT * FROM users WHERE id = ?",
        (user_cursor.lastrowid,),
    ).fetchone()
    record_global_activity(db, school_id, "account_created", "A new school account was created.")
    db.commit()
    session.clear()
    session.permanent = True
    session["user_id"] = user["id"]
    session["school_id"] = school_id
    return current_session()


@app.route("/api/auth/builder-login", methods=["POST"])
def builder_login():
    payload = request.get_json(silent=True) or {}
    email = (payload.get("email") or "").strip().lower()
    password = payload.get("password") or ""
    builder_email = str(get_runtime_setting("BUILDER_ADMIN_EMAIL", "")).strip().lower()
    builder_password = get_runtime_setting("BUILDER_ADMIN_PASSWORD", "")
    if not builder_email or not builder_password:
        return jsonify({
            "error": "Builder sign-in is not configured. Set BUILDER_ADMIN_EMAIL and BUILDER_ADMIN_PASSWORD before starting the server."
        }), 503
    if email != builder_email or not secrets.compare_digest(password, builder_password):
        return jsonify({"error": "Invalid builder email or password."}), 401

    session.clear()
    session.permanent = True
    session["builder_admin"] = True
    session["builder_email"] = builder_email
    return current_session()


@app.route("/api/auth/logout", methods=["POST"])
def logout():
    session.clear()
    return jsonify({"message": "Logged out."})


@app.route("/api/auth/register-school", methods=["POST"])
def register_school():
    payload = request.get_json(silent=True) or {}
    school_name = (payload.get("school_name") or "").strip()
    email = (payload.get("email") or "").strip().lower()
    password = payload.get("password") or ""
    full_name = (payload.get("full_name") or "").strip()

    if not school_name or not email or not password or not full_name:
        return jsonify({"error": "school_name, email, full_name and password are required."}), 400

    if len(password) < 8:
        return jsonify({"error": "Password must be at least 8 characters long."}), 400

    db = get_db()
    existing_user = db.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
    if existing_user:
        return jsonify({"error": "An account with this email already exists."}), 409

    cursor = db.execute(
        """
        INSERT INTO schools (school_name, school_address, contact_name, contact_email, phone, academic_session, logo_url)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            school_name,
            payload.get("school_address"),
            payload.get("contact_name"),
            payload.get("contact_email"),
            payload.get("phone"),
            payload.get("academic_session"),
            payload.get("logo_url"),
        ),
    )
    school_id = cursor.lastrowid

    user_row = db.execute(
        """
        INSERT INTO users (school_id, email, password_hash, full_name, role)
        VALUES (?, ?, ?, ?, 'admin')
        """,
        (school_id, email, generate_password_hash(password), full_name),
    )
    user_id = user_row.lastrowid

    db.commit()
    session.clear()
    session.permanent = True
    session.clear()
    session.permanent = True
    session["user_id"] = user_id
    session["school_id"] = school_id

    return jsonify(
        {
            "message": "School account created successfully.",
            "school_id": school_id,
            "user": {"id": user_id, "school_id": school_id, "email": email, "role": "admin"},
        }
    ), 201


@app.route("/api/auth/login", methods=["POST"])
def login():
    payload = request.get_json(silent=True) or {}
    email = (payload.get("email") or "").strip().lower()
    password = payload.get("password") or ""

    if not email or not password:
        return jsonify({"error": "email and password are required."}), 400

    db = get_db()
    user = db.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    if user is None or not check_password_hash(user["password_hash"], password):
        return jsonify({"error": "Invalid email or password."}), 401

    session.clear()
    session.permanent = True
    session["user_id"] = user["id"]
    session["school_id"] = user["school_id"]
    return jsonify({"message": "Login successful.", "user": {"id": user["id"], "school_id": user["school_id"], "email": user["email"], "role": user["role"]}})


@app.route("/api/me", methods=["GET"])
def me():
    user, error = require_school_access(require_subscription=True)
    if error:
        return error

    school = get_db().execute("SELECT * FROM schools WHERE id = ?", (user["school_id"],)).fetchone()
    return jsonify({"user": public_user(user), "school": row_to_dict(school)})


@app.route("/api/plans", methods=["GET"])
def list_plans():
    db = get_db()
    rows = db.execute("SELECT * FROM plans WHERE is_active = 1 ORDER BY id ASC").fetchall()
    return jsonify({"plans": [dict(row) for row in rows]})


@app.route("/api/admin/schools", methods=["GET"])
def builder_schools():
    _, error = require_builder()
    if error:
        return error

    db = get_db()
    schools = db.execute(
        """
        SELECT s.id, s.school_name, s.setup_complete, s.created_at, u.created_at AS account_created_at,
               u.status AS account_status
        FROM schools AS s
        JOIN users AS u ON u.school_id = s.id
        ORDER BY s.created_at DESC, s.id DESC
        """
    ).fetchall()
    subscriptions = db.execute(
        """
        SELECT id, school_id, billing_cycle, status, start_date, end_date, created_at
        FROM subscriptions
        ORDER BY created_at DESC, id DESC
        """
    ).fetchall()
    subscription_by_school = {}
    for subscription in subscriptions:
        subscription_by_school.setdefault(subscription["school_id"], dict(subscription))

    return jsonify({
        "schools": [
            {
                **dict(school),
                "is_blocked": school["account_status"] != "active",
                "subscription": subscription_by_school.get(school["id"]),
            }
            for school in schools
        ]
    })


@app.route("/api/admin/global-activities", methods=["GET"])
def builder_global_activities():
    _, error = require_builder()
    if error:
        return error

    try:
        limit = int(request.args.get("limit", "100"))
    except ValueError:
        return jsonify({"error": "limit must be an integer."}), 400
    limit = min(max(limit, 1), 200)

    rows = get_db().execute(
        """
        SELECT a.id, a.school_id, s.school_name, a.activity_type, a.description, a.created_at
        FROM global_activities AS a
        LEFT JOIN schools AS s ON s.id = a.school_id
        ORDER BY a.created_at DESC, a.id DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()
    return jsonify({"activities": [dict(row) for row in rows]})


@app.route("/api/admin/payments", methods=["GET"])
def builder_payments():
    _, error = require_builder()
    if error:
        return error

    try:
        limit = int(request.args.get("limit", "100"))
    except ValueError:
        return jsonify({"error": "limit must be an integer."}), 400
    limit = min(max(limit, 1), 200)

    db = get_db()
    totals = db.execute(
        """
        SELECT currency, COUNT(*) AS payment_count, SUM(amount_minor) AS total_amount_minor
        FROM payments
        GROUP BY currency
        ORDER BY currency
        """
    ).fetchall()
    school_totals = db.execute(
        """
        SELECT school_id, currency, COUNT(*) AS payment_count,
               SUM(amount_minor) AS total_amount_minor
        FROM payments
        GROUP BY school_id, currency
        ORDER BY school_id, currency
        """
    ).fetchall()
    payments = db.execute(
        """
        SELECT p.id, p.school_id, s.school_name, p.amount_minor, p.currency,
               p.note, p.recorded_by, p.received_at
        FROM payments AS p
        JOIN schools AS s ON s.id = p.school_id
        ORDER BY p.received_at DESC, p.id DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()
    return jsonify({
        "totals": [dict(row) for row in totals],
        "school_totals": [dict(row) for row in school_totals],
        "payments": [dict(row) for row in payments],
    })


@app.route("/api/admin/payments", methods=["POST"])
def record_builder_payment():
    builder_email, error = require_builder()
    if error:
        return error

    payload = request.get_json(silent=True) or {}
    try:
        school_id = int(payload.get("school_id"))
    except (TypeError, ValueError):
        return jsonify({"error": "Choose a valid school."}), 400
    currency = payload.get("currency")
    if not isinstance(currency, str) or currency not in {"USD", "NGN", "GHS", "KES", "ZAR", "GBP"}:
        return jsonify({"error": "Choose a supported payment currency."}), 400
    try:
        amount = Decimal(str(payload.get("amount")))
        if not amount.is_finite() or amount <= 0 or amount > Decimal("1000000000"):
            raise InvalidOperation
        rounded_amount = amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if amount != rounded_amount:
            return jsonify({"error": "Enter a payment amount with no more than two decimal places."}), 400
        amount_minor = int(rounded_amount * 100)
    except (InvalidOperation, ValueError):
        return jsonify({"error": "Enter a valid payment amount greater than zero."}), 400

    note = payload.get("note", "")
    if not isinstance(note, str) or len(note) > 240:
        return jsonify({"error": "Payment notes must be 240 characters or fewer."}), 400

    db = get_db()
    school = db.execute(
        "SELECT id, school_name FROM schools WHERE id = ?",
        (school_id,),
    ).fetchone()
    if school is None:
        return jsonify({"error": "School not found."}), 404

    payment = db.execute(
        """
        INSERT INTO payments (school_id, amount_minor, currency, note, recorded_by)
        VALUES (?, ?, ?, ?, ?)
        """,
        (school_id, amount_minor, currency, note.strip() or None, builder_email),
    )
    record_global_activity(
        db,
        school_id,
        "payment_recorded",
        f"Builder recorded a {currency} {amount:.2f} payment for {school['school_name']}.",
    )
    db.commit()
    return jsonify({
        "message": "Payment receipt recorded.",
        "payment_id": payment.lastrowid,
    }), 201


@app.route("/api/admin/schools/<int:school_id>", methods=["PATCH"])
def update_builder_school(school_id):
    _, error = require_builder()
    if error:
        return error

    payload = request.get_json(silent=True) or {}
    db = get_db()
    school = db.execute(
        "SELECT id FROM schools WHERE id = ?",
        (school_id,),
    ).fetchone()
    if school is None:
        return jsonify({"error": "School not found."}), 404

    if "is_blocked" in payload and not isinstance(payload["is_blocked"], bool):
        return jsonify({"error": "is_blocked must be true or false."}), 400
    status = payload.get("subscription_status")
    if status is not None and status not in {"active", "cancelled"}:
        return jsonify({"error": "Choose active or cancelled subscription status."}), 400
    subscription = None
    if status is not None:
        subscription = db.execute(
            """
            SELECT id, billing_cycle FROM subscriptions
            WHERE school_id = ? AND status IN ('pending', 'active')
            ORDER BY created_at DESC, id DESC
            LIMIT 1
            """,
            (school_id,),
        ).fetchone()
        if subscription is None:
            return jsonify({"error": "This school has no pending subscription request."}), 404

    if "is_blocked" in payload:
        blocked = payload["is_blocked"]
        db.execute(
            "UPDATE users SET status = ? WHERE school_id = ?",
            ("blocked" if blocked else "active", school_id),
        )
        school_name = db.execute(
            "SELECT school_name FROM schools WHERE id = ?",
            (school_id,),
        ).fetchone()["school_name"]
        record_global_activity(
            db,
            school_id,
            "school_blocked" if blocked else "school_restored",
            f"Builder {'blocked' if blocked else 'restored'} access for {school_name}.",
        )

    if status is not None:
        now = datetime.utcnow()
        end_date = (
            (now + timedelta(days=365 if subscription["billing_cycle"] == "yearly" else 30))
            .strftime("%Y-%m-%dT%H:%M:%SZ")
            if status == "active"
            else now.strftime("%Y-%m-%dT%H:%M:%SZ")
        )
        db.execute(
            """
            UPDATE subscriptions
            SET status = ?, start_date = ?, end_date = ?
            WHERE id = ?
            """,
            (status, now.strftime("%Y-%m-%dT%H:%M:%SZ"), end_date, subscription["id"]),
        )
        school_name = db.execute(
            "SELECT school_name FROM schools WHERE id = ?",
            (school_id,),
        ).fetchone()["school_name"]
        record_global_activity(
            db,
            school_id,
            "subscription_activated" if status == "active" else "subscription_ended",
            f"Builder {status if status == 'active' else 'ended'} the plan for {school_name}.",
        )

    db.commit()
    return jsonify({"message": "School access updated."})


@app.route("/api/subscriptions", methods=["GET"])
def list_subscriptions():
    user, error = require_school_access()
    if error:
        return error

    rows = get_db().execute(
        "SELECT * FROM subscriptions WHERE school_id = ? ORDER BY created_at DESC",
        (user["school_id"],),
    ).fetchall()
    return jsonify({"subscriptions": [dict(row) for row in rows]})


@app.route("/api/subscriptions", methods=["POST"])
def create_subscription():
    user, error = require_school_access(required_role={"admin"})
    if error:
        return error

    payload = request.get_json(silent=True) or {}
    billing_cycle = (payload.get("billing_cycle") or "").strip().lower()
    if billing_cycle not in {"monthly", "yearly"}:
        return jsonify({"error": "Choose a monthly or yearly plan."}), 400

    db = get_db()
    plan = db.execute(
        "SELECT * FROM plans WHERE code = 'starter' AND is_active = 1"
    ).fetchone()
    if plan is None:
        return jsonify({"error": "The school subscription plan is unavailable."}), 503

    existing_request = db.execute(
        """
        SELECT id, status, end_date FROM subscriptions
        WHERE school_id = ? AND status IN ('pending', 'active')
        ORDER BY created_at DESC, id DESC
        LIMIT 1
        """,
        (user["school_id"],),
    ).fetchone()
    now = datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
    if existing_request and (
        existing_request["status"] == "pending"
        or not existing_request["end_date"]
        or existing_request["end_date"] > now
    ):
        return jsonify({"error": "A subscription request is already active or awaiting review."}), 409

    start_date = now
    cursor = db.execute(
        """
        INSERT INTO subscriptions (school_id, plan_code, billing_cycle, status, start_date, end_date)
        VALUES (?, ?, ?, 'pending', ?, NULL)
        """,
        (user["school_id"], plan["code"], billing_cycle, start_date),
    )
    record_global_activity(
        db,
        user["school_id"],
        "subscription_requested",
        f"A school requested the {billing_cycle} plan.",
    )
    db.commit()

    return jsonify({
        "message": "Subscription request sent. The app builder will review it.",
        "subscription_id": cursor.lastrowid,
        "status": "pending",
    }), 201


@app.route("/api/schools/me", methods=["GET"])
def school_profile():
    user, error = require_school_access()
    if error:
        return error

    school = get_db().execute("SELECT * FROM schools WHERE id = ?", (user["school_id"],)).fetchone()
    return jsonify({"school": row_to_dict(school)})


@app.route("/api/schools/me", methods=["PUT"])
def update_school_profile():
    user, error = require_school_access(required_role={"admin"})
    if error:
        return error

    payload = request.get_json(silent=True) or {}
    school_name = (payload.get("school_name") or "").strip()
    if not school_name or len(school_name) > 120:
        return jsonify({"error": "Enter a school name between 1 and 120 characters."}), 400

    school_id = user["school_id"]
    db = get_db()
    existing = db.execute(
        "SELECT logo_url FROM schools WHERE id = ?",
        (school_id,),
    ).fetchone()
    logo_url = existing["logo_url"] if existing else None
    if "logo_data" in payload:
        logo_data = payload.get("logo_data")
        if not isinstance(logo_data, str):
            return jsonify({"error": "Choose a valid school logo."}), 400
        match = re.fullmatch(
            r"data:(image/(?:png|jpeg|webp));base64,([A-Za-z0-9+/]*={0,2})",
            logo_data,
        )
        if not match:
            return jsonify({"error": "Choose a PNG, JPG or WebP logo."}), 400
        try:
            image_bytes = base64.b64decode(match.group(2), validate=True)
        except (binascii.Error, ValueError):
            return jsonify({"error": "The school logo file is invalid."}), 400
        if not image_bytes or len(image_bytes) > 1_400_000:
            return jsonify({"error": "The school logo must be no larger than 1.4 MB."}), 400
        mime_type = match.group(1)
        valid_signature = (
            mime_type == "image/png" and image_bytes.startswith(b"\x89PNG\r\n\x1a\n")
            or mime_type == "image/jpeg" and image_bytes.startswith(b"\xff\xd8\xff")
            or mime_type == "image/webp"
            and len(image_bytes) >= 12
            and image_bytes.startswith(b"RIFF")
            and image_bytes[8:12] == b"WEBP"
        )
        if not valid_signature:
            return jsonify({"error": "The logo content does not match its image format."}), 400
        logo_url = logo_data
    if not logo_url:
        return jsonify({"error": "Choose a school logo to continue."}), 400

    db.execute(
        """
        UPDATE schools
        SET school_name = ?, school_address = ?, contact_name = ?, contact_email = ?, phone = ?, academic_session = ?, logo_url = ?, setup_complete = 1, updated_at = ?
        WHERE id = ?
        """,
        (
            school_name,
            payload.get("school_address"),
            payload.get("contact_name"),
            payload.get("contact_email"),
            payload.get("phone"),
            payload.get("academic_session"),
            logo_url,
            datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
            school_id,
        ),
    )
    record_global_activity(
        db,
        school_id,
        "profile_updated",
        f"School profile updated for {school_name}.",
    )
    db.commit()
    school = db.execute("SELECT * FROM schools WHERE id = ?", (school_id,)).fetchone()
    return jsonify({"message": "School profile updated.", "school": row_to_dict(school)})


@app.route("/api/classes", methods=["GET"])
def list_classes():
    user, error = require_school_access(require_subscription=True)
    if error:
        return error

    rows = get_db().execute(
        "SELECT * FROM classes WHERE school_id = ? ORDER BY level, name, arm",
        (user["school_id"],),
    ).fetchall()
    return jsonify({"classes": [dict(row) for row in rows]})


@app.route("/api/classes", methods=["POST"])
def create_class():
    user, error = require_school_access(required_role={"admin"}, require_subscription=True)
    if error:
        return error

    payload = request.get_json(silent=True) or {}
    name = (payload.get("name") or "").strip()
    level = (payload.get("level") or "").strip()
    if not name or not level:
        return jsonify({"error": "name and level are required."}), 400

    db = get_db()
    row = db.execute(
        """
        INSERT INTO classes (school_id, name, level, arm, capacity)
        VALUES (?, ?, ?, ?, ?)
        """,
        (user["school_id"], name, level, payload.get("arm"), payload.get("capacity") or 0),
    )
    db.commit()
    created = db.execute("SELECT * FROM classes WHERE id = ?", (row.lastrowid,)).fetchone()
    return jsonify({"message": "Class created.", "class": dict(created)}), 201


@app.route("/api/teachers", methods=["GET"])
def list_teachers():
    user, error = require_school_access(require_subscription=True)
    if error:
        return error

    rows = get_db().execute(
        "SELECT * FROM teachers WHERE school_id = ? ORDER BY full_name ASC",
        (user["school_id"],),
    ).fetchall()
    return jsonify({"teachers": [dict(row) for row in rows]})


@app.route("/api/teachers", methods=["POST"])
def create_teacher():
    user, error = require_school_access(required_role={"admin"}, require_subscription=True)
    if error:
        return error

    payload = request.get_json(silent=True) or {}
    full_name = (payload.get("full_name") or "").strip()
    if not full_name:
        return jsonify({"error": "full_name is required."}), 400

    db = get_db()
    row = db.execute(
        """
        INSERT INTO teachers (school_id, full_name, email, phone, qualification, max_weekly_workload, max_daily_workload)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            user["school_id"],
            full_name,
            payload.get("email"),
            payload.get("phone"),
            payload.get("qualification"),
            payload.get("max_weekly_workload") or 0,
            payload.get("max_daily_workload") or 0,
        ),
    )
    db.commit()
    created = db.execute("SELECT * FROM teachers WHERE id = ?", (row.lastrowid,)).fetchone()
    return jsonify({"message": "Teacher created.", "teacher": dict(created)}), 201


@app.route("/api/subjects", methods=["GET"])
def list_subjects():
    user, error = require_school_access(require_subscription=True)
    if error:
        return error

    rows = get_db().execute(
        "SELECT * FROM subjects WHERE school_id = ? ORDER BY name ASC",
        (user["school_id"],),
    ).fetchall()
    return jsonify({"subjects": [dict(row) for row in rows]})


@app.route("/api/subjects", methods=["POST"])
def create_subject():
    user, error = require_school_access(required_role={"admin"}, require_subscription=True)
    if error:
        return error

    payload = request.get_json(silent=True) or {}
    name = (payload.get("name") or "").strip()
    if not name:
        return jsonify({"error": "name is required."}), 400

    db = get_db()
    row = db.execute(
        """
        INSERT INTO subjects (school_id, name, code, weekly_lessons)
        VALUES (?, ?, ?, ?)
        """,
        (user["school_id"], name, payload.get("code"), payload.get("weekly_lessons") or 0),
    )
    db.commit()
    created = db.execute("SELECT * FROM subjects WHERE id = ?", (row.lastrowid,)).fetchone()
    return jsonify({"message": "Subject created.", "subject": dict(created)}), 201


@app.route("/api/school-settings", methods=["GET"])
def get_school_settings_route():
    user, error = require_school_access(require_subscription=True)
    if error:
        return error

    db = get_db()
    settings = get_school_setting(db, user["school_id"])
    payload = dict(settings)
    payload["working_days"] = parse_working_days(settings["working_days"])
    return jsonify({"settings": payload})


@app.route("/api/school-settings", methods=["PUT"])
def update_school_settings_route():
    user, error = require_school_access(required_role={"admin"}, require_subscription=True)
    if error:
        return error

    payload = request.get_json(silent=True) or {}
    db = get_db()
    settings = get_school_setting(db, user["school_id"])

    working_days = payload.get("working_days") or parse_working_days(settings["working_days"])
    if isinstance(working_days, str):
        working_days = parse_working_days(working_days)

    db.execute(
        """
        UPDATE school_settings
        SET country = ?, academic_session = ?, working_days = ?, open_time = ?, close_time = ?, period_duration = ?, lunch_start = ?, lunch_end = ?, break_slots = ?, updated_at = ?
        WHERE school_id = ?
        """,
        (
            payload.get("country") or settings["country"],
            payload.get("academic_session") or settings["academic_session"],
            json.dumps(working_days),
            payload.get("open_time") or settings["open_time"],
            payload.get("close_time") or settings["close_time"],
            payload.get("period_duration") or settings["period_duration"],
            payload.get("lunch_start") or settings["lunch_start"],
            payload.get("lunch_end") or settings["lunch_end"],
            json.dumps(payload.get("break_slots") or json.loads(settings["break_slots"]) if settings["break_slots"] else []),
            datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
            user["school_id"],
        ),
    )
    db.commit()
    updated = get_school_setting(db, user["school_id"])
    updated_payload = dict(updated)
    updated_payload["working_days"] = parse_working_days(updated["working_days"])
    return jsonify({"message": "School settings updated.", "settings": updated_payload})


@app.route("/api/class-subjects", methods=["GET"])
def list_class_subjects():
    user, error = require_school_access(require_subscription=True)
    if error:
        return error

    class_id = request.args.get("class_id", type=int)
    db = get_db()
    query = "SELECT * FROM class_subject_requirements WHERE school_id = ?"
    params = [user["school_id"]]
    if class_id is not None:
        query += " AND class_id = ?"
        params.append(class_id)

    rows = db.execute(query + " ORDER BY class_id, id", params).fetchall()
    return jsonify({"class_subjects": [dict(row) for row in rows]})


@app.route("/api/class-subjects", methods=["POST"])
def create_or_update_class_subject():
    user, error = require_school_access(required_role={"admin"}, require_subscription=True)
    if error:
        return error

    payload = request.get_json(silent=True) or {}
    class_id = payload.get("class_id")
    subject_id = payload.get("subject_id")
    lessons_per_week = payload.get("lessons_per_week") or 1

    if class_id is None or subject_id is None:
        return jsonify({"error": "class_id and subject_id are required."}), 400

    db = get_db()
    class_exists = db.execute("SELECT id FROM classes WHERE id = ? AND school_id = ?", (class_id, user["school_id"])).fetchone()
    subject_exists = db.execute("SELECT id FROM subjects WHERE id = ? AND school_id = ?", (subject_id, user["school_id"])).fetchone()
    if not class_exists or not subject_exists:
        return jsonify({"error": "Invalid class or subject for this school."}), 400

    db.execute(
        """
        INSERT INTO class_subject_requirements (school_id, class_id, subject_id, lessons_per_week, teacher_id)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(school_id, class_id, subject_id)
        DO UPDATE SET lessons_per_week = excluded.lessons_per_week, teacher_id = excluded.teacher_id
        """,
        (user["school_id"], class_id, subject_id, lessons_per_week, payload.get("teacher_id")),
    )
    db.commit()
    created = db.execute("SELECT * FROM class_subject_requirements WHERE school_id = ? AND class_id = ? AND subject_id = ?", (user["school_id"], class_id, subject_id)).fetchone()
    return jsonify({"message": "Class subject requirement saved.", "class_subject": dict(created)}), 201


@app.route("/api/teacher-subject-assignments", methods=["GET"])
def list_teacher_subject_assignments():
    user, error = require_school_access(require_subscription=True)
    if error:
        return error

    teacher_id = request.args.get("teacher_id", type=int)
    db = get_db()
    query = "SELECT * FROM teacher_subject_assignments WHERE school_id = ?"
    params = [user["school_id"]]
    if teacher_id is not None:
        query += " AND teacher_id = ?"
        params.append(teacher_id)
    rows = db.execute(query + " ORDER BY teacher_id, subject_id", params).fetchall()
    return jsonify({"assignments": [dict(row) for row in rows]})


@app.route("/api/teacher-subject-assignments", methods=["POST"])
def create_teacher_subject_assignment():
    user, error = require_school_access(required_role={"admin"}, require_subscription=True)
    if error:
        return error

    payload = request.get_json(silent=True) or {}
    teacher_id = payload.get("teacher_id")
    subject_id = payload.get("subject_id")
    class_id = payload.get("class_id")

    if teacher_id is None or subject_id is None:
        return jsonify({"error": "teacher_id and subject_id are required."}), 400

    db = get_db()
    teacher_ok = db.execute("SELECT id FROM teachers WHERE id = ? AND school_id = ?", (teacher_id, user["school_id"])).fetchone()
    subject_ok = db.execute("SELECT id FROM subjects WHERE id = ? AND school_id = ?", (subject_id, user["school_id"])).fetchone()
    if not teacher_ok or not subject_ok:
        return jsonify({"error": "Invalid teacher or subject for this school."}), 400

    if class_id is not None:
        class_ok = db.execute("SELECT id FROM classes WHERE id = ? AND school_id = ?", (class_id, user["school_id"])).fetchone()
        if not class_ok:
            return jsonify({"error": "Invalid class for this school."}), 400

    db.execute(
        """
        INSERT INTO teacher_subject_assignments (school_id, teacher_id, subject_id, class_id)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(school_id, teacher_id, subject_id, class_id)
        DO NOTHING
        """,
        (user["school_id"], teacher_id, subject_id, class_id),
    )
    db.commit()
    return jsonify({"message": "Teacher assignment saved."})


@app.route("/api/teacher-availability", methods=["GET"])
def list_teacher_availability():
    user, error = require_school_access(require_subscription=True)
    if error:
        return error

    teacher_id = request.args.get("teacher_id", type=int)
    db = get_db()
    query = "SELECT * FROM teacher_availability WHERE school_id = ?"
    params = [user["school_id"]]
    if teacher_id is not None:
        query += " AND teacher_id = ?"
        params.append(teacher_id)
    rows = db.execute(query + " ORDER BY teacher_id, day_of_week, start_time", params).fetchall()
    return jsonify({"availability": [dict(row) for row in rows]})


@app.route("/api/teacher-availability", methods=["POST"])
def create_teacher_availability():
    user, error = require_school_access(required_role={"admin"}, require_subscription=True)
    if error:
        return error

    payload = request.get_json(silent=True) or {}
    teacher_id = payload.get("teacher_id")
    if teacher_id is None:
        return jsonify({"error": "teacher_id is required."}), 400

    db = get_db()
    teacher_ok = db.execute("SELECT id FROM teachers WHERE id = ? AND school_id = ?", (teacher_id, user["school_id"])).fetchone()
    if not teacher_ok:
        return jsonify({"error": "Teacher not found for this school."}), 400

    day_of_week = (payload.get("day_of_week") or "Mon").strip()
    start_time = payload.get("start_time") or "08:00"
    end_time = payload.get("end_time") or "12:00"
    is_available = 1 if payload.get("is_available", True) else 0

    db.execute(
        """
        INSERT INTO teacher_availability (school_id, teacher_id, day_of_week, start_time, end_time, is_available)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(school_id, teacher_id, day_of_week, start_time, end_time)
        DO UPDATE SET is_available = excluded.is_available
        """,
        (user["school_id"], teacher_id, day_of_week, start_time, end_time, is_available),
    )
    db.commit()
    return jsonify({"message": "Teacher availability saved."})


def slot_times(open_time, close_time, period_duration, lunch_start, lunch_end):
    fmt = "%H:%M"
    start = datetime.strptime(open_time, fmt)
    end = datetime.strptime(close_time, fmt)
    period_delta = timedelta(minutes=int(period_duration))
    slots = []
    current = start
    while current + period_delta <= end:
        slot_end = current + period_delta
        slots.append((current.strftime(fmt), slot_end.strftime(fmt)))
        current = slot_end

    lunch_start_dt = datetime.strptime(lunch_start, fmt)
    lunch_end_dt = datetime.strptime(lunch_end, fmt)
    filtered = []
    for slot_start, slot_end in slots:
        s_dt = datetime.strptime(slot_start, fmt)
        e_dt = datetime.strptime(slot_end, fmt)
        if not (s_dt < lunch_end_dt and e_dt > lunch_start_dt):
            filtered.append((slot_start, slot_end))
    return filtered


@app.route("/api/timetable/generate", methods=["POST"])
def generate_timetable():
    user, error = require_school_access(required_role={"admin"}, require_subscription=True)
    if error:
        return error

    payload = request.get_json(silent=True) or {}
    class_id = payload.get("class_id")
    db = get_db()
    settings = get_school_setting(db, user["school_id"])
    working_days = parse_working_days(settings["working_days"])
    period_slots = slot_times(
        settings["open_time"],
        settings["close_time"],
        settings["period_duration"],
        settings["lunch_start"],
        settings["lunch_end"],
    )

    if class_id is None:
        class_rows = db.execute("SELECT * FROM classes WHERE school_id = ? ORDER BY id", (user["school_id"],)).fetchall()
    else:
        class_rows = db.execute("SELECT * FROM classes WHERE school_id = ? AND id = ?", (user["school_id"], class_id)).fetchall()

    if not class_rows:
        return jsonify({"error": "No classes found for this school."}), 404

    generated = []
    conflicts = []
    for class_row in class_rows:
        requirements = db.execute(
            "SELECT * FROM class_subject_requirements WHERE school_id = ? AND class_id = ? ORDER BY id",
            (user["school_id"], class_row["id"]),
        ).fetchall()

        if not requirements:
            continue

        occupied_teacher_slots = {}
        for day in working_days:
            for slot_index, (slot_start, slot_end) in enumerate(period_slots):
                teacher_key = (day, slot_index)
                occupied_teacher_slots[teacher_key] = set()

        for requirement in requirements:
            subject = db.execute("SELECT * FROM subjects WHERE id = ? AND school_id = ?", (requirement["subject_id"], user["school_id"])).fetchone()
            if not subject:
                continue

            assignments = db.execute(
                "SELECT * FROM teacher_subject_assignments WHERE school_id = ? AND subject_id = ? AND (class_id IS NULL OR class_id = ?)",
                (user["school_id"], requirement["subject_id"], class_row["id"]),
            ).fetchall()

            teacher_ids = [assignment["teacher_id"] for assignment in assignments]
            if requirement["teacher_id"] is not None:
                teacher_ids = [requirement["teacher_id"]]

            # schedule the required lesson count across the available working days
            lessons_scheduled = 0
            for day in working_days:
                if lessons_scheduled >= requirement["lessons_per_week"]:
                    break

                for slot_index, (slot_start, slot_end) in enumerate(period_slots):
                    if lessons_scheduled >= requirement["lessons_per_week"]:
                        break

                    existing = db.execute(
                        "SELECT id FROM timetable_entries WHERE school_id = ? AND class_id = ? AND day_of_week = ? AND period_index = ?",
                        (user["school_id"], class_row["id"], day, slot_index),
                    ).fetchone()
                    if existing:
                        continue

                    candidate_teachers = []
                    for teacher_id in teacher_ids:
                        teacher_availability = db.execute(
                            "SELECT * FROM teacher_availability WHERE school_id = ? AND teacher_id = ? AND day_of_week = ? AND is_available = 1",
                            (user["school_id"], teacher_id, day),
                        ).fetchall()
                        available = False
                        for row in teacher_availability:
                            if row["start_time"] <= slot_start and row["end_time"] >= slot_end:
                                available = True
                                break
                        if available:
                            candidate_teachers.append(teacher_id)

                    if not candidate_teachers:
                        conflicts.append({
                            "class_id": class_row["id"],
                            "day": day,
                            "slot": slot_index,
                            "subject_id": subject["id"],
                            "teacher_ids": teacher_ids,
                            "reason": "No compatible teacher assignment or availability slot found.",
                        })
                        continue

                    chosen_teacher = None
                    for teacher_id in candidate_teachers:
                        if teacher_id not in occupied_teacher_slots.get((day, slot_index), set()):
                            chosen_teacher = teacher_id
                            occupied_teacher_slots[(day, slot_index)].add(teacher_id)
                            break

                    if chosen_teacher is None:
                        conflicts.append({
                            "class_id": class_row["id"],
                            "day": day,
                            "slot": slot_index,
                            "subject_id": subject["id"],
                            "teacher_ids": candidate_teachers,
                            "reason": "Teacher already assigned to another class at this time.",
                        })
                        continue

                    insert_row = db.execute(
                        """
                        INSERT INTO timetable_entries (school_id, class_id, day_of_week, period_index, subject_id, teacher_id, start_time, end_time, status)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'scheduled')
                        """,
                        (user["school_id"], class_row["id"], day, slot_index, subject["id"], chosen_teacher, slot_start, slot_end),
                    )
                    db.commit()
                    lessons_scheduled += 1
                    generated.append({
                        "id": insert_row.lastrowid,
                        "class_id": class_row["id"],
                        "day_of_week": day,
                        "period_index": slot_index,
                        "subject_id": subject["id"],
                        "teacher_id": chosen_teacher,
                        "start_time": slot_start,
                        "end_time": slot_end,
                    })

    return jsonify({"generated": generated, "conflicts": conflicts, "total_generated": len(generated)})


@app.route("/api/timetable", methods=["GET"])
def list_timetable_entries():
    user, error = require_school_access(require_subscription=True)
    if error:
        return error

    class_id = request.args.get("class_id", type=int)
    db = get_db()
    query = "SELECT * FROM timetable_entries WHERE school_id = ?"
    params = [user["school_id"]]
    if class_id is not None:
        query += " AND class_id = ?"
        params.append(class_id)
    rows = db.execute(query + " ORDER BY day_of_week, period_index", params).fetchall()
    return jsonify({"timetable": [dict(row) for row in rows]})


@app.route("/api/timetable-versions", methods=["GET"])
def list_timetable_versions():
    user, error = require_school_access(require_subscription=True)
    if error:
        return error

    rows = get_db().execute(
        "SELECT * FROM timetable_versions WHERE school_id = ? ORDER BY created_at DESC",
        (user["school_id"],),
    ).fetchall()
    return jsonify({"versions": [dict(row) for row in rows]})


@app.route("/api/timetable-versions", methods=["POST"])
def create_timetable_version():
    user, error = require_school_access(required_role={"admin"}, require_subscription=True)
    if error:
        return error

    payload = request.get_json(silent=True) or {}
    version_label = (payload.get("version_label") or "").strip() or "Auto-generated"

    db = get_db()
    row = db.execute(
        "INSERT INTO timetable_versions (school_id, version_label, generated_by) VALUES (?, ?, ?)",
        (user["school_id"], version_label, user["id"]),
    )
    db.commit()
    created = db.execute("SELECT * FROM timetable_versions WHERE id = ?", (row.lastrowid,)).fetchone()
    return jsonify({"message": "Timetable version saved.", "version": dict(created)}), 201


@app.errorhandler(404)
def not_found(error):
    return jsonify({"error": "Not found."}), 404


@app.errorhandler(405)
def method_not_allowed(error):
    return jsonify({"error": "Method not allowed."}), 405


@app.errorhandler(413)
def request_too_large(error):
    return jsonify({"error": "The uploaded logo must be no larger than 1.4 MB."}), 413


if __name__ == "__main__":
    init_db()
    app.run(
        host=os.environ.get("HOST", "127.0.0.1"),
        port=int(os.environ.get("PORT", 5000)),
        debug=os.environ.get("FLASK_DEBUG") == "1",
    )
