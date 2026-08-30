# Viral Claim Fact-Checker Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build `ViralFactChecker.ipynb`, a Colab-ready sequential multi-agent LangGraph notebook that searches the live web, verifies a claim, pauses for human review, supports revision, and produces a cited report.

**Architecture:** An explicit `StateGraph` routes a claim through domain classification, research, verification, human review, and report generation. `InMemorySaver` and a generated thread ID preserve state across `interrupt()` and `Command(resume=...)`; revision feedback loops back to research at most twice.

**Tech Stack:** Python, Jupyter Notebook nbformat 4.5, Google Colab, LangChain, LangGraph, `langchain-openai`, OpenAI `gpt-5-nano`, Pydantic, `ddgs`, PowerShell static contract verification.

**Spec:** `docs/superpowers/specs/2026-08-29-viral-fact-checker-design.md`

> **Bootstrap correction (2026-08-30):** After runtime testing exposed that `Path` and `load_dotenv` were referenced before import, the user approved consolidating setup. Cell 1 now installs `ddgs` and `python-dotenv` with the original dependencies; cell 2 contains all imports and secret setup; the two later setup cells were removed. `tests/test_notebook_bootstrap.py` executes the real `get_secret` function against a temporary `.env` and supersedes the original exact-copy assertions below.

## Global Constraints

- Create `ViralFactChecker.ipynb` in the dedicated `viral-fact-checker` project directory.
- Do not modify `Base_Notebook.ipynb`; its Git blob hash is `2489462bebb6c4f2cf779504f961534673f4559c`, which remains stable across Git line-ending conversion.
- Reuse the first two base cells, removing only LangSmith-specific import and environment lines from cell 2.
- Do not include any LangSmith integration or require a LangSmith API key.
- Read `OPENAI_API_KEY` from Colab Secrets, with the base notebook's local `.env` fallback retained.
- Use live, key-free DuckDuckGo search through the `ddgs` package.
- Keep the required core signature exactly `execute_workflow(user_request: str)`.
- Include at least three distinct model-driven roles, two LangChain tools, a typed shared state, checkpointer-backed memory, a dynamic human interrupt, approval and revision paths, and five executable claim scenarios.
- The workspace is not a Git repository, so commit steps are replaced by file-hash and contract-verification checkpoints.

## File Structure

- Create: `ViralFactChecker.ipynb` — the complete Colab submission and its executable examples.
- Create: `tests/Test-ViralFactCheckerNotebook.ps1` — staged static contract checks for notebook structure, required workflow code, tests, security, and base-notebook immutability.
- Do not modify: `Base_Notebook.ipynb` — source of the first two cells only.

---

### Task 1: Notebook contract and reusable foundation

**Files:**
- Create: `tests/Test-ViralFactCheckerNotebook.ps1`
- Create: `ViralFactChecker.ipynb`
- Read only: `Base_Notebook.ipynb`

**Interfaces:**
- Consumes: the first two cells from `Base_Notebook.ipynb` and the base SHA-256 from Global Constraints.
- Produces: a valid nbformat 4.5 notebook whose first cell is byte-for-source equivalent to the base first cell and whose second cell differs only by removal of LangSmith-specific lines; reusable imports and Pydantic/state definitions for Task 2.

- [ ] **Step 1: Write the staged failing contract verifier**

Create a PowerShell script accepting `Foundation`, `Workflow`, or `Complete`. It must parse both notebooks with `ConvertFrom-Json`, calculate the base Git blob hash, compare the copied first cell, filter these five LangSmith-specific statements from the expected second-cell source, and reject any remaining `LANGSMITH` or `LangSmith` text:

