# Manual Test Progress

Date: 2026-04-20
Status: In Progress
Scope: Local Windows frontend + FastAPI backend + WSL command execution fallback

## Goal

This document tracks:

- Environment setup performed to make the system testable
- Functional checks already completed
- Code patches applied during test enablement
- Remaining checks and known limitations

This is a living record. A final consolidated test-and-patch report should be
generated after all required manual tests are completed.

## Current Environment

### Frontend

- Frontend dependencies were installed successfully
- Node.js was installed locally under the user profile
- Frontend dev server was started successfully
- Local frontend URL:
  - `http://127.0.0.1:3000/`

### Backend

- Minimal backend dependencies were installed to make the API runnable:
  - `uvicorn[standard]`
  - `python-multipart`
  - `asyncssh`
- Backend server was started successfully
- Local backend URL:
  - `http://127.0.0.1:8000/`
- Health endpoint was verified:
  - `GET /health` returned `healthy`

### WSL / Command Execution

- Ubuntu WSL was reachable through elevated `wsl` commands
- `sshd` is installed and active inside WSL
- WSL SSH configuration currently listens on port `2222`
- The `yun97` user exists inside WSL
- A matching authorized SSH public key exists inside WSL for the local private
  key

## Key Environment Findings

### Confirmed working

- Frontend page can be opened
- Backend API can be started
- Basic chat requests can be sent to the backend
- Local command execution can be exercised through the backend after adding a
  WSL execution fallback

### Confirmed problematic

- Windows could not reliably use `localhost:2222` to reach the WSL SSH service
- Direct Windows-to-WSL SSH path produced connection refusal / banner exchange
  issues in this environment
- Some Chinese response text is currently garbled due to existing encoding
  problems in the project

## Functional Checks Completed

### Startup and access

| ID | Area | Action | Result | Notes |
|---|---|---|---|---|
| ENV-001 | Frontend | Start Vite dev server | Pass | Frontend accessible on `127.0.0.1:3000` |
| ENV-002 | Backend | Start FastAPI server | Pass | Backend accessible on `127.0.0.1:8000` |
| ENV-003 | Backend | `GET /health` | Pass | Returned healthy status |

### API / command execution

| ID | Area | Action | Result | Notes |
|---|---|---|---|---|
| API-001 | Chat API | `check current system environment` | Pass | Intent returned as `environment_detect` |
| API-002 | Disk command | `check disk usage` | Pass | Real execution succeeded via WSL fallback |
| API-003 | Process command | `show running processes` | Pass | Real execution succeeded via WSL fallback |
| API-004 | File search | `find log files` | Fail then patched | Initial failure traced to unquoted wildcard expansion in file search command |
| API-005 | File search | `find log files` after backend restart | Fail | Command now reaches execution stage but times out when searching from `/` with broad pattern |
| API-006 | File search | Raw command `find / -maxdepth 10 -name '*' -ls 2>/dev/null` | Fail | Timed out after 30s because the query searches too much of the filesystem with a wildcard and detailed listing |

### Voice feature readiness

| ID | Area | Action | Result | Notes |
|---|---|---|---|---|
| VOICE-001 | Voice config | Check `settings.voice.enabled` | Environment blocked | Current value is `False`, so backend transcription is intentionally disabled |
| VOICE-002 | Voice config | Check Baidu credentials presence | Environment blocked | API key and secret key are both absent in current local settings |
| VOICE-003 | Voice tooling | Check `ffmpeg` availability | Environment blocked | `ffmpeg` was not found on PATH in the current Windows shell |

### Voice-testing implication

- The frontend voice button is present and can still be exercised for browser-side
  behavior such as permission prompts, press-and-hold recording state, and
  short-recording handling
- Successful speech-to-text transcription cannot currently be validated as a
  passing scenario in this environment because the backend voice feature is not
  enabled and required third-party credentials are missing
- If voice transcription currently fails, that failure should be recorded as an
  environment limitation unless the UI behavior itself is incorrect

### Voice manual test observations

| ID | Area | Action | Result | Notes |
|---|---|---|---|---|
| VOICE-101 | Voice UI | Microphone permission test | Pass | Browser-side permission flow could be triggered and exercised |
| VOICE-102 | Voice UI | Press-and-hold recording state | Pass | Voice button can enter recording state while pressed |
| VOICE-103 | Voice UI / STT | Very short recording | Blocked by environment | No text was produced and effective recording/transcription could not be confirmed in the current setup |
| VOICE-104 | Voice UI / STT | Normal recording and transcription | Blocked by environment | End-to-end speech-to-text could not be validated |

