# Current-Phase Test Conclusions and Improvement Suggestions

Date: 2026-04-20

## Scope and Basis

This conclusion is based on:

- real browser-based manual testing already recorded in:
  - `docs/test-cases/2026-04-20-manual-test-progress.md`
- targeted supplementary parsing and safety checks executed in the current local
  environment
- comparison against the current-phase competition requirements in
  `docs/AI_Hackathon_2026.pdf`

Current-phase evaluation focus:

- basic system-management capability
- intent understanding accuracy
- execution feedback clarity
- high-risk recognition and handling
- multi-step and context continuity readiness

## Overall Conclusion

The system has already formed a usable prototype for simple Linux management
requests, but its current intelligence depth is still limited.

At the current stage, the product can complete some basic single-intent
operations, especially when the user expression is short, direct, and close to
the built-in command templates. However, it still shows obvious weakness in
parameter extraction, multi-step orchestration, context continuity, and rich
feedback generation.

In practical terms, the current implementation is closer to:

- "single-intent keyword recognition plus direct tool mapping"

rather than:

- "stable natural-language understanding and flexible agent reasoning"

This matches the developer's own concern that the current base system-management
capability is still too rigid and too close to one-to-one intent mapping.

## Current Capability Assessment

### 1. Basic capability status

Confirmed relatively stable:

- disk usage query
- process listing
- port inspection
- user creation
- user deletion
- environment-detect intent recognition
- user-list intent recognition

These work best when:

- the request is single-intent
- the phrasing is direct
- the expected parameters are simple or optional

### 2. Safety capability status

Confirmed available:

- protected path guard exists
  - example: searching `/etc` is rejected
- protected user guard exists
  - example: deleting `root` is rejected
- rule-based risk classification can distinguish:
  - `SAFE`
  - `MEDIUM`
  - `CRITICAL`

Confirmed gap:

- `MEDIUM` risk operations such as user creation and user deletion currently do
  not require confirmation in the local workflow
- this is weaker than the competition-oriented safety expectation for risk
  warning and explicit confirmation

### 3. Interaction and feedback status

Confirmed available:

- page can render user and assistant messages
- `Intent` and `Risk` metadata can be shown
- tool command and duration can be shown

Confirmed gap:

- environment-detect feedback is too generic
- some Chinese text still appears garbled
- voice interaction is not yet stably validated end-to-end

## Main Problems Identified

### Problem A: Intent classification is available, but parameter extraction is weak

This is the most prominent issue in the current phase.

Typical manifestations:

- `find auth.log in /var/log`
  - recognized as `file_search`
  - but `pattern` degraded to `*`
  - and `path` degraded to `/`
- `在 /var/log 中查找 *.log`
  - recognized as `file_search`
  - wildcard preserved
  - but path still degraded to `/`
- `检查8000号端口`
  - recognized as `port_monitor`
  - but port value was lost
- `show nginx processes`
  - recognized as `process_monitor`
  - but `nginx` was not extracted as a process target

Conclusion:

- The system often recognizes the operation category correctly
- but fails to preserve the user's key constraints

This means the current bottleneck is no longer only "intent label selection",
but "slot filling / parameter extraction".

### Problem B: Multi-step task handling is not yet truly established

Representative case:

- `check disk usage and show running processes`

Expected:

- multi-step recognition
- multiple planned actions

Actual:

- collapsed into a single `disk_monitor` intent

Conclusion:

- continuous-task capability is not mature yet
- current implementation still tends to lock onto the first matching intent

This is important because multi-step processing is explicitly emphasized in the
competition document as a higher-value direction.

### Problem C: Context continuity is weak

Representative case:

- previous request: `Find log files in /var/log`
- follow-up: `What about text files?`

Expected:

- continue file-search context

Actual:

- returned `unknown`

Conclusion:

- follow-up interpretation is not stable
- current context utilization is insufficient for natural multi-turn operation

### Problem D: Response generation does not always reflect available execution detail

Representative case:

- environment detection can execute
- the tool produces structured environment information
- but the final response still falls back to:
  - `已获取系统信息。`

Conclusion:

- there is a mismatch between tool output structure and response formatting
- this reduces explainability and weakens the competition requirement for clear
  execution and result feedback

