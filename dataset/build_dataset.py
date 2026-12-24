"""Master Dataset Builder Script.

Synthesizes a balanced benchmark set of genuine and controlled tampered documents,
recording ground-truth labels and fraud vectors to dataset/samples/labels.csv.
"""

import csv
from pathlib import Path
from dataset.generate_genuine import generate_genuine_invoice, generate_genuine_salary_slip
from dataset.generate_tampered import (
    inject_arithmetic_tamper,
    inject_font_tamper,
    inject_identity_mismatch,
    inject_visual_splicing,
)


def build_benchmark_dataset(num_samples: int = 40, output_dir: str = "dataset/samples") -> Path:
    """Builds balanced dataset of genuine and tampered financial documents."""
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    records = []
    half = num_samples // 2

    print(f"Generating {half} genuine document fixtures...")
    for i in range(1, half + 1):
        if i % 2 == 1:
            dest = out_dir / f"doc_{i:04d}_genuine_inv.jpg"
            meta = generate_genuine_invoice(dest, i)
        else:
            dest = out_dir / f"doc_{i:04d}_genuine_slip.jpg"
            meta = generate_genuine_salary_slip(dest, i)
        records.append(meta)

    print(f"Generating {half} controlled tampered document fixtures...")
    for j in range(1, half + 1):
        idx = half + j
        base_doc = records[(j - 1) % len(records)]
        base_img = out_dir / base_doc["file_name"]

        tamper_mode = j % 4
        if tamper_mode == 0:
            dest = out_dir / f"doc_{idx:04d}_tampered_arith.jpg"
            t_meta = inject_arithmetic_tamper(base_img, dest, base_doc)
        elif tamper_mode == 1:
            dest = out_dir / f"doc_{idx:04d}_tampered_splice.jpg"
            t_meta = inject_visual_splicing(base_img, dest, base_doc)
        elif tamper_mode == 2:
            dest = out_dir / f"doc_{idx:04d}_tampered_font.jpg"
            t_meta = inject_font_tamper(base_img, dest, base_doc)
        else:
            dest = out_dir / f"doc_{idx:04d}_tampered_identity.jpg"
            t_meta = inject_identity_mismatch(base_img, dest, base_doc)

        records.append(t_meta)

    # Write labels.csv ground truth
    csv_file = out_dir / "labels.csv"
    with open(csv_file, "w", newline="", encoding="utf-8") as f:
        fieldnames = [
            "file_name",
            "doc_type",
            "is_tampered",
            "tamper_type",
            "applicant_name",
            "stated_total",
            "expected_total",
            "full_text",
        ]
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for r in records:
            writer.writerow(r)

    print(f"Successfully generated {len(records)} sample documents with ground-truth in {csv_file}")
    return csv_file


if __name__ == "__main__":
    build_benchmark_dataset(num_samples=40)
