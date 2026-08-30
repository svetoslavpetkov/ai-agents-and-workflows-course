param(
    [ValidateSet("Foundation", "Workflow", "Complete")]
    [string]$Stage = "Complete"
)

$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot
$workspaceRoot = Split-Path -Parent $projectRoot
$basePath = Join-Path $workspaceRoot "Base_Notebook.ipynb"
$targetPath = Join-Path $projectRoot "ViralFactChecker.ipynb"
$expectedBaseGitHash = "2489462bebb6c4f2cf779504f961534673f4559c"

function Assert-True([bool]$Condition, [string]$Message) {
    if (-not $Condition) {
        throw "ASSERTION FAILED: $Message"
    }
}

Assert-True ((git -C $workspaceRoot hash-object $basePath) -eq $expectedBaseGitHash) "Base_Notebook.ipynb changed"

Assert-True (Test-Path -LiteralPath $targetPath) "ViralFactChecker.ipynb must exist"
$targetRaw = Get-Content -Raw -Encoding UTF8 -LiteralPath $targetPath
$target = $targetRaw | ConvertFrom-Json

$targetCell1 = $target.cells[0].source -join ""
Assert-True ($targetCell1 -ceq '!pip install -q langchain langchain-openai ddgs python-dotenv') "Cell 1 must install every dependency before imports"

$actualCell2 = $target.cells[1].source -join ""
foreach ($requiredImport in @(
    'from pathlib import Path',
    'from dotenv import load_dotenv',
    'from ddgs import DDGS',
    'from langgraph.graph import END, START, StateGraph'
)) {
    Assert-True ($actualCell2.Contains($requiredImport)) "Cell 2 missing bootstrap import: $requiredImport"
}
$cellIds = @($target.cells | ForEach-Object { $_.id })
Assert-True ($cellIds -notcontains 'install-search') "The redundant search-install cell must be removed"
Assert-True ($cellIds -notcontains 'factcheck-imports') "The redundant imports cell must be removed"

Assert-True ($target.nbformat -eq 4 -and $target.nbformat_minor -eq 5) "Notebook must use nbformat 4.5"
Assert-True ($targetRaw -notmatch '(?i)langsmith') "Notebook must not contain LangSmith"
Assert-True (@($target.cells | Where-Object { $_.cell_type -eq "code" -and $_.execution_count -ne $null }).Count -eq 0) "Code cells must be unexecuted"
Assert-True (@($target.cells | Where-Object { $_.cell_type -eq "code" -and @($_.outputs).Count -ne 0 }).Count -eq 0) "Code cells must not contain saved output"

$allSource = ($target.cells | ForEach-Object { $_.source -join "" }) -join "`n"

if ($Stage -in @("Workflow", "Complete")) {
    foreach ($required in @(
        "class FactCheckState",
        "def search_web",
        "def assess_source_credibility",
        "research_agent = create_agent(",
        "verification_agent = create_agent(",
        "research_agent.invoke",
        "verification_agent.invoke",
        "def classify_claim",
        "def research_claim",
        "def verify_claim",
        "def human_review",
        "def write_report",
        "StateGraph(FactCheckState)",
        "InMemorySaver()",
        "interrupt(",
        "Command(resume=",
        "def execute_workflow(user_request: str)"
    )) {
        Assert-True ($allSource.Contains($required)) "Missing workflow marker: $required"
    }
    Assert-True (([regex]::Matches($allSource, '(?m)^@tool\s*$')).Count -ge 2) "At least two tools are required"
}

if ($Stage -eq "Complete") {
    foreach ($claim in @(
        "The Great Wall of China is visible from the Moon.",
        "Lightning never strikes the same place twice.",
        "Water always boils at exactly 100$([char]0x00B0)C.",
        "Eating carrots gives people exceptional night vision.",
        "Python was created by Guido van Rossum."
    )) {
        Assert-True ($allSource.Contains($claim)) "Missing test claim: $claim"
    }
    Assert-True ($allSource.Contains('"decision": "approve"')) "Approval path must be demonstrated"
    Assert-True ($allSource.Contains('"decision": "revise"')) "Revision path must be demonstrated"
    Assert-True ($allSource.Contains("ALLOWED_VERDICTS")) "Verdict validation must be present"
    Assert-True ($allSource.Contains("source_urls")) "Source URL validation must be present"
}

Write-Host "PASS: $Stage notebook contract"
