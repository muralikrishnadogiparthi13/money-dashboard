#!/usr/bin/env python3
"""money-dashboard: a local, private net-worth dashboard for Indian investors.

Reads data/holdings.json and data/plan.json, prices every holding from free public
sources (Yahoo Finance chart API for NSE/BSE/US/crypto/FX, mfapi.in for AMFI NAVs),
appends a snapshot to data/history.csv, writes data/latest.json and dashboard.html,
and shows a desktop notification. No broker login, no trading access, no server.

Usage:
  python3 tracker.py               refresh with your data in ./data
  python3 tracker.py --no-notify   same, without the macOS notification
  python3 tracker.py --demo        render the sample person from ./examples into ./demo
  python3 tracker.py --open        refresh, then open the dashboard in your default browser
Works on macOS, Windows and Linux (Python 3.9+, standard library only).
"""
import csv
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
import urllib.request
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from render import inr, render

ROOT = Path(__file__).resolve().parent
UA = {"User-Agent": "Mozilla/5.0"}
SYNC_AFTER_DAYS = 35
BIG_MOVE_PCT = 3.0
UTC = dt.timezone.utc


class Paths:
    def __init__(self, demo=False):
        if demo:
            self.src = ROOT / "examples"
            self.out = ROOT / "demo"
            self.holdings = self.src / "holdings.example.json"
            self.plan = self.src / "plan.example.json"
        else:
            self.src = self.out = Path(os.environ.get("MONEY_DATA_DIR", ROOT / "data"))
            self.holdings = self.src / "holdings.json"
            self.plan = self.src / "plan.json"
        self.history = self.out / "history.csv"
        self.latest = self.out / "latest.json"
        self.dashboard = (self.out if demo else ROOT) / "dashboard.html"


# ---------------------------------------------------------------- price sources

def fetch_json(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.load(r)


_yahoo_cache = {}


def yahoo(symbol):
    """Return (last_price, prev_session_close, price_date in exchange time)."""
    if symbol in _yahoo_cache:
        return _yahoo_cache[symbol]
    m = fetch_json(
        f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?range=1d&interval=1d"
    )["chart"]["result"][0]["meta"]
    last = m["regularMarketPrice"]
    prev = m.get("chartPreviousClose") or last
    day = dt.datetime.fromtimestamp(m["regularMarketTime"] + m.get("gmtoffset", 0), UTC).date()
    _yahoo_cache[symbol] = (float(last), float(prev), str(day))
    return _yahoo_cache[symbol]


def yahoo_closes(symbol, start, end):
    """[(date, close)] oldest first, exchange dates, for start <= date <= end."""
    p1 = int(dt.datetime.combine(start, dt.time()).timestamp())
    p2 = int(dt.datetime.combine(end + dt.timedelta(days=1), dt.time()).timestamp())
    d = fetch_json(f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
                   f"?period1={p1}&period2={p2}&interval=1d")["chart"]["result"][0]
    off = d["meta"].get("gmtoffset", 0)
    return [(dt.datetime.fromtimestamp(t + off, UTC).date(), float(c))
            for t, c in zip(d.get("timestamp") or [], d["indicators"]["quote"][0]["close"]) if c is not None]


_mf_cache = {}


def mf_history(code):
    """[(date, nav)] newest first."""
    if code not in _mf_cache:
        _mf_cache[code] = [
            (dt.datetime.strptime(r["date"], "%d-%m-%Y").date(), float(r["nav"]))
            for r in fetch_json(f"https://api.mfapi.in/mf/{code}")["data"]
        ]
    return _mf_cache[code]


def mf_nav(code):
    hist = mf_history(code)
    (day, last), (_, prev) = hist[0], hist[1] if len(hist) > 1 else hist[0]
    return last, prev, str(day)


def prefetch(h):
    """Warm both caches in parallel; failures are retried and reported by price()."""
    jobs = [(yahoo, x["symbol"]) for k in ("stocks", "us_stocks", "crypto") for x in h.get(k, [])]
    jobs += [(yahoo, "USDINR=X")] + [(mf_history, m["scheme_code"]) for m in h.get("mutual_funds", [])]

    def run(job):
        try:
            job[0](job[1])
        except Exception:
            pass

    with ThreadPoolExecutor(max_workers=12) as ex:
        list(ex.map(run, jobs))


# ---------------------------------------------------------------- monthly rules

def sip_dates(day, after, until):
    """Dates d with after < d <= until on the given day of each month (clamped to 28)."""
    y, m = after.year, after.month
    while True:
        d = dt.date(y, m, min(day, 28))
        if d > until:
            return
        if d > after:
            yield d
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)


