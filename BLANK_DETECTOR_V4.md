# V4 空白项检测器说明

## 设计思路

V4 空白项检测器采用**规则+AI混合**的方式，分两个阶段检测合同中的空白项：

### 第一阶段：规则提取候选
使用 Python 正则表达式快速扫描文档，提取所有可能的空白位置候选项。

检测规则包括：
- **下划线**: 连续3个以上的下划线 `______`
- **中括号占���符**: `【待填写】`、`[待定]`、`（XXX）`等
- **常见占位符**: `XXX`、`XXXX`、`+++`、`※`、`此处填写`等
- **字段名后空白**: 如"合同编号："后面无内容
- **不完整值**: 只有单位没有数值，如"岁以下"、"元"、"㎡"
- **过多空格**: 超过5个空格或2个中文空格
- **表格空单元格**: 表格中的空单元格

### 第二阶段：AI智能分类
将规则提取的候选项发送给 AI，判断每个候选是否是真正需要填写的空白项，并给出置信度。

AI 输出三个置信度等级：
- **高置信度 (high)**: 确定是必须填写的核心字段，缺失会影响合同效力或履约
  - 合同效力要素：编号、日期、当事人名称
  - 法律必备条款：期限、内容、金额、违约责任
  - 业务关键信息：地址、联系方��、数量
  - 人员要求：年龄、资质证书

- **中置信度 (medium)**: 可能需要填写，建议人工复核确认
  - 非核心但可能影响履约的信息
  - 上下文不足以判断是否必须填写

- **低置信度 (low)**: 不太可能是必须填写的，仅为提醒
  - 备注栏、说明栏
  - 表头、标题
  - 明确标注"可选"的项目

## API 接口

### 测试接口: POST /api/blank/v4/detect

用于测试 V4 空白项检测功能。

**请求参数:**
- `file`: 合同文件 (multipart/form-data)
- `contract_type`: (可选) 合同类型，如"保安服务合同"、"物业服务合同"

**响应格式:**
```json
{
  "total": 50,
  "summary": {
    "high": 32,
    "medium": 18,
    "low": 0
  },
  "blanks": [
    {
      "field": "合同编号",
      "position": "第1行",
      "current": "________",
      "context": "合同编号：________",
      "confidence": "高",
      "need_review": false,
      "rule": "underline",
      "chunk_title": "正文"
    }
  ]
}
```

## 使用示例

### Python 代码测试

```python
from blank_detector_v4 import blank_detector_v4

# 读取文件
with open("contract.docx", "rb") as f:
    content = f.read()

# 执行检测
result = blank_detector_v4.detect(content, "contract.docx", "保安服务合同")

# 查看结果
print(f"总计: {result['total']} 个空白项")
print(f"高置信度: {len(result['high_confidence'])} 个")
print(f"中置信度: {len(result['medium_confidence'])} 个")
print(f"低置信度: {len(result['low_confidence'])} 个")

# 遍历高置信度空白项
for blank in result['high_confidence']:
    print(f"{blank['field']}: {blank['current']} ({blank['position']})")
```

### 命令行测试

```bash
# 直接测试
python test_blank_v4.py contract.docx

# 测试 API (需要服务运行)
python test_blank_api.py contract.docx
```

### cURL 测试

```bash
curl -X POST http://localhost:8000/api/blank/v4/detect \
  -F "file=@contract.docx" \
  -F "contract_type=保安服务合同"
```

## 优势

1. **性能更好**: 规则快速过滤，减少 AI 处理的数据量
2. **覆盖全面**: 规则可覆盖常见空白模式，不会漏掉明显的空白
3. **智能筛选**: AI 只用于精细判断，提高准确性
4. **结果分级**: 按置信度分类，便于用户优先处理重要项

## 与 V2/V3 的区别

| 版本 | 方式 | 优点 | 缺点 |
|------|------|------|------|
| V2 | 纯规则 | 快速、无需AI | 可能漏掉复杂情况 |
| V3 | 两层AI | 更智能 | 慢、API调用多 |
| V4 | 规则+AI | 平衡速度和准确性 | 需要API Key |

## 下一步

V4 检测器已就绪，可以：
1. 在实际合同上测试，调整规则和提示词
2. 根据测试结果优化检测准确率
3. 完成验证后替换现有的 V2 检测器
