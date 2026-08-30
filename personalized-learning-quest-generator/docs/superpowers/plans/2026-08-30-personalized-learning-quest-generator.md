# Personalized Learning Quest Generator Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a Colab-ready notebook that creates an approved curriculum, teaches and quizzes the learner across a resumable multi-lesson quest, adapts difficulty, and exports or restores progress.

**Architecture:** An explicit outer LangGraph owns the lifecycle and checkpointed human interruptions. Three distinct `create_agent` workers create the curriculum, research lesson resources, and create or grade quizzes; deterministic tools own quiz scores and progress calculations so routing remains reproducible.

**Tech Stack:** Python, Jupyter Notebook nbformat 4.5, Google Colab, LangChain, LangGraph, `langchain-openai`, OpenAI `gpt-5-nano`, Pydantic, `ddgs`, Wikipedia REST API, PowerShell, `unittest`.

**Spec:** `docs/superpowers/specs/2026-08-30-personalized-learning-quest-generator-design.md`

## Global Constraints

- Create every deliverable under `personalized-learning-quest-generator/`.
- Create `PersonalizedLearningQuestGenerator.ipynb` as the only submission notebook.
- Adapt the first two cells from `../viral-fact-checker/ViralFactChecker.ipynb`; its current Git blob hash is `52ec630cf56d9f5bf8268b394d2f56a7b24d257f`.
- Keep every package installation in cell 1 and every Python import in cell 2. No later cell may install or import anything.
- Retain the source cell IDs `initial_id` and `cba705c4a2d20f96` for the two adapted bootstrap cells.
- Keep the required entry point exactly `execute_workflow(user_request: str)`.
- Use three distinct `create_agent` instances named `curriculum_agent`, `resource_agent`, and `quiz_agent`.
- Use four `@tool` functions named `search_wikipedia`, `search_web`, `score_quiz`, and `calculate_progress`.
- Use `InMemorySaver`, `interrupt()`, and `Command(resume=...)` for resumable human interaction.
- Default to five through seven lessons and allow an explicit request for three through ten lessons.
- Keep difficulty in `{"easy", "medium", "hard"}` and change it by no more than one level per graded quiz.
- Use `OPENAI_API_KEY` from Colab Secrets with the existing local `.env` fallback. Do not include LangSmith or embedded credentials.
- Leave `../Base_Notebook.ipynb`, `../viral-fact-checker/`, `../Project-Assignment.md`, and unrelated working-tree changes untouched.
- Save all notebook code cells unexecuted, with empty outputs and stable cell IDs.

## File Structure

- Create `PersonalizedLearningQuestGenerator.ipynb` — the complete Colab submission, interactive demonstration, and five executable scenarios.
- Create `tests/Test-PersonalizedLearningQuestGeneratorNotebook.ps1` — staged static contract checks for bootstrap, tools, agents, workflow, persistence, examples, security, and reference immutability.
- Create `tests/notebook_test_support.py` — shared notebook-cell loader, Colab stub, temporary `.env`, fake model-agent helpers, and graph-state fixtures.
- Create `tests/test_notebook_bootstrap.py` — bootstrap execution and first-two-cell exclusivity tests.
- Create `tests/test_notebook_tools.py` — deterministic quiz scoring, progress, and resource normalization tests.
- Create `tests/test_notebook_agents.py` — distinct-agent, tool-binding, curriculum, resource allow-list, and quiz-agent tests.
- Create `tests/test_notebook_workflow.py` — approval, revision, grading, remediation, advancement, and completion tests.
- Create `tests/test_notebook_persistence.py` — export/import round-trip and invalid-profile tests.
- Preserve `docs/superpowers/specs/2026-08-30-personalized-learning-quest-generator-design.md`.
- Create this plan at `docs/superpowers/plans/2026-08-30-personalized-learning-quest-generator.md`.

---

### Task 1: Notebook bootstrap and staged contract

**Files:**
- Create: `personalized-learning-quest-generator/tests/Test-PersonalizedLearningQuestGeneratorNotebook.ps1`
- Create: `personalized-learning-quest-generator/tests/test_notebook_bootstrap.py`
- Create: `personalized-learning-quest-generator/PersonalizedLearningQuestGenerator.ipynb`
- Read only: `viral-fact-checker/ViralFactChecker.ipynb`

**Interfaces:**
- Consumes: the two bootstrap cells from the reference notebook and Git blob hash `52ec630cf56d9f5bf8268b394d2f56a7b24d257f`.
- Produces: valid nbformat 4.5 JSON, consolidated setup cells, `get_secret(key: str) -> str`, and stage names `Bootstrap`, `Tools`, `Agents`, `Workflow`, and `Complete` for later tasks.

- [ ] **Step 1: Write the failing staged PowerShell verifier**

Create a verifier with this stage contract and bootstrap logic:

