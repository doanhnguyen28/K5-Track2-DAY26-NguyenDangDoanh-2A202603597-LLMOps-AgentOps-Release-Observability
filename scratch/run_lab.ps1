# Chạy lần lượt các bước CP2 -> CP5 + bonus CÓ TRACE (không dùng --no-trace) và lưu log vào submission/evidence/.
# Chạy từ thư mục gốc repo, sau khi đã điền .env (Langfuse + Gemini):
#   powershell -ExecutionPolicy Bypass -File scratch\run_lab.ps1 -Step cp2
# Thứ tự: cp1 -> cp2 -> cp3 -> cp4-ci -> (push + PR v2, chờ check xanh) -> cp4-release -> (merge PR v2)
#         -> cp5-fault -> (push + PR v3-hotfix, chờ check đỏ, KHÔNG merge) -> cp5-release -> bonus
param(
    [Parameter(Mandatory = $true)]
    [ValidateSet("cp1", "cp2", "cp3", "cp4-ci", "cp4-release", "cp5-fault", "cp5-release", "bonus", "ids")]
    [string]$Step
)

$ErrorActionPreference = "Continue"
$env:PYTHONIOENCODING = "utf-8"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$py = ".\.venv\Scripts\python.exe"
$ev = "submission\evidence"
$ticket = "INC-2612"

function Invoke-Lab {
    param([string]$LogFile, [string[]]$LabArgs)
    $line = "> python src/run.py " + ($LabArgs -join " ")
    Write-Host $line -ForegroundColor Cyan
    $out = & $py src/run.py @LabArgs
    $code = $LASTEXITCODE
    $out | ForEach-Object { Write-Host $_ }
    Write-Host "(exit code $code)" -ForegroundColor DarkGray
    if ($LogFile) {
        $text = @($line) + $out + @("(exit code $code)", "")
        $text | Out-File -FilePath (Join-Path $ev $LogFile) -Encoding utf8 -Append
    }
}

switch ($Step) {
    "cp1" {
        & $py src/part1_adk_tracing.py | Tee-Object -Variable o
        $o | Out-File "$ev\cp1-run.txt" -Encoding utf8
    }
    "cp2" {
        Invoke-Lab "cp2-baseline.txt" @("init")
        Invoke-Lab "cp2-baseline.txt" @("eval", "--label", "production")
        Invoke-Lab "cp2-baseline.txt" @("status")
    }
    "cp3" {
        $base = Get-ChildItem "submission\reports\eval-v1-*.json" | Where-Object { $_.Name -notlike "*limit10*" } | Select-Object -First 1
        Invoke-Lab "cp3-gate-inconclusive.txt" @("eval", "--bundle", "release/bundles/v1.yaml", "--limit", "10", "--out", "submission/reports/eval-v1-limit10.json")
        Invoke-Lab "cp3-gate-inconclusive.txt" @("gate", "--baseline", "submission/reports/$($base.Name)", "--candidate", "submission/reports/eval-v1-limit10.json", "--out", "submission/reports/gate-cp3-inconclusive.json")
        Invoke-Lab "cp3-gate-scratch.txt" @("eval", "--bundle", "scratch/v1-temp.yaml")
        $tmp = Get-ChildItem "submission\reports\eval-v1-temp-*.json" | Select-Object -First 1
        Invoke-Lab "cp3-gate-scratch.txt" @("gate", "--baseline", "submission/reports/$($base.Name)", "--candidate", "submission/reports/$($tmp.Name)", "--out", "submission/reports/gate-cp3-scratch.json")
    }
    "cp4-ci" {
        Invoke-Lab "cp4-ci-v2.txt" @("ci", "--candidate", "release/bundles/v2.yaml")
    }
    "cp4-release" {
        Invoke-Lab "cp4-release.txt" @("release", "--candidate", "release/bundles/v2.yaml", "--judge-timeout", "0.3")
        Invoke-Lab "cp4-release.txt" @("release", "--candidate", "release/bundles/v2.yaml")
        Invoke-Lab "cp4-release.txt" @("status")
    }
    "cp5-fault" {
        Invoke-Lab "cp5-hotfix.txt" @("make-fault")
        Invoke-Lab "cp5-hotfix.txt" @("diff", "--a", "release/bundles/v2.yaml", "--b", "release/bundles/v3-hotfix.yaml")
        Invoke-Lab "cp5-hotfix.txt" @("ci", "--candidate", "release/bundles/v3-hotfix.yaml")
    }
    "cp5-release" {
        Invoke-Lab "cp5-incident.txt" @("release", "--candidate", "release/bundles/v3-hotfix.yaml")
        Invoke-Lab "cp5-incident.txt" @("release", "--candidate", "release/bundles/v3-hotfix.yaml", "--override", "emergency-promotion-v1",
            "--reason", "Sales yêu cầu lên hotfix giảm chi phí output token ngay trong tối nay", "--ticket", $ticket)
        Invoke-Lab "cp5-incident.txt" @("eval", "--label", "production")
        $sw = [System.Diagnostics.Stopwatch]::StartNew()
        Invoke-Lab "cp5-incident.txt" @("rollback", "--to-version", "2",
            "--reason", "Hotfix max_tokens=40 cắt cụt JSON: json_valid 0%, score 0% trên production", "--ticket", $ticket)
        $sw.Stop()
        "Rollback wall-clock: $([math]::Round($sw.Elapsed.TotalSeconds, 2)) s" | Tee-Object -FilePath "$ev\cp5-incident.txt" -Append
        Invoke-Lab "cp5-incident.txt" @("status")
    }
    "ids" {
        # In trace id / release id cần điền vào báo cáo (đọc từ report JSON và audit log, không sửa gì).
        & $py scratch/print_ids.py
    }
    "bonus" {
        Invoke-Lab "b2-drift.txt" @("drift")
        Invoke-Lab "b2-drift.txt" @("eval", "--label", "production", "--dataset", "peak", "--out", "submission/reports/eval-v2-peak.json")
        & $py -m pytest -q tests/test_my_canary.py | Tee-Object -Variable t
        $t | Out-File "$ev\b1-canary-tests.txt" -Encoding utf8
    }
}
