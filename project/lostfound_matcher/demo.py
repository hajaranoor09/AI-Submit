"""Command-line demo: show the top matches (leads) for a few lost / missing reports.

Usage:
    python demo.py                      # 3 random item queries + 2 person queries
    python demo.py --id LI-0007         # a specific report
    python demo.py --text "I lost my dark blue sweatshirt and black bag near F-7" --kind item
"""
import argparse
import os

import pandas as pd

from matcher import Matcher

BANNER = ("NOTE: results are LEADS for authorised human review. They are not confirmation "
          "that two reports concern the same person or object.")


def show(matcher, rid, top_k):
    q = matcher.rows[matcher.id_to_idx[rid]]
    print("=" * 100)
    print(f"QUERY {rid} [{q['kind']}/{q['status']}] {q['area']}, {q['timestamp']}")
    print(f"  {q['clean']}")
    for m in matcher.rank(rid, top_k=top_k):
        print(f"\n  #{m['rank']}  {m['report_id']}   score={m['score']:.3f}   "
              f"(text {m['components']['text']:.2f} | entity {m['components']['entity']:.2f} | "
              f"attr {m['components']['attr']:.2f} | place/time {m['components']['spatiotemporal']:.2f})")
        print(f"      {m['description']}")
        for r in m["reasons"]:
            print(f"      - {r}")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--data", default="data")
    ap.add_argument("--id", help="report id to use as the query, e.g. LI-0007")
    ap.add_argument("--text", help="free-text query (a new, not-yet-stored report)")
    ap.add_argument("--kind", default="item", choices=["item", "person"])
    ap.add_argument("--area", default=None)
    ap.add_argument("--top", type=int, default=3)
    args = ap.parse_args()

    path = os.path.join(args.data, "reports.csv")
    if not os.path.exists(path):
        raise SystemExit("data/reports.csv not found. Run:  python generate_data.py")
    df = pd.read_csv(path)

    if args.text:
        new = pd.DataFrame([{"report_id": "NEW-0001", "kind": args.kind, "status": "lost",
                             "description": args.text, "area": args.area,
                             "timestamp": pd.Timestamp("2026-11-01")}])
        df = pd.concat([df, new], ignore_index=True)
    matcher = Matcher(df)
    print(BANNER)
    if args.text:
        show(matcher, "NEW-0001", args.top)
    elif args.id:
        show(matcher, args.id, args.top)
    else:
        for rid in list(df[(df.kind == "item") & (df.status == "lost")].report_id.sample(3, random_state=1)) + \
                   list(df[(df.kind == "person") & (df.status == "lost")].report_id.sample(2, random_state=1)):
            show(matcher, rid, args.top)


if __name__ == "__main__":
    main()
