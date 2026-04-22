# OS Agent - Code Planning (Phase 2)

Date: 2026-04-22

---

## 1. Current Status Summary

### What's Built

The project has a complete 6-layer architecture with ~7000+ lines of Python and a React frontend:

| Layer | Status | Key Files |
|-------|--------|-----------|
| Frontend (React) | Built | `frontend/src/` |
| API (FastAPI) | Built | `src/api/` |
| Agent (LangGraph) | Built | `src/graph/` |
| Chains (LLM + Heuristic) | Built | `src/chains/` |
| Safety | Built | `src/security/` |
| Tools (5 tools) | Built | `src/tools/` |
| Services (SSH, Voice) | Built | `src/services/` |
| Storage (Audit) | Built | `src/storage/` |
| CLI (Typer) | Built | `src/cli/` |

### Test Results

- **177 passed / 29 failed** (full sweep)
- Stable core: API schemas, safety classifier/policies, audit, SSH, speech, all 5 tools
- Failure clusters: graph/workflow patch targets (code-test drift), response formatting, medium-risk confirmation gap

### Manual Testing (4 Rounds)

| Category | Pass Rate | Key Gaps |
|----------|-----------|----------|
| Disk monitor | Pass | - |
| Process monitor | Partial | No memory-sort mode |
| Port monitor | Partial | Chinese compact phrasing loses port number |
| File search | Fail | Path extraction broken; degrades to `/` |
| Environment detect | Partial | Generic response, data shape mismatch |
| User create/delete | Pass | No confirmation for MEDIUM risk |
| Multi-step | Fail | Collapses to first intent |
| Context follow-up | Fail | Returns `unknown` |
| Casual conversation | Fail | Returns `unknown` with error message |

---

## 2. Root Cause Analysis

The system works as a **single-intent keyword matcher with direct tool mapping**, but falls short as a **natural-language understanding agent**. The 6 root causes:

### R1: Parameter extraction is regex/heuristic-only

`src/chains/intent.py` uses keyword matching and simple regex to extract slots. This works for obvious cases (`check disk usage`) but fails for:
- Embedded paths: `在 /var/log 中查找 *.log` -> path becomes `/`
- Compact numbers: `检查8000号端口` -> port becomes `None`
- Named targets: `show nginx processes` -> process_name not extracted

**Root cause:** The LLM-based extraction path exists but is bypassed when the heuristic path fires first, and the heuristic path cannot extract these values.

### R2: Multi-step detection is not implemented

`src/chains/dialogue.py` and `src/chains/intent.py` both attempt to detect multi-intent, but the current logic:
- Detects conjunctions (`和`, `and`, `然后`)
- But then only routes to the first matched intent
- No mechanism to decompose into multiple execution steps

**Root cause:** The dialogue orchestrator routes to a single intent; the task planner receives at most one plan entry.

### R3: Context is not carried between turns

The LangGraph agent uses `MemorySaver` for checkpointing, but:
- The intent parser does not consume conversation history
- Follow-up questions like `What about text files?` have no reference to the previous `file_search` context
- The heuristic parser has zero context awareness

**Root cause:** Intent parsing is stateless; previous intents and parameters are not available to the parser.

### R4: Response formatter and tool output schemas are misaligned

`src/chains/response.py` templates expect certain key names (`system_info`), but tools produce different keys (`environment`). When keys don't match, the formatter falls back to generic strings like `已获取系统信息。`

**Root cause:** No contract enforcement between tool output schema and response template expected keys.

### R5: MEDIUM-risk operations skip confirmation

`src/graph/nodes.py` only forces confirmation for `HIGH` risk and above. User create/delete are classified as `MEDIUM`, so they execute without any confirmation step.

**Root cause:** Confirmation threshold is too high for competition safety expectations.

### R6: No graceful handling for out-of-scope requests

When intent is `unknown`, the system returns `操作失败：无意图工具可用：未知`. This is an internal error message, not a user-facing explanation.

**Root cause:** The `unknown` intent path has no friendly fallback handler.

---

## 3. Improvement Plan (Priority Order)

### Phase A: Fix Critical Bugs and Alignment (Days 1-2)

Goal: Make existing features work correctly before adding new ones.

#### A1: Fix response formatting alignment

**Problem:** Tool output keys don't match response template expectations.
**Files:** `src/chains/response.py`, `src/tools/environment.py`, `src/graph/nodes.py`
**Approach:**
1. Define a canonical result schema per tool (e.g., `ToolResult` with `tool_name`, `data: dict`, `success: bool`)
2. Normalize tool outputs in `base.py` to always produce this schema
3. Update response templates to consume the canonical keys
4. Add a validation step in the response formatter that logs key mismatches

**Test:** Environment detect should return structured system details, not `已获取系统信息。`

#### A2: Fix graph/workflow test failures (code-test drift)

