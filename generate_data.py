"""
generate_data.py — Simulated vitals data generator
Patient Monitoring System | Mathare North Health Centre

Populates the database with sample patients and a history of vitals
readings (mostly normal, with a realistic sprinkling of abnormal
readings) so the dashboard, alerts, and patient history pages can be
demonstrated without manually typing in dozens of readings.

USAGE
-----
Run from inside the patient_monitor folder (same place as app.py):

    python generate_data.py                 # add sample patients + 24h of history
    python generate_data.py --readings 12    # 12 readings per patient instead of default
    python generate_data.py --hours 48       # spread readings over 48 hours instead of 24
    python generate_data.py --reset          # wipe existing patients/vitals/alerts first

This script re-uses the exact same threshold rules as the live app
(evaluate_vitals in app.py), so any alerts it generates are identical
to what would happen if a nurse typed the same numbers into the form.
"""

import argparse
import random
import sqlite3
from datetime import datetime, timedelta

from app import evaluate_vitals, DATABASE

# ── Sample patients ──────────────────────────────────────────────────────
# Each patient has a "baseline" so their readings vary realistically
# around their own normal, rather than every patient looking identical.

SAMPLE_PATIENTS = [
    {"full_name": "Mary Achieng",   "age": 34, "gender": "Female", "ward": "General Ward"},
    {"full_name": "Peter Otieno",   "age": 58, "gender": "Male",   "ward": "General Ward"},
    {"full_name": "Grace Njeri",    "age": 27, "gender": "Female", "ward": "Maternity Ward"},
    {"full_name": "Samuel Kiptoo",  "age": 71, "gender": "Male",   "ward": "ICU"},
    {"full_name": "Faith Wambui",   "age": 5,  "gender": "Female", "ward": "Pediatric Ward"},
    {"full_name": "John Mwangi",    "age": 45, "gender": "Male",   "ward": "General Ward"},
    {"full_name": "Esther Chebet",  "age": 63, "gender": "Female", "ward": "ICU"},
    {"full_name": "David Omondi",   "age": 8,  "gender": "Male",   "ward": "Pediatric Ward"},
    {"full_name": "Lucy Nyambura",  "age": 29, "gender": "Female", "ward": "Maternity Ward"},
    {"full_name": "Brian Kamau",    "age": 39, "gender": "Male",   "ward": "General Ward"},
]

# Chance that any given reading is deliberately pushed outside normal
# range, so the demo consistently produces some warning/critical alerts.
ABNORMAL_CHANCE = 0.20


def random_baseline():
    """A per-patient 'normal' starting point, with slight individual variation."""
    return {
        "temperature": round(random.uniform(36.3, 37.1), 1),
        "heart_rate": random.randint(64, 92),
        "systolic_bp": random.randint(100, 128),
        "diastolic_bp": random.randint(65, 82),
    }


def generate_reading(baseline, force_abnormal):
    """Produce one vitals reading, drifting slightly from baseline.
    If force_abnormal is True, push one or two vitals outside normal range."""
    temperature = round(baseline["temperature"] + random.uniform(-0.3, 0.3), 1)
    heart_rate = baseline["heart_rate"] + random.randint(-6, 6)
    systolic_bp = baseline["systolic_bp"] + random.randint(-8, 8)
    diastolic_bp = baseline["diastolic_bp"] + random.randint(-5, 5)

    if force_abnormal:
        choice = random.choice(["fever", "tachycardia", "hypertension", "hypotension", "critical_temp"])
        if choice == "fever":
            temperature = round(random.uniform(37.6, 38.9), 1)
        elif choice == "tachycardia":
            heart_rate = random.randint(105, 128)
        elif choice == "hypertension":
            systolic_bp = random.randint(145, 175)
            diastolic_bp = random.randint(92, 110)
        elif choice == "hypotension":
            systolic_bp = random.randint(75, 88)
            diastolic_bp = random.randint(45, 58)
        elif choice == "critical_temp":
            temperature = round(random.uniform(39.6, 40.5), 1)

    return round(temperature, 1), heart_rate, systolic_bp, diastolic_bp


def reset_data(conn):
    print("Resetting existing patients, vitals, and alerts...")
    conn.execute("DELETE FROM alerts")
    conn.execute("DELETE FROM vitals_records")
    conn.execute("DELETE FROM patients")
    conn.commit()


def main():
    parser = argparse.ArgumentParser(description="Generate simulated patients and vitals history.")
    parser.add_argument("--readings", type=int, default=8, help="Number of vitals readings per patient (default: 8)")
    parser.add_argument("--hours", type=int, default=24, help="Spread readings over this many past hours (default: 24)")
    parser.add_argument("--reset", action="store_true", help="Delete existing patients/vitals/alerts before generating")
    args = parser.parse_args()

    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row

    if args.reset:
        reset_data(conn)

    # Need a valid user_id to attribute records to — use the first available user.
    user = conn.execute("SELECT user_id FROM users ORDER BY user_id LIMIT 1").fetchone()
    if user is None:
        print("No staff users found. Run app.py once first so the default admin account is created.")
        return
    staff_id = user["user_id"]

    today = datetime.now()
    patients_added = 0
    readings_added = 0
    alerts_added = 0

    for p in SAMPLE_PATIENTS:
        existing = conn.execute(
            "SELECT patient_id FROM patients WHERE full_name = ?", (p["full_name"],)
        ).fetchone()

        if existing:
            patient_id = existing["patient_id"]
        else:
            date_admitted = (today - timedelta(days=random.randint(0, 5))).strftime("%Y-%m-%d")
            cur = conn.execute(
                """INSERT INTO patients (full_name, age, gender, ward, date_admitted, registered_by)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (p["full_name"], p["age"], p["gender"], p["ward"], date_admitted, staff_id)
            )
            patient_id = cur.lastrowid
            patients_added += 1

        baseline = random_baseline()
        interval = timedelta(hours=args.hours) / max(args.readings, 1)

        for i in range(args.readings):
            timestamp = today - timedelta(hours=args.hours) + interval * (i + 1)
            force_abnormal = random.random() < ABNORMAL_CHANCE

            temperature, heart_rate, systolic_bp, diastolic_bp = generate_reading(baseline, force_abnormal)

            cur = conn.execute(
                """INSERT INTO vitals_records
                       (patient_id, recorded_by, temperature, heart_rate, systolic_bp, diastolic_bp, timestamp)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (patient_id, staff_id, temperature, heart_rate, systolic_bp, diastolic_bp,
                 timestamp.strftime("%Y-%m-%d %H:%M:%S"))
            )
            record_id = cur.lastrowid
            readings_added += 1

            findings = evaluate_vitals(temperature, heart_rate, systolic_bp, diastolic_bp)
            for alert_type, severity, message in findings:
                conn.execute(
                    """INSERT INTO alerts (record_id, patient_id, alert_type, severity, created_at)
                       VALUES (?, ?, ?, ?, ?)""",
                    (record_id, patient_id, f"{alert_type}: {message}", severity,
                     timestamp.strftime("%Y-%m-%d %H:%M:%S"))
                )
                alerts_added += 1

    conn.commit()
    conn.close()

    print(f"Done.")
    print(f"  Patients added : {patients_added} (skipped {len(SAMPLE_PATIENTS) - patients_added} already existing)")
    print(f"  Readings added : {readings_added}")
    print(f"  Alerts raised  : {alerts_added}")
    print("Open http://localhost:5000/dashboard to see the results (start app.py if it isn't running).")


if __name__ == "__main__":
    main()
