# audit_engine.py
import re
import time
import requests
import concurrent.futures
from fastapi import HTTPException
from app.config.settings import DEEPSEEK_API_KEY, DEEPSEEK_API_URL, LIANDONG_KNOWLEDGE

# 测试模式：使用 Mock 响应（不需要实际 API 调用）
USE_MOCK = False

# 联东相关公司关键词
LIANDONG_KEYWORDS = ["联东", "北京联东投资", "联东集团", "联东投资", "联东U谷", "联东物业"]


def resolve_standpoint(contract_text: str, standpoint: str) -> tuple:
    """
    根据合同内容解析实际审查立场。
    如果用户选了"联东方"但合同主体中没有联东相关方，不自动降级。
    返回 (resolved_standpoint, requires_confirmation)
    """
    if standpoint == "neutral":
        return "neutral", False

    # 在合同前3000字符中查找甲乙方（通常在开头）
    header_text = contract_text[:3000]
    has_liandong = any(kw in header_text for kw in LIANDONG_KEYWORDS)

    if standpoint == "liandong" and not has_liandong:
        print(f"[立场] 合同主体未发现联东相关方，需要用户确认审查立场")
        return standpoint, True

    return standpoint, False

# ==================== AI 判空配置 ====================

def detect_blanks_with_ai_first_layer(chunk: dict, contract_type: str = "") -> list:
    """
    第一层AI：扫描片段，找出所有可能的空白项（候选��）
    宁可多找，不要漏掉

    Args:
        chunk: 片段信息 {"title": "...", "content": "...", "type": "section/table"}
        contract_type: 合同类型

    Returns:
        候选空白项列表
    """
    if not DEEPSEEK_API_KEY:
        print("[AI判空] API Key 未配置，跳过")
        return []

    chunk_title = chunk.get("title", "")
    chunk_content = chunk.get("content", "")
    chunk_type = chunk.get("type", "section")

    # 表格类型的提示词调整
    type_context = "这是一个合同附件表格" if chunk_type == "table" else f"这是合同的【{chunk_title}】部分"

    prompt = f"""
你是一位资深的合同审核专家，现在需要检查合同中哪些是需要填写但未填写的空白项。

【重要：什么是空白项】
空白项是指：
1. 完全没有内容的空行、空单元���
2. 只有占位符如：_______、________、[待填写]、（待定）、XXX等
3. 只有标签没有实际值，如："项目地址："、"联系电话："、"甲方名称："后面什么都没有

【什么不是空白项】
以下情况**不算**空白项，不要标记：
1. 字段后面有具体内容，如："项目地址：北京市朝阳区产业园区A座" ✅ 已填写
2. 有明确的地址、电话、金额、日期等具体信息
3. 有完整的当事人名称、公司名称
4. 即使信息不完整，但已经有实质内容

【检查原则】
1. **核心要素必填**：任何影响合同效力的要素（编号、日期、金额、数量、当事人名称）
2. **法律强制项**：法律要求的必备条款（如争议解决方式、违约责任）
3. **业务关键项**：根据合同类型和上下文判断的关键业务信息
4. **允许为空**：备注栏、补充条款、明确标注"可选"/"无"/"无需填写"的项目
5. **严格判断**：只有确定是空白或占位符时才标记

【合同类型】
{contract_type if contract_type else "通用合同"}

{type_context}

【合同内容】
标题：{chunk_title}
内容：
{chunk_content[:3000]}

【判断示例】
- "项目地址：" → 空白项 ❌
- "项目地址：北京市朝阳区..." → 已填写 ✅ 不标记
- "联系电话：________" → 空白项 ❌
- "联系电话：13800138000" → 已填写 ✅ 不标记
- "甲方名称：" → 空白项 ❌
- "甲方名称：北京XX公司" → 已填写 ✅ 不标记

【输出格式】
请以JSON数组格式返回，只返回JSON，不要其他内容：
[
  {{"field": "字段名称", "position": "大致位置描述", "current": "当前内容（如空值、下划线等）", "reason": "为什么认为需要填写", "confidence": "高/中/低"}},
  ...
]

如果没有发现空白项，返回空数组：[]

注意：
- field: 简洁的字段名，如"合同编号"、"甲方名称"、"服务期限"
- position: 相对位置描述，如"第一行"、"表格第3行"、"费用条款中"
- confidence: 根据上下文确信度的判断
- 请务必仔细检查内容后再判断，避免将已填写的内容误判为空白
"""

    try:
        print(f"[AI判空] 正在分析片段: {chunk_title}")

        headers = {
            "Authorization": f"Bearer {DEEPSEEK_API_KEY}",
            "Content-Type": "application/json"
        }
        payload = {
            "model": "deepseek-chat",
            "messages": [
                {"role": "system", "content": "你是一个专业的合同审核助手，擅长识别合同中需要填写但未填写的空白项。重要：如果字段已经有具体内容（如地址、电话、公司名称等），即使内容简短，也不算空白项。只有完全空白或只有占位符（____、XXX等）的才算空白项。请仔细检查每一个字段。"},
                {"role": "user", "content": prompt}
            ],
            "temperature": 0.0,  # 降低温度以获得更稳定的结果
            "response_format": {"type": "json_object"}
        }

        response = requests.post(DEEPSEEK_API_URL, headers=headers, json=payload, timeout=60)
        response.raise_for_status()
        result = response.json()
        content = result["choices"][0]["message"]["content"].strip()

        # 解析 JSON
        import json
        blanks = json.loads(content)

        # 确保返回的是列表
        if isinstance(blanks, dict):
            blanks = [blanks]
        elif not isinstance(blanks, list):
            blanks = []

        # 添加片段信息
        for blank in blanks:
            blank["chunk_title"] = chunk_title
            blank["chunk_type"] = chunk_type

        print(f"[AI判空] 发现 {len(blanks)} 个空白项")
        return blanks

    except json.JSONDecodeError as e:
        print(f"[AI判空] JSON解析失败: {e}")
        # 尝试从非JSON响应中提取信息
        return []
    except Exception as e:
        print(f"[AI判空] 检测失败: {e}")
        return []


def detect_blanks_for_chunks(chunks: list, contract_type: str = "") -> dict:
    """
    对所有片段进行AI判空（并发）

    Args:
        chunks: 片段列表
        contract_type: 合同类型

    Returns:
        {"total": 总数, "by_chunk": {chunk_title: [blanks]}, "all": [all_blanks]}
    """
    if not chunks:
        return {"total": 0, "by_chunk": {}, "all": []}

    print(f"\n[AI判空] 开始检测 {len(chunks)} 个片段的空白项...")

    all_blanks = []
    blanks_by_chunk = {}

    # 并发检测
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(len(chunks), 10)) as executor:
        futures = {
            executor.submit(detect_blanks_with_ai, chunk, contract_type): chunk
            for chunk in chunks
        }

        for future in concurrent.futures.as_completed(futures):
            chunk = futures[future]
            try:
                blanks = future.result()
                chunk_title = chunk.get("title", f"片段{chunks.index(chunk)}")

                if blanks:
                    all_blanks.extend(blanks)
                    blanks_by_chunk[chunk_title] = blanks
            except Exception as e:
                print(f"[AI判空] 片段检测出错: {e}")

    result = {
        "total": len(all_blanks),
        "by_chunk": blanks_by_chunk,
        "all": all_blanks
    }

    print(f"[AI判空] 检测完成，共发现 {result['total']} 个空白项\n")

    return result


# ==================== 智能拆分配置 ====================

# 拆分阈值
MIN_CHUNK_CHARS = 800     # 最小阈值：小于此值的章节需要合并
MAX_CHUNK_CHARS = 4000    # 最大阈值：大于此值的章节按子章节切分
SMART_MERGE_THRESHOLD = 1500  # 相邻片段总字符数小于此值时直接合并

# 顶层章节识别模式（按优先级）
TOP_LEVEL_PATTERNS = [
    r'^([一二三四五六七八九十百千]+)、\s*(.+)$',      # 一、xxx
    r'^(\d+)、\s*(.+)$',                            # 1、xxx
    r'^第([一二三四五六七八九十百千]+)[章节条款篇]\s*(.+)$',  # 第一章 xxx
]

# 子章节识别模式
SUB_LEVEL_PATTERNS = [
    r'^(\d+\.\d+)\s*(.+)$',           # 1.1 xxx
    r'^([一二三四五六七八九十]+)[、\.]\s*(.+)$',  # （一）xxx
    r'^\(([^)]+)\)\s*(.+)$',          # (1) xxx
]

# 语义分组规则（用于智能合并）
SEMANTIC_GROUPS = {
    "rights_obligations": ["权利", "义务"],
    "payment": ["费用", "付款", "支付", "结算"],
    "legal": ["不可抗力", "争议", "违约", "保险", "备案"],
    "service": ["服务期限", "服务标准", "工作标准"],
    "attachment": ["附件"],
}

# 互补标题对（如甲方权利 + 乙方义务）
COMPLEMENTARY_PAIRS = [
    ("甲方", "乙方"),
    ("权利", "义务"),
]

# 旧配置（保留兼容）
MAX_CHUNK_CHARS_OLD = 3000
OVERLAP_CHARS = 300

