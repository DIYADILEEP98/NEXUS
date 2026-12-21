"""NEXUS - Management decision intelligence engine."""

from typing import Literal

from pydantic import BaseModel

from app.services.financial_intelligence import FinancialMetrics


class Recommendation(BaseModel):
    """Structured management recommendation."""

    category: str
    priority: Literal["critical", "high", "medium", "low"]
    observation: str
    recommended_action: str
    responsible_department: str


class ManagementReport(BaseModel):
    """Management decision support report."""

    total_recommendations: int
    critical_actions: int
    high_priority_actions: int
    overall_attention: str
    recommendations: list[Recommendation]
    human_review_required: bool = True


class ManagementRecommendationService:
    """Generate recommendations from verified financial KPIs."""

    @staticmethod
    def generate(metrics: FinancialMetrics) -> ManagementReport:
        recommendations = []

        def add(category, priority, observation, action, department):
            recommendations.append(
                Recommendation(
                    category=category,
                    priority=priority,
                    observation=observation,
                    recommended_action=action,
                    responsible_department=department,
                )
            )

        if metrics.total_invoices == 0:
            add(
                "Data availability",
                "medium",
                "No invoice records are available.",
                "Upload and verify supplier invoices.",
                "Finance",
            )

        if metrics.critical_risk_invoices:
            add(
                "Financial risk",
                "critical",
                f"{metrics.critical_risk_invoices} critical-risk invoices detected.",
                "Investigate flagged invoices before payment.",
                "Internal Audit",
            )

        if metrics.high_risk_invoices:
            add(
                "Risk management",
                "high",
                f"{metrics.high_risk_invoices} high-risk invoices detected.",
                "Review supplier documentation and supporting evidence.",
                "Risk Management",
            )

        if metrics.arithmetic_failures:
            add(
                "Financial accuracy",
                "critical",
                f"{metrics.arithmetic_failures} arithmetic discrepancies detected.",
                "Reconcile invoice totals against source documents.",
                "Accounts Payable",
            )

        if metrics.amount_anomalies:
            add(
                "Anomaly detection",
                "high",
                f"{metrics.amount_anomalies} unusual invoice amounts detected.",
                "Compare invoice amounts with approved supplier history.",
                "Internal Audit",
            )

        if metrics.pending_rate >= 50:
            add(
                "Approval efficiency",
                "high",
                f"{metrics.pending_rate}% of invoices await approval.",
                "Prioritize outstanding invoice reviews.",
                "Finance Management",
            )

        elif metrics.pending_invoices:
            add(
                "Approval workflow",
                "medium",
                f"{metrics.pending_invoices} invoices await review.",
                "Review outstanding invoices within agreed deadlines.",
                "Accounts Payable",
            )

        if metrics.rejection_rate >= 20:
            add(
                "Supplier quality",
                "medium",
                f"Invoice rejection rate is {metrics.rejection_rate}%.",
                "Investigate recurring invoice rejection reasons.",
                "Procurement",
            )

        if len(metrics.currencies) > 1:
            add(
                "Currency management",
                "medium",
                "Multiple invoice currencies are present.",
                "Review expenditure separately for each currency.",
                "Finance",
            )

        if not recommendations:
            add(
                "Operational monitoring",
                "low",
                "No configured alert thresholds were triggered.",
                "Continue routine financial monitoring.",
                "Finance",
            )

        priority_order = {
            "critical": 0,
            "high": 1,
            "medium": 2,
            "low": 3,
        }

        recommendations.sort(key=lambda item: priority_order[item.priority])

        return ManagementReport(
            total_recommendations=len(recommendations),
            critical_actions=sum(
                item.priority == "critical" for item in recommendations
            ),
            high_priority_actions=sum(
                item.priority == "high" for item in recommendations
            ),
            overall_attention=recommendations[0].priority,
            recommendations=recommendations,
        )
