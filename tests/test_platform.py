"""Cross-module tests using authenticated requests and an isolated SQLite file."""
import csv
from io import BytesIO, StringIO
from secrets import token_urlsafe

import pytest
from openpyxl import Workbook, load_workbook
from sqlalchemy import select

from app import datasets
from app.auth import hasher
from app.intelligence import refresh_insights
from app.models import User


# The first two days include a gap. The last two include a multi-line order,
# a repeat buyer, an anonymous buyer and two distinct types of credit.
LINES = """InvoiceNo,StockCode,Description,Quantity,InvoiceDate,UnitPrice,CustomerID,Country
100,A,Pot,4,2025-01-06 10:00,10,X,France
200,A,Pot,2,2025-01-08 08:00,10,X,France
200,B,Cup,1,2025-01-08 08:00,5,X,France
201,B,Cup,4,2025-01-08 09:00,5,Y,UK
202,A,Pot,1,2025-01-09 12:00,10,X,France
203,B,Cup,1,2025-01-09 11:00,5,,UK
C204,A,Pot,-1,2025-01-09 13:00,10,X,France
R205,B,Cup,-1,2025-01-09 14:00,5,Y,UK
"""


def upload(client, filename="orders.csv", contents=LINES.encode()):
    return client.post("/api/datasets/upload", files={"file": (filename, contents)})


def test_authentication_and_account_authorization(http, demo_db):
    email, password = "reader@example.test", token_urlsafe(24)
    user = User(email=email, password_hash=hasher.hash(password), role="analyst")
    demo_db.add(user)
    demo_db.commit()
    assert http.get("/api/sales").status_code == 401
    assert http.get("/api/reports/sales.csv").status_code == 401
    assert http.get("/api/auth/me", headers={"Authorization": "Bearer invalid"}).status_code == 401
    wrong = http.post("/api/auth/login", json={"email": email, "password": "incorrect"})
    assert wrong.status_code == 401
    invalid = http.post("/api/auth/login", json={"email": "", "password": password})
    assert invalid.status_code == 422 and password not in invalid.text
    auth = http.post("/api/auth/login", json={"email": email.upper(), "password": password})
    assert auth.status_code == 200 and auth.json()["token_type"] == "bearer"
    assert password not in auth.text and user.password_hash not in auth.text
    http.headers["Authorization"] = "Bearer " + auth.json()["access_token"]
    assert http.get("/api/auth/me").json() == {"email": email, "role": "analyst"}
    assert http.get("/api/reports/sales.csv").is_success
    assert http.post("/api/datasets/demo").status_code == 403
    assert upload(http).status_code == 403
    assert http.get("/api/catalog").json()["dataset"]["source"] == "pytest"
    # Changing a role takes effect even with an existing, valid bearer token.
    user.role = "admin"
    demo_db.commit()
    assert http.get("/api/auth/me").json()["role"] == "admin"
    demo_db.delete(user)
    demo_db.commit()
    assert http.get("/api/auth/me").status_code == 401


@pytest.mark.parametrize("extension", ["csv", "xlsx"])
def test_import_refresh_and_sales_filters(client, extension):
    contents = LINES.encode()
    if extension == "xlsx":
        wb, stream = Workbook(), BytesIO()
        for row in csv.reader(StringIO(LINES)):
            wb.active.append(row)
        wb.save(stream)
        contents = stream.getvalue()
    result = upload(client, f"orders.{extension}", contents)
    assert result.status_code == 200, result.text
    dataset = result.json()
    assert dataset["row_count"] == 8 and dataset["kind"] == "upload"
    assert dataset["metadata_json"]["anonymous_rows"] == 1
    assert client.get("/api/datasets").json()[0] == dataset
    assert client.get("/api/catalog").json()["countries"] == ["France", "UK"]
    assert client.get("/api/customers").json()["total"] == 2
    assert client.get("/api/forecast").json()["run"] is None
    assert client.get("/api/reports/forecast.csv").status_code == 404

    full = client.get("/api/sales?interval=daily").json()
    assert full["metrics"]["revenue"] == 100
    assert full["metrics"]["net"] == 85
    assert not full["comparable"] and full["growth"] is None
    assert [row["revenue"] for row in full["trend"]] == [40, 0, 45, 15]
    daily = client.get("/api/reports/sales.csv")
    exported = list(csv.DictReader(StringIO(daily.content.decode("utf-8-sig"))))
    assert [float(r["revenue"]) for r in exported] == [40, 0, 45, 15]
    assert dataset["created_at"].endswith("Z")
    for interval in ("weekly", "monthly"):
        assert len(client.get("/api/sales", params={"interval": interval}).json()["trend"]) == 1

    period = {"start": "2025-01-08", "end": "2025-01-09", "interval": "daily"}
    current = client.get("/api/sales", params=period).json()
    assert current["comparable"] and current["growth"] == pytest.approx(0.5)
    assert current["previous"]["revenue"] == 40
    retention = next(row for row in current["insights"] if row["metric"]=="retention")
    assert retention["after"] == 1 and retention["before"] is None
    assert retention["change"] is None and not retention["highlight"]
    assert [r["previous"] for r in current["trend"]] == [40, 0]
    kpi = current["metrics"]
    assert (kpi["orders"], kpi["units"], kpi["customers"]) == (4, 9, 2)
    assert (kpi["revenue"], kpi["net"], kpi["aov"]) == (60, 45, 15)
    assert kpi["returning_rate"] == 0.5
    assert kpi["return_rate"] == kpi["cancellation_rate"] == 1 / 6
    assert [(c["name"], c["revenue"]) for c in current["countries"]] == [("France", 35), ("UK", 25)]
    assert [(p["id"], p["revenue"]) for p in current["products"]] == [("A", 30), ("B", 30)]
    assert current["heatmap"][2][8] == 25
    assert sum(map(sum, current["heatmap"])) == 60

    selection = dict(period, country="France", product_id="A")
    narrow = client.get("/api/sales", params=selection).json()
    assert narrow["growth"] == pytest.approx(-0.25)
    assert narrow["metrics"]["orders"] == 2 and narrow["metrics"]["units"] == 3
    assert narrow["metrics"]["revenue"] == 30 and narrow["metrics"]["net"] == 20
    assert narrow["metrics"]["returning_rate"] == 1
    assert [p["id"] for p in narrow["products"]] == ["A"]
    assert [c["name"] for c in narrow["countries"]] == ["France"]
    report = client.get("/api/reports/sales.csv", params=selection)
    lines = list(csv.DictReader(StringIO(report.content.decode("utf-8-sig"))))
    assert [row["date"] for row in lines] == ["2025-01-08", "2025-01-09"]
    assert sum(float(r["revenue"]) for r in lines) == 30
    assert "France" in lines[0]["report_scope"] and "SKU A" in lines[0]["report_scope"]


