# blank_detector_v2.py
"""
空白项检测 V2 - 规则 + AI 混合检测
"""
import re
from typing import List, Dict, Any
from docx import Document
from io import BytesIO
from app.parsers.document_parser import extract_contract_with_tables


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
        ext = filename.split(".")[-1].lower()

        if ext == "docx":
            doc = Document(BytesIO(content))

            # 1. 检测段落，保留段落索引用于前端精确定位
            blanks.extend(self._detect_from_docx_paragraphs(doc))

            # 2. 检测表格，保留 table/row/col 坐标用于前端精确定位
            blanks.extend(self._detect_from_docx_tables(doc))
        else:
            # 非 docx 只能使用纯文本/表格抽取结果，定位会退化为关键词搜索
            extracted = extract_contract_with_tables(content, filename)
            text = extracted["text"]
            tables = extracted["tables"]
            blanks.extend(self._detect_from_text(text))
            blanks.extend(self._detect_from_tables(tables))

        print(f"[空白检测V2] 规则检测完成，发现 {len(blanks)} 个候选空白项")
        return self._dedupe_blanks(blanks)

    def _make_blank(self, blank_type: str, field: str, position: str, current: str,
                    confidence: str = "中", reason: str = "", location: Dict[str, Any] = None) -> Dict[str, Any]:
        blank = {
            'type': blank_type,
            'field': field or '未知字段',
            'position': position,
            'current': current,
            'source': 'rule',
            'confidence': confidence
        }
        if reason:
            blank['reason'] = reason
        if location:
            blank['location'] = location
        return blank

    def _dedupe_blanks(self, blanks: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        seen = set()
        unique = []
        for blank in blanks:
            loc = blank.get('location') or {}
            key = (
                loc.get('type') or blank.get('type'),
                loc.get('paragraph_index'),
                loc.get('table_index'),
                loc.get('row'),
                loc.get('col'),
                blank.get('field'),
                blank.get('current')
            )
            if key in seen:
                continue
            seen.add(key)
            unique.append(blank)
        return unique

    def _is_blank_value(self, text: str) -> bool:
        value = (text or "").strip()
        if not value:
            return True
        if self.placeholder_regex.search(value):
            return True
        if re.fullmatch(r'[年月日\s：:.-]+', value) and not re.search(r'\d', value):
            return True
        return any(re.match(pattern, value) for pattern in self.INCOMPLETE_VALUE_PATTERNS)

    def _has_missing_date_value(self, text: str) -> bool:
        value = (text or "").strip()
        return bool(re.search(r'(签订日期|签署日期|日期)[：:]?\s*年\s*月\s*日', value)) and not re.search(r'\d', value)

    def _is_core_inline_field(self, field: str) -> bool:
        return bool(re.search(
            r'(授权签约人|签约人|签订日期|签署日期|日期|合同编号|编号|联系人|联系电话|电话|地址|金额|价款|费用|期限|账号|开户行)',
            field or ""
        ))

    def _split_inline_empty_fields(self, text: str) -> List[Dict[str, str]]:
        results = []
        field_pattern = r'([\u4e00-\u9fa5A-Za-z]{2,12})[：:]'
        matches = list(re.finditer(field_pattern, text or ""))
        for idx, match in enumerate(matches):
            field = match.group(1).strip()
            is_repeated_field = any(other.group(1).strip() == field for other_idx, other in enumerate(matches) if other_idx != idx)
            if not self._is_core_inline_field(field) and not is_repeated_field:
                continue
            start = match.end()
            end = matches[idx + 1].start() if idx + 1 < len(matches) else len(text)
            value = text[start:end].strip()
            if self._is_blank_value(value):
                results.append({
                    'field': field,
                    'value': value,
                    'reason': '字段后未填写有效内容'
                })
            elif re.search(r'(签订日期|签署日期|日期)$', field) and re.fullmatch(r'[年月日\s.-]+', value) and not re.search(r'\d', value):
                results.append({
                    'field': field,
                    'value': value,
                    'reason': '日期缺少年月日数字'
                })
        return results

    def _detect_from_docx_paragraphs(self, doc: Document) -> List[Dict[str, Any]]:
        blanks = []
        for para_idx, para in enumerate(doc.paragraphs):
            line = para.text.strip()
            if not line or self.ignore_regex.match(line):
                continue

            loc = {'type': 'paragraph', 'paragraph_index': para_idx, 'text': line}
            position = f'第{para_idx + 1}段'

            inline_items = self._split_inline_empty_fields(line)
            for item in inline_items:
                blanks.append(self._make_blank(
                    'paragraph',
                    item['field'],
                    position,
                    item['value'] or line,
                    '高',
                    item['reason'],
                    loc
                ))

            if self._has_missing_date_value(line) and not any(re.search(r'(签订日期|签署日期|日期)', item['field']) for item in inline_items):
                blanks.append(self._make_blank(
                    'paragraph',
                    '签订日期',
                    position,
                    line,
                    '高',
                    '日期缺少年月日数字',
                    loc
                ))

            if self.placeholder_regex.search(line):
                field_name = self._extract_field_name(line)
                blanks.append(self._make_blank('paragraph', field_name, position, line, '高', '', loc))

            label_match = self.label_regex.match(line)
            if label_match:
                blanks.append(self._make_blank('paragraph', label_match.group(1), position, line, '中', '字段后未填写有效内容', loc))

        return blanks

    def _detect_from_docx_tables(self, doc: Document) -> List[Dict[str, Any]]:
        blanks = []
        for table_idx, table in enumerate(doc.tables):
            for row_idx, row in enumerate(table.rows):
                cells = row.cells
                for col_idx, cell in enumerate(cells):
                    text = cell.text.strip()
                    loc = {'type': 'table', 'table_index': table_idx, 'row': row_idx, 'col': col_idx, 'text': text}
                    position = f'表格{table_idx + 1} 第{row_idx + 1}行 第{col_idx + 1}列'

                    if text and self.ignore_regex.match(text):
                        continue

                    # 当前单元格自身是空值，优先使用左侧/上方单元格作为字段名
                    if self._is_blank_value(text):
                        field_name = self._get_adjacent_field_name(table, row_idx, col_idx)
                        if field_name:
                            blanks.append(self._make_blank(
                                'table',
                                field_name,
                                position,
                                text,
                                '高',
                                '表格单元格未填写',
                                loc
                            ))
                        continue

                    # 当前单元格包含多个“字段：”片段，逐个判断冒号后是否为空
                    inline_items = self._split_inline_empty_fields(text)
                    for item in inline_items:
                        blanks.append(self._make_blank(
                            'table',
                            item['field'],
                            position,
                            item['value'] or text,
                            '高',
                            item['reason'],
                            loc
                        ))

                    if self._has_missing_date_value(text) and not any(re.search(r'(签订日期|签署日期|日期)', item['field']) for item in inline_items):
                        blanks.append(self._make_blank(
                            'table',
                            '签订日期',
                            position,
                            text,
                            '高',
                            '日期缺少年月日数字',
                            loc
                        ))

                    if self.placeholder_regex.search(text):
                        blanks.append(self._make_blank(
                            'table',
                            self._extract_field_name(text) or self._get_adjacent_field_name(table, row_idx, col_idx),
                            position,
                            text,
                            '高',
                            '',
                            loc
                        ))

                    # 左侧单元格是字段名，当前单元格虽然不是空字符串，但只是日期占位/空白占位
                    if col_idx > 0:
                        left_field = self._clean_field_label(cells[col_idx - 1].text.strip())
                        if left_field and self._is_blank_value(text):
                            blanks.append(self._make_blank('table', left_field, position, text, '高', '表格字段值未填写', loc))

        return blanks

    def _clean_field_label(self, text: str) -> str:
        value = (text or "").strip()
        if not value:
            return ""
        value = re.sub(r'[：:、\s]+$', '', value)
        if len(value) > 20:
            return ""
        if self.placeholder_regex.search(value):
            return ""
        return value

    def _get_adjacent_field_name(self, table, row_idx: int, col_idx: int) -> str:
        candidates = []
        if col_idx > 0:
            candidates.append(table.rows[row_idx].cells[col_idx - 1].text)
        if row_idx > 0:
            candidates.append(table.rows[row_idx - 1].cells[col_idx].text)
        for candidate in candidates:
            field = self._clean_field_label(candidate)
            if field:
                return field
        return ""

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
        batch_size = 30
        filtered_blanks = []
        total_batches = (len(blanks) + batch_size - 1) // batch_size

        for batch_index in range(total_batches):
            offset = batch_index * batch_size
            batch = blanks[offset:offset + batch_size]

            # 将空白项列表转换为文本格式，让AI判断
            blanks_text = "\n".join([
                f"{i}. 字段：{b['field']} | 位置：{b['position']} | 当前内容：{b['current'][:50]} | 原因：{b.get('reason', '')}"
                for i, b in enumerate(batch)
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
请以JSON数组格式返回，只返回本批次中需要填写的空白项索引，索引从0开始：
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

                response = requests.post(DEEPSEEK_API_URL, headers=headers, json=payload, timeout=60)
                response.raise_for_status()
                result = response.json()
                content = result["choices"][0]["message"]["content"].strip()

                import json
                indices = json.loads(content)

                # 确保返回的是列表
                if not isinstance(indices, list):
                    indices = []

                # 根据AI返回的索引筛选空白项
                filtered_blanks.extend([batch[i] for i in indices if isinstance(i, int) and i < len(batch)])

            except Exception as e:
                print(f"[空白检测V2] 第 {batch_index + 1}/{total_batches} 批AI筛选失败: {e}，保留本批全部候选项")
                filtered_blanks.extend(batch)

        print(f"[空白检测V2] AI筛选完成，保留 {len(filtered_blanks)} 个空白项")
        return filtered_blanks

    def detect(self, content: bytes, filename: str, contract_type: str = "") -> Dict[str, Any]:
        """
        完整的空白项检测流程
        1. 规则检测候选空白项
        2. AI筛选判断
        """
        # 第一阶段：规则检测
        blanks = self.detect_from_template_rules(content, filename)

        # 提取文本供AI使用
        from app.parsers.document_parser import extract_contract_text
        contract_text = extract_contract_text(content, filename)

        # 第二阶段：AI筛选
        filtered_blanks = self.filter_with_ai(blanks, contract_text, contract_type)

        return {
            "total": len(filtered_blanks),
            "blanks": filtered_blanks
        }


# 全局实例
blank_detector_v2 = BlankDetectorV2()
