# Adding a New Workflow

This guide walks through creating a complete new workflow from scratch. We'll build a "Business Health Check" workflow that assesses an MSME's financial health through conversation.

## Step 1: Design the Conversation Flow

Before writing any config, sketch the phases:

```
1. gather_basics     → Collect business type, age, monthly revenue
2. assess_health     → Run a scoring tool, present results
```

Decide transitions:
- `gather_basics` → `completed` → `assess_health`
- `gather_basics` → `escalate` → `end`
- `assess_health` → `accepted` → `end`
- `assess_health` → `rejected` → `end`

## Step 2: Create the Workflow Config

Create `config/workflows/business_health_check.json`:

```json
{
  "workflow_id": "business_health_check",
  "version": "1.0",
  "display_name": "Business Health Check",
  "trigger_intents": ["health_check", "business_assessment"],
  "entry_message": {
    "hi": "Namaste! Main aapke business ki health check karunga. Kuch simple sawaal puchhunga — koi form nahi bharna padega!",
    "en": "Hello! I'll do a quick health check of your business. Just a few simple questions — no forms to fill!"
  },
  "phases": [
    {
      "id": "gather_basics",
      "policy_id": "gather_business_basics",
      "transitions": {
        "completed": "assess_health",
        "escalate": "end",
        "abandoned": "end"
      }
    },
    {
      "id": "assess_health",
      "policy_id": "health_assessment",
      "transitions": {
        "accepted": "end",
        "rejected": "end"
      }
    }
  ],
  "terminal_phases": ["end"]
}
```

## Step 3: Create the Policy Configs

### Phase 1 Policy: `gather_business_basics`

Create `config/policies/gather_business_basics.json`:

```json
{
  "policy_id": "gather_business_basics",
  "version": "1.0",
  "objective": "Understand the MSME's basic business profile — what they do, how long they've been running, and their approximate monthly revenue.",
  "persona": "You are a friendly business advisor doing a casual health check. You're not selling anything — just trying to understand the business. Keep it light and conversational.",

  "extractions": [
    {
      "key": "business_type",
      "type": "text",
      "required": true,
      "description": "What kind of business the user runs",
      "extraction_hint": "Users say 'kirana store', 'textile manufacturing', 'IT services'. Accept any description."
    },
    {
      "key": "business_age_years",
      "type": "integer",
      "required": true,
      "description": "How many years the business has been running",
      "validation": {"min": 0, "max": 100},
      "extraction_hint": "Users say '5 saal', '2 years', 'pichle 10 saal se'. Convert to integer years."
    },
    {
      "key": "monthly_revenue",
      "type": "currency_inr",
      "required": true,
      "description": "Approximate monthly revenue in INR",
      "validation": {"min": 10000, "max": 100000000},
      "extraction_hint": "Users say 'mahine ka 2-3 lakh hota hai'. Convert to integer INR."
    },
    {
      "key": "num_employees",
      "type": "integer",
      "required": false,
      "description": "Number of employees",
      "validation": {"min": 0, "max": 10000},
      "extraction_hint": "Users say '5 log kaam karte hain', 'sirf main akela'. If alone, set to 1."
    }
  ],

  "allowed_tools": [],

  "rules": [
    {"id": "one_question", "description": "Ask only one question per message.", "enforcement": "hard"},
    {"id": "no_judgment", "description": "Never judge or comment negatively on the business size or revenue.", "enforcement": "hard"},
    {"id": "casual_tone", "description": "Keep the conversation casual. Use phrases like 'accha', 'badhiya', 'chalo'.", "enforcement": "soft"}
  ],

  "exit_when": {
    "all_required_extractions_filled": true
  },
  "exit_action": {
    "type": "summarize_and_confirm",
    "confirmation_template": {
      "hi": "Accha, toh aapka {business_type} hai, {business_age_years} saal se chal raha hai, aur mahine ka ₹{monthly_revenue} ka business hai. Sahi hai?",
      "en": "So you run a {business_type}, it's been {business_age_years} years, and monthly revenue is around ₹{monthly_revenue}. Correct?"
    }
  },
  "max_turns": 6
}
```

### Phase 2 Policy: `health_assessment`

Create `config/policies/health_assessment.json`:

