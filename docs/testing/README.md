# DocAudit 手动测试体系

本目录用于在需要时对 DocAudit 的主要功能做手动可用性测试。目标不是替代自动化测试，而是提供一套稳定、可复用、可记录的验收流程。

## 什么时候使用

- 修改审核结果页、忽略风险、终审意见、文档预览、导出等核心交互后。
- 修改后端审核接口、提示词、规则库、模板比对、主体核验后。
- 演示、交付、上线前需要快速确认功能可用时。
- 用户说“帮我测试某个功能”时，可按本目录清单执行。

## 推荐测试节奏

- 冒烟测试：5 到 10 分钟，确认主链路没有坏。
- 功能专项：10 到 20 分钟，只验证某个功能，例如终审意见或忽略风险。
- 完整验收：30 到 60 分钟，覆盖上传、审核、忽略、终审、定位、导出。

## 目录说明

- `manual-test-plan.md`：测试策略、范围和通过标准。
- `test-cases.md`：按功能拆分的详细手动用例。
- `release-checklist.md`：上线或演示前检查清单。
- `test-data.md`：测试合同样本说明。
- `run-record-template.md`：测试记录模板。
- `runs/`：实际测试记录建议存放目录。

## 快速调用

```powershell
.\scripts\manual_test_helper.ps1 -Suite smoke
.\scripts\manual_test_helper.ps1 -Suite final-review -NewRunLog
.\scripts\manual_test_helper.ps1 -Suite list
```
