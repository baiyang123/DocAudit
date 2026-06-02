# template_differ.py
"""
模板对比模块 - 对比模板与上传合同，提取填写项差异
"""
import re
from typing import Dict, List, Any, Optional
from docx import Document
from io import BytesIO


# 占位符模式 - 与 blank_detector_v2 保持一致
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
]

# 标题模式 - 与 template_validator 保持一致
TITLE_PATTERNS = [
    r'^[一二三四五六七八九十]+[、\.]\s*(.+)$',  # 一、xxx
    r'^\d+[、\.]\s*(.+)$',  # 1、xxx 或 1. xxx
    r'^第[一二三四五六七八九十]+[章节条款篇]\s*(.+)$',  # 第一章、第一条
    r'^\d+\.\d+\s*(.+)$',  # 1.1 xxx
]


class TemplateDiffer:
    """
    模板对比器 - 对比模板与上传合同，提取填写项差异
    """

    def __init__(self, template_content: bytes):
        """
        初始化模板对比器

        Args:
            template_content: 模板文件的字节内容
        """
        self.template_content = template_content
        self.template_doc = None
        self.placeholder_regex = re.compile('|'.join(PLACEHOLDER_PATTERNS))

    def load_template(self):
        """加载模板文档"""
        if self.template_doc is None:
            self.template_doc = Document(BytesIO(self.template_content))
            print(f"[模板对比] 模板加载成功，段落数: {len(self.template_doc.paragraphs)}, 表格数: {len(self.template_doc.tables)}")

    def compare_and_extract_differences(self, uploaded_content: bytes, filename: str) -> Dict[str, Any]:
        """
        对比模板与上传文档，提取差异

        Args:
            uploaded_content: 上传合同的字节内容
            filename: 上传合同的文件名

        Returns:
            {
                "paragraph_diffs": [
                    {
                        "index": 段落索引,
                        "template_text": "模板文本",
                        "uploaded_text": "填写后文本",
                        "diff_type": "filled" | "modified" | "unchanged",
                        "context": {
                            "before": ["前文1", "前文2"],
                            "after": ["后文1", "后文2"]
                        },
                        "field_name": "字段名（如果能识别）"
                    }
                ],
                "table_diffs": [
                    {
                        "table_index": 表格索引,
                        "row": 行号,
                        "col": 列号,
                        "template_value": "模板值",
                        "uploaded_value": "填写值",
                        "field_name": "字段名（如果能识别）"
                    }
                ],
                "summary": {
                    "total_paragraphs": 模板段落数,
                    "total_paragraphs_uploaded": 上传文档段落数,
                    "paragraph_diffs_count": 段落差异数,
                    "total_tables": 模板表格数,
                    "total_tables_uploaded": 上传文档表格数,
                    "table_diffs_count": 表格差异数
                }
            }
        """
        print(f"[模板对比] 开始对比: {filename}")

        self.load_template()

        # 解析上传文档
        ext = filename.split(".")[-1].lower()
        if ext != "docx":
            return {
                "error": "不支持的文件格式，仅支持.docx文件进行模板对比",
                "paragraph_diffs": [],
                "table_diffs": [],
                "summary": {}
            }

        uploaded_doc = Document(BytesIO(uploaded_content))

        # 对比段落
        paragraph_diffs = self._compare_paragraphs(self.template_doc, uploaded_doc)

        # 对比表格
        table_diffs = self._compare_tables(self.template_doc, uploaded_doc)

        # 计算摘要
        summary = {
            "total_paragraphs": len(self.template_doc.paragraphs),
            "total_paragraphs_uploaded": len(uploaded_doc.paragraphs),
            "paragraph_diffs_count": len(paragraph_diffs),
            "total_tables": len(self.template_doc.tables),
            "total_tables_uploaded": len(uploaded_doc.tables),
            "table_diffs_count": len(table_diffs)
        }

        # 检查是否差异过多（可能是用错了模板）
        total_template_items = len(self.template_doc.paragraphs) + len(self.template_doc.tables)
        total_diffs = len(paragraph_diffs) + len(table_diffs)
        if total_template_items > 0 and total_diffs / total_template_items > 0.5:
            print(f"[模板对比] 警告：差异比例过高 ({total_diffs}/{total_template_items} = {total_diffs/total_template_items:.1%})，可能使用了错误的模板")
            summary["warning"] = "差异比例过高，可能使用了错误的模板"

        print(f"[模板对比] 对比完成：段落差异 {len(paragraph_diffs)} 个，表格差异 {len(table_diffs)} 个")

        return {
            "paragraph_diffs": paragraph_diffs,
            "table_diffs": table_diffs,
            "summary": summary
        }

    def _compare_paragraphs(self, template_doc: Document, uploaded_doc: Document) -> List[Dict[str, Any]]:
        """
        对比段落差异

        策略：
        1. 使用标题结构对齐段落
        2. 对比每个段落内容
        3. 识别填写型差异（模板有占位符，上传有具体值）
        """
        diffs = []

        template_paras = [p.text.strip() for p in template_doc.paragraphs]
        uploaded_paras = [p.text.strip() for p in uploaded_doc.paragraphs]

        # 提取模板中的标题位置，用于对齐
        template_titles = self._extract_title_indices(template_paras)
        uploaded_titles = self._extract_title_indices(uploaded_paras)

        print(f"[模板对比] 模板标题: {len(template_titles)} 个，上传文档标题: {len(uploaded_titles)} 个")

        # 简单策略：按索引逐个对比（假设文档结构相似）
        # TODO: 未来可以改进为基于标题的对齐策略
        max_paras = max(len(template_paras), len(uploaded_paras))

        for i in range(max_paras):
            template_text = template_paras[i] if i < len(template_paras) else ""
            uploaded_text = uploaded_paras[i] if i < len(uploaded_paras) else ""

            # 跳过空段落
            if not template_text and not uploaded_text:
                continue

            # 检查是否有差异
            if template_text != uploaded_text:
                diff_type = self._classify_paragraph_diff(template_text, uploaded_text)

                # 只记录有意义的差异
                if diff_type != "unchanged":
                    # 提取字段名
                    field_name = self._extract_field_name_from_diff(template_text, uploaded_text)

                    # 提取上下文
                    context = self._extract_context_around(uploaded_paras, i)

                    diffs.append({
                        "index": i,
                        "template_text": template_text,
                        "uploaded_text": uploaded_text,
                        "diff_type": diff_type,
                        "context": context,
                        "field_name": field_name
                    })

        print(f"[模板对比] 段落对比完成，发现 {len(diffs)} 个差异")
        return diffs

    def _compare_tables(self, template_doc: Document, uploaded_doc: Document) -> List[Dict[str, Any]]:
        """
        对比表格差异

        策略：
        1. 按表格索引对齐
        2. 对比每个单元格
        3. 记录有差异的单元格
        """
        diffs = []

        max_tables = max(len(template_doc.tables), len(uploaded_doc.tables))

        for table_idx in range(max_tables):
            if table_idx >= len(template_doc.tables):
                # 上传文档有更多表格 - 可能是新添加的
                continue
            if table_idx >= len(uploaded_doc.tables):
                # 模板有更多表格 - 可能被删除了
                continue

            template_table = template_doc.tables[table_idx]
            uploaded_table = uploaded_doc.tables[table_idx]

            # 对比表格尺寸
            template_rows = len(template_table.rows)
            uploaded_rows = len(uploaded_table.rows)

            max_rows = max(template_rows, uploaded_rows)

            for row_idx in range(max_rows):
                if row_idx >= template_rows or row_idx >= uploaded_rows:
                    continue

                template_row = template_table.rows[row_idx]
                uploaded_row = uploaded_table.rows[row_idx]

                template_cols = len(template_row.cells)
                uploaded_cols = len(uploaded_row.cells)

                max_cols = max(template_cols, uploaded_cols)

                for col_idx in range(max_cols):
                    if col_idx >= template_cols or col_idx >= uploaded_cols:
                        continue

                    template_value = template_row.cells[col_idx].text.strip()
                    uploaded_value = uploaded_row.cells[col_idx].text.strip()

                    # 检查是否有差异
                    if template_value != uploaded_value:
                        # 只记录有意义的差异（模板中有占位符，或上传文档填写了具体值）
                        if self._is_meaningful_table_diff(template_value, uploaded_value):
                            field_name = self._get_table_field_name(template_table, row_idx, col_idx)

                            diffs.append({
                                "table_index": table_idx,
                                "row": row_idx,
                                "col": col_idx,
                                "template_value": template_value,
                                "uploaded_value": uploaded_value,
                                "field_name": field_name
                            })

        print(f"[模板对比] 表格对比完成，发现 {len(diffs)} 个差异单元格")
        return diffs

    def _classify_paragraph_diff(self, template_text: str, uploaded_text: str) -> str:
        """
        分类段落差异类型

        Returns:
            "filled": 模板有占位符，上传文档有具体值（正常填写）
            "modified": 模板固定内容被修改（可能有问题）
            "unchanged": 没有实质差异
        """
        # 如果模板有占位符，上传有具体值 - 正常填写
        if self.placeholder_regex.search(template_text):
            if not self.placeholder_regex.search(uploaded_text):
                return "filled"

        # 如果模板没有占位符，但内容不同 - 可能是修改了固定内容
        if template_text and uploaded_text and template_text != uploaded_text:
            # 检查是否只是格式差异（空格、标点）
            if self._is_just_formatting_diff(template_text, uploaded_text):
                return "unchanged"
            return "modified"

        return "unchanged"

    def _is_meaningful_table_diff(self, template_value: str, uploaded_value: str) -> bool:
        """判断表格差异是否有意义"""
        # 模板有占位符，上传有具体值 - 有意义
        if self.placeholder_regex.search(template_value) and not self.placeholder_regex.search(uploaded_value):
            return True

        # 模板为空或占位符，上传填写了内容 - 有意义
        if not template_value or self.placeholder_regex.search(template_value):
            if uploaded_value and not self.placeholder_regex.search(uploaded_value):
                return True

        # 模板有内容但被修改 - 有意义（可能需要警告）
        if template_value and uploaded_value and template_value != uploaded_value:
            return not self._is_just_formatting_diff(template_value, uploaded_value)

        return False

    def _is_just_formatting_diff(self, text1: str, text2: str) -> bool:
        """判断是否只是格式差异（空格、标点）"""
        # 移除多余空格和换行
        normalized1 = re.sub(r'\s+', '', text1)
        normalized2 = re.sub(r'\s+', '', text2)

        # 替换常见标点
        punctuation_map = {
            '，': ',', '。': '.', '；': ';', '：': ':',
            '（': '(', '）': ')', '【': '[', '】': ']'
        }
        for cn, en in punctuation_map.items():
            normalized1 = normalized1.replace(cn, en)
            normalized2 = normalized2.replace(cn, en)

        return normalized1 == normalized2

    def _extract_title_indices(self, paragraphs: List[str]) -> Dict[int, str]:
        """提取段落中的标题及其索引"""
        titles = {}
        for idx, text in enumerate(paragraphs):
            for pattern in TITLE_PATTERNS:
                match = re.match(pattern, text.strip())
                if match:
                    titles[idx] = match.group(1) if match.groups() else text
                    break
        return titles

    def _extract_context_around(self, paragraphs: List[str], index: int, context_lines: int = 2) -> Dict[str, List[str]]:
        """提取段落周围的上下文"""
        before = []
        after = []

        # 提取前面的段落
        for i in range(max(0, index - context_lines), index):
            if paragraphs[i]:
                before.append(paragraphs[i])

        # 提取后面的段落
        for i in range(index + 1, min(len(paragraphs), index + context_lines + 1)):
            if paragraphs[i]:
                after.append(paragraphs[i])

        return {"before": before, "after": after}

    def _extract_field_name_from_diff(self, template_text: str, uploaded_text: str) -> str:
        """从差异中提取字段名"""
        # 尝试从模板文本中提取字段名
        # 如："项目地址：XXX填写删除" -> "项目地址"

        # 尝试匹配 "字段名：占位符" 的模式
        match = re.search(r'([^：:、,，\s]{2,})[：:、,，]?.*?(?:XXX+|_{3,}|\[\s*\]|\（\s*）)', template_text)
        if match:
            return match.group(1)

        # 尝试从冒号前提取
        if ':' in template_text or '：' in template_text:
            parts = re.split(r'[：:]', template_text, 1)
            if parts and parts[0].strip():
                return parts[0].strip()

        return ""

    def _get_table_field_name(self, table, row_idx: int, col_idx: int) -> str:
        """获取表格单元格的字段名"""
        # 尝试从左侧单元格获取字段名
        if col_idx > 0:
            left_cell = table.rows[row_idx].cells[col_idx - 1].text.strip()
            if left_cell and not self.placeholder_regex.search(left_cell):
                # 去掉可能的冒号后缀
                field_name = re.sub(r'[：:、]$', '', left_cell)
                if 2 <= len(field_name) <= 20:
                    return field_name

        # 尝试从上方单元格获取字段名
        if row_idx > 0:
            top_cell = table.rows[row_idx - 1].cells[col_idx].text.strip()
            if top_cell and not self.placeholder_regex.search(top_cell):
                field_name = re.sub(r'[：:、]$', '', top_cell)
                if 2 <= len(field_name) <= 20:
                    return field_name

        return ""


def determine_context_range(diff_type: str, field_content: str, template_text: str = "") -> int:
    """
    使用AI决定需要包含多少上下文

    Args:
        diff_type: 差异类型（filled, modified等）
        field_content: 填写内容
        template_text: 模板文本

    Returns:
        需要包含的上下文句子数量（0-5）
    """
    # 简单规则（可以扩展为AI决策）
    # 简单值（金额、日期、姓名）
    if re.search(r'(金额|价款|费用|日期|时间|编号|联系人)', template_text):
        return 1

    # 中等复杂度（地址、描述）
    if re.search(r'(地址|地点|方式|标准)', template_text):
        return 2

    # 复杂条款（违约责任、争议解决）
    if re.search(r'(违约|责任|争议|解决|赔偿|解除)', template_text):
        return 3

    # 默认2句
    return 2
