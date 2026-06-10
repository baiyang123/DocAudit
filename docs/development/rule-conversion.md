# 规则表转换说明

本文档记录从法务 Excel 初稿转换为 `rules/*.json` 规则文件的口径，后续新增规则表时按同一逻辑处理。

## 来源

- Excel 来源：`tests/data/contracts/【法务部AI工具】厂房合同审核要点（初稿）.xlsx`
- 原演示规则：`rules/厂房定制类.json`
- 本次新增规则：
  - `rules/厂房定制销售合同补充协议.json`
  - `rules/厂房租赁合同补充协议.json`
  - `rules/default.json` 中的合同用印复核要求

## 转换原则

1. Excel 一行规则对应 JSON 一条规则。
2. 不再把多条 Excel 规则合并成一条业务规则。
3. 如一条规则需要多个命中表达式，写入同一条规则的 `patterns` 数组，`pattern` 保留第一个表达式用于兼容旧逻辑。
4. `description` 必须与 Excel `审核要点` 中非参考文本的话术一致，不做概括、不改写。
5. `suggestion` 优先使用 Excel 中的 `参考文本`、`参考表述` 或 `具体表述可参考` 后的原文。
6. 如果 Excel 没有参考文本，则根据 `规则名称` 和 `审核要点` 生成一条甲方视角的建议文本，并标记 `suggestion_source` 为 `generated_from_review_point`。
7. Excel `添加审核人` 列完整保存到 `approvers` 字段，不只提取审核人名称。
8. `合同用印复核要求` 放入通用规则文件 `rules/default.json`，当前标记为 `enabled: false`，避免在普通文本规则审核中误触发；后续扫描件复核流程可按 `stage: seal_review` 取用。

## 字段映射

| Excel 列 | JSON 字段 | 转换规则 |
| --- | --- | --- |
| 序号 | `source_serial` | 原样保存。 |
| 合同类型 | `contract_type`、文件 `category` | 按合同类型拆分到不同 JSON 文件。 |
| 规则名称 | `name` | 原样保存，作为一一对应的业务规则名称。 |
| 审核要点 | `description` | 截取参考文本标记之前的内容，原样保存。 |
| 审核要点中的参考文本 | `suggestion`、`reference_text` | 参考文本标记之后的内容原样保存。 |
| 添加审核人 | `approvers` | 原样保存完整话术。 |
| Excel 行号 | `source_row` | 保存原始行号，便于追溯。 |

## 参考文本识别

以下标记之后的内容视为参考文本：

- `参考文本：`
- `参考表述：`
- `具体表述可参考：`

转换时：

- 标记之前的内容进入 `description`。
- 标记之后的内容进入 `reference_text` 和 `suggestion`。
- 标记类型进入 `reference_marker`。
- `suggestion_source` 写为 `excel_reference_text`。

## 无参考文本规则

如果审核要点中没有参考文本：

- `description` 仍使用 Excel 审核要点原文。
- `reference_text` 留空。
- `suggestion` 根据规则名称和审核要点补写。
- `suggestion_source` 写为 `generated_from_review_point`。

补写建议必须遵守：

- 站在甲方视角；
- 优先明确乙方义务、费用承担、违约责任、甲方免责或追偿；
- 不扩大甲方责任；
- 不删除 Excel 审核要点本身。

## 待填写项

参考文本中的 `【】`、`【1个月内】`、`【2】` 等占位内容原样保留。

转换时会提取到 `reference_placeholders`，后续审核建议或补充协议生成可结合合同上下文补齐，不在规则转换阶段臆造。

## 合同类型拆分

本次将原 `厂房定制类` 的演示规则拆为：

- `厂房定制/销售合同补充协议`：对应 `rules/厂房定制销售合同补充协议.json`
- `厂房租赁合同补充协议`：对应 `rules/厂房租赁合同补充协议.json`
- `合同用印复核要求`：对应 `rules/default.json`

`rules/厂房定制类.json` 暂保留为旧分类兼容文件，避免影响现有前端分类和历史测试。新流程应优先使用拆分后的合同类型。

## 兼容规则

规则引擎需要兼容以下字段：

- 旧字段：`id`、`name`、`pattern`、`level`、`description`、`suggestion`、`excel_reference`
- 新字段：`patterns`、`contract_type`、`suggestion_source`、`reference_text`、`reference_marker`、`reference_placeholders`、`approvers`、`review_point_raw`、`source_row`、`source_serial`、`stage`

审核结果会把新字段透传给前端和后续生成逻辑，方便命中规则后展示审核人话术、使用参考文本生成补充协议条款。
