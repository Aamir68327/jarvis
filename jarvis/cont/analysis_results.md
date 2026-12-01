# Why JARVIS Is Slow at Responding to Simple Messages

## Executive Summary

The current JARVIS processes **every single message** — even "hello" or "how are you" — through a massively expensive pipeline that was designed for tool-use commands. The backup version had the same fundamental architecture, but the current version has made it **significantly worse** by adding more sequential blocking operations to the critical path.

**Estimated overhead per simple message: 5–30+ seconds of unnecessary work.**

---

## 🔴 Critical Problems (Biggest Impact)

### 1. No Conversational Shortcut — Every Message Hits the Full Pipeline

**File:** [reasoner.py](file:///c:/Users/aamir%20amin/Desktop/jarvis/jarvis/intelligence/reasoner.py)

The `process_message()` function (line 244) runs the **entire** pipeline for every message, including greetings like "hi" or "how are you":

1. Code-switching interpretation
2. Regex-based deterministic routing checks (5+ regex patterns)
3. Memory recall (Qdrant semantic search + LTM fact search + conversation search)
4. User profile DB query
5. Short-term memory history fetch
6. **LLM call with full tool definitions**
7. Post-processing (generic-response detection, tool output substitution)
8. Store in short-term memory (Redis/local)
9. Store in long-term memory (PostgreSQL — 2 separate writes)
10. Store in semantic memory (embedding generation + Qdrant upsert)
11. Fire-and-forget preference extraction (another LLM call!)

The backup version (`jarvis_backup`) was slightly leaner but had the **same fundamental problem** — no fast path for conversational messages. However, the current version added steps 10 and 11, making it worse.

> [!CAUTION]
> **Step 11** (`extract_preferences_from_text`, [user_profile.py:87-133](file:///c:/Users/aamir%20amin/Desktop/jarvis/jarvis/memory/user_profile.py#L87-L133)) launches a **second full LLM call** via `generate_mini()` for every single message. Even though it's `asyncio.create_task()`, it competes for Ollama resources (which processes requests sequentially), potentially delaying the next user message.

---

### 2. LLM Provider Initialization on Every Call

**File:** [reasoner.py:462-463](file:///c:/Users/aamir%20amin/Desktop/jarvis/jarvis/intelligence/reasoner.py#L462-L463)

```python
llm = LLMProvider()
await llm.initialize()
```

Every single `process_message` call creates a **new `LLMProvider` instance** and calls `initialize()`, which makes an HTTP request to `GET /api/version` on Ollama to check connectivity. This is ~100-500ms wasted per message.

The backup version has the same issue — both create a new `LLMProvider()` per request.

---

### 3. Memory Recall Is Always Run (Even for "Hi")

**File:** [reasoner.py:412-423](file:///c:/Users/aamir%20amin/Desktop/jarvis/jarvis/intelligence/reasoner.py#L412-L423)

```python
memories = await manager.recall(query=content, limit=5, current_conversation_id=conversation_id)
```

The [MemoryManager.recall()](file:///c:/Users/aamir%20amin/Desktop/jarvis/jarvis/memory/manager.py#L72-L158) method does have a fast bypass for short messages < 4 chars and commands starting with "open", "launch", etc. — but **conversational messages like "how are you", "what's up", "tell me a joke"** all pass through. This triggers:

- **Semantic search** → Creates a new `LLMProvider()`, calls `llm.embed()` which loads `SentenceTransformer("all-MiniLM-L6-v2")` in a thread executor, generates embeddings, queries Qdrant
- **LTM fact search** → PostgreSQL query
- **Conversation search** (if triggered by keywords like "remember")

The backup version does the same recall but without the `current_conversation_id` parameter (minor difference).

---

### 4. Sentence-Transformers Loaded Per Embedding Call

**File:** [llm_provider.py:310-321](file:///c:/Users/aamir%20amin/Desktop/jarvis/jarvis/intelligence/llm_provider.py#L310-L321)

```python
async def _embed_local(self, texts: list[str]) -> list[list[float]]:
    loop = asyncio.get_event_loop()
    def _run():
        from sentence_transformers import SentenceTransformer
        model = SentenceTransformer("all-MiniLM-L6-v2")  # ← Loaded EVERY time!
        embeddings = model.encode(texts, normalize_embeddings=True)
        return embeddings.tolist()
    return await loop.run_in_executor(None, _run)
```

The `SentenceTransformer` model is **re-imported and re-loaded from disk on every call**. This is an expensive operation (~1-3 seconds). It happens during:
- Memory recall (semantic search)
- Memory store after response (semantic indexing)

That's **2x model loads per message**.

---

### 5. Tool Definitions Bloat the Prompt

**File:** [reasoner.py:466-469](file:///c:/Users/aamir%20amin/Desktop/jarvis/jarvis/intelligence/reasoner.py#L466-L469)

The `filter_relevant_tools()` function filters tools by keyword matching, but for a conversational message like "how are you", **none of the keywords match**, so it falls back to including `web_search`, `get_system_info`, and `send_email`:

```python
if not selected_tool_names:
    selected_tool_names.update(["web_search", "get_system_info", "send_email"])
```

These 3 tool schemas still get sent to the LLM, adding unnecessary tokens to evaluate. The backup version had the same issue but with only 2 fallback tools (`web_search`, `get_system_info`).

More critically, the current version has **5 more tool modules** than the backup (vision_ops, google_calendar, timer_widget, win_notifications, notify.ps1), meaning the `get_all_tools()` call returns more schemas to filter through.

---

### 6. Ollama `stream: False` — No Streaming for Chat

**File:** [llm_provider.py:212](file:///c:/Users/aamir%20amin/Desktop/jarvis/jarvis/intelligence/llm_provider.py#L212)

```python
"stream": False,
```

The `generate()` method (used for all chat requests) waits for the **entire response** to be generated before returning. For a local LLM like `qwen2.5:3b`, token generation takes time. The response is blocked until the last token is produced.

The WebSocket handler in [gateway.py:1098-1124](file:///c:/Users/aamir%20amin/Desktop/jarvis/jarvis/core/gateway.py#L1098-L1124) (`_handle_ws_chat`) also uses `process_message` (non-streaming), so the UI shows nothing until the entire response is ready.

---

## 🟡 Secondary Problems (Moderate Impact)

### 7. New Object Instantiation Everywhere

Every request creates new instances of:
- `MemoryManager()` — [reasoner.py:415](file:///c:/Users/aamir%20amin/Desktop/jarvis/jarvis/intelligence/reasoner.py#L415)
- `UserProfileMemory()` — [reasoner.py:429](file:///c:/Users/aamir%20amin/Desktop/jarvis/jarvis/intelligence/reasoner.py#L429)
- `ShortTermMemory()` — [reasoner.py:449](file:///c:/Users/aamir%20amin/Desktop/jarvis/jarvis/intelligence/reasoner.py#L449) (and again at line 568)
- `LongTermMemory()` — [reasoner.py:601](file:///c:/Users/aamir%20amin/Desktop/jarvis/jarvis/intelligence/reasoner.py#L601)
- `SemanticMemory()` — inside MemoryManager recall

Each `ShortTermMemory()` instance attempts a Redis connection check. Each instance re-reads settings. This adds up.

### 8. STM History Has No Limit by Default

[reasoner.py:450-451](file:///c:/Users/aamir%20amin/Desktop/jarvis/jarvis/intelligence/reasoner.py#L450-L451):
```python
history = await stm.get_history(conversation_id)
messages.extend(history)
```

No `limit` is passed, so it retrieves up to `STM_MAX_MESSAGES = 50` messages. All of these go into the LLM prompt. As a conversation grows, the prompt becomes massive, and the LLM takes longer and longer to process.

### 9. Post-Response Memory Operations Are Blocking

[reasoner.py:564-635](file:///c:/Users/aamir%20amin/Desktop/jarvis/jarvis/intelligence/reasoner.py#L564-L635) — After the LLM responds, the code sequentially:
1. Stores user message in STM
2. Stores each tool result in STM (iterating tool calls)
3. Stores assistant message in STM
4. Stores user message in LTM (PostgreSQL write)
5. Stores assistant message in LTM (PostgreSQL write)
6. Stores in semantic memory (embedding + Qdrant write)
7. Fires preference extraction task (another LLM call)

All of these happen **before** the response is returned to the user. In the backup version, steps 6 and 7 didn't exist.

---

## 🔵 Comparison: Current vs. Backup

| Aspect | Backup (Fast) | Current (Slow) |
|--------|--------------|----------------|
| `reasoner.py` size | 17 KB (395 lines) | 28 KB (654 lines) |
| `prompts.py` size | 9.2 KB | 10.4 KB (larger system prompt) |
| Registered tool modules | 13 | 14 (+vision_ops) + 5 new files |
| Deterministic routers | 1 (background tab) | 5 (background tab, open-in-app, ordinal ref, file ref, file explicit) |
| Post-LLM memory stores | STM + LTM | STM + LTM + **Semantic** + **Preference extraction** |
| Prompt sections added | — | Action-First Rule, Ground Truth Rule, Safety rule expansion |
| `process_message` accepts `model` param | No | Yes (minor) |

---

## 📋 Root Cause Summary (Ordered by Impact)

| # | Problem | Est. Latency Added | Where |
|---|---------|-------------------|-------|
| 1 | No fast path for conversational messages | All below compound | `reasoner.py` |
| 2 | Sentence-Transformer reloaded per embed call (×2) | 2-6 sec | `llm_provider.py:314-319` |
| 3 | LLM provider initialized (HTTP check) per request | 0.1-0.5 sec | `reasoner.py:462-463` |
| 4 | Semantic memory recall + store (embeddings) on every msg | 3-8 sec | `manager.py`, `semantic.py` |
| 5 | Preference extraction fires second LLM call | 3-15 sec (background) | `user_profile.py:87-133` |
| 6 | Non-streaming LLM response | Perceived delay | `llm_provider.py:212` |
| 7 | 50-message STM history loaded unthrottled | Variable | `reasoner.py:450` |
| 8 | All post-response DB writes block return | 0.5-2 sec | `reasoner.py:564-635` |
| 9 | New object instances per request (no singletons) | 0.1-0.3 sec | Throughout `reasoner.py` |