def _get_standpoint_instruction(standpoint: str) -> str:
    """根据审查立场返回对应的审核指令"""
    instructions = {
        "liandong": (
            "【审查立场：联东方】\n"
            "你代表联东集团（出租方/甲方/园区运营方）的利益进行审核。\n"
            "重点关注以下方面：\n"
            "- 租金、物业费等费用条款是否有利于联东，是否存在漏收、迟收风险\n"
            "- 违约责任是否对等，对方违约时联东的保护是否充分\n"
            "- 合同解除权是否有利于联东，退出机制是否完善\n"
            "- 免责条款是否过度偏向对方，是否损害联东权益\n"
            "- 对方资质、履约能力是否充分约束\n"
            "- 知识产权、商业秘密等是否得到保护\n"
            "- 合同期限、续约条件是否对联东有利\n"
            "修改建议应以维护联东利益为出发点。"
        ),
        "counterparty": (
            "【审查立场：相对方】\n"
            "你代表合同相对方（承租方/乙方/供应商等）的利益进行审核。\n"
            "重点关注以下方面：\n"
            "- 租金、费用是否合理，是否存在隐性收费或不合理涨价\n"
            "- 联东的违约责任是否明确，相对方的索赔权是否充分\n"
            "- 合同解除条件是否公平，是否给予相对方合理的退出权\n"
            "- 交付标准、服务承诺是否明确可执行\n"
            "- 免责条款是否过度偏向联东，损害相对方权益\n"
            "- 争议解决方式是否公平中立\n"
            "修改建议应以维护相对方利益为出发点。"
        ),
        "neutral": (
            "【审查立场：中立】\n"
            "你以中立的第三方视角进行审核，兼顾合同双方的利益平衡。\n"
            "重点关注以下方面：\n"
            "- 权利义务是否对等，是否存在严重失衡的条款\n"
            "- 违约责任是否公平合理\n"
            "- 合同条款是否清晰明确，避免歧义\n"
            "- 是否存在违反法律强制性规定的条款\n"
            "- 争议解决机制是否合理\n"
            "修改建议应促进合同的公平性和可执行性。"
        )
    }
    return instructions.get(standpoint, instructions["liandong"])




def _get_actionable_suggestion_instruction() -> str:
    """AI 风险项的修改建议要直接可用，避免再二次生成。"""
    return """
【修改建议生成要求】
- “修改建议”不是泛泛审查意见，必须尽量写成可直接放入合同的中文修改文本或条款表述。
- 如果可以直接替换或补充原条款，请输出完整条款文本，不要只写“建议明确”“建议补充”等说明。
- 如果存在多个合理处理路径，请在“修改建议”中写“方案一/方案二”，每个方案都给出可直接使用的条款文本，并简单说明适用场景。
- 如果缺少金额、日期、期限、主体、编号等关键信息，请用【待填写】占位，不要编造事实。
- 如果该风险不适合通过替换单一条款解决，请在“修改建议”中写清楚处理动作，但仍要尽量给出可落地的沟通或补充表述。
- 站在当前审查立场控制风险；联东方立场下应优先保留审批、费用承担、违约责任、恢复原状、不得影响园区安全/消防/管理/第三方权益等保护性表述。
""".strip()


def build_audit_prompt(contract_text: str, standpoint: str = "liandong") -> str:
    max_len = 8000
    truncated_text = contract_text[:max_len]
    if len(contract_text) > max_len:
        truncated_text += "\n...(合同过长，已截取前8000字符)"
    print(f"[提示词] 原始文本长度：{len(contract_text)}，截取后长度：{len(truncated_text)}")

    standpoint_instruction = _get_standpoint_instruction(standpoint)

    prompt = f"""
你是一位资深的合同审核专家，精通中国《民法典》、《公司法》等法律法规及商业惯例。
请严格按照以下要求对用户上传的合同文本进行全面审核。

{standpoint_instruction}

【审核任务】
基于通用法律常识和商业惯例，识别合同中的潜在风险，并给出修改建议。

{_get_actionable_suggestion_instruction()}

【常用法律依据参考】
- 《民法典》合同编：关于合同效力、履行、违约责任等规定
- 《民法典》第509条：当事人应当按照约定全面履行自己的义务
- 《民法典》第577条：违约责任承担方式
- 《民法典》第585条：违约金调整规则
- 《民法典》第563条：合同解除条件
- 《民法典》第702条：保证合同相关规定
- 《公司法》：关于公司担保、决议效力等规定

【合同文本】
{truncated_text}

【输出格式要求】
请严格按照以下格式输出：

# 风险审核

1. **风险等级：【高/中/低】**
**法律依据：** 《民法典》第XX条 / 公司法第XX条 / 商业惯例（请具体到条款号）
**涉及条款：`原合同内容`**
**风险描述：** 具体描述风险内容
**修改建议：** 可直接使用的修改文本/条款；多方案时写“方案一/方案二”；信息不足时用【待填写】占位

2. **风险等级：【高/中/低】**
**法律依据：** 《民法典》第XX条 / 商业惯例
**涉及条款：`原合同内容`**
**风险描述：** 具体描述风险内容
**修改建议：** 可直接使用的修改文本/条款；多方案时写“方案一/方案二”；信息不足时用【待填写】占位

# 总体审核意见

（总结整体看法，是否建议签署，必须修改的关键点）

注意：
- 每条风险必须包含：风险等级、法律依据、涉及条款、风险描述、修改建议五个部分
- 修改建议必须是“可用的修改建议”，不要只输出原则性提示；能写条款就直接写完整条款。
- 法律依据必须具体到条文号（如《民法典》第577条），不要只说"民法典规定"
- 用 `1. ` `2. ` `3. ` 编号列出每条风险
- 如果不确定具体条文号，可以写"《民法典》合同编相关规定"或"商业惯例"
"""
    print(f"[提示词] 构建完成，总长度：{len(prompt)} 字符")
    return prompt

def build_summary_prompt(chunk_results: list, standpoint: str = "liandong") -> str:
    """构建汇总提示词"""
    results_text = "\n\n".join([f"【片段 {i+1} 审核结果】\n{result}" for i, result in enumerate(chunk_results)])

    standpoint_names = {"liandong": "联东方", "counterparty": "相对方", "neutral": "中立"}
    standpoint_label = standpoint_names.get(standpoint, "联东方")

    prompt = f"""
你是一位资深的合同审核专家，精通中国《民法典》及商业惯例，并且熟悉联东园区的业务规则。

{_get_standpoint_instruction(standpoint)}

【任务】
请基于以下各个片段的审核结果，生成一份完整的、统一的合同审核报告（审查立场：{standpoint_label}）。

【片段审核结果汇总】
{results_text}

【输出要求】
1. 综合所有片段的审核结果，去重并合并相同或相似的风险点
2. 按照风险等级（高、中、低）排序输出
3. 汇总时保留并优化片段中已经生成的可用修改文本，不要退化成泛泛建议。
4. 输出格式：

# 风险审核

1. **风险等级：【高/中/低】**
**法律依据：** 《民法典》第XX条 / 商业惯例（请具体到条款号）
**涉及条款：`原合同内容`**
**风险描述：** 具体描述风险内容
**修改建议：** 可直接使用的修改文本/条款；多方案时写“方案一/方案二”；信息不足时用【待填写】占位

2. **风险等级：【高/中/低】**
**法律依据：** 《民法典》第XX条 / 商业惯例
**涉及条款：`原合同内容`**
**风险描述：** 具体描述风险内容
**修改建议：** 可直接使用的修改文本/条款；多方案时写“方案一/方案二”；信息不足时用【待填写】占位

# 总体审核意见

（综合评价和建议）

5. 语言专业、严谨、易懂
"""
    print(f"[汇总提示词] 构建完成，总长度：{len(prompt)} 字符")
    return prompt


def build_final_review_prompt(
    original_audit_result: str,
    included_risks: list,
    included_blanks: list,
    included_company_issues: list,
    included_header_issues: list,
    standpoint: str = "liandong",
) -> str:
    """构建终审意见提示词，只纳入用户未忽略的问题。"""
    import json

    standpoint_names = {"liandong": "联东方", "counterparty": "相对方", "neutral": "中立"}
    standpoint_label = standpoint_names.get(standpoint, "联东方")

    included_payload = {
        "risks": included_risks or [],
        "blanks": included_blanks or [],
        "company_issues": included_company_issues or [],
        "header_issues": included_header_issues or [],
    }

    prompt = f"""
你是一位资深合同审核专家，熟悉中国《民法典》、公司法、商业合同惯例及联东园区合同管理要求。

{_get_standpoint_instruction(standpoint)}

【任务】
请基于“原始审核报告”和“本次纳入终审判断的问题”，重新生成一份可以直接发给业务、法务或审批人的终审意见（审查立场：{standpoint_label}）。

【原始审核报告】
{original_audit_result or "无"}

【本次纳入终审判断的问题】
{json.dumps(included_payload, ensure_ascii=False, indent=2)}

【输出要求】
1. 只根据“本次纳入终审判断的问题”形成最终结论；原始审核报告只用于理解上下文、法律依据和表达方式。
2. 不要提及被忽略事项，不要提及用户忽略、用户操作、系统筛选、未忽略等内部流程。
3. 不要输出“AI风险1”“风险编号清单”“JSON”或机械列表。
4. 语言要专业、严谨、易懂，可以直接复制给他人沟通。
5. 如果仍存在关键风险，明确说明是否建议暂缓签署、修改后签署或可继续推进。
6. 如果没有纳入终审的问题，不要说“绝对无风险”，应表述为“基于本次审核范围，未发现影响继续推进的重大风险”。
7. 输出结构固定为：

一、终审意见
（一段清晰结论，说明是否建议签署或需修改后推进）

二、主要依据
（用自然语言概括关键问题和原因，避免逐条机械罗列）

三、处理建议
（给出下一步处理建议）
"""
    print(f"[终审提示词] 构建完成，总长度：{len(prompt)} 字符")
    return prompt


