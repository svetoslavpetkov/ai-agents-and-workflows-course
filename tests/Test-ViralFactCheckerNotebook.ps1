param(
    [ValidateSet("Foundation", "Workflow", "Complete")]
    [string]$Stage = "Complete"
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$basePath = Join-Path $root "Base_Notebook.ipynb"
$targetPath = Join-Path $root "ViralFactChecker.ipynb"
$expectedBaseHash = "7F273BFBC457971CE5360536F96DA28A2D2C4F07BF494A3B1C00EA4D81789880"

function Assert-True([bool]$Condition, [string]$Message) {
    if (-not $Condition) {
        throw "ASSERTION FAILED: $Message"
    }
}

Assert-True (Test-Path -LiteralPath $targetPath) "ViralFactChecker.ipynb must exist"
Assert-True ((Get-FileHash -Algorithm SHA256 -LiteralPath $basePath).Hash -eq $expectedBaseHash) "Base_Notebook.ipynb changed"

$base = Get-Content -Raw -Encoding UTF8 -LiteralPath $basePath | ConvertFrom-Json
$targetRaw = Get-Content -Raw -Encoding UTF8 -LiteralPath $targetPath
$target = $targetRaw | ConvertFrom-Json

$baseCell1 = $base.cells[0].source -join ""
$targetCell1 = $target.cells[0].source -join ""
Assert-True ($baseCell1 -ceq $targetCell1) "Cell 1 must match the base source exactly"

$remove = @(
    'from langsmith import Client as LangSmithClient',
    'os.environ["LANGSMITH_TRACING"] = "true"',
    'os.environ["LANGSMITH_API_KEY"] = get_secret("LANGSMITH_API_KEY")',
    'os.environ["LANGSMITH_PROJECT"] = "Travel Consultant"'
)
$expectedCell2Lines = @(
    $base.cells[1].source | Where-Object {
        ($_.TrimEnd([char[]]"`r`n")) -notin $remove
    }
)
$expectedCell2 = $expectedCell2Lines -join ""
$actualCell2 = $target.cells[1].source -join ""
Assert-True ($expectedCell2 -ceq $actualCell2) "Cell 2 may differ only by LangSmith removals"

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
        "Water always boils at exactly 100°C.",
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
