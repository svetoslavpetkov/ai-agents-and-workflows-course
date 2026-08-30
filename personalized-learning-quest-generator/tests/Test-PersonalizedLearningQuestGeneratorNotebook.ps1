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
    Complete = @("def export_progress", "def import_progress")
}
$orderedStages = @("Tools", "Agents", "Workflow", "Complete")
foreach ($requiredStage in $orderedStages) {
    if ($orderedStages.IndexOf($requiredStage) -le $orderedStages.IndexOf($Stage)) {
        foreach ($marker in $markers[$requiredStage]) {
            Assert-True ($allSource.Contains($marker)) "Missing $requiredStage marker: $marker"
        }
    }
}

if ($Stage -eq "Complete") {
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
    $scenarioCell = @($target.cells | Where-Object { $_.id -eq "scenario-results" })
    Assert-True ($scenarioCell.Count -eq 1) "Missing scenario results cell"
    $scenarioSource = $scenarioCell[0].source -join ""
    foreach ($scenario in @(
        '{"request": "Teach me Python basics so I can write my first script.", "plan_decision": "approve", "performance": "strong"}',
        '{"request": "Help me master SQL joins for analytics work.", "plan_decision": "revise", "feedback": "Add more practice comparing INNER and LEFT JOIN.", "performance": "partial"}',
        '{"request": "Teach me defensive cybersecurity fundamentals.", "plan_decision": "approve", "performance": "weak_then_strong"}',
        '{"request": "Improve my English grammar, especially articles.", "plan_decision": "approve", "performance": "partial"}',
        '{"request": "Teach me machine-learning classification; I already know Python.", "plan_decision": "approve", "performance": "strong", "restore_after_first_lesson": True}'
    )) {
        Assert-True ($scenarioSource.Contains($scenario)) "Missing exact scenario mapping: $scenario"
    }
    Assert-True ($allSource.Contains("INTERACTIVE_PLAN_DECISION")) "Missing interactive plan selection"
}

Write-Host "PASS: $Stage notebook contract"
