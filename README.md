# marketing-intel

Scrape a company homepage with Playwright and score its marketing messaging with Claude.

## Setup

```bash
pip install -r requirements.txt
playwright install chromium
export ANTHROPIC_API_KEY=your_key_here
```

## Usage

```bash
# Print markdown report to terminal
python marketing_intel.py "Stripe" https://stripe.com

# Save report to a file
python marketing_intel.py "Linear" https://linear.app --output linear-report.md

# Output raw JSON
python marketing_intel.py "Notion" https://notion.so --json

# Scrape only (no Claude analysis)
python marketing_intel.py "Figma" https://figma.com --scrape-only
```

## Output

Each report includes:

- **Scraped signals** — headline, subheadline, primary CTA, nav structure, persona language
- **Messaging scores** (1–10) — value proposition clarity, ICP specificity, messaging differentiation
- **Score rationale** — why each score was given
- **Top 3 recommendations** — specific, actionable improvements

## Requirements

- Python 3.9+
- `ANTHROPIC_API_KEY` environment variable set
