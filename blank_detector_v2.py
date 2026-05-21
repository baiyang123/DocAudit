# blank_detector_v2.py
"""
空白项检测 V2 - 规则 + AI 混合检测
"""
import re
from typing import List, Dict, Any
from docx import Document
from io import BytesIO
from document_parser import extract_contract_with_tables


class BlankDetectorV2:
    """空白项检测器 V2 - 先规则检测，再AI筛选"""

    # 占位符模式
    PLACEHOLDER_PATTERNS = [
        r'XXX+填写删除',           # XXX填写删除
        r'XXX+X*',                 # XXXXXX
        r'_{3,}',                  # _____ 至少3个下划线
        r'（\s*）',                 # （ ）只有空格
        r'（\s*待填写\s*）',        # （待填写）
        r'\[\s*\]',                 # [ ] 只有空格
        r'\(\s*\)',                 # ( ) 只有空格
        r'（\s*待定\s*）',          # （待定）
        r'（\s*可选\s*）',          # （可选）
        r'\s{8,}',                  # 8个以上连续空格
    ]

    # 标签模式（通用规则，不硬编码具体字段名）
    LABEL_PATTERNS = [
        r'([^：:、,，\s]{2,10})[：:]\s*$',          # 项目地址：
        r'([^：:、,，\s]{2,10})、\s*$',             # 项目地址、
    ]

    # 不完整值模式（如"岁以下"、"元/月"等，前面缺少数值）
    INCOMPLETE_VALUE_PATTERNS = [
        r'^[岁周岁年在元吨个个名份]{1,2}[以下/每每]\s*$',   # 岁以下、元/、个/等
        r'^[元]\s*/\s*[月年吨天个]\s*$',                    # 元/月、元/年等（缺数额）
        r'^[:：]\s*$',                                    # 只有冒号
    ]

    # 忽略模式（这些不算空白项）
    IGNORE_PATTERNS = [
        r'^\s*备注[:：]?.*$',                       # 备注栏
        r'^\s*其他[:：]?.*$',                       # 其他
        r'^\s*补充[:：]?.*$',                       # 补充
        r'^\s*$',                                   # 纯空���
        r'^[一二三四五六七八九十百千]+[、\.]\s*(.+)$',  # 章节标题：一、xxx
        r'^\d+[、\.]\s*(.+)$',                      # 编号标题：1、xxx
    ]

    def __init__(self):
        self.placeholder_regex = re.compile('|'.join(self.PLACEHOLDER_PATTERNS))
        self.label_regex = re.compile('|'.join(self.LABEL_PATTERNS))
        self.ignore_regex = re.compile('|'.join(self.IGNORE_PATTERNS), re.MULTILINE)

    def detect_from_template_rules(self, content: bytes, filename: str) -> List[Dict[str, Any]]:
        """
        基于规则检测空白项（第一阶段）
        """
        print(f"[空白检测V2] 开始规则检测: {filename}")

        blanks = []

        # 提取文档内容（包含表格）
        extracted = extract_contract_with_tables(content, filename)
        text = extracted["text"]
        tables = extracted["tables"]

        # 1. 检测文本段落中的空白项
        blanks.extend(self._detect_from_text(text))

        # 2. 检测表格中的空白项
        blanks.extend(self._detect_from_tables(tables))

        print(f"[空白检测V2] 规则检测完成，发现 {len(blanks)} 个候选空白项")
        return blanks

    def _detect_from_text(self, text: str) -> List[Dict[str, Any]]:
        """从文本中检测空白项"""
        blanks = []
        lines = text.split('\n')

        for line_num, line in enumerate(lines):
            line = line.strip()
            if not line:
                continue

            # 检查是否应该忽略
            if self.ignore_regex.match(line):
                continue

            # 检测占位符
            if self.placeholder_regex.search(line):
                # 提取字段名
                field_name = self._extract_field_name(line)
                if field_name:
                    blanks.append({
                        'type': 'text',
                        'field': field_name,
                        'position': f'第{line_num + 1}行',
                        'current': line,
                        'source': 'rule',
                        'confidence': '高'
                    })

            # 检测标签后无内容
            label_match = self.label_regex.match(line)
            if label_match:
                field_name = label_match.group(1)
                blanks.append({
                    'type': 'text',
                    'field': field_name,
                    'position': f'第{line_num + 1}行',
                    'current': line,
                    'source': 'rule',
                    'confidence': '中'
                })

            # 检测不完整值（如"岁以下"、"元/"等）
            for pattern in self.INCOMPLETE_VALUE_PATTERNS:
                if re.match(pattern, line):
                    # 尝试从前面的行获取字段名
                    field_name = self._get_previous_field_name(lines, line_num)
                    blanks.append({
                        'type': 'text',
                        'field': field_name or '不完整值',
                        'position': f'第{line_num + 1}行',
                        'current': line,
                        'source': 'rule',
                        'confidence': '高'
                    })
                    break

        return blanks

    def _detect_from_tables(self, tables: List[Dict]) -> List[Dict[str, Any]]:
        """从表格中检测空白项"""
        blanks = []

        for table in tables:
            table_title = table.get("title", "")
            table_content = table.get("content", "")
            rows = table.get("rows", 0)
            cols = table.get("cols", 0)

            lines = table_content.split('\n')

            for line_num, line in enumerate(lines):
                line = line.strip()

                # 检查是否应该忽略
                if self.ignore_regex.match(line):
                    continue

                # 检测占位符
                if self.placeholder_regex.search(line):
                    field_name = self._extract_field_name(line)
                    if field_name:
                        blanks.append({
                            'type': 'table',
                            'field': field_name,
                            'position': f'表格[{table_title}] 第{line_num + 1}行',
                            'current': line,
                            'source': 'rule',
                            'confidence': '高'
                        })

                # 检测标签后无内容
                label_match = self.label_regex.match(line)
                if label_match:
                    field_name = label_match.group(1)
                    blanks.append({
                        'type': 'table',
                        'field': field_name,
                        'position': f'表格[{table_title}] 第{line_num + 1}行',
                        'current': line,
                        'source': 'rule',
                        'confidence': '中'
                    })

        return blanks

    def _get_previous_field_name(self, lines: List[str], current_line_num: int) -> str:
        """从前面几行获取字段名"""
        # 向前查找可能的字段名（最多查3行）
        for i in range(max(0, current_line_num - 3), current_line_num):
            prev_line = lines[i].strip()
            if not prev_line:
                continue

            # 检查是否是字段名行（包含冒号或顿号，且较短）
            if re.match(r'^[^：:、,，\s]{2,10}[：:、]$', prev_line):
                # 去掉冒号/顿号
                field_name = re.sub(r'[：:、]$', '', prev_line)
                return field_name

        return ""

    def _extract_field_name(self, text: str) -> str:
        """从文本中提取字段名"""
        # 尝试在占位符前面找字段名
        # 如：项目地址：XXX填写删除 -> 项目地址
        match = re.search(r'([^：:、,，\s]{2,})[：:、,，]?.*?(?:XXX+|_{3,}|\[\s*\]|\（\s*）)', text)
        if match:
            return match.group(1)

        # 尝试提取前面的文字作为字段名
        if ':' in text or '：' in text:
            parts = re.split(r'[：:]', text, 1)
            if parts:
                return parts[0].strip()

        # 尝试匹配 "字段名 + 大量空格 + 内容" 的模式
        match = re.search(r'([^：:、,，\s]{2,10})\s{8,}.*?(\S+)', text)
        if match:
            return match.group(1)

        return "未知字段"

    def filter_with_ai(self, blanks: List[Dict], contract_text: str, contract_type: str = "") -> List[Dict]:
        """
        用AI筛选规则检测的结果（第二阶段）
        """
        if not blanks:
            return []

        print(f"[空白检测V2] 开始AI筛选，候选空白项：{len(blanks)} 个")

        # 将空白项列表转换为文本格式，让AI判断
        blanks_text = "\n".join([
            f"{i+1}. 字段：{b['field']} | 位置：{b['position']} | 当前内容：{b['current'][:50]}"
            for i, b in enumerate(blanks[:30])  # 限制数量
        ])

        prompt = f"""
你是一位资深的合同审核专家。现在需要对以下检测到的"候选空白项"进行筛选判断。

【任务】
判断哪些是真正需要填写的空白项，哪些可以忽略。

【筛选标准】
1. **核心要素必须填写**：合同编号、日期、金额、数量、当事人名称等
2. **法律强制项**：争议解决方式、违约责任等必备条款
3. **业务关键项**：服务期限、服务标准、费用等
4. **可以忽略**：
   - 备注栏、说明栏、补充条款
   - 明确标注"可选"的项目
   - 表头、标题等非数据项
   - 只有占位符但实际已有默认值的

【候选空白项列表】
{blanks_text}

【输出格式】
请以JSON数组格式返回，只返回需要填写的空白项索引：
[0, 2, 5, ...]

如果都不需要填写，返回空数组：[]
"""

        try:
            import requests
            from config import DEEPSEEK_API_KEY, DEEPSEEK_API_URL

            if not DEEPSEEK_API_KEY:
                print("[空白检测V2] API Key未配置，返回全部候选项")
                return blanks

            headers = {
                "Authorization": f"Bearer {DEEPSEEK_API_KEY}",
                "Content-Type": "application/json"
            }
            payload = {
                "model": "deepseek-chat",
                "messages": [
                    {"role": "system", "content": "你是一个专业的合同审核助手，擅长判断哪些空白项需要填写。请仔细筛选，只保留真正需要填写的核心字段。"},
                    {"role": "user", "content": prompt}
                ],
                "temperature": 0.0,
                "response_format": {"type": "json_object"}
            }

            response = requests.post(DEEPSEEK_API_URL, headers=headers, json=payload, timeout=30)
            response.raise_for_status()
            result = response.json()
            content = result["choices"][0]["message"]["content"].strip()

            import json
            indices = json.loads(content)

            # 确保返回的是列表
            if not isinstance(indices, list):
                indices = []

            # 根据AI返回的索引筛选空白项
            filtered_blanks = [blanks[i] for i in indices if i < len(blanks)]

            print(f"[空白检测V2] AI筛选完成，保留 {len(filtered_blanks)} 个空白项")
            return filtered_blanks

        except Exception as e:
            print(f"[空白检测V2] AI筛选失败: {e}，返回全部候选项")
            return blanks

    def detect(self, content: bytes, filename: str, contract_type: str = "") -> Dict[str, Any]:
        """
        完整的空白项检测流程
        1. 规则检测候选空白项
        2. AI筛选判断
        """
        # 第一阶段：规则检测
        blanks = self.detect_from_template_rules(content, filename)

        # 提取文本供AI使用
        from document_parser import extract_contract_text
        contract_text = extract_contract_text(content, filename)

        # 第二阶段：AI筛选
        filtered_blanks = self.filter_with_ai(blanks, contract_text, contract_type)

        return {
            "total": len(filtered_blanks),
            "blanks": filtered_blanks
        }


# 全局实例
blank_detector_v2 = BlankDetectorV2()