def build_template_based_audit_prompt(differences: dict, standpoint: str = "liandong") -> str:
    """
    构建基于模板的审核提示词（只审核填写项）

    Args:
        differences: TemplateDiffer.compare_and_extract_differences() 的返回值
        standpoint: 审查立场

    Returns:
        审核提示词
    """
    standpoint_instruction = _get_standpoint_instruction(standpoint)

    # 构��填写项审核内容
    audit_content_parts = []

    # 1. 段落差异
    paragraph_diffs = differences.get("paragraph_diffs", [])
    for diff in paragraph_diffs:
        context = diff.get("context", {})
        before = " ".join(context.get("before", []))
        after = " ".join(context.get("after", []))

        # 组合上下文 + 填写内容
        full_context_parts = []
        if before:
            full_context_parts.append(before)
        full_context_parts.append(diff.get('uploaded_text', ''))
        if after:
            full_context_parts.append(after)
        full_context = "\n".join(full_context_parts).strip()

        field_name = diff.get("field_name", "未命名字段")
        position_desc = f"第{diff.get('index', 0) + 1}段"

        audit_content_parts.append(f"""
【填写项】{field_name} （位置：{position_desc}）
【模板内容】{diff.get('template_text', '')}
【填写内容】{diff.get('uploaded_text', '')}
【完整上下文】
{full_context}
""")

    # 2. 表格差异
    table_diffs = differences.get("table_diffs", [])
    for diff in table_diffs:
        table_idx = diff.get("table_index", 0)
        row = diff.get("row", 0)
        col = diff.get("col", 0)
        position_desc = f"表格{table_idx + 1} 第{row + 1}行第{col + 1}列"

        field_name = diff.get("field_name", "未命名字段")

        audit_content_parts.append(f"""
【表格填写】{field_name} （位置：{position_desc}）
【模板值】{diff.get('template_value', '')}
【填写值】{diff.get('uploaded_value', '')}
""")

    # 如果没有填写项
    if not audit_content_parts:
        return """
你是一位资深的合同审核专家。

【审核结果】
未检测到填写内容与模板的差异。请确认：
1. 合同是否已完整填写
2. 是否使用了正确的模板

【建议】
请检查合同内容，确保所有必填项已填写完整。
"""

    prompt = f"""
你是一位资深的合同审核专家，精通中国《民法典》、《公司法》等法律法规及商业惯例。

{standpoint_instruction}

【特殊审核模式：模板填写项审核】
本次审核基于已批准的合同模板。模板的固定条款已认可，你只需��审核**用户填写的内容**是否存在法律风险。

【审核任务】
请检查以下填写项的内容：
1. 填写值是否合法合规（如金额是否合理、日期是否有效、公司名称是否准确）
2. 填写值与其他条款是否存在冲突
3. 结合上下文，填写后的完整条款是否存在风险

{_get_actionable_suggestion_instruction()}

【填写项列表】
{chr(10).join(audit_content_parts)}

【输出格式要求】
请严格按照以下格式输出：

# 填写项风险审核

1. **填写项**: [字段名称]
   **位置**: [段落/表格位置]
   **填写内容**: `填写值`
   **风险等级**: 【高/中/低】
   **法律依据**: 《民法典》第XX条 / 商业惯例
   **风险描述**: 具体风险内容
   **修改建议**: 可直接使用的修改文本/条款；多方案时写“方案一/方案二”；信息不足时用【待填写】占位

2. **填写项**: [字段名称]
   **位置**: [段落/表格位置]
   **填写内容**: `填写值`
   **风险等级**: 【高/中/低】
   **法律依据**: 《民法典》第XX条 / 商业惯例
   **风险描述**: 具体风险内容
   **修改建议**: 可直接使用的修改文本/条款；多方案时写“方案一/方案二”；信息不足时用【待填写】占位

# 总体审核意见

（综合评价和建议，是否建议签署，必须修改的关键点）

注意：
- 只关注填写内容的风险，不需要审核模板固定内容
- 每条风险必须包含：填写项、位置、填写内容、风险等级、法律依据、风险描述、修改建议
- 修改建议必须是“可用的修改建议”，不要只输出原则性提示；能写条款就直接写完整条款。
- 法律依据必须具体到条文号（如《民法典》第577条）
- 如果填写内容没有明显风险，可以说明"未发现明显风险"
"""

    print(f"[模板差异提示词] 构建完成，填写项：{len(paragraph_diffs)} + {len(table_diffs)}，总长度：{len(prompt)} 字符")
    return prompt


# ==================== 智能拆分核心函数 ====================

def detect_top_level_section(title: str) -> tuple:
    """
    检测是否是顶层章节标题
    返回: (是否匹配, 章节编号, 标题文本)
    """
    import re
    for pattern in TOP_LEVEL_PATTERNS:
        match = re.match(pattern, title.strip())
        if match:
            number = match.group(1)
            title_text = match.group(2) if len(match.groups()) >= 2 else ""
            return True, number, title_text
    return False, None, title


def detect_sub_level_section(title: str) -> tuple:
    """
    检测是否是子章节标题
    返回: (是否匹配, 章节编号, 标题文本)
    """
    import re
    for pattern in SUB_LEVEL_PATTERNS:
        match = re.match(pattern, title.strip())
        if match:
            number = match.group(1)
            title_text = match.group(2) if len(match.groups()) >= 2 else ""
            return True, number, title_text
    return False, None, title


def extract_sections_from_text(text: str) -> list:
    """
    从纯文本中提取章节结构
    返回: [{"number": "一", "title": "xxx", "content": "...", "full_title": "一、xxx", "char_count": 100}, ...]
    """
    import re

    lines = text.split('\n')
    sections = []
    current_section = None

    for line in lines:
        stripped = line.strip()
        if not stripped:
            # 保留空行（可能用于格式）
            if current_section:
                current_section["content"] += "\n"
            continue

        # 检测是否是顶层章节
        is_top, number, title_text = detect_top_level_section(stripped)

        if is_top:
            # 保存上一个章节
            if current_section:
                current_section["content"] = current_section["content"].strip()
                current_section["char_count"] = len(current_section["content"])
                sections.append(current_section)

            # 开始新章节
            current_section = {
                "number": number,
                "title": title_text,
                "full_title": stripped,
                "content": "",
            }
        elif current_section:
            # 添加到当前章节
            current_section["content"] += line + "\n"

    # 保存最后一个章节
    if current_section:
        current_section["content"] = current_section["content"].strip()
        current_section["char_count"] = len(current_section["content"])
        sections.append(current_section)

    print(f"[章节提取] 提取到 {len(sections)} 个顶层章节")
    return sections


def merge_small_sections(sections: list) -> list:
    """
    合并小章节（字符数 < MIN_CHUNK_CHARS）
    相邻的小章节会被合并
    """
    if not sections:
        return []

    merged = []
    i = 0

    while i < len(sections):
        current = sections[i].copy()

        # 向后查找可以合并的小章节
        while i + 1 < len(sections):
            next_section = sections[i + 1]

            # 如果当前章节已经足够大，停止合并
            if current["char_count"] >= MIN_CHUNK_CHARS:
                break

            # 如果下一章节也很大，不合并
            if next_section["char_count"] >= MIN_CHUNK_CHARS:
                break

            # 合并到当前章节
            current["content"] += "\n\n" + next_section["content"]
            current["char_count"] += next_section["char_count"]
            current["title"] += " + " + next_section["title"]
            current["full_title"] += " + " + next_section["full_title"]
            i += 1

        merged.append(current)
        i += 1

    print(f"[小节合并] 从 {len(sections)} 个章节合并为 {len(merged)} 个")
    return merged


def get_semantic_group(title: str) -> str:
    """
    根据标题判断语义分组
    返回分组名称，如果不属于任何分组返回 None
    """
    title_lower = title.lower()
    for group_name, keywords in SEMANTIC_GROUPS.items():
        for keyword in keywords:
            if keyword in title:
                return group_name
    return None


def are_complementary(title1: str, title2: str) -> bool:
    """
    判断两个标题是否互补（如"甲方权利"和"乙方义务"）
    """
    for pair in COMPLEMENTARY_PAIRS:
        if pair[0] in title1 and pair[1] in title2:
            return True
        if pair[1] in title1 and pair[0] in title2:
            return True
    return False


def ai_should_merge(chunk1: dict, chunk2: dict) -> bool:
    """
    使用 AI 判断两个片段是否应该合并
    返回 True/False
    """
    if not DEEPSEEK_API_KEY:
        print("[AI合并] API Key 未配置，跳过AI判断")
        return False

    prompt = f"""
你是一个合同审核专家。请判断以下两个合同章节是否应该合并进行审核。

【章节A】
标题：{chunk1['title']}
内容长度：{chunk1.get('char_count', 0)} 字符

【章节B】
标题：{chunk2['title']}
内容长度：{chunk2.get('char_count', 0)} 字符

【判断标准】
1. 如果两个章节内容高度相关（如甲方权利和乙方义务），应该合并
2. 如果两个章节都属于同一类型（如都是法律免责条款），应该合并
3. 如果两个章节内容独立，各自审核即可，则不合并

【回答格式】
只回答"是"或"否"，不要其他内容。
"""

    try:
        headers = {
            "Authorization": f"Bearer {DEEPSEEK_API_KEY}",
            "Content-Type": "application/json"
        }
        payload = {
            "model": "deepseek-chat",
            "messages": [
                {"role": "system", "content": "你是一个合同审核助手，擅长判断章节关系。"},
                {"role": "user", "content": prompt}
            ],
            "temperature": 0.0,
            "max_tokens": 10
        }
        response = requests.post(DEEPSEEK_API_URL, headers=headers, json=payload, timeout=10)
        response.raise_for_status()
        result = response.json()
        content = result["choices"][0]["message"]["content"].strip()
        print(f"[AI合并] 判断结果：{content}")
        return "是" in content
    except Exception as e:
        print(f"[AI合并] 判断失败：{e}")
        return False


