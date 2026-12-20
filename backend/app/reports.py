"""Export the same records as the dashboards with explicit scope and units."""
import csv
import io
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4, landscape
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas
from sqlalchemy import select
from sqlalchemy.orm import Session

from .auth import current_user
from .db import get_db
from .forecast import evaluation_report, forecast_report
from .insight_models import CustomerSegment
from .inventory import inventory_report
from .sales import Filters, active, sales_report

router = APIRouter(tags=["Reporting"], dependencies=[Depends(current_user)])
Report = Literal["sales", "customers", "inventory", "forecast", "evaluation"]
Format = Literal["csv", "xlsx", "pdf"]
TYPES = {"csv": "text/csv", "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
         "pdf": "application/pdf"}
COLUMNS = {
    "sales":"date revenue orders units customers aov estimated_profit net",
    "inventory":"product_id name on_hand daily_demand reorder_point risk recommended status",
    "customers":"customer_id segment recency frequency monetary",
    "forecast":"product_id model date units lower upper",
    "evaluation":"product_id model selected validation_mae mae rmse wape",
}


def records(db, report, filters):
    if report == "sales":
        return sales_report(db, filters)
    if report == "customers":
        return [dict(r) for r in db.execute(select(CustomerSegment.__table__)
                                             .order_by(CustomerSegment.monetary.desc())).mappings()]
    return {"forecast":forecast_report, "inventory":inventory_report,
            "evaluation":evaluation_report}[report](db)


def safe(cell):
    # Never let source strings become spreadsheet formulas.
    if isinstance(cell, str) and cell.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + cell
    return cell


def spreadsheet(rows, fmt, description):
    fields = list(rows[0])
    if fmt == "csv":
        text = io.StringIO(newline="")
        writer = csv.writer(text)
        writer.writerow([*fields, "report_scope"])
        for row in rows:
            writer.writerow([*(safe(row[c]) for c in fields), description])
        return text.getvalue().encode("utf-8-sig")
    wb = Workbook()
    sheet = wb.active
    sheet.title = "Report"
    sheet.append(fields)
    for row in rows:
        sheet.append([safe(row[c]) for c in fields])
    sheet.auto_filter.ref = sheet.dimensions
    sheet.freeze_panes = "B2"
    for i, cell in enumerate(sheet[1], start=1):
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="37318C")
        width = max(len(str(r[cell.value])) for r in rows[:100])
        sheet.column_dimensions[get_column_letter(i)].width = min(46, max(15, len(cell.value)+4, width+2))
    notes = wb.create_sheet("Scope")
    notes.column_dimensions["A"].width = 110
    for value in description.split(" | "):
        notes.append([safe(value)])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def pdf_report(rows, report, description):
    buf = io.BytesIO()
    pdf = canvas.Canvas(buf, pagesize=landscape(A4))
    pdf.setTitle(f"RetailIQ - {report}")
    fields = COLUMNS[report].split()
    weights = [2.6 if c == "name" else 1.45 if c in ("model","estimated_profit","validation_mae","reorder_point")
               else 1.1 for c in fields]
    widths = [w * 768 / sum(weights) for w in weights]
    for offset in range(0, len(rows), 24):
        pdf.setFillColor(HexColor("#242052"))
        pdf.setFont("Helvetica-Bold", 20)
        pdf.drawString(36, 548, "RetailIQ   /   " + report.title())
        pdf.setFont("Helvetica", 9)
        pdf.drawString(36, 528, description[:144])
        pdf.drawString(36, 514, description[144:288])
        for i, row in enumerate([None, *rows[offset:offset+24]]):
            y = 480 - i * 18
            if i % 2 == 0:
                pdf.setFillColor(HexColor("#4F46BA" if not i else "#F4F5FB"))
                pdf.rect(36, y-5, 768, 18, fill=1, stroke=0)
            pdf.setFillColor(HexColor("#18213A" if i else "#FFFFFF"))
            font = "Helvetica" if i else "Helvetica-Bold"
            pdf.setFont(font, 8.5)
            x = 42
            for col, width in zip(fields, widths):
                v = row.get(col) if row else col.replace("_"," ").title()
                label = f"{v:,.2f}" if isinstance(v, float) else str(v if v is not None else "-")
                while label and stringWidth(label, font, 8.5) > width - 12:
                    label = label[:-1]
                pdf.drawString(x, y, label)
                x += width
        pdf.setFillColor(HexColor("#545B73"))
        pdf.drawString(36, 23, "GBP  /  Use Excel or CSV for full precision and complete fields.")
        pdf.drawRightString(804, 23, f"{len(rows):,} records    |    Page {1+offset//24}")
        pdf.showPage()
    pdf.save()
    return buf.getvalue()


@router.get("/reports/{report}.{fmt}", response_class=Response)
def export(report: Report, fmt: Format, f: Filters = Depends(), db: Session = Depends(get_db)):
    ds = active(db)
    rows = records(db, report, f)
    if not rows:
        raise HTTPException(404, "No rows to export. Check filters or train a forecast.")
    sales = report == "sales"
    start = f.start if sales and f.start else ds.start_date
    end = f.end if sales and f.end else ds.end_date
    desc = f"{ds.kind} #{ds.id} | Input dates {start} to {end} | GBP | Inventory and costs simulated"
    if sales:
        desc += f" | {f.country or 'All countries'} | SKU {f.product_id or 'All'} | Daily gross sales"
    if report in ("forecast","evaluation"):
        desc += " | Derived predictions | WAPE in percent"
    body = pdf_report(rows, report, desc) if fmt == "pdf" else spreadsheet(rows, fmt, desc)
    return Response(body, media_type=TYPES[fmt], headers={
        "Content-Disposition":f'attachment; filename="retailiq-{report}-{end}.{fmt}"',
        "Cache-Control":"no-store",
    })
