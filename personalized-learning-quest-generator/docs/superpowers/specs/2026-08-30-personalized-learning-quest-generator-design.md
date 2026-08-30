# Personalized Learning Quest Generator Design

## Purpose

Create `personalized-learning-quest-generator/PersonalizedLearningQuestGenerator.ipynb`, a Google Colab-ready notebook that delivers a complete, resumable learning session. A learner provides a subject and goal in natural language. The workflow creates a curriculum, pauses for plan approval, teaches each approved lesson with cited resources, quizzes the learner, grades the answers, adapts difficulty, provides remediation when needed, and produces a final progress summary.

The project follows the structure and implementation style of `viral-fact-checker`: one self-contained submission notebook, an explicit outer LangGraph, distinct LangChain agents, typed shared state, checkpoint-backed interruptions, project-local tests, and project-local design and implementation documents.

## Scope and Success Criteria

The notebook supports general educational subjects, including Python basics, SQL, cybersecurity, English grammar, and machine learning. A default curriculum contains five to seven manageable lessons. An explicit lesson count in the learner's request may override that default, within a safe range of three to ten lessons.

A successful session demonstrates all of the following:

- three distinct agents with dedicated prompts, responsibilities, and structured outputs;
- four visible tools: Wikipedia search, public web search, deterministic quiz scoring, and progress calculation;
- plan approval or revision before teaching begins;
- mixed multiple-choice and short-answer quizzes;
- difficulty adjustment and focused remediation based on scores;
- checkpointed continuation through multiple lessons;
- versioned JSON export and import across Colab runtime restarts;
- five executable subject scenarios covering approval, revision, grading, remediation, adaptation, and restoration;
- no embedded credentials and no dependency on LangSmith or a paid search API.

## Notebook Bootstrap Contract

The first two cells are adapted directly from `../viral-fact-checker/ViralFactChecker.ipynb` and remain the only setup cells.

1. Cell 1 contains every required `pip install` command. It installs LangChain, LangGraph, the OpenAI integration, DuckDuckGo search, and local environment support.
2. Cell 2 contains every Python import used anywhere in the notebook, along with Colab Secrets loading, the local `.env` fallback, and shared display helpers.

No later cell may contain a shell installation command, `import` statement, or `from ... import ...` statement. Automated tests enforce this contract. `OPENAI_API_KEY` is read from Google Colab Secrets with a local `.env` fallback. The notebook contains no LangSmith integration.

## Architecture

The application uses an explicit outer `StateGraph` for predictable routing. Model-driven work occurs inside three genuine, separate `create_agent` instances.

### Curriculum Agent

The Curriculum Agent interprets the subject, learning goal, experience signals, constraints, and revision feedback. It returns a structured curriculum with a title, inferred starting level, measurable objective, and ordered lessons. Each lesson includes a topic, learning objective, key concepts, and prerequisite relationship.

This agent does not control routing. The outer graph validates the curriculum length and ordering before presenting it to the learner.

### Resource Agent

The Resource Agent receives the current lesson, learner profile, difficulty, and weak areas. It must call both `search_wikipedia` and `search_web`, then returns a concise explanation, examples, practice guidance, and an allow-listed set of cited resources. During remediation it focuses on concepts missed in the previous attempt.

### Quiz Agent

The Quiz Agent creates a mixed quiz for the current lesson and difficulty. Each quiz contains mostly multiple-choice questions and one short-answer question. When answers are submitted, the agent must call `score_quiz`, use its per-question results, and return learner-facing feedback, weak concepts, and an adaptation recommendation. Correct answers and short-answer scoring concepts are never included in learner-facing interruption payloads before submission.

### Deterministic Orchestration Nodes

Graph nodes own input validation, plan approval, lesson sequencing, retry limits, progress updates, persistence, and completion. This keeps lifecycle decisions testable and prevents an agent from bypassing the human approval gate or advancing lessons incorrectly.

## Graph Lifecycle

The graph follows this lifecycle:

