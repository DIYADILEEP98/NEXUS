"""NEXUS - Automated Excel financial reporting."""

from collections import Counter, defaultdict
from datetime import UTC, datetime
from decimal import Decimal
from io import BytesIO

from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.invoice import Invoice


class FinancialReportService:
    """Generate financial dashboards from stored invoices."""

    HEADER_COLOR = "17365D"
    GREEN = "D9EAD3"
    RED = "F4CCCC"
    YELLOW = "FFF2CC"
    BLUE = "D9EAF7"

    MONEY_FORMAT = "#,##0.00;[Red](#,##0.00);0.00"

    def __init__(self, db: Session):
        self.db = db

    @staticmethod
    def safe_text(value):
        """Prevent spreadsheet formula injection."""

        if value is None:
            return ""

        value = str(value)

        if value.lstrip().startswith(("=", "+", "-", "@")):
            return "'" + value

        return value

    @classmethod
    def style_sheet(cls, sheet):
        """Apply consistent spreadsheet formatting."""

        sheet.freeze_panes = "A2"
        sheet.sheet_view.showGridLines = False
        sheet.auto_filter.ref = sheet.dimensions

        sheet.row_dimensions[1].height = 28

        for cell in sheet[1]:
            cell.font = Font(
                bold=True,
                color="FFFFFF",
                size=11,
            )

            cell.fill = PatternFill(
                fill_type="solid",
                fgColor=cls.HEADER_COLOR,
            )

            cell.alignment = Alignment(
                horizontal="center",
                vertical="center",
            )

        for column in sheet.columns:
            letter = get_column_letter(column[0].column)

            maximum = max(len(str(cell.value or "")) for cell in column)

            sheet.column_dimensions[letter].width = min(
                max(maximum + 5, 16),
                50,
            )

        for row in sheet.iter_rows(min_row=2):
            for cell in row:
                cell.alignment = Alignment(vertical="center")

                if cell.row % 2 == 0:
                    cell.fill = PatternFill(
                        fill_type="solid",
                        fgColor="F1F5F9",
                    )

                if cell.value in ("high", "critical", "rejected"):
                    cell.fill = PatternFill(
                        fill_type="solid",
                        fgColor=cls.RED,
                    )

                elif cell.value in ("approved", "low"):
                    cell.fill = PatternFill(
                        fill_type="solid",
                        fgColor=cls.GREEN,
                    )

                elif cell.value in ("medium", "pending_review"):
                    cell.fill = PatternFill(
                        fill_type="solid",
                        fgColor=cls.YELLOW,
                    )

    @classmethod
    def format_money(cls, sheet, columns):
        """Format monetary columns."""

        for column in columns:
            for row in range(2, sheet.max_row + 1):
                sheet.cell(row, column).number_format = cls.MONEY_FORMAT

    def generate(self) -> bytes:
        """Build the complete financial report."""

        invoices = list(
            self.db.scalars(
                select(Invoice).order_by(
                    Invoice.invoice_date.desc(),
                    Invoice.id.desc(),
                )
            )
        )

        workbook = Workbook()

        dashboard = workbook.active
        dashboard.title = "Dashboard"

        register = workbook.create_sheet("Invoice Register")
        suppliers = workbook.create_sheet("Supplier Analysis")
        risks = workbook.create_sheet("Risk Analysis")
        currencies = workbook.create_sheet("Currency Summary")
        exceptions = workbook.create_sheet("Audit Exceptions")

        statuses = Counter(item.status for item in invoices)
        risk_counts = Counter(item.risk_level for item in invoices)

        supplier_data = defaultdict(
            lambda: {
                "count": 0,
                "approved": Decimal("0.00"),
                "pending": Decimal("0.00"),
                "rejected": Decimal("0.00"),
                "high_risk": 0,
            }
        )

        currency_data = defaultdict(
            lambda: {
                "approved": Decimal("0.00"),
                "pending": Decimal("0.00"),
                "rejected": Decimal("0.00"),
                "approved_vat": Decimal("0.00"),
            }
        )

        register.append(
            [
                "Invoice Number",
                "Invoice Date",
                "Supplier",
                "Currency",
                "Subtotal",
                "VAT",
                "Total",
                "Status",
                "Risk Score",
                "Risk Level",
                "Arithmetic Valid",
                "Amount Anomaly",
                "Review Required",
            ]
        )

        exceptions.append(
            [
                "Invoice Number",
                "Supplier",
                "Currency",
                "Total",
                "Risk Score",
                "Risk Level",
                "Findings",
            ]
        )

        for invoice in invoices:
            register.append(
                [
                    self.safe_text(invoice.invoice_number),
                    invoice.invoice_date,
                    self.safe_text(invoice.company),
                    invoice.currency,
                    invoice.subtotal,
                    invoice.vat,
                    invoice.total_amount,
                    invoice.status,
                    invoice.risk_score,
                    invoice.risk_level,
                    invoice.arithmetic_valid,
                    invoice.amount_anomaly,
                    invoice.requires_review,
                ]
            )

            key = (
                invoice.normalized_company,
                invoice.currency,
            )

            supplier = supplier_data[key]
            currency = currency_data[invoice.currency]

            supplier["count"] += 1

            if invoice.status == "approved":
                supplier["approved"] += invoice.total_amount
                currency["approved"] += invoice.total_amount
                currency["approved_vat"] += invoice.vat

            elif invoice.status == "pending_review":
                supplier["pending"] += invoice.total_amount
                currency["pending"] += invoice.total_amount

            elif invoice.status == "rejected":
                supplier["rejected"] += invoice.total_amount
                currency["rejected"] += invoice.total_amount

            if invoice.risk_level in {"high", "critical"}:
                supplier["high_risk"] += 1

            if (
                invoice.audit_findings
                or invoice.amount_anomaly
                or not invoice.arithmetic_valid
                or invoice.risk_level in {"high", "critical"}
            ):
                exceptions.append(
                    [
                        self.safe_text(invoice.invoice_number),
                        self.safe_text(invoice.company),
                        invoice.currency,
                        invoice.total_amount,
                        invoice.risk_score,
                        invoice.risk_level,
                        self.safe_text(" | ".join(invoice.audit_findings)),
                    ]
                )

        suppliers.append(
            [
                "Supplier",
                "Currency",
                "Invoice Count",
                "Approved Expenditure",
                "Pending Amount",
                "Rejected Amount",
                "High Risk Count",
            ]
        )

        for (company, code), values in sorted(supplier_data.items()):
            suppliers.append(
                [
                    self.safe_text(company),
                    code,
                    values["count"],
                    values["approved"],
                    values["pending"],
                    values["rejected"],
                    values["high_risk"],
                ]
            )

        currencies.append(
            [
                "Currency",
                "Approved Expenditure",
                "Pending Amount",
                "Rejected Amount",
                "Approved VAT",
            ]
        )

        for code, values in sorted(currency_data.items()):
            currencies.append(
                [
                    code,
                    values["approved"],
                    values["pending"],
                    values["rejected"],
                    values["approved_vat"],
                ]
            )

        risks.append(["Risk Level", "Invoice Count"])

        for level in ("low", "medium", "high", "critical"):
            risks.append([level, risk_counts[level]])

        dashboard.append(["NEXUS FINANCIAL DASHBOARD", "Value"])

        dashboard.append(
            [
                "Generated UTC",
                datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S"),
            ]
        )

        dashboard.append(["Total Invoices", len(invoices)])
        dashboard.append(["Approved", statuses["approved"]])
        dashboard.append(["Pending Review", statuses["pending_review"]])
        dashboard.append(["Rejected", statuses["rejected"]])
        dashboard.append(["High Risk", risk_counts["high"]])
        dashboard.append(["Critical Risk", risk_counts["critical"]])

        dashboard.append(
            [
                "Amount Anomalies",
                sum(item.amount_anomaly for item in invoices),
            ]
        )

        dashboard.append(
            [
                "Arithmetic Failures",
                sum(not item.arithmetic_valid for item in invoices),
            ]
        )

        dashboard.append(
            [
                "Unique Suppliers",
                len({item.normalized_company for item in invoices}),
            ]
        )

        dashboard.append(
            [
                "Currencies",
                len(currency_data),
            ]
        )

        dashboard.append(
            [
                "Approval Rate",
                statuses["approved"] / len(invoices) if invoices else 0,
            ]
        )

        for sheet in workbook.worksheets:
            self.style_sheet(sheet)

        self.format_money(register, [5, 6, 7])
        self.format_money(suppliers, [4, 5, 6])
        self.format_money(currencies, [2, 3, 4, 5])
        self.format_money(exceptions, [4])

        dashboard.auto_filter.ref = None
        dashboard.column_dimensions["A"].width = 34
        dashboard.column_dimensions["B"].width = 25
        dashboard["B13"].number_format = "0.00%"

        for row in range(3, 14):
            dashboard.row_dimensions[row].height = 24
            dashboard.cell(row, 2).font = Font(
                bold=True,
                color="17365D",
                size=12,
            )

        for row in (7, 8, 9, 10):
            cell = dashboard.cell(row, 2)

            if cell.value:
                cell.fill = PatternFill(
                    fill_type="solid",
                    fgColor=self.RED,
                )

        risk_chart = BarChart()
        risk_chart.type = "col"
        risk_chart.title = "Invoice Risk Distribution"
        risk_chart.y_axis.title = "Invoices"
        risk_chart.legend = None
        risk_chart.height = 9
        risk_chart.width = 16

        risk_chart.add_data(
            Reference(
                risks,
                min_col=2,
                min_row=1,
                max_row=5,
            ),
            titles_from_data=True,
        )

        risk_chart.set_categories(
            Reference(
                risks,
                min_col=1,
                min_row=2,
                max_row=5,
            )
        )

        risk_chart.series[0].graphicalProperties.solidFill = "287D8E"

        dashboard.add_chart(risk_chart, "D2")

        status_chart = BarChart()
        status_chart.type = "bar"
        status_chart.title = "Invoice Approval Status"
        status_chart.legend = None
        status_chart.height = 8
        status_chart.width = 16

        status_chart.add_data(
            Reference(
                dashboard,
                min_col=2,
                min_row=4,
                max_row=6,
            )
        )

        status_chart.set_categories(
            Reference(
                dashboard,
                min_col=1,
                min_row=4,
                max_row=6,
            )
        )

        status_chart.series[0].graphicalProperties.solidFill = "17365D"

        dashboard.add_chart(status_chart, "D21")

        buffer = BytesIO()

        workbook.save(buffer)
        workbook.close()

        return buffer.getvalue()
