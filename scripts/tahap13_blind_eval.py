"""Tahap 13 Butir 5: Uji Akurasi AI Berstrata & Pelabelan Buta (20 positif, 20 netral, 20 negatif).

Mode 1 (--export):
  Mengekspor 2 file di data_export/eval/:
  - blind_sample_for_human.csv  (TANPA kolom label AI — isi kolom human_label secara buta)
  - blind_sample_key_PRIVATE.csv (kunci label AI, JANGAN dibuka sebelum pelabelan selesai)

Mode 2 (--score):
  Menghitung confusion matrix 3x3 dan precision per kelas.
  CATATAN STATISTIK: Karena sampel dipilih berstrata berdasarkan label AI, metrik yang sah
  dilaporkan hanyalah PRECISION per kelas (bukan recall/akurasi populasi).
"""

from __future__ import annotations

import argparse
import csv
import random
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from env_utils import get_db_config

EVAL_DIR = Path(__file__).resolve().parent.parent / "data_export" / "eval"
LABELS = ("positif", "netral", "negatif")


def export_blind_sample(per_class: int = 20, seed: int = 42) -> None:
    import psycopg2

    EVAL_DIR.mkdir(parents=True, exist_ok=True)
    conn = psycopg2.connect(**get_db_config())
    sampled: list[tuple[int, str, str, str]] = []
    try:
        with conn.cursor() as cur:
            for lbl in LABELS:
                cur.execute(
                    """
                    SELECT fact_id, nama_rumah_sakit, ulasan_asli, label_sentimen
                    FROM analytics.v_hospital_sentiment_detail
                    WHERE label_sentimen = %s
                    """,
                    (lbl,),
                )
                rows = cur.fetchall()
                rng = random.Random(seed)
                rng.shuffle(rows)
                take = rows[:per_class]
                print(f"Kelas {lbl:7s}: tersedia={len(rows)}, diambil={len(take)}")
                sampled.extend(take)
    finally:
        conn.close()

    random.Random(seed + 1).shuffle(sampled)

    blind_csv = EVAL_DIR / "blind_sample_for_human.csv"
    key_csv = EVAL_DIR / "blind_sample_key_PRIVATE.csv"

    with blind_csv.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["sample_no", "fact_id", "nama_rumah_sakit", "ulasan_asli", "human_label"])
        for idx, (fid, rs, text, _) in enumerate(sampled, start=1):
            w.writerow([idx, fid, rs, text, ""])

    with key_csv.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["sample_no", "fact_id", "ai_label"])
        for idx, (fid, _, _, ai_lbl) in enumerate(sampled, start=1):
            w.writerow([idx, fid, ai_lbl])

    print(f"Selesai ekspor {len(sampled)} sampel buta ke {blind_csv}")
    print("Isi kolom 'human_label' dengan positif/netral/negatif, lalu jalankan --score.")


def score_blind_sample() -> None:
    blind_csv = EVAL_DIR / "blind_sample_for_human.csv"
    key_csv = EVAL_DIR / "blind_sample_key_PRIVATE.csv"
    if not blind_csv.exists() or not key_csv.exists():
        raise FileNotFoundError("Jalankan --export terlebih dahulu.")

    ai_map: dict[str, str] = {}
    with key_csv.open("r", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            ai_map[row["fact_id"]] = row["ai_label"].strip().lower()

    matrix: Counter[tuple[str, str]] = Counter()
    total = 0
    with blind_csv.open("r", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            h = (row.get("human_label") or "").strip().lower()
            if h not in LABELS:
                continue
            a = ai_map.get(row["fact_id"], "")
            if a in LABELS:
                matrix[(a, h)] += 1
                total += 1

    print(f"\n=== HASIL EVALUASI PELABELAN BUTA (n={total}) ===")
    print("Baris = Prediksi AI, Kolom = Label Manusia")
    header_lbl = "AI / Human"
    print(f"{header_lbl:12s} | {'positif':>8s} | {'netral':>8s} | {'negatif':>8s} | {'Precision':>10s}")
    print("-" * 58)
    for a in LABELS:
        row_counts = [matrix[(a, h)] for h in LABELS]
        row_sum = sum(row_counts)
        prec = (100.0 * matrix[(a, a)] / row_sum) if row_sum else 0.0
        print(
            f"{a:12s} | {row_counts[0]:8d} | {row_counts[1]:8d} | {row_counts[2]:8d} | {prec:9.1f}%"
        )
    print("\nCatatan: Laporkan HANYA precision per kelas; jangan klaim recall/akurasi populasi.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluasi akurasi AI dengan pelabelan buta berstrata.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--export", action="store_true", help="Ekspor sampel buta 20/20/20.")
    group.add_argument("--score", action="store_true", help="Hitung confusion matrix & precision per kelas.")
    args = parser.parse_args()
    if args.export:
        export_blind_sample()
    else:
        score_blind_sample()


if __name__ == "__main__":
    main()