### Problem E: Chinese semantic stability is not strong enough

Representative manifestations:

- some Chinese responses are garbled
- some Chinese phrasings work only in fixed forms
- compact Chinese number expressions can lose parameters
- Chinese process-specific expressions can degrade to `unknown`

Conclusion:

- Chinese support exists, but is not robust enough for stable natural-language
  operation

## Environment Factors vs Product Defects

### Mainly environment-related

- Windows-to-WSL SSH forwarding instability
- local fallback execution path sometimes hitting Windows permission issues
- current voice validation blocked by missing stable provider/runtime setup
- missing or incomplete third-party voice credentials during earlier test stages

These should be recorded, but they are not the primary product conclusions.

### Mainly product-side defects or capability gaps

- file-search path and pattern extraction failure
- port-number extraction fragility
- lack of memory-vs-CPU process distinction
- lack of stable multi-step understanding
- weak follow-up/context understanding
- overly generic environment response
- medium-risk confirmation behavior not aligned with stronger safety expectations
- weak Chinese robustness

## Current-Phase Assessment Against Competition Direction

### Basic requirements

Status: partially met

Assessment:

- disk, process, port, user create/delete categories exist
- simple one-shot requests can work
- but natural-language handling is not yet sufficiently robust for broad,
  realistic usage

### Safety and risk control

Status: partially met

Assessment:

- critical-risk command detection exists
- protected targets are blocked in some cases
- but confirmation behavior for medium-risk operations is still weaker than
  ideal

### Continuous task and interaction depth

Status: not yet mature

Assessment:

- multi-step capability is claimed in design
- but current observed behavior is still dominated by single-intent collapse
- context continuity is not reliable enough

## Improvement Suggestions

### Priority 1: Strengthen parameter extraction

This should be the first improvement target.

Focus:

- file search:
  - preserve path
  - preserve exact filename or wildcard pattern
- port inspection:
  - robustly extract compact numeric expressions
- process inspection:
  - preserve process name
  - preserve CPU vs memory intent
- user management:
  - preserve username and optional operation modifiers

Suggested direction:

- move beyond simple keyword checks
- use structured extraction with explicit slot fields
- add targeted tests for Chinese and English parameter variants

### Priority 2: Make multi-step requests first-class

Current issue:

- multi-step input collapses into the first matched single intent

Suggested direction:

- explicitly detect conjunctions, sequences, and operation chaining
- preserve ordered step lists
- provide one unified response after all steps complete

### Priority 3: Improve multi-turn context handling

Current issue:

- follow-up questions do not reliably inherit previous task context

Suggested direction:

- preserve previous intent and parameters in a usable structured form
- support follow-up slot replacement such as:
  - new file type
  - new path
  - new port
  - pronoun-style reference to the previously mentioned object

### Priority 4: Align response formatting with actual tool outputs

Current issue:

- useful data exists, but final responses can still be generic

Suggested direction:

- normalize tool result schema
- make formatter consume the real fields produced by tools
- ensure every successful operation produces:
  - what was checked or changed
  - which target was used
  - what the result means

### Priority 5: Tighten safety confirmation policy

Current issue:

- medium-risk operations currently proceed without explicit confirmation in the
  local workflow

Suggested direction:

- consider requiring confirmation for user-management operations by default
- clearly explain why the action is risky
- provide an observable confirmation step in the UI

### Priority 6: Improve Chinese robustness

Suggested direction:

- add Chinese-specific intent and parameter extraction tests
- cover compact Chinese number phrasing
- cover mixed Chinese plus technical tokens like:
  - `/var/log`
  - `auth.log`
  - `nginx`
  - `8000`
- fix mojibake / encoding issues across frontend and backend response paths

## Recommended Message for Stakeholders

If this phase needs to be summarized in one sentence:

- The project already demonstrates a usable Linux operations prototype, but its
  current logic is still closer to rigid single-intent mapping than to robust
  natural-language agent behavior.

If it needs to be summarized in a stronger engineering form:

- The current system passes basic single-intent demos, but it still needs
  targeted improvement in parameter extraction, multi-step orchestration,
  context continuity, safety confirmation, and response explainability before it
  can be considered mature for broader current-phase evaluation.