```powershell
param(
    [ValidateSet("Foundation", "Workflow", "Complete")]
    [string]$Stage = "Complete"
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$basePath = Join-Path (Split-Path -Parent $root) "Base_Notebook.ipynb"
$targetPath = Join-Path $root "ViralFactChecker.ipynb"
$expectedBaseGitHash = "2489462bebb6c4f2cf779504f961534673f4559c"

function Assert-True([bool]$Condition, [string]$Message) {
    if (-not $Condition) { throw "ASSERTION FAILED: $Message" }
}

Assert-True (Test-Path -LiteralPath $targetPath) "ViralFactChecker.ipynb must exist"
Assert-True ((git -C $root hash-object $basePath) -eq $expectedBaseGitHash) "Base_Notebook.ipynb changed"

$base = Get-Content -Raw -Encoding UTF8 -LiteralPath $basePath | ConvertFrom-Json
$targetRaw = Get-Content -Raw -Encoding UTF8 -LiteralPath $targetPath
$target = $targetRaw | ConvertFrom-Json
$baseCell1 = $base.cells[0].source -join ""
$targetCell1 = $target.cells[0].source -join ""
Assert-True ($baseCell1 -ceq $targetCell1) "Cell 1 must match the base source exactly"

$remove = @(
    'from langsmith import Client as LangSmithClient',
    'from langsmith.evaluation import evaluate',
    'os.environ["LANGSMITH_TRACING"] = "true"',
    'os.environ["LANGSMITH_API_KEY"] = get_secret("LANGSMITH_API_KEY")',
    'os.environ["LANGSMITH_PROJECT"] = "Travel Consultant"'
)
$expectedCell2Lines = @($base.cells[1].source | Where-Object { ($_.TrimEnd("`r", "`n")) -notin $remove })
$expectedCell2 = $expectedCell2Lines -join ""
$actualCell2 = $target.cells[1].source -join ""
Assert-True ($expectedCell2 -ceq $actualCell2) "Cell 2 may differ only by LangSmith removals"
Assert-True ($target.nbformat -eq 4 -and $target.nbformat_minor -eq 5) "Notebook must use nbformat 4.5"
Assert-True ($targetRaw -notmatch '(?i)langsmith') "Notebook must not contain LangSmith"
Assert-True (@($target.cells | Where-Object { $_.execution_count -ne $null }).Count -eq 0) "Code cells must be unexecuted"

$allSource = ($target.cells | ForEach-Object { $_.source -join "" }) -join "`n"
if ($Stage -in @("Workflow", "Complete")) {
    foreach ($required in @(
        "class FactCheckState", "def search_web", "def assess_source_credibility",
        "def classify_claim", "def research_claim", "def verify_claim",
        "def human_review", "def write_report", "StateGraph(FactCheckState)",
        "InMemorySaver()", "interrupt(", "Command(resume=", "def execute_workflow(user_request: str)"
    )) { Assert-True ($allSource.Contains($required)) "Missing workflow marker: $required" }
    Assert-True (([regex]::Matches($allSource, '(?m)^@tool\s*$')).Count -ge 2) "At least two tools are required"
}

if ($Stage -eq "Complete") {
    foreach ($claim in @(
        "The Great Wall of China is visible from the Moon.",
        "Lightning never strikes the same place twice.",
        "Water always boils at exactly 100°C.",
        "Eating carrots gives people exceptional night vision.",
        "Python was created by Guido van Rossum."
    )) { Assert-True ($allSource.Contains($claim)) "Missing test claim: $claim" }
    Assert-True ($allSource.Contains('"decision": "approve"')) "Approval path must be demonstrated"
    Assert-True ($allSource.Contains('"decision": "revise"')) "Revision path must be demonstrated"
    Assert-True ($allSource.Contains("ALLOWED_VERDICTS")) "Verdict validation must be present"
    Assert-True ($allSource.Contains("source_urls")) "Source URL validation must be present"
}

Write-Host "PASS: $Stage notebook contract"
```

- [ ] **Step 2: Run the foundation check and verify that it fails**

Run:

```powershell
powershell -ExecutionPolicy Bypass -File .\tests\Test-ViralFactCheckerNotebook.ps1 -Stage Foundation
```

Expected: failure stating that `ViralFactChecker.ipynb` must exist.

- [ ] **Step 3: Create the notebook foundation**

Create a valid nbformat 4.5 JSON notebook. Copy base cell 1 exactly. Copy base cell 2 after removing only the five LangSmith statements enumerated by the verifier. Add these cells after the copied cells:

```python
!pip install -q -U ddgs
```

```python
from pathlib import Path
from typing import Any, Literal, NotRequired
from urllib.parse import urlparse

from ddgs import DDGS
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.types import interrupt
from pydantic import BaseModel, Field
```

Add a markdown scenario cell explaining the general-purpose fact checker, its sequential agents, the two tools, memory, and the human review/revision step.

Define the shared contracts:

```python
ALLOWED_VERDICTS = {
    "Supported", "Mostly Supported", "Unclear", "Mostly Refuted", "Refuted"
}