def semantic_merge(chunks: list) -> list:
    """
    语义合并：根据内容相关性合并片段
    使用混合策略：关键词匹配 + AI判断
    """
    if len(chunks) <= 1:
        return chunks

    merged = []
    i = 0

    while i < len(chunks):
        current = chunks[i].copy()

        # 尝试与后续片段合并
        while i + 1 < len(chunks):
            next_chunk = chunks[i + 1]
            should_merge_result = False

            # 规则1：相邻小片段直接合并
            total_chars = current.get("char_count", 0) + next_chunk.get("char_count", 0)
            if total_chars < SMART_MERGE_THRESHOLD:
                print(f"[语义合并] 小片段合并：{current['title']} + {next_chunk['title']} ({total_chars}字符)")
                should_merge_result = True

            # 规则2：同语义分组
            elif not should_merge_result:
                group1 = get_semantic_group(current["title"])
                group2 = get_semantic_group(next_chunk["title"])
                if group1 and group1 == group2:
                    print(f"[语义合并] 同组合并 [{group1}]：{current['title']} + {next_chunk['title']}")
                    should_merge_result = True

            # 规则3：互补标题
            elif not should_merge_result:
                if are_complementary(current["title"], next_chunk["title"]):
                    print(f"[语义合并] 互补合并：{current['title']} + {next_chunk['title']}")
                    should_merge_result = True

            # 规则4：AI 判断（仅在前3个规则都不满足时）
            elif not should_merge_result:
                print(f"[语义合并] AI判断中：{current['title']} + {next_chunk['title']}")
                should_merge_result = ai_should_merge(current, next_chunk)

            if should_merge_result:
                # 执行合并
                current["content"] += "\n\n" + next_chunk["content"]
                current["char_count"] = current.get("char_count", 0) + next_chunk.get("char_count", 0)
                current["title"] += " + " + next_chunk["title"]
                if "full_title" in current and "full_title" in next_chunk:
                    current["full_title"] += " + " + next_chunk["full_title"]
                i += 1
            else:
                break

        merged.append(current)
        i += 1

    print(f"[语义合并] 从 {len(chunks)} 个片段合并为 {len(merged)} 个")
    return merged


def split_large_section(section: dict) -> list:
    """
    拆分超大章节（字符数 > MAX_CHUNK_CHARS）
    按子章节或段落拆分
    """
    import re

    content = section["content"]
    if len(content) <= MAX_CHUNK_CHARS:
        return [section]

    print(f"[大节拆分] 拆分超大章节：{section['title']} ({len(content)} 字符)")

    # 尝试按子章节拆分
    lines = content.split('\n')
    sub_sections = []
    current_sub = None

    for line in lines:
        is_sub, number, title_text = detect_sub_level_section(line.strip())

        if is_sub:
            if current_sub:
                sub_sections.append(current_sub)
            current_sub = {
                "number": section["number"] + "." + number,
                "title": title_text,
                "full_title": line.strip(),
                "content": "",
                "parent": section["title"]
            }
        elif current_sub:
            current_sub["content"] += line + "\n"
        else:
            # 没有子章节，按段落拆分
            if not current_sub:
                current_sub = {
                    "number": section["number"],
                    "title": section["title"],
                    "full_title": section["full_title"],
                    "content": "",
                    "parent": section["title"]
                }
            current_sub["content"] += line + "\n"

    if current_sub:
        sub_sections.append(current_sub)

    # 如果成功提取到子章节，返回子章节
    if len(sub_sections) > 1:
        for sub in sub_sections:
            sub["content"] = sub["content"].strip()
            sub["char_count"] = len(sub["content"])
        print(f"[大节拆分] 按子章节拆分为 {len(sub_sections)} 个片段")
        return sub_sections

    # 没有子章节，按段落和字符数拆分
    chunks = []
    current_chunk = ""
    current_count = 0

    for line in lines:
        line_count = len(line)
        if current_count + line_count > MAX_CHUNK_CHARS and current_count > MIN_CHUNK_CHARS:
            chunks.append({
                "number": section["number"],
                "title": section["title"] + f"(片段{len(chunks)+1})",
                "full_title": section["full_title"],
                "content": current_chunk.strip(),
                "char_count": current_count,
                "parent": section["title"]
            })
            current_chunk = line + "\n"
            current_count = line_count
        else:
            current_chunk += line + "\n"
            current_count += line_count

    if current_chunk.strip():
        chunks.append({
            "number": section["number"],
            "title": section["title"] + f"(片段{len(chunks)+1})",
            "full_title": section["full_title"],
            "content": current_chunk.strip(),
            "char_count": current_count,
            "parent": section["title"]
        })

    print(f"[大节拆分] 按段落拆分为 {len(chunks)} 个片段")
    return chunks


def smart_split_contract_with_tables(file_content: bytes, filename: str) -> list:
    """
    智能拆分合同（包含表格支持）

    阶段1：提取内容（段落 + 表格）
    阶段2：章节拆分
    阶段3：语义合并

    返回: [{"title": "...", "content": "...", "type": "section/table", ...}, ...]
    """
    from app.parsers.document_parser import extract_contract_with_tables

    print(f"\n{'='*60}")
    print(f"[智能拆分] 开始拆分合同：{filename}")
    print(f"{'='*60}\n")

    # 阶段1：提取内容
    print("[阶段1] 提取合同内容（段落 + 表格）...")
    extracted = extract_contract_with_tables(file_content, filename)
    text = extracted["text"]
    tables = extracted["tables"]

    print(f"[阶段1] 提取文本：{len(text)} 字符，表格：{len(tables)} 个\n")

    # 阶段2：拆分文本章节
    print("[阶段2] 拆分文本章节...")
    text_chunks = smart_split_contract(text)

    # 阶段3：处理表格
    print(f"\n[阶段3] 处理附件表格（{len(tables)} 个）...")

    table_chunks = []
    for table in tables:
        # 判断是否是附件表格
        is_attachment = any(kw in table["title"] for kw in ["附件", "Attachment"])

        if is_attachment:
            # 附件表格独立拆分
            table_chunks.append({
                "number": "附件",
                "title": table["title"],
                "full_title": table["title"],
                "content": table["content"],
                "char_count": table["char_count"],
                "type": "table",
                "rows": table["rows"],
                "cols": table["cols"]
            })
            print(f"  [表格] {table['title']} ({table['rows']}x{table['cols']}, {table['char_count']}字符)")
        else:
            # 非附件表格，尝试合并到文本片段
            # （暂时跳过，因为大部分表格都是附件）
            pass

    # 阶段4：合并小表格
    print(f"\n[阶段4] 合并小表格...")
    table_chunks = merge_small_tables(table_chunks)

    # 最终合并所有片段
    final_chunks = []
    for chunk in text_chunks:
        chunk["type"] = "section"
        final_chunks.append(chunk)
    for chunk in table_chunks:
        final_chunks.append(chunk)

    # 阶段5：对所有片段进行语义合并
    print(f"\n[阶段5] 语义合并（{len(final_chunks)} 个片段）...")
    final_chunks = semantic_merge(final_chunks)

    print(f"\n{'='*60}")
    print(f"[智能拆分] 完成！最终生成 {len(final_chunks)} 个片段")
    print(f"{'='*60}\n")

    # 打印摘要
    for i, chunk in enumerate(final_chunks):
        chunk_type = chunk.get("type", "section")
        type_label = "📋 文本" if chunk_type == "section" else "📊 表格"
        print(f"  片段{i+1}: {type_label} {chunk['title']} ({chunk.get('char_count', 0)} 字符)")

    return final_chunks


def merge_small_tables(tables: list) -> list:
    """
    合并小表格（字符数 < 500）
    """
    if not tables:
        return tables

    merged = []
    i = 0

    while i < len(tables):
        current = tables[i].copy()

        # 小表格合并
        while i + 1 < len(tables):
            next_table = tables[i + 1]

            # 只有都是小表格才合并
            if current["char_count"] >= 500 or next_table["char_count"] >= 500:
                break

            # 合并
            current["content"] += "\n\n" + next_table["content"]
            current["char_count"] += next_table["char_count"]
            current["title"] += " + " + next_table["title"]
            if "rows" in current:
                current["rows"] += next_table.get("rows", 0)
            i += 1

        merged.append(current)
        i += 1

    if len(tables) != len(merged):
        print(f"  [表格合并] {len(tables)} → {len(merged)} 个")

    return merged


def smart_split_contract(text: str) -> list:
    """
    智能拆分合同文本（两阶段）

    阶段1：章节拆分
      - 提取顶层章节
      - 合并小章节
      - 拆分大章节

    阶段2：语义合并
      - 同类型合并
      - 互补内容合并
      - AI 判断合并

    返回: [{"title": "...", "content": "...", "char_count": 100, ...}, ...]
    """
    print(f"\n{'='*60}")
    print(f"[智能拆分] 开始拆分合同，文本长度：{len(text)} 字符")
    print(f"{'='*60}\n")

    # 阶段1.1：提取顶层章节
    print("[阶段1.1] 提取顶层章节...")
    sections = extract_sections_from_text(text)

    if not sections:
        print("[智能拆分] 未检测到章节结构，使用传统拆分方式")
        return split_contract_fallback(text)

    # 阶段1.2：合并小章节
    print("[阶段1.2] 合并小章节...")
    sections = merge_small_sections(sections)

    # 阶段1.3：拆分大章节
    print("[阶段1.3] 拆分大章节...")
    final_chunks = []
    for section in sections:
        if section["char_count"] > MAX_CHUNK_CHARS:
            sub_chunks = split_large_section(section)
            final_chunks.extend(sub_chunks)
        else:
            final_chunks.append(section)

    # 阶段2：语义合并
    print(f"\n[阶段2] 语义合并（{len(final_chunks)} 个片段）...")
    final_chunks = semantic_merge(final_chunks)

    print(f"\n{'='*60}")
    print(f"[智能拆分] 完成！最终生成 {len(final_chunks)} 个片段")
    print(f"{'='*60}\n")

    # 打印摘要
    for i, chunk in enumerate(final_chunks):
        print(f"  片段{i+1}: {chunk['title']} ({chunk.get('char_count', 0)} 字符)")

    return final_chunks


