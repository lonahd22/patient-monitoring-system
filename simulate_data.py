"""
simulate_data.py — Module 3: Data Simulation Script (fulfils FR9)

Generates a set of sample patients (if needed) and a realistic history of
simulated vitals records for the Patient Monitoring System, including a
deliberate mix of normal, warning, and critical readings so the automated
alert engine and dashboard have real data to demonstrate — without a nurse
having to type in every reading by hand.

Run this AFTER app.py has been started at least once (so the database and
the default admin account already exist), or simply run it directly — it
will call init_db() itself if needed.

USAGE
-----
    python simulate_data.py
    python simulate_data.py --patients 12 --readings 8
    python simulate_data.py --reset --patients 10 --readings 6

    --patients N   number of sample patients to create (default 8)
    --readings N   number of vitals readings to generate per patient (default 6)
    --reset        delete existing patients/vitals/alerts before generating
                    (staff accounts are left untouched)
    --abnormal P   fraction of generated readings that should be abnormal,
                    warning or critical combined (default 0.30)
"""

import argparse
import random
from datetime import datetime, timedelta

from app import get_db, init_db, evaluate_vitals


FIRST_NAMES = [
    "Wanjiru", "Otieno", "Achieng", "Kamau", "Njoroge", "Mutiso", "Wambui",
    "Kiptoo", "Chebet", "Mwangi", "Adhiambo", "Kariuki", "Nyambura", "Odhiambo",
    "Wafula", "Cherono", "Kiprotich", "Akinyi", "Njeri", "Barasa",
]
LAST_NAMES = [
    "Kimani", "Omondi", "Kilonzo", "Mbatha", "Njuguna", "Rotich", "Wekesa",
    "Muthoni", "Onyango", "Koech", "Gathoni", "Simiyu", "Mburu", "Cheruiyot",
]
WARDS = ["Maternity", "General Ward A", "General Ward B", "Male Ward",
          "Female Ward", "Pediatric Ward", "Room 4", "Room 7"]
GENDERS = ["Male", "Female"]


def random_patient_name():
    return f"{random.choice(FIRST_NAMES)} {random.choice(LAST_NAMES)}"


def random_admission_date():
    days_ago = random.randint(0, 21)
    return (datetime.now() - timedelta(days=days_ago)).strftime("%Y-%m-%d")


def random_vitals(abnormal_rate):
    """Return (temperature, heart_rate, systolic_bp, diastolic_bp).

    Most generated readings fall within the normal clinical range used by
    evaluate_vitals() in app.py; a configurable share are deliberately
    pushed into warning or critical territory so the alert engine has
    realistic abnormal data to catch, matching the thresholds documented
    in Chapter Four / Chapter Five of the project report.
    """
    roll = random.random()

    if roll < abnormal_rate * 0.35:
        # Critical reading on ONE randomly chosen vital sign
        vital = random.choice(["temp", "hr", "sbp", "dbp"])
        temperature = round(random.uniform(36.1, 37.4), 1)
        heart_rate = random.randint(60, 100)
        systolic_bp = random.randint(90, 120)
        diastolic_bp = random.randint(60, 80)

        if vital == "temp":
            temperature = round(random.choice(
                [random.uniform(39.5, 40.8), random.uniform(33.5, 35.0)]), 1)
        elif vital == "hr":
            heart_rate = random.choice(
                [random.randint(130, 165), random.randint(25, 40)])
        elif vital == "sbp":
            systolic_bp = random.choice(
                [random.randint(180, 215), random.randint(60, 79)])
        else:
            diastolic_bp = random.choice(
                [random.randint(120, 135), random.randint(25, 39)])

    elif roll < abnormal_rate:
        # Warning-level reading on one or two vital signs
        temperature = round(random.uniform(36.1, 37.4), 1)
        heart_rate = random.randint(60, 100)
        systolic_bp = random.randint(90, 120)
        diastolic_bp = random.randint(60, 80)

        vitals_to_bump = random.sample(["temp", "hr", "sbp", "dbp"], k=random.choice([1, 2]))
        if "temp" in vitals_to_bump:
            temperature = round(random.choice(
                [random.uniform(37.5, 39.4), random.uniform(35.1, 36.0)]), 1)
        if "hr" in vitals_to_bump:
            heart_rate = random.choice(
                [random.randint(101, 129), random.randint(41, 59)])
        if "sbp" in vitals_to_bump:
            systolic_bp = random.choice(
                [random.randint(121, 140), random.randint(80, 89)])
        if "dbp" in vitals_to_bump:
            diastolic_bp = random.choice(
                [random.randint(81, 90), random.randint(40, 59)])

    else:
        # Fully normal reading
        temperature = round(random.uniform(36.1, 37.4), 1)
        heart_rate = random.randint(60, 100)
        systolic_bp = random.randint(90, 120)
        diastolic_bp = random.randint(60, 80)

    return temperature, heart_rate, systolic_bp, diastolic_bp