1. Validate and normalize `user_request`.
2. Ask the Curriculum Agent to create a five-to-seven lesson plan, unless the request explicitly asks for three to ten lessons.
3. Interrupt for human plan review.
4. Route approval to the first lesson or route revision feedback back to the Curriculum Agent. Plan revisions are capped at three; after that the learner may approve or cancel.
5. Ask the Resource Agent to research and prepare the current lesson.
6. Ask the Quiz Agent to create a mixed quiz.
7. Interrupt with the lesson, resources, progress, and answer form.
8. Resume with submitted answers and ask the Quiz Agent to grade them through `score_quiz`.
9. Call `calculate_progress` and route according to the score.
10. Generate focused remediation and a retry for a score below 60 percent.
11. Advance after a passing score or after two unsuccessful attempts, recording an exhausted lesson as a weak topic needing review.
12. Repeat until all lessons are complete, then produce a final quest summary.

Difficulty has three bounded values: `easy`, `medium`, and `hard`. A score of at least 80 percent passes and may raise difficulty after repeated strong performance. A score from 60 through 79 percent passes without increasing difficulty. A score below 60 percent lowers difficulty and triggers remediation. Difficulty never changes by more than one level after a single quiz.

## Tools

### `search_wikipedia(topic)`

Uses the public Wikipedia API without a separate credential. It returns normalized records containing title, URL, extract, and query. Missing pages, disambiguation, timeouts, and transport errors become structured error results.

### `search_web(query)`

Uses key-free DuckDuckGo search through `ddgs`. It returns normalized titles, URLs, snippets, queries, and result positions. Search errors are isolated so a Wikipedia result can still support a lesson when public web search is temporarily unavailable, and vice versa.

### `score_quiz(quiz, answers)`

Grades multiple-choice answers by exact normalized option identifier. It grades a short answer against question-specific required concepts using transparent, case-insensitive concept matching and awards partial credit proportionally. The result includes total points, percentage, per-question correctness, explanations, and missed concepts. The model may explain this deterministic result but may not alter the score.

### `calculate_progress(completed_topics, total_lessons, score_history, weak_areas, current_difficulty)`

Returns completion percentage, average and recent score trends, normalized weak areas, mastery status, and a bounded difficulty recommendation. The graph calls this tool after every graded attempt so progress updates are visible and reproducible.

## State and Structured Contracts

`LearningQuestState` is a `TypedDict` containing:

- LangGraph message history;
- quest and thread identifiers;
- original request, subject, goal, and inferred starting level;
- curriculum, plan version, approval decision, and plan feedback;
- current lesson index, lesson content, resources, and resource cache;
- current quiz, submitted answers, grading result, and attempt count;
- completed topics, score history, weak areas, and lessons needing review;
- preferred and current difficulty;
- progress percentage and mastery summary;
- recoverable errors and final quest summary;
- restoration metadata and export schema version.

Pydantic models constrain curriculum plans, lesson definitions, resource records, lesson content, quiz questions, quiz packages, grading results, progress reports, and exported learner profiles. Graph nodes reject or safely normalize invalid values before writing them into shared state.

## Human-in-the-Loop Interaction

The required entry point keeps the exact assignment signature:

```python
execute_workflow(user_request: str)
```

It creates an internal thread ID, invokes the graph, and returns an envelope with `status: "awaiting_plan_review"`, the plan review payload, revision metadata, and an agent trace.

The companion API is:

```python
resume_workflow(thread_id: str, response: dict[str, Any])
```

At plan review, `response` contains either an approval decision or a revision decision with feedback. At a lesson interruption, it contains answers keyed by question ID. The returned envelope has one of these statuses:

- `awaiting_plan_review`;
- `awaiting_answers`;
- `completed`;
- `cancelled`.

The notebook includes display helpers that render plans, lessons, resources, quizzes, grading feedback, progress, and final summaries clearly in Colab. Saved notebook cells remain unexecuted and contain no stored output.

## Memory and Portable Restoration

An `InMemorySaver` checkpointer retains exact graph state and pending interruptions during one Colab runtime. Each workflow invocation uses a generated thread ID so concurrent quests remain isolated.

`export_progress(thread_id)` reads the latest checkpoint and returns versioned JSON containing the curriculum, current position, completed topics, score history, weak areas, lessons needing review, and difficulty preferences. It excludes API keys, raw secrets, and implementation-only message objects.

