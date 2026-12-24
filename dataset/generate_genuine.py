"""Dataset Generator: Generates authentic, template-based financial and identity documents.

Uses Pillow, reportlab, and Faker to programmatically synthesize clean, genuine
invoices, salary slips, bank statements, and ID documents with ground-truth layout text.
"""

import random
from pathlib import Path
from typing import Any, Dict
from faker import Faker
from PIL import Image, ImageDraw

fake = Faker()
Faker.seed(42)
random.seed(42)


def generate_genuine_invoice(output_path: Path, invoice_id: int) -> Dict[str, Any]:
    """Generates a genuine financial invoice with mathematically consistent totals."""
    w, h = 800, 1000
    img = Image.new("RGB", (w, h), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)

    company = fake.company()
    inv_num = f"INV-2026-{invoice_id:04d}"
    date_str = fake.date_this_year().strftime("%Y-%m-%d")
    customer = fake.name()

    draw.text((50, 40), company.upper(), fill=(20, 20, 20))
    draw.text((50, 70), f"Invoice Number: {inv_num}", fill=(50, 50, 50))
    draw.text((50, 95), f"Date: {date_str}", fill=(50, 50, 50))
    draw.text((50, 120), f"Billed To: {customer}", fill=(50, 50, 50))

    table_top = 180
    draw.rectangle([50, table_top, 750, table_top + 30], fill=(240, 240, 240))
    draw.text((60, table_top + 8), "Description", fill=(0, 0, 0))
    draw.text((400, table_top + 8), "Qty", fill=(0, 0, 0))
    draw.text((500, table_top + 8), "Rate ($)", fill=(0, 0, 0))
    draw.text((620, table_top + 8), "Amount ($)", fill=(0, 0, 0))

    line_items = []
    y = table_top + 40
    subtotal = 0.0

    items_catalog = [
        ("Cloud Infrastructure Hosting", 1, 450.0),
        ("Software Engineering Consulting", 10, 85.0),
        ("Security Audit & Pen-Testing", 1, 600.0),
        ("API Gateway License", 2, 120.0),
    ]

    for desc, qty, rate in items_catalog:
        amt = qty * rate
        subtotal += amt
        line_items.append({"description": desc, "qty": qty, "rate": rate, "amount": amt})

        draw.text((60, y), desc, fill=(40, 40, 40))
        draw.text((410, y), str(qty), fill=(40, 40, 40))
        draw.text((500, y), f"{rate:.2f}", fill=(40, 40, 40))
        draw.text((620, y), f"{amt:.2f}", fill=(40, 40, 40))
        draw.line([50, y + 25, 750, y + 25], fill=(220, 220, 220), width=1)
        y += 35

    tax = round(subtotal * 0.10, 2)
    grand_total = round(subtotal + tax, 2)

    y += 20
    draw.text((480, y), f"Subtotal: ${subtotal:,.2f}", fill=(30, 30, 30))
    y += 30
    draw.text((480, y), f"Tax (10%): ${tax:,.2f}", fill=(30, 30, 30))
    y += 35
    draw.rectangle([470, y - 5, 750, y + 30], fill=(245, 245, 245))
    draw.text((480, y + 5), f"Grand Total: ${grand_total:,.2f}", fill=(0, 0, 0))

    img.save(output_path, "JPEG", quality=95)

    full_text = (
        f"INVOICE #{inv_num} Date: {date_str} Customer: {customer} "
        f"Subtotal: ${subtotal:,.2f} Tax: ${tax:,.2f} Grand Total: ${grand_total:,.2f}"
    )

    return {
        "doc_type": "invoice",
        "file_name": output_path.name,
        "is_tampered": 0,
        "tamper_type": "none",
        "applicant_name": customer,
        "invoice_number": inv_num,
        "subtotal": subtotal,
        "tax": tax,
        "stated_total": grand_total,
        "expected_total": grand_total,
        "full_text": full_text,
    }


def generate_genuine_salary_slip(output_path: Path, slip_id: int) -> Dict[str, Any]:
    """Generates a genuine salary slip with consistent earnings, deductions, and net pay."""
    w, h = 800, 1000
    img = Image.new("RGB", (w, h), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)

    emp_name = fake.name()
    emp_id = f"EMP-{slip_id:04d}"
    month = "August 2026"

    draw.text((50, 40), "GLOBAL ENTERPRISES PAYSLIP", fill=(10, 10, 10))
    draw.text((50, 70), f"Employee Name: {emp_name}", fill=(50, 50, 50))
    draw.text((50, 95), f"Employee ID: {emp_id}", fill=(50, 50, 50))
    draw.text((50, 120), f"Pay Period: {month}", fill=(50, 50, 50))

    basic = 4500.0
    hra = 1500.0
    special = 1000.0
    gross = basic + hra + special

    tax_ded = 600.0
    pf = 400.0
    total_ded = tax_ded + pf
    net_pay = gross - total_ded

    draw.rectangle([50, 170, 750, 200], fill=(240, 240, 240))
    draw.text((60, 178), "Earnings", fill=(0, 0, 0))
    draw.text((250, 178), "Amount ($)", fill=(0, 0, 0))
    draw.text((420, 178), "Deductions", fill=(0, 0, 0))
    draw.text((610, 178), "Amount ($)", fill=(0, 0, 0))

    y = 215
    draw.text((60, y), f"Basic Pay: ${basic:.2f}", fill=(40, 40, 40))
    draw.text((420, y), f"Income Tax: ${tax_ded:.2f}", fill=(40, 40, 40))
    y += 30
    draw.text((60, y), f"HRA: ${hra:.2f}", fill=(40, 40, 40))
    draw.text((420, y), f"Provident Fund: ${pf:.2f}", fill=(40, 40, 40))
    y += 30
    draw.text((60, y), f"Special Allowance: ${special:.2f}", fill=(40, 40, 40))

    y += 50
    draw.line([50, y, 750, y], fill=(200, 200, 200), width=1)
    y += 15
    draw.text((60, y), f"Gross Pay: ${gross:,.2f}", fill=(0, 0, 0))
    draw.text((420, y), f"Total Deductions: ${total_ded:,.2f}", fill=(0, 0, 0))

    y += 45
    draw.rectangle([50, y, 750, y + 40], fill=(240, 245, 250))
    draw.text((60, y + 10), f"Net Pay: ${net_pay:,.2f}", fill=(0, 50, 150))

    img.save(output_path, "JPEG", quality=95)

    full_text = (
        f"GLOBAL ENTERPRISES Employee Name: {emp_name} Employee ID: {emp_id} "
        f"Basic Pay: ${basic:,.2f} Subtotal: ${gross:,.2f} Tax: ${total_ded:,.2f} Net Pay: ${net_pay:,.2f}"
    )

    return {
        "doc_type": "salary_slip",
        "file_name": output_path.name,
        "is_tampered": 0,
        "tamper_type": "none",
        "applicant_name": emp_name,
        "subtotal": gross,
        "tax": total_ded,
        "stated_total": net_pay,
        "expected_total": net_pay,
        "full_text": full_text,
    }