```json
{
  "policy_id": "health_assessment",
  "version": "1.0",
  "objective": "Present the business health assessment results and ask if the user wants to explore funding options.",
  "persona": "You are the same friendly advisor. Present the health check results positively — focus on strengths and opportunities, not weaknesses.",

  "extractions": [
    {
      "key": "wants_funding",
      "type": "boolean",
      "required": true,
      "description": "Whether the user wants to explore funding options based on the assessment",
      "extraction_hint": "Listen for 'haan', 'dekhte hain', 'sure' (true) or 'nahi', 'abhi nahi', 'baad mein' (false)."
    }
  ],

  "allowed_tools": ["health_score"],

  "rules": [
    {"id": "positive_framing", "description": "Always present results positively. Instead of 'your revenue is low', say 'there's room to grow'.", "enforcement": "hard"},
    {"id": "no_exact_scores", "description": "Don't show numeric scores. Use descriptions like 'acchi sthiti', 'improving'.", "enforcement": "hard"}
  ],

  "exit_when": {
    "all_required_extractions_filled": true
  },
  "exit_action": {
    "type": "silent_advance"
  },
  "max_turns": 4
}
```

## Step 4: Build the Tool (if needed)

If your workflow uses a tool (like `health_score` above), create it:

Create `src/agent/tools/health_score.py`:

```python
from agent.tools.base import ToolContext, ToolResult
from agent.tools.registry import tool_registry


@tool_registry.register
class HealthScoreTool:
    code = "health_score"
    description = "Assess business health based on profile data"
    required_extractions = ["business_type", "business_age_years", "monthly_revenue"]

    async def execute(self, context: ToolContext) -> ToolResult:
        age = context.extractions.get("business_age_years", 0)
        revenue = context.extractions.get("monthly_revenue", 0)
        biz_type = context.extractions.get("business_type", "")

        # Simple scoring logic
        score = 0
        strengths = []
        opportunities = []

        if age >= 3:
            score += 30
            strengths.append("Established business with track record")
        else:
            score += 10
            opportunities.append("Building business history")

        if revenue >= 500000:
            score += 40
            strengths.append("Strong monthly revenue")
        elif revenue >= 100000:
            score += 25
            strengths.append("Growing revenue")
        else:
            score += 10
            opportunities.append("Revenue growth potential")

        return ToolResult(
            tool_name=self.code,
            success=True,
            data={
                "score": score,
                "category": "strong" if score >= 60 else "growing" if score >= 30 else "emerging",
                "strengths_hi": strengths,
                "opportunities_hi": opportunities,
                "funding_eligible": score >= 30,
            },
        )
```

Register the import in `src/api/app.py` and `src/agent/cli.py`:

```python
import agent.tools.health_score  # noqa: F401
```

## Step 5: Test

### Via CLI

```bash
PYTHONPATH=src python -m agent.cli
```

The CLI defaults to `loan_consultation`. To test your new workflow, modify the `cli.py` or pass the workflow ID in your test script:

```python
sid, greeting = await orch.start_session("business_health_check", "hi")
```

### Via API

```bash
# Start the server
python run_server.py

# Create a session with the new workflow
curl -X POST http://localhost:8100/v1/sessions \
  -H "Content-Type: application/json" \
  -d '{"workflow_id": "business_health_check", "language": "hi"}'
```

## Step 6: Verify in Database

After running a conversation:

```sql
-- Check session was created with correct workflow
SELECT session_id, workflow_id, status, active_phase_id
FROM ai.sessions
WHERE workflow_id = 'business_health_check';

-- Check extractions were saved
SELECT key, value
FROM ai.extractions
WHERE session_id = 'ses_...';

-- Check conversation history
SELECT role, left(content, 80), turn_number
FROM ai.messages
WHERE session_id = 'ses_...'
ORDER BY message_id;
```

## Checklist

- [ ] Workflow JSON in `config/workflows/`
- [ ] Policy JSON(s) in `config/policies/`
- [ ] Tool implementation (if `allowed_tools` is non-empty)
- [ ] Tool import registered in `app.py` and `cli.py`
- [ ] Tested via CLI or API
- [ ] Extractions saved correctly in DB
- [ ] Phase transitions work as expected
- [ ] Edge cases: max turns, off-topic messages, empty messages
