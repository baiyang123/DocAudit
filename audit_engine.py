# audit_engine.py
import time
import requests
import concurrent.futures
from fastapi import HTTPException
from config import DEEPSEEK_API_KEY, DEEPSEEK_API_URL, LIANDONG_KNOWLEDGE

# 测试模式：使用 Mock 响应（不需要实际 API 调用）
USE_MOCK = False

# 分拆审核配置
MAX_CHUNK_CHARS = 3000  # 每个片段最大字符数
OVERLAP_CHARS = 300     # 重叠字符数

def build_audit_prompt(contract_text: str) -> str:
    max_len = 8000
    truncated_text = contract_text[:max_len]
    if len(contract_text) > max_len:
        truncated_text += "\n...(合同过长，已截取前8000字符)"
    print(f"[提示词] 原始文本长度：{len(contract_text)}，截取后长度：{len(truncated_text)}")
    
    prompt = f"""
你是一位资深的合同审核专家，精通中国《民法典》及商业惯例，并且熟悉联东园区的业务规则。
请严格按照以下要求对用户上传的合同文本进行全面审核。

【审核任务】
1.  **常识风险识别**：基于通用的法律常识和商业惯例，识别合同中的潜在风险。
2.  **联东业务经验识别**：结合以下【联东业务经验库】，判断合同条款是否与联东的常规业务要求相符，并指出风险点。
3.  **给出修改建议**：为识别出的每条风险提供具体、可操作的修改建议。
4.  **输出审核意见**：生成一份清晰的最终审核结论。

【联东业务经验库】
{LIANDONG_KNOWLEDGE}

【合同文本】
{truncated_text}

【输出格式要求】
1.  你的回答必须是一个结构化的中文文本，包含以下清晰的段落：
    - **一、风险审核明细**
      以列表形式列出所有风险点，每条风险请按格式：`风险等级：【高/中/低】- 【风险来源：常识/联东业务经验】- 涉及条款：[条款原文片段]`，然后换行写明风险描述和建议。
    - **二、总体审核意见**
      用一段自然语言总结对该合同的整体看法，明确指出是否建议签署，以及必须修改的关键点。

2.  语言要专业、严谨、易懂，不要输出JSON格式。
"""
    print(f"[提示词] 构建完成，总长度：{len(prompt)} 字符")
    return prompt

def build_summary_prompt(chunk_results: list) -> str:
    """构建汇总提示词"""
    results_text = "\n\n".join([f"【片段 {i+1} 审核结果】\n{result}" for i, result in enumerate(chunk_results)])
    
    prompt = f"""
你是一位资深的合同审核专家，精通中国《民法典》及商业惯例，并且熟悉联东园区的业务规则。

【任务】
请基于以下各个片段的审核结果，生成一份完整的、统一的合同审核报告。

【片段审核结果汇总】
{results_text}

【输出要求】
1. 综合所有片段的审核结果，去重并合并相同或相似的风险点
2. 按照风险等级（高、中、低）排序输出
3. 输出格式：
   - **一、风险审核明细**
     列出所有合并后的风险点
   - **二、总体审核意见**
     对整个合同给出综合评价和建议
4. 语言专业、严谨、易懂
"""
    print(f"[汇总提示词] 构建完成，总长度：{len(prompt)} 字符")
    return prompt

def split_contract(text: str) -> list:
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

def call_deepseek_api(prompt: str) -> str:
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
            {"role": "system", "content": "你是一个专业的法务审核助手，擅长合同风险分析和给出修改建议。"},
            {"role": "user", "content": prompt}
        ],
        "temperature": 0.3,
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

def call_deepseek_api_stream(prompt: str):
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
            {"role": "system", "content": "你是一个专业的法务审核助手，擅长合同风险分析和给出修改建议。"},
            {"role": "user", "content": prompt}
        ],
        "temperature": 0.3,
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

def audit_chunk(chunk_text: str, chunk_index: int, total_chunks: int) -> str:
    """审核单个片段"""
    print(f"[分拆审核] 正在分析第 {chunk_index+1} 个片段，共 {total_chunks} 个片段")
    prompt = build_audit_prompt(chunk_text)
    result = call_deepseek_api(prompt)
    print(f"[分拆审核] 第 {chunk_index+1} 个片段审核完成")
    return result

