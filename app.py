from flask import Flask, render_template, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps
import sqlite3
import os

app = Flask(__name__)
app.secret_key = 'pmssecretkey2024'

DATABASE = 'patient_monitor.db'


# ── Database helper ──────────────────────────────────────────────────────────

def get_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn


# ── Vitals rule engine ───────────────────────────────────────────────────────
# Simple threshold-based checks. Each reading is compared against normal
# clinical ranges; anything outside range produces a 'warning', anything far
# outside produces a 'critical' alert.

def evaluate_vitals(temperature, heart_rate, systolic_bp, diastolic_bp):
    """Return a list of (alert_type, severity, message) tuples for any
    vital sign that falls outside the normal range."""
    findings = []

    # Temperature (°C) — normal ~36.1–37.4
    if temperature >= 39.5 or temperature <= 35.0:
        findings.append(('Temperature', 'critical',
                          f'Temperature {temperature}°C is critically abnormal.'))
    elif temperature >= 37.5 or temperature < 36.1:
        findings.append(('Temperature', 'warning',
                          f'Temperature {temperature}°C is outside the normal range.'))

    # Heart rate (bpm) — normal 60–100
    if heart_rate >= 130 or heart_rate <= 40:
        findings.append(('Heart Rate', 'critical',
                          f'Heart rate {heart_rate} bpm is critically abnormal.'))
    elif heart_rate > 100 or heart_rate < 60:
        findings.append(('Heart Rate', 'warning',
                          f'Heart rate {heart_rate} bpm is outside the normal range.'))

    # Systolic BP (mmHg) — normal 90–120
    if systolic_bp >= 180 or systolic_bp < 80:
        findings.append(('Blood Pressure', 'critical',
                          f'Systolic BP {systolic_bp} mmHg is critically abnormal.'))
    elif systolic_bp > 140 or systolic_bp < 90:
        findings.append(('Blood Pressure', 'warning',
                          f'Systolic BP {systolic_bp} mmHg is outside the normal range.'))

    # Diastolic BP (mmHg) — normal 60–80
    if diastolic_bp >= 120 or diastolic_bp < 40:
        findings.append(('Blood Pressure', 'critical',
                          f'Diastolic BP {diastolic_bp} mmHg is critically abnormal.'))
    elif diastolic_bp > 90 or diastolic_bp < 60:
        findings.append(('Blood Pressure', 'warning',
                          f'Diastolic BP {diastolic_bp} mmHg is outside the normal range.'))

    return findings


def patient_status(conn, patient_id):
    """Highest-severity UNACKNOWLEDGED alert for a patient -> overall status."""
    row = conn.execute(
        """SELECT severity, COUNT(*) as n FROM alerts
           WHERE patient_id = ? AND is_acknowledged = 0
           GROUP BY severity""",
        (patient_id,)
    ).fetchall()
    severities = {r['severity'] for r in row}
    if 'critical' in severities:
        return 'critical'
    if 'warning' in severities:
        return 'warning'
    return 'normal'


