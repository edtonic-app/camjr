"""The books: money in, what learners were charged, what the AI cost (learners and Studio), as an Excel file."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))


def _when(ts) -> datetime | None:
    return datetime.fromtimestamp(int(ts), IST).replace(tzinfo=None) if ts else None


def _rate(row: dict, now_rate: float) -> float:
    return row.get("inr_per_usd") or now_rate


def workbook(learner: list[dict], topups: list[dict], studio: list[dict], now_rate: float, topic_names: dict[str, str] | None = None):
    """An openpyxl workbook. The monthly summary is formulas over the detail sheets, so it can be checked."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill

    names = topic_names or {}
    wb = Workbook()
    summary = wb.active
    summary.title = "Monthly summary"
    sheets = {}

    def sheet(title, heads, widths, rows, formats):
        ws = wb.create_sheet(title)
        ws.append(heads)
        for row in rows:
            ws.append(row)
        for i, w in enumerate(widths):
            ws.column_dimensions[chr(65 + i)].width = w
        for col, fmt in formats.items():
            for cell in ws[col][1:]:
                cell.number_format = fmt
        for row in ws.iter_rows(min_row=2):
            for cell in row:
                if isinstance(cell.value, str) and cell.value.startswith("="):
                    if not (title == "Learner usage" and cell.column_letter == "K") and not (title == "Studio usage" and cell.column_letter == "L"):
                        cell.data_type = "s"        # a file or topic name is never a formula
        sheets[title] = ws
        return ws

    money, when = "#,##0.00", "dd-mmm-yyyy hh:mm"
    sheet("Learner usage", ["Date", "Month", "Account", "Subject", "Topic", "Model", "Tokens in", "Tokens out", "AI cost $",
                            "₹ per $", "AI cost ₹", "Charged ₹", "Kind", "Rate"],
          [18, 9, 16, 8, 36, 28, 10, 10, 11, 8, 11, 11, 8, 14],
          [[_when(r["at"]), _when(r["at"]).strftime("%Y-%m"), r["account"], (r.get("level") or "/").split("/")[-1],
            ", ".join(f"{c} {names.get(c, '')}".strip() for c in (r.get("topic") or "").split(", ") if c), r.get("model") or "",
            r.get("tokens_in") or 0, r.get("tokens_out") or 0, r.get("cost_usd") or 0, _rate(r, now_rate), f"=I{n}*J{n}",
            (r.get("charged_paise") or 0) / 100, r.get("kind") or "",
            "of that day" if r.get("inr_per_usd") else "today's (not recorded)"] for n, r in enumerate(learner, start=2)],
          {"A": when, "I": "0.000000", "K": money, "L": money})
    sheet("Top-ups", ["Date", "Month", "Account", "Amount ₹", "Razorpay payment ID"], [18, 9, 16, 12, 28],
          [[_when(r["at"]), _when(r["at"]).strftime("%Y-%m") if r["at"] else "", r["account"], (r.get("amount_paise") or 0) / 100,
            r.get("payment_id") or ""] for r in topups], {"A": when, "D": money})
    sheet("Studio usage", ["Date", "Month", "Person", "File", "Task", "Model", "Pages", "Tokens in", "Tokens out", "AI cost $",
                           "₹ per $", "AI cost ₹", "Subject"],
          [18, 9, 26, 34, 12, 28, 7, 10, 10, 11, 8, 11, 8],
          [[_when(r["at"]), _when(r["at"]).strftime("%Y-%m"), r["email"], r.get("file") or "", r["task"], r.get("model") or "",
            r.get("pages") or 0, r.get("tokens_in") or 0, r.get("tokens_out") or 0, r.get("cost_usd") or 0, _rate(r, now_rate),
            f"=J{n}*K{n}", r.get("subject") or ""] for n, r in enumerate(studio, start=2)],
          {"A": when, "J": "0.000000", "L": money})

    summary.append(["Month", "Money received ₹", "Charged to learners ₹", "AI cost - learners ₹", "AI cost - Studio ₹",
                    "Charged less all AI cost ₹", "Received less all AI cost ₹"])
    months = sorted({v for ws in sheets.values() for (v,) in ws.iter_rows(min_row=2, min_col=2, max_col=2, values_only=True) if v})

    def total(sheet_name, column, n, last):
        return f"=SUMIF('{sheet_name}'!$B$2:$B${last},$A{n},'{sheet_name}'!${column}$2:${column}${last})"

    lasts = {k: max(2, ws.max_row) for k, ws in sheets.items()}
    for n, month in enumerate(months, start=2):
        summary.append([month, total("Top-ups", "D", n, lasts["Top-ups"]), total("Learner usage", "L", n, lasts["Learner usage"]),
                        total("Learner usage", "K", n, lasts["Learner usage"]), total("Studio usage", "L", n, lasts["Studio usage"]),
                        f"=C{n}-D{n}-E{n}", f"=B{n}-D{n}-E{n}"])
    end = len(months) + 1
    if months:
        summary.append(["Total"] + [f"=SUM({c}2:{c}{end})" for c in "BCDEFG"])
        for cell in summary[end + 1]:
            cell.font = Font(bold=True)
    for row in summary.iter_rows(min_row=2, min_col=2):
        for cell in row:
            cell.number_format = money
    summary.append([])
    summary.append(["AI cost is what the AI provider reported for each call (its card fee is not included). Razorpay's fee is not recorded."])
    summary.column_dimensions["A"].width = 10
    for c in "BCDEFG":
        summary.column_dimensions[c].width = 24
    for ws in [summary, *sheets.values()]:
        for cell in ws[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="1F2A44")
            cell.alignment = Alignment(wrap_text=True, vertical="center")
        ws.freeze_panes = "B2"
    return wb
