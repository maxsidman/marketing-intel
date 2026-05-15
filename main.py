#!/usr/bin/env python3
"""
marketing-intel — B2B marketing intelligence CLI

Usage:
  python main.py --company "Acme Inc" --url acme.com
  python main.py --company "Stripe" --url stripe.com --output stripe-report.md
  python main.py --company "Linear" --url linear.app --skip linkedin social
  python main.py --company "Notion" --url notion.so --json
"""

import argparse
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone

COLLECTORS = ["website", "linkedin", "social", "news", "competitive"]
ANALYZERS = ["messaging", "channels", "content", "competitive"]


def print_step(msg: str) -> None:
    ts = datetime.now().strftime("%H:%M:%S")
    print(f"  [{ts}] {msg}", file=sys.stderr)


def run_collectors(company: str, url: str, skip: list[str]) -> dict:
    from collectors.website import collect as collect_website
    from collectors.linkedin_ads import collect as collect_linkedin_ads
    from collectors.social import collect as collect_social
    from collectors.news import collect as collect_news
    from collectors.competitive import collect as collect_competitive

    tasks = {}
    if "website" not in skip:
        tasks["website"] = (collect_website, [url])
    if "linkedin" not in skip:
        tasks["linkedin_ads"] = (collect_linkedin_ads, [company, url])
    if "social" not in skip:
        tasks["social_placeholder"] = None  # needs website data first
    if "news" not in skip:
        tasks["news"] = (collect_news, [company])
    if "competitive" not in skip:
        tasks["competitive"] = (collect_competitive, [company, url])

    collected = {}
    # Run website first so social can use its social_links
    if "website" in tasks:
        print_step("Collecting: website")
        fn, args = tasks.pop("website")
        collected["website"] = fn(*args)
        website_error = collected["website"].get("error")
        if website_error:
            print_step(f"  Warning: website collector error — {website_error}")
    else:
        collected["website"] = {"data": {}, "error": "skipped"}

    # Inject social_links from website into social collector
    social_links = collected["website"].get("data", {}).get("social_links", [])

    if "social" not in skip:
        tasks["social"] = (
            lambda c, sl: __import__("collectors.social", fromlist=["collect"]).collect(c, sl),
            [company, social_links],
        )

    # Run remaining collectors in parallel
    results = {}
    with ThreadPoolExecutor(max_workers=4) as executor:
        futures = {}
        for key, task in tasks.items():
            if task is None:
                continue
            fn, args = task
            futures[executor.submit(fn, *args)] = key

        for future in as_completed(futures):
            key = futures[future]
            print_step(f"Collecting: {key.replace('_ads', ' ads')}")
            try:
                results[key] = future.result()
                if results[key].get("error"):
                    print_step(f"  Warning: {key} — {results[key]['error']}")
            except Exception as e:
                results[key] = {"data": {}, "error": str(e)}
                print_step(f"  Error: {key} — {e}")

    collected.update(results)

    # Normalise key name
    if "linkedin_ads" not in collected:
        collected["linkedin_ads"] = {"data": {}, "error": "skipped"}
    if "social" not in collected:
        collected["social"] = {"data": {}, "error": "skipped"}
    if "news" not in collected:
        collected["news"] = {"data": {}, "error": "skipped"}
    if "competitive" not in collected:
        collected["competitive"] = {"data": {}, "error": "skipped"}

    return collected


def run_analyzers(company: str, url: str, collected: dict, skip: list[str]) -> dict:
    from analyzers.messaging import analyze as analyze_messaging
    from analyzers.channels import analyze as analyze_channels
    from analyzers.content import analyze as analyze_content
    from analyzers.competitive import analyze as analyze_competitive

    analyzer_map = {
        "messaging": analyze_messaging,
        "channels": analyze_channels,
        "content": analyze_content,
        "competitive": analyze_competitive,
    }

    analyses = {}
    with ThreadPoolExecutor(max_workers=4) as executor:
        futures = {}
        for name, fn in analyzer_map.items():
            if name not in skip:
                futures[executor.submit(fn, company, url, collected)] = name

        for future in as_completed(futures):
            name = futures[future]
            print_step(f"Analyzing: {name}")
            try:
                analyses[name] = future.result()
                if analyses[name].get("error"):
                    print_step(f"  Warning: {name} analyzer — {analyses[name]['error']}")
            except Exception as e:
                analyses[name] = {"error": str(e)}
                print_step(f"  Error: {name} analyzer — {e}")

    return analyses


