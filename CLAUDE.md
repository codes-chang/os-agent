# CLAUDE.md

## Project Overview

This project implements an **Operating System Intelligent Agent** for Linux server management.

The system should allow users to issue **natural language requests** and have the agent:
- understand intent accurately
- inspect the current environment
- choose an appropriate execution path
- perform controlled system operations
- explain the execution process and results in natural language
- detect and mitigate risky operations
- produce observable logs and reproducible outputs

This project is for an AI hackathon scenario focused on a **real, deployable Linux system agent**, not a purely conceptual demo.

---

## Primary Product Goal

Build a **real, runnable, auditable Linux operations agent** that supports:

- natural language interaction
- Linux system task execution
- environment-aware decision making
- security and risk control
- clear execution feedback
- multi-step task handling
- reproducible demo and validation material

The system may run:
- directly on the target Linux machine, or
- on a control machine that operates the target Linux host remotely via **SSH**

For this project, prefer the second architecture unless the repository explicitly chooses local deployment.

---

## Core Competition Requirements

The final implementation must support at least these baseline capabilities:

1. Disk usage inspection
2. File or directory search
3. Process and port status inspection
4. Normal user creation and deletion
5. Natural language explanation of process and result

The system should additionally emphasize:

- high-risk operation recognition
- warning and secondary confirmation
- refusal of unsafe or unreasonable requests
- behavior explainability
- continuous multi-step task handling
- environment-aware decisions
- real Linux execution instead of mock-only behavior

---

## Project Architecture Preference

Prefer a **controlled-agent architecture** instead of free-form shell generation.

### Recommended architecture

- **Frontend / Interaction Layer**
  - Prefer a **visualized Web UI** for the MVP
  - CLI should still be provided as a secondary interface for debugging, testing, and fallback usage
  - The UI should clearly show:
    - user request
    - parsed intent
    - selected tool / execution plan
    - risk level
    - confirmation prompts
    - execution result
    - audit / log output when needed
  - The interaction experience should reduce direct command-line exposure as much as possible
  - voice / multimodal interaction is an optional enhancement after the main visual workflow is stable

- **Agent Layer**
  - intent parsing
  - slot filling
  - task planning
  - tool routing
  - natural language response generation

- **Safety Layer**
  - risk classification
  - policy engine
  - confirmation gate
  - execution boundary checks
  - refusal logic
  - audit logging

- **Environment Awareness Layer**
  - OS detection
  - permission detection
  - available command detection
  - path existence checks
  - service/tool availability checks

- **Execution Layer**
  - controlled tool invocation
  - SSH-based remote execution preferred
  - command timeout / error capture / structured result handling
  - post-execution validation

- **Persistence / Audit Layer**
  - operation logs
  - risk decisions
  - tool call records
  - command outputs
  - validation results
  - demo traces

---

## Technology Preferences

Prefer the following stack unless the repository already defines something better:

### Language and Backend
- Python
- FastAPI for service APIs if an HTTP layer is needed
- Typer or Click for CLI if building terminal interaction

### Agent / Workflow
- **LangGraph** for workflow orchestration, state transitions, multi-step execution, and conditional routing
- **LangChain** for LLM invocation, prompt templates, tool abstraction, retrievers if needed, output parsing, and structured tool interfaces

### Data and Validation
- Pydantic for request / response / tool schemas
- YAML / TOML / `.env` for configuration
- structured logging preferred

### Remote Execution
- `asyncssh` preferred
- `paramiko` acceptable if repository constraints require it

### Storage
- SQLite or lightweight file-based persistence for MVP
- Redis optional if there is a clear need for short-term runtime state

---

## Engineering Principles

Follow these principles strictly:

1. **Prefer MVP first**
   - get core task flow working end-to-end
   - avoid premature optimization

2. **Do not over-engineer**
   - choose clear, maintainable designs
   - do not add unnecessary abstractions

3. **Prefer controlled tools over unrestricted shell**
   - do not let the model generate arbitrary bash and execute it directly
   - use explicit tools with validated parameters

4. **Be environment-aware**
   - commands may differ across Ubuntu / CentOS / openEuler
   - detect environment before deciding how to execute

5. **Be auditable**
   - every meaningful operation should leave a trace

6. **Be safe by default**
   - risky operations must be recognized before execution
   - confirmation and refusal logic must be explicit

7. **Be explainable**
   - every result should include what was done, why it was done, and what the outcome was

8. **Be reproducible**
   - outputs, commands, configs, and demo scenarios should be easy to replay

---

## Development Workflow

When working on this repository, always use the following workflow:

### Step 1: Understand before editing
Before making significant changes:
- summarize current understanding
- identify the files involved
- identify missing information
- ask for clarification if anything important is ambiguous

### Step 2: Plan before large changes
For non-trivial work:
- propose a short plan
- break the task into steps
- explain why the chosen design is appropriate

### Step 3: Implement incrementally
- make small, reviewable changes
- keep each step runnable when possible
- do not introduce large unreviewed rewrites unless explicitly requested

### Step 4: Validate after changes
After implementation:
- explain what changed
- explain how to run it
- explain how to verify it
- identify remaining gaps

---

## Mandatory Interaction Rules

If any of the following is true, **stop and ask the user before proceeding**:

- requirement is ambiguous
- there are multiple valid architecture choices
- a change affects core interfaces
- a change introduces a new major dependency
- a change implies large restructuring
- a task involves destructive system behavior
- a task conflicts with prior design assumptions
- a command may be dangerous or irreversible

Do not silently guess in these cases.

---

## Preferred Output Style

When responding during project work, prefer this structure:

1. Current understanding
2. Plan for this step
3. Questions / ambiguities
4. Changes made
5. How to run / verify
6. Next step

Keep responses concrete and engineering-oriented.

---

## Repository Structure Guidance

Prefer something close to this structure:

```text
src/
  api/
  graph/
  chains/
  tools/
  services/
  schemas/
  prompts/
  infra/
  security/
  storage/
  utils/

tests/
config/
scripts/
docs/