# Run this script AFTER: notebooklm login
# It adds all options + investing resources to your Stock Strategies notebook

$env:PYTHONUTF8 = "1"
$NLM = "C:\Users\raghu\AppData\Local\Programs\Python\Python312\Scripts\notebooklm.exe"
$NB  = "b0ac938c-1696-481c-9ad1-96b4cc5ac793"

$sources = @(
    # Text files (local)
    "C:\Users\raghu\Downloads\code\ui\notebooklmdemo\options_reference.txt",

    # Wikipedia: Options strategies & Greeks
    "https://en.wikipedia.org/wiki/Option_(finance)",
    "https://en.wikipedia.org/wiki/Options_strategy",
    "https://en.wikipedia.org/wiki/Greeks_(finance)",
    "https://en.wikipedia.org/wiki/Implied_volatility",
    "https://en.wikipedia.org/wiki/Black%E2%80%93Scholes_model",
    "https://en.wikipedia.org/wiki/Iron_condor",
    "https://en.wikipedia.org/wiki/Bull_spread",
    "https://en.wikipedia.org/wiki/Bear_spread",
    "https://en.wikipedia.org/wiki/Butterfly_spread_(options)",
    "https://en.wikipedia.org/wiki/Straddle",
    "https://en.wikipedia.org/wiki/Strangle_(options)",
    "https://en.wikipedia.org/wiki/Covered_call",
    "https://en.wikipedia.org/wiki/Protective_put",
    "https://en.wikipedia.org/wiki/Put%E2%80%93call_parity",
    "https://en.wikipedia.org/wiki/Volatility_smile",
    "https://en.wikipedia.org/wiki/VIX",

    # Wikipedia: Investing fundamentals
    "https://en.wikipedia.org/wiki/Value_investing",
    "https://en.wikipedia.org/wiki/Dollar_cost_averaging",
    "https://en.wikipedia.org/wiki/Index_fund",
    "https://en.wikipedia.org/wiki/Dividend",
    "https://en.wikipedia.org/wiki/Asset_allocation",
    "https://en.wikipedia.org/wiki/Modern_portfolio_theory",
    "https://en.wikipedia.org/wiki/Risk_management"
)

$total = $sources.Count
$i = 0
foreach ($src in $sources) {
    $i++
    Write-Host "[$i/$total] Adding: $src"
    & $NLM source add -n $NB $src
    Start-Sleep -Seconds 2
}

Write-Host ""
Write-Host "All $total sources added to NotebookLM notebook $NB"
Write-Host "Open the Research tab in the app to query them."