def audit_contract(file_content: bytes, filename: str) -> str:
    from document_parser import extract_contract_text
    print(f"[审核流程] 开始处理文件：{filename}")
    # 1. 提取文本
    contract_text = extract_contract_text(file_content, filename)
    if not contract_text or len(contract_text.strip()) < 20:
        print(f"[审核流程] 文本内容过少，长度：{len(contract_text) if contract_text else 0}")
        raise HTTPException(status_code=400, detail="文件内容过少或无法解析，请检查文件是否完整。")
    print(f"[审核流程] 文本提取成功，长度：{len(contract_text)} 字符")
    # 2. 构建提示词
    prompt = build_audit_prompt(contract_text)
    # 3. 调用API
    result = call_deepseek_api(prompt)
    print(f"[审核流程] 审核完成，结果长度：{len(result)} 字符")
    return result

def audit_contract_with_rules(file_content: bytes, filename: str) -> dict:
    from document_parser import extract_contract_text
    from rules import run_rule_audit
    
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
    prompt = build_audit_prompt(contract_text)
    llm_result = call_deepseek_api(prompt)
    print(f"[审核流程] LLM 审核完成，结果长度：{len(llm_result)} 字符")
    
    return {
        "rule_audit": rule_results,
        "llm_audit": llm_result
    }

def audit_contract_stream_with_rules(file_content: bytes, filename: str):
    from document_parser import extract_contract_text
    from rules import run_rule_audit
    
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
    prompt = build_audit_prompt(contract_text)
    
    yield "<h3>🤖 AI 智能审核结果</h3>"
    
    for chunk in call_deepseek_api_stream(prompt):
        chunk_html = chunk.replace("\n", "<br>")
        yield chunk_html

def audit_contract_chunked_stream(file_content: bytes, filename: str):
    """
    分拆审核流式接口
    1. 切分合同为多个片段
    2. 并发审核所有片段
    3. 汇总结果并流式输出
    """
    from document_parser import extract_contract_text
    from rules import run_rule_audit
    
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
    
    # 3. 智能切分
    chunks = split_contract(contract_text)
    total_chunks = len(chunks)
    
    # 如果只有一个片段，直接审核
    if total_chunks == 1:
        yield "<h3>🤖 AI 智能审核结果</h3>"
        prompt = build_audit_prompt(contract_text)
        for chunk in call_deepseek_api_stream(prompt):
            chunk_html = chunk.replace("\n", "<br>")
            yield chunk_html
        return
    
    # 4. 并发审核所有片段
    yield f"<h3>⚡ 正在分拆审核（共 {total_chunks} 个片段）</h3>"
    yield "<div style='margin-bottom: 20px; padding: 15px; background: #e3f2fd; border-radius: 8px;'>"
    
    chunk_results = []
    
    def audit_with_progress(chunk_text, chunk_index):
        # 发送进度提示到前端
        yield f"<p>正在分析第 <strong>{chunk_index+1}</strong> 个片段...</p>"
        result = audit_chunk(chunk_text, chunk_index, total_chunks)
        return result
    
    # 使用线程池并发审核
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(total_chunks, 4)) as executor:
        # 提交所有任务
        futures = []
        for i, chunk in enumerate(chunks):
            future = executor.submit(audit_chunk, chunk, i, total_chunks)
            futures.append((i, future))
        
        # 按顺序收集结果
        completed_count = 0
        for i, future in futures:
            result = future.result()
            chunk_results.append(result)
            completed_count += 1
            yield f"<p>第 <strong>{i+1}</strong> 个片段分析完成 ({completed_count}/{total_chunks})</p>"
    
    yield "</div>"
    yield "<hr style='margin: 20px 0; border: none; border-top: 1px solid #ddd;'>"
    
    # 5. 汇总审核结果
    yield "<h3>📊 汇总审核报告</h3>"
    yield "<div style='margin-bottom: 15px; padding: 10px; background: #f3e5f5; border-radius: 8px;'>"
    yield "<p>正在生成汇总报告...</p>"
    yield "</div>"
    
    summary_prompt = build_summary_prompt(chunk_results)
    
    # 6. 流式输出汇总结果
    for chunk in call_deepseek_api_stream(summary_prompt):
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


def audit_contract_with_location(file_content: bytes, filename: str) -> Dict[str, Any]:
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
        prompt = f"""
你是一位资深的合同审核专家，精通中国《民法典》及商业惯例，并且熟悉联东园区的业务规则。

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
            llm_result = call_deepseek_api(prompt)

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

