# blank_detector_v4.py
"""
空白项检测 V4 - 规则 + AI 混合检测
第一阶段：Python规则提取所有可能的空白候选
第二阶段：AI判断候选是否为真正需要填写的空白项，并给出置信度
"""
import re
import json
from typing import List, Dict, Any, Tuple
from app.parsers.document_parser import extract_contract_with_tables
from app.config.settings import DEEPSEEK_API_KEY, DEEPSEEK_API_URL
import requests


class BlankDetectorV4:
    """空白项检测器 V4 - 规则 + AI 混合检测"""

    # 空白候选匹配规则
    RULES = {
        # 下划线类：连续3个以上的下划线
        "underline": re.compile(r'[_]{3,}'),

        # 中括号占位符：【待填写】、[待填写]、（待填写）、<待填写>等
        "placeholder_bracket": re.compile(r'[\[【\(<](待填写|待定|XXX|XXXX|xxxx|填|补充|TODO)[\]\】\)>]'),

        # 常见占位符文本
        "placeholder_text": re.compile(
            r'(XXX{3,}|XXXX{2,}|__{3,}|[＋+]{3,}|※{3,}|'
            r'此处填写|请填写|待补充|待定|预留|空白|缺项)'
        ),

        # 字段名后空白：如"合同编号："后面无内容或只有空格
        "field_empty": re.compile(
            r'([合同编号|合同编号|项目名称|甲方名称|乙方名称|签署日期|服务期限|联系人|联系电话|'
            r'联系地址|身份证号|统一社会信用代码|开户行|账号|金额|数量|单价|面积|地址|项目地址|'
            r'服务内容|服务标准|违约责任|争议解决|签署地点|邮编|邮箱][：:]\s*)$'
        ),

        # 不完整值：只有单位没有数值，如"岁以下"、"元"、"元/月"、"㎡"、"天"
        "incomplete_value": re.compile(
            r'(^|[^0-9一二三四五六七八九十百千万零])(岁|元|元/月|元/年|元/天|万元|万元/年|'
            r'㎡|平方米|平方公里|亩|天|日|月|年|%|％|人次|台|件|套|个|份|项|次|批|张|本|册|页|'
            r'kg|千克|吨|克|米|公里|千米|升|毫升)(\s*$|[\s,，。;；)）])'
        ),

        # 连续空格（超过5个空格或2个中文空格）
        "excessive_spaces": re.compile(r'(\s{5,}|[　]{2,})'),
    }

    # 需要排除的常见非空白模式
    EXCLUDE_PATTERNS = [
        re.compile(r'第[一二三四五六七八九十\d]+[章节条款篇]'),
        re.compile(r'[一二三四五六七八九十\d]+[、\.]'),
        re.compile(r'(附件|附表|附录)'),
        re.compile(r'(注：|备注：|说明：|特别说明：)'),
    ]

    def __init__(self):
        self.api_url = DEEPSEEK_API_URL
        self.api_key = DEEPSEEK_API_KEY

    def _call_ai(self, prompt: str, system_msg: str = None, use_json: bool = True) -> str:
        """调用AI API"""
        if not self.api_key:
            raise Exception("API Key未配置")

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }

        messages = []
        if system_msg:
            messages.append({"role": "system", "content": system_msg})
        messages.append({"role": "user", "content": prompt})

        payload = {
            "model": "deepseek-chat",
            "messages": messages,
            "temperature": 0.0,
        }

        if use_json:
            payload["response_format"] = {"type": "json_object"}

        response = requests.post(self.api_url, headers=headers, json=payload, timeout=60)
        response.raise_for_status()
        result = response.json()
        return result["choices"][0]["message"]["content"].strip()

    def _extract_from_text(self, text: str, chunk_title: str = "") -> List[Dict[str, Any]]:
        """从纯文本中提取空白候选"""
        candidates = []
        lines = text.split('\n')

        for line_num, line in enumerate(lines, 1):
            line = line.rstrip()
            if not line:
                continue

            # 检查是否需要排除此行
            if any(pattern.search(line) for pattern in self.EXCLUDE_PATTERNS):
                continue

            # 依次应用各种规则
            for rule_name, pattern in self.RULES.items():
                matches = pattern.finditer(line)
                for match in matches:
                    matched_text = match.group(0)
                    start_pos = match.start()
                    end_pos = match.end()

                    # 获取上下文（前后各20个字符）
                    context_start = max(0, start_pos - 20)
                    context_end = min(len(line), end_pos + 20)
                    context = line[context_start:context_end]

                    # 提取可能的字段名 - 尝试多种方式
                    field_name = None

                    # 方式1: 在匹配位置之前查找 "字段名：" 模式
                    field_match = re.search(r'([^：:\s]{2,15}[：:])\s*$', line[:start_pos])
                    if field_match:
                        field_name = field_match.group(1)

                    # 方式2: 如果匹配位置前面没有，尝试在整个行中查找
                    if not field_name:
                        # 查找任何 "字段名：" 模式
                        all_fields = re.findall(r'([^：:\s]{2,15}[：:])', line)
                        if all_fields:
                            # 取最后一个字段名（最可能靠近空白位置）
                            field_name = all_fields[-1]

                    # 方式3: 尝试从行首提取中文词组（可能是未带冒号的字段名）
                    if not field_name and start_pos > 2:
                        # 获取行首到匹配位置的内容，提取中文
                        before_match = line[:start_pos].strip()
                        if before_match:
                            # 提取2-6个字的中文作为字段名
                            chinese_match = re.search(r'([一-龥]{2,6})$', before_match)
                            if chinese_match:
                                field_name = chinese_match.group(1)

                    # 方式4: 使用规则类型作为默认字段名
                    if not field_name:
                        rule_field_names = {
                            "underline": "待填项",
                            "placeholder_bracket": "待填项",
                            "placeholder_text": "待填项",
                            "field_empty": "空白项",
                            "incomplete_value": "数值项",
                            "excessive_spaces": "空白",
                            "table_empty_cell": "表格单元格",
                            "table_underline": "表格项",
                            "table_placeholder_bracket": "表格项",
                            "table_placeholder_text": "表格项",
                            "table_incomplete": "表格数值"
                        }
                        field_name = rule_field_names.get(rule_name, "待填项")

                    candidates.append({
                        "field": (field_name or "待填项").rstrip('：:'),
                        "position": f"第{line_num}行",
                        "current": matched_text[:50],  # 限制长度
                        "context": context[:100],
                        "rule": rule_name,
                        "line": line[:100],  # 完整行（限制长度）
                        "chunk_title": chunk_title,
                        "chunk_type": "text"
                    })

        return candidates

    def _extract_from_table(self, table: Dict) -> List[Dict[str, Any]]:
        """从表格中提取空白候选"""
        candidates = []
        title = table.get("title", "")
        content = table.get("content", "")
        rows = table.get("rows", 0)

        # 将表格内容按行分割
        lines = content.split('\n')

        for line_num, line in enumerate(lines, 1):
            line = line.rstrip()
            if not line:
                continue

            # 表格特有的空白模式

            # 1. 空单元格：连续的分隔符且中间为空（如 |   | 或   ）
            empty_cells = re.finditer(r'(\|[ \t]{2,}\||[ \t]{4,})', line)
            for match in empty_cells:
                candidates.append({
                    "field": "表格单元格",
                    "position": f"{title}第{line_num}行",
                    "current": "空单元格",
                    "context": line[:80],
                    "rule": "table_empty_cell",
                    "line": line[:80],
                    "chunk_title": title,
                    "chunk_type": "table"
                })

            # 2. 表格中的占位符
            for rule_name in ["underline", "placeholder_bracket", "placeholder_text"]:
                if rule_name in self.RULES:
                    matches = self.RULES[rule_name].finditer(line)
                    for match in matches:
                        matched_text = match.group(0)
                        candidates.append({
                            "field": "表格字段",
                            "position": f"{title}第{line_num}行",
                            "current": matched_text[:30],
                            "context": line[:80],
                            "rule": f"table_{rule_name}",
                            "line": line[:80],
                            "chunk_title": title,
                            "chunk_type": "table"
                        })

            # 3. 不完整值（表格中常见）
            incomplete = self.RULES["incomplete_value"].finditer(line)
            for match in incomplete:
                candidates.append({
                    "field": "表格数值",
                    "position": f"{title}第{line_num}行",
                    "current": match.group(0)[:30],
                    "context": line[:80],
                    "rule": "table_incomplete",
                    "line": line[:80],
                    "chunk_title": title,
                    "chunk_type": "table"
                })

        return candidates

    def _deduplicate_candidates(self, candidates: List[Dict]) -> List[Dict]:
        """去重相似的��选项"""
        if not candidates:
            return []

        # 使用字典去重，key为 (position, current的前30个字符)
        seen = {}
        for c in candidates:
            key = (c.get("position", ""), c.get("current", "")[:30])
            if key not in seen:
                seen[key] = c

        return list(seen.values())

    def extract_candidates(self, content: bytes, filename: str) -> List[Dict[str, Any]]:
        """
        第一阶段：用规则提取所有可能的空白候选
        """
        print(f"[判空V4-规则阶段] 开始提取空白候选: {filename}")

        # 提取文档内容
        extracted = extract_contract_with_tables(content, filename)
        text = extracted["text"]
        tables = extracted["tables"]

        all_candidates = []

        # 处理纯文本内容
        text_candidates = self._extract_from_text(text, "正文")
        all_candidates.extend(text_candidates)
        print(f"[判空V4-规则阶段] 正文发现 {len(text_candidates)} 个候选")

        # 处理表格
        for table in tables:
            table_candidates = self._extract_from_table(table)
            all_candidates.extend(table_candidates)

        print(f"[判空V4-规则阶段] 表格发现 {sum(len(self._extract_from_table(t)) for t in tables)} 个候选")

        # 去重
        all_candidates = self._deduplicate_candidates(all_candidates)

        print(f"[判空V4-规则阶段] 去重后共 {len(all_candidates)} 个候选项")
        return all_candidates

    def _verify_candidates(self, candidates: List[Dict], contract_text: str,
                           contract_type: str = "") -> Tuple[List[Dict], List[Dict], List[Dict]]:
        """
        第二阶段：AI判断候选是否为真正的空白项，并给出置信度

        返回：(高置信度列表, 中置信度列表, 低置信度列表)
        """
        if not candidates:
            return [], [], []

        print(f"[判空V4-AI阶段] 开始审核 {len(candidates)} 个候选项")

        # 限制候选数量，避免token过多
        if len(candidates) > 50:
            candidates = candidates[:50]
            print(f"[判空V4-AI阶段] 候选项过多，只取前50个")

        # 构建候选列表文本
        candidates_text = json.dumps([
            {
                "id": i,
                "field": c.get('field', '未知'),
                "position": c.get('position', ''),
                "current": c.get('current', '')[:50],
                "context": c.get('context', '')[:80],
                "rule": c.get('rule', '')
            }
            for i, c in enumerate(candidates)
        ], ensure_ascii=False, indent=2)

        # 限制合同文本长度
        max_contract_length = 5000
        contract_context = contract_text[:max_contract_length]
        if len(contract_text) > max_contract_length:
            contract_context += "\n...(内容过长，已截取)"

        prompt = f"""你是一位资深的合同审核专家。现在需要判断以下"候选空白项"是否是真正需要填写的重要字段。

【合同类型】{contract_type or "通用合同"}

【合同上下文】
{contract_context}

【候选空白项列表】
{candidates_text}

【判断标准】

**必须填写的核心字段（高置信度）**：
1. 合同效力要素：合同编号、签署日期、签署地点、当事人名称（甲方乙方）
2. 法律必备条款：服务期限、服务内容、费用金额/单价、数量、违约责任
3. 业务关键信息：项目地址、服务标准、具体数量、联系人、联系方式
4. 人员要求：年龄、资质证书、证书编号等具体要求
5. 金额/数量信息：货币符号/单位前缺失数字

**可能需要填写（中置信度）**：
1. 非核心但可能影响履约的信息：具体的时间节点、详细的地址补充
2. 可能是可选但建议填写的项目
3. 上下文不足以判断是否必须填写

**不太可能需要填写（低置信度）**：
1. 备注栏、说明栏、补充条款区域
2. 表头、标题、分隔线
3. 明确标注"可选"、"无"、"无需填写"的项目
4. 只有占位符但合同正文已有明确约定值的
5. 格式性描述文字

【输出格式】
请以JSON格式返回，只返回JSON，不要其他内容：
{{
  "high": [候选ID列表],  // 高置信度，确实是需要填写的空白项
  "medium": [候选ID列表], // 中置信度，可能需要填写，建议人工复核
  "low": [候选ID列表]     // 低置信度，不太可能需要填写，仅为提醒
}}

例如：
{{
  "high": [0, 2, 5, 7],
  "medium": [1, 3, 8],
  "low": [4, 6]
}}

如果所有候选都不需要填写，返回空列表。"""

        system_msg = """你是一个专业的合同审核助手。你的任务是判断候选空白项是否需要填写。

判断原则：
1. 高置信度(high)：确定是必须填写的核心字段，缺失会影响合同效力或履约
2. 中置信度(medium)：可能需要填写，建议人工复核确认
3. 低置信度(low)：不太可能是必须填写的，仅为提醒

请仔细分析每个候选的上下文，做出准确判断。"""

        try:
            response = self._call_ai(prompt, system_msg, use_json=True)
            result = json.loads(response)

            high_ids = set(result.get("high", []))
            medium_ids = set(result.get("medium", []))
            low_ids = set(result.get("low", []))

            # 分类候选项
            high_conf = []
            medium_conf = []
            low_conf = []

            for i, c in enumerate(candidates):
                c_with_conf = c.copy()
                if i in high_ids:
                    c_with_conf["confidence"] = "high"
                    c_with_conf["confidence_label"] = "高"
                    c_with_conf["verified"] = True
                    high_conf.append(c_with_conf)
                elif i in medium_ids:
                    c_with_conf["confidence"] = "medium"
                    c_with_conf["confidence_label"] = "中"
                    c_with_conf["verified"] = False
                    c_with_conf["need_review"] = True
                    medium_conf.append(c_with_conf)
                else:
                    c_with_conf["confidence"] = "low"
                    c_with_conf["confidence_label"] = "低"
                    c_with_conf["verified"] = False
                    c_with_conf["need_review"] = False
                    low_conf.append(c_with_conf)

            print(f"[判空V4-AI阶段] 审核完成: 高置信度{len(high_conf)}个, 中置信度{len(medium_conf)}个, 低置信度{len(low_conf)}个")

            return high_conf, medium_conf, low_conf

        except Exception as e:
            print(f"[判空V4-AI阶段] 审核失败: {e}，返回全部候选项为中置信度")
            # AI失败时，全部标记为中置信度供人工复核
            medium_conf = []
            for c in candidates:
                c_copy = c.copy()
                c_copy["confidence"] = "medium"
                c_copy["confidence_label"] = "中"
                c_copy["verified"] = False
                c_copy["need_review"] = True
                medium_conf.append(c_copy)
            return [], medium_conf, []

    def detect(self, content: bytes, filename: str, contract_type: str = "") -> Dict[str, Any]:
        """
        完整的混合检测流程：规则提取 + AI审核
        """
        print(f"\n{'='*60}")
        print(f"[判空V4] 开始混合空白项检测: {filename}")
        print(f"{'='*60}\n")

        # 阶段1：规则提取候选
        candidates = self.extract_candidates(content, filename)

        if not candidates:
            print(f"[判空V4] 未发现空白候选项")
            return {
                "total": 0,
                "high_confidence": [],
                "medium_confidence": [],
                "low_confidence": [],
                "all": []
            }

        # 提取合同文本供AI使用
        from app.parsers.document_parser import extract_contract_text
        contract_text = extract_contract_text(content, filename)

        # 阶段2：AI审核并分类
        high_conf, medium_conf, low_conf = self._verify_candidates(
            candidates, contract_text, contract_type
        )

        all_verified = high_conf + medium_conf + low_conf

        # 按chunk分组
        by_chunk = {}
        for c in all_verified:
            chunk_title = c.get("chunk_title", "未知")
            if chunk_title not in by_chunk:
                by_chunk[chunk_title] = []
            by_chunk[chunk_title].append(c)

        result = {
            "total": len(all_verified),
            "high_confidence": high_conf,
            "medium_confidence": medium_conf,
            "low_confidence": low_conf,
            "by_chunk": by_chunk,
            "all": all_verified,
            "source": "rule_plus_ai"
        }

        print(f"\n{'='*60}")
        print(f"[判空V4] 检测完成: 总计{result['total']}项 (高:{len(high_conf)} 中:{len(medium_conf)} 低:{len(low_conf)})")
        print(f"{'='*60}\n")

        return result


# 全局实例
blank_detector_v4 = BlankDetectorV4()