def sip_additions(h, today, errors):
    """Fund units and cost from SIP instalments since mf_as_of, keyed by scheme code.

    Each instalment is allotted at the first NAV dated on or after the SIP date;
    one whose NAV is not published yet waits for the next run.
    """
    after = dt.date.fromisoformat(h.get("mf_as_of", h["as_of"]))
    out = {}
    for s in h.get("sips", []):
        for d in sip_dates(s["day"], after, today):
            try:
                navs = [n for nd, n in reversed(mf_history(s["scheme_code"])) if nd >= d]
            except Exception as e:
                errors.append(f"SIP {s['scheme_code']} {d}: {e}")
                continue
            if not navs:
                continue
            o = out.setdefault(s["scheme_code"], {"units": 0.0, "cost": 0.0, "count": 0})
            o["units"] += s["amount"] / navs[0]
            o["cost"] += s["amount"]
            o["count"] += 1
    return out


def stock_sip_additions(h, today, errors):
    """Shares and cost from stock SIPs since as_of, keyed by symbol.

    Each instalment buys at the close of the first trading day on or after the SIP date;
    one whose trading day has not closed yet waits for the next run.
    """
    after = dt.date.fromisoformat(h["as_of"])
    out = {}
    for s in h.get("stock_sips", []):
        dates = list(sip_dates(s["day"], after, today))
        if not dates:
            continue
        try:
            closes = yahoo_closes(s["symbol"], dates[0], today)
        except Exception as e:
            errors.append(f"stock SIP {s['symbol']}: {e}")
            continue
        for d in dates:
            px = next((c for cd, c in closes if cd >= d and (cd < today or dt.datetime.now().hour >= 16)), None)
            if px is None:
                continue
            o = out.setdefault(s["symbol"], {"qty": 0, "cost": 0.0, "count": 0})
            o["qty"] += s["qty"]
            o["cost"] += s["qty"] * px
            o["count"] += 1
    return out


def cash_balance(c, today):
    """(value, principal, daily interest): monthly deposits plus simple daily interest since the reported balance."""
    start = dt.date.fromisoformat(c["as_of"])
    deposits = {d: c.get("monthly_add_inr", 0) for d in sip_dates(c.get("add_day", 1), start, today)}
    bal, interest, deposited = float(c["balance_inr"]), 0.0, 0.0
    d = start
    while d < today:
        d += dt.timedelta(days=1)
        if d in deposits:
            bal += deposits[d]
            deposited += deposits[d]
        interest += bal * c["rate_pct"] / 100 / 365
    return bal + interest, c["balance_inr"] + deposited, bal * c["rate_pct"] / 100 / 365


# ---------------------------------------------------------------- holdings

def load_previous_prices(paths):
    if paths.latest.exists():
        return {r["key"]: r for r in json.loads(paths.latest.read_text(encoding="utf-8"))["rows"]}
    return {}


def price(key, fn, arg, prev_rows, errors):
    try:
        return (*fn(arg), False)
    except Exception as e:  # keep running on one bad source; reuse last price
        errors.append(f"{key}: {e}")
        old = prev_rows.get(key)
        if old and old.get("price") is not None:
            return old["price"], old["price"], old["price_date"], True
        return None, None, None, True