```powershell
param(
    [ValidateSet("Bootstrap", "Tools", "Agents", "Workflow", "Complete")]
    [string]$Stage = "Complete"
)

$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot
$workspaceRoot = Split-Path -Parent $projectRoot
$referencePath = Join-Path $workspaceRoot "viral-fact-checker\ViralFactChecker.ipynb"
$targetPath = Join-Path $projectRoot "PersonalizedLearningQuestGenerator.ipynb"
$expectedReferenceHash = "52ec630cf56d9f5bf8268b394d2f56a7b24d257f"

function Assert-True([bool]$Condition, [string]$Message) {
    if (-not $Condition) { throw "ASSERTION FAILED: $Message" }
}

Assert-True ((git -C $workspaceRoot hash-object $referencePath) -eq $expectedReferenceHash) "Reference notebook changed"
Assert-True (Test-Path -LiteralPath $targetPath) "PersonalizedLearningQuestGenerator.ipynb must exist"

$reference = Get-Content -Raw -Encoding UTF8 -LiteralPath $referencePath | ConvertFrom-Json
$targetRaw = Get-Content -Raw -Encoding UTF8 -LiteralPath $targetPath
$target = $targetRaw | ConvertFrom-Json
Assert-True ($target.nbformat -eq 4 -and $target.nbformat_minor -eq 5) "Notebook must use nbformat 4.5"
Assert-True ($target.cells[0].id -eq "initial_id") "Cell 1 must retain the reference ID"
Assert-True ($target.cells[1].id -eq "cba705c4a2d20f96") "Cell 2 must retain the reference ID"
Assert-True (($target.cells[0].source -join "").StartsWith($reference.cells[0].source -join "")) "Cell 1 must adapt the reference install cell"

$laterCode = @($target.cells | Select-Object -Skip 2 | Where-Object cell_type -eq "code")
foreach ($cell in $laterCode) {
    $source = $cell.source -join ""
    Assert-True ($source -notmatch '(?m)^\s*!\s*(pip|python\s+-m\s+pip)\s+install\b') "Install command found after cell 1: $($cell.id)"
    Assert-True ($source -notmatch '(?m)^\s*(from\s+[A-Za-z_][\w.]*\s+import\s+|import\s+[A-Za-z_])') "Import found after cell 2: $($cell.id)"
}

Assert-True (@($target.cells | Where-Object { $_.cell_type -eq "code" -and $_.execution_count -ne $null }).Count -eq 0) "Code cells must be unexecuted"
Assert-True (@($target.cells | Where-Object { $_.cell_type -eq "code" -and @($_.outputs).Count -ne 0 }).Count -eq 0) "Code cells must have empty outputs"
Assert-True ($targetRaw -notmatch '(?i)langsmith|sk-[A-Za-z0-9_-]{16,}') "Notebook contains LangSmith or an embedded key"

$allSource = ($target.cells | ForEach-Object { $_.source -join "" }) -join "`n"
$markers = @{
    Tools = @("def search_wikipedia", "def search_web", "def score_quiz", "def calculate_progress")
    Agents = @("curriculum_agent = create_agent(", "resource_agent = create_agent(", "quiz_agent = create_agent(")
    Workflow = @("class LearningQuestState", "def review_plan", "def await_answers", "StateGraph(LearningQuestState)", "InMemorySaver()", "interrupt(", "Command(resume=", "def execute_workflow(user_request: str)")
    Complete = @("def export_progress", "def import_progress", "TEST_CASES", '"decision": "revise"')
}
$orderedStages = @("Tools", "Agents", "Workflow", "Complete")
foreach ($requiredStage in $orderedStages) {
    if ($orderedStages.IndexOf($requiredStage) -le $orderedStages.IndexOf($Stage)) {
        foreach ($marker in $markers[$requiredStage]) {
            Assert-True ($allSource.Contains($marker)) "Missing $requiredStage marker: $marker"
        }
    }
}

Write-Host "PASS: $Stage notebook contract"
```

- [ ] **Step 2: Run the bootstrap stage and verify the missing-notebook failure**

Run:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\personalized-learning-quest-generator\tests\Test-PersonalizedLearningQuestGeneratorNotebook.ps1 -Stage Bootstrap
```

Expected: FAIL with `PersonalizedLearningQuestGenerator.ipynb must exist`.

- [ ] **Step 3: Create the minimal notebook bootstrap**

Create nbformat 4.5 JSON with stable cell IDs. Copy the reference cell 1 source and keep it as the only installation command:

```python
!pip install -q langchain langchain-openai ddgs python-dotenv langgraph
```

Copy the complete reference cell 2 source, then extend its existing import block with these standard-library names needed by the new workflow:

```python
import re
from datetime import datetime, timezone
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen
```

Replace the existing Pydantic import line with this superset so the profile schema validator is also consolidated in cell 2:

```python
from pydantic import BaseModel, Field, SecretStr, model_validator
```

Retain the reference `get_secret`, `openai_api_key`, `print_conversation`, and `print_interrupts` definitions. Add only a scenario markdown cell after cell 2; do not add workflow code yet.

- [ ] **Step 4: Write the executable bootstrap unit test**

In `tests/test_notebook_bootstrap.py`, parse cell 2 with `ast`, execute its imports and `get_secret` against stubbed `google.colab.userdata`, and assert a temporary `.env` supplies `OPENAI_API_KEY`. Also parse every later code cell and reject `ast.Import` or `ast.ImportFrom` nodes:

```python
def test_only_cell_two_contains_python_imports(self):
    notebook = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    for cell in notebook["cells"][2:]:
        if cell["cell_type"] != "code":
            continue
        tree = ast.parse("".join(cell["source"]), filename=cell["id"])
        imports = [node for node in ast.walk(tree) if isinstance(node, (ast.Import, ast.ImportFrom))]
        self.assertEqual(imports, [], cell["id"])
```

- [ ] **Step 5: Run bootstrap verification**

