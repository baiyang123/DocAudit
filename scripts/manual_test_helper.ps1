param(
  [ValidateSet("list", "smoke", "full", "final-review", "ignore-risk", "upload", "release")]
  [string]$Suite = "list",
  [switch]$NewRunLog
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$TestingDir = Join-Path $Root "docs\testing"
$SampleDir = Join-Path $Root "docs\contract_example\manual_test"
$RunsDir = Join-Path $TestingDir "runs"

function Show-Header($Text) {
  Write-Output ""
  Write-Output "== $Text =="
}

function Show-PathLine($Label, $Path) {
  Write-Output ("{0}: {1}" -f $Label, $Path)
}

function New-RunLogFile($SuiteName) {
  if (-not (Test-Path -LiteralPath $RunsDir)) {
    New-Item -ItemType Directory -Path $RunsDir | Out-Null
  }
  $stamp = Get-Date -Format "yyyyMMdd-HHmmss"
  $target = Join-Path $RunsDir ("{0}-{1}.md" -f $stamp, $SuiteName)
  Copy-Item -LiteralPath (Join-Path $TestingDir "run-record-template.md") -Destination $target
  Write-Output "已创建测试记录: $target"
}

Show-Header "DocAudit 手动测试助手"
Show-PathLine "测试文档" $TestingDir
Show-PathLine "测试样本" $SampleDir

if ($NewRunLog) {
  New-RunLogFile $Suite
}

switch ($Suite) {
  "list" {
    Show-Header "可用测试套件"
    Write-Output "smoke        冒烟测试，上传、审核、忽略、终审、导出"
    Write-Output "full         完整验收，覆盖主要样本和全部核心功能"
    Write-Output "final-review 终审意见专项，验证大模型终审话术"
    Write-Output "ignore-risk  忽略与恢复专项"
    Write-Output "upload       上传审核专项"
    Write-Output "release      发布前检查清单"
    Show-Header "常用命令"
    Write-Output ".\scripts\manual_test_helper.ps1 -Suite smoke -NewRunLog"
    Write-Output ".\scripts\manual_test_helper.ps1 -Suite final-review -NewRunLog"
  }
  "smoke" {
    Show-Header "冒烟测试"
    Show-PathLine "用例" (Join-Path $TestingDir "test-cases.md")
    Write-Output "建议样本: 01_blank_fields.docx, 02_clause_risks.docx"
    Write-Output "步骤: 上传 -> 等待审核 -> 忽略一项 -> 恢复一项 -> 生成终审意见 -> 导出 Word"
  }
  "full" {
    Show-Header "完整验收"
    Show-PathLine "计划" (Join-Path $TestingDir "manual-test-plan.md")
    Show-PathLine "用例" (Join-Path $TestingDir "test-cases.md")
    Show-PathLine "样本说明" (Join-Path $TestingDir "test-data.md")
  }
  "final-review" {
    Show-Header "终审意见专项"
    Write-Output "重点检查: 终审意见是否为自然话术，是否不出现 AI风险1、JSON、用户忽略等内部表达。"
    Write-Output "建议样本: 02_clause_risks.docx"
    Write-Output "建议步骤: 审核完成 -> 忽略一条风险 -> 生成终审意见 -> 修改忽略状态 -> 确认过期提示 -> 重新生成"
  }
  "ignore-risk" {
    Show-Header "忽略与恢复专项"
    Write-Output "建议样本: 01_blank_fields.docx, 02_clause_risks.docx, 04_header_mismatch_supplement.docx"
    Write-Output "重点检查: 点击忽略立即生效，无原因输入；恢复后重新计入终审准备数字。"
  }
  "upload" {
    Show-Header "上传审核专项"
    Write-Output "建议样本: 01_blank_fields.docx, 05_normal_pass.docx"
    Write-Output "重点检查: 文件格式、大小限制、进度流、审核完成状态。"
  }
  "release" {
    Show-Header "发布前检查"
    Show-PathLine "清单" (Join-Path $TestingDir "release-checklist.md")
  }
}

Show-Header "测试合同"
Get-ChildItem -LiteralPath $SampleDir -Filter *.docx | Sort-Object Name | ForEach-Object {
  Write-Output $_.FullName
}