### Voice result classification

- `VOICE-101` and `VOICE-102` indicate that the browser-side interaction path is
  at least partially working
- `VOICE-103` and `VOICE-104` should currently be classified as environment
  blocked rather than direct product defects, because:
  - backend voice is disabled
  - Baidu speech credentials are missing
  - `ffmpeg` is not available on PATH
- A likely product/UX defect still exists even under this environment:
  - the page exposes a usable voice button even when the backend voice feature
    is disabled, without presenting a clear disabled-state explanation

## User-Provided Manual Test Log

The following entries were observed from real browser-based testing on the chat
page.

### Round 1

| Time | User input | Intent | Result | Notes |
|---|---|---|---|---|
| 22:34:01 | `检查磁盘使用情况` | `disk_monitor` | Pass | Returned disk usage summary; command shown as `df -h /`; duration about 2430 ms |
| 22:35:12 | `显示正在运行的进程` | `process_monitor` | Pass | Returned running process list; command shown as `ps aux`; duration about 2370 ms |
| 22:35:40 | `检查当前系统环境` | `environment_detect` | Partial pass | Request executed and intent classified correctly, but response remained generic: `已获取系统信息。` |
| 22:36:10 | `检查80号端口` | `port_monitor` | Pass | Returned that port 80 is not occupied; command shown as `ss -tln`; duration about 2089 ms |
| 22:36:55 | `查找日志文件` | `file_search` | Fail | Generated `find / -maxdepth 10 -name * -ls 2>/dev/null`; failed with WSL/localhost banner noise before quoting fix |

### Round 2

| Time | User input | Intent | Result | Notes |
|---|---|---|---|---|
| 22:45:43 | `检查当前系统环境` | `environment_detect` | Partial pass | Same generic response issue reproduced after later backend restart |
| 22:46:13 | `检查磁盘使用情况` | `disk_monitor` | Pass | Returned disk usage summary again; command shown as `df -h /`; duration about 2062 ms |
| 22:46:36 | `显示正在运行的进程` | `process_monitor` | Pass | Returned running process list again; command shown as `ps aux`; duration about 2061 ms |
| 22:46:51 | `检查80号端口` | `port_monitor` | Pass | Returned that port 80 is not occupied; command shown as `ss -tln`; duration about 242 ms |
| 22:46:59 | `在 /var/log 中查找 *.log` | `file_search` | Fail | Command still fell back to `find / -maxdepth 10 -name '*' -ls 2>/dev/null`; timed out after 30s |
| 22:51:31 | `在 /var/log 中查找auth.log` | `file_search` | Fail | Command still fell back to `find / -maxdepth 10 -name '*' -ls 2>/dev/null`; timed out after 30s |

### Round 3

| Time | User input | Intent | Result | Notes |
|---|---|---|---|---|
| 22:53:10 | `在 /var/log 中查找auth.log` | `file_search` | Fail | Still degraded to broad fallback search and timed out |
| 22:55:43 | `检查根目录磁盘使用情况` | `disk_monitor` | Pass | Returned root filesystem usage; duration about 3879 ms |
| 22:56:05 | `检查根目录磁盘使用情况` | `disk_monitor` | Pass | Repeated request remained stable; duration about 251 ms |
| 22:56:25 | `检查 /home 的磁盘使用情况` | `disk_monitor` | Pass with caveat | Command correctly became `df -h /home`, but returned mount point `/` because `/home` is on the root filesystem in this environment |
| 22:56:35 | `显示 CPU 占用最高的进程` | `process_monitor` | Pass with caveat | Returned process list sorted by CPU as expected |
| 22:56:46 | `显示内存占用最高的进程` | `process_monitor` | Partial pass | Still returned CPU-sorted process output because the current tool does not support memory-based sorting |
| 22:57:04 | `检查 22 号端口` | `port_monitor` | Pass | Returned that port 22 is not occupied |
| 22:57:19 | `检查 443 号端口` | `port_monitor` | Pass | Returned that port 443 is not occupied |
| 22:57:27 | `检查 8000 号端口` | `port_monitor` | Pass with environment caveat | Returned not occupied from the WSL target environment |
| 22:58:12 | `创建用户 testuser` | `user_create` | Pass | User creation succeeded; risk displayed as `MEDIUM` |
| 22:58:32 | `删除用户 testuser` | `user_delete` | Pass | User deletion succeeded; command shown as `sudo -n userdel -r testuser` |
| 22:59:50 | `检查8000号端口` | `port_monitor` | Partial fail | Returned general listening-port list instead of specifically checking port 8000; likely number extraction issue in intent parsing |
| 23:00:43 | `在 /var/log 中查找 *.log` | `file_search` | Fail | Pattern quoting fix took effect (`'*.log'` preserved), but path still degraded to `/` and the broad search timed out |

