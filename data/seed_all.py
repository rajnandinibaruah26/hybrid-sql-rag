from pathlib import Path
import fitz

from app.db.connection import get_admin_conn
from app.services.ingestion import ingest_pdf

POLICY_PAGES = [
    """ACME CORP EXPENSE & REIMBURSEMENT POLICY (2026)

1. Meal Expenses
- All meal expenses exceeding 1500 INR MUST include an itemized receipt (has_receipt = true).
- Maximum reimbursable limit per single meal:
  * junior employees: 1500 INR
  * manager employees: 3000 INR
  * director employees: 5000 INR
- Claims above the role limit or missing a required receipt above 1500 INR violate company policy.
""",
    """2. Travel, Hotel & Software Expenses
- Domestic flight bookings exceeding 12000 INR require prior director sign-off and a receipt.
- Hotel stays are capped at 8000 INR per night for junior and manager roles, and 15000 INR for directors.
- Software subscriptions above 4000 INR must always include a receipt; junior employees may not claim software expenses above 4000 INR.
""",
]

EMPLOYEES = [
    ("Aarav Sharma", "Engineering", "junior"),
    ("Priya Nair", "Engineering", "manager"),
    ("Rohan Verma", "Sales", "junior"),
    ("Meera Iyer", "Sales", "director"),
    ("Kabir Das", "Operations", "manager"),
]

# (employee_id, category, amount_inr, expense_date, has_receipt, status)
EXPENSES = [
    (1, "meal", 1200.00, "2026-10-04", True, "approved"),
    (1, "meal", 2150.00, "2026-10-12", False, "pending"),   # Violation: >1500 no receipt & >junior limit
    (1, "software", 5500.00, "2026-10-18", True, "pending"),# Violation: junior software >4000
    (2, "meal", 2400.00, "2026-10-08", True, "approved"),
    (2, "meal", 2800.00, "2026-10-19", False, "pending"),   # Violation: >1500 no receipt
    (2, "hotel", 9500.00, "2026-10-22", True, "pending"),   # Violation: manager hotel >8000
    (3, "meal", 1850.00, "2026-10-15", True, "pending"),    # Violation: junior meal >1500
    (3, "flight", 14200.00, "2026-10-25", False, "flagged"),# Violation: flight >12000 no receipt
    (4, "meal", 4600.00, "2026-10-10", True, "approved"),   # Valid for director
    (4, "hotel", 13500.00, "2026-10-20", True, "approved"), # Valid for director
    (5, "software", 3200.00, "2026-10-11", True, "approved"),
    (5, "meal", 1900.00, "2026-11-03", False, "pending"),   # Violation: >1500 no receipt (Nov)
]


def create_sample_pdf(pdf_path: Path) -> None:
    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    doc = fitz.open()
    for text in POLICY_PAGES:
        page = doc.new_page()
        page.insert_text((50, 60), text, fontsize=11)
    doc.save(pdf_path)
    doc.close()


def seed_database() -> None:
    with get_admin_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("TRUNCATE TABLE expenses, employees RESTART IDENTITY CASCADE;")
            cur.executemany(
                "INSERT INTO employees (full_name, department, role_level) VALUES (%s, %s, %s)",
                EMPLOYEES,
            )
            cur.executemany(
                """
                INSERT INTO expenses
                    (employee_id, category, amount_inr, expense_date, has_receipt, status)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                EXPENSES,
            )
        conn.commit()


if __name__ == "__main__":
    pdf_file = Path("data/company_policy.pdf")
    create_sample_pdf(pdf_file)
    seed_database()
    chunks = ingest_pdf(str(pdf_file))
    print(f"Seeded {len(EMPLOYEES)} employees, {len(EXPENSES)} expenses, and {chunks} PDF chunks.")