def build_rows(h, paths, today):
    prev_rows = load_previous_prices(paths)
    errors, rows = [], []
    fx, fx_prev, _, _ = price("USDINR", yahoo, "USDINR=X", prev_rows, errors)

    def add(cls, key, name, qty, p, pp, pdate, stale, invested, mult=1.0, mult_prev=1.0, note=None):
        if p is None:
            rows.append(dict(cls=cls, key=key, name=name, qty=qty, price=None, price_date=None,
                             value=0.0, day_change=0.0, invested=invested, stale=True, note=note))
            return
        value = qty * p * mult
        rows.append(dict(cls=cls, key=key, name=name, qty=qty, price=p, price_date=pdate,
                         value=value, day_change=value - qty * pp * mult_prev,
                         invested=invested, stale=stale, note=note))

    ssips = stock_sip_additions(h, today, errors)
    for s in h.get("stocks", []):
        p, pp, d, st = price(s["symbol"], yahoo, s["symbol"], prev_rows, errors)
        extra = ssips.get(s["symbol"], {"qty": 0, "cost": 0.0, "count": 0})
        note = s.get("note")
        if extra["count"]:
            note = f"Includes {extra['count']} SIP share(s) bought since {h['as_of']}"
        cost = None if s.get("invested_inr") is None else s["invested_inr"] + extra["cost"]
        add("Indian stocks", s["symbol"], s["name"], s["qty"] + extra["qty"], p, pp, d, st, cost, note=note)

    sips = sip_additions(h, today, errors)
    for m in h.get("mutual_funds", []):
        key = f"MF{m['scheme_code']}"
        p, pp, d, st = price(key, mf_nav, m["scheme_code"], prev_rows, errors)
        extra = sips.get(m["scheme_code"], {"units": 0.0, "cost": 0.0, "count": 0})
        note = (f"Includes {extra['count']} SIP instalment(s) since {h.get('mf_as_of', h['as_of'])}"
                if extra["count"] else m.get("note"))
        add("Mutual funds", key, m["name"], m["units"] + extra["units"], p, pp, d, st,
            m["invested_inr"] + extra["cost"], note=note)

    for u in h.get("us_stocks", []):
        p, pp, d, st = price(u["symbol"], yahoo, u["symbol"], prev_rows, errors)
        invested = u["invested_usd"] * fx if fx else None
        add("US stocks", u["symbol"], u["name"], u["qty"], p, pp, d, st, invested,
            mult=fx or 0, mult_prev=fx_prev or 0, note=u.get("note"))

    for c in h.get("cash", []):
        value, principal, daily = cash_balance(c, today)
        rows.append(dict(cls="Cash", key=c["key"], name=c["name"], qty=c["balance_inr"], price=1.0,
                         price_date=c["as_of"], value=value, day_change=daily, invested=principal,
                         stale=False, note=c.get("note"), rate_pct=c["rate_pct"],
                         access=c.get("access", "Instant")))

    for c in h.get("crypto", []):
        p, pp, d, st = price(c["symbol"], yahoo, c["symbol"], prev_rows, errors)
        add("Crypto", c["symbol"], c["name"], c["qty"], p, pp, d, st, c.get("invested_inr"), note=c.get("note"))
    return rows, errors, fx


# ---------------------------------------------------------------- loans

def _loan_month_events(start, end, pay_day, int_day):
    """(date, kind) for payments and interest debits with start < date <= end, in order."""
    ev = [(d, "pay") for d in sip_dates(pay_day, start, end)]
    ev += [(d, "int") for d in sip_dates(int_day, start, end)]
    return sorted(ev)


def _run_loan(balance, rate_pct, start, end, payment, pay_day, int_day):
    interest = 0.0
    for _, kind in _loan_month_events(start, end, pay_day, int_day):
        if kind == "pay":
            balance = max(0.0, balance - payment)
        else:
            i = balance * rate_pct / 1200
            balance += i
            interest += i
    return balance, interest