def split_contract_fallback(text: str) -> list:
    """
    传统拆分方式（当无法检测章节结构时使用）
    保留原有的分隔符逻辑
    """
    if len(text) <= MAX_CHUNK_CHARS_OLD:
        print(f"[传统拆分] 文本长度 {len(text)} <= {MAX_CHUNK_CHARS_OLD}，无需切分")
        return [{"title": "全文", "content": text, "char_count": len(text)}]

    print(f"[传统拆分] 开始按分隔符切分，文本长度：{len(text)} 字符")

    chunks = []
    start = 0
    min_segment_length = int(MAX_CHUNK_CHARS_OLD * 0.8)

    # 分隔符优先级（从强到弱）
    delimiters = ['\n\n', '\n', '。', '！', '？', '；', '.', '!', '?', ';']

    while start < len(text):
        end = start + MAX_CHUNK_CHARS_OLD

        if end >= len(text):
            chunks.append({"title": f"片段{len(chunks)+1}", "content": text[start:], "char_count": len(text[start:])})
            break

        # 寻找合适的分隔符
        found_delimiter = False
        for delimiter in delimiters:
            search_start = start + min_segment_length
            search_end = end
            pos = text.rfind(delimiter, search_start, search_end)

            if pos != -1:
                end = pos + len(delimiter)
                found_delimiter = True
                break

        if not found_delimiter:
            end = start + MAX_CHUNK_CHARS_OLD

        chunk = text[start:end]
        chunks.append({"title": f"片段{len(chunks)+1}", "content": chunk, "char_count": len(chunk)})
        print(f"[传统拆分] 生成片段 {len(chunks)}，长度：{len(chunk)} 字符")

        start = end - OVERLAP_CHARS

        if start >= len(text) or start <= 0:
            break

    print(f"[传统拆分] 完成，共生成 {len(chunks)} 个片段")
    return chunks


def split_contract(text: str) -> list:
    """
    智能切分合同文本（兼容接口）
    :param text: 合同文本
    :return: 切分后的片段列表
    """
    return smart_split_contract(text)
    """
    智能切分合同文本
    :param text: 合同文本
    :return: 切分后的片段列表
    """
    if len(text) <= MAX_CHUNK_CHARS:
        print(f"[切分] 文本长度 {len(text)} <= {MAX_CHUNK_CHARS}，无需切分")
        return [text]
    
    print(f"[切分] 开始智能切分，文本长度：{len(text)} 字符")
    
    chunks = []
    start = 0
    min_segment_length = int(MAX_CHUNK_CHARS * 0.8)
    
    # 分隔符优先级（从强到弱）
    delimiters = ['\n\n', '\n', '。', '！', '？', '；', '.', '!', '?', ';']
    
    while start < len(text):
        end = start + MAX_CHUNK_CHARS
        
        if end >= len(text):
            chunks.append(text[start:])
            break
        
        # 寻找合适的分隔符
        found_delimiter = False
        for delimiter in delimiters:
            # 在 [start + min_segment_length, end] 范围内查找分隔符
            search_start = start + min_segment_length
            search_end = end
            
            # 从后往前找，优先选择靠近 end 的分隔符
            pos = text.rfind(delimiter, search_start, search_end)
            
            if pos != -1:
                # 找到分隔符，调整 end 到分隔符之后
                end = pos + len(delimiter)
                found_delimiter = True
                break
        
        # 如果没找到合适的分隔符，直接截断
        if not found_delimiter:
            end = start + MAX_CHUNK_CHARS
        
        chunk = text[start:end]
        chunks.append(chunk)
        print(f"[切分] 生成片段 {len(chunks)}，长度：{len(chunk)} 字符")
        
        # 更新 start，保留重叠区域
        start = end - OVERLAP_CHARS
        
        # 防止无限循环
        if start >= len(text) or start <= 0:
            break
    
    print(f"[切分] 完成，共生成 {len(chunks)} 个片段")
    return chunks

def _get_system_message(standpoint: str = "liandong") -> str:
    standpoint_msgs = {
        "liandong": "你是一个专业的法务审核助手，代表联东集团（出租方/甲方/园区运营方）的利益，擅长合同风险分析和给出修改建议。",
        "counterparty": "你是一个专业的法务审核助手，代表合同相对方（承租方/乙方/供应商等）的利益，擅长合同风险分析和给出修改建议。",
        "neutral": "你是一个专业的法务审核助手，以中立第三方视角审核合同，兼顾双方利益平衡，擅长合同风险分析和给出修改建议。"
    }
    return standpoint_msgs.get(standpoint, standpoint_msgs["liandong"])


def call_deepseek_api(prompt: str, standpoint: str = "liandong") -> str:
    if USE_MOCK:
        return """一、风险审核明细
1. 风险等级：【中】- 【风险来源：常识】- 涉及条款：租金支付
   风险描述：合同中未明确租金支付的具体日期和逾期责任。
   修改建议：建议明确约定每月几日前支付租金，并约定逾期违约金比例。

2. 风险等级：【高】- 【风险来源：联东业务经验】- 涉及条款：物业费标准
   风险描述：合同中物业费标准与联东园区常规标准不符。
   修改建议：建议调整为联东园区标准物业费 XX 元/平米/月。

二、总体审核意见
该合同整体框架合理，但存在部分风险条款需要修改。建议重点修改租金支付条款和物业费标准后再签署。
"""
    
    if not DEEPSEEK_API_KEY:
        print("[API 错误] DeepSeek API Key 未配置")
        raise HTTPException(status_code=500, detail="DeepSeek API Key 未配置")

    headers = {
        "Authorization": f"Bearer {DEEPSEEK_API_KEY}",
        "Content-Type": "application/json"
    }

    payload = {
        "model": "deepseek-chat",
        "messages": [
            {"role": "system", "content": _get_system_message(standpoint)},
            {"role": "user", "content": prompt}
        ],
        "temperature": 0.1,
        "stream": False
    }

    print(f"[API] 正在调用 DeepSeek API，提示词长度：{len(prompt)}，超时：60秒")
    start = time.time()
    try:
        response = requests.post(DEEPSEEK_API_URL, headers=headers, json=payload, timeout=60)
        elapsed = time.time() - start
        print(f"[API] 响应状态码：{response.status_code}，耗时：{elapsed:.2f} 秒")
        response.raise_for_status()
        result = response.json()
        content = result["choices"][0]["message"]["content"]
        print(f"[API] 成功获取审核结果，长度：{len(content)} 字符")
        return content
    except requests.exceptions.RequestException as e:
        print(f"[API] 请求异常：{str(e)}")
        raise HTTPException(status_code=500, detail=f"调用 DeepSeek API 失败：{str(e)}")
    except (KeyError, IndexError) as e:
        print(f"[API] 响应解析异常：{str(e)}")
        raise HTTPException(status_code=500, detail=f"解析 DeepSeek API 响应失败：{str(e)}")

def call_deepseek_api_stream(prompt: str, standpoint: str = "liandong"):
    if USE_MOCK:
        print("[API] 使用 Mock 模式（测试）")
        mock_response = """一、风险审核明细
1. 风险等级：【中】- 【风险来源：常识】- 涉及条款：租金支付
   风险描述：合同中未明确租金支付的具体日期和逾期责任。
   修改建议：建议明确约定每月几日前支付租金，并约定逾期违约金比例。

2. 风险等级：【高】- 【风险来源：联东业务经验】- 涉及条款：物业费标准
   风险描述：合同中物业费标准与联东园区常规标准不符。
   修改建议：建议调整为联东园区标准物业费 XX 元/平米/月。

二、总体审核意见
该合同整体框架合理，但存在部分风险条款需要修改。建议重点修改租金支付条款和物业费标准后再签署。
"""
        for char in mock_response:
            yield char
            time.sleep(0.05)
        return
    
    if not DEEPSEEK_API_KEY:
        print("[API 错误] DeepSeek API Key 未配置")
        raise HTTPException(status_code=500, detail="DeepSeek API Key 未配置")

    headers = {
        "Authorization": f"Bearer {DEEPSEEK_API_KEY}",
        "Content-Type": "application/json"
    }

    payload = {
        "model": "deepseek-chat",
        "messages": [
            {"role": "system", "content": _get_system_message(standpoint)},
            {"role": "user", "content": prompt}
        ],
        "temperature": 0.1,
        "stream": True
    }

    print(f"[API] 正在调用 DeepSeek API (流式)，提示词长度：{len(prompt)}")
    start = time.time()
    try:
        response = requests.post(DEEPSEEK_API_URL, headers=headers, json=payload, timeout=120, stream=True)
        response.raise_for_status()
        print(f"[API] 流式响应连接成功")
        
        for line in response.iter_lines():
            if line:
                line_str = line.decode('utf-8').strip()
                if line_str.startswith('data: '):
                    data = line_str[5:]
                    if data == '[DONE]':
                        print(f"[API] 流式响应结束，耗时：{time.time()-start:.2f} 秒")
                        break
                    try:
                        import json
                        result = json.loads(data)
                        if 'choices' in result and len(result['choices']) > 0:
                            delta = result['choices'][0].get('delta', {})
                            content = delta.get('content', '')
                            if content:
                                yield content
                    except json.JSONDecodeError:
                        continue
    except requests.exceptions.RequestException as e:
        print(f"[API] 流式请求异常：{str(e)}")
        raise HTTPException(status_code=500, detail=f"调用 DeepSeek API 失败：{str(e)}")

def audit_chunk(chunk_text: str, chunk_index: int, total_chunks: int, standpoint: str = "liandong") -> str:
    """审核单个片段"""
    print(f"[分拆审核] 正在分析第 {chunk_index+1} 个片段，共 {total_chunks} 个片段")
    prompt = build_audit_prompt(chunk_text, standpoint)
    result = call_deepseek_api(prompt, standpoint)
    print(f"[分拆审核] 第 {chunk_index+1} 个片段审核完成")
    return result

def audit_contract(file_content: bytes, filename: str, standpoint: str = "liandong") -> str:
    from app.parsers.document_parser import extract_contract_text
    print(f"[审核流程] 开始处理文件：{filename}")
    # 1. 提取文本
    contract_text = extract_contract_text(file_content, filename)
    if not contract_text or len(contract_text.strip()) < 20:
        print(f"[审核流程] 文本内容过少，长度：{len(contract_text) if contract_text else 0}")
        raise HTTPException(status_code=400, detail="文件内容过少或无法解析，请检查文件是否完整。")
    print(f"[审核流程] 文本提取成功，长度：{len(contract_text)} 字符")
    # 2. 构建提示词
    prompt = build_audit_prompt(contract_text, standpoint)
    # 3. 调用API
    result = call_deepseek_api(prompt, standpoint)
    print(f"[审核流程] 审核完成，结果长度：{len(result)} 字符")
    return result