def reset_clinical_data(conn):
    """Delete patients / vitals / alerts but keep staff (users) accounts."""
    conn.execute("DELETE FROM alerts")
    conn.execute("DELETE FROM vitals_records")
    conn.execute("DELETE FROM patients")
    conn.commit()
    print("Existing patients, vitals records, and alerts cleared.")


def get_or_create_operator(conn):
    """Return a user_id to attribute simulated records to (the admin
    account created automatically by init_db(), or the first available
    staff account)."""
    row = conn.execute(
        "SELECT user_id FROM users WHERE role = 'admin' ORDER BY user_id LIMIT 1"
    ).fetchone()
    if row is None:
        row = conn.execute("SELECT user_id FROM users ORDER BY user_id LIMIT 1").fetchone()
    return row["user_id"]


def create_sample_patients(conn, count, operator_id):
    patient_ids = []
    for _ in range(count):
        cur = conn.execute(
            """INSERT INTO patients (full_name, age, gender, ward, date_admitted, registered_by)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (
                random_patient_name(),
                random.randint(1, 89),
                random.choice(GENDERS),
                random.choice(WARDS),
                random_admission_date(),
                operator_id,
            ),
        )
        patient_ids.append(cur.lastrowid)
    conn.commit()
    return patient_ids


def generate_readings_for_patient(conn, patient_id, operator_id, num_readings, abnormal_rate):
    """Insert `num_readings` vitals records for a patient, spaced out over
    the past few days, and raise alerts exactly as record_vitals() does in
    app.py so the data behaves identically to data entered by hand."""
    alert_counts = {"warning": 0, "critical": 0}

    # Spread readings backwards from now, roughly every 4-10 hours.
    timestamp = datetime.now()
    reading_times = []
    for _ in range(num_readings):
        reading_times.append(timestamp)
        timestamp -= timedelta(hours=random.uniform(4, 10))
    reading_times.reverse()  # oldest first

    for ts in reading_times:
        temperature, heart_rate, systolic_bp, diastolic_bp = random_vitals(abnormal_rate)

        cur = conn.execute(
            """INSERT INTO vitals_records
                   (patient_id, recorded_by, temperature, heart_rate,
                    systolic_bp, diastolic_bp, timestamp)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (patient_id, operator_id, temperature, heart_rate,
             systolic_bp, diastolic_bp, ts.strftime("%Y-%m-%d %H:%M:%S")),
        )
        record_id = cur.lastrowid

        findings = evaluate_vitals(temperature, heart_rate, systolic_bp, diastolic_bp)
        for alert_type, severity, message in findings:
            conn.execute(
                """INSERT INTO alerts (record_id, patient_id, alert_type, severity, created_at)
                   VALUES (?, ?, ?, ?, ?)""",
                (record_id, patient_id, f"{alert_type}: {message}", severity,
                 ts.strftime("%Y-%m-%d %H:%M:%S")),
            )
            alert_counts[severity] += 1

    conn.commit()
    return alert_counts


def main():
    parser = argparse.ArgumentParser(description="Generate simulated patients and vitals data.")
    parser.add_argument("--patients", type=int, default=8, help="number of sample patients to create")
    parser.add_argument("--readings", type=int, default=6, help="number of vitals readings per patient")
    parser.add_argument("--abnormal", type=float, default=0.30, help="fraction of readings that are abnormal")
    parser.add_argument("--reset", action="store_true", help="clear existing patients/vitals/alerts first")
    args = parser.parse_args()

    init_db()  # safe to call even if the database already exists
    conn = get_db()

    if args.reset:
        reset_clinical_data(conn)

    operator_id = get_or_create_operator(conn)

    print(f"Generating {args.patients} sample patient(s) with {args.readings} "
          f"reading(s) each (~{args.abnormal:.0%} abnormal)...")

    patient_ids = create_sample_patients(conn, args.patients, operator_id)

    total_warning = 0
    total_critical = 0
    for pid in patient_ids:
        counts = generate_readings_for_patient(
            conn, pid, operator_id, args.readings, args.abnormal
        )
        total_warning += counts["warning"]
        total_critical += counts["critical"]

    conn.close()

    print("Done.")
    print(f"  Patients created        : {len(patient_ids)}")
    print(f"  Vitals records created  : {len(patient_ids) * args.readings}")
    print(f"  Warning alerts raised   : {total_warning}")
    print(f"  Critical alerts raised  : {total_critical}")
    print("Log in and open the dashboard at http://localhost:5000 to view the results.")


if __name__ == "__main__":
    main()
