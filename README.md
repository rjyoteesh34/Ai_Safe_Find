# SAFE FIND

SAFE FIND is a final-year project prototype for organizing missing-person case
records and demonstrating a computer-vision-assisted review workflow. It is
designed to surface possible leads for a human reviewer; it must not be used to
confirm identity or make decisions about a person automatically.

## Project pitch

Missing-person information and follow-up can be difficult to coordinate across
case records and image reviews. SAFE FIND brings case registration, image/video
checks, candidate-match alerts, review history, and summary reports into one
local web application. The project demonstrates how computer vision could
support casework while keeping a human reviewer responsible for every decision.

For a presentation, describe this as an **academic prototype**, not a
field-validated or production-ready missing-person service. Do not claim an
accuracy rate until it has been measured on a documented, representative test
set.

## Current capabilities

- User registration and sign-in; public registration creates regular-user
  accounts and administrator APIs are role-protected.
- Missing-person case registration, search, details, and editing.
- Image, video, and webcam detection workflows.
- Face embeddings and similarity-based candidate matching when compatible
  model weights and case face data are available.
- Detection history, match alerts, manual review, and reports.
- SQLite persistence and a synthetic case-data seeder.

## Requirements and local setup

Use Python 3.10 or later. From the `Ai_Safe_Find` directory in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Provide a compatible face-detection model file before attempting detection:

```powershell
$env:YOLO_MODEL_PATH = "C:\path\to\compatible-face-model.pt"
python -m flask --app app:create_app run --host 127.0.0.1 --port 5000
```

The app reports when the configured model is unavailable. Model weights are
not included in this repository. Use only a model whose licence permits your
use, and document its source and evaluation.

In the default development configuration, database initialization creates the
demo admin account `admin` / `admin123`. Change it before using any shared or
non-demo environment.

To add the synthetic case records:

```powershell
python scripts/create_sample_persons.py
```

These sample records are for UI demonstration. They do not include usable
face photos or embeddings and cannot produce genuine face matches.

## Tests

Run the focused regression tests with:

```powershell
python -m unittest discover -s tests -v
```

## Production readiness

**Not production-ready.** Before any real-world use, at minimum:

- Establish the legal basis, consent/notice process, retention period, and
  deletion procedure for face photos and biometric embeddings.
- Store uploads and embeddings outside public static-file serving, restrict
  access, and define encryption, backup, and incident-response procedures.
- Deploy behind HTTPS with a production WSGI server. Do not use Flask's
  development server for production.
- Set a strong `SECRET_KEY`, a persistent protected `DATABASE_PATH`, and
  `FLASK_ENV=production`.
- On a new production database, set `ADMIN_USERNAME`, `ADMIN_EMAIL`, and
  `ADMIN_INITIAL_PASSWORD` (at least 12 characters). If promoting a database
  that still has the demo admin password, set `ADMIN_INITIAL_PASSWORD` to
  rotate it during startup.
- Validate the detection and embedding models on consented, representative
  data. Measure false-positive and false-negative rates and document subgroup
  limitations; the current dashboard metrics are not a model validation study.
- Require human review for every candidate match, maintain an audit trail, and
  ensure a non-match is never treated as proof that a person is not missing.

Until these controls and evaluations exist, use only synthetic or explicitly
authorized test data in a controlled academic demonstration.
