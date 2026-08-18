=====================================================
  PATIENT MONITORING SYSTEM
  Mathare North Health Centre
  Module 1 + Module 2
=====================================================

HOW TO RUN THIS PROJECT
------------------------

STEP 1 — Make sure Python is installed
  Open Command Prompt and type:
    python --version
  You should see Python 3.8 or higher.
  If not, download it from https://www.python.org/downloads/

STEP 2 — Install Flask
  In Command Prompt, navigate to this folder:
    cd path\to\patient_monitor
  Then run:
    pip install -r requirements.txt

STEP 3 — Run the application
    python app.py

STEP 4 — Open your browser and go to:
    http://localhost:5000

  Note: the dashboard, patients, and alerts pages load Bootstrap
  from a CDN, so an internet connection is needed the first time
  a page is opened (or swap in a local copy of bootstrap.min.css/js
  if you'll be demoing offline).

DEFAULT LOGIN CREDENTIALS
--------------------------
  Username : admin
  Password : admin123

  (Change this password after first login in a real deployment)

WHAT MODULE 1 INCLUDED
--------------------------
  - Login page, secure password hashing, sessions, logout
  - Admin can register/view staff accounts (role-based access)
  - SQLite database auto-created on first run

WHAT MODULE 2 ADDS
--------------------------
  - Patient registration (name, age, gender, ward, date admitted)
  - Patient list and patient detail/history pages
  - Vitals recording (temperature, heart rate, systolic/diastolic BP)
  - Rule-based automated alert generation:
      Temperature  normal 36.1-37.4 C   | warning beyond | critical >=39.5 or <=35.0
      Heart Rate   normal 60-100 bpm    | warning beyond | critical >=130 or <=40
      Systolic BP  normal 90-120 mmHg   | warning beyond | critical >=180 or <80
      Diastolic BP normal 60-80 mmHg    | warning beyond | critical >=120 or <40
  - Alerts list with acknowledge workflow (active vs all)
  - Live dashboard: summary stat cards (total patients, active
    critical/warning alerts, readings today), active alerts panel,
    and a patient list with latest vitals + status badge
    (Normal / Warning / Critical). Auto-refreshes every 30 seconds
    (toggle available) to simulate real-time monitoring.

WHAT MODULE 3 ADDS
--------------------------
  - simulate_data.py: a standalone data simulation script that creates
    sample patients and generates realistic vitals history for them,
    with a configurable mix of normal / warning / critical readings,
    so the alert engine and dashboard have real data to demonstrate
    without typing in every reading by hand. Run it with:
        python simulate_data.py
        python simulate_data.py --patients 12 --readings 8
        python simulate_data.py --reset --patients 10 --readings 6

PROJECT FOLDER STRUCTURE
--------------------------
  patient_monitor/
  |-- app.py                     (main application)
  |-- simulate_data.py           (Module 3: data simulation script)
  |-- patient_monitor.db         (auto-created on first run)
  |-- requirements.txt           (libraries needed)
  |-- README.txt                 (this file)
  |-- templates/
  |   |-- base.html              (shared layout + navbar)
  |   |-- login.html             (login page)
  |   |-- dashboard.html         (live dashboard)
  |   |-- users.html             (staff list - admin only)
  |   |-- new_user.html          (add staff form - admin only)
  |   |-- patients.html          (patient list)
  |   |-- new_patient.html       (register patient form)
  |   |-- patient_detail.html    (history + record vitals)
  |   |-- alerts.html            (alerts list + acknowledge)
  |-- static/
      |-- css/
          |-- style.css          (styling)

NEXT MODULE (SUGGESTED FUTURE WORK)
-------------------------------------
  - Charts/graphs of vitals trends over time per patient
  - Editing/removing patient records, deleting staff accounts
  - Export patient history to PDF/CSV
=====================================================
