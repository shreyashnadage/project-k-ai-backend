"""Product recommendation engine — pure deterministic rules, no LLM."""

from __future__ import annotations

from dataclasses import dataclass

from agent.tools.base import ToolContext, ToolResult
from agent.tools.registry import tool_registry


@dataclass
class ProductRecommendation:
    product_type: str
    product_name_hi: str
    product_name_en: str
    why_suitable_hi: str
    why_suitable_en: str
    typical_rate_range: str
    typical_tenure: str
    required_artifacts: list[str]

    def to_dict(self) -> dict:
        return {
            "product_type": self.product_type,
            "product_name_hi": self.product_name_hi,
            "product_name_en": self.product_name_en,
            "why_suitable_hi": self.why_suitable_hi,
            "why_suitable_en": self.why_suitable_en,
            "typical_rate_range": self.typical_rate_range,
            "typical_tenure": self.typical_tenure,
            "required_artifacts": self.required_artifacts,
        }


def _recommend(
    funding_trigger: str,
    approximate_amount: int,
    urgency_timeline: str,
    repayment_source: str | None = None,
    business_type: str | None = None,
) -> ProductRecommendation:
    """Deterministic rules engine: map business need → best OCEN product."""

    if funding_trigger == "purchase_order":
        if repayment_source == "customer_receivables":
            return ProductRecommendation(
                product_type="PO_FINANCING",
                product_name_hi="Purchase Order Financing",
                product_name_en="Purchase Order Financing",
                why_suitable_hi="Aapke paas order hai aur customer payment karega — isi order ke basis par loan milega aur customer jab pay karega toh loan adjust ho jayega.",
                why_suitable_en="You have a confirmed order and the customer will pay — the loan is backed by this order and settles when your customer pays.",
                typical_rate_range="14-20% PA",
                typical_tenure="30-90 days",
                required_artifacts=["purchase_order_copy", "buyer_details"],
            )
        return ProductRecommendation(
            product_type="WORKING_CAPITAL",
            product_name_hi="Working Capital Loan",
            product_name_en="Working Capital Loan",
            why_suitable_hi="Aapko order fulfill karne ke liye paisa chahiye — working capital loan se aap stock kharid sakte hain aur business chala sakte hain.",
            why_suitable_en="You need funds to fulfill an order — a working capital loan lets you buy stock and keep the business running.",
            typical_rate_range="12-18% PA",
            typical_tenure="3-12 months",
            required_artifacts=["bank_statement_6months", "gst_returns"],
        )

    if funding_trigger == "receivable_delay":
        return ProductRecommendation(
            product_type="INVOICE_DISCOUNTING",
            product_name_hi="Invoice se turant paisa",
            product_name_en="Invoice Discounting",
            why_suitable_hi="Aapke customers ne abhi tak pay nahi kiya — aap un invoices ke basis par turant paisa le sakte hain. Jab customer pay karega, loan khatam.",
            why_suitable_en="Your customers haven't paid yet — you can get instant cash against those pending invoices. When they pay, the loan closes.",
            typical_rate_range="10-16% PA",
            typical_tenure="30-90 days",
            required_artifacts=["unpaid_invoices", "buyer_details", "gst_returns"],
        )

    if funding_trigger == "inventory_restock":
        return ProductRecommendation(
            product_type="WORKING_CAPITAL",
            product_name_hi="Working Capital Loan",
            product_name_en="Working Capital Loan",
            why_suitable_hi="Stock kharidne ke liye working capital loan sabse accha hai — aap maal kharidein, bechein, aur monthly EMI se wapas karein.",
            why_suitable_en="A working capital loan is ideal for restocking — buy goods, sell them, and repay in monthly installments.",
            typical_rate_range="12-18% PA",
            typical_tenure="3-12 months",
            required_artifacts=["bank_statement_6months", "gst_returns"],
        )

    if funding_trigger == "gst_or_tax":
        if urgency_timeline == "within_week":
            return ProductRecommendation(
                product_type="SHORT_TERM_WORKING_CAPITAL",
                product_name_hi="Short-term Business Loan",
                product_name_en="Short-term Working Capital",
                why_suitable_hi="GST ya tax payment ke liye chhota sa loan — jaldi milta hai aur 1-3 mahine mein wapas kar sakte hain.",
                why_suitable_en="A short-term loan for your tax payment — quick disbursement and repay within 1-3 months.",
                typical_rate_range="15-22% PA",
                typical_tenure="30-90 days",
                required_artifacts=["gst_challan", "bank_statement_3months"],
            )
        return ProductRecommendation(
            product_type="WORKING_CAPITAL",
            product_name_hi="Working Capital Loan",
            product_name_en="Working Capital Loan",
            why_suitable_hi="Tax payment ke liye working capital loan le sakte hain — EMI se wapas karein.",
            why_suitable_en="A working capital loan can cover your tax obligation — repay in EMIs.",
            typical_rate_range="12-18% PA",
            typical_tenure="3-12 months",
            required_artifacts=["bank_statement_6months", "gst_returns"],
        )

    if funding_trigger == "equipment":
        return ProductRecommendation(
            product_type="EQUIPMENT_FINANCE",
            product_name_hi="Machine/Equipment Loan",
            product_name_en="Equipment Finance",
            why_suitable_hi="Naya machine ya equipment ke liye loan — machine hi guarantee ka kaam karti hai, alag se kuch nahi dena padta.",
            why_suitable_en="Loan for new equipment — the equipment itself serves as security, no separate collateral needed.",
            typical_rate_range="11-16% PA",
            typical_tenure="12-48 months",
            required_artifacts=["equipment_quotation", "bank_statement_6months"],
        )

    # general_working_capital or unknown
    return ProductRecommendation(
        product_type="WORKING_CAPITAL",
        product_name_hi="Working Capital Loan",
        product_name_en="Working Capital Loan",
        why_suitable_hi="Business chalane ke liye working capital loan — aapki daily sales ya bank transactions ke basis par loan milta hai.",
        why_suitable_en="A working capital loan to keep your business running — assessed based on your daily sales or bank transactions.",
        typical_rate_range="12-18% PA",
        typical_tenure="3-12 months",
        required_artifacts=["bank_statement_6months", "gst_returns"],
    )


@tool_registry.register
class RecommendProductTool:
    code = "recommend_product"
    description = "Deterministic product recommendation based on extracted business needs"
    required_extractions = ["funding_trigger", "approximate_amount"]

    async def execute(self, context: ToolContext) -> ToolResult:
        rec = _recommend(
            funding_trigger=context.extractions.get("funding_trigger", "general_working_capital"),
            approximate_amount=context.extractions.get("approximate_amount", 0),
            urgency_timeline=context.extractions.get("urgency_timeline", "flexible"),
            repayment_source=context.extractions.get("repayment_source"),
            business_type=context.extractions.get("business_type"),
        )
        return ToolResult(
            tool_name=self.code,
            success=True,
            data=rec.to_dict(),
        )