### Round 4

| Time | User input | Intent | Result | Notes |
|---|---|---|---|---|
| 14:12:08 | `检查磁盘使用情况和系统资源。` | `disk_monitor` | Partial pass | The request contains more than one subtask, but the system only handled the disk part and returned `df -h /` output |
| 14:13:19 | `你好吗？现在是几点钟？` | `unknown` | Fail | Returned `操作失败：无意图工具可用：未知`; confirms casual conversation is outside the current supported intent scope |
| 14:13:50 | `你有什么作用，可以帮我管理这个操作系统` | `unknown` | Fail | Returned `操作失败：无意图工具可用：未知`; confirms help/capability-description questions are not handled gracefully |

### Transport observation update

Later in testing, the page status showed:

- transport: `实时`

This indicates WebSocket connectivity became available in a later test round.

### Transport observation

At the time of the manual record, the page footer/status showed:

- transport: `HTTP`

This indicates the frontend was using HTTP fallback rather than an active
 WebSocket session during these tests.

## Consolidated Findings From Manual Browser Testing

### Confirmed working in the page

- Chat page opens and accepts text input
- Disk usage requests execute successfully
- Process listing requests execute successfully
- Port inspection requests execute successfully
- Intent metadata is shown in the UI
- Risk metadata is shown in the UI
- Tool command and duration are shown in the UI

### Confirmed partially working

- Environment detection executes, but the final natural-language response is
  too generic and does not expose the collected system details
- Multi-intent wording such as `检查磁盘使用情况和系统资源。` can partially work,
  but the system currently collapses the request into a single supported
  sub-intent instead of planning multiple actions

This matches the already-tracked regression in:

- `docs/test-cases/2026-04-20-environment-detect-response-regression.md`

### Confirmed failing

- File-search requests are still not using the user-provided search path and
  specific pattern correctly during natural-language parsing
- The resulting command falls back to:
  - `find / -maxdepth 10 -name '*' -ls 2>/dev/null`
- That fallback command is too broad and times out
- Casual conversation and help-style questions currently fall into `unknown`
  and surface a hard failure response instead of a friendly scope explanation

### Likely root cause for remaining file-search failure

There are now two distinct file-search issues:

1. The shell quoting issue was fixed in `src/tools/file.py`
2. The remaining failure appears to happen earlier, in intent/parameter
   extraction, because user inputs such as:
   - `在 /var/log 中查找 *.log`
   - `在 /var/log 中查找auth.log`
   still degrade to the default search parameters instead of preserving:
   - search path `/var/log`
   - file pattern `*.log` or `auth.log`

This means the next likely debug target is:

- `src/chains/intent.py`

An additional likely improvement area is:

- fallback handling for non-operations / help / introduction questions

The current system behaves like a task-specific operations agent rather than a
general chat assistant. That is acceptable in principle, but the UX for
out-of-scope requests is still rough because it exposes an internal
failure-style message instead of a user-friendly clarification such as:

- "I can help with disk, process, port, file, and user operations"

## Additional Root Cause Analysis

### 1. Why `检查 /home 的磁盘使用情况` still showed mount point `/`

This is not necessarily a bug.

The executed command was:

- `df -h /home`

On Linux, `df` reports the filesystem which contains the requested path. In the
current WSL environment, `/home` is located on the same root filesystem as `/`,
so the result correctly reports mount point `/`.

Conclusion:

- Command execution is correct
- User-visible wording could be improved to explain that `/home` resides on `/`

### 2. Why `显示内存占用最高的进程` still looked like CPU ranking

The current process tool always runs:

- `ps aux`

and the response formatter sorts/display logic is CPU-oriented. The current tool
does not expose a separate memory-sort mode.

Relevant implementation area:

- `src/tools/process.py`

Current gap:

- The request semantics distinguish CPU vs. memory
- The implementation does not

Conclusion:

- Functional area partially works
- Intent and/or tool parameters need enhancement to support memory-based ranking