Run:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\personalized-learning-quest-generator\tests\Test-PersonalizedLearningQuestGeneratorNotebook.ps1 -Stage Bootstrap
.\.venv\Scripts\python.exe -m unittest personalized-learning-quest-generator/tests/test_notebook_bootstrap.py -v
```

Expected: the static verifier prints `PASS: Bootstrap notebook contract`; the bootstrap unit tests pass.

- [ ] **Step 6: Commit the independently valid bootstrap**

```powershell
git add -- personalized-learning-quest-generator/PersonalizedLearningQuestGenerator.ipynb personalized-learning-quest-generator/tests/Test-PersonalizedLearningQuestGeneratorNotebook.ps1 personalized-learning-quest-generator/tests/test_notebook_bootstrap.py
git commit -m "test: establish learning quest notebook contract"
```

---

### Task 2: State contracts and deterministic tools

**Files:**
- Modify: `personalized-learning-quest-generator/PersonalizedLearningQuestGenerator.ipynb`
- Create: `personalized-learning-quest-generator/tests/notebook_test_support.py`
- Create: `personalized-learning-quest-generator/tests/test_notebook_tools.py`
- Test: `personalized-learning-quest-generator/tests/Test-PersonalizedLearningQuestGeneratorNotebook.ps1`

**Interfaces:**
- Consumes: imports and `openai_api_key` from cell 2.
- Produces: `LearningQuestState`, Pydantic data contracts, `public_quiz(quiz)`, and four LangChain tools with `.invoke()`-compatible dictionary inputs.

- [ ] **Step 1: Add failing tool and contract tests**

Create `notebook_test_support.py` with `load_cells(*cell_ids)` that reads the notebook, stubs `google.colab.userdata`, writes `OPENAI_API_KEY=test-key` to a temporary `.env`, and executes the requested cells in order. In `test_notebook_tools.py`, assert these exact behaviors:

```python
def test_score_quiz_combines_exact_and_concept_credit(self):
    result = ns["score_quiz"].invoke({
        "quiz": {
            "questions": [
                {"question_id": "q1", "kind": "multiple_choice", "correct_answer": "B", "required_concepts": [], "points": 2, "explanation": "B is correct."},
                {"question_id": "q2", "kind": "short_answer", "correct_answer": "", "required_concepts": ["primary key", "unique"], "points": 2, "explanation": "A primary key is unique."},
            ]
        },
        "answers": {"q1": "b", "q2": "A primary key identifies a row."},
    })
    self.assertEqual(result["earned_points"], 3.0)
    self.assertEqual(result["percentage"], 75.0)
    self.assertEqual(result["missed_concepts"], ["unique"])

def test_progress_moves_only_one_difficulty_level(self):
    raised = ns["calculate_progress"].invoke({
        "completed_topics": ["one", "two"], "total_lessons": 5,
        "score_history": [88.0, 92.0], "weak_areas": [], "current_difficulty": "easy",
    })
    lowered = ns["calculate_progress"].invoke({
        "completed_topics": [], "total_lessons": 5,
        "score_history": [45.0], "weak_areas": ["joins"], "current_difficulty": "hard",
    })
    self.assertEqual(raised["recommended_difficulty"], "medium")
    self.assertEqual(lowered["recommended_difficulty"], "medium")
```

Also test blank Wikipedia queries, blank web queries, URL normalization, `public_quiz` removal of `correct_answer`, `required_concepts`, and pre-grade explanations, and percentage zero when a quiz has no positive points.

- [ ] **Step 2: Run the focused tests to verify missing definitions**

Run:

```powershell
.\.venv\Scripts\python.exe -m unittest personalized-learning-quest-generator/tests/test_notebook_tools.py -v
powershell -NoProfile -ExecutionPolicy Bypass -File .\personalized-learning-quest-generator\tests\Test-PersonalizedLearningQuestGeneratorNotebook.ps1 -Stage Tools
```

Expected: FAIL because the contracts and tool functions do not exist.

- [ ] **Step 3: Add state and Pydantic contract cells**

Define the durable and runtime contracts with these exact names and fields:

```python
DIFFICULTIES = ("easy", "medium", "hard")
PROFILE_SCHEMA_VERSION = 1


class LessonDefinition(BaseModel):
    lesson_id: str
    topic: str
    objective: str
    key_concepts: list[str] = Field(min_length=2)
    prerequisite: str = ""


class CurriculumPlan(BaseModel):
    title: str
    subject: str
    learning_goal: str
    starting_level: str
    lessons: list[LessonDefinition] = Field(min_length=3, max_length=10)


class ResourceRecord(BaseModel):
    title: str
    url: str
    snippet: str
    source: Literal["wikipedia", "web"]
    query: str


class LessonContent(BaseModel):
    lesson_topic: str
    explanation: str
    examples: list[str]
    practice_tip: str
    resource_urls: list[str]
    limitations: list[str] = Field(default_factory=list)


class QuizQuestion(BaseModel):
    question_id: str
    kind: Literal["multiple_choice", "short_answer"]
    prompt: str
    options: dict[str, str] = Field(default_factory=dict)
    correct_answer: str = ""
    required_concepts: list[str] = Field(default_factory=list)
    points: float = Field(gt=0)
    explanation: str

    @model_validator(mode="after")
    def validate_question_shape(self):
        if self.kind == "multiple_choice" and self.correct_answer.upper() not in self.options:
            raise ValueError("Multiple-choice correct_answer must name an option.")
        if self.kind == "short_answer" and not self.required_concepts:
            raise ValueError("Short-answer questions require concepts.")
        return self


class QuizPackage(BaseModel):
    lesson_topic: str
    difficulty: Literal["easy", "medium", "hard"]
    questions: list[QuizQuestion] = Field(min_length=3, max_length=5)


class QuestionScore(BaseModel):
    question_id: str
    earned_points: float
    possible_points: float
    correct: bool
    feedback: str
    missed_concepts: list[str] = Field(default_factory=list)


class QuizScore(BaseModel):
    earned_points: float
    possible_points: float
    percentage: float = Field(ge=0, le=100)
    question_scores: list[QuestionScore]
    missed_concepts: list[str]