def audit_contract_with_rules(file_content: bytes, filename: str, standpoint: str = "liandong") -> dict:
    from app.parsers.document_parser import extract_contract_text
    from app.core.rules import run_rule_audit
    
    print(f"[审核流程] 开始处理文件：{filename}")
    
    # 1. 提取文本
    contract_text = extract_contract_text(file_content, filename)
    if not contract_text or len(contract_text.strip()) < 20:
        print(f"[审核流程] 文本内容过少，长度：{len(contract_text) if contract_text else 0}")
        raise HTTPException(status_code=400, detail="文件内容过少或无法解析，请检查文件是否完整。")
    print(f"[审核流程] 文本提取成功，长度：{len(contract_text)} 字符")
    
    # 2. 规则审核
    print(f"[审核流程] 开始规则审核...")
    rule_results = run_rule_audit(contract_text)
    print(f"[审核流程] 规则审核完成，发现 {len(rule_results)} 个问题")
    
    # 3. LLM 审核
    print(f"[审核流程] 开始 LLM 审核...")
    prompt = build_audit_prompt(contract_text, standpoint)
    llm_result = call_deepseek_api(prompt, standpoint)
    print(f"[审核流程] LLM 审核完成，结果长度：{len(llm_result)} 字符")

    return {
        "rule_audit": rule_results,
        "llm_audit": llm_result
    }

def audit_contract_stream_with_rules(file_content: bytes, filename: str, standpoint: str = "liandong"):
    from app.parsers.document_parser import extract_contract_text
    from app.core.rules import run_rule_audit
    
    print(f"[审核流程] 开始处理文件(流式)：{filename}")
    
    # 1. 提取文本
    contract_text = extract_contract_text(file_content, filename)
    if not contract_text or len(contract_text.strip()) < 20:
        print(f"[审核流程] 文本内容过少，长度：{len(contract_text) if contract_text else 0}")
        raise HTTPException(status_code=400, detail="文件内容过少或无法解析，请检查文件是否完整。")
    print(f"[审核流程] 文本提取成功，长度：{len(contract_text)} 字符")
    
    # 2. 规则审核
    print(f"[审核流程] 开始规则审核...")
    rule_results = run_rule_audit(contract_text)
    print(f"[审核流程] 规则审核完成，发现 {len(rule_results)} 个问题")
    
    # 生成规则审核结果的 HTML
    rule_html = "<h3>📋 规则审核结果</h3>"
    if rule_results:
        rule_html += "<div style='margin-bottom: 20px; padding: 15px; background: #fff3cd; border-radius: 8px;'>"
        rule_html += f"<p><strong>发现 {len(rule_results)} 个潜在问题：</strong></p>"
        rule_html += "<ul style='margin: 0; padding-left: 20px;'>"
        for rule in rule_results:
            level_color = "red" if rule["level"] == "高" else "orange" if rule["level"] == "中" else "blue"
            rule_html += f"<li style='margin: 8px 0;'>"
            rule_html += f"<span style='color: #666; font-size: 0.85em; background: #eee; padding: 2px 6px; border-radius: 4px;'>规则 {rule['id']}</span> "
            rule_html += f"<span style='color: {level_color}; font-weight: bold;'>【{rule['level']}】</span> "
            rule_html += f"<strong>{rule['name']}</strong><br>"
            rule_html += f"<span style='color: #666; font-size: 0.9em;'>{rule['description']}</span><br>"
            rule_html += f"<span style='color: #27ae60; font-size: 0.9em;'>建议：{rule['suggestion']}</span>"
            rule_html += "</li>"
        rule_html += "</ul></div>"
    else:
        rule_html += "<div style='margin-bottom: 20px; padding: 15px; background: #d4edda; border-radius: 8px;'>"
        rule_html += "<p><strong>✅ 规则审核通过，未发现明显问题</strong></p></div>"
    
    # 输出规则审核结果
    yield rule_html
    yield "<hr style='margin: 20px 0; border: none; border-top: 1px solid #ddd;'>"
    
    # 3. LLM 审核（流式输出）
    print(f"[审核流程] 开始 LLM 审核...")
    prompt = build_audit_prompt(contract_text, standpoint)

    yield "<h3>🤖 AI 智能审核结果</h3>"

    for chunk in call_deepseek_api_stream(prompt, standpoint):
        chunk_html = chunk.replace("\n", "<br>")
        yield chunk_html

def audit_contract_chunked_stream(file_content: bytes, filename: str, standpoint: str = "liandong"):
    """
    分拆审核流式接口
    1. 切分合同为多个片段
    2. 并发审核所有片段
    3. 汇总结果并流式输出
    """
    from app.parsers.document_parser import extract_contract_text
    from app.core.rules import run_rule_audit
    
    print(f"[分拆审核] 开始处理文件：{filename}")
    
    # 1. 提取文本
    contract_text = extract_contract_text(file_content, filename)
    if not contract_text or len(contract_text.strip()) < 20:
        print(f"[分拆审核] 文本内容过少，长度：{len(contract_text) if contract_text else 0}")
        raise HTTPException(status_code=400, detail="文件内容过少或无法解析，请检查文件是否完整。")
    print(f"[分拆审核] 文本提取成功，长度：{len(contract_text)} 字符")
    
    # 2. 规则审核
    print(f"[分拆审核] 开始规则审核...")
    rule_results = run_rule_audit(contract_text)
    print(f"[分拆审核] 规则审核完成，发现 {len(rule_results)} 个问题")
    
    # 生成规则审核结果的 HTML
    rule_html = "<h3>📋 规则审核结果</h3>"
    if rule_results:
        rule_html += "<div style='margin-bottom: 20px; padding: 15px; background: #fff3cd; border-radius: 8px;'>"
        rule_html += f"<p><strong>发现 {len(rule_results)} 个潜在问题：</strong></p>"
        rule_html += "<ul style='margin: 0; padding-left: 20px;'>"
        for rule in rule_results:
            level_color = "red" if rule["level"] == "高" else "orange" if rule["level"] == "中" else "blue"
            rule_html += f"<li style='margin: 8px 0;'>"
            rule_html += f"<span style='color: #666; font-size: 0.85em; background: #eee; padding: 2px 6px; border-radius: 4px;'>规则 {rule['id']}</span> "
            rule_html += f"<span style='color: {level_color}; font-weight: bold;'>【{rule['level']}】</span> "
            rule_html += f"<strong>{rule['name']}</strong><br>"
            rule_html += f"<span style='color: #666; font-size: 0.9em;'>{rule['description']}</span><br>"
            rule_html += f"<span style='color: #27ae60; font-size: 0.9em;'>建议：{rule['suggestion']}</span>"
            rule_html += "</li>"
        rule_html += "</ul></div>"
    else:
        rule_html += "<div style='margin-bottom: 20px; padding: 15px; background: #d4edda; border-radius: 8px;'>"
        rule_html += "<p><strong>✅ 规则审核通过，未发现明显问题</strong></p></div>"
    
    # 输出规则审核结果
    yield rule_html
    yield "<hr style='margin: 20px 0; border: none; border-top: 1px solid #ddd;'>"
    
    # 3. 智能切分（包含表格）
    chunks = smart_split_contract_with_tables(file_content, filename)
    total_chunks = len(chunks)

    # 3.5 AI判空（两层判空：扫描+审核）
    yield "<h3>🔍 AI 两层空白项检测</h3>"
    yield "<div style='margin-bottom: 20px; padding: 15px; background: #e8f4fd; border-radius: 8px;'>"
    yield "<p>正在进行<strong>两层AI判空</strong>：第一层扫描候选项 → 第二层审核确认...</p>"
    yield "</div>"

    # 推断合同类型（从文件名或内容）
    contract_type = ""
    if "保安" in filename:
        contract_type = "保安服务合同"
    elif "物业" in filename:
        contract_type = "物业服务合同"
    elif "租赁" in filename:
        contract_type = "租赁合同"
    elif "采购" in filename:
        contract_type = "采购合同"

    blank_results = detect_blanks_for_chunks_two_layer(chunks, contract_text, contract_type)

    # 输出空白项检测结果
    if blank_results["total"] > 0:
        yield "<div style='margin-bottom: 20px; padding: 15px; background: #fff3cd; border-left: 4px solid #ffc107; border-radius: 4px;'>"
        yield f"<p><strong>⚠️ 发现 {blank_results['total']} 个需要关注的空白项</strong></p>"

        for chunk_title, blanks in blank_results["by_chunk"].items():
            yield f"<details style='margin: 10px 0;'>"
            yield f"<summary style='cursor: pointer; font-weight: bold;'>📄 {chunk_title} ({len(blanks)}项)</summary>"
            yield "<ul style='margin: 10px 0; padding-left: 20px;'>"
            for blank in blanks:
                confidence = blank.get("confidence", "中")
                confidence_color = "red" if confidence == "高" else "orange" if confidence == "中" else "gray"
                verified = blank.get("verified", False)
                verified_badge = " ✅" if verified else ""
                yield f"<li style='margin: 5px 0;'>"
                yield f"<span style='color: {confidence_color}; font-size: 0.8em;'>[{confidence}]{verified_badge}</span> "
                yield f"<strong>{blank.get('field', '未知字段')}</strong>: "
                yield f"{blank.get('current', '空')} - {blank.get('reason', '')}"
                yield "</li>"
            yield "</ul>"
            yield "</details>"

        yield "</div>"
    else:
        yield "<div style='margin-bottom: 20px; padding: 15px; background: #d4edda; border-left: 4px solid #28a745; border-radius: 4px;'>"
        yield "<p>✅ 未发现明显的空白项，合同填写完整</p>"
        yield "</div>"

    yield "<hr style='margin: 20px 0; border: none; border-top: 1px solid #ddd;'>"

    # 如果只有一个片段，直接审核
    if total_chunks == 1:
        yield "<h3>🤖 AI 智能审核结果</h3>"
        prompt = build_audit_prompt(contract_text, standpoint)
        for chunk in call_deepseek_api_stream(prompt, standpoint):
            chunk_html = chunk.replace("\n", "<br>")
            yield chunk_html
        return
    
    # 4. 并发审核所有片段
    yield f"<h3>⚡ 正在分拆审核（共 {total_chunks} 个片段）</h3>"
    yield "<div style='margin-bottom: 20px; padding: 15px; background: #e3f2fd; border-radius: 8px;'>"
    yield f"<p>正在并发审核 {total_chunks} 个片段，请稍候...</p>"
    yield "</div>"

    # 使用线程池并发审核
    chunk_results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(total_chunks, 10)) as executor:
        # 提交所有任务
        future_to_chunk = {}
        for i, chunk in enumerate(chunks):
            chunk_content = chunk["content"] if isinstance(chunk, dict) else chunk
            future = executor.submit(audit_chunk, chunk_content, i, total_chunks, standpoint)
            future_to_chunk[future] = i

        # 收集结果
        results_dict = {}
        for future in concurrent.futures.as_completed(future_to_chunk):
            i = future_to_chunk[future]
            try:
                result = future.result()
                results_dict[i] = result
            except Exception as e:
                print(f"[分拆审核] 片段 {i+1} 审核出错: {e}")
                results_dict[i] = f"片段{i+1}审核失败: {str(e)}"

        # 按原始顺序排序结果
        chunk_results = [results_dict[i] for i in sorted(results_dict.keys())]

    yield "<div style='margin-bottom: 20px; padding: 15px; background: #d4edda; border-radius: 8px;'>"
    yield f"<p>✅ 所有片段审核完成！</p>"
    yield "</div>"
    yield "<hr style='margin: 20px 0; border: none; border-top: 1px solid #ddd;'>"
    
    # 5. 汇总审核结果
    yield "<h3>📊 汇总审核报告</h3>"
    yield "<div style='margin-bottom: 15px; padding: 10px; background: #f3e5f5; border-radius: 8px;'>"
    yield "<p>正在生成汇总报告...</p>"
    yield "</div>"
    
    summary_prompt = build_summary_prompt(chunk_results, standpoint)

    # 6. 流式输出汇总结果
    for chunk in call_deepseek_api_stream(summary_prompt, standpoint):
        chunk_html = chunk.replace("\n", "<br>")
        yield chunk_html
    
    print(f"[分拆审核] 完成")