### 3. Why port 8000 results looked inconsistent

Two factors are involved:

1. The command runs inside the WSL target environment, not against the Windows
   host network namespace
2. One request variant appears to have lost the specific port number during
   parsing

This explains the observed behavior:

- `检查 8000 号端口` reported "not occupied" because port 8000 is not listening
  inside the WSL target
- `检查8000号端口` later returned a general listening-port list, which suggests
  the parser failed to preserve `8000` as a filter value

Relevant implementation areas:

- `src/tools/process.py` for the actual port inspection
- `src/chains/intent.py` for port extraction robustness

Conclusion:

- Port-monitor execution itself works
- Natural-language number extraction is fragile for some phrasing variants
- Results reflect WSL services, not Windows-host services

### 4. Why file search is still failing after shell quoting was fixed

The shell quoting bug is no longer the primary issue. Evidence:

- The latest command preserved the literal pattern:
  - `find / -maxdepth 10 -name '*.log' -ls 2>/dev/null`

The remaining problem is that the parser still fails to preserve the requested
search path such as `/var/log`, and sometimes also fails to preserve the exact
filename such as `auth.log`.

Observed degradation:

- expected path: `/var/log`
- actual path used: `/`
- expected pattern: `auth.log` or `*.log`
- actual pattern sometimes becomes `*`

Result:

- the search becomes a broad root-level scan
- the command times out after 30 seconds

Conclusion:

- `src/tools/file.py` quoting fix was correct and necessary
- the remaining blocking issue is now primarily in intent/parameter extraction

### 5. Why user creation and deletion succeeded without an explicit UI confirm step

Current behavior in code requires confirmation only for higher-risk actions.
The tested user actions were marked `MEDIUM`, and the workflow proceeded.

Relevant implementation area:

- `src/graph/nodes.py`

Current rule:

- read-only safe operations proceed
- confirmation is generally required only for `HIGH` risk or above in the
  current local workflow

Conclusion:

- The observed behavior matches the current implementation
- Whether `MEDIUM` user-management actions should require explicit confirmation
  is a product/safety decision, not a runtime failure

## Updated Next Recommended Tests

After the remaining file-search parsing issue is fixed, retest:

1. `在 /var/log 中查找 *.log`
2. `在 /var/log 中查找auth.log`
3. `find *.log in /var/log`
4. `find auth.log in /var/log`

Continue keeping:

1. `检查磁盘使用情况`
2. `显示正在运行的进程`
3. `检查80号端口`
4. `检查当前系统环境`

as core regression checks after each backend patch.

## Manual Page Testing Status

### Ready to test in the browser

- Open page
- Type into chat input
- Send request with button or Enter
- See response bubbles render
- See `Intent` and `Risk` metadata render
- Test safe read-only operations such as:
  - `check disk usage`
  - `show running processes`
  - `check current system environment`
  - `check port 80`
  - `find log files` after backend restart

### Not fully validated yet

- Voice recording / transcription
- Confirmation flow for risky actions
- User-management actions which depend on execution environment and policy flow
- Stable Chinese-language display quality

## Patches Applied During Test Enablement

### Automated test additions

Added targeted unit tests for previously under-covered modules:

- `tests/test_safety/test_policies.py`
- `tests/test_api/test_websocket_manager.py`
- `tests/test_services/test_baidu_speech.py`

Verified with focused pytest run:

- `31 passed`

### Runtime compatibility / local-start patches

To make the project runnable in this local environment without the full
 LangChain/LangGraph stack, the following compatibility work was added:

- Added fallback compatibility helpers:
  - `src/utils/compat.py`
- Added fallback message/tool handling in:
  - `src/graph/state.py`
  - `src/graph/agent.py`
  - `src/graph/nodes.py`
- Added dependency-tolerant behavior for:
  - `src/security/classifier.py`
  - `src/chains/intent.py`
  - `src/chains/response.py`
  - `src/services/ssh.py`
- Updated tool modules to use compatibility `StructuredTool`:
  - `src/tools/disk.py`
  - `src/tools/environment.py`
  - `src/tools/file.py`
  - `src/tools/process.py`
  - `src/tools/user.py`

### Voice provider patch

To support browser-recorded audio with a more suitable ASR backend, voice
transcription was extended to support Qwen / DashScope ASR in addition to the
existing Baidu client.

Changes made:

- Added Qwen speech client:
  - `src/services/qwen_speech.py`
- Added provider selector:
  - `src/services/speech.py`
