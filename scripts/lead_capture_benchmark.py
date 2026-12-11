#!/usr/bin/env python3
"""Reproducible TCO, package-footprint, and buyer-scenario benchmark for Chrome lead capture extensions.

Reads data/lead_capture_extensions_2026.json and prints:
1. 1-year, 3-year, and 5-year entry paid TCO for 1 user (in each vendor's published currency).
2. Chrome Web Store bundle footprint (KiB) and privacy/account posture.
3. Buyer-scenario fit rankings with explicit, auditable scoring rules.

Optional flags:
  --json         Emit machine-readable JSON output.
  --verify-live  HTTP-check every live Chrome Web Store and vendor pricing URL in the dataset.
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from pathlib import Path
from typing import Any

DATA_PATH = Path(__file__).resolve().parent.parent / "data" / "lead_capture_extensions_2026.json"


def load_dataset(path: Path = DATA_PATH) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def format_money(amount: float | None, currency: str) -> str:
    if amount is None:
        return "N/A"
    symbol = "EUR " if currency == "EUR" else "$"
    return f"{symbol}{amount:,.2f}"


def compute_tco_rows(products: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for p in products:
        plans = p["plans"]
        monthly = plans.get("monthly")
        yearly_total = plans.get("yearly_total")
        lifetime = plans.get("lifetime")

        def cost_over_years(years: int) -> tuple[str, float | None]:
            candidates: list[tuple[float, str]] = []
            if lifetime is not None:
                candidates.append((float(lifetime), "One-time"))
            if yearly_total is not None:
                candidates.append((round(float(yearly_total) * years, 2), "Annual"))
            if monthly is not None:
                candidates.append((round(float(monthly) * 12 * years, 2), "Monthly"))
            if not candidates:
                return ("Custom", None)
            best_cost, label = min(candidates, key=lambda x: x[0])
            return (label, best_cost)

        _, y1 = cost_over_years(1)
        _, y3 = cost_over_years(3)
        best_label, y5 = cost_over_years(5)
        rows.append(
            {
                "id": p["id"],
                "name": p["name"],
                "entry_plan": p["entry_plan_name"],
                "best_path": best_label,
                "currency": p["currency"],
                "y1": y1,
                "y3": y3,
                "y5": y5,
                "package_kib": p["package_kib"],
                "package_display": p["package_display"],
                "requires_account": p["requires_account"],
                "zero_data_collection": p["zero_data_collection"],
            }
        )
    return rows


def score_scenarios(products: list[dict[str, Any]]) -> dict[str, list[tuple[str, int]]]:
    """Transparent integer rubric for six concrete buyer workflows."""
    scenarios: dict[str, list[tuple[str, int]]] = {}

    def rank(fn) -> list[tuple[str, int]]:
        scored = [(p["name"], int(fn(p))) for p in products]
        return sorted(scored, key=lambda x: (-x[1], x[0]))

    # 1. Solo freelancer capturing leads from any website with no CRM account and one-time cost
    scenarios["no_account_local_freelance_capture"] = rank(
        lambda p: (
            (35 if not p["requires_account"] else 0)
            + (25 if p["zero_data_collection"] else 0)
            + (20 if p["has_any_page_text_capture"] else 0)
            + (10 if p["has_built_in_pipeline"] else 0)
            + (10 if p["plans"].get("lifetime") is not None else 0)
        )
    )

    # 2. All-in-one B2B contact database + built-in outbound sequences
    scenarios["all_in_one_b2b_database_and_sequences"] = rank(
        lambda p: (
            (35 if p["has_contact_database"] else 0)
            + (25 if p["has_built_in_pipeline"] else 0)
            + (20 if p["has_direct_phone_enrichment"] else 0)
            + (10 if p["has_domain_email_finder"] else 0)
            + (10 if (p["cws_users_approx"] or 0) >= 500000 else 0)
        )
    )

    # 3. Domain-based email lookup and verification with unlimited team seats
    scenarios["domain_email_finder_and_verifier"] = rank(
        lambda p: (
            (35 if p["has_domain_email_finder"] else 0)
            + (25 if (p["cws_rating"] or 0) >= 4.7 else 0)
            + (20 if not p["has_direct_phone_enrichment"] and p["has_contact_database"] else 0)
            + (10 if p["plans"].get("yearly_total") is not None and p["plans"]["yearly_total"] <= 420 else 0)
            + (10 if (p["cws_users_approx"] or 0) >= 500000 else 0)
        )
    )

    # 4. Direct-dial B2B phone numbers on LinkedIn and company websites
    scenarios["direct_dial_b2b_phone_enrichment"] = rank(
        lambda p: (
            (40 if p["has_direct_phone_enrichment"] else 0)
            + (20 if p["has_contact_database"] else 0)
            + (15 if p["has_domain_email_finder"] else 0)
            + (15 if p["package_kib"] is not None and p["package_kib"] <= 1000 else 0)
            + (10 if (p["cws_users_approx"] or 0) >= 400000 else 0)
        )
    )

    # 5. One-click LinkedIn-to-CRM sync (HubSpot, Salesforce, Pipedrive, Copper) with waterfall enrichment
    scenarios["linkedin_to_crm_sync_overlay"] = rank(
        lambda p: (
            (40 if p["has_native_crm_sync"] and p["id"] == "surfe" else (20 if p["has_native_crm_sync"] else 0))
            + (25 if p["has_direct_phone_enrichment"] else 0)
            + (20 if p["has_webhook_export"] else 0)
            + (15 if p["cws_listed"] and (p["cws_rating"] or 0) >= 4.4 else 0)
        )
    )

    # 6. Automated LinkedIn invitation and multi-channel cold outreach campaigns
    scenarios["automated_linkedin_outreach_campaigns"] = rank(
        lambda p: (
            (55 if p["has_linkedin_automation"] else 0)
            + (25 if p["has_built_in_pipeline"] else 0)
            + (20 if p["has_webhook_export"] else 0)
        )
    )

    return scenarios


def verify_live_urls(products: list[dict[str, Any]]) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    headers = {
        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/130.0.0.0 Safari/537.36",
        "Accept-Language": "en-US,en;q=0.9",
    }
    for p in products:
        for field in ("cws_url", "pricing_url"):
            url = p.get(field)
            if not url:
                continue
            status: int | str
            try:
                req = urllib.request.Request(url, headers=headers)
                with urllib.request.urlopen(req, timeout=15) as resp:
                    status = resp.status
            except Exception as exc:  # pragma: no cover - network dependent
                status = f"ERR: {exc}"
            results.append({"product": p["id"], "field": field, "url": url, "status": status})
    return results


def print_report(dataset: dict[str, Any], tco_rows: list[dict[str, Any]], scenarios: dict[str, list[tuple[str, int]]]) -> None:
    print(f"Verified date: {dataset['verified_date']}")
    print(f"{dataset['disclosure']}\n")

    print("=== Entry Paid TCO (1 User) and Bundle Footprint ===")
    header = f"{'Product':<26} {'Plan':<10} {'Best Path':<10} {'1-Yr':>12} {'3-Yr':>12} {'5-Yr':>12} {'Size':>12} {'No Account?':>12}"
    print(header)
    print("-" * len(header))
    for r in tco_rows:
        no_acct = "Yes" if not r["requires_account"] else "No"
        print(
            f"{r['name']:<26} {r['entry_plan']:<10} {r['best_path']:<10} "
            f"{format_money(r['y1'], r['currency']):>12} "
            f"{format_money(r['y3'], r['currency']):>12} "
            f"{format_money(r['y5'], r['currency']):>12} "
            f"{r['package_display']:>12} {no_acct:>12}"
        )

    print("\n=== Buyer-Scenario Winners ===")
    for name, ranked in scenarios.items():
        top = f"{ranked[0][0]} ({ranked[0][1]})"
        runner = f"{ranked[1][0]} ({ranked[1][1]})"
        print(f"- {name}: #1 {top} | #2 {runner}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Benchmark Chrome lead capture extensions from verified 2026 data.")
    parser.add_argument("--json", action="store_true", help="Print results as JSON.")
    parser.add_argument("--verify-live", action="store_true", help="HTTP-check all CWS and pricing URLs in the dataset.")
    args = parser.parse_args(argv)

    dataset = load_dataset()
    products = dataset["products"]
    tco_rows = compute_tco_rows(products)
    scenarios = score_scenarios(products)
    live_checks = verify_live_urls(products) if args.verify_live else None

    if args.json:
        out: dict[str, Any] = {
            "verified_date": dataset["verified_date"],
            "tco_rows": tco_rows,
            "scenarios": scenarios,
        }
        if live_checks is not None:
            out["live_checks"] = live_checks
        print(json.dumps(out, indent=2))
    else:
        print_report(dataset, tco_rows, scenarios)
        if live_checks is not None:
            print("\n=== Live URL Verification ===")
            for item in live_checks:
                print(f"- [{item['status']}] {item['product']} ({item['field']}): {item['url']}")

    if live_checks is not None and any(item["status"] != 200 for item in live_checks):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