class ProgressReport(BaseModel):
    completion_percentage: float = Field(ge=0, le=100)
    average_score: float = Field(ge=0, le=100)
    recent_average: float = Field(ge=0, le=100)
    weak_areas: list[str]
    mastery_status: str
    recommended_difficulty: Literal["easy", "medium", "hard"]


class QuizAgentResponse(BaseModel):
    mode: Literal["create", "grade"]
    quiz: QuizPackage | None = None
    feedback: str = ""
    weak_concepts: list[str] = Field(default_factory=list)
    suggested_difficulty: Literal["easy", "medium", "hard"] = "easy"


class LearningProfile(BaseModel):
    schema_version: int = PROFILE_SCHEMA_VERSION
    quest_id: str
    exported_at: str
    subject: str
    learning_goal: str
    starting_level: str
    curriculum: CurriculumPlan
    current_lesson_index: int = Field(ge=0)
    completed_topics: list[str]
    score_history: list[float]
    weak_areas: list[str]
    lessons_needing_review: list[str]
    preferred_difficulty: Literal["easy", "medium", "hard"]
    current_difficulty: Literal["easy", "medium", "hard"]

    @model_validator(mode="after")
    def reject_unknown_schema(self):
        if self.schema_version != PROFILE_SCHEMA_VERSION:
            raise ValueError(f"Unsupported profile schema version: {self.schema_version}")
        return self


class LearningQuestState(TypedDict):
    messages: Annotated[list[BaseMessage], add_messages]
    quest_id: str
    original_request: str
    subject: str
    learning_goal: str
    starting_level: str
    curriculum: dict[str, Any]
    plan_version: int
    plan_revision_count: int
    plan_approved: bool
    plan_feedback: str
    current_lesson_index: int
    lesson_content: dict[str, Any]
    resources: list[dict[str, Any]]
    resource_cache: dict[str, list[dict[str, Any]]]
    current_quiz: dict[str, Any]
    submitted_answers: dict[str, str]
    grading_result: dict[str, Any]
    attempt_count: int
    completed_topics: list[str]
    score_history: list[float]
    weak_areas: list[str]
    lessons_needing_review: list[str]
    preferred_difficulty: str
    current_difficulty: str
    progress_percentage: float
    mastery_summary: str
    remediation_mode: bool
    recoverable_errors: Annotated[list[str], operator.add]
    final_summary: dict[str, Any]
    session_status: str
    restore_mode: bool
    restored_from_quest_id: str
    profile_schema_version: int
```

Use this exact private-versus-public quiz boundary:

```python
def public_quiz(quiz: dict[str, Any]) -> dict[str, Any]:
    safe_questions = []
    for question in quiz.get("questions", []):
        safe_questions.append({
            key: value for key, value in question.items()
            if key not in {"correct_answer", "required_concepts", "explanation"}
        })
    return {"lesson_topic": quiz.get("lesson_topic", ""), "questions": safe_questions}
```

- [ ] **Step 4: Implement the four deterministic tools**

Implement `search_wikipedia` with these exact request ingredients:

```python
params = {
    "action": "query", "generator": "search", "gsrsearch": cleaned_topic,
    "gsrlimit": max(1, min(int(max_results), 5)), "prop": "extracts|info",
    "exintro": 1, "explaintext": 1, "inprop": "url", "redirects": 1, "format": "json",
}
request = Request(
    "https://en.wikipedia.org/w/api.php?" + urlencode(params),
    headers={"User-Agent": "PersonalizedLearningQuestGenerator/1.0"},
)
payload = json.loads(urlopen(request, timeout=10).read().decode("utf-8"))
```

Normalize `payload["query"]["pages"]` into `ResourceRecord`-shaped dictionaries. Implement `search_web` with `DDGS().text(cleaned_query, max_results=limit)`. Both functions convert exceptions into `{"error": f"{type(exc).__name__}: {exc}", "query": cleaned_query}` records.

Implement `score_quiz` exactly as the tested deterministic algorithm: normalize MCQ option IDs to uppercase; match required short-answer concepts case-insensitively as substrings; award `points * matched / required`; round points and percentage to two decimals; and return per-question results plus a stable, de-duplicated missed-concept list.

Implement `calculate_progress` with this routing rule:

```python
levels = ["easy", "medium", "hard"]
index = levels.index(current_difficulty)
recent = score_history[-2:]
if score_history and score_history[-1] < 60:
    index = max(0, index - 1)
elif len(recent) == 2 and all(score >= 85 for score in recent):
    index = min(2, index + 1)
