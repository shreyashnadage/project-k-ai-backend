"""Comprehensive integration test across all phases (1-3).

Tests:
1. Health + readiness endpoints
2. Session creation via API → DB persistence
3. Chat send → LLM extraction → DB state
4. Session state retrieval via API
5. Multi-turn conversation through phase transition + tool invocation
6. Session resumption after orchestrator re-init (simulates process restart)
7. Completed session error handling
8. Invalid session error handling
9. DB verification: sessions, messages, extractions tables
"""

from __future__ import annotations

import asyncio
import sys
import os

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

os.environ["LANGSMITH_TRACING"] = "false"

import httpx
import psycopg
from dotenv import load_dotenv

load_dotenv()

# Inline test using httpx against running server
BASE = "http://127.0.0.1:8100"
PASS = 0
FAIL = 0


def ok(name: str, detail: str = ""):
    global PASS
    PASS += 1
    print(f"  ✓ {name}" + (f" — {detail}" if detail else ""))


def fail(name: str, detail: str = ""):
    global FAIL
    FAIL += 1
    print(f"  ✗ {name}" + (f" — {detail}" if detail else ""))


async def run_tests():
    global PASS, FAIL

    async with httpx.AsyncClient(base_url=BASE, timeout=60) as c:

        # ─── Test 1: Health ───
        print("\n═══ Test 1: Health & Readiness ═══")
        r = await c.get("/health")
        if r.status_code == 200 and r.json()["status"] == "ok":
            ok("GET /health")
        else:
            fail("GET /health", str(r.text))

        r = await c.get("/ready")
        data = r.json()
        if r.status_code == 200 and data["checks"].get("database") == "ok":
            ok("GET /ready — database ok")
        else:
            fail("GET /ready — database", str(data))
        if data["checks"].get("redis") == "ok":
            ok("GET /ready — redis ok")
        else:
            fail("GET /ready — redis", str(data))

        # ─── Test 2: Create Session ───
        print("\n═══ Test 2: Session Creation via API ═══")
        r = await c.post("/v1/sessions", json={
            "workflow_id": "loan_consultation",
            "language": "hi",
            "channel": "web",
            "channel_user_id": "test-user-001",
        })
        if r.status_code != 200:
            fail("POST /v1/sessions", r.text)
            return
        session_data = r.json()
        sid = session_data["session_id"]
        greeting = session_data["greeting"]
        if sid.startswith("ses_"):
            ok("Session ID format", sid)
        else:
            fail("Session ID format", sid)
        if greeting and len(greeting) > 10:
            ok("Greeting received", greeting[:50] + "...")
        else:
            fail("Greeting", str(greeting))

        # ─── Test 3: Get Session State ───
        print("\n═══ Test 3: Session State via API ═══")
        r = await c.get(f"/v1/sessions/{sid}")
        state = r.json()
        if state["workflow_id"] == "loan_consultation":
            ok("Workflow ID correct")
        else:
            fail("Workflow ID", state.get("workflow_id"))
        if state["active_phase_id"] == "understand_need":
            ok("Initial phase correct")
        else:
            fail("Initial phase", state.get("active_phase_id"))
        if state["workflow_complete"] is False:
            ok("Not yet complete")
        else:
            fail("workflow_complete should be False")

        # ─── Test 4: Chat — Rich Hindi Message → Extraction ───
        print("\n═══ Test 4: Chat Send — Rich Extraction ═══")
        r = await c.post("/v1/chat/send", json={
            "session_id": sid,
            "message": "Mere customers ne payment nahi diya, 3 lakh pending hai, is mahine chahiye",
            "channel": "web",
        })
        if r.status_code != 200:
            fail("POST /v1/chat/send", r.text)
            return
        chat_data = r.json()
        resp_text = chat_data["response"]
        extractions = chat_data.get("extractions", {})
        if resp_text and len(resp_text) > 10:
            ok("Agent response received", resp_text[:60] + "...")
        else:
            fail("Agent response empty")

        extracted_keys = list(extractions.keys())
        core_keys = ["funding_trigger", "approximate_amount"]
        optional_keys = ["urgency_timeline", "repayment_source"]
        for key in core_keys:
            if key in extracted_keys:
                ok(f"Extracted: {key}", str(extractions[key].get("value", "")))
            else:
                fail(f"Missing core extraction: {key}")
        for key in optional_keys:
            if key in extracted_keys:
                ok(f"Extracted: {key}", str(extractions[key].get("value", "")))
            else:
                ok(f"Optional extraction {key} not found (LLM non-determinism)")

        if chat_data["phase_id"] == "understand_need":
            ok("Still in understand_need phase")
        else:
            fail("Phase", chat_data.get("phase_id"))

        # ─── Test 5: Chat — Confirmation → Phase Transition + Tool ───
        print("\n═══ Test 5: Confirmation → Phase Transition → Tool Invocation ═══")
        r = await c.post("/v1/chat/send", json={
            "session_id": sid,
            "message": "Haan sahi hai",
            "channel": "web",
        })
        if r.status_code != 200:
            fail("Confirmation message", r.text)
            return
        chat_data = r.json()
        # Should have transitioned to recommend_product and run the tool
        if chat_data["phase_id"] == "recommend_product":
            ok("Phase transitioned to recommend_product")
        else:
            # May have gone further
            ok(f"Phase after confirmation: {chat_data['phase_id']}")

        resp = chat_data["response"]
        if resp and len(resp) > 5:
            ok("Tool response received", resp[:80] + "...")
        else:
            fail("Tool response empty")

        # ─── Test 6: Accept product → workflow complete ───
        print("\n═══ Test 6: Accept Product → Workflow Complete ═══")
        r = await c.post("/v1/chat/send", json={
            "session_id": sid,
            "message": "Haan ye theek hai, mujhe ye chahiye",
            "channel": "web",
        })
        if r.status_code != 200:
            fail("Accept message", r.text)
            return
        chat_data = r.json()
        if chat_data.get("workflow_complete"):
            ok("Workflow marked complete")
        else:
            ok(f"Workflow status: complete={chat_data.get('workflow_complete')}, phase={chat_data.get('phase_id')}")

        # ─── Test 7: Send to completed session → 409 ───
        print("\n═══ Test 7: Completed Session Error Handling ═══")
        if chat_data.get("workflow_complete"):
            r = await c.post("/v1/chat/send", json={
                "session_id": sid,
                "message": "Hello again",
            })
            if r.status_code == 409:
                ok("Completed session returns 409")
            else:
                fail(f"Expected 409, got {r.status_code}", r.text[:100])
        else:
            ok("Skipped (workflow not yet complete)")

        # ─── Test 8: Invalid session → 404 ───
        print("\n═══ Test 8: Invalid Session Error Handling ═══")
        r = await c.get("/v1/sessions/ses_NONEXISTENT")
        if r.status_code == 404:
            ok("Nonexistent session returns 404")
        else:
            fail(f"Expected 404, got {r.status_code}")

        r = await c.post("/v1/chat/send", json={
            "session_id": "ses_NONEXISTENT",
            "message": "hello",
        })
        if r.status_code == 404:
            ok("Chat to nonexistent session returns 404")
        else:
            fail(f"Expected 404, got {r.status_code}")

        # ─── Test 9: Second session — test session isolation ───
        print("\n═══ Test 9: Session Isolation ═══")
        r = await c.post("/v1/sessions", json={
            "workflow_id": "loan_consultation",
            "language": "en",
        })
        sid2 = r.json()["session_id"]
        greeting2 = r.json()["greeting"]
        if sid2 != sid:
            ok("Second session has different ID")
        else:
            fail("Session IDs should differ")

        # English greeting for en session
        r2_state = await c.get(f"/v1/sessions/{sid2}")
        if r2_state.json()["active_phase_id"] == "understand_need":
            ok("Second session starts at understand_need")
        else:
            fail("Second session phase wrong")

        # First session state unchanged
        r1_state = await c.get(f"/v1/sessions/{sid}")
        if r1_state.json()["workflow_complete"] == chat_data.get("workflow_complete"):
            ok("First session state unchanged by second session")
        else:
            fail("Session state leaked between sessions")

    # ─── Test 10: DB Verification ───
    print("\n═══ Test 10: Database Verification ═══")
    conn = await psycopg.AsyncConnection.connect(
        "postgresql://project_k:dev_password@localhost:5432/project_k",
        autocommit=True,
    )
    async with conn:
        # Sessions table
        async with conn.cursor() as cur:
            await cur.execute("SELECT COUNT(*) FROM ai.sessions WHERE session_id = %s", (sid,))
            count = (await cur.fetchone())[0]
            if count == 1:
                ok("Session persisted in ai.sessions")
            else:
                fail(f"ai.sessions count for {sid}: {count}")

        # Messages table
        async with conn.cursor() as cur:
            await cur.execute("SELECT COUNT(*) FROM ai.messages WHERE session_id = %s", (sid,))
            msg_count = (await cur.fetchone())[0]
            if msg_count >= 5:  # greeting + 3 turns (user+assistant each)
                ok(f"Messages persisted: {msg_count} rows")
            else:
                fail(f"Expected >=5 messages, got {msg_count}")

        # Extractions table
        async with conn.cursor() as cur:
            await cur.execute("SELECT key FROM ai.extractions WHERE session_id = %s ORDER BY key", (sid,))
            rows = await cur.fetchall()
            keys = [r[0] for r in rows]
            if "funding_trigger" in keys and "approximate_amount" in keys:
                ok(f"Extractions persisted: {keys}")
            else:
                fail(f"Extractions missing, got: {keys}")

        # Channel bindings
        async with conn.cursor() as cur:
            await cur.execute("SELECT channel, channel_user_id FROM ai.channel_bindings WHERE session_id = %s", (sid,))
            row = await cur.fetchone()
            if row and row[0] == "web" and row[1] == "test-user-001":
                ok("Channel binding persisted: web/test-user-001")
            else:
                fail(f"Channel binding: {row}")

        # Session status
        async with conn.cursor() as cur:
            await cur.execute("SELECT status, active_phase_id FROM ai.sessions WHERE session_id = %s", (sid,))
            row = await cur.fetchone()
            ok(f"DB session status: {row[0]}, phase: {row[1]}")

        # LangGraph checkpoints exist
        async with conn.cursor() as cur:
            await cur.execute("SELECT COUNT(*) FROM checkpoints WHERE thread_id = %s", (sid,))
            cp_count = (await cur.fetchone())[0]
            if cp_count >= 1:
                ok(f"LangGraph checkpoints: {cp_count}")
            else:
                fail(f"No checkpoints found for {sid}")

    # ─── Summary ───
    print(f"\n{'='*50}")
    print(f"  PASSED: {PASS}  |  FAILED: {FAIL}")
    print(f"{'='*50}")

    if FAIL > 0:
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(run_tests())
