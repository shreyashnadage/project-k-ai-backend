# Policy Configuration Guide

Policies define the behavior of a single conversation phase — what persona the agent adopts, what data to extract, what rules to enforce, and when the phase is done.

## File Location

```
config/policies/<policy_id>.json
```

## Schema

```json
{
  "policy_id": "string — unique, matches filename",
  "version": "string",
  "objective": "string — what this phase is trying to accomplish",
  "persona": "string — detailed persona instructions for the LLM",
  "extractions": [ ... ],
  "allowed_tools": ["tool_code_1", "tool_code_2"],
  "rules": [ ... ],
  "exit_when": { ... },
  "exit_action": { ... },
  "max_turns": 10
}
```

## Fields in Detail

### `objective`

A clear statement of what this phase must accomplish. This is injected into the LLM system prompt to keep the conversation focused. Write it as if briefing a human agent.

**Good**: "Understand what the MSME owner needs funding for, how much, and how urgently, through natural conversation."  
**Bad**: "Collect loan parameters."

### `persona`

Detailed persona instructions. This shapes the agent's tone, language, and behavior. Be specific:

```json
"persona": "You are a friendly, experienced loan advisor who has helped thousands of small Indian businesses get funding. You speak simply in the user's language (Hindi, English, or Hinglish — match whatever they use). You avoid all financial jargon. You ask one thing at a time."
```