```

Return `completion_percentage`, `average_score`, `recent_average`, `weak_areas`, `mastery_status`, and `recommended_difficulty`.

- [ ] **Step 5: Run tools tests and the static Tools stage**

Run the two commands from Step 2.

Expected: all unit tests pass and the verifier prints `PASS: Tools notebook contract`.

- [ ] **Step 6: Commit contracts and tools**

```powershell
git add -- personalized-learning-quest-generator/PersonalizedLearningQuestGenerator.ipynb personalized-learning-quest-generator/tests/notebook_test_support.py personalized-learning-quest-generator/tests/test_notebook_tools.py
git commit -m "feat: add learning state and deterministic tools"
```

---

### Task 3: Specialized agents and curriculum approval

**Files:**
- Modify: `personalized-learning-quest-generator/PersonalizedLearningQuestGenerator.ipynb`
- Create: `personalized-learning-quest-generator/tests/test_notebook_agents.py`
- Test: `personalized-learning-quest-generator/tests/Test-PersonalizedLearningQuestGeneratorNotebook.ps1`

**Interfaces:**
- Consumes: `CurriculumPlan`, `LessonContent`, `QuizAgentResponse`, and the four tools from Task 2.
- Produces: three compiled agents, `extract_requested_lesson_count(request)`, `create_curriculum(state)`, and `review_plan(state)`.

- [ ] **Step 1: Write failing agent and approval tests**

Test that the three agent objects are distinct; `resource_agent` exposes both resource tools; `quiz_agent` exposes `score_quiz`; and curriculum requests return five through seven lessons by default or the explicit three-through-ten count. Use a fake curriculum agent whose `.invoke()` returns this complete plan:

```python
plan = ns["CurriculumPlan"](
    title="SQL Join Quest", subject="SQL", learning_goal="Use SQL joins",
    starting_level="beginner",
    lessons=[
        ns["LessonDefinition"](
            lesson_id=f"lesson-{index}", topic=f"Join topic {index}",
            objective=f"Apply join concept {index}",
            key_concepts=[f"concept-{index}", f"example-{index}"],
        )
        for index in range(1, 6)
    ],
)
fake_agent = FakeAgent({"structured_response": plan})
```

Test the approval node by replacing the namespace's `interrupt` binding:

```python
with patch.dict(ns, {"interrupt": lambda payload: {"decision": "approve"}}):
    command = ns["review_plan"]({"curriculum": plan, "plan_revision_count": 0})
    self.assertEqual(command.goto, "prepare_lesson")

with patch.dict(ns, {"interrupt": lambda payload: {"decision": "revise", "feedback": "Add joins"}}):
    command = ns["review_plan"]({"curriculum": plan, "plan_revision_count": 0})
    self.assertEqual(command.goto, "create_curriculum")
    self.assertEqual(command.update["plan_feedback"], "Add joins")