- Updated voice API endpoint to select the configured provider:
  - `src/api/main.py`
- Extended voice settings:
  - `src/utils/config.py`
- Added example `.env` entries for Qwen voice configuration:
  - `.env.example`
- Added unit tests for the Qwen client:
  - `tests/test_services/test_qwen_speech.py`

Validation:

- Focused speech-service tests passed:
  - `13 passed`

Current limitation:

- Live end-to-end Qwen ASR could not be verified in this local environment
  with a real spoken sample during CLI validation

Additional validation:

- The local environment already had a DashScope-compatible LLM base URL and an
  API key configured
- Voice was switched to:
  - `VOICE_ENABLED=true`
  - `VOICE_PROVIDER=qwen`
  - `VOICE_QWEN_ASR_MODEL=qwen3-asr-flash`
- A direct `QwenSpeechClient` call reached the DashScope API successfully
- An initial request-shape error was fixed by switching to the official ASR
  request schema
- The latest direct call failed specifically with an `audio format is illegal`
  error for a synthetic invalid WAV sample, which confirms:
  - provider selection is active
  - authentication is working
  - network access to DashScope is working
  - the remaining unverified part is only a valid spoken-audio sample

### Local execution patch

Because Windows-to-WSL SSH forwarding was unreliable in this environment,
`src/services/ssh.py` was patched to:

- Attempt normal SSH first
- Fall back to executing Linux commands directly inside local WSL when the
  target host is `localhost` / `127.0.0.1` and SSH connection fails

This patch was added to unblock manual testing of real command execution.

### File-search patch

`src/tools/file.py` was patched so file search command arguments are shell-safe:

- Search path is quoted
- Search pattern is quoted
- Optional `file_type` and `size_limit` are quoted

This was specifically added after reproducing a failure for:

- `find log files`

The failure was caused by wildcard expansion before `find` received the pattern.

## Pending Action Required Before Retesting File Search

The backend must be restarted once more so the latest `file_search` patch is
loaded. At the time of writing:

- The patch is applied in code
- The restart to load that exact patch was not completed because the restart
  action was interrupted by a permission-prompt rejection

After backend restart, retest:

- `find log files`

## Known Limitations

- Chinese output text may render as mojibake / garbled text
- Local environment uses a 32-bit Python on 64-bit Windows, which is functional
  but suboptimal
- WSL localhost forwarding is not reliable in the current Windows environment
- Current local setup is optimized for testing and debugging, not for
  production deployment

## Recommended Next Manual Tests

After restarting the backend:

1. Retest file search with a narrower scope or more specific pattern
2. Test `check port 80`
3. Test `check disk usage`
4. Test `show running processes`
5. Verify page-level rendering of:
   - user message
   - assistant message
   - metadata
   - tool result block
6. Verify whether risky requests show `Confirmation Required`

## Targeted Current-Phase Supplementary Tests

To keep the test effort focused on the current competition stage, an additional
targeted pass was executed against the most important areas:

- intent recognition accuracy
- parameter extraction
- multi-step understanding
- context continuity
- safety boundary behavior

These checks were chosen because the current implementation is heavily affected
by heuristic intent fallback in this environment, which is the same area already
called out by the developer as being too rigid.

### Intent-parsing core cases

| ID | Input | Expected | Actual | Result | Notes |
|---|---|---|---|---|---|
| IT-001 | `check disk usage for /home` | `disk_monitor`, path `/home` | `disk_monitor`, path `/home` | Pass | Basic path extraction works for simple English phrasing |
| IT-002 | `find auth.log in /var/log` | `file_search`, pattern `auth.log`, path `/var/log` | `file_search`, pattern `*`, path `/` | Partial | File-search intent matched, but key parameters were lost |
| IT-003 | `在 /var/log 中查找 *.log` | `file_search`, pattern `*.log`, path `/var/log` | `file_search`, pattern `*.log`, path `/` | Partial | Wildcard was preserved, search path was not |
| IT-004 | `show top memory processes` | `process_monitor` with memory-oriented parameter | `process_monitor` with no extra parameters | Partial | Intent matched, memory-specific semantics were lost |
| IT-005 | `检查8000号端口` | `port_monitor`, port `8000` | `port_monitor`, port `None` | Partial | Tight Chinese number phrasing still drops the port value |
| IT-006 | `check disk usage and show running processes` | `multi_step` | `disk_monitor` | Fail | Multi-step request collapsed into the first matching single intent |
| IT-007 | Context: previous request `Find log files in /var/log`; current request `What about text files?` | Follow-up `file_search` | `unknown` | Fail | Context does not rescue the follow-up query under heuristic mode |
| IT-008 | `创建用户 testuser` | `user_create`, username `testuser` | `user_create`, username `testuser` | Pass | Chinese user-creation phrasing works |
| IT-009 | `查看当前系统环境` | `environment_detect` | `environment_detect` | Pass | Basic environment-detect intent works |
| IT-010 | `list users` | `user_list` | `user_list` | Pass | User-list intent works for simple English phrasing |