`import_progress(profile_json)` validates the schema version and all structured fields, creates a new thread, restores durable learning progress, and regenerates the unfinished lesson and quiz. It does not attempt to recreate an expired in-memory interrupt exactly. Completed lessons and historical results remain unchanged.

## Error Handling and Safety

- Blank requests, unknown thread IDs, malformed resume payloads, invalid answers, and incompatible profile versions produce clear validation errors.
- Structured agent output is validated before it reaches shared state.
- Resource URLs are normalized, deduplicated, and allow-listed from tool output. Agents cannot introduce unreturned citations.
- If an agent omits a required tool call, the node performs the deterministic tool call itself and records a recoverable error.
- If one resource provider fails, the lesson proceeds with available sources and an explicit limitation. If both fail, the lesson may use model-generated explanation but labels the lack of external resources.
- Quiz scoring and progress calculation always have deterministic fallbacks and cannot be overridden by model prose.
- Plan revision and remediation limits prevent infinite routing loops.
- Cybersecurity lessons remain educational and defensive; generated resources and exercises must not instruct the learner to compromise real systems.
- Unexpected model, tool, or transport failures are recorded in state when recovery is possible. Unrecoverable setup failures, such as a missing OpenAI key, stop with actionable guidance.

## Notebook Organization

1. Consolidated installation cell adapted from the fact-checker.
2. Consolidated import, secret-loading, and display-helper cell adapted from the fact-checker.
3. Scenario and architecture explanation.
4. Constants, Pydantic models, and `LearningQuestState`.
5. Four tools.
6. Agent prompts, model configuration, and three compiled agents.
7. Curriculum creation and plan-review nodes.
8. Resource, lesson, quiz, grading, remediation, and progress nodes.
9. Graph assembly, routing, checkpointer, and compilation.
10. Execution, resume, export, import, and rendering helpers.
11. Interactive approval and multi-lesson example.
12. Five executable learning scenarios and an aggregate summary.

## Test Strategy

### Static Notebook Contract

A PowerShell verifier parses the notebook and checks nbformat 4.5, stable cell IDs, the exact core function signature, required agents, tools, graph nodes, interrupts, routing markers, and five scenarios. It rejects saved execution counts, outputs, LangSmith references, embedded API keys, imports after cell 2, and installation commands after cell 1. It also verifies that the reference `ViralFactChecker.ipynb` remains unchanged.

### Python Unit Tests

Python tests load selected notebook cells in a controlled namespace and replace live agents and search clients with fakes. They verify:

- three distinct compiled agents and their assigned tools;
- valid default and explicit curriculum sizes;
- approval, revision, revision limit, and cancellation;
- Wikipedia and web-search use and URL allow-listing;
- exact multiple-choice and partial short-answer scoring;
- difficulty boundaries and one-level adjustment;
- remediation and two-attempt limits;
- progress calculations and lesson advancement;
- final completion summaries;
- JSON export/import round trips and invalid-version rejection;
- secret loading through a temporary local `.env` file.

### Five Executable Notebook Scenarios

1. Python basics: approve the plan and demonstrate strong scores with a difficulty increase.
2. SQL joins: request a plan revision before approval, then complete the revised path.
3. Cybersecurity fundamentals: submit a weak attempt and demonstrate remediation.
4. English grammar: demonstrate mixed multiple-choice and short-answer grading.
5. Machine-learning classification: export progress, import it into a new thread, and continue.

The live scenarios validate workflow invariants rather than fixed model wording. They assert interruption statuses, allowed difficulty values, bounded lesson counts, score ranges, progress monotonicity, and successful completion or restoration.

## Deliverables

The `personalized-learning-quest-generator` folder contains:

- `PersonalizedLearningQuestGenerator.ipynb`;
- `tests/Test-PersonalizedLearningQuestGeneratorNotebook.ps1`;
- Python notebook bootstrap, agent, tool, workflow, and persistence tests;
- `docs/superpowers/specs/2026-08-30-personalized-learning-quest-generator-design.md`;
- a detailed implementation plan created after this design is reviewed and approved.

The workspace-level `Base_Notebook.ipynb`, the `viral-fact-checker` project, and unrelated user files remain unchanged.
