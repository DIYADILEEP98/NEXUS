"""NEXUS - Built-in enterprise tool catalogue."""

from app.tools.analytics.csv_analyzer import CSVAnalyzerTool
from app.tools.analytics.excel_analyzer import ExcelAnalyzerTool
from app.tools.documents.ocr_extractor import OCRExtractorTool
from app.tools.documents.pdf_extractor import PDFExtractorTool
from app.tools.finance.calculator import FinancialCalculatorTool
from app.tools.registry import ToolRegistry


def build_tool_registry() -> ToolRegistry:
    """Register available enterprise tools."""

    registry = ToolRegistry()

    registry.register(FinancialCalculatorTool())
    registry.register(CSVAnalyzerTool())
    registry.register(ExcelAnalyzerTool())

    registry.register(PDFExtractorTool())

    registry.register(OCRExtractorTool())

    return registry


tool_registry = build_tool_registry()
