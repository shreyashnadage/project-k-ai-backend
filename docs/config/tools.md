# Tool Configuration Guide

Tools are deterministic functions that the executor invokes when a phase requires them. They produce structured business logic outputs that the LLM then presents to the user in natural language.

## How Tools Work

1. A phase policy lists tool codes in `allowed_tools`
2. When the conversation enters that phase, the executor calls each tool's `execute()` method
3. The tool receives a `ToolContext` with the current session's extractions
4. The tool returns a `ToolResult` with structured data
5. The LLM uses the tool result to generate a natural language response

Tools are **not** called by the LLM. The LLM never decides which tools to run — that's determined by the policy config. Tools are purely deterministic.

## Building a New Tool

### Step 1: Create the tool file

```
src/agent/tools/my_tool.py
```

### Step 2: Implement ToolProtocol

```python
from agent.tools.base import ToolContext, ToolResult
from agent.tools.registry import tool_registry


@tool_registry.register
class MyTool:
    code = "my_tool"                          # Must match allowed_tools in policy
    description = "What this tool does"
    required_extractions = ["field_a", "field_b"]  # Minimum extractions needed

    async def execute(self, context: ToolContext) -> ToolResult:
        # context.extractions contains all extracted values as a flat dict
        field_a = context.extractions.get("field_a")
        field_b = context.extractions.get("field_b")

        # Your deterministic business logic here
        result = do_something(field_a, field_b)

        return ToolResult(
            tool_name=self.code,
            success=True,
            data={
                "recommendation": result,
                "details_hi": "Hindi explanation...",
                "details_en": "English explanation...",
            },
        )
```

### Step 3: Register the tool

The `@tool_registry.register` decorator handles registration automatically. You just need to ensure the module is imported at startup.

Add an import in `src/agent/cli.py` (for CLI) and `src/api/app.py` (for API):

```python
import agent.tools.my_tool  # noqa: F401
```

### Step 4: Reference in a policy

In your phase policy JSON:

```json
"allowed_tools": ["my_tool"]
```

## ToolContext

Every tool receives a `ToolContext` with:

| Field | Type | Description |
|-------|------|-------------|
| `session_id` | `str` | Current session ID |
| `phase_id` | `str` | Current phase ID |
| `extractions` | `dict[str, Any]` | Flat dict of all extractions (key → raw value) |
| `language` | `str` | User's language (`hi`, `en`) |
| `turn` | `int` | Current turn number |

**Note**: `extractions` contains raw values, not `ExtractionValue` objects. For example, `context.extractions["approximate_amount"]` returns `300000`, not `{"value": 300000, "confirmed": true}`.

## ToolResult

Every tool must return a `ToolResult`:

| Field | Type | Description |
|-------|------|-------------|
| `tool_name` | `str` | Must match `self.code` |
| `success` | `bool` | Whether the tool executed successfully |
| `data` | `dict` | Structured output — the LLM uses this to generate responses |
| `display_hint` | `str` | Optional hint for the LLM on how to present the result |

The `data` dict is flexible — include whatever the LLM needs to present the result naturally. Include localized text (`_hi`, `_en` suffixes) for multilingual support.

## Example: Product Recommendation Tool

The built-in `recommend_product` tool demonstrates the pattern:

```python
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
        )
        return ToolResult(
            tool_name=self.code,
            success=True,
            data=rec.to_dict(),
        )
```

The `_recommend()` function is a pure rules engine — no LLM calls. It maps business need parameters to OCEN 4.0 loan product types:

| Funding Trigger | Repayment Source | Product |
|-----------------|-----------------|---------|
| `purchase_order` | `customer_receivables` | PO Financing |
| `purchase_order` | other | Working Capital Loan |
| `receivable_delay` | any | Invoice Discounting |
| `inventory_restock` | any | Working Capital Loan |
| `gst_or_tax` | any (urgent) | Short-term Working Capital |
| `equipment` | any | Equipment Finance |
| default | any | Working Capital Loan |

## Tool Registry Internals

The `ToolRegistry` is a singleton dict that maps string codes to tool instances:

```python
tool_registry = ToolRegistry("tools")

# Registration (via decorator)
tool_registry.register(MyToolClass)   # Instantiates and stores

# Lookup (used by executor)
tool = tool_registry.get("my_tool")   # Returns instance or raises ToolNotFoundError
tool_registry.has("my_tool")          # Boolean check
tool_registry.all_codes()             # List all registered codes
tool_registry.get_enabled(["a", "b"]) # Get instances for a list of codes
```

## Testing Tools

Tools are easily testable because they're deterministic:

```python
import asyncio
from agent.tools.base import ToolContext

async def test_my_tool():
    from agent.tools.my_tool import MyTool
    tool = MyTool()
    ctx = ToolContext(
        session_id="test",
        phase_id="test_phase",
        extractions={"field_a": "value1", "field_b": "value2"},
        language="hi",
        turn=1,
    )
    result = await tool.execute(ctx)
    assert result.success
    assert "recommendation" in result.data
```