class DomainPlan(BaseModel):
    domain: str = Field(description="Primary subject domain")
    normalized_claim: str = Field(description="Clear, neutral version of the claim")
    search_queries: list[str] = Field(min_length=3, max_length=5)
    caution_required: bool = False

class VerificationResult(BaseModel):
    verdict: Literal["Supported", "Mostly Supported", "Unclear", "Mostly Refuted", "Refuted"]
    confidence: Literal["Low", "Medium", "High"]
    reasoning: str
    supporting_urls: list[str]
    contradicting_urls: list[str]
    limitations: list[str]

class FinalReport(BaseModel):
    claim: str
    domain: str
    verdict: Literal["Supported", "Mostly Supported", "Unclear", "Mostly Refuted", "Refuted"]
    confidence: Literal["Low", "Medium", "High"]
    explanation: str
    supporting_evidence: list[str]
    contradicting_evidence: list[str]
    source_urls: list[str]
    limitations: list[str]
    caution: str

class FactCheckState(TypedDict):
    messages: Annotated[list[BaseMessage], add_messages]
    original_claim: str
    normalized_claim: str
    domain: str
    search_queries: list[str]
    evidence: list[dict[str, Any]]
    credibility: list[dict[str, Any]]
    proposed_verdict: str
    confidence: str
    reasoning: str
    supporting_urls: list[str]
    contradicting_urls: list[str]
    limitations: list[str]
    caution_required: bool
    human_feedback: str
    revision_count: int
    errors: Annotated[list[str], operator.add]
    final_report: dict[str, Any]