**Problem:** Tests patch `src.graph.nodes.parse_intent` which no longer exists as a direct attribute.
**Files:** `tests/test_graph/test_agent.py`, `tests/test_graph/test_state.py`, `src/graph/nodes.py`
**Approach:**
1. Update patch targets to match current lazy-wrapper attributes (`_get_parse_intent()`)
2. OR refactor `nodes.py` to expose stable patch points
3. Fix `checkpointer is not None` test expectation

**Test:** All graph tests pass without `AttributeError`

#### A3: Add friendly fallback for unknown intent

**Problem:** `unknown` intent produces `操作失败` error message.
**Files:** `src/chains/response.py`, `src/graph/nodes.py`
**Approach:**
1. Add a `help_response` template that lists supported capabilities
2. In the response formatter, when intent is `unknown`, generate a friendly scope explanation
3. Example output: `我可以帮您完成以下操作：磁盘查询、进程监控、端口检查、文件搜索、用户管理、环境检测。请告诉我您需要什么帮助？`

**Test:** `你好吗？` and `你有什么作用？` return friendly scope messages

---

### Phase B: Strengthen Parameter Extraction (Days 2-4)

Goal: User-provided constraints (paths, port numbers, process names) must survive the intent parsing stage.

#### B1: Improve LLM-based intent parsing reliability

**Problem:** Heuristic parser fires first and often loses parameters.
**Files:** `src/chains/intent.py`
**Approach:**
1. Restructure parsing priority: try LLM first, fall back to heuristic only when LLM is unavailable
2. When LLM returns, validate that extracted parameters are non-empty for required slots
3. If LLM extraction fails but heuristic identifies the intent, do a **second pass** using regex specifically for the known missing slots
4. Add slot-specific extractors:
   - Path extractor: regex for `/[\w/.-]+` patterns
   - Port extractor: regex for Chinese/English number phrases (`\d+号端口`, `port \d+`, `端口\s*\d+`)
   - Process name extractor: capture known process names after keywords (`show X processes`, `查看X进程`)
   - Filename extractor: capture filename patterns (`*.ext`, `name.ext`)

**Test cases:**
- `在 /var/log 中查找 *.log` -> path=`/var/log`, pattern=`*.log`
- `检查8000号端口` -> port=`8000`
- `show nginx processes` -> process_name=`nginx`
- `find auth.log in /var/log` -> pattern=`auth.log`, path=`/var/log`

#### B2: Add process tool memory-sort support

**Problem:** Process tool only supports CPU sorting.
**Files:** `src/tools/process.py`, `src/chains/intent.py`
**Approach:**
1. Add `sort_by` parameter to process tool (`cpu` | `memory`, default `cpu`)
2. Use `ps aux --sort=-%mem` for memory sorting
3. Update intent parser to detect memory/CPU intent keywords

**Test:** `显示内存占用最高的进程` returns memory-sorted output

---

### Phase C: Multi-Step and Context (Days 4-6)

Goal: Handle compound requests and follow-up questions.

#### C1: Implement multi-step intent decomposition

**Problem:** Compound requests collapse to first intent.
**Files:** `src/chains/intent.py`, `src/chains/dialogue.py`, `src/graph/nodes.py`, `src/graph/state.py`
**Approach:**
1. Add `is_multi_step: bool` and `steps: List[dict]` to `AgentState`
2. In intent parser, detect conjunctions/sequences and decompose into ordered step list
3. LLM-based decomposition: prompt the LLM to split compound requests into ordered sub-intents
4. In the task planner, if `is_multi_step`, generate a plan with multiple tool calls
5. In the executor, run steps sequentially, accumulating results
6. In the response formatter, produce a unified summary of all step results

**Test:** `检查磁盘使用情况和系统资源` -> executes both disk_monitor and process_monitor

#### C2: Implement context continuity for follow-up questions

**Problem:** Follow-up questions lose previous context.
**Files:** `src/chains/intent.py`, `src/graph/nodes.py`, `src/graph/state.py`
**Approach:**
1. Add `previous_intent: Optional[str]` and `previous_parameters: Optional[dict]` to `AgentState`
2. When intent parser receives `unknown`, check if the input resembles a follow-up (pronouns, partial references)
3. If follow-up detected, inherit previous intent with slot replacement
4. LLM-based approach: include last N messages in the intent parsing prompt for context

**Test:** After `Find log files in /var/log`, `What about text files?` -> `file_search` with pattern `*.txt`, path `/var/log`

---

### Phase D: Safety and Competition Readiness (Days 6-7)

Goal: Meet competition safety expectations and polish the demo.

#### D1: Tighten MEDIUM-risk confirmation policy

**Problem:** User create/delete execute without confirmation.
**Files:** `src/graph/nodes.py`, `src/security/policies.py`, `config/policies.yaml`
**Approach:**
1. Change confirmation threshold from `HIGH` to `MEDIUM` for destructive/writable operations
2. Add distinction: MEDIUM-read (inform only) vs MEDIUM-write (confirm required)
3. User create/delete should require explicit confirmation
4. Update frontend to show confirmation dialog

