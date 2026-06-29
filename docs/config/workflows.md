# Workflow Configuration Guide

Workflows define the overall conversation journey — which phases to execute, in what order, and what transitions are allowed.

## File Location

```
config/workflows/<workflow_id>.json
```

## Schema

```json
{
  "workflow_id": "string — unique identifier, matches filename",
  "version": "string — semantic version (e.g., '1.0')",
  "display_name": "string — human-readable name",
  "trigger_intents": ["array of intent strings that start this workflow"],
  "entry_message": {
    "hi": "Hindi greeting shown when session starts",
    "en": "English greeting shown when session starts"
  },
  "phases": [
    {
      "id": "string — unique phase identifier",
      "policy_id": "string — references a policy file",
      "transitions": {
        "outcome": "next_phase_id or 'end'"
      }
    }
  ],
  "terminal_phases": ["end"]
}
```

## Fields in Detail

### `workflow_id`

Unique string identifier. Used in API calls (`POST /v1/sessions` with `workflow_id`), in the session database, and to load the config file. Must match the JSON filename (without extension).

### `version`

Semantic version string. Used for config versioning when hot-reload is enabled (Phase 5).

### `trigger_intents`

List of intent labels that can start this workflow. Used by future intent-routing logic to automatically select the right workflow based on the user's first message.

### `entry_message`

Localized greeting messages keyed by language code. The session's `language` parameter selects which greeting to use. If the requested language isn't found, falls back to `hi`.

### `phases`

Ordered list of phase definitions. Each phase has:

#### `phases[].id`

Unique phase identifier within this workflow. Referenced in transitions and stored in session state.

#### `phases[].policy_id`

References a policy JSON file in `config/policies/<policy_id>.json`. The policy defines the phase's behavior — persona, extractions, rules, and exit conditions.

#### `phases[].transitions`

Maps outcomes to next phase IDs. The outcome is determined by the phase's exit logic:

| Outcome | When it happens |
|---------|-----------------|
| `completed` | All required extractions filled and confirmed |
| `accepted` | User accepted a recommendation (for tool phases) |
| `rejected` | User rejected a recommendation |
| `escalate` | Guardrails or turn limit triggered escalation |
| `abandoned` | User abandoned the conversation |

Any transition value of `"end"` (or any value in `terminal_phases`) ends the workflow.

### `terminal_phases`

List of phase IDs that represent conversation endpoints. When a transition points to one of these, `workflow_complete` is set to `true`.

## Example: Loan Consultation

```json
{
  "workflow_id": "loan_consultation",
  "version": "1.0",
  "display_name": "Loan Consultation & Requirement Gathering",
  "trigger_intents": ["new_loan", "need_funds", "business_help"],
  "entry_message": {
    "hi": "Namaste! Main aapka loan salahkaar hoon. Bataiye, aapke business mein kya chal raha hai?",
    "en": "Hello! I'm your loan advisor. Tell me what's going on in your business."
  },
  "phases": [
    {
      "id": "understand_need",
      "policy_id": "understand_business_need",
      "transitions": {
        "completed": "recommend_product",
        "escalate": "end",
        "abandoned": "end"
      }
    },
    {
      "id": "recommend_product",
      "policy_id": "product_recommendation",
      "transitions": {
        "accepted": "end",
        "rejected": "end"
      }
    }
  ],
  "terminal_phases": ["end"]
}
```

### How this workflow executes:

1. Session starts → user sees the Hindi/English greeting
2. **Phase: `understand_need`** — Agent asks about business situation, extracts `funding_trigger`, `approximate_amount`, `urgency_timeline`, `repayment_source`. When all required fields are filled, summarizes and asks for confirmation.
3. User confirms → transition `completed` → moves to `recommend_product`
4. **Phase: `recommend_product`** — Tool `recommend_product` runs automatically on phase entry. Agent presents the recommendation. Extracts `product_accepted` (boolean).
5. User accepts → transition `accepted` → `end` → workflow complete

## Adding a New Workflow

See the step-by-step guide: [Adding a New Workflow](../guides/adding-a-workflow.md).

## Multi-Phase Workflow Example

A more complex workflow with three phases:

```json
{
  "workflow_id": "detailed_assessment",
  "version": "1.0",
  "display_name": "Detailed Loan Assessment",
  "trigger_intents": ["detailed_assessment"],
  "entry_message": {
    "hi": "Namaste! Chaliye, aapke business ko detail mein samajhte hain.",
    "en": "Hello! Let's understand your business in detail."
  },
  "phases": [
    {
      "id": "business_profile",
      "policy_id": "gather_business_profile",
      "transitions": {
        "completed": "financial_check",
        "escalate": "end"
      }
    },
    {
      "id": "financial_check",
      "policy_id": "financial_assessment",
      "transitions": {
        "completed": "recommend_product",
        "escalate": "end"
      }
    },
    {
      "id": "recommend_product",
      "policy_id": "product_recommendation",
      "transitions": {
        "accepted": "end",
        "rejected": "business_profile"
      }
    }
  ],
  "terminal_phases": ["end"]
}
```

Note how `rejected` in `recommend_product` loops back to `business_profile` — the user can restart the assessment if they don't like the recommendation.