Key things to include:
- Tone (friendly, professional, casual)
- Language behavior (match user's language, avoid jargon)
- Conversation style (one question at a time, always acknowledge)
- Domain knowledge framing (what you know, what you don't promise)

### `extractions`

Array of extraction specifications. Each defines one piece of structured data to pull from the conversation.

#### Extraction Fields

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `key` | string | yes | Unique identifier (snake_case). Stored in DB. |
| `type` | enum | yes | `enum`, `currency_inr`, `integer`, `text`, `boolean` |
| `required` | boolean | no | Default `true`. Required extractions must be filled before the phase can exit. |
| `description` | string | yes | What this field represents. Shown to the LLM. |
| `values` | array | for `enum` | Allowed enum values with indicators. |
| `validation` | object | no | `{min, max, pattern}` for numeric/text validation. |
| `extraction_hint` | string | no | Instructions to the LLM on how to identify this value. |
| `if_missing_after_turns` | integer | no | If set, the agent explicitly asks for this field after N turns. |

#### Enum Extractions

For `type: "enum"`, you must provide a `values` array:

```json
{
  "key": "funding_trigger",
  "type": "enum",
  "required": true,
  "description": "The core reason why the business needs funds right now",
  "values": [
    {
      "id": "purchase_order",
      "label": "Purchase order fulfillment",
      "indicators": ["order mila", "order aaya", "PO", "supply karna"]
    },
    {
      "id": "receivable_delay",
      "label": "Customer payments delayed",
      "indicators": ["payment nahi aaya", "pending payment", "udhar"]
    }
  ],
  "extraction_hint": "Listen for WHY they need money. Users rarely state this directly — infer from context."
}
```

**`indicators`**: Natural language phrases (in any language) that suggest this enum value. These are injected into the LLM prompt to improve extraction accuracy. Include Hindi, English, and Hinglish variants.

#### Currency Extractions

```json
{
  "key": "approximate_amount",
  "type": "currency_inr",
  "required": true,
  "description": "How much money the business needs (in INR)",
  "validation": {"min": 50000, "max": 50000000},
  "extraction_hint": "Users say '2-3 lakh' (use midpoint 250000), '5L' (500000). Convert lakh=100000, crore=10000000."
}
```

The LLM converts colloquial amounts ("2-3 lakh", "50 hazar") to integer INR values. The `validation` range catches hallucinated amounts.

#### Boolean Extractions

```json
{
  "key": "product_accepted",
  "type": "boolean",
  "required": true,
  "description": "Whether the user accepts the recommended product",
  "extraction_hint": "Listen for 'haan', 'theek hai', 'proceed' (true) or 'nahi', 'sochna padega' (false)."
}
```

### `allowed_tools`

Array of tool codes that can be invoked when this phase is entered. Tools run automatically on first entry into the phase, before the LLM generates a response.

```json
"allowed_tools": ["recommend_product"]
```

An empty array means no tools — the phase is pure conversation.

### `rules`

Array of conversation rules the agent must follow:

```json
{
  "id": "no_jargon",
  "description": "Never use these words: collateral, invoice discounting, tenure, disbursement, OCEN, NBFC, processing fee, interest rate spread.",
  "enforcement": "hard"
}
```

| Field | Description |
|-------|-------------|
| `id` | Unique rule identifier |
| `description` | The rule itself — injected into LLM prompt AND checked by outbound guardrails |
| `enforcement` | `hard` = violation causes regeneration. `soft` = included in prompt but not actively enforced. |

#### Rule Writing Tips

- Be specific. "No jargon" is vague. List the exact words to avoid.
- Include examples where helpful.
- Rules with `hard` enforcement are checked against the generated response. If a violation is detected, the response is regenerated with the rule violation highlighted.

### `exit_when`

Conditions that trigger the phase to exit:

```json
"exit_when": {
  "all_required_extractions_filled": true
}
```

Currently supports:
- `all_required_extractions_filled: true` — Phase exits when every extraction with `required: true` has a value.

### `exit_action`

What happens when exit conditions are met:

#### `summarize_and_confirm`

Summarizes all extractions and asks the user to confirm before advancing:

```json
"exit_action": {
  "type": "summarize_and_confirm",
  "confirmation_template": {
    "hi": "Accha, toh main samajh gaya:\n• Zaroorat: {funding_trigger}\n• Raqam: ₹{approximate_amount}\n• Kab tak: {urgency_timeline}\n\nKya yeh sahi hai?",
    "en": "Got it, here's what I understand:\n• Need: {funding_trigger}\n• Amount: ₹{approximate_amount}\n• Timeline: {urgency_timeline}\n\nIs this correct?"
  }
}
```

Template variables (`{key}`) are replaced with extracted values. The agent waits for confirmation before transitioning.

#### `silent_advance`

Silently advances to the next phase without asking for confirmation:

```json
"exit_action": {
  "type": "silent_advance"
}
```

Used for phases where confirmation would feel unnatural (e.g., after the user accepts a product recommendation).

### `max_turns`

Maximum number of turns before the phase escalates. Prevents conversations from going in circles.

```json
"max_turns": 8
```

## Complete Example: Understanding Business Need

```json
{
  "policy_id": "understand_business_need",
  "version": "1.0",
  "objective": "Understand what the MSME owner needs funding for, how much, and how urgently, through natural conversation.",
  "persona": "You are a friendly, experienced loan advisor who has helped thousands of small Indian businesses get funding. You speak simply in the user's language. You avoid all financial jargon. You ask one thing at a time. You always briefly acknowledge what the user said before moving forward.",

  "extractions": [
    {
      "key": "funding_trigger",
      "type": "enum",
      "required": true,
      "description": "The core reason why the business needs funds right now",
      "values": [
        {"id": "purchase_order", "label": "Purchase order fulfillment", "indicators": ["order mila", "PO"]},
        {"id": "receivable_delay", "label": "Customer payments delayed", "indicators": ["payment nahi aaya", "udhar"]},
        {"id": "inventory_restock", "label": "Inventory/stock purchase", "indicators": ["stock kharidna", "maal laana"]},
        {"id": "gst_or_tax", "label": "GST or statutory payment", "indicators": ["GST bharna", "tax"]},
        {"id": "equipment", "label": "Equipment or expansion", "indicators": ["machine", "expand"]},
        {"id": "general_working_capital", "label": "General cash crunch", "indicators": ["cash flow", "paisa nahi"]}
      ],
      "extraction_hint": "Listen for WHY they need money. Infer from context."
    },
    {
      "key": "approximate_amount",
      "type": "currency_inr",
      "required": true,
      "validation": {"min": 50000, "max": 50000000},
      "extraction_hint": "Convert lakh=100000, crore=10000000, k/hazar=1000.",
      "if_missing_after_turns": 3
    },
    {
      "key": "urgency_timeline",
      "type": "enum",
      "required": true,
      "values": [
        {"id": "within_week", "label": "Within this week", "indicators": ["jaldi", "urgent"]},
        {"id": "within_month", "label": "Within this month", "indicators": ["is mahine"]},
        {"id": "within_quarter", "label": "2-3 months", "indicators": ["2-3 mahine"]},
        {"id": "flexible", "label": "No rush", "indicators": ["koi jaldi nahi"]}
      ]
    },
    {
      "key": "repayment_source",
      "type": "enum",
      "required": false,
      "values": [
        {"id": "customer_receivables", "label": "Customer will pay", "indicators": ["customer pay karega"]},
        {"id": "daily_sales", "label": "Daily sales", "indicators": ["daily sales", "roz ki kamai"]},
        {"id": "seasonal_income", "label": "Seasonal revenue", "indicators": ["season mein"]},
        {"id": "unknown", "label": "Not sure yet", "indicators": []}
      ]
    }
  ],

  "allowed_tools": [],

  "rules": [
    {"id": "one_question", "description": "Never ask more than one question per message.", "enforcement": "hard"},
    {"id": "no_jargon", "description": "Never use: collateral, invoice discounting, tenure, disbursement, OCEN, NBFC.", "enforcement": "hard"},
    {"id": "no_promises", "description": "Never promise a specific interest rate or approval.", "enforcement": "hard"},
    {"id": "acknowledge_first", "description": "Always acknowledge what the user said before asking the next question.", "enforcement": "soft"},
    {"id": "smart_extraction", "description": "Extract ALL information from a single message. Never re-ask.", "enforcement": "hard"}
  ],

  "exit_when": {
    "all_required_extractions_filled": true
  },
  "exit_action": {
    "type": "summarize_and_confirm",
    "confirmation_template": {
      "hi": "Accha, toh main samajh gaya:\n• Zaroorat: {funding_trigger}\n• Raqam: ₹{approximate_amount}\n• Kab tak: {urgency_timeline}\n\nKya yeh sahi hai?",
      "en": "Got it:\n• Need: {funding_trigger}\n• Amount: ₹{approximate_amount}\n• Timeline: {urgency_timeline}\n\nIs this correct?"
    }
  },
  "max_turns": 8
}
```

## Writing Effective Extraction Hints

The `extraction_hint` field is your most powerful lever for extraction accuracy. Tips:

1. **Explain inference, not just matching.** Users don't say "my funding trigger is receivable delay." They say "customer ne payment nahi diya." The hint should explain how to infer.

2. **Cover multiple languages.** Include Hindi, English, and Hinglish examples.

3. **Handle ambiguity.** "2-3 lakh" — tell the LLM to use the midpoint. "bahut paisa" — tell it to NOT guess.

4. **Set boundaries.** "If the user doesn't mention this, mark as `__not_mentioned__`" — this prevents hallucination.

## Writing Effective Rules

1. **Be exhaustive for hard rules.** Instead of "no jargon", list every forbidden word.
2. **One constraint per rule.** Don't combine "no jargon AND one question at a time."
3. **Use `soft` enforcement** for style guidelines that shouldn't block responses.
4. **Test your rules** — the outbound guardrail scans responses for `hard` rule violations.
