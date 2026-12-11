"""Verifikasi end-to-end database & konsistensi sesuai Tahap 9 REVISI 2."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from env_utils import get_db_config


def main() -> None:
    import psycopg2

    conn = psycopg2.connect(**get_db_config())
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM analytics.dim_hospital")
            n_hosp = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM analytics.raw_posts")
            n_raw = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM analytics.fact_sentiment")
            n_fact = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM analytics.raw_posts WHERE is_analyzed = FALSE")
            n_unanalyzed = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM analytics.fact_sentiment WHERE model_version = 'parse_failed'")
            n_pf = cur.fetchone()[0]
            cur.execute(
                """
                SELECT COUNT(*) FROM analytics.fact_sentiment
                WHERE (sentiment_label = 'positif' AND sentiment_score < 0)
                   OR (sentiment_label = 'negatif' AND sentiment_score > 0)
                """
            )
            n_mismatch = cur.fetchone()[0]

            cur.execute(
                """
                SELECT sentiment_label, COUNT(*)
                FROM analytics.fact_sentiment
                GROUP BY 1 ORDER BY 1
                """
            )
            sent_dist = dict(cur.fetchall())

            cur.execute(
                """
                SELECT aspect, COUNT(*), ROUND(AVG(sentiment_score)::NUMERIC, 3)
                FROM analytics.fact_sentiment
                GROUP BY 1 ORDER BY 2 DESC
                """
            )
            asp_dist = cur.fetchall()

            cur.execute(
                """
                SELECT nama_rumah_sakit FROM analytics.v_hospital_summary
                WHERE total_ulasan = 0 ORDER BY nama_rumah_sakit
                """
            )
            zero_rs = [r[0] for r in cur.fetchall()]

            cur.execute(
                """
                SELECT s.nama_rumah_sakit, s.total_ulasan, COUNT(r.id) AS raw_count
                FROM analytics.v_hospital_summary s
                LEFT JOIN analytics.raw_posts r ON r.hospital_name = s.nama_rumah_sakit
                GROUP BY s.nama_rumah_sakit, s.total_ulasan
                HAVING s.total_ulasan <> COUNT(r.id)
                """
            )
            diffs = cur.fetchall()
    finally:
        conn.close()

    pos = sent_dist.get("positif", 0)
    net = sent_dist.get("netral", 0)
    neg = sent_dist.get("negatif", 0)
    nss = ((pos - neg) / n_fact) if n_fact else None
    lainnya_cnt = sum(c for a, c, _ in asp_dist if a == "lainnya")
    lainnya_pct = (100.0 * lainnya_cnt / n_fact) if n_fact else 0.0

    print("=== VERIFIKASI END-TO-END (TAHAP 9) ===")
    print(f"dim_hospital          : {n_hosp} (target: 21)")
    print(f"raw_posts             : {n_raw}")
    print(f"fact_sentiment        : {n_fact} (cocok raw_posts: {n_fact == n_raw})")
    print(f"is_analyzed = false   : {n_unanalyzed}")
    print(f"model parse_failed    : {n_pf}")
    print(f"label_score_mismatch  : {n_mismatch}")
    print(f"Distribusi sentimen   : positif={pos}, netral={net}, negatif={neg}")
    print(f"NSS total (manual)    : {f'{nss:+.4f}' if nss is not None else 'N/A'}")
    print(f"Porsi aspek 'lainnya' : {lainnya_cnt}/{n_fact} ({lainnya_pct:.1f}%)")
    if lainnya_pct > 25:
        print("  [PERINGATAN] Porsi 'lainnya' > 25%, tinjau ulang kategori aspek!")
    print("\nDistribusi Aspek:")
    for asp, cnt, avg_s in asp_dist:
        print(f"  - {asp:22s}: {cnt:4d} (rata skor {avg_s})")
    print(f"\nRS dengan 0 ulasan ({len(zero_rs)}): {', '.join(zero_rs) if zero_rs else '-'}")
    print(f"Selisih v_hospital_summary vs raw_posts: {len(diffs)}")
    for d in diffs:
        print(f"  [SELISIH] {d}")


if __name__ == "__main__":
    main()
