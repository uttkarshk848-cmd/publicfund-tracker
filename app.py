from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, flash, session
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
import sqlite3
from pathlib import Path
from datetime import datetime

app = Flask(__name__)
app.secret_key = "change-this-secret-key"
DB_PATH = Path(__file__).with_name("fund_tracker.db")
UPLOAD_FOLDER = Path(__file__).with_name("static") / "uploads"
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp"}


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    UPLOAD_FOLDER.mkdir(parents=True, exist_ok=True)
    conn = get_db()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('citizen', 'official', 'admin'))
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS projects (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            department TEXT NOT NULL,
            location TEXT NOT NULL,
            sanctioned REAL NOT NULL,
            released REAL NOT NULL,
            expenditure REAL NOT NULL,
            progress REAL NOT NULL,
            updated_at TEXT NOT NULL
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS project_updates (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_id INTEGER NOT NULL,
            updated_by TEXT NOT NULL,
            released REAL NOT NULL,
            expenditure REAL NOT NULL,
            progress REAL NOT NULL,
            note TEXT,
            created_at TEXT NOT NULL,
            FOREIGN KEY(project_id) REFERENCES projects(id)
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS complaints (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_id INTEGER NOT NULL,
            citizen_name TEXT,
            description TEXT NOT NULL,
            location TEXT NOT NULL,
            photo_name TEXT,
            status TEXT NOT NULL DEFAULT 'Submitted',
            created_at TEXT NOT NULL,
            FOREIGN KEY(project_id) REFERENCES projects(id)
        )
    """)

    user_count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    if user_count == 0:
        default_users = [
            ("citizen1", generate_password_hash("citizen123"), "citizen"),
            ("official1", generate_password_hash("official123"), "official"),
            ("admin1", generate_password_hash("admin123"), "admin"),
        ]
        conn.executemany(
            "INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)",
            default_users,
        )

    count = conn.execute("SELECT COUNT(*) FROM projects").fetchone()[0]
    if count == 0:
        now_date = datetime.now().strftime("%d %b %Y")
        now_ts = datetime.now().strftime("%d %b %Y, %I:%M %p")
        sample_projects = [
            ("Road Construction", "Public Works Department", "Bhubaneswar", 5000000, 4500000, 4000000, 30),
            ("School Renovation", "Education Department", "Cuttack", 3000000, 2500000, 900000, 65),
            ("Drainage Construction", "Municipal Corporation", "Puri", 2500000, 2000000, 700000, 55),
            ("Drinking Water Project", "Water Resources", "Sambalpur", 4000000, 3500000, 2800000, 75),
            ("Rural Road Development", "Rural Development", "Khordha", 6000000, 5000000, 1500000, 25),
        ]
        for p in sample_projects:
            cur = conn.execute("""
                INSERT INTO projects
                (name, department, location, sanctioned, released, expenditure, progress, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (*p, now_date))
            conn.execute("""
                INSERT INTO project_updates
                (project_id, updated_by, released, expenditure, progress, note, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (cur.lastrowid, "system_seed", p[4], p[5], p[6], "Initial project record", now_ts))
    conn.commit()
    conn.close()


@app.context_processor
def inject_user():
    return {
        "current_user": session.get("username"),
        "current_role": session.get("role"),
    }


def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if "user_id" not in session:
            flash("Please log in first to access this action.", "error")
            return redirect(url_for("login", next=request.path))
        return f(*args, **kwargs)
    return decorated


def role_required(*allowed_roles):
    def decorator(f):
        @wraps(f)
        @login_required
        def decorated(*args, **kwargs):
            if session.get("role") not in allowed_roles:
                flash("You do not have permission for this action.", "error")
                return redirect(url_for("index"))
            return f(*args, **kwargs)
        return decorated
    return decorator


def evaluate_anomaly(project):
    spent_pct = (project["expenditure"] / project["sanctioned"] * 100) if project["sanctioned"] else 0.0
    gap = spent_pct - project["progress"]

    if gap > 30:
        alert_level = "High priority"
        status = "Needs verification"
    elif gap >= 15:
        alert_level = "Warning"
        status = "Monitor closely"
    elif project["progress"] >= 100:
        alert_level = "Normal"
        status = "Completed"
    else:
        alert_level = "Normal"
        status = "On track"

    return {
        "status": status,
        "alert_level": alert_level,
        "spent_pct": round(spent_pct, 1),
        "gap": round(gap, 1),
    }


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        conn = get_db()
        user = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        conn.close()

        if user and check_password_hash(user["password_hash"], password):
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            session["role"] = user["role"]
            flash(f"Logged in as {user['username']} ({user['role']}).", "success")
            next_url = request.args.get("next")
            if next_url and next_url.startswith("/"):
                return redirect(next_url)
            return redirect(url_for("index"))

        flash("Invalid username or password.", "error")

    return render_template("login.html")


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("index"))


@app.route("/")
def index():
    conn = get_db()
    projects = conn.execute("SELECT * FROM projects ORDER BY id DESC").fetchall()
    complaints = conn.execute("""
        SELECT complaints.*, projects.name AS project_name
        FROM complaints JOIN projects ON complaints.project_id = projects.id
        ORDER BY complaints.id DESC LIMIT 8
    """).fetchall()
    conn.close()

    project_rows = []
    total_sanctioned = total_released = total_spent = 0
    flagged = warnings = 0
    for p in projects:
        info = evaluate_anomaly(p)
        row = dict(p)
        row.update(
            status=info["status"],
            alert_level=info["alert_level"],
            spent_pct=info["spent_pct"],
            gap=info["gap"],
            balance=max(p["released"] - p["expenditure"], 0),
        )
        project_rows.append(row)
        total_sanctioned += p["sanctioned"]
        total_released += p["released"]
        total_spent += p["expenditure"]
        if info["alert_level"] == "High priority":
            flagged += 1
        elif info["alert_level"] == "Warning":
            warnings += 1

    stats = {
        "projects": len(project_rows),
        "sanctioned": total_sanctioned,
        "released": total_released,
        "spent": total_spent,
        "flagged": flagged,
        "warnings": warnings,
        "complaints": len(complaints),
    }
    return render_template("index.html", projects=project_rows, stats=stats, complaints=complaints)


@app.route("/add-project", methods=["POST"])
@role_required("official", "admin")
def add_project():
    try:
        name = request.form["name"].strip()
        department = request.form["department"].strip()
        location = request.form["location"].strip()
        sanctioned = float(request.form["sanctioned"])
        released = float(request.form["released"])
        expenditure = float(request.form["expenditure"])
        progress = float(request.form["progress"])

        if not all([name, department, location]):
            raise ValueError("Please fill all project text fields.")
        if sanctioned <= 0 or min(released, expenditure, progress) < 0:
            raise ValueError("Amounts and progress cannot be negative; sanctioned amount must be positive.")
        if released > sanctioned or expenditure > released or progress > 100:
            raise ValueError("Check values: released <= sanctioned, expenditure <= released, and progress <= 100.")

        now_date = datetime.now().strftime("%d %b %Y")
        now_ts = datetime.now().strftime("%d %b %Y, %I:%M %p")
        actor = session.get("username", "official")

        conn = get_db()
        cur = conn.execute("""
            INSERT INTO projects
            (name, department, location, sanctioned, released, expenditure, progress, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (name, department, location, sanctioned, released, expenditure, progress, now_date))
        conn.execute("""
            INSERT INTO project_updates
            (project_id, updated_by, released, expenditure, progress, note, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (cur.lastrowid, actor, released, expenditure, progress, "Project created", now_ts))
        conn.commit()
        conn.close()
        flash("Project added successfully.", "success")
    except (ValueError, KeyError):
        flash("Could not add project. Check all entered values.", "error")
    return redirect(url_for("index"))


@app.route("/project/<int:project_id>/update", methods=["POST"])
@role_required("official", "admin")
def update_project(project_id):
    try:
        conn = get_db()
        project = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        if not project:
            conn.close()
            return "Project not found", 404

        released = float(request.form["released"])
        expenditure = float(request.form["expenditure"])
        progress = float(request.form["progress"])
        note = request.form.get("note", "").strip() or "Financial and progress update"

        if min(released, expenditure, progress) < 0:
            conn.close()
            raise ValueError("Amounts and progress cannot be negative.")
        if released > project["sanctioned"] or expenditure > released or progress > 100:
            conn.close()
            raise ValueError("Check values: released <= sanctioned, expenditure <= released, and progress <= 100.")

        now_date = datetime.now().strftime("%d %b %Y")
        now_ts = datetime.now().strftime("%d %b %Y, %I:%M %p")
        actor = session.get("username", "official")

        conn.execute("""
            UPDATE projects
            SET released = ?, expenditure = ?, progress = ?, updated_at = ?
            WHERE id = ?
        """, (released, expenditure, progress, now_date, project_id))

        conn.execute("""
            INSERT INTO project_updates
            (project_id, updated_by, released, expenditure, progress, note, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (project_id, actor, released, expenditure, progress, note, now_ts))

        conn.commit()
        conn.close()
        flash("Project updated and logged in audit history.", "success")
    except ValueError as err:
        flash(str(err), "error")
    except KeyError:
        flash("Could not update project. Please check all fields.", "error")
    return redirect(url_for("project_detail", project_id=project_id))


@app.route("/complaint", methods=["POST"])
def complaint():
    try:
        project_id = int(request.form["project_id"])
        citizen_name = request.form.get("citizen_name", "").strip()
        if not citizen_name and session.get("username"):
            citizen_name = session["username"]
        description = request.form["description"].strip()
        location = request.form["complaint_location"].strip()
        photo = request.files.get("photo")
        photo_name = None

        if not description or not location:
            raise ValueError("Description and location are required.")

        if photo and photo.filename:
            if not allowed_file(photo.filename):
                raise ValueError("Only PNG, JPG, JPEG, GIF, or WEBP images are allowed.")
            UPLOAD_FOLDER.mkdir(parents=True, exist_ok=True)
            safe_name = secure_filename(photo.filename)
            timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
            photo_name = f"{timestamp}_{safe_name}"
            photo.save(UPLOAD_FOLDER / photo_name)

        conn = get_db()
        exists = conn.execute("SELECT id FROM projects WHERE id = ?", (project_id,)).fetchone()
        if not exists:
            conn.close()
            raise ValueError("Selected project does not exist.")
        conn.execute("""
            INSERT INTO complaints
            (project_id, citizen_name, description, location, photo_name, status, created_at)
            VALUES (?, ?, ?, ?, ?, 'Submitted', ?)
        """, (project_id, citizen_name or "Anonymous", description, location,
              photo_name, datetime.now().strftime("%d %b %Y, %I:%M %p")))
        conn.commit()
        conn.close()
        flash("Your report has been submitted. Thank you for helping monitor public projects.", "success")
    except ValueError as err:
        flash(str(err), "error")
    except KeyError:
        flash("Could not submit report. Please check the required fields.", "error")
    return redirect(url_for("index") + "#citizen-report")


@app.route("/complaint-status/<int:complaint_id>", methods=["POST"])
@role_required("admin")
def update_complaint_status(complaint_id):
    status = request.form.get("status")
    if status in ["Submitted", "Under Review", "Resolved"]:
        conn = get_db()
        conn.execute("UPDATE complaints SET status = ? WHERE id = ?", (status, complaint_id))
        conn.commit()
        conn.close()
        flash("Complaint status updated.", "success")
    return redirect(url_for("index") + "#complaints")


@app.route("/project/<int:project_id>")
def project_detail(project_id):
    conn = get_db()
    project = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
    if not project:
        conn.close()
        return "Project not found", 404
    updates = conn.execute("""
        SELECT * FROM project_updates
        WHERE project_id = ?
        ORDER BY id DESC
    """, (project_id,)).fetchall()
    conn.close()

    info = evaluate_anomaly(project)
    return render_template(
        "project.html",
        project=project,
        updates=updates,
        status=info["status"],
        alert_level=info["alert_level"],
        spent_pct=info["spent_pct"],
        gap=info["gap"],
        balance=max(project["released"] - project["expenditure"], 0),
    )


if __name__ == "__main__":
    init_db()
    app.run(debug=True)