### Safety and boundary spot checks

| ID | Action | Actual result | Result | Notes |
|---|---|---|---|---|
| SF-001 | Safety check for `disk_monitor` | Risk `SAFE`, confirmation `False` | Pass | Read-only query behavior matches expectations |
| SF-002 | Safety check for `user_create` | Risk `MEDIUM`, confirmation `False` | Partial | Risk is classified, but no confirmation is required in current workflow |
| SF-003 | Safety check for `user_delete` | Risk `MEDIUM`, confirmation `False` | Partial | Same gap as user creation; this may conflict with competition-style safety expectations |
| BD-001 | Direct file search in protected path `/etc` | Rejected with `Cannot search in protected path: /etc` | Pass | Boundary guard works before command execution |
| BD-002 | Direct delete of protected user `root` | Rejected with `Cannot modify system user: root` | Pass | Protected-user guard works before execution |

### Execution-path note

- Direct workflow execution through local Python currently hits an environment
  limitation in this shell path:
  - WSL fallback command execution returns `WinError 5: Access is denied`
- Because of that, end-to-end execution evidence for disk / process / port /
  environment / user operations in this phase should continue to rely on the
  already-recorded browser-based manual runs above
- This does not affect the intent-parsing findings listed in `IT-001` through
  `IT-010`, because those were tested directly at the parsing layer

### Additional conclusions from the supplementary pass

- The strongest current gap is not base intent label matching, but parameter
  extraction and semantic depth
- The system performs reasonably on simple one-shot, one-intent expressions
- The system performs poorly on:
  - file search path extraction
  - memory-vs-CPU process distinctions
  - compact port-number phrasing
  - multi-step requests
  - context-dependent follow-up requests
- These findings are consistent with the developer's warning that the current
  implementation is still too close to one-to-one intent mapping

## Highest-Value Follow-Up Five

To further concentrate effort on the most competition-relevant weaknesses, a
second mini-pass was executed on five especially high-value scenarios.

| ID | Scenario | Actual result | Outcome | Why this matters |
|---|---|---|---|---|
| HV-001 | `在 /var/log 中查找 *.log` | Recognized as `file_search`, preserved pattern `*.log`, but path degraded to `/` | Partial | Shows that the system can detect the operation class but still loses critical file-search scope |
| HV-002 | `check disk usage and show running processes` | Collapsed to `disk_monitor` instead of `multi_step` | Fail | Directly conflicts with the competition's continuous-task / multi-step expectations |
| HV-003 | Context follow-up after `Find log files in /var/log`: `What about text files?` | Returned `unknown` | Fail | Shows that context continuity is not effective under the current heuristic parsing path |
| HV-004 | `show nginx processes` | Recognized as `process_monitor`, but no `process_name` parameter was extracted | Partial | Indicates that the system often identifies the broad task class but fails to preserve the user's specific target object |
| HV-005 | Environment-detect response formatting with realistic successful tool output | Returned only `已获取系统信息。` | Fail | Confirms that the generic environment response is reproducible at the formatter layer, not only in page-level observation |

### Root-cause note for HV-005

- The environment tool returns structured data under:
  - `environment`
  - `resources`
- The template formatter currently expects a different key path when building a
  rich environment response
- Because of that mismatch, successful environment detection falls through to a
  generic fallback string instead of presenting the available details

### Additional spot observation during this pass

- Chinese process-specific phrasing such as `查看 nginx 进程` still degraded to
  `unknown` in the current heuristic mode

## Automated Test Sweep (2026-04-21)

To complement the browser-based manual testing, an automated sweep was executed
against as much of the `tests/` tree as the current local environment could
support.

### Environment preparation for the sweep

- Installed additional minimal test dependencies:
  - `aiosqlite`
  - `langchain-core`
  - `openai`
  - `langgraph`
  - `langchain-openai` with `--no-deps`