def main():
    parser = argparse.ArgumentParser(
        prog="marketing-intel",
        description="B2B marketing intelligence: scrape, analyze, report.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python main.py --company "Stripe" --url stripe.com
  python main.py --company "Linear" --url linear.app --output linear.md
  python main.py --company "Notion" --url notion.so --skip linkedin social
  python main.py --company "Figma" --url figma.com --json
  python main.py --company "HubSpot" --url hubspot.com --collect-only
        """,
    )
    parser.add_argument("--company", required=True, help='Company name, e.g. "Stripe"')
    parser.add_argument("--url", required=True, help="Homepage URL, e.g. stripe.com")
    parser.add_argument("--output", "-o", metavar="FILE", help="Write report to file (default: stdout)")
    parser.add_argument(
        "--skip",
        nargs="+",
        metavar="MODULE",
        default=[],
        choices=COLLECTORS + ANALYZERS,
        help=f"Skip collectors or analyzers: {', '.join(COLLECTORS + ANALYZERS)}",
    )
    parser.add_argument("--json", dest="json_output", action="store_true", help="Output raw JSON instead of markdown")
    parser.add_argument("--collect-only", action="store_true", help="Run collectors only, skip Claude analysis")
    parser.add_argument("--newsapi-key", metavar="KEY", help="NewsAPI.org key for richer news data")

    args = parser.parse_args()

    url = args.url
    if not url.startswith(("http://", "https://")):
        url = "https://" + url

    if not os.environ.get("ANTHROPIC_API_KEY") and not args.collect_only:
        print("Error: ANTHROPIC_API_KEY environment variable not set.", file=sys.stderr)
        print("Set it with: export ANTHROPIC_API_KEY=sk-ant-...", file=sys.stderr)
        sys.exit(1)

    if args.newsapi_key:
        os.environ["NEWSAPI_KEY"] = args.newsapi_key

    print(f"\nmarketing-intel · {args.company} · {url}", file=sys.stderr)
    print("─" * 50, file=sys.stderr)

    # ── Step 1: Collect ──────────────────────────────────────────────────────
    print("\nPhase 1/3 — Collecting data\n", file=sys.stderr)
    collected = run_collectors(args.company, url, args.skip)
    collectors_run = [k for k, v in collected.items() if not v.get("error") or v["error"] == "skipped"]

    if args.collect_only or args.json_output and args.collect_only:
        print(json.dumps(collected, indent=2, default=str))
        return

    # ── Step 2: Analyze ──────────────────────────────────────────────────────
    print("\nPhase 2/3 — Analyzing with Claude\n", file=sys.stderr)
    analyses = run_analyzers(args.company, url, collected, args.skip)

    if args.json_output:
        output = json.dumps({"collected": collected, "analyses": analyses}, indent=2, default=str)
    else:
        # ── Step 3: Generate report ──────────────────────────────────────────
        print("\nPhase 3/3 — Generating report\n", file=sys.stderr)
        from report.generator import generate
        output = generate(
            company=args.company,
            url=url,
            collected=collected,
            analyses=analyses,
            collectors_run=[k for k in collected if collected[k].get("error") != "skipped"],
        )

    if args.output:
        with open(args.output, "w") as f:
            f.write(output)
        print(f"\nReport saved to {args.output}", file=sys.stderr)
    else:
        print(output)

    print("\nDone.", file=sys.stderr)


if __name__ == "__main__":
    main()