**Test:** `创建用户 testuser` -> shows confirmation prompt before execution

#### D2: Improve Chinese robustness

**Problem:** Chinese phrasing variants fail; some text garbled.
**Files:** `src/chains/intent.py`, `src/utils/nlu.py`, `src/api/main.py`
**Approach:**
1. Add Chinese intent synonym mappings in `nlu.py`
2. Fix encoding issues in API response pipeline
3. Add Chinese test cases for all 5 tool categories
4. Handle compact Chinese number expressions robustly

**Test:** `检查8000号端口` and `检查 8000 号端口` both extract port=8000

#### D3: Voice logging and stability

**Problem:** Voice transcription works at HTTP level but quality is unknown.
**Files:** `src/services/baidu_speech.py`, `src/services/qwen_speech.py`, `src/api/main.py`
**Approach:**
1. Add debug logging for transcription results
2. Validate end-to-end with real audio sample
3. Handle voice button disabled state in UI when backend voice is off

---

### Phase E: Demo Polish and Validation (Days 7-8)

Goal: Produce a reproducible, impressive demo for the hackathon.

#### E1: Validate all competition requirements end-to-end

| # | Requirement | Status | Action Needed |
|---|-------------|--------|---------------|
| 1 | Disk usage inspection | Pass | Verify with real SSH target |
| 2 | File/directory search | Fail | Fix path extraction (B1) |
| 3 | Process and port status | Partial | Fix port extraction (B1), add memory sort (B2) |
| 4 | User creation and deletion | Pass | Add confirmation (D1) |
| 5 | Natural language explanation | Partial | Fix response formatting (A1), add help fallback (A3) |

#### E2: Prepare demo scenarios

1. Basic operations walkthrough (5 tools)
2. Safety demonstration (blocked operation, confirmation flow)
3. Multi-step task execution
4. Voice interaction (if stable)
5. Audit log review

#### E3: Fix remaining test failures

After all code changes, bring test pass rate to 95%+ by:
1. Updating patch targets in graph tests
2. Adding tests for new parameter extraction logic
3. Adding tests for multi-step decomposition
4. Adding tests for context follow-up
5. Updating response formatting tests

---

## 4. File Change Map

| File | Phase | Change Type |
|------|-------|-------------|
| `src/chains/intent.py` | B1, B2, C1, C2, D2 | Major refactor: LLM-first parsing, slot extractors, multi-step decomposition, context handling |
| `src/chains/response.py` | A1, A3 | Fix template alignment, add help/unknown fallback |
| `src/chains/dialogue.py` | C1 | Support multi-step routing |
| `src/graph/nodes.py` | A1, C1, D1 | Response formatting fix, multi-step execution, confirmation threshold |
| `src/graph/state.py` | C1, C2 | Add `is_multi_step`, `steps`, `previous_intent`, `previous_parameters` |
| `src/tools/environment.py` | A1 | Normalize output schema |
| `src/tools/base.py` | A1 | Add canonical `ToolResult` schema |
| `src/tools/process.py` | B2 | Add `sort_by` parameter |
| `src/utils/nlu.py` | B1, D2 | Slot extractors, Chinese synonym mappings |
| `src/security/policies.py` | D1 | MEDIUM-write confirmation rule |
| `config/policies.yaml` | D1 | Update confirmation threshold config |
| `src/api/main.py` | D2, D3 | Encoding fix, voice logging |
| `src/services/baidu_speech.py` | D3 | Debug logging |
| `src/services/qwen_speech.py` | D3 | Debug logging |
| `frontend/src/components/ChatInterface.tsx` | D1 | Confirmation dialog UI |
| `tests/test_graph/test_agent.py` | A2 | Fix patch targets |
| `tests/test_chains/test_intent.py` | B1 | Add parameter extraction tests |
| `tests/test_chains/test_response.py` | A1 | Update template tests |

---

## 5. Risk Assessment

| Risk | Impact | Mitigation |
|------|--------|------------|
| LLM parsing adds latency | User experience | Cache parsed intents; use heuristic as fast path for simple cases |
| Multi-step increases complexity | Bugs in orchestration | Start with 2-step max; validate each step independently |
| Chinese robustness is open-ended | Scope creep | Focus on the 10 most common phrasings from test cases |
| Voice may not be stable for demo | Demo impact | Treat voice as optional; ensure text-only demo is solid |
| Changes may break existing tests | Regression | Run full test suite after each phase |

---

## 6. Success Criteria

By the end of this plan:

- [ ] All 5 competition requirements work end-to-end via natural language
- [ ] File search preserves user-provided path and pattern
- [ ] Port inspection preserves port number from Chinese/English phrasing
- [ ] Multi-step requests decompose and execute correctly
- [ ] Follow-up questions inherit previous context
- [ ] Environment detection returns detailed structured response
- [ ] MEDIUM-risk user operations require confirmation
- [ ] Out-of-scope questions get friendly responses
- [ ] Test pass rate >= 95%
- [ ] Demo script runs all core scenarios without manual intervention