def init_db():
    """Create tables and insert a default admin account on first run."""
    conn = get_db()
    c = conn.cursor()

    c.execute('''
        CREATE TABLE IF NOT EXISTS users (
            user_id    INTEGER PRIMARY KEY AUTOINCREMENT,
            username   TEXT    NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            full_name  TEXT    NOT NULL,
            role       TEXT    NOT NULL DEFAULT 'nurse',
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    c.execute('''
        CREATE TABLE IF NOT EXISTS patients (
            patient_id   INTEGER PRIMARY KEY AUTOINCREMENT,
            full_name    TEXT    NOT NULL,
            age          INTEGER NOT NULL,
            gender       TEXT    NOT NULL,
            ward         TEXT    NOT NULL,
            date_admitted DATE   NOT NULL,
            registered_by INTEGER NOT NULL,
            created_at   DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (registered_by) REFERENCES users(user_id)
        )
    ''')

    c.execute('''
        CREATE TABLE IF NOT EXISTS vitals_records (
            record_id    INTEGER PRIMARY KEY AUTOINCREMENT,
            patient_id   INTEGER NOT NULL,
            recorded_by  INTEGER NOT NULL,
            temperature  REAL    NOT NULL,
            heart_rate   INTEGER NOT NULL,
            systolic_bp  INTEGER NOT NULL,
            diastolic_bp INTEGER NOT NULL,
            timestamp    DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (patient_id)  REFERENCES patients(patient_id),
            FOREIGN KEY (recorded_by) REFERENCES users(user_id)
        )
    ''')

    c.execute('''
        CREATE TABLE IF NOT EXISTS alerts (
            alert_id       INTEGER PRIMARY KEY AUTOINCREMENT,
            record_id      INTEGER NOT NULL,
            patient_id     INTEGER NOT NULL,
            alert_type     TEXT    NOT NULL,
            severity       TEXT    NOT NULL,
            is_acknowledged INTEGER DEFAULT 0,
            created_at     DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (record_id)  REFERENCES vitals_records(record_id),
            FOREIGN KEY (patient_id) REFERENCES patients(patient_id)
        )
    ''')

    # Create default admin if no users exist yet
    c.execute("SELECT COUNT(*) FROM users")
    if c.fetchone()[0] == 0:
        c.execute(
            "INSERT INTO users (username, password_hash, full_name, role) VALUES (?, ?, ?, ?)",
            ('admin',
             generate_password_hash('admin123'),
             'System Administrator',
             'admin')
        )
        print("Default admin created  ->  username: admin  |  password: admin123")

    conn.commit()
    conn.close()


# ── Login required decorator ─────────────────────────────────────────────────

def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            flash('Please log in to access this page.', 'warning')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated


def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            flash('Please log in to access this page.', 'warning')
            return redirect(url_for('login'))
        if session.get('role') != 'admin':
            flash('You do not have permission to access that page.', 'danger')
            return redirect(url_for('dashboard'))
        return f(*args, **kwargs)
    return decorated


# ── Auth routes ──────────────────────────────────────────────────────────────

@app.route('/')
def index():
    if 'user_id' in session:
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))


@app.route('/login', methods=['GET', 'POST'])
def login():
    if 'user_id' in session:
        return redirect(url_for('dashboard'))

    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')

        if not username or not password:
            flash('Please enter both username and password.', 'danger')
            return render_template('login.html')

        conn = get_db()
        user = conn.execute(
            "SELECT * FROM users WHERE username = ?", (username,)
        ).fetchone()
        conn.close()

        if user and check_password_hash(user['password_hash'], password):
            session['user_id']   = user['user_id']
            session['username']  = user['username']
            session['full_name'] = user['full_name']
            session['role']      = user['role']
            flash(f"Welcome back, {user['full_name']}!", 'success')
            return redirect(url_for('dashboard'))
        else:
            flash('Incorrect username or password. Please try again.', 'danger')

    return render_template('login.html')


@app.route('/logout')
@login_required
def logout():
    name = session.get('full_name', 'User')
    session.clear()
    flash(f'You have been logged out, {name}. Goodbye!', 'info')
    return redirect(url_for('login'))


# ── User management (admin only) ─────────────────────────────────────────────

@app.route('/users')
@admin_required
def users():
    conn = get_db()
    all_users = conn.execute(
        "SELECT user_id, username, full_name, role, created_at FROM users ORDER BY created_at DESC"
    ).fetchall()
    conn.close()
    return render_template('users.html', users=all_users)


@app.route('/users/new', methods=['GET', 'POST'])
@admin_required
def new_user():
    if request.method == 'POST':
        username  = request.form.get('username', '').strip()
        full_name = request.form.get('full_name', '').strip()
        password  = request.form.get('password', '')
        role      = request.form.get('role', 'nurse')

        if not all([username, full_name, password]):
            flash('All fields are required.', 'danger')
            return render_template('new_user.html')

        conn = get_db()
        existing = conn.execute(
            "SELECT user_id FROM users WHERE username = ?", (username,)
        ).fetchone()

        if existing:
            conn.close()
            flash('That username is already taken. Please choose another.', 'danger')
            return render_template('new_user.html')

        conn.execute(
            "INSERT INTO users (username, password_hash, full_name, role) VALUES (?, ?, ?, ?)",
            (username, generate_password_hash(password), full_name, role)
        )
        conn.commit()
        conn.close()
        flash(f"Account for {full_name} created successfully.", 'success')
        return redirect(url_for('users'))

    return render_template('new_user.html')


# ── Patients ──────────────────────────────────────────────────────────────

@app.route('/patients')
@login_required
def patients():
    conn = get_db()
    rows = conn.execute(
        """SELECT p.*,
                  v.temperature, v.heart_rate, v.systolic_bp, v.diastolic_bp,
                  v.timestamp AS last_vitals_time
           FROM patients p
           LEFT JOIN vitals_records v
                  ON v.record_id = (
                       SELECT record_id FROM vitals_records
                       WHERE patient_id = p.patient_id
                       ORDER BY timestamp DESC LIMIT 1
                     )
           ORDER BY p.full_name"""
    ).fetchall()

    patient_list = []
    for r in rows:
        d = dict(r)
        d['status'] = patient_status(conn, r['patient_id'])
        patient_list.append(d)
    conn.close()
    return render_template('patients.html', patients=patient_list)


@app.route('/patients/new', methods=['GET', 'POST'])
@login_required
def new_patient():
    if request.method == 'POST':
        full_name = request.form.get('full_name', '').strip()
        age = request.form.get('age', '').strip()
        gender = request.form.get('gender', '').strip()
        ward = request.form.get('ward', '').strip()
        date_admitted = request.form.get('date_admitted', '').strip()

        if not all([full_name, age, gender, ward, date_admitted]):
            flash('All fields are required.', 'danger')
            return render_template('new_patient.html')

        try:
            age = int(age)
        except ValueError:
            flash('Age must be a number.', 'danger')
            return render_template('new_patient.html')

        conn = get_db()
        conn.execute(
            """INSERT INTO patients (full_name, age, gender, ward, date_admitted, registered_by)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (full_name, age, gender, ward, date_admitted, session['user_id'])
        )
        conn.commit()
        conn.close()
        flash(f'Patient {full_name} registered successfully.', 'success')
        return redirect(url_for('patients'))

    return render_template('new_patient.html')


@app.route('/patients/<int:patient_id>')
@login_required
def patient_detail(patient_id):
    conn = get_db()
    patient = conn.execute(
        "SELECT * FROM patients WHERE patient_id = ?", (patient_id,)
    ).fetchone()

    if patient is None:
        conn.close()
        flash('Patient not found.', 'danger')
        return redirect(url_for('patients'))

    vitals_history = conn.execute(
        """SELECT * FROM vitals_records
           WHERE patient_id = ? ORDER BY timestamp DESC""",
        (patient_id,)
    ).fetchall()

    alerts_history = conn.execute(
        """SELECT * FROM alerts
           WHERE patient_id = ? ORDER BY created_at DESC""",
        (patient_id,)
    ).fetchall()

    status = patient_status(conn, patient_id)
    conn.close()
    return render_template(
        'patient_detail.html',
        patient=patient,
        vitals_history=vitals_history,
        alerts_history=alerts_history,
        status=status
    )


@app.route('/patients/<int:patient_id>/vitals', methods=['POST'])
@login_required
def record_vitals(patient_id):
    conn = get_db()
    patient = conn.execute(
        "SELECT * FROM patients WHERE patient_id = ?", (patient_id,)
    ).fetchone()
    if patient is None:
        conn.close()
        flash('Patient not found.', 'danger')
        return redirect(url_for('patients'))

    try:
        temperature = float(request.form.get('temperature', ''))
        heart_rate = int(request.form.get('heart_rate', ''))
        systolic_bp = int(request.form.get('systolic_bp', ''))
        diastolic_bp = int(request.form.get('diastolic_bp', ''))
    except ValueError:
        conn.close()
        flash('Please enter valid numeric values for all vitals.', 'danger')
        return redirect(url_for('patient_detail', patient_id=patient_id))

    cur = conn.execute(
        """INSERT INTO vitals_records
               (patient_id, recorded_by, temperature, heart_rate, systolic_bp, diastolic_bp)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (patient_id, session['user_id'], temperature, heart_rate, systolic_bp, diastolic_bp)
    )
    record_id = cur.lastrowid

    findings = evaluate_vitals(temperature, heart_rate, systolic_bp, diastolic_bp)
    for alert_type, severity, message in findings:
        conn.execute(
            """INSERT INTO alerts (record_id, patient_id, alert_type, severity)
               VALUES (?, ?, ?, ?)""",
            (record_id, patient_id, f'{alert_type}: {message}', severity)
        )

    conn.commit()
    conn.close()

    if findings:
        worst = 'critical' if any(f[1] == 'critical' for f in findings) else 'warning'
        flash(
            f"Vitals recorded. {len(findings)} abnormal reading(s) detected "
            f"({worst.upper()}) — alert(s) raised for {patient['full_name']}.",
            'danger' if worst == 'critical' else 'warning'
        )
    else:
        flash(f"Vitals recorded for {patient['full_name']}. All readings normal.", 'success')

    return redirect(url_for('patient_detail', patient_id=patient_id))


# ── Alerts ────────────────────────────────────────────────────────────────

@app.route('/alerts')
@login_required
def alerts_page():
    conn = get_db()
    status_filter = request.args.get('status', 'active')

    query = """SELECT a.*, p.full_name AS patient_name, p.ward
               FROM alerts a
               JOIN patients p ON p.patient_id = a.patient_id"""
    if status_filter == 'active':
        query += " WHERE a.is_acknowledged = 0"
    query += " ORDER BY a.is_acknowledged ASC, a.created_at DESC"

    all_alerts = conn.execute(query).fetchall()
    conn.close()
    return render_template('alerts.html', alerts=all_alerts, status_filter=status_filter)


@app.route('/alerts/<int:alert_id>/acknowledge', methods=['POST'])
@login_required
def acknowledge_alert(alert_id):
    conn = get_db()
    conn.execute(
        "UPDATE alerts SET is_acknowledged = 1 WHERE alert_id = ?", (alert_id,)
    )
    conn.commit()
    conn.close()
    flash('Alert acknowledged.', 'success')
    return redirect(request.referrer or url_for('alerts_page'))


# ── Dashboard ─────────────────────────────────────────────────────────────

@app.route('/dashboard')
@login_required
def dashboard():
    conn = get_db()

    total_patients = conn.execute("SELECT COUNT(*) FROM patients").fetchone()[0]
    active_critical = conn.execute(
        "SELECT COUNT(*) FROM alerts WHERE is_acknowledged = 0 AND severity = 'critical'"
    ).fetchone()[0]
    active_warning = conn.execute(
        "SELECT COUNT(*) FROM alerts WHERE is_acknowledged = 0 AND severity = 'warning'"
    ).fetchone()[0]
    readings_today = conn.execute(
        "SELECT COUNT(*) FROM vitals_records WHERE DATE(timestamp) = DATE('now')"
    ).fetchone()[0]

    recent_alerts = conn.execute(
        """SELECT a.*, p.full_name AS patient_name, p.ward
           FROM alerts a
           JOIN patients p ON p.patient_id = a.patient_id
           WHERE a.is_acknowledged = 0
           ORDER BY CASE a.severity WHEN 'critical' THEN 0 ELSE 1 END, a.created_at DESC
           LIMIT 8"""
    ).fetchall()

    rows = conn.execute(
        """SELECT p.*,
                  v.temperature, v.heart_rate, v.systolic_bp, v.diastolic_bp,
                  v.timestamp AS last_vitals_time
           FROM patients p
           LEFT JOIN vitals_records v
                  ON v.record_id = (
                       SELECT record_id FROM vitals_records
                       WHERE patient_id = p.patient_id
                       ORDER BY timestamp DESC LIMIT 1
                     )
           ORDER BY p.full_name"""
    ).fetchall()

    patient_list = []
    for r in rows:
        d = dict(r)
        d['status'] = patient_status(conn, r['patient_id'])
        patient_list.append(d)

    conn.close()
    return render_template(
        'dashboard.html',
        total_patients=total_patients,
        active_critical=active_critical,
        active_warning=active_warning,
        readings_today=readings_today,
        recent_alerts=recent_alerts,
        patients=patient_list
    )


# ── Run ──────────────────────────────────────────────────────────────────────

if __name__ == '__main__':
    init_db()
    app.run(debug=True, host='0.0.0.0', port=5000)
