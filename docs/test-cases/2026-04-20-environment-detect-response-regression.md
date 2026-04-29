# Environment Detect Response Regression

Date: 2026-04-20
Status: Open
Scope: `POST /api/v1/chat` with `environment_detect` intent

## Summary

The system can correctly classify and execute environment detection requests,
but the final natural-language response does not expose the collected system
details.

Observed symptom:

- The agent returns a generic response such as `Already obtained system info.`
- The response does not include Ubuntu version, kernel, or hostname
- `tool_results[0].success` is `true`, so the tool ran successfully

This is a response-formatting regression rather than an execution failure.

## Environment

- Backend: FastAPI in WSL Ubuntu
- Transport: `POST /api/v1/chat`
- Session example: `demo-1`
- Target SSH host: local WSL Ubuntu over `localhost:2222`

## Reproduction

### Request

```bash
curl -X POST \
  "http://localhost:8000/api/v1/chat" \
  -H "accept: application/json" \
  -H "Content-Type: application/json" \
  -d '{
    "message": "Tell me the Ubuntu version, kernel, and hostname",
    "session_id": "demo-1"
  }'
```

### Actual response

```json
{
  "response": "Already obtained system info.",
  "intent": "environment_detect",
  "risk_level": "SAFE",
  "confirmation_required": false,
  "tool_results": [
    {
      "tool_name": "environment_detect",
      "command": "",
      "success": true,
      "exit_code": 0,
      "stdout": "",
      "stderr": "",
      "duration_ms": 0
    }
  ],
  "session_id": "demo-1"
}
```

## Expected behavior

The response should include the main system facts requested by the user, for
example:

- Ubuntu distribution name and version
- Kernel version
- Hostname

An acceptable response would look like:

```text
OS: Ubuntu 24.04
Kernel: Linux ...-microsoft-standard-WSL2
Hostname: Silqilin
```

The exact wording can vary, but the key data should be present.

## Current behavior analysis

### What works

- Intent classification is correct: `environment_detect`
- Risk classification is correct: `SAFE`
- No confirmation is required
- The tool reports success

### What does not work

- The final response drops the useful system details
- Tool execution metadata is flattened into an API result with an empty
  `command`
- The formatter falls back to a generic message

## Suspected root cause

There is a data-shape mismatch between the tool output and the response
formatter.

### Tool output

`src/tools/environment.py` returns data in this shape:

- `environment.os`
- `environment.kernel`
- `environment.hostname`
- `environment.uptime`

### Response formatter expectation

`src/chains/response.py` attempts to read:

- `system_info`

Because `system_info` is missing, the formatter falls back to the generic
`Already obtained system info.` response.

## Impacted files

- `src/tools/environment.py`
- `src/chains/response.py`
- `src/graph/nodes.py`

## Manual test cases

### Case 1: Basic environment query

Request:

```json
{
  "message": "What system is this?",
  "session_id": "env-case-1"
}
```

Expected:

- `intent == "environment_detect"`
- `risk_level == "SAFE"`
- `confirmation_required == false`
- `response` contains OS details

### Case 2: Explicit system facts

Request:

```json
{
  "message": "Tell me the Ubuntu version, kernel, and hostname",
  "session_id": "env-case-2"
}
```

Expected:

- Response contains distro/version
- Response contains kernel
- Response contains hostname

### Case 3: Chinese query

Request:

```json
{
  "message": "告诉我 Ubuntu 版本、内核、主机名",
  "session_id": "env-case-3"
}
```

Expected:

- Same environment facts as Case 2
- Language of the response may follow the user input

## Acceptance criteria for the fix

- The tool output is preserved in a shape the formatter can use
- `POST /api/v1/chat` returns environment details for environment requests
- The response is not reduced to a generic placeholder
- Existing API tests continue to pass
- Add or update a regression test that asserts key environment fields appear in
  the final response

## Suggested regression test direction

Add an API-level or formatter-level test that mocks a successful
`environment_detect` tool result and asserts:

- `response` contains OS information
- `response` contains kernel information
- `response` contains hostname information

## Notes

- This issue does not block safe execution
- It does reduce user trust because the system appears to "know" the result but
  does not show it
- The empty `command` field in `tool_results` is secondary and can be fixed
  separately if needed