```

- [ ] **Step 4: Run the foundation contract**

Run the Foundation command from Step 2.

Expected: `PASS: Foundation notebook contract`.

- [ ] **Step 5: Record the foundation checkpoint**

Run:

```powershell
git hash-object ..\Base_Notebook.ipynb
Get-FileHash -Algorithm SHA256 .\ViralFactChecker.ipynb
```

Expected: the base Git blob remains `2489462bebb6c4f2cf779504f961534673f4559c`; record the generated notebook SHA-256 in the execution log.

---

### Task 2: Tools, agents, graph, and human review

**Files:**
- Modify: `ViralFactChecker.ipynb`
- Test: `tests/Test-ViralFactCheckerNotebook.ps1`

**Interfaces:**
- Consumes: `DomainPlan`, `VerificationResult`, `FinalReport`, `FactCheckState`, `ALLOWED_VERDICTS`, `openai_api_key`.
- Produces: `search_web(query: str, max_results: int = 5) -> list[dict[str, Any]]`, `assess_source_credibility(url: str, title: str, snippet: str) -> dict[str, Any]`, graph nodes, compiled `fact_check_graph`, `execute_workflow(user_request: str) -> dict[str, Any]`, and `resume_workflow(thread_id: str, decision: str, feedback: str = "") -> dict[str, Any]`.

- [ ] **Step 1: Run the workflow contract and verify that it fails**

Run:

```powershell
powershell -ExecutionPolicy Bypass -File .\tests\Test-ViralFactCheckerNotebook.ps1 -Stage Workflow
```

Expected: failure naming the first missing workflow marker.

- [ ] **Step 2: Implement the two LangChain tools**

Add `@tool` functions. `search_web` must call `DDGS().text(query, max_results=max_results)`, map `href` to `url`, catch per-search exceptions, and return an error record rather than raising. `assess_source_credibility` must start at 4 points, add points for HTTPS and institutional/reputable domains, subtract points for missing metadata and social/blog hosts, clamp to 0–10, and return the score, `High`/`Medium`/`Low` rating, hostname, and reasons.

The Research Agent must visibly invoke:

```python
results = search_web.invoke({"query": query, "max_results": 5})
```

The Verification Agent must visibly invoke:

```python
assessment = assess_source_credibility.invoke({
    "url": item["url"], "title": item["title"], "snippet": item["snippet"]
})
```

- [ ] **Step 3: Implement the three model-driven agent nodes**

Create one `ChatOpenAI(model="gpt-5-nano", api_key=openai_api_key, reasoning_effort="low")` instance. Use separate explicit system prompts and structured model wrappers:

```python
classifier_model = model.with_structured_output(DomainPlan)
verifier_model = model.with_structured_output(VerificationResult)
report_model = model.with_structured_output(FinalReport)
```

`classify_claim` validates and normalizes the claim, detects its domain, and produces three to five search queries. `research_claim` runs each query, deduplicates normalized URLs, captures query failures in `errors`, and keeps no more than 15 evidence records. `verify_claim` assesses every source, instructs the verifier to choose `Unclear` when evidence is inadequate, and filters returned supporting/contradicting URLs against URLs actually present in state.

- [ ] **Step 4: Implement idempotent human review and report generation**

`human_review` must call `interrupt()` before performing side effects. Its JSON-serializable payload includes the claim, proposed verdict, confidence, reasoning, evidence URLs, revision count, and whether revision remains available. Normalize the resume payload to `approve` or `revise`.

Return:

```python
Command(goto="write_report", update={"human_feedback": feedback})
```

for approval, and:

```python
Command(
    goto="research_claim",
    update={"human_feedback": feedback, "revision_count": state["revision_count"] + 1},
)
```

for an available revision. If a third revision is requested, route back to `human_review` with a state error explaining that the two-revision limit was reached.

`write_report` uses only state URLs, filters any model-returned URLs against that allow-list, includes the domain caution when required, and returns a dictionary representation of `FinalReport`.

- [ ] **Step 5: Assemble and compile the graph**

Build these exact node names and edges:

```python
builder = StateGraph(FactCheckState)
builder.add_node("classify_claim", classify_claim)
builder.add_node("research_claim", research_claim)
builder.add_node("verify_claim", verify_claim)
builder.add_node("human_review", human_review)
builder.add_node("write_report", write_report)
builder.add_edge(START, "classify_claim")
builder.add_edge("classify_claim", "research_claim")
builder.add_edge("research_claim", "verify_claim")
builder.add_edge("verify_claim", "human_review")
builder.add_edge("write_report", END)
checkpointer = InMemorySaver()
fact_check_graph = builder.compile(checkpointer=checkpointer)
```

Routing from `human_review` is dynamic through the returned `Command`, so do not add a static outgoing edge from that node.

- [ ] **Step 6: Implement execution and resume helpers**

`execute_workflow(user_request: str)` must reject blank input, generate `thread_id = f"factcheck-{uuid.uuid4().hex}"`, initialize every state field, invoke the graph, and return the thread ID plus either `awaiting_review` and the first interrupt payload or `completed` and the final report.

`resume_workflow(thread_id, decision, feedback="")` must validate `decision` against `{"approve", "revise"}`, invoke `Command(resume={"decision": decision, "feedback": feedback})` with the same thread ID, and return the same result envelope.

- [ ] **Step 7: Run the workflow contract**

Run the Workflow command from Step 1.

Expected: `PASS: Workflow notebook contract`.

- [ ] **Step 8: Record the workflow checkpoint**

Run both file hashes again and confirm the base hash is unchanged.

---

### Task 3: Interactive example and five executable scenarios

**Files:**
- Modify: `ViralFactChecker.ipynb`
- Test: `tests/Test-ViralFactCheckerNotebook.ps1`

**Interfaces:**
- Consumes: `execute_workflow`, `resume_workflow`, and `ALLOWED_VERDICTS` from Task 2.
- Produces: an interactive approval demonstration, a reusable `run_test_case` helper, five domain-diverse scenarios, invariant assertions, and visible approval/revision traces.

- [ ] **Step 1: Run the complete contract and verify that it fails**

Run:

```powershell
powershell -ExecutionPolicy Bypass -File .\tests\Test-ViralFactCheckerNotebook.ps1 -Stage Complete
```

Expected: failure naming the first missing test claim or decision-path marker.

- [ ] **Step 2: Add an interactive human-review example**

Add markdown explaining that the next cells make live OpenAI and DuckDuckGo calls. Start one claim with `execute_workflow`, display the interruption payload, and show separate approval and revision resume examples. Keep these cells unexecuted in the saved notebook.

- [ ] **Step 3: Add a test helper that asserts workflow invariants**

Implement:

```python
def run_test_case(claim: str, first_decision: str, feedback: str = "") -> dict[str, Any]:
    started = execute_workflow(claim)
    assert started["status"] == "awaiting_review"
    thread_id = started["thread_id"]
    resumed = resume_workflow(thread_id, first_decision, feedback)
    if first_decision == "revise":
        assert resumed["status"] == "awaiting_review"
        resumed = resume_workflow(thread_id, "approve")
    assert resumed["status"] == "completed"
    report = resumed["final_report"]
    assert report["verdict"] in ALLOWED_VERDICTS
    assert report["source_urls"]
    return resumed