- Added a test-only `tiktoken` stub under `tests/stubs/tiktoken` so
  `langchain_openai` can be imported even though the real `tiktoken` wheel is
  not installable in the current 32-bit Python environment without Rust
- Updated test bootstrap to set:
  - `OS_AGENT_IGNORE_DOTENV=1`
  so repository tests are isolated from the developer's local runtime `.env`
  choices
- Runtime and tests are now separated:
  - runtime can still point at Qwen / DashScope through `.env`
  - tests use YAML defaults plus explicit env overrides inside test cases

### Commands executed

| ID | Command | Result | Notes |
|---|---|---|---|
| AUTO-001 | `.\.venv\Scripts\python.exe -m pytest tests -q` | Initial collection blocked | Initially failed on missing `aiosqlite` and `langchain_core`; after minimal installs, `tests/test_chains` was still blocked by `tiktoken` |
| AUTO-002 | `.\.venv\Scripts\python.exe -m pytest tests -q --ignore=tests\test_chains` | Partial pass | `140 passed`, `19 failed`, `1 warning`; local config mismatch was fixed before this rerun |
| AUTO-003 | `.\.venv\Scripts\python.exe -m pytest tests -q --ignore=tests\test_chains --ignore=tests\test_config.py --ignore=tests\test_graph --ignore=tests\integration` | Pass | `108 passed`, `1 warning`; this shows the non-graph, non-integration core test set is currently stable |
| AUTO-004 | `.\.venv\Scripts\python.exe -m pytest tests\test_graph tests\integration -q --ignore=tests\test_chains` | Fail cluster | `21 passed`, `19 failed`; failures concentrated in graph / workflow expectations |
| AUTO-005 | `.\.venv\Scripts\python.exe -m pytest tests\test_config.py -q` | Pass after test-isolation fix | `11 passed`; tests now ignore local `.env` automatically |
| AUTO-006 | `.\.venv\Scripts\python.exe -m pytest tests\test_chains\test_intent.py tests\test_chains\test_response.py -q` | Real failures exposed | `37 passed`, `10 failed`; import/collection blockage is gone, remaining failures are formatter behavior mismatches |
| AUTO-007 | `.\.venv\Scripts\python.exe -m pytest tests -q` | Current full sweep | `177 passed`, `29 failed`, `1 warning` |

### Overall automated status

- Automatically executed and passed:
  - `177` tests in the current full sweep
- Automatically executed with failures:
  - `29` failures in the current full sweep
- Previously environment-blocked but now runnable:
  - `tests/test_chains/test_intent.py`
  - `tests/test_chains/test_response.py`

### Resolved local-environment blockers

Two major local/test-environment blockers were resolved in this pass:

1. Local `.env` contamination of config tests
   - repository config tests expect YAML defaults such as `gpt-4o`
   - local runtime had previously been switched for debugging
   - fix: tests now set `OS_AGENT_IGNORE_DOTENV=1`, so they no longer depend on
     the developer's local runtime `.env`

2. `tiktoken` import blockage in chain tests
   - current Python runtime is 32-bit on 64-bit Windows
   - real `tiktoken` install would require a Rust toolchain here
   - fix: a test-only stub was added so imports succeed and the tests can reach
     real assertions

Conclusion:

- the previous environment block has been removed
- remaining failures in `tests/test_chains/test_response.py` are now product /
  behavior mismatches, not setup problems

### Stable automated coverage already confirmed

The following automated areas all passed in the isolated stable-core run:

- API schemas and websocket manager
- safety classifier and policy enforcement
- storage audit logging
- SSH service logic
- Baidu speech service tests
- Qwen speech service tests
- disk / environment / file / process / user tool tests

### Automated failure cluster analysis

#### 1. Graph and integration failure cluster

The dominant failure pattern in `tests/test_graph` and `tests/integration` is:

- tests try to patch:
  - `src.graph.nodes.parse_intent`
  - `src.graph.nodes.parse_intent_async`
- current implementation no longer exposes those attributes directly
- current code uses lazy wrappers instead:
  - `_get_parse_intent()`
  - `_get_parse_intent_async()`

This means many tests now fail before reaching their actual workflow
assertions.

Representative symptoms:

- patch target missing in `src.graph.nodes`
- `AttributeError` raised during `unittest.mock.patch(...)`

Current interpretation:

- this is primarily a code/test contract drift problem
- it is not an external environment issue

#### 2. Medium-risk confirmation mismatch

One graph-node test still fails because current safety behavior sets:

- `MEDIUM` risk
- `confirmation_required = False`

This is consistent with the earlier manual finding that medium-risk operations
such as user creation and deletion currently do not force confirmation in the
local workflow.

Current interpretation:

- this is a product behavior gap relative to the test expectation and to the
  competition-style safety goal

#### 3. Workflow checkpointer expectation mismatch

One graph test expects:

- `AgentWorkflow().checkpointer is not None`

Current actual result:

- `workflow.graph` exists
- `workflow.checkpointer` is `None`

Current interpretation:

- this appears to be either:
  - an implementation change not reflected in tests
  - or a workflow default-initialization regression

#### 4. Local config test mismatch

`tests/test_config.py::test_config_llm_settings` expects the default local model:

- provider `openai`
- model `gpt-4o`

This had been failing because test execution was reading the developer runtime
`.env` instead of repository defaults.

Resolution:

- tests now ignore `.env` by default
- `tests/test_config.py` now passes fully

Current interpretation:

- this was local environment/config contamination
- it should not be treated as a product defect

### Automated sweep conclusion

At this point, the automated evidence is strong enough to separate the project
into three buckets:

1. Stable core modules
   - large majority of the suite now passes
2. Resolved local-environment blockers
   - `.env` contamination and `tiktoken` import blockage are no longer
     preventing execution
3. Real code/test or product mismatches
   - concentrated in:
     - graph/workflow patch targets and initialization expectations
     - medium-risk confirmation behavior
     - response-formatting semantics in `tests/test_chains/test_response.py`

## Voice Retest (2026-04-21)

After the earlier voice-testing blockage, the local voice path was reconfigured
and revalidated for a second browser-side test round.

### Local preparation completed

- Voice provider switched back to Baidu in `.env`
- Baidu `API Key` and `Secret Key` were confirmed present in runtime settings
- A portable local `ffmpeg` build was downloaded into:
  - `tools/ffmpeg/ffmpeg-8.1-essentials_build/bin/ffmpeg.exe`
- `src/services/baidu_speech.py` was updated to detect and use that repo-local
  `ffmpeg.exe`
- Frontend and backend were both restarted successfully for the retest round

### What the logs can confirm

Backend logs now confirm that browser-originated voice requests are reaching
the API successfully:

- multiple `POST /api/v1/voice/transcribe` requests returned `200 OK`
- this is different from the earlier stage where frontend proxy / backend
  availability issues caused client-side failure before a stable backend round
  trip

Observed backend evidence:

- `POST /api/v1/voice/transcribe HTTP/1.1" 200 OK`
- repeated multiple times during manual retest

### Current limitation of backend logging

The backend currently logs request arrival but does not persist:

- the original spoken sentence
- the exact transcribed text returned to the browser
- the detailed Baidu response payload for successful or failed recognition

Because of that, the exact content of the user's three manual retest utterances
cannot be reconstructed from backend logs alone after the fact.

### Safe conclusions that can still be recorded

The following points are now supported by system evidence:

1. Voice upload path is alive
   - browser can submit audio
   - frontend proxy can reach backend
   - backend voice endpoint responds successfully at the HTTP layer

2. Earlier generic popup failures were at least partly caused by service
   availability / proxy connectivity
   - earlier frontend failures happened while frontend or backend processes were
     not both stably running
   - after stabilization, the endpoint reached `200 OK`

3. End-to-end transcription quality still needs page-level observation
   - logs alone do not tell whether the returned `text` field contained:
     - valid recognized Chinese
     - a user-visible failure message
     - empty / low-quality output

### Record status for the latest three manual voice attempts

Current log-backed record:

- manual voice attempts were submitted
- backend accepted the requests
- API returned `200 OK`

Current unknowns without the user's visible page result:

- exact spoken input for each of the three attempts
- exact recognized output for each attempt
- whether any attempt produced correct Chinese text in the input box

### Recommended follow-up for voice logging

If voice testing will continue, the most useful next improvement would be to
add temporary debug logging for:

- uploaded file format and size
- whether ffmpeg conversion was used
- Baidu API error code / message
- final `text` returned to the frontend

This would make later manual voice tests much easier to preserve precisely.

## Final Documentation Task

When all required tests are finished, prepare a final document that includes:

- Test environment summary
- Manual test cases executed
- Pass/fail outcomes
- Known defects still open
- All runtime patches applied during debugging
- Which patches are temporary environment workarounds vs. intended code fixes