# ==================== 新增：分段审核功能 ====================

import re
from docx import Document
from io import BytesIO
from typing import List, Dict, Any


def extract_document_sections(file_content: bytes, filename: str) -> List[Dict[str, Any]]:
    """
    从Word文档中提取分段（按大标题）
    返回: [{"title": "标题", "paragraph_index": 段落索引, "content": "内容", "start": 开始索引, "end": 结束索引}]
    """
    print(f"[分段提取] 开始提取文档分段: {filename}")

    ext = filename.split(".")[-1].lower()
    if ext != "docx":
        print(f"[分段提取] 非Word文档，返回单段")
        return [{"title": "全文", "paragraph_index": 0, "content": str(file_content, "utf-8", errors="ignore"), "start": 0, "end": len(file_content)}]

    try:
        doc = Document(BytesIO(file_content))

        # 标题模式
        title_patterns = [
            r'^[一二三四五六七八九十]+[、\.]\s*(.+)$',
            r'^\d+[、\.]\s*(.+)$',
            r'^第[一二三四五六七八九十]+[章节条款篇]\s*(.+)$',
        ]

        sections = []
        current_section = None
        section_start = 0

        for i, para in enumerate(doc.paragraphs):
            text = para.text.strip()
            if not text:
                continue

            # 检查是否是标题
            is_title = False
            title_text = text
            for pattern in title_patterns:
                match = re.match(pattern, text)
                if match:
                    is_title = True
                    title_text = match.group(1) if match.groups() else text
                    break

            if is_title:
                # 保存上一个section
                if current_section:
                    current_section["end"] = i - 1
                    sections.append(current_section)

                # 开始新的section
                current_section = {
                    "title": title_text,
                    "full_title": text,
                    "paragraph_index": i,
                    "start": i,
                    "end": i,
                    "content": text + "\n"
                }
                section_start = i
            elif current_section:
                # 添加到当前section
                current_section["content"] += text + "\n"
                current_section["end"] = i

        # 保存最后一个section
        if current_section:
            sections.append(current_section)

        print(f"[分段提取] 提取到 {len(sections)} 个分段")
        return sections

    except Exception as e:
        print(f"[分段提取] 提取失败: {e}")
        return [{"title": "全文", "paragraph_index": 0, "content": "提取失败", "start": 0, "end": 0}]


def audit_contract_with_location(file_content: bytes, filename: str, standpoint: str = "liandong") -> Dict[str, Any]:
    """
    带位置信息的合同审核
    返回结构化的审核结果，包含位置标记
    """
    print(f"[审核流程] 开始分段审核: {filename}")

    # 提取分段
    sections = extract_document_sections(file_content, filename)

    result = {
        "file_type": filename.split(".")[-1].lower(),
        "can_edit": (filename.split(".")[-1].lower() == "docx"),
        "sections": [],
        "total_issues": 0
    }

    # 对每个分段进行审核
    for section in sections:
        print(f"[审核流程] 审核分段: {section['title']}")

        # 构建提示词
        standpoint_instruction = _get_standpoint_instruction(standpoint)
        prompt = f"""
你是一位资深的合同审核专家，精通中国《民法典》及商业惯例，并且熟悉联东园区的业务规则。

{standpoint_instruction}

【审核任务】
请对以下合同段落进行审核，识别风险点并给出修改建议。

【联东业务经验库】
{LIANDONG_KNOWLEDGE}

【合同段落】
标题：{section['full_title']}
内容：{section['content'][:2000]}

【输出格式要求】
请以JSON格式返回，包含以下字段：
{{
  "issues": [
    {{
      "type": "风险",
      "level": "高/中/低",
      "message": "问题描述",
      "suggestion": "修改建议",
      "original_text": "相关原文"
    }}
  ]
}}

只返回JSON，不要有其他内容。
"""

        try:
            # 调用LLM
            llm_result = call_deepseek_api(prompt, standpoint)

            # 解析结果（简单处理，实际应该让LLM直接返回JSON）
            issues = []

            # 检测风险关键词
            if "风险" in llm_result or "建议" in llm_result:
                issues.append({
                    "type": "风险",
                    "level": "中",
                    "message": "请查看详细审核意见",
                    "suggestion": llm_result[:200] + "...",
                    "original_text": section['full_title']
                })

            section_result = {
                "title": section["title"],
                "paragraph_index": section["paragraph_index"],
                "issues": issues,
                "issue_count": len(issues)
            }

            result["sections"].append(section_result)
            result["total_issues"] += len(issues)

        except Exception as e:
            print(f"[审核流程] 分段审核出错: {e}")
            section_result = {
                "title": section["title"],
                "paragraph_index": section["paragraph_index"],
                "issues": [],
                "error": str(e)
            }
            result["sections"].append(section_result)

    print(f"[审核流程] 审核完成，共 {result['total_issues']} 个问题")
    return result


def build_sectioned_audit_prompt(sections: List[Dict[str, Any]], blanks: List[Dict[str, Any]]) -> str:
    """
    构建分段审核提示词
    """
    blank_info = ""
    if blanks:
        blank_info = f"\n\n【空白项检测】\n发现 {len(blanks)} 个空白项需要填写。"

    sections_text = "\n\n".join([
        f"【{s['title']}】\n{s.get('content', '')[:500]}"
        for s in sections[:5]  # 限制前5个分段
    ])

    prompt = f"""
你是一位资深的合同审核专家，精通中国《民法典》及商业惯例，并且熟悉联东园区的业务规则。

【审核任务】
请对以下合同进行分段审核，识别每段的风险点并给出修改建议。

【联东业务经验库】
{LIANDONG_KNOWLEDGE}
{blank_info}

【合同内容】
{sections_text}

【输出格式要求】
1. 按分段列出审核意见
2. 每个问题包含：风险等级、问题描述、修改建议
3. 语言专业、严谨、易懂
"""

    return prompt


# ==================== 两层AI判空 ====================

def detect_blanks_layer_one(chunk: dict, contract_type: str = "") -> list:
    """
    第一层AI：扫描片段，找出所有可能的空白项（候选项）
    宁可多找，不要漏掉
    """
    if not DEEPSEEK_API_KEY:
        print("[判空L1] API Key 未配置，跳过")
        return []

    chunk_title = chunk.get("title", "")
    chunk_content = chunk.get("content", "")
    chunk_type = chunk.get("type", "section")

    type_context = "合同附件表格" if chunk_type == "table" else f"合同【{chunk_title}】部分"

    prompt = f"""扫描以下合同片段，找出所有可能需要填写但未填写的空白项。

【原则】宁可多找，不要漏掉。

【空白形式】
1. 完全空白：字段名后无内容
2. 占位符：XXX、_____、（待填写）、[ ]等
3. 大量空格但内容很少
4. 不完整值：如"岁以下"、"元/月"缺少数额
5. 表格空单元格

【合同类型】{contract_type or "通用"}
【片段类型】{type_context}
【标题】{chunk_title}
【内容】{chunk_content[:3000]}

【输出格式】JSON数组：
[{{"field":"字段名","position":"位置","current":"当前内容","reason":"原因"}}]

返回��数组[]表示无空白项。"""

    try:
        print(f"[判空L1] 扫描: {chunk_title}")

        response = requests.post(
            DEEPSEEK_API_URL,
            headers={
                "Authorization": f"Bearer {DEEPSEEK_API_KEY}",
                "Content-Type": "application/json"
            },
            json={
                "model": "deepseek-chat",
                "messages": [
                    {"role": "system", "content": "你是合同审核助手，扫描找出所有可能的空白项。宁可多找不要漏掉。"},
                    {"role": "user", "content": prompt}
                ],
                "temperature": 0.0,
                "response_format": {"type": "json_object"}
            },
            timeout=60
        )
        response.raise_for_status()
        result = response.json()

        import json
        candidates = json.loads(result["choices"][0]["message"]["content"].strip())

        if isinstance(candidates, dict):
            candidates = [candidates]
        elif not isinstance(candidates, list):
            candidates = []

        for c in candidates:
            c["chunk_title"] = chunk_title
            c["chunk_type"] = chunk_type
            c["layer"] = 1
            c["confidence"] = "待审核"

        print(f"[判空L1] 发现 {len(candidates)} 个候选项")
        return candidates

    except Exception as e:
        print(f"[判空L1] 失败: {e}")
        return []


