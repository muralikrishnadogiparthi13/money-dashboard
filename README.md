# money-dashboard

A private net-worth dashboard for Indian investors that lives on your computer: macOS, Windows or Linux.

Stocks, mutual funds, US stocks, crypto, cash, property and loans on one page,
priced every morning from free public sources. No broker login, no trading
access, no server, no account. Your numbers stay in a folder on your laptop.

![Dashboard with sample data](docs/screenshot.png)

*The screenshot shows a made-up sample person.*

## What it shows

- **Net worth**: what you own against what you owe, on one scale.
- **Investments and cash**: total value, change since the last market close, profit and loss.
- **Loan payoff**: today's outstanding (estimated from your last balance), the debt-free date,
  the interest still to pay, and a slider to try other monthly payments.
- **Emergency fund**: progress to your target and the monthly pace.
- **Next steps**: rule-based reminders from your own plan: deadlines, concentration limits,
  tax-loss candidates, open to-dos.
- **Holdings**: every position with value, change and P&L.

Monthly SIPs (funds and stocks) and monthly cash top-ups are added automatically on their
dates, so you only update the data when something changes.

## Quick start

Requires Python 3.9+ (standard library only, nothing to install) and git.

```bash
git clone <this repo> money-dashboard
cd money-dashboard
python3 tracker.py --demo --open   # see the sample person
```

Then set up your own copy:

| System | Command | You get |
|---|---|---|
| macOS | `scripts/setup.sh` | daily 7:00 refresh (launchd), **Money.app** on the Desktop |
| Linux | `scripts/setup.sh` | daily 7:00 refresh (cron), **Money** launcher in the app menu and on the Desktop |
| Windows | `powershell -ExecutionPolicy Bypass -File scripts\setup.ps1` | daily 7:00 refresh (Task Scheduler), **Money** shortcut on the Desktop |

On Windows use `python` (or `py`) where this README says `python3`.

Replace the sample values in `data/holdings.json` and `data/plan.json` with yours, then open
**Money**. Each click refreshes prices and opens the dashboard in your browser.

## Keep it up to date with a coding agent

The fastest way to fill and maintain `data/holdings.json` is to let a coding agent
(Claude Code or similar) do it from screenshots of your apps:

> "Here are screenshots of my broker and mutual fund apps. Update data/holdings.json."

[CLAUDE.md](CLAUDE.md) tells the agent the data format, how to derive fund units from
values, and the privacy rules. You review the change; nothing leaves your machine.

## Your data and privacy

- Everything you enter lives in `data/`, which is in `.gitignore`.
- The only network calls are price lookups: ticker symbols to Yahoo Finance and scheme
  codes to mfapi.in. No amounts, names or account details are ever sent.
- Setup installs a pre-commit check (`scripts/check-private.sh`) that refuses
  to commit data files, and also refuses any text matching your own list of private
  strings in `.private-patterns` (names, emails, account numbers, exact amounts).
  Fill that file in if you fork or publish your copy.

## Data files

| File | What it holds |
|---|---|
| `data/holdings.json` | Positions: `stocks`, `mutual_funds` (AMFI scheme codes), `us_stocks`, `crypto`, `cash`, `property`, `loans`, plus `sips` and `stock_sips`. Start from `examples/holdings.example.json`. |
| `data/plan.json` | Rules for Next steps: emergency fund target, focus holding, themes and limits, tax-loss candidates, deadlines, to-dos. Start from `examples/plan.example.json`. |
| `data/history.csv` | One row per day, written by the tracker. Drives the trend chart. |

Find a fund's scheme code at `https://api.mfapi.in/mf/search?q=<fund name>` (pick the
Direct Growth plan you hold). Stocks use Yahoo symbols: `INFY.NS` for NSE, `500209.BO`
for BSE, `AAPL` for US.

## Commands

```bash
python3 tracker.py                    # refresh your dashboard
python3 tracker.py --no-notify        # same, without the desktop notification
python3 tracker.py --demo             # render the sample person
python3 tracker.py --open             # refresh and open the dashboard in your browser
python3 -m unittest discover -s tests # offline tests for the money maths
scripts/check-private.sh --all        # scan the whole tree for private data
scripts/uninstall.sh                  # macOS/Linux: remove the daily job and launcher (keeps data/)
scripts\uninstall.ps1                 # Windows: same
```

## Limits

- Prices come from public endpoints that are not official APIs. They can be delayed,
  wrong, or stop working. The dashboard marks a holding "stale price" when a lookup fails.
- Loan figures are a model: one payment and one interest debit a month at a fixed rate.
  Check them against your bank statement.
- Property value is whatever you enter.
- This is a tracker, not investment advice.

## License

MIT
