import json
import os
import sqlite3
from datetime import datetime, timedelta
from functools import wraps

from flask import Flask, g, jsonify, request, session
from werkzeug.security import check_password_hash, generate_password_hash

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "school_saas.db")

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "change-me-in-production")
app.config["JSON_SORT_KEYS"] = False


def get_db():
    db = getattr(g, "_database", None)
    if db is None:
        db = sqlite3.connect(DB_PATH)
        db.row_factory = sqlite3.Row
        g._database = db
    return db


@app.teardown_appcontext
def close_db(exception):
    db = g.pop("_database", None)
    if db is not None:
        db.close()


def init_db():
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
        """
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
    db = sqlite3.connect(DB_PATH)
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

    db.execute("DELETE FROM plans")
    db.executemany(
        """
        INSERT INTO plans (
            code, name, description, monthly_price_ngn, annual_price_ngn, max_classes,
            teacher_management, excel_exports, timetable_history, is_active, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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


def require_school_access(required_role=None):
    user = require_auth()
    if not user:
        return None, (jsonify({"error": "Authentication required."}), 401)

    if required_role is not None and user["role"] not in required_role:
        return None, (jsonify({"error": "You do not have permission to perform this action."}), 403)

    return user, None


def row_to_dict(row):
    if row is None:
        return None
    return dict(row)


@app.route("/api/health", methods=["GET"])
def health_check():
    return jsonify({"status": "ok", "database": DB_PATH})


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

    session["user_id"] = user["id"]
    session["school_id"] = user["school_id"]
    return jsonify({"message": "Login successful.", "user": {"id": user["id"], "school_id": user["school_id"], "email": user["email"], "role": user["role"]}})


@app.route("/api/auth/logout", methods=["POST"])
def logout():
    session.clear()
    return jsonify({"message": "Logged out."})


@app.route("/api/me", methods=["GET"])
def me():
    user, error = require_school_access()
    if error:
        return error

    school = get_db().execute("SELECT * FROM schools WHERE id = ?", (user["school_id"],)).fetchone()
    return jsonify({"user": {"id": user["id"], "email": user["email"], "role": user["role"]}, "school": row_to_dict(school)})


@app.route("/api/plans", methods=["GET"])
def list_plans():
    db = get_db()
    rows = db.execute("SELECT * FROM plans WHERE is_active = 1 ORDER BY id ASC").fetchall()
    return jsonify({"plans": [dict(row) for row in rows]})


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
    plan_code = (payload.get("plan_code") or "").strip().lower()
    billing_cycle = (payload.get("billing_cycle") or "annual").strip().lower()

    if not plan_code:
        return jsonify({"error": "plan_code is required."}), 400

    db = get_db()
    plan = db.execute("SELECT * FROM plans WHERE code = ? AND is_active = 1", (plan_code,)).fetchone()
    if plan is None:
        return jsonify({"error": "Unknown or inactive plan."}), 404

    start_date = datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
    end_date = None
    if billing_cycle == "annual":
        end_date = datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")

    cursor = db.execute(
        """
        INSERT INTO subscriptions (school_id, plan_code, billing_cycle, status, start_date, end_date)
        VALUES (?, ?, ?, 'active', ?, ?)
        """,
        (user["school_id"], plan["code"], billing_cycle, start_date, end_date),
    )
    db.commit()

    return jsonify({"message": "Subscription activated for this school.", "subscription_id": cursor.lastrowid}), 201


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
    school_id = user["school_id"]
    db = get_db()
    db.execute(
        """
        UPDATE schools
        SET school_name = ?, school_address = ?, contact_name = ?, contact_email = ?, phone = ?, academic_session = ?, logo_url = ?, updated_at = CURRENT_TIMESTAMP
        WHERE id = ?
        """,
        (
            payload.get("school_name"),
            payload.get("school_address"),
            payload.get("contact_name"),
            payload.get("contact_email"),
            payload.get("phone"),
            payload.get("academic_session"),
            payload.get("logo_url"),
            school_id,
        ),
    )
    db.commit()
    school = db.execute("SELECT * FROM schools WHERE id = ?", (school_id,)).fetchone()
    return jsonify({"message": "School profile updated.", "school": row_to_dict(school)})


@app.route("/api/classes", methods=["GET"])
def list_classes():
    user, error = require_school_access()
    if error:
        return error

    rows = get_db().execute(
        "SELECT * FROM classes WHERE school_id = ? ORDER BY level, name, arm",
        (user["school_id"],),
    ).fetchall()
    return jsonify({"classes": [dict(row) for row in rows]})


@app.route("/api/classes", methods=["POST"])
def create_class():
    user, error = require_school_access(required_role={"admin"})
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
    user, error = require_school_access()
    if error:
        return error

    rows = get_db().execute(
        "SELECT * FROM teachers WHERE school_id = ? ORDER BY full_name ASC",
        (user["school_id"],),
    ).fetchall()
    return jsonify({"teachers": [dict(row) for row in rows]})


@app.route("/api/teachers", methods=["POST"])
def create_teacher():
    user, error = require_school_access(required_role={"admin"})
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
    user, error = require_school_access()
    if error:
        return error

    rows = get_db().execute(
        "SELECT * FROM subjects WHERE school_id = ? ORDER BY name ASC",
        (user["school_id"],),
    ).fetchall()
    return jsonify({"subjects": [dict(row) for row in rows]})


@app.route("/api/subjects", methods=["POST"])
def create_subject():
    user, error = require_school_access(required_role={"admin"})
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
    user, error = require_school_access()
    if error:
        return error

    db = get_db()
    settings = get_school_setting(db, user["school_id"])
    payload = dict(settings)
    payload["working_days"] = parse_working_days(settings["working_days"])
    return jsonify({"settings": payload})


@app.route("/api/school-settings", methods=["PUT"])
def update_school_settings_route():
    user, error = require_school_access(required_role={"admin"})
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
        SET country = ?, academic_session = ?, working_days = ?, open_time = ?, close_time = ?, period_duration = ?, lunch_start = ?, lunch_end = ?, break_slots = ?, updated_at = CURRENT_TIMESTAMP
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
    user, error = require_school_access()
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
    user, error = require_school_access(required_role={"admin"})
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
    user, error = require_school_access()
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
    user, error = require_school_access(required_role={"admin"})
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
    user, error = require_school_access()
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
    user, error = require_school_access(required_role={"admin"})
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
    user, error = require_school_access(required_role={"admin"})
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
    user, error = require_school_access()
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
    user, error = require_school_access()
    if error:
        return error

    rows = get_db().execute(
        "SELECT * FROM timetable_versions WHERE school_id = ? ORDER BY created_at DESC",
        (user["school_id"],),
    ).fetchall()
    return jsonify({"versions": [dict(row) for row in rows]})


@app.route("/api/timetable-versions", methods=["POST"])
def create_timetable_version():
    user, error = require_school_access(required_role={"admin"})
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


if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=True)