def _payoff(balance, rate_pct, start, payment, pay_day, int_day):
    """Month-by-month path until the balance reaches zero. Returns (path, end_date, interest)."""
    path, interest, d = [(start, balance)], 0.0, start
    for _ in range(600):
        nxt = dt.date(d.year + (d.month == 12), d.month % 12 + 1, 1)
        balance, i = _run_loan(balance, rate_pct, d, nxt + dt.timedelta(days=27), payment, pay_day, int_day)
        interest += i
        d = nxt + dt.timedelta(days=27)
        path.append((d, balance))
        if balance <= 0:
            return path, d, interest
    return path, None, interest


def loan_status(loan, today):
    """Estimate today's outstanding from the last reported balance, then project the payoff.

    Model: the payment lands on payment_day, the bank debits a month's interest
    (rate / 12 on the balance) on interest_day.
    """
    as_of = dt.date.fromisoformat(loan["as_of"])
    r, pd_, idy = loan["rate_pct"], loan["payment_day"], loan["interest_day"]
    prepay = loan.get("prepay_test_inr", 100000)
    now, _ = _run_loan(loan["outstanding_inr"], r, as_of, today, loan["payment_inr"], pd_, idy)
    path, end, interest = _payoff(now, r, today, loan["payment_inr"], pd_, idy)
    emi_path, emi_end, emi_interest = _payoff(now, r, today, loan["emi_inr"], pd_, idy)
    _, pre_end, pre_interest = _payoff(max(0.0, now - prepay), r, today, loan["payment_inr"], pd_, idy)

    def months(a, b):
        return (b.year - a.year) * 12 + b.month - a.month if a and b else None

    return dict(
        name=loan["name"], key=loan["key"], note=loan.get("note"), rate_pct=r, rate_type=loan.get("rate_type"),
        reported=loan["outstanding_inr"], reported_on=loan["as_of"], outstanding=now,
        payment=loan["payment_inr"], emi=loan["emi_inr"], prepay_test=prepay,
        payoff=str(end) if end else None, months_left=months(today, end), interest_left=interest,
        emi_payoff=str(emi_end) if emi_end else None, emi_interest_left=emi_interest,
        prepay_months_saved=months(pre_end, end), prepay_interest_saved=interest - pre_interest,
        path=[(str(d), round(b)) for d, b in path],
        emi_path=[(str(d), round(b)) for d, b in emi_path],
    )


# ---------------------------------------------------------------- summary and advice

def summarise(rows, focus_symbol=None):
    total = sum(r["value"] for r in rows)
    day = sum(r["day_change"] for r in rows)
    with_cost = [r for r in rows if r["invested"] is not None]
    invested = sum(r["invested"] for r in with_cost)
    pnl = sum(r["value"] for r in with_cost) - invested
    classes = {}
    for r in rows:
        c = classes.setdefault(r["cls"], {"value": 0.0, "day_change": 0.0})
        c["value"] += r["value"]
        c["day_change"] += r["day_change"]
    focus = next((r["value"] for r in rows if r["key"] == focus_symbol), 0.0) if focus_symbol else 0.0
    return dict(total=total, day_change=day, day_pct=100 * day / (total - day) if total - day else 0,
                invested=invested, pnl=pnl, pnl_pct=100 * pnl / invested if invested else 0,
                classes=classes, focus_value=focus, focus_pct=100 * focus / total if total else 0)


def emergency_fund(plan, rows):
    ef = plan.get("emergency_fund")
    if not ef:
        return None
    have = sum(r["value"] for r in rows if r["key"] in ef["keys"])
    return dict(have=have, target=ef["target_inr"], monthly=ef["monthly_inr"])