def test_order_search_paging_and_validation(client):
    assert upload(client).is_success
    first = client.get("/api/orders?size=3").json()
    second = client.get("/api/orders?page=2&size=3").json()
    assert first["total"] == second["total"] == 7
    assert [r["id"] for r in first["items"]] == ["R205", "C204", "202"]
    assert [r["id"] for r in second["items"]] == ["203", "201", "200"]
    assert second["items"][-1]["revenue"] == 25
    assert client.get("/api/orders?q=200&product_id=A").json()["items"][0]["revenue"] == 20
    assert client.get("/api/orders?q=x&country=France").json()["total"] == 4
    assert client.get("/api/orders?q=%25").json()["total"] == 0
    assert client.get("/api/orders?size=101").status_code == 422
    assert client.get("/api/sales?start=2025-01-09&end=2025-01-08").status_code == 422
    assert client.get("/api/sales?interval=hourly").status_code == 422
    assert client.get("/api/sales?end=2027-01-01").status_code == 422
    empty = client.get("/api/sales?country=Nowhere").json()
    assert empty["metrics"]["orders"] == 0 and empty["metrics"]["returning_rate"] is None
    assert client.get("/api/reports/sales.csv?country=Nowhere").status_code == 404


def test_rejected_files_and_late_import_failure_keep_snapshot(client, monkeypatch):
    before = client.get("/api/catalog").json()
    assert upload(client, "unsupported.xls").status_code == 415
    assert upload(client, "broken.xlsx", b"invalid").status_code == 422
    assert upload(client, "broken.csv", b"InvoiceNo,Price\n1,23").status_code == 422
    assert upload(client, "empty.csv", b"").status_code == 422
    with datasets.mutation_lock:
        assert upload(client).status_code == 409

    def reject_after_replacement(db):
        assert db.scalar(select(datasets.Dataset.kind).order_by(datasets.Dataset.id.desc())) == "upload"
        raise ValueError("Cannot fit derived insights")

    with monkeypatch.context() as patch:
        patch.setattr(datasets, "refresh_insights", reject_after_replacement)
        assert upload(client).status_code == 422
    assert client.get("/api/catalog").json() == before
    assert client.get("/api/datasets").json() == [before["dataset"]]
    assert upload(client).is_success


def test_all_report_types_and_formats(client, demo_db):
    refresh_insights(demo_db)
    demo_db.commit()
    assert client.post("/api/models/train").is_success
    fields = {
        "sales": "revenue", "customers": "segment", "inventory": "recommended",
        "forecast": "lower", "evaluation": "validation_mae",
    }
    for report, field in fields.items():
        prefix = f"/api/reports/{report}"
        csv_file = client.get(prefix + ".csv")
        assert csv_file.status_code == 200 and "text/csv" in csv_file.headers["content-type"]
        rows = list(csv.DictReader(StringIO(csv_file.content.decode("utf-8-sig"))))
        assert rows and field in rows[0] and "demo" in rows[0]["report_scope"]
        if report == "forecast":
            assert len(rows) == 90
        if report == "evaluation":
            assert len(rows) == 5 and sum(r["selected"] == "True" for r in rows) == 1
        xlsx_file = client.get(prefix + ".xlsx")
        assert xlsx_file.status_code == 200 and "attachment" in xlsx_file.headers["content-disposition"]
        book = load_workbook(BytesIO(xlsx_file.content), read_only=True)
        assert book.sheetnames == ["Report", "Scope"]
        assert book["Report"].max_row == len(rows) + 1 and "demo" in book["Scope"]["A1"].value
        book.close()
        pdf = client.get(prefix + ".pdf")
        assert pdf.status_code == 200 and pdf.headers["content-type"] == "application/pdf"
        assert pdf.content.startswith(b"%PDF") and pdf.content.rstrip().endswith(b"%%EOF")


def test_uploaded_product_names_remain_literal_in_spreadsheets(client):
    fixture = LINES.replace("Pot", "=1+2").replace("Cup", "@label")
    assert upload(client, contents=fixture.encode()).is_success
    expected = {"'=1+2", "'@label"}
    report = client.get("/api/reports/inventory.csv")
    rows = csv.DictReader(StringIO(report.content.decode("utf-8-sig")))
    assert {r["name"] for r in rows} == expected
    workbook = load_workbook(BytesIO(client.get("/api/reports/inventory.xlsx").content))
    report = workbook["Report"]
    column = [c.value for c in report[1]].index("name")
    cells = [row[column] for row in report.iter_rows(min_row=2)]
    assert all(c.data_type == "s" for c in cells)
    assert {c.value for c in cells} == expected
    workbook.close()
