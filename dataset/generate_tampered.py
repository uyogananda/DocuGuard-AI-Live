"""Dataset Generator: Injects controlled tampering vectors into documents.

Injects:
  1. Arithmetic alterations (manipulated stated totals vs. itemized sums)
  2. Visual splicing / compression artifacts (JPEG compression discrepancies for ELA)
  3. Font & typography anomalies (differing font scales and baseline skews)
  4. Identity mismatch (applicant name divergences)
"""

import io
from pathlib import Path
from typing import Any, Dict
import numpy as np
from PIL import Image, ImageDraw


def inject_arithmetic_tamper(image_path: Path, output_path: Path, base_meta: Dict[str, Any]) -> Dict[str, Any]:
    """Overwrites stated grand total with an inflated value, introducing an arithmetic contradiction."""
    img = Image.open(image_path).convert("RGB")
    draw = ImageDraw.Draw(img)

    stated_val = float(base_meta.get("stated_total", 1000.0))
    # Inflate total by $1,500.00
    inflated_total = round(stated_val + 1500.0, 2)

    w, h = img.size
    total_region = [460, int(h * 0.45), 760, int(h * 0.55)]
    draw.rectangle(total_region, fill=(245, 245, 245))
    draw.text((480, int(h * 0.48)), f"Grand Total: ${inflated_total:,.2f}", fill=(0, 0, 0))

    img.save(output_path, "JPEG", quality=90)

    meta = dict(base_meta)
    meta["file_name"] = output_path.name
    meta["is_tampered"] = 1
    meta["tamper_type"] = "arithmetic_alteration"
    meta["stated_total"] = inflated_total
    meta["difference"] = 1500.0

    # Overwrite the stated total in full_text
    meta["full_text"] = (
        f"INVOICE {base_meta.get('invoice_number', 'INV')} Customer: {base_meta.get('applicant_name', 'Customer')} "
        f"Subtotal: ${base_meta.get('subtotal', 1000.0):,.2f} Tax: ${base_meta.get('tax', 100.0):,.2f} "
        f"Grand Total: ${inflated_total:,.2f}"
    )
    return meta


def inject_visual_splicing(image_path: Path, output_path: Path, base_meta: Dict[str, Any]) -> Dict[str, Any]:
    """Pastes a re-compressed JPEG patch with sharp compression discrepancy for ELA detection."""
    img = Image.open(image_path).convert("RGB")
    w, h = img.size

    # Crop patch, re-compress with high degradation (quality=15)
    patch_box = (100, int(h * 0.60), 400, int(h * 0.75))
    patch = img.crop(patch_box)

    buffer = io.BytesIO()
    patch.save(buffer, "JPEG", quality=15)
    buffer.seek(0)
    degraded_patch = Image.open(buffer).convert("RGB")

    # Paste degraded patch back onto document
    img.paste(degraded_patch, patch_box)
    img.save(output_path, "JPEG", quality=95)

    meta = dict(base_meta)
    meta["file_name"] = output_path.name
    meta["is_tampered"] = 1
    meta["tamper_type"] = "visual_splice_ela"
    meta["spliced_region"] = list(patch_box)
    return meta


def inject_font_tamper(image_path: Path, output_path: Path, base_meta: Dict[str, Any]) -> Dict[str, Any]:
    """Injects an exaggerated text line creating font size and alignment anomalies."""
    img = Image.open(image_path).convert("RGB")
    draw = ImageDraw.Draw(img)

    w, h = img.size
    y = int(h * 0.40)
    draw.rectangle([50, y, 750, y + 60], fill=(255, 255, 255))
    draw.text((60, y + 5), "TOTAL AMOUNT OVERRIDDEN: $9,999.00", fill=(0, 0, 0))

    img.save(output_path, "JPEG", quality=90)

    meta = dict(base_meta)
    meta["file_name"] = output_path.name
    meta["is_tampered"] = 1
    meta["tamper_type"] = "font_typography_anomaly"
    meta["stated_total"] = 9999.00
    meta["full_text"] = base_meta.get("full_text", "") + " TOTAL OVERRIDDEN: $9,999.00"
    return meta


def inject_identity_mismatch(image_path: Path, output_path: Path, base_meta: Dict[str, Any]) -> Dict[str, Any]:
    """Alters the customer/employee name to create a cross-document identity divergence."""
    img = Image.open(image_path).convert("RGB")
    draw = ImageDraw.Draw(img)

    draw.rectangle([50, 60, 400, 130], fill=(255, 255, 255))
    forged_name = "Alexander Hamilton"
    draw.text((50, 70), f"Billed To: {forged_name}", fill=(50, 50, 50))
    draw.text((50, 95), f"Employee Name: {forged_name}", fill=(50, 50, 50))

    img.save(output_path, "JPEG", quality=95)

    meta = dict(base_meta)
    meta["file_name"] = output_path.name
    meta["is_tampered"] = 1
    meta["tamper_type"] = "identity_mismatch"
    meta["applicant_name"] = forged_name
    meta["full_text"] = (
        f"INVOICE {base_meta.get('invoice_number', 'INV')} Customer: {forged_name} "
        f"Subtotal: ${base_meta.get('subtotal', 1000.0):,.2f} Tax: ${base_meta.get('tax', 100.0):,.2f} "
        f"Grand Total: ${base_meta.get('stated_total', 1100.0):,.2f}"
    )
    return meta
