# money-dashboard: guide for coding agents

A local net-worth dashboard. `tracker.py` reads `data/holdings.json` and `data/plan.json`,
prices everything from public sources, and writes `dashboard.html`. `render.py` is the page.
Python 3.9+, standard library only.

## Privacy rules (hard)

- `data/`, `demo/`, `logs/`, `dashboard.html` and `.private-patterns` hold personal data.
  Never commit, upload, paste into an issue, or send them to any service.
- Never put a user's real names, amounts, account numbers, employers or places into code,
  comments, tests, examples, docs or commit messages. Examples use the made-up sample person.
- Before any commit run `scripts/check-private.sh --all`. If it blocks, fix the cause; never bypass it.
- Network calls send only ticker symbols and AMFI scheme codes. Keep it that way.

## Updating data/holdings.json from screenshots

The user sends screenshots of broker, fund, bank or exchange apps. For each:

1. **Stocks**: `{name, symbol, qty, invested_inr}`. Symbol is Yahoo's (`INFY.NS`, `500209.BO`).
   Verify an unknown symbol with `https://query2.finance.yahoo.com/v1/finance/search?q=<name>`.
   For ESOPs, `invested_inr` is the fair market value on the exercise date times the shares
   (that is the tax cost), not zero.
2. **Mutual funds**: `{name, scheme_code, units, invested_inr}`. Find the Direct/Regular Growth
   scheme code at `https://api.mfapi.in/mf/search?q=<name>`. Apps show value, not units:
   units = current value / the NAV the app used (the latest NAV dated on or before the screenshot,
   from `https://api.mfapi.in/mf/<code>`). Set `mf_as_of` to the screenshot date.
3. **SIPs**: `sips` `{scheme_code, amount, day}` and `stock_sips` `{symbol, qty, day}`. The tracker
   adds instalments after `mf_as_of` / `as_of` automatically, so do not add them by hand too.
4. **Cash**: `{name, key, balance_inr, as_of, rate_pct, monthly_add_inr, add_day, access}`.
5. **Loans**: `{name, key, outstanding_inr, as_of, rate_pct, payment_inr, payment_day,
   interest_day, emi_inr}` from the latest statement.
6. **Property**: `{name, key, value_inr, basis}`, the user's own estimate.
7. Set `as_of` to the screenshot date, run `python3 tracker.py --no-notify`, and compare the
   dashboard totals with the app's totals. Report any mismatch instead of forcing it.

Ask before guessing a quantity, a cost basis, or which account a screenshot belongs to.

## Code map

- `tracker.py`: price sources (Yahoo chart API, mfapi.in), monthly rules (SIPs, deposits),
  loan model and payoff projection, suggestions from `plan.json`, history, notification.
- `render.py`: the HTML page; one 12-column grid, colour only on data, light and dark.
- `tests/test_core.py`: offline tests. Run `python3 -m unittest discover -s tests`.
- `scripts/`: `setup.sh` (macOS, Linux), `setup.ps1` (Windows), uninstall scripts, privacy check.
- Keep it cross-platform: no `%-d`-style strftime flags, always `encoding="utf-8"` on file I/O, `pathlib` paths.
