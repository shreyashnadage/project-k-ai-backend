# Core Concepts

## Workflows

A **workflow** is a complete conversation journey. It defines:

- An entry message (greeting) in multiple languages
- An ordered list of **phases** the conversation moves through
- **Transitions** between phases (which phase comes next, based on outcome)
- **Terminal phases** that end the conversation

Example: the `loan_consultation` workflow has two phases — `understand_need` (gather requirements) → `recommend_product` (present and confirm a loan product).

Workflows are defined in JSON files under `config/workflows/`. See [Workflow Config Guide](../config/workflows.md).

## Phases and Policies

A **phase** is one stage of the conversation (e.g., "understand what the user needs"). Each phase has a **policy** — a JSON document that tells the executor exactly how to behave:

- **Persona**: Who the agent pretends to be (tone, language, style)
- **Extractions**: What structured data to pull from the conversation
- **Rules**: Hard and soft constraints on agent responses
- **Tools**: Which tools can be invoked when this phase completes
- **Exit conditions**: When the phase is done (e.g., all required fields extracted)
- **Exit action**: What happens at the end (summarize and confirm, silently advance, etc.)

Policies are defined in JSON files under `config/policies/`. See [Policy Config Guide](../config/policies.md).

## Extractions

**Extractions** are structured data points that the agent pulls from natural conversation. Instead of making the user fill a form, the LLM identifies and extracts values from free-form text.

Each extraction has:
- A **key** (e.g., `funding_trigger`)
- A **type** (`enum`, `currency_inr`, `text`, `boolean`, `integer`)
- **Required** or optional
- For enums: a list of allowed values with natural language **indicators**
- An **extraction hint**: instructions to the LLM on how to identify this value

The extraction system is dynamic — the LLM receives a JSON Schema built from the policy config and returns structured JSON. The executor merges new extractions with existing ones, never overwriting confirmed values.

### Extraction Types

| Type | Description | Example |
|------|-------------|---------|
| `enum` | One of a fixed set of values | `funding_trigger`: `purchase_order`, `receivable_delay`, etc. |
| `currency_inr` | Indian Rupee amount (integer) | `approximate_amount`: `300000` |
| `integer` | Whole number | Any numeric field |
| `text` | Free-form text | `business_type`: `"textile manufacturing"` |
| `boolean` | True/false | `product_accepted`: `true` |

### Extraction Lifecycle

```
User says: "Mere customers ne payment nahi diya, 3 lakh pending"
                    │
                    ▼
    LLM structured_output() with JSON Schema
                    │
                    ▼
    Extracted: {
        funding_trigger: "receivable_delay",
        approximate_amount: 300000,
        urgency_timeline: "__not_mentioned__"  ← sentinel
    }
                    │
                    ▼
    Merge with existing (skip sentinels, keep confirmed)
                    │
                    ▼
    Check: all required filled? → Yes → exit_action
                                → No  → continue collecting
```

## Tool System

Tools are deterministic functions invoked by the executor when a phase's `allowed_tools` list includes them and the phase is entering for the first time. Tools are **not** called by the LLM — the LLM generates the conversation, tools generate structured business logic.

### ToolProtocol

Every tool implements:

```python
class ToolProtocol(Protocol):
    code: str                          # Unique identifier, matches policy config
    description: str                   # Human-readable
    required_extractions: list[str]    # Must be present before invocation
    async def execute(self, context: ToolContext) -> ToolResult: ...
```

### ToolRegistry

Tools self-register via decorator:

```python
@tool_registry.register
class RecommendProductTool:
    code = "recommend_product"
    ...
```

The executor looks up tools by code from the policy's `allowed_tools` list. Adding a new tool requires:
1. Implement `ToolProtocol`
2. Decorate with `@tool_registry.register`
3. Import the module (to trigger registration)
4. Reference the code in a policy's `allowed_tools`

See [Tool Config Guide](../config/tools.md).

## LLM Provider

The `LLMProvider` Protocol abstracts the LLM backend:

```python
class LLMProvider(Protocol):
    async def chat(self, messages, temperature, max_tokens, **kwargs) -> str
    async def structured_output(self, messages, schema, schema_name, **kwargs) -> dict
    async def close(self) -> None
```

Currently implemented by `SarvamClient` (Sarvam AI sarvam-30b model). The protocol enables swapping LLM providers or adding fallback chains without changing any other code.

### Two LLM Call Patterns

1. **`chat()`** — Free-form text generation. Used for conversational responses.
2. **`structured_output()`** — JSON Schema-constrained output. Used for extraction.

## Guardrails

Three layers of protection run on every turn:

1. **PII Redaction** (inbound): Masks Aadhaar numbers, PAN cards, phone numbers, emails in user messages before they reach the LLM.

2. **Scope Check** (inbound): Detects off-topic messages and returns a redirect response instead of processing them.

3. **Outbound Rule Enforcement** (outbound): Scans the agent's response against the policy's rules (e.g., no financial jargon, no rate promises) and regenerates if violations are found.

## ConfigStore

The `ConfigStore` loads and caches workflow and policy JSON files:

```python
store = ConfigStore(config_dir=Path("config"))
workflow = store.get_workflow("loan_consultation")
policy = store.get_policy("understand_business_need")
```

Currently filesystem-backed. Phase 5 will add database-backed config with hot-reload and versioning via the `ai.config_versions` table.