```

- [ ] **Step 4: Add and execute five scenarios in notebook cells**

Use these exact values in a `TEST_CASES` list:

```python
TEST_CASES = [
    {"claim": "The Great Wall of China is visible from the Moon.", "decision": "approve", "feedback": ""},
    {"claim": "Lightning never strikes the same place twice.", "decision": "revise", "feedback": "Prioritize official meteorological sources."},
    {"claim": "Water always boils at exactly 100°C.", "decision": "approve", "feedback": ""},
    {"claim": "Eating carrots gives people exceptional night vision.", "decision": "approve", "feedback": ""},
    {"claim": "Python was created by Guido van Rossum.", "decision": "approve", "feedback": ""},
]

test_results = [
    run_test_case(case["claim"], case["decision"], case["feedback"])
    for case in TEST_CASES
]
```

Add a summary cell that displays claim, verdict, confidence, source count, and revision count for each completed result.

- [ ] **Step 5: Run the complete static contract**

Run the Complete command from Step 1.

Expected: `PASS: Complete notebook contract`.

- [ ] **Step 6: Validate JSON and first-two-cell preservation independently**

Run:

```powershell
$base = Get-Content -Raw -Encoding UTF8 ..\Base_Notebook.ipynb | ConvertFrom-Json
$target = Get-Content -Raw -Encoding UTF8 .\ViralFactChecker.ipynb | ConvertFrom-Json
"Base cells: $($base.cells.Count); target cells: $($target.cells.Count); nbformat: $($target.nbformat).$($target.nbformat_minor)"
git hash-object ..\Base_Notebook.ipynb
Get-FileHash -Algorithm SHA256 .\ViralFactChecker.ipynb
```

Expected: both files parse; target reports nbformat 4.5; the base hash remains unchanged.

- [ ] **Step 7: Inspect notebook hygiene**

Confirm there are no saved outputs, execution counts, embedded credentials, LangSmith references, or accidental edits to `Base_Notebook.ipynb`. Confirm all code and markdown cells have stable IDs and the notebook ends with the five-test summary.

---

### Task 4: Final verification and handoff

**Files:**
- Verify: `ViralFactChecker.ipynb`
- Verify: `tests/Test-ViralFactCheckerNotebook.ps1`
- Verify unchanged: `Base_Notebook.ipynb`

**Interfaces:**
- Consumes: the completed notebook and contract verifier.
- Produces: verification evidence and a Colab execution note describing the only unperformed checks when local OpenAI credentials or a Python runtime are unavailable.

- [ ] **Step 1: Run all staged contracts from a clean PowerShell process**

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\tests\Test-ViralFactCheckerNotebook.ps1 -Stage Foundation
powershell -NoProfile -ExecutionPolicy Bypass -File .\tests\Test-ViralFactCheckerNotebook.ps1 -Stage Workflow
powershell -NoProfile -ExecutionPolicy Bypass -File .\tests\Test-ViralFactCheckerNotebook.ps1 -Stage Complete
```

Expected: three PASS lines.

- [ ] **Step 2: Perform syntax validation when a real Python interpreter is available**

Extract every code cell except shell-command cells beginning with `!`, concatenate them with two newlines, and run `python -m py_compile` on the temporary `.py` file. If the workspace has no executable Python interpreter, report this limitation explicitly and rely on JSON/static validation plus Colab execution by the user.

- [ ] **Step 3: Verify security and immutability**

```powershell
Select-String -Path .\ViralFactChecker.ipynb -Pattern 'sk-[A-Za-z0-9_-]{16,}|LANGSMITH' -CaseSensitive:$false
git hash-object ..\Base_Notebook.ipynb
```

Expected: no secret or LangSmith matches; the base Git blob remains `2489462bebb6c4f2cf779504f961534673f4559c`.

- [ ] **Step 4: Report the result**

Link the new notebook, summarize the graph and test coverage, report the exact verification commands that passed, and state whether live Colab execution still requires the user's `OPENAI_API_KEY` and network access.