```

Add cases for blank feedback, a fourth revision request being rejected back to `review_plan`, and `cancel` routing to `END` with `session_status="cancelled"`.

- [ ] **Step 2: Run the agent tests and verify missing-agent failures**

Run:

```powershell
.\.venv\Scripts\python.exe -m unittest personalized-learning-quest-generator/tests/test_notebook_agents.py -v
powershell -NoProfile -ExecutionPolicy Bypass -File .\personalized-learning-quest-generator\tests\Test-PersonalizedLearningQuestGeneratorNotebook.ps1 -Stage Agents
```

Expected: FAIL because agents and nodes are missing.

- [ ] **Step 3: Add prompts, model configuration, and three agents**

Create dedicated prompts that state role boundaries and tool requirements. Configure one `ChatOpenAI(model="gpt-5-nano", reasoning_effort="low", api_key=openai_api_key)` and compile:

```python
curriculum_agent = create_agent(
    model=model, tools=[], system_prompt=CURRICULUM_PROMPT,
    response_format=CurriculumPlan, name="curriculum_agent",
)
resource_agent = create_agent(
    model=model, tools=[search_wikipedia, search_web], system_prompt=RESOURCE_PROMPT,
    response_format=LessonContent, name="resource_agent",
)
quiz_agent = create_agent(
    model=model, tools=[score_quiz], system_prompt=QUIZ_PROMPT,
    response_format=QuizAgentResponse, name="quiz_agent",
)
```

The curriculum prompt requires ordered prerequisites and measurable objectives. The resource prompt requires both tools and defensive-only cybersecurity guidance. The quiz prompt distinguishes `mode="create"` from `mode="grade"`, requires one short-answer item, and forbids changing deterministic tool scores.

- [ ] **Step 4: Implement curriculum creation and plan review**

Use `re.search(r"\b(\d+)\s+(?:lesson|lessons|module|modules)\b", request, re.I)` and accept only 3–10. `create_curriculum` sends request, prior feedback, preferred difficulty, and explicit count to the agent. When a count is explicit, require exactly that many returned lessons; otherwise require five through seven. On validation or agent failure, create five fallback lessons named `Foundations`, `Core Concepts`, `Guided Practice`, `Applied Practice`, and `Review and Next Steps`, prefix each topic with the inferred subject, and record the exception.

`review_plan` calls `interrupt` with `kind="plan_review"`, the public curriculum, revision count, and available actions. Handle only `approve`, `revise`, and `cancel`; require nonblank feedback for revision; cap revision count at three; and return a `Command` to the exact destinations asserted in Step 1.

- [ ] **Step 5: Run agent tests and the Agents stage**

Run the commands from Step 2.

Expected: all tests pass and the static verifier prints `PASS: Agents notebook contract`.

- [ ] **Step 6: Commit the agent layer**

```powershell
git add -- personalized-learning-quest-generator/PersonalizedLearningQuestGenerator.ipynb personalized-learning-quest-generator/tests/test_notebook_agents.py
git commit -m "feat: add learning quest agents and plan review"
```

---

### Task 4: Lesson, quiz, grading, and remediation loop

**Files:**
- Modify: `personalized-learning-quest-generator/PersonalizedLearningQuestGenerator.ipynb`
- Create: `personalized-learning-quest-generator/tests/test_notebook_workflow.py`

**Interfaces:**
- Consumes: approved curriculum, resource and quiz agents, `public_quiz`, `score_quiz`, and `calculate_progress`.
- Produces: `prepare_lesson`, `create_quiz`, `await_answers`, `grade_answers`, `update_progress`, and `complete_quest` nodes.

- [ ] **Step 1: Write failing node-level workflow tests**

Use fake agents that return tool messages and structured responses. Assert:

- `prepare_lesson` calls or falls back to both resource tools, deduplicates URLs, and filters all model citations through the tool-result allow-list;
- `create_quiz` produces 3–5 questions with at least two MCQs and exactly one short answer;
- `await_answers` exposes no answer keys and rejects missing question IDs;
- an 85 percent score completes the current topic and advances;
- a 70 percent score advances without changing difficulty;
- a 45 percent first attempt routes to `prepare_lesson` with `remediation_mode=True`;
- a second score below 60 advances, records the topic in both `weak_areas` and `lessons_needing_review`, and resets the next lesson attempt count;
- the last lesson routes to `complete_quest`.

Use this representative routing assertion:

```python
command = ns["update_progress"]({
    **base_state,
    "grading_result": {"percentage": 45.0, "missed_concepts": ["joins"]},
    "attempt_count": 1,
})
self.assertEqual(command.goto, "prepare_lesson")
self.assertTrue(command.update["remediation_mode"])
self.assertEqual(command.update["attempt_count"], 2)
```

- [ ] **Step 2: Run workflow tests and verify missing-node failures**

Run:

```powershell
.\.venv\Scripts\python.exe -m unittest personalized-learning-quest-generator/tests/test_notebook_workflow.py -v
```

Expected: FAIL naming the first missing lesson-loop node.

- [ ] **Step 3: Implement resource preparation and quiz creation**

`prepare_lesson` sends the lesson definition, difficulty, weak concepts, and remediation flag to `resource_agent`. Count `ToolMessage` records by tool name. For either missing resource tool, call its `.invoke()` directly. Normalize and deduplicate every returned URL, filter `LessonContent.resource_urls`, and store recoverable tool errors.

`create_quiz` invokes `quiz_agent` with `mode="create"`; validate 3–5 unique question IDs, at least two MCQs, exactly one short answer, positive points, MCQ answer membership in options, and nonempty short-answer required concepts. On invalid output, make a deterministic three-question fallback tied to the lesson key concepts.

- [ ] **Step 4: Implement answer interruption and deterministic grading**

`await_answers` interrupts with `kind="lesson_quiz"`, lesson content, allow-listed resources, `public_quiz(current_quiz)`, progress, current difficulty, and attempt number. Normalize a response shaped as `{"answers": {question_id: answer}}`; if IDs are missing, interrupt again with a validation message.

`grade_answers` invokes `quiz_agent` with `mode="grade"` and requires a `score_quiz` `ToolMessage`. Parse the tool result as JSON. If the call is absent, malformed, or disagrees with a fresh deterministic calculation, use `score_quiz.invoke()` as the authoritative result and record a recoverable error. Store model feedback separately from the score.

- [ ] **Step 5: Implement progress routing and completion**

Call `calculate_progress.invoke()` after each grade. If the score is below 60 and `attempt_count < 2`, retain the lesson index, increment the attempt, set remediation mode, merge missed concepts into weak areas, and route to `prepare_lesson`. Otherwise mark the lesson complete, advance the index, reset attempts, and route to the next lesson or `complete_quest`. `complete_quest` returns a summary containing subject, goal, completed topics, scores, average, weak areas, review topics, final difficulty, and completion percentage.

- [ ] **Step 6: Run workflow node tests**

Run the command from Step 2.

Expected: all workflow unit tests pass.

- [ ] **Step 7: Commit the complete lesson loop**

```powershell
git add -- personalized-learning-quest-generator/PersonalizedLearningQuestGenerator.ipynb personalized-learning-quest-generator/tests/test_notebook_workflow.py
git commit -m "feat: add adaptive lesson and quiz loop"
```

---

### Task 5: Graph assembly, public API, and portable persistence

**Files:**
- Modify: `personalized-learning-quest-generator/PersonalizedLearningQuestGenerator.ipynb`
- Create: `personalized-learning-quest-generator/tests/test_notebook_persistence.py`
- Modify: `personalized-learning-quest-generator/tests/test_notebook_workflow.py`
- Test: `personalized-learning-quest-generator/tests/Test-PersonalizedLearningQuestGeneratorNotebook.ps1`

**Interfaces:**
- Consumes: all state fields and graph nodes from Tasks 2–4.
- Produces: `learning_quest_graph`, `execute_workflow(user_request: str)`, `resume_workflow(thread_id, response)`, `export_progress(thread_id)`, and `import_progress(profile_json)`.

- [ ] **Step 1: Add failing graph and persistence tests**

Assert the compiled graph uses a checkpointer and includes nodes `create_curriculum`, `review_plan`, `prepare_lesson`, `create_quiz`, `await_answers`, `grade_answers`, `update_progress`, and `complete_quest`. Patch graph invocation for public-envelope tests and assert statuses map from interruption payload kinds.

Add a round-trip profile test:

```python
profile_json = ns["serialize_profile"](completed_state)
profile = ns["LearningProfile"].model_validate_json(profile_json)
self.assertEqual(profile.schema_version, 1)
self.assertEqual(profile.completed_topics, ["Variables"])
self.assertNotIn("OPENAI_API_KEY", profile_json)
self.assertNotIn("messages", profile_json)
```

Test that `LearningProfile.model_validate_json` rejects schema version 2 through an explicit model validator, `export_progress` rejects an unknown thread, and imported state preserves completed topics and scores while setting `restore_mode=True`.

- [ ] **Step 2: Run graph and persistence tests to verify failure**

Run:

```powershell
.\.venv\Scripts\python.exe -m unittest personalized-learning-quest-generator/tests/test_notebook_workflow.py personalized-learning-quest-generator/tests/test_notebook_persistence.py -v
powershell -NoProfile -ExecutionPolicy Bypass -File .\personalized-learning-quest-generator\tests\Test-PersonalizedLearningQuestGeneratorNotebook.ps1 -Stage Workflow
```

Expected: FAIL because the graph and API helpers do not exist.

- [ ] **Step 3: Assemble and compile the graph**

Add a deterministic entry router that returns `complete_quest` when a restored profile has no lessons remaining, `prepare_lesson` when `restore_mode` is true and an unfinished validated curriculum exists, and `create_curriculum` otherwise. Assemble:

```python
builder = StateGraph(LearningQuestState)
builder.add_node("create_curriculum", create_curriculum)
builder.add_node("review_plan", review_plan)
builder.add_node("prepare_lesson", prepare_lesson)
builder.add_node("create_quiz", create_quiz)
builder.add_node("await_answers", await_answers)
builder.add_node("grade_answers", grade_answers)
builder.add_node("update_progress", update_progress)
builder.add_node("complete_quest", complete_quest)
builder.add_conditional_edges(START, route_entry, ["create_curriculum", "prepare_lesson", "complete_quest"])
builder.add_edge("create_curriculum", "review_plan")
builder.add_edge("prepare_lesson", "create_quiz")
builder.add_edge("create_quiz", "await_answers")
builder.add_edge("await_answers", "grade_answers")
builder.add_edge("grade_answers", "update_progress")
builder.add_edge("complete_quest", END)
checkpointer = InMemorySaver()
learning_quest_graph = builder.compile(checkpointer=checkpointer)
```

`review_plan` and `update_progress` supply their own dynamic `Command(goto=...)` routing, so do not add static outgoing edges for those nodes.

- [ ] **Step 4: Implement execution and resume envelopes**

`execute_workflow` validates one nonblank string, creates `quest-{uuid.uuid4().hex}`, initializes every state field explicitly, invokes the graph, and calls `_result_envelope`. `_result_envelope` maps interrupt payload `kind="plan_review"` to `awaiting_plan_review`, `kind="lesson_quiz"` to `awaiting_answers`, `session_status="cancelled"` to `cancelled`, and a final summary to `completed`.

Implement resume with the exact `Command` call:

```python
def resume_workflow(thread_id: str, response: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(thread_id, str) or not thread_id.strip():
        raise ValueError("thread_id must be a non-empty string.")
    if not isinstance(response, dict):
        raise TypeError("response must be a dictionary.")
    config = {"configurable": {"thread_id": thread_id.strip()}}
    if not learning_quest_graph.get_state(config).values:
        raise KeyError(f"Unknown learning quest thread: {thread_id}")
    result = learning_quest_graph.invoke(Command(resume=response), config=config)
    return _result_envelope(result, thread_id.strip())
```

- [ ] **Step 5: Implement versioned export and import**

`serialize_profile(state)` constructs `LearningProfile` from durable fields only and returns `model_dump_json(indent=2)`. `export_progress` gets the latest checkpoint values and delegates to it. `import_progress(profile_json)` validates the JSON, generates a new thread, converts profile fields into a fully initialized state with `restore_mode=True`, invokes the graph, and returns the normal interruption envelope plus `restored_from_quest_id`.

Do not serialize messages, current answer keys, environment variables, tool traces, or pending interrupts. Regenerate the unfinished lesson and quiz on import.

- [ ] **Step 6: Run graph, persistence, and static Workflow tests**

Run the commands from Step 2.

Expected: all Python tests pass and the verifier prints `PASS: Workflow notebook contract`.

- [ ] **Step 7: Commit graph and persistence**

```powershell
git add -- personalized-learning-quest-generator/PersonalizedLearningQuestGenerator.ipynb personalized-learning-quest-generator/tests/test_notebook_workflow.py personalized-learning-quest-generator/tests/test_notebook_persistence.py
git commit -m "feat: add resumable graph and progress persistence"
```

---

### Task 6: Interactive demonstration and five executable scenarios

**Files:**
- Modify: `personalized-learning-quest-generator/PersonalizedLearningQuestGenerator.ipynb`
- Test: `personalized-learning-quest-generator/tests/Test-PersonalizedLearningQuestGeneratorNotebook.ps1`

**Interfaces:**
- Consumes: the public API and rendering helpers from Task 5.
- Produces: a learner-operated example, `build_demo_answers`, `run_test_case`, `TEST_CASES`, five executable scenario results, and an aggregate summary.

- [ ] **Step 1: Extend the Complete-stage verifier and verify failure**

Require these exact requests and demonstrations:

```powershell
foreach ($request in @(
    "Teach me Python basics so I can write my first script.",
    "Help me master SQL joins for analytics work.",
    "Teach me defensive cybersecurity fundamentals.",
    "Improve my English grammar, especially articles.",
    "Teach me machine-learning classification; I already know Python."
)) {
    Assert-True ($allSource.Contains($request)) "Missing test request: $request"
}
foreach ($marker in @("build_demo_answers", "export_progress(", "import_progress(", '"decision": "approve"', '"decision": "revise"')) {
    Assert-True ($allSource.Contains($marker)) "Missing demonstration marker: $marker"
}
```

Run the Complete stage and expect the first missing request failure.

- [ ] **Step 2: Add the learner-operated example**

Add markdown explaining that the next cells make live OpenAI, Wikipedia, and DuckDuckGo calls. Add unexecuted cells that start one quest, display the plan interruption, show separate approval and revision payloads, submit answers, export progress, and import progress. Use a `RUN_INTERACTIVE_DEMO = True` guard so a learner can disable calls before running all cells.

- [ ] **Step 3: Add deterministic scenario helpers**

`build_demo_answers(thread_id, performance)` reads the private quiz from `learning_quest_graph.get_state(config).values` only for demonstration tests. For `strong`, answer every item correctly; for `partial`, deliberately miss one MCQ; for `weak`, miss every MCQ and omit short-answer concepts. `run_test_case` starts a request, optionally revises the plan once, approves it, submits generated answers until completion or a maximum of 20 interruptions, and asserts monotonic progress and score bounds.

- [ ] **Step 4: Add the five scenarios**

Use:

```python
TEST_CASES = [
    {"request": "Teach me Python basics so I can write my first script.", "plan_decision": "approve", "performance": "strong"},
    {"request": "Help me master SQL joins for analytics work.", "plan_decision": "revise", "feedback": "Add more practice comparing INNER and LEFT JOIN.", "performance": "partial"},
    {"request": "Teach me defensive cybersecurity fundamentals.", "plan_decision": "approve", "performance": "weak_then_strong"},
    {"request": "Improve my English grammar, especially articles.", "plan_decision": "approve", "performance": "partial"},
    {"request": "Teach me machine-learning classification; I already know Python.", "plan_decision": "approve", "performance": "strong", "restore_after_first_lesson": True},
]
```

Run the scenarios through a guarded list comprehension and render subject, completed lessons, average score, final difficulty, weak areas, restoration flag, and status.

- [ ] **Step 5: Run the Complete static verifier**

Run:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\personalized-learning-quest-generator\tests\Test-PersonalizedLearningQuestGeneratorNotebook.ps1 -Stage Complete
```

Expected: `PASS: Complete notebook contract`.

- [ ] **Step 6: Commit examples and scenarios**

```powershell
git add -- personalized-learning-quest-generator/PersonalizedLearningQuestGenerator.ipynb personalized-learning-quest-generator/tests/Test-PersonalizedLearningQuestGeneratorNotebook.ps1
git commit -m "feat: demonstrate five adaptive learning quests"
```

---

### Task 7: Final verification and submission hygiene

**Files:**
- Verify: `personalized-learning-quest-generator/PersonalizedLearningQuestGenerator.ipynb`
- Verify: `personalized-learning-quest-generator/tests/`
- Verify unchanged: `viral-fact-checker/ViralFactChecker.ipynb`
- Verify unchanged: `Base_Notebook.ipynb`

**Interfaces:**
- Consumes: all completed deliverables.
- Produces: reproducible verification evidence and a clean Colab handoff.

- [ ] **Step 1: Run every static contract stage from a clean PowerShell process**

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\personalized-learning-quest-generator\tests\Test-PersonalizedLearningQuestGeneratorNotebook.ps1 -Stage Bootstrap
powershell -NoProfile -ExecutionPolicy Bypass -File .\personalized-learning-quest-generator\tests\Test-PersonalizedLearningQuestGeneratorNotebook.ps1 -Stage Tools
powershell -NoProfile -ExecutionPolicy Bypass -File .\personalized-learning-quest-generator\tests\Test-PersonalizedLearningQuestGeneratorNotebook.ps1 -Stage Agents
powershell -NoProfile -ExecutionPolicy Bypass -File .\personalized-learning-quest-generator\tests\Test-PersonalizedLearningQuestGeneratorNotebook.ps1 -Stage Workflow
powershell -NoProfile -ExecutionPolicy Bypass -File .\personalized-learning-quest-generator\tests\Test-PersonalizedLearningQuestGeneratorNotebook.ps1 -Stage Complete
```

Expected: five PASS lines.

- [ ] **Step 2: Run the complete Python suite**

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s personalized-learning-quest-generator/tests -p "test_*.py" -v
```

Expected: every bootstrap, tool, agent, workflow, and persistence test passes without a live OpenAI call.

- [ ] **Step 3: Validate notebook syntax independently**

Parse the notebook, concatenate code cells except the cell beginning with `!pip install`, and write the source to `$env:TEMP\personalized_learning_quest_notebook.py`. Run:

```powershell
.\.venv\Scripts\python.exe -m py_compile "$env:TEMP\personalized_learning_quest_notebook.py"
Remove-Item -LiteralPath "$env:TEMP\personalized_learning_quest_notebook.py"
```

Expected: exit code 0.

- [ ] **Step 4: Verify security, JSON hygiene, and immutable references**

```powershell
Select-String -Path .\personalized-learning-quest-generator\PersonalizedLearningQuestGenerator.ipynb -Pattern 'sk-[A-Za-z0-9_-]{16,}|LANGSMITH' -CaseSensitive:$false
git hash-object .\viral-fact-checker\ViralFactChecker.ipynb
git diff --exit-code -- .\viral-fact-checker .\Base_Notebook.ipynb
git status --short
```

Expected: no secret or LangSmith match; fact-checker hash `52ec630cf56d9f5bf8268b394d2f56a7b24d257f`; no diff under protected references. The status may still show pre-existing unrelated user changes, which must not be staged.

- [ ] **Step 5: Review notebook presentation**

Open the parsed cell summary and confirm the notebook begins with the two consolidated setup cells, explains the scenario before definitions, presents tools and agents in dependency order, keeps every code cell unexecuted, and ends with the five-scenario summary. Confirm learner-facing quiz payloads contain no answer keys.

- [ ] **Step 6: Commit any verification-only corrections**

If verification required a correction, rerun Steps 1–5, then commit only project files:

```powershell
git add -- personalized-learning-quest-generator/PersonalizedLearningQuestGenerator.ipynb personalized-learning-quest-generator/tests
git commit -m "test: verify learning quest notebook submission"
```

If verification required no correction, do not create an empty commit.