def suggestions(plan, rows, s, today):
    """Rule-based suggestions from plan.json. Returns (items, urgent_count).

    Each item is {kind, text, days?}. Urgent = a deadline within 14 days.
    """
    by_key = {r["key"]: r for r in rows}
    classes = {r["cls"] for r in rows if r["value"] > 0}
    items, urgent = [], 0

    for d in plan.get("deadlines", []):
        due, start = dt.date.fromisoformat(d["due"]), dt.date.fromisoformat(d["from"])
        if not start <= today <= due:
            continue
        if d.get("if_class_present") and d["if_class_present"] not in classes:
            continue
        days = (due - today).days
        urgent += days <= 14
        items.append(dict(kind="Deadline", text=d["text"], days=days))

    ef = emergency_fund(plan, rows)
    if ef and ef["have"] < ef["target"]:
        gap = ef["target"] - ef["have"]
        months = int(-(-gap // ef["monthly"])) if ef["monthly"] else None
        in_two_years = int(-(-gap // 24 // 1000) * 1000)
        if months is None:
            pace = f"Nothing is going in each month. To finish in 2 years, put {inr(in_two_years)}/month."
        elif ef["monthly"] >= in_two_years:
            done = dt.date(today.year + (today.month - 1 + months) // 12, (today.month - 1 + months) % 12 + 1, 1)
            pace = f"On track: at {inr(ef['monthly'])}/month you reach it in {months} months ({done:%b %Y})."
        else:
            pace = (f"At {inr(ef['monthly'])}/month it takes {months} more months ({months / 12:.1f} years). "
                    f"To finish in 2 years, put {inr(in_two_years)}/month.")
        items.append(dict(kind="Emergency fund", text=(
            f"{inr(ef['have'])} of {inr(ef['target'])} ({100 * ef['have'] / ef['target']:.0f}%). {pace} "
            f"Put lump sums (bonus, refunds) here first.")))
        cap = plan["emergency_fund"].get("instant_cap_inr")
        instant = sum(r["value"] for r in rows if r["cls"] == "Cash" and r["key"] in plan["emergency_fund"]["keys"])
        if cap and instant > cap:
            items.append(dict(kind="Emergency fund", text=(
                f"Instant cash is {inr(instant)}, above your {inr(cap)} instant layer. Consider sending the "
                f"monthly top-up to an arbitrage fund instead: equity taxation usually beats savings interest "
                f"taxed at your slab.")))

    focus = (plan.get("focus") or {}).get("symbol")
    base = s["total"] - by_key.get(focus, {}).get("value", 0)
    limit = plan.get("theme_limit_pct", 25)
    for theme, keys in plan.get("themes", {}).items():
        v = sum(by_key[k]["value"] for k in keys if k in by_key)
        pct = 100 * v / base if base else 0
        if pct > limit:
            items.append(dict(kind="Concentration", text=(
                f"{theme} is {pct:.0f}% of your money {plan.get('theme_base', '')} "
                f"(limit {limit}%). Send new money elsewhere.")))

    losses = [(by_key[k]["name"], by_key[k]["value"] - by_key[k]["invested"])
              for k in plan.get("tax_loss_candidates", [])
              if k in by_key and by_key[k]["invested"] is not None
              and by_key[k]["value"] < by_key[k]["invested"]]
    if losses:
        total = sum(l for _, l in losses)
        items.append(dict(kind="Tax loss", text=(
            "Sell to book " + inr(-total) + " of losses that cut tax on gains: "
            + ", ".join(f"{n} ({inr(l)})" for n, l in losses) + ".")))

    for t in plan.get("open_items", []):
        items.append(dict(kind="Open plan item", text=t))
    return items, urgent


HISTORY_KEYS = ["date", "total", "day_change", "pnl", "Indian stocks", "Mutual funds", "US stocks",
                "Crypto", "Cash", "property", "loan", "net_worth"]


def append_history(paths, today, s, extra):
    paths.history.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    if paths.history.exists():
        rows = [r for r in csv.DictReader(paths.history.open(encoding="utf-8")) if r["date"] != today]
    rows.append(dict(date=today, total=round(s["total"]), day_change=round(s["day_change"]),
                     pnl=round(s["pnl"]), **{k: round(v) for k, v in extra.items()},
                     **{k: round(v["value"]) for k, v in s["classes"].items()}))
    with paths.history.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=HISTORY_KEYS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    return rows


def notify(title, msg):
    """Desktop notification on macOS (osascript), Linux (notify-send) and Windows (PowerShell toast)."""
    if sys.platform == "darwin" and shutil.which("osascript"):
        # pass text as argv so ₹ and quotes need no AppleScript escaping
        script = "on run argv\ndisplay notification (item 2 of argv) with title (item 1 of argv)\nend run"
        subprocess.run(["osascript", "-e", script, title, msg], check=False)
    elif sys.platform.startswith("linux") and shutil.which("notify-send"):
        subprocess.run(["notify-send", title, msg], check=False)
    elif sys.platform == "win32" and shutil.which("powershell"):
        ps = ("$t=[Windows.UI.Notifications.ToastNotificationManager,Windows.UI.Notifications,ContentType=WindowsRuntime];"
              "$x=$t::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02);"
              "$n=$x.GetElementsByTagName('text');$n.Item(0).InnerText=$env:MD_TITLE;$n.Item(1).InnerText=$env:MD_MSG;"
              "$t::CreateToastNotifier('money-dashboard').Show([Windows.UI.Notifications.ToastNotification]::new($x))")
        env = dict(os.environ, MD_TITLE=title, MD_MSG=msg)
        subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=False, env=env,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def main(argv):
    for stream in (sys.stdout, sys.stderr):  # a cp1252 log on Windows must not crash on ₹
        if stream is not None and hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    demo = "--demo" in argv
    paths = Paths(demo)
    if not paths.holdings.exists():
        print(f"No {paths.holdings}. Run scripts/setup.sh, or try: python3 tracker.py --demo")
        return 1
    h = json.loads(paths.holdings.read_text(encoding="utf-8"))
    plan = json.loads(paths.plan.read_text(encoding="utf-8")) if paths.plan.exists() else {}
    now = dt.datetime.now()
    today = now.date().isoformat()

    prefetch(h)
    rows, errors, fx = build_rows(h, paths, now.date())
    s = summarise(rows, (plan.get("focus") or {}).get("symbol"))
    loans = [loan_status(l, now.date()) for l in h.get("loans", [])]
    prop = sum(p["value_inr"] for p in h.get("property", []))
    debt = sum(l["outstanding"] for l in loans)
    worth = dict(property=prop, loan=debt, net_worth=s["total"] + prop - debt)
    paths.out.mkdir(parents=True, exist_ok=True)
    history = append_history(paths, today, s, worth)
    sync_due = not demo and (now.date() - dt.date.fromisoformat(h["as_of"])).days > SYNC_AFTER_DAYS
    items, urgent = suggestions(plan, rows, s, now.date())
    paths.latest.write_text(json.dumps(dict(date=today, usdinr=fx, summary=s, worth=worth,
                                            loans=[{k: v for k, v in l.items() if not k.endswith("path")} for l in loans],
                                            rows=rows, errors=errors),
                                       indent=1, default=str), encoding="utf-8")
    paths.dashboard.write_text(render(
        h=h, plan=plan, rows=rows, s=s, history=history, errors=errors,
        updated=f"{now.day} {now:%b %Y}, {now.hour % 12 or 12}:{now:%M %p}", sync_due=sync_due, items=items,
        ef=emergency_fund(plan, rows), big_move_pct=BIG_MOVE_PCT, loans=loans, worth=worth,
        demo=demo), encoding="utf-8")

    msg = f"{inr(s['total'])} · day {inr(s['day_change'], True)} ({s['day_pct']:+.1f}%)"
    extra = []
    if errors:
        extra.append(f"{len(errors)} price errors")
    if sync_due:
        extra.append("holdings need a sync")
    if urgent:
        extra.append(f"{urgent} deadline(s) within 14 days")
    if "--no-notify" not in argv and not demo:
        notify("Money", msg + (" · " + ", ".join(extra) if extra else ""))
    print(today, msg, *errors, sep="\n")
    print(f"Dashboard: {paths.dashboard}")
    if "--open" in argv:
        webbrowser.open(paths.dashboard.resolve().as_uri())
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
