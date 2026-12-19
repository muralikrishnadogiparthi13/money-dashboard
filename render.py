"""HTML dashboard for tracker.py. Pure function of the computed data.

Style: achromatic ledger. Chrome is ink on a stone
ground; the one chart hue marks the main data element (net worth on the balance sheet, the
payoff line); the only other hue is the small change signal on figures.

Grid: 12 columns inside a 1200px canvas, 12px gutter. Two stacked columns (8 + 4 = 12:
net worth and loan | investments, emergency fund, allocation), then full-width rows
(12, 12, 12), so every block lands on both canvas edges.
"""
import datetime as dt
import html
import json

ORDER = ["Indian stocks", "Mutual funds", "Cash", "US stocks", "Crypto"]


def inr(x, sign=False):
    """Format rupees with Indian grouping, e.g. ₹12,34,567."""
    if x is None:
        return "–"
    digits = str(abs(round(x)))
    if len(digits) > 3:
        head, tail = digits[:-3], digits[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        digits = ",".join(parts) + "," + tail
    return ("-" if x < 0 and round(x) != 0 else ("+" if sign and round(x) > 0 else "")) + "₹" + digits


def lakh(x):
    """Short form for tight spots: ₹23.6L, ₹3.25Cr."""
    if abs(x) >= 1e7:
        return f"₹{x / 1e7:.2f}Cr"
    if abs(x) >= 1e5:
        return f"₹{x / 1e5:.1f}L"
    return inr(x)


def tone(x):
    return "up" if x > 0.5 else "down" if x < -0.5 else "flat"


def esc(s):
    return html.escape(str(s))


def nice_date(iso, fmt=None):
    """'15 Oct 2026' by default; fmt is a strftime pattern without platform-specific flags."""
    d = dt.date.fromisoformat(iso)
    return d.strftime(fmt) if fmt else f"{d.day} {d:%b %Y}"


def delta(x, pct=None):
    """Signed change with the small triangle signal; the only hue on most figures."""
    t = tone(x)
    mark = {"up": "▲", "down": "▼", "flat": "•"}[t]
    p = f" ({pct:+.2f}%)" if pct is not None else ""
    return f'<span class="delta {t}"><i aria-hidden="true">{mark}</i>{inr(abs(x)) if t != "flat" else "₹0"}{p}</span>'


def fmt_qty(r):
    q = r["qty"]
    if r["cls"] == "Mutual funds":
        return f"{q:,.3f} units"
    if r["cls"] == "Crypto":
        return f"{q:.6f} {r['key'].split('-')[0]}"
    if r["cls"] == "Cash":
        return f"{r['rate_pct']}% a year · balance {inr(q)} on {nice_date(r['price_date'])}"
    if q == int(q):
        return f"{int(q):,} shares"
    return f"{q:.4f} shares"


# ---------------------------------------------------------------- blocks

def finding(worth, loans):
    loan = loans[0] if loans else None
    text = f"Net worth {lakh(worth['net_worth'])}"
    if loan and loan["payoff"]:
        text += (f"; at {inr(loan['payment'])} a month the loan ends in "
                 f"{nice_date(loan['payoff'], '%b %Y')}")
    return text + "."


def balance_sheet(s, worth, focus_label):
    """Own vs owe on one scale; the blue span on the owe row is net worth."""
    cls = s["classes"]
    focus = s["focus_value"]
    funds = cls.get("Mutual funds", {}).get("value", 0)
    cash = cls.get("Cash", {}).get("value", 0)
    own = [("Property", worth["property"], "o1"), (focus_label or "Focus", focus, "o2"), ("Mutual funds", funds, "o3"),
           ("Cash", cash, "o4"), ("Other", s["total"] - focus - funds - cash, "o5")]
    own = [o for o in own if o[1] > 0]
    total_own = sum(v for _, v, _ in own)
    nw = worth["net_worth"]

    def seg(name, v, c):
        lab = f'<b>{esc(name)}</b><span>{lakh(v)}</span>' if v / total_own >= 0.09 else ""
        return f'<div class="seg {c}" style="flex:{v:.0f}" title="{esc(name)}: {inr(v)}">{lab}</div>'

    own_row = "".join(seg(n, v, c) for n, v, c in own)
    owe_row = seg("Loans", worth["loan"], "owe") + seg("Net worth", max(nw, 0), "nw")
    legend = "".join(f'<li><span class="sw {c}"></span>{esc(n)}<em>{inr(v)}</em></li>' for n, v, c in own)
    return f"""
    <div class="sheet" role="img" aria-label="Own {inr(total_own)}, owe {inr(worth['loan'])}, net worth {inr(nw)}">
      <div class="sheet-row"><div class="sheet-k">Own</div><div class="sheet-bar">{own_row}</div><div class="sheet-v">{lakh(total_own)}</div></div>
      <div class="sheet-row"><div class="sheet-k">Owe</div><div class="sheet-bar">{owe_row}</div><div class="sheet-v">{lakh(worth['loan'])}</div></div>
    </div>
    <ul class="sheet-legend">{legend}<li><span class="sw owe"></span>Loans<em>{inr(worth['loan'])}</em></li></ul>"""


def net_worth_card(s, worth, focus_label, property_basis):
    return f"""
  <section class="card span8" aria-labelledby="nw-h">
    <div class="card-head"><h2 id="nw-h">Net worth</h2><span class="hint">What you own minus what you owe</span></div>
    <div class="hero-fig">{inr(worth['net_worth'])}</div>
    <p class="hero-sub">{inr(worth['property'])} property + {inr(s['total'])} investments and cash − {inr(worth['loan'])} loans</p>
    {balance_sheet(s, worth, focus_label)}
    <p class="fine">{esc(property_basis)}</p>
  </section>"""


def today_card(s, h, focus_label):
    focus_row = (f'<div><dt>{esc(focus_label)} share of this total</dt><dd>{s["focus_pct"]:.0f}%</dd></div>'
                 if focus_label else "")
    return f"""
  <section class="card span4" aria-labelledby="inv-h">
    <div class="card-head"><h2 id="inv-h">Investments and cash</h2></div>
    <div class="kpi">{inr(s['total'])}</div>
    <div class="kpi-sub">{delta(s['day_change'], s['day_pct'])} <span class="muted">last session</span></div>
    <dl class="facts">
      <div><dt>Profit and loss</dt><dd class="{tone(s['pnl'])}">{inr(s['pnl'], True)} <span class="muted">({s['pnl_pct']:+.1f}%)</span></dd></div>
      <div><dt>Invested</dt><dd>{inr(s['invested'])}</dd></div>
      {focus_row}
      <div><dt>Holdings synced</dt><dd>{nice_date(h['as_of'])}</dd></div>
    </dl>
  </section>"""


def loan_card(loan):
    if not loan:
        return ""
    saved = loan["emi_interest_left"] - loan["interest_left"]
    end = dt.date.fromisoformat(loan["payoff"]) if loan["payoff"] else None
    emi_end = dt.date.fromisoformat(loan["emi_payoff"]) if loan["emi_payoff"] else None
    sooner = (emi_end.year - end.year) * 12 + emi_end.month - end.month if end and emi_end else None
    series = [
        {"name": f"At {inr(loan['payment'])} a month", "cls": "main", "pts": loan["path"]},
        {"name": f"EMI only, {inr(loan['emi'])}", "cls": "cmp", "pts": loan["emi_path"]},
    ]
    legend = "".join(f'<span><i class="ln {x["cls"]}"></i>{esc(x["name"])}</span>' for x in series)
    ymax = max(b for _, b in loan["emi_path"])
    slider_step = 1000 if loan["emi"] < 50000 else 5000
    slider_min = -(-loan["emi"] // slider_step) * slider_step
    slider_max = max(slider_min + 20 * slider_step, -(-loan["payment"] * 5 // 2 // slider_step) * slider_step)
    return f"""
  <section class="card span8" aria-labelledby="loan-h">
    <div class="card-head"><h2 id="loan-h">Loan</h2><span class="hint">{esc(loan['name'])} · {loan['rate_pct']}%{(' ' + esc(loan['rate_type'])) if loan.get('rate_type') else ''}</span></div>
    <div class="trio">
      <div><div class="label">Outstanding today, estimated</div><div class="kpi">{inr(loan['outstanding'])}</div>
        <div class="kpi-sub muted">{inr(loan['reported'])} reported on {nice_date(loan['reported_on'])}</div></div>
      <div><div class="label">Debt-free</div><div class="kpi" id="lf-end">{nice_date(loan['payoff'], '%b %Y') if end else '–'}</div>
        <div class="kpi-sub muted"><span id="lf-months">{loan['months_left']}</span> months at <span id="lf-pay">{inr(loan['payment'])}</span> a month</div></div>
      <div><div class="label">Interest still to pay</div><div class="kpi" id="lf-int">{inr(loan['interest_left'])}</div>
        <div class="kpi-sub muted">at {loan['rate_pct']}%, if the rate holds</div></div>
    </div>
    <div class="whatif">
      <label for="lf-slider">Try a monthly payment</label>
      <input type="range" id="lf-slider" min="{slider_min}" max="{slider_max}" step="{slider_step}" value="{loan['payment']}"
        data-start="{loan['path'][0][0]}" data-balance="{loan['outstanding']:.0f}" data-rate="{loan['rate_pct']}"
        data-emi="{loan['emi']}" data-emi-interest="{loan['emi_interest_left']:.0f}" data-emi-end="{loan['emi_payoff']}"
        data-base="{loan['payment']}" aria-describedby="lf-evidence">
      <output for="lf-slider" id="lf-out">{inr(loan['payment'])}</output>
      <button type="button" id="lf-reset" class="ghost">Reset to {inr(loan['payment'])}</button>
    </div>
    <div class="chart-head">{legend}</div>
    <div class="chart grow" id="lf-chart" data-chart='{esc(json.dumps(series))}' data-ymax="{ymax:.0f}"></div>
    <p class="evidence foot" id="lf-evidence" aria-live="polite">Paying <span class="lf-pay">{inr(loan['payment'])}</span> instead of the {inr(loan['emi'])} EMI saves <b id="lf-saved">{inr(saved)}</b> of interest and ends the loan <span id="lf-sooner">{sooner}</span> months sooner.
    <span id="lf-prepay">One extra {inr(loan['prepay_test'])} prepaid now saves another <b>{inr(loan['prepay_interest_saved'])}</b> and {loan['prepay_months_saved']} months.</span></p>
  </section>"""


def emergency_card(ef, rows, plan):
    if not ef:
        return ""
    keys = plan["emergency_fund"]["keys"]
    parts = sorted([r for r in rows if r["key"] in keys], key=lambda r: -r["value"])
    access = {"Mutual funds": "1 to 2 working days"}
    pct = 100 * ef["have"] / ef["target"]
    gap = max(0, ef["target"] - ef["have"])
    per_month = -(-gap // 24 // 1000) * 1000
    lis = "".join(f'<tr><td>{esc(r["name"])}<div class="sub">{esc(r.get("access") or access.get(r["cls"], ""))}</div></td>'
                  f'<td class="num">{inr(r["value"])}</td></tr>' for r in parts)
    return f"""
  <section class="card span4" aria-labelledby="ef-h">
    <div class="card-head"><h2 id="ef-h">Emergency fund</h2><span class="hint">{esc(plan["emergency_fund"].get("label", "Your target"))}</span></div>
    <div class="kpi">{inr(ef['have'])} <span class="of">of {inr(ef['target'])}</span></div>
    <div class="meter" role="meter" aria-valuemin="0" aria-valuemax="100" aria-valuenow="{pct:.0f}" aria-label="{pct:.0f}% of target">
      <span style="width:{max(pct, 1):.1f}%"></span></div>
    <div class="kpi-sub">{pct:.0f}% <span class="muted">· {inr(per_month)} a month finishes it in 2 years</span></div>
    <table class="mini"><tbody>{lis}</tbody></table>
  </section>"""


def steps_card(plan, items):
    if not items:
        return ""
    rows, prev = [], None
    for it in items:
        kind = it["kind"]
        label = "To do" if kind == "Open plan item" else kind
        shown, prev = ("" if kind == prev else label), kind
        badge = ""
        if it.get("days") is not None:
            urgent = " urgent" if it["days"] <= 14 else ""
            badge = f'<span class="pill{urgent}">{it["days"]} days left</span>'
        todo = ' class="todo"' if kind == "Open plan item" else ""
        rows.append(f'<li{todo}><div class="kind">{esc(shown)}</div><div class="text">{esc(it["text"])}</div>{badge}</li>')
    rules = "".join(f"<li>{esc(r)}</li>" for r in plan.get("standing_rules", []))
    return f"""
  <section class="card span12" aria-labelledby="steps-h">
    <div class="card-head"><h2 id="steps-h">Next steps</h2><span class="hint">From your own plan, not registered investment advice</span></div>
    <ul class="steps">{''.join(rows)}</ul>
    <details><summary>Standing rules</summary><ul class="rules">{rules}</ul></details>
  </section>"""


def allocation_card(s):
    present = [c for c in ORDER if c in s["classes"] and s["classes"][c]["value"] > 0]
    top = max(s["classes"][c]["value"] for c in present)
    rows = "".join(f"""
      <li>
        <div class="bl-top"><span>{c}</span><span class="num">{inr(s['classes'][c]['value'])} <span class="muted">{100 * s['classes'][c]['value'] / s['total']:.0f}%</span></span></div>
        <div class="bl-track"><span style="width:{100 * s['classes'][c]['value'] / top:.1f}%"></span></div>
        <div class="bl-sub">{delta(s['classes'][c]['day_change'])} <span class="muted">last session</span></div>
      </li>""" for c in present)
    return f"""
  <section class="card span4" aria-labelledby="alloc-h">
    <div class="card-head"><h2 id="alloc-h">Where the money sits</h2><span class="hint">Excluding property</span></div>
    <ul class="barlist">{rows}</ul>
    <div class="foot total"><span>Total</span><span class="num">{inr(s['total'])}</span></div>
  </section>"""


def trend_card(history):
    pts = [(r["date"], float(r["net_worth"])) for r in history if r.get("net_worth")][-365:]
    if len(pts) < 2:
        body = ('<div class="empty"><div><b>No trend yet.</b><br>The daily run adds one point a day; '
                'the line appears after the next run.</div></div>')
    else:
        series = [{"name": "Net worth", "cls": "main", "pts": pts}]
        body = f'<div class="chart" data-chart=\'{esc(json.dumps(series))}\' style="height:180px"></div>'
    return f"""
  <section class="card span12" aria-labelledby="trend-h">
    <div class="card-head"><h2 id="trend-h">Net worth over time</h2><span class="hint">{len(pts)} day{'s' if len(pts) != 1 else ''} recorded</span></div>
    {body}
  </section>"""


def holdings_card(rows, s):
    out = []
    for c in ORDER:
        group = sorted([r for r in rows if r["cls"] == c], key=lambda r: -r["value"])
        if not group:
            continue
        cl = s["classes"][c]
        out.append(f'<tbody><tr class="group"><th scope="rowgroup">{c}</th><td class="num">{inr(cl["value"])}</td>'
                   f'<td class="num ls">{delta(cl["day_change"])}</td><td class="num inv"></td><td class="num"></td></tr>')
        for r in group:
            has_cost = r["invested"] is not None and r["invested"] > 0
            pnl = r["value"] - r["invested"] if has_cost else None
            pnl_html = (f'<span class="{tone(pnl)}">{inr(pnl, True)}</span><div class="sub">{100 * pnl / r["invested"]:+.1f}%</div>'
                        if has_cost else '<span class="muted">–</span>')
            stale = ' <span class="pill">stale price</span>' if r["stale"] else ""
            note = f'<div class="note">{esc(r["note"])}</div>' if r.get("note") else ""
            out.append(f"""
      <tr>
        <td><div class="name">{esc(r['name'])}{stale}</div><div class="sub">{fmt_qty(r)}</div>{note}</td>
        <td class="num money">{inr(r['value'])}</td>
        <td class="num ls">{delta(r['day_change'])}</td>
        <td class="num inv">{inr(r['invested']) if has_cost else '<span class="muted">–</span>'}</td>
        <td class="num">{pnl_html}</td>
      </tr>""")
        out.append("</tbody>")
    return f"""
  <section class="card span12 flush" aria-labelledby="hold-h">
    <div class="card-head pad"><h2 id="hold-h">Holdings</h2><span class="hint">{len(rows)} positions</span></div>
    <div class="scroll"><table class="holdings">
      <thead><tr><th scope="col">Holding</th><th scope="col" class="num">Value</th><th scope="col" class="num ls">Last session</th><th scope="col" class="num inv">Invested</th><th scope="col" class="num">P&amp;L</th></tr></thead>
      {''.join(out)}
    </table></div>
  </section>"""


# ---------------------------------------------------------------- page

FONTS = ('<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
         '<link href="https://fonts.googleapis.com/css2?family=Geist:wght@400;500;700&display=swap" rel="stylesheet">')

CSS = """
:root{color-scheme:light;
  --ground:#f4f3f1;--surface:#ffffff;--raised:#eeeeec;--border:#e6e5e2;--rule:#f0efec;--control:#d4d4d2;
  --text:#0a0a0a;--muted:#6b6b6b;--accent:#141414;
  --positive:#2e7d32;--negative:#c4242a;
  --chart-1:#141414;--chart-2:#8a8a8a;--chart-3:#1d5fbf;
  --o1:#141414;--o2:#4a4a4a;--o3:#7a7a7a;--o4:#a6a6a6;--o5:#c9c9c7;
  --pill-bg:#eeeeec;--pill-ink:#3d3d3d;--pill-warn-bg:#fffbeb;--pill-warn-ink:#92400e;
  --radius-card:8px;--radius-control:6px;--gap:12px;--pad:24px}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){color-scheme:dark;
  --ground:#121211;--surface:#1a1a19;--raised:#262624;--border:#2b2b29;--rule:#222220;--control:#3a3a38;
  --text:#f2f2f0;--muted:#9c9b96;--accent:#f2f2f0;
  --positive:#5cbf74;--negative:#f07a73;
  --chart-1:#f2f2f0;--chart-2:#77766f;--chart-3:#5b96e8;
  --o1:#f2f2f0;--o2:#c4c3be;--o3:#96958f;--o4:#6e6d68;--o5:#4c4b47;
  --pill-bg:#262624;--pill-ink:#c4c3be;--pill-warn-bg:#3a2d10;--pill-warn-ink:#f2c76b}}
*{box-sizing:border-box}
html{background:var(--ground)}
body{margin:0;background:var(--ground);color:var(--text);font:14px/1.5 "Geist",Inter,system-ui,-apple-system,sans-serif;-webkit-font-smoothing:antialiased;font-variant-numeric:tabular-nums}
.canvas{max-width:1200px;margin:0 auto;padding:32px 24px 64px;display:grid;grid-template-columns:repeat(12,minmax(0,1fr));gap:var(--gap);align-items:start}
.span4{grid-column:span 4}.span8{grid-column:span 8}.span12{grid-column:span 12}
.col{display:flex;flex-direction:column;gap:var(--gap);align-self:stretch}.col>.card{grid-column:auto}
.col>.card:last-child{flex:1;display:flex;flex-direction:column}.foot{margin-top:auto}
.title{grid-column:span 12;display:flex;justify-content:space-between;align-items:flex-end;gap:16px;flex-wrap:wrap;margin-bottom:12px}
h1{font-size:24px;font-weight:500;letter-spacing:-.01em;margin:0}
.lede{margin:4px 0 0;font-size:15px}
.stamp{font-size:12px;color:var(--muted);text-align:right}
.card{background:var(--surface);border:1px solid var(--border);border-radius:var(--radius-card);padding:var(--pad)}
.card.flush{padding:0}.pad{padding:var(--pad) var(--pad) 8px}
.card-head{display:flex;justify-content:space-between;align-items:baseline;gap:12px;margin-bottom:16px}
h2{font-size:16px;font-weight:500;margin:0}
.hint,.muted,.sub,.fine{color:var(--muted)}
.hint,.sub{font-size:12px}.fine{font-size:12px;margin:16px 0 0}
.label{font-size:12px;color:var(--muted);margin-bottom:4px}
.hero-fig{font-size:56px;font-weight:700;letter-spacing:-.03em;line-height:1}
.hero-sub{margin:10px 0 24px;color:var(--muted)}
.kpi{font-size:30px;font-weight:700;letter-spacing:-.02em;line-height:1.1}
.kpi .of{font-size:14px;font-weight:400;color:var(--muted);letter-spacing:0}
.kpi-sub{margin-top:6px;font-size:13px}
.delta{white-space:nowrap}.delta i{font-style:normal;font-size:9px;margin-right:4px;vertical-align:1px}
.delta.up,.up{color:var(--positive)}.delta.down,.down{color:var(--negative)}.delta.flat{color:var(--muted)}
.facts{margin:20px 0 0}
.facts div{display:flex;justify-content:space-between;gap:12px;padding:10px 0;border-top:1px solid var(--rule)}
.facts dt{color:var(--muted)}.facts dd{margin:0;text-align:right;white-space:nowrap}
.sheet{display:grid;gap:8px}
.sheet-row{display:grid;grid-template-columns:44px 1fr 72px;gap:12px;align-items:center}
.sheet-k{font-size:12px;color:var(--muted)}.sheet-v{font-size:13px;text-align:right}
.sheet-bar{display:flex;gap:2px;height:44px}
.seg{min-width:3px;border-radius:4px;display:flex;flex-direction:column;justify-content:center;padding:0 10px;overflow:hidden;white-space:nowrap;font-size:12px;line-height:1.25}
.seg b{font-weight:500}
.o1{background:var(--o1);color:var(--surface)}.o2{background:var(--o2);color:var(--surface)}
.o3{background:var(--o3);color:var(--surface)}.o4{background:var(--o4);color:var(--text)}.o5{background:var(--o5);color:var(--text)}
.owe{background:var(--raised);color:var(--text);box-shadow:inset 0 0 0 1px var(--control)}
.nw{background:var(--chart-3);color:#fff}
.sheet-legend{list-style:none;margin:14px 0 0 56px;padding:0;display:flex;flex-wrap:wrap;gap:6px 18px;font-size:12px;color:var(--muted)}
.sheet-legend em{font-style:normal;color:var(--text);margin-left:6px}
.sw{display:inline-block;width:9px;height:9px;border-radius:2px;margin-right:6px}
.trio{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px;margin-bottom:20px}
.chart-head{display:flex;gap:18px;flex-wrap:wrap;font-size:12px;color:var(--muted);margin-bottom:6px}
.ln{display:inline-block;width:16px;height:0;border-top:2px solid var(--chart-3);margin-right:6px;vertical-align:3px}
.ln.cmp{border-top:2px dashed var(--chart-2)}
.chart{position:relative}.chart.grow{flex:1;min-height:200px}
.chart svg{display:block;width:100%;height:100%;overflow:visible}
.tip{position:absolute;pointer-events:none;background:var(--accent);color:var(--surface);font-size:12px;padding:6px 8px;border-radius:var(--radius-control);white-space:nowrap;transform:translate(-50%,calc(-100% - 10px))}
.evidence{margin:16px 0 0;padding-top:14px;border-top:1px solid var(--rule)}
.whatif{display:grid;grid-template-columns:auto 1fr auto auto;gap:14px;align-items:center;padding:12px 14px;margin:0 0 16px;background:var(--rule);border-radius:var(--radius-control)}
.whatif label{font-size:13px;color:var(--muted)}
.whatif output{font-weight:700;min-width:84px;text-align:right}
.whatif input{width:100%;accent-color:var(--chart-3);height:28px;cursor:pointer}
.ghost{font:inherit;font-size:12px;color:var(--text);background:var(--surface);border:1px solid var(--control);border-radius:var(--radius-control);padding:5px 10px;cursor:pointer}
.ghost:hover{background:var(--raised)}.ghost:active{transform:translateY(1px)}
.ghost:focus-visible,.whatif input:focus-visible{outline:2px solid var(--chart-3);outline-offset:2px}
.kpi.flash{transition:color .2s}
.meter{height:8px;border-radius:4px;background:var(--raised);margin:14px 0 8px;overflow:hidden}
.meter span{display:block;height:100%;background:var(--chart-1);border-radius:4px}
.mini{width:100%;border-collapse:collapse;margin-top:16px}
.mini td{padding:9px 0;border-top:1px solid var(--rule);vertical-align:top}
.steps{list-style:none;margin:0;padding:0}
.steps li{display:grid;grid-template-columns:140px 1fr auto;gap:14px;align-items:start;padding:11px 0;border-top:1px solid var(--rule)}
.steps li:first-child{border-top:0;padding-top:0}
.kind{font-size:12px;color:var(--muted);padding-top:1px}
.steps .todo .text::before{content:"";display:inline-block;width:11px;height:11px;border:1.5px solid var(--control);border-radius:3px;margin-right:9px;vertical-align:-1px}
.pill{justify-self:start;font-size:12px;white-space:nowrap;padding:2px 8px;border-radius:999px;background:var(--pill-bg);color:var(--pill-ink)}
.pill.urgent{background:var(--pill-warn-bg);color:var(--pill-warn-ink)}
details{margin-top:12px;font-size:13px}
summary{cursor:pointer;color:var(--muted)}
summary:focus-visible{outline:2px solid var(--chart-3);outline-offset:2px;border-radius:4px}
.rules{margin:8px 0 0;padding-left:18px}
.barlist{list-style:none;margin:0;padding:0;display:grid;gap:14px}
.bl-top{display:flex;justify-content:space-between;gap:8px}
.bl-track{height:6px;background:var(--raised);border-radius:3px;margin:6px 0 4px;overflow:hidden}
.bl-track span{display:block;height:100%;background:var(--chart-1);border-radius:3px}
.bl-sub{font-size:12px}
.total{display:flex;justify-content:space-between;padding-top:12px;margin-top:16px;border-top:1px solid var(--rule);font-weight:500}
.barlist+.total{margin-top:auto}
table{width:100%;border-collapse:collapse}
.holdings th,.holdings td{padding:11px 12px;border-top:1px solid var(--rule);text-align:left;vertical-align:top}
.holdings thead th{font-size:12px;font-weight:400;color:var(--muted);border-top:0;padding-top:4px}
.holdings th:first-child,.holdings td:first-child{padding-left:var(--pad)}
.holdings th:last-child,.holdings td:last-child{padding-right:var(--pad)}
.holdings tr.group th,.holdings tr.group td{padding-top:22px;font-weight:500;border-top:0}
.holdings tbody tr:not(.group):hover td{background:var(--rule)}
.num{text-align:right;white-space:nowrap}
.money,.name{font-weight:500}
.note{font-size:12px;color:var(--muted);max-width:440px;margin-top:2px}
.scroll{overflow-x:auto}
.empty{display:grid;place-items:center;min-height:120px;border-radius:var(--radius-control);background:var(--rule);color:var(--muted);text-align:center;padding:12px 16px}
.empty b{color:var(--text);font-weight:500}
.notice{background:var(--pill-warn-bg);color:var(--pill-warn-ink);border-radius:var(--radius-control);padding:10px 14px;font-size:13px}
footer{grid-column:span 12;font-size:12px;color:var(--muted);line-height:1.6;margin-top:12px}
@media (max-width:1000px){.span4,.span8{grid-column:span 12}}
@media (max-width:640px){
  .canvas{padding:20px 16px 48px}
  :root{--pad:16px}
  .hero-fig{font-size:40px}
  .trio{grid-template-columns:1fr;gap:14px}
  .whatif{grid-template-columns:1fr auto}
  .whatif input{grid-column:1/-1;grid-row:2}
  .ghost{grid-column:1/-1;justify-self:start}
  .steps li{grid-template-columns:1fr;gap:4px}
  .steps li .kind:empty{display:none}
  .sheet-row{grid-template-columns:34px 1fr}
  .sheet-v{display:none}
  .sheet-legend{margin-left:46px}
  .seg span{display:none}
  .inv,.ls,.holdings .note{display:none}
  .card-head{flex-wrap:wrap;row-gap:2px}
  .holdings th,.holdings td{padding-left:8px;padding-right:8px}
  .stamp{text-align:left}
}
"""

JS = r"""
(function(){
  var fmtL=function(v){v=Math.abs(v);return v>=1e7?'₹'+(v/1e7).toFixed(2)+'Cr':v>=1e5?'₹'+(v/1e5).toFixed(0)+'L':'₹'+Math.round(v).toLocaleString('en-IN')};
  var fmt=function(v){return '₹'+Math.round(v).toLocaleString('en-IN')};
  var fd=function(s,o){return new Date(s+'T00:00:00').toLocaleDateString('en-IN',o||{day:'numeric',month:'short',year:'numeric'})};
  function nice(x){var p=Math.pow(10,Math.floor(Math.log10(x))),m=x/p;return (m<=1?1:m<=2?2:m<=2.5?2.5:m<=5?5:10)*p}
  function draw(el){
    var series=JSON.parse(el.getAttribute('data-chart')),W=el.clientWidth,H=el.clientHeight,L=48,R=8,T=8,B=24;
    var all=[];series.forEach(function(s){s.pts.forEach(function(p){all.push(p)})});
    var ts=all.map(function(p){return +new Date(p[0])}),vs=all.map(function(p){return p[1]});
    var t0=Math.min.apply(0,ts),t1=Math.max.apply(0,ts),fixed=el.getAttribute('data-ymax');
    var vmin=fixed?0:Math.min.apply(0,vs),vmax=fixed?+fixed:Math.max.apply(0,vs);
    var step=nice(((vmax-vmin)||vmax*0.02)/3),lo=Math.floor(vmin/step)*step,hi=Math.ceil(vmax/step)*step;if(hi<=lo)hi=lo+step;
    var x=function(t){return L+(t-t0)*(W-L-R)/((t1-t0)||1)},y=function(v){return T+(hi-v)*(H-T-B)/(hi-lo)};
    var g='';for(var v=lo;v<=hi+step/2;v+=step){g+='<line x1="'+L+'" x2="'+(W-R)+'" y1="'+y(v)+'" y2="'+y(v)+'" stroke="var(--rule)"/><text x="'+(L-8)+'" y="'+(y(v)+4)+'" font-size="11" text-anchor="end" fill="var(--muted)">'+fmtL(v)+'</text>'}
    var y0=new Date(t0).getFullYear(),y1=new Date(t1).getFullYear(),xl='';
    if(y1-y0>=2){for(var yr=y0+1;yr<=y1;yr+=(y1-y0>8?2:1)){xl+='<text x="'+x(+new Date(yr+'-01-01'))+'" y="'+(H-6)+'" font-size="11" text-anchor="middle" fill="var(--muted)">'+yr+'</text>'}}
    else{xl='<text x="'+L+'" y="'+(H-6)+'" font-size="11" fill="var(--muted)">'+fd(all[0][0])+'</text><text x="'+(W-R)+'" y="'+(H-6)+'" font-size="11" text-anchor="end" fill="var(--muted)">'+fd(series[0].pts[series[0].pts.length-1][0])+'</text>'}
    var paths='';series.slice().reverse().forEach(function(s){
      var d=s.pts.map(function(p,i){return (i?'L':'M')+x(+new Date(p[0])).toFixed(1)+','+y(p[1]).toFixed(1)}).join('');
      paths+=s.cls==='main'?'<path d="'+d+'" fill="none" stroke="var(--chart-3)" stroke-width="2.25" stroke-linejoin="round"/>'
                         :'<path d="'+d+'" fill="none" stroke="var(--chart-2)" stroke-width="1.5" stroke-dasharray="4 4"/>'});
    el.innerHTML='<svg viewBox="0 0 '+W+' '+H+'" role="img" aria-label="'+series.map(function(s){return s.name}).join(', ')+'">'+g+xl+paths+
      '<line class="cx" y1="'+T+'" y2="'+(H-B)+'" stroke="var(--control)" visibility="hidden"/><circle class="cd" r="4.5" fill="var(--chart-3)" stroke="var(--surface)" stroke-width="2" visibility="hidden"/></svg><div class="tip" hidden></div>';
    var svg=el.querySelector('svg'),cx=el.querySelector('.cx'),cd=el.querySelector('.cd'),tip=el.querySelector('.tip'),main=series[0].pts;
    svg.addEventListener('pointermove',function(e){var r=svg.getBoundingClientRect(),t=t0+(e.clientX-r.left-L)/(W-L-R)*(t1-t0),best=0;
      main.forEach(function(p,i){if(Math.abs(+new Date(p[0])-t)<Math.abs(+new Date(main[best][0])-t))best=i});
      var p=main[best],px=x(+new Date(p[0])),py=y(p[1]);
      cx.setAttribute('x1',px);cx.setAttribute('x2',px);cd.setAttribute('cx',px);cd.setAttribute('cy',py);cx.setAttribute('visibility','visible');cd.setAttribute('visibility','visible');
      tip.innerHTML='<b>'+fmt(p[1])+'</b> · '+fd(p[0],series.length>1?{month:'short',year:'numeric'}:undefined);tip.style.left=Math.max(70,Math.min(W-70,px))+'px';tip.style.top=py+'px';tip.hidden=false});
    svg.addEventListener('pointerleave',function(){cx.setAttribute('visibility','hidden');cd.setAttribute('visibility','hidden');tip.hidden=true});
  }
  var els=[].slice.call(document.querySelectorAll('.chart[data-chart]'));els.forEach(draw);
  // Loan what-if: same monthly model as tracker.py (one payment, then one interest debit, each month).
  var sl=document.getElementById('lf-slider');
  if(sl){
    var start=new Date(sl.dataset.start+'T00:00:00'),bal0=+sl.dataset.balance,r=+sl.dataset.rate/1200,
        emiInt=+sl.dataset.emiInterest,emiEnd=new Date(sl.dataset.emiEnd+'T00:00:00'),chart=document.getElementById('lf-chart');
    var mon=function(d){return d.toLocaleDateString('en-IN',{month:'short',year:'numeric'})};
    var iso=function(d){return d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0')+'-28'};
    function sim(pay){var b=bal0,interest=0,m=0,d=new Date(start),pts=[[sl.dataset.start,Math.round(b)]];
      while(b>0&&m<600){m++;d=new Date(start.getFullYear(),start.getMonth()+m,28);b=Math.max(0,b-pay);
        if(b>0){var i=b*r;b+=i;interest+=i}pts.push([iso(d),Math.round(b)])}
      return {months:m,end:d,interest:interest,pts:pts}}
    function update(){var pay=+sl.value,res=sim(pay),series=JSON.parse(chart.getAttribute('data-chart'));
      series[0].pts=res.pts;series[0].name='At '+fmt(pay)+' a month';chart.setAttribute('data-chart',JSON.stringify(series));draw(chart);
      document.querySelector('.chart-head span').lastChild.textContent=series[0].name;
      document.getElementById('lf-out').textContent=fmt(pay);
      document.getElementById('lf-end').textContent=mon(res.end);
      document.getElementById('lf-months').textContent=res.months;
      document.getElementById('lf-pay').textContent=fmt(pay);
      document.getElementById('lf-int').textContent=fmt(res.interest);
      [].forEach.call(document.querySelectorAll('.lf-pay'),function(e){e.textContent=fmt(pay)});
      document.getElementById('lf-saved').textContent=fmt(emiInt-res.interest);
      document.getElementById('lf-sooner').textContent=(emiEnd.getFullYear()-res.end.getFullYear())*12+emiEnd.getMonth()-res.end.getMonth();
      document.getElementById('lf-prepay').hidden=pay!==+sl.dataset.base}
    sl.addEventListener('input',update);
    document.getElementById('lf-reset').addEventListener('click',function(){sl.value=sl.dataset.base;update()});
  }
  var t;window.addEventListener('resize',function(){clearTimeout(t);t=setTimeout(function(){els.forEach(draw)},120)});
})();
"""


def render(*, h, plan, rows, s, history, errors, updated, sync_due, items, ef, big_move_pct, loans, worth, demo=False):
    alerts = []
    if sync_due:
        alerts.append(f"Holdings were last synced on {nice_date(h['as_of'])}. Update data/holdings.json, or send fresh screenshots to your coding agent.")
    if abs(s["day_pct"]) >= big_move_pct:
        alerts.append(f"Big move in the last session: {s['day_pct']:+.1f}%.")
    if errors:
        alerts.append(f"{len(errors)} price source(s) failed; the last known price is shown.")
    property_basis = h["property"][0].get("basis", "") if h.get("property") else ""
    focus_label = (plan.get("focus") or {}).get("label")
    if demo:
        alerts.insert(0, "Demo: a made-up sample person. Run scripts/setup.sh to use your own data.")
    alert_html = "".join(f'<div class="span12 notice" role="status">{esc(a)}</div>' for a in alerts)
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Money</title>{FONTS}<style>{CSS}</style></head>
<body><main class="canvas">
  <div class="title">
    <div><h1>Money</h1><p class="lede">{esc(finding(worth, loans))}</p></div>
    <div class="stamp">{"Sample data" if demo else "Updated " + esc(updated)}<br>Prices from Yahoo Finance and AMFI</div>
  </div>
  {alert_html}
  <div class="col span8">
  {net_worth_card(s, worth, focus_label, property_basis)}
  {loan_card(loans[0] if loans else None)}
  </div>
  <div class="col span4">
  {today_card(s, h, focus_label)}
  {emergency_card(ef, rows, plan)}
  {allocation_card(s)}
  </div>
  {steps_card(plan, items)}
  {trend_card(history)}
  {holdings_card(rows, s)}
  <footer>Last session = change from each market's previous close. Loan and property figures are estimates from the balances you enter.
    Not investment advice. Prices from public sources may be delayed or wrong.
    {esc(h.get('notes', ''))}</footer>
</main><script>{JS}</script></body></html>"""