def detect_blanks_layer_two(candidates: list, contract_text: str, contract_type: str = "") -> list:
    """
    第二层AI：审核候选项，判断是否真的需要填写
    只保留真正需要填写的核心字段
    """
    if not candidates or not DEEPSEEK_API_KEY:
        print("[判空L2] 跳过第二层审核")
        return candidates

    print(f"[判空L2] 审核候选项: {len(candidates)} 个")

    if len(candidates) > 30:
        candidates = candidates[:30]
        print(f"[判空L2] 候选项过多，只取前30个")

    candidates_text = "\n".join([
        f"{i+1}. {c.get('field','未知')} | {c.get('position','')} | {c.get('current','')[:30]} | {c.get('reason','')}"
        for i, c in enumerate(candidates)
    ])

    max_len = 4000
    contract_text = contract_text[:max_len] + "..." if len(contract_text) > max_len else contract_text

    prompt = f"""审核以下"候选空白项"，只保留真正需要填写的核心字段。

【合同类型】{contract_type or "通用"}

【候选项】
{candidates_text}

【核心字段标准】
1. 合同效力：编号、日期、当事人名称
2. 法律必备：期限、内容、金额、违约责任
3. 业务关键：地址、标准、数量
4. 人员要求：年龄、资质、证书

【可忽略】
1. 备注栏、说明栏、补充条款
2. 表头、标题
3. 明确标注"可选"、"无需填写"
4. 合同正文已有约定值的占位符

【输出格式】JSON数组，返回需要填写的候选项索引：
[0, 2, 5]

空数组[]表示都不需要填写。"""

    try:
        response = requests.post(
            DEEPSEEK_API_URL,
            headers={
                "Authorization": f"Bearer {DEEPSEEK_API_KEY}",
                "Content-Type": "application/json"
            },
            json={
                "model": "deepseek-chat",
                "messages": [
                    {"role": "system", "content": "你是合同审核助手，严格审核空白项，只保留必须填写的重要字段。"},
                    {"role": "user", "content": prompt}
                ],
                "temperature": 0.0,
                "response_format": {"type": "json_object"}
            },
            timeout=60
        )
        response.raise_for_status()
        result = response.json()

        import json
        indices = json.loads(result["choices"][0]["message"]["content"].strip())

        if not isinstance(indices, list):
            indices = []

        verified = []
        for i in indices:
            if i < len(candidates):
                c = candidates[i].copy()
                c["layer"] = 2
                c["confidence"] = "高"
                c["verified"] = True
                verified.append(c)

        print(f"[判空L2] 保留 {len(verified)} 个空白项")
        return verified

    except Exception as e:
        print(f"[判空L2] 失败: {e}，返回全部候选项")
        for c in candidates:
            c["confidence"] = "低"
            c["verified"] = False
        return candidates


def detect_blanks_for_chunks_two_layer(chunks: list, contract_text: str, contract_type: str = "") -> dict:
    """
    两层AI判空：第一层扫描候选项，第二层审核确认

    Args:
        chunks: 片段列表
        contract_text: 合同全文（用于第二层审核）
        contract_type: 合同类型

    Returns:
        {"total": 总数, "by_chunk": {chunk_title: [blanks]}, "all": [all_blanks]}
    """
    if not chunks:
        return {"total": 0, "by_chunk": {}, "all": []}

    print(f"\n[两层判空] 开始检测 {len(chunks)} 个片段...")

    all_candidates = []

    # 第一层：并发扫描所有片段
    print(f"[两层判空] === 第一层：扫描候选项 ===")
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(len(chunks), 10)) as executor:
        futures = {executor.submit(detect_blanks_layer_one, chunk, contract_type): chunk for chunk in chunks}

        for future in concurrent.futures.as_completed(futures):
            chunk = futures[future]
            try:
                candidates = future.result()
                if candidates:
                    all_candidates.extend(candidates)
            except Exception as e:
                print(f"[两层判空] 第一层出错: {e}")

    print(f"[两层判空] 第一层完成，发现 {len(all_candidates)} 个候选项")

    if not all_candidates:
        print(f"[两层判空] 无候选项，跳过第二层")
        return {"total": 0, "by_chunk": {}, "all": []}

    # 第二层：审核所有候选项
    print(f"[两层判空] === 第二层：审核候选项 ===")
    verified_blanks = detect_blanks_layer_two(all_candidates, contract_text, contract_type)

    # 按chunk分组
    blanks_by_chunk = {}
    for blank in verified_blanks:
        chunk_title = blank.get("chunk_title", "未知")
        if chunk_title not in blanks_by_chunk:
            blanks_by_chunk[chunk_title] = []
        blanks_by_chunk[chunk_title].append(blank)

    result = {
        "total": len(verified_blanks),
        "by_chunk": blanks_by_chunk,
        "all": verified_blanks
    }

    print(f"[两层判空] 完成，最终确认 {result['total']} 个空白项\n")
    return result


# ==================== AI 二次确认模板差异 ====================

def ai_confirm_template_consistency(template_titles: list, uploaded_titles: list, similarity: float) -> dict:
    """
    使用 AI 判断模板标题差异是否属于"使用了正确的模板，只是表述不同"

    Args:
        template_titles: 模板的标题列表
        uploaded_titles: 上传文档的标题列表
        similarity: Jaccard 相似度

    Returns:
        {
            "consistent": bool,  # True 表示一致，False 表示不一致
            "reason": str,      # AI 的判断理由
            "confidence": str    # 置信度：高/中/低
        }
    """
    template_set = set(template_titles)
    uploaded_set = set(uploaded_titles)

    # ��出差异部分
    missing_in_uploaded = template_set - uploaded_set  # 模板有但上传没有
    extra_in_uploaded = uploaded_set - template_set    # 上传有但模板没有

    # 如果没有差异，直接返回一致
    if not missing_in_uploaded and not extra_in_uploaded:
        return {
            "consistent": True,
            "reason": "标题结构完全一致",
            "confidence": "高"
        }

    # 构建提示词
    prompt = f"""你是一位资深的合同审核专家，擅长判断合同结构是否一致。

【任务】
请判断以下两个合同的标题结构是否属于"使用了正确的模板，只是表述不同"。

【模板标题】
{chr(10).join(f"- {t}" for t in template_titles)}

【上传文档标题】
{chr(10).join(f"- {t}" for t in uploaded_titles)}

【标题相似度】
{similarity:.1%}

【差异分析】
模板中有但上传文档中没有的标题：
{chr(10).join(f"- {t}" for t in missing_in_uploaded) if missing_in_uploaded else "（无）"}

上传文档中有但模板中没有的标题：
{chr(10).join(f"- {t}" for t in extra_in_uploaded) if extra_in_uploaded else "（无）"}

【判断标准】
1. 标题含义是否相同（如"冲突处理"和"争议解决"、"司法管辖"和"法律适用"可能指同一件事）
2. 是否存在模板的核心条款缺失（如签约主体、修改条款等）
3. 是否存在上传合同独有的异常条款（可能使用了错误的模板）

【输出要求】
请严格按照以下 JSON 格式输出（不要输出其他内容）：

{{
    "consistent": true/false,
    "reason": "判断理由（2-3句话解释）",
    "confidence": "高/中/低"
}}

请基于上述分析给出判断："""

    print(f"[AI二次确认] 开始判断标题差异，相似度: {similarity:.1%}")

    if USE_MOCK:
        # 测试模式
        if similarity >= 0.7:
            mock_response = {
                "consistent": True,
                "reason": "虽然表述不同，但核心条款基本一致，属于正常表述差异",
                "confidence": "高"
            }
        else:
            mock_response = {
                "consistent": False,
                "reason": "标题结构差异较大，存在多个核心条款缺失或异常新增条款",
                "confidence": "高"
            }
        print(f"[AI二次确认] Mock 模式返回: {mock_response}")
        return mock_response

    # 调用 DeepSeek API
    try:
        headers = {
            "Authorization": f"Bearer {DEEPSEEK_API_KEY}",
            "Content-Type": "application/json"
        }

        payload = {
            "model": "deepseek-chat",
            "messages": [
                {"role": "system", "content": "你是一位资深的合同审核专家。请严格按照 JSON 格式输出判断结果。"},
                {"role": "user", "content": prompt}
            ],
            "temperature": 0.1,
            "response_format": {"type": "json_object"}
        }

        response = requests.post(DEEPSEEK_API_URL, headers=headers, json=payload, timeout=30)
        response.raise_for_status()

        result = response.json()
        content = result["choices"][0]["message"]["content"]

        # 解析 JSON
        import json
        ai_result = json.loads(content)

        print(f"[AI二次确认] 判断完成: 一致={ai_result.get('consistent')}, 理由={ai_result.get('reason')}")
        return ai_result

    except Exception as e:
        print(f"[AI二次确认] API 调用失败: {e}")
        # 失败时返回保守结果
        return {
            "consistent": False,
            "reason": f"AI 判断失败: {str(e)}",
            "confidence": "低"
        }
