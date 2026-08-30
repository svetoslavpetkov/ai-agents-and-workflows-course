# Viral Claim Fact-Checker Design

## Purpose

Create `viral-fact-checker/ViralFactChecker.ipynb`, a Google Colab notebook that demonstrates a stateful, sequential multi-agent fact-checking workflow with LangGraph and LangChain. The workflow accepts a viral claim, gathers live web evidence, assesses the evidence, pauses for human review, and produces a cited final report.

The read-only `../Base_Notebook.ipynb` template must not be modified. Its first two cells are the starting point for the new notebook's setup, but the setup is consolidated so every dependency is installed before cell 2 imports it. LangSmith imports, environment setup, datasets, and evaluations are removed because no LangSmith API key is available. OpenAI authentication continues to use Colab Secrets through `OPENAI_API_KEY`, with a working local `.env` fallback.

## Scope

The fact-checker supports general internet claims across science, technology, health, history, and other domains. A domain-classification step adapts search queries and evidence expectations to the subject. Higher-risk health, legal, financial, and safety reports include a caution that the output is informational rather than professional advice.

The notebook uses live, key-free DuckDuckGo search. It does not require Tavily or LangSmith credentials.

## Sequential Graph Architecture

The workflow is an explicit LangGraph `StateGraph`:

1. Receive and normalize the user's claim.
2. Classify its domain and generate focused search queries.
3. Send the claim and queries to the Research Agent.
4. Send collected evidence to the Verification Agent.
5. Interrupt execution for human review.
6. Route approval to the Report Agent.
7. Route revision feedback back to the Research Agent, with a maximum of two revision cycles.
8. Return the final structured report.

An `InMemorySaver` checkpointer preserves graph progress and enables continuation with `Command(resume=...)` after an interruption.

## Components

### Domain Classifier

Identifies the claim's primary domain and produces focused, domain-appropriate search queries. This is a graph node that uses the language model but does not independently issue external searches.

### Research Agent

This is a genuine LangChain `create_agent` instance with its own system prompt, structured response contract, and `search_web` tool. It must call the tool at least three times, then normalize the returned records, remove duplicate URLs, and separate potentially supporting and contradicting evidence. Revision feedback is incorporated into the next set of searches.

### Verification Agent

This is a second, independent LangChain `create_agent` instance with its own system prompt, structured response contract, and `assess_source_credibility` tool. It must call the tool for every collected source, compare the evidence, identify conflicts and limitations, and propose a verdict with reasoning and confidence. Credibility scores guide source assessment but never determine the truth of a claim automatically.

### Human Review Node

Uses LangGraph's `interrupt()` to display the proposed verdict, reasoning, and evidence. The review response is either approval or revision feedback. Approval continues to the Report Agent; revision returns to research. After two revisions, the workflow asks for final approval without allowing another research loop.

### Report Agent

Produces the final report after approval as a structured model step. It must not fabricate sources and may only cite URLs present in the graph state.

## Tools

### `search_web(query)`

Uses a key-free DuckDuckGo client and returns structured results containing title, URL, snippet, query, and result position. Search errors are captured per query so one failure does not stop the workflow.

### `assess_source_credibility(source)`

Uses transparent Python rules to return credibility indicators based on URL validity, domain type, recognized institutional domains, HTTPS usage, title/snippet availability, and obvious low-quality signals. Its output includes reasons, not only a numeric score.

Both tools are wrapped as LangChain tools and their successful use is visible in the notebook output.

## Shared State

`FactCheckState` stores:

- LangGraph message history
- original and normalized claim
- detected domain
- search queries
- evidence records
- credibility assessments
- proposed verdict
- confidence and reasoning
- supporting and contradicting evidence
- human decision and feedback
- revision count
- recoverable errors
- final report

The allowed verdicts are `Supported`, `Mostly Supported`, `Unclear`, `Mostly Refuted`, and `Refuted`.

## Core Function and Interaction

`execute_workflow(user_request: str)` has exactly the one parameter required by the assignment. It validates the input, generates a thread identifier internally, initializes the graph state, and invokes the compiled graph. It returns a structured result indicating either:

- `status: "awaiting_review"` with the interruption payload and thread configuration, or
- `status: "completed"` with the final report.

A companion resume helper accepts the saved thread configuration and a human decision. The notebook demonstrates both approval and revision through `Command(resume=...)`.

## Reliability and Safety

- Missing `OPENAI_API_KEY` produces a clear setup error.
- Empty or failed searches generate alternative queries when possible.
- Duplicate results are removed by normalized URL.
- Insufficient or conflicting evidence produces `Unclear`.
- Every conclusion references evidence URLs stored in state.
- High-risk domains receive an informational-use caution.
- Revision cycles are capped at two.
- Unexpected structured agent output becomes a readable state error rather than an unhandled notebook failure.
- Individual query or source failures do not terminate the entire workflow.

## Final Report

The report includes:

- original claim
- detected domain
- verdict
- confidence level
- concise explanation
- supporting evidence
- contradicting evidence
- clickable source URLs
- limitations and cautions
- incorporated human feedback, when provided

## Notebook Organization

1. Consolidated installation cell for LangChain, the key-free search client, and local `.env` support.
2. Consolidated imports and secret-loading cell containing every name required during bootstrap.
3. Markdown scenario and architecture explanation.
4. State and evidence model definitions.
5. Search and credibility tools.
6. Agent prompts and node functions.
7. Graph assembly, memory, routing, and compilation.
8. Core execution and resume helpers.
9. Interactive approval example.
10. Five executable test scenarios.

## Test Scenarios

The notebook executes five different initial claims:

1. "The Great Wall of China is visible from the Moon."
2. "Lightning never strikes the same place twice."
3. "Water always boils at exactly 100°C."
4. "Eating carrots gives people exceptional night vision."
5. "Python was created by Guido van Rossum."

The test harness demonstrates immediate approval and feedback-driven revision. Each test verifies that the graph interrupts for review, resumes successfully, produces an allowed verdict, and includes source URLs. Because live search and model responses are non-deterministic, tests validate workflow invariants instead of requiring a specific verdict.

## Deliverables and Constraints

- Keep `ViralFactChecker.ipynb` in the dedicated `viral-fact-checker` project directory.
- Do not modify the workspace-level `Base_Notebook.ipynb` template.
- Keep all credentials in Colab Secrets or environment variables.
- Do not include LangSmith integration.
- Include all required `pip install` commands in the notebook.
- Ensure the notebook is valid `nbformat` JSON and suitable for sequential execution in Google Colab.
