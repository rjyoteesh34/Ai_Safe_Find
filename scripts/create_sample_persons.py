#!/usr/bin/env python3
"""Add clearly synthetic missing-person rows for local UI testing."""

import os
import sys
from datetime import date, timedelta


PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

from config import Config
from models.database import db_transaction, init_db


TARGET_TOTAL = 205
SAMPLE_PREFIX = "Synthetic Case "

FIRST_NAMES = [
    "Aarav", "Aditi", "Arjun", "Diya", "Ishaan",
    "Kavya", "Kabir", "Meera", "Neel", "Anaya",
    "Rohan", "Sana", "Vihaan", "Tara", "Dev",
    "Nisha", "Reyansh", "Ira", "Kunal", "Mira",
]

LAST_NAMES = [
    "Sharma", "Reddy", "Patel", "Kumar", "Nair",
    "Mehta", "Iyer", "Das", "Rao", "Kapoor",
    "Joshi", "Singh", "Pillai", "Sen", "Verma",
    "Desai", "Bose", "Malik", "Menon", "Chopra",
]

LOCATIONS = [
    "Central Market, Jaipur, Rajasthan",
    "Lake Road, Bhopal, Madhya Pradesh",
    "North Station, Chennai, Tamil Nadu",
    "City Garden, Pune, Maharashtra",
    "River Walk, Guwahati, Assam",
    "Old Town Square, Kochi, Kerala",
    "Bus Terminal, Lucknow, Uttar Pradesh",
    "East Park, Bhubaneswar, Odisha",
    "Public Library, Hyderabad, Telangana",
    "Market Street, Ahmedabad, Gujarat",
]

DETAILS = [
    "Synthetic description: dark jacket, short hair; no photo attached.",
    "Synthetic description: light shirt, glasses; no photo attached.",
    "Synthetic description: green backpack, medium build; no photo attached.",
    "Synthetic description: striped top, shoulder-length hair; no photo attached.",
    "Synthetic description: blue sweater, tall build; no photo attached.",
]


def build_sample(ordinal):
    """Return one deterministic, non-identifying sample case."""
    first_name = FIRST_NAMES[(ordinal - 1) % len(FIRST_NAMES)]
    last_name = LAST_NAMES[(ordinal * 7) % len(LAST_NAMES)]
    gender = ("male", "female", "other")[(ordinal - 1) % 3]
    age = 18 + (ordinal * 7) % 63
    last_seen = date.today() - timedelta(days=(ordinal * 13) % 730)

    return (
        f"{SAMPLE_PREFIX}{ordinal:03d} - {first_name} {last_name}",
        age,
        gender,
        LOCATIONS[(ordinal - 1) % len(LOCATIONS)],
        last_seen.isoformat(),
        "Sample record only; no real contact details.",
        f"Synthetic UI test data. {DETAILS[(ordinal - 1) % len(DETAILS)]}",
        "archived" if ordinal % 19 == 0 else "active",
    )


def main():
    if not os.path.isabs(Config.DATABASE_PATH):
        Config.DATABASE_PATH = os.path.join(PROJECT_ROOT, Config.DATABASE_PATH)

    init_db()
    with db_transaction() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM missing_persons")
        total = cursor.fetchone()[0]
        cursor.execute(
            "SELECT name FROM missing_persons WHERE name LIKE ?",
            (SAMPLE_PREFIX + "%",),
        )
        existing_names = {row[0] for row in cursor.fetchall()}

        rows = []
        ordinal = 1
        while total + len(rows) < TARGET_TOTAL and ordinal <= 999:
            sample = build_sample(ordinal)
            if sample[0] not in existing_names:
                rows.append(sample)
                existing_names.add(sample[0])
            ordinal += 1

        if total + len(rows) < TARGET_TOTAL:
            raise RuntimeError("Could not generate enough unique sample cases")

        cursor.executemany(
            """
            INSERT INTO missing_persons
                (name, age, gender, last_seen_location, last_seen_date,
                 contact_info, description, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )
        cursor.execute("SELECT COUNT(*) FROM missing_persons")
        final_total = cursor.fetchone()[0]

    print(f"Added {len(rows)} synthetic sample cases.")
    print(f"Missing-person records in database: {final_total}")
    print("Sample records have no real contact details, photos, or face embeddings.")


if __name__ == "__main__":
    main()
