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
        r'\s{10,}',                 # 10个以上连续空格（检测"甲方为                  项目"这种情况）
    ]

    # 标签模式（字段名后跟冒号或顿号）
    LABEL_PATTERNS = [
        r'([^：:、,，\s]{2,})[：:]\s*$',           # 项目地址：
        r'([^：:、,，\s]{2,})、\s*$',              # 项目地址、
        r'甲方为\s{5,}.*?项目',                   # 甲方为[大量空格]项目
        r'乙方为\s{5,}.*?公司',                   # 乙方为[大量空格]公司
    ]

    # 忽略模式（这些不算空白项）
    IGNORE_PATTERNS = [
        r'^\s*备注[:：]?.*$',                       # 备注栏
        r'^\s*其他[:：]?.*$',                       # 其他
        r'^\s*补充[:：]?.*$',                       # 补充
        r'^\s*$',                                   # 纯空行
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

    def _extract_field_name(self, text: str) -> str:
        """从文本中提取字段名"""
        # 尝试在占位符前面找字段名
        # 如：项目地址：XXX填写删除 -> 项目地址
        match = re.search(r'([^：:、,，\s]{2,})[：:、,，]?.*?(?:XXX+|_{3,}|\[\s*\]|\（\s*）)', text)
        if match:
            return match.group(1)

        # 检测 "甲方为[大量空格]项目" 这种情况
        if '甲方为' in text and '项目' in text:
            # 提取"甲方为"和"项目"中间的内容（如果有文字的话）
            before_project = text.split('项目')[0]
            if '为' in before_project:
                return before_project.split('为')[0].strip() + '为'

        # 检测 "乙方为[大量空格]公司" 这种情况
        if '乙方为' in text and '公司' in text:
            before_company = text.split('公司')[0]
            if '为' in before_company:
                return before_company.split('为')[0].strip() + '为'

        # 尝试提取前面的文字作为字段名
        if ':' in text or '：' in text:
            parts = re.split(r'[：:]', text, 1)
            if parts:
                return parts[0].strip()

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
