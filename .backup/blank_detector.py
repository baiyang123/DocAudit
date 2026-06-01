# blank_detector.py
import re
from typing import List, Dict, Any, Optional
from docx import Document
from io import BytesIO

class BlankDetector:
    """
    空白内容检测器 - 检测文档中的空白项和未填写内容
    """

    # 占位符模式
    PLACEHOLDER_PATTERNS = [
        r'_{2,}',  # 下划线 ___
        r'＿{2,}',  # 全角下划线
        r'\[填写?\]',  # [填写]
        r'\[.*?填写.*?\]',  # [请填写]、[需要填写]等
        r'（.*?填写.*?）',  # （请填写）
        r'\(.*?填写.*?\)',  # (请填写)
        r'\[.*?\]',  # 任意方括号内容
        r'XXX+',  # XXX
        r'xxx+',
    ]

    # 综合模式
    COMBINED_PATTERN = re.compile('|'.join(PLACEHOLDER_PATTERNS))

    def __init__(self):
        pass

    def detect_paragraph_blanks(self, doc: Document) -> List[Dict[str, Any]]:
        """
        检测段落中的空白内容
        """
        blanks = []

        for i, para in enumerate(doc.paragraphs):
            text = para.text.strip()
            if not text:
                continue

            # 检查是否包含占位符
            matches = list(self.COMBINED_PATTERN.finditer(text))
            if matches:
                for match in matches:
                    blanks.append({
                        "type": "paragraph",
                        "location": {
                            "type": "paragraph",
                            "paragraph_index": i,
                            "text": match.group(0)
                        },
                        "description": f"段落中包含未填写内容: {match.group(0)}",
                        "full_text": text
                    })

            # 检查是否是极短文本（可能是未填写）
            elif len(text) < 5 and text not in ['（可选）', '(可选)', '/', '—']:
                blanks.append({
                    "type": "paragraph",
                    "location": {
                        "type": "paragraph",
                        "paragraph_index": i,
                        "text": text
                    },
                    "description": f"内容过短，可能未填写: {text}",
                    "full_text": text
                })

        print(f"[空白检测] 段落空白: 发现 {len(blanks)} 个")
        return blanks

    def detect_table_blanks(self, doc: Document) -> List[Dict[str, Any]]:
        """
        检测表格中的空白单元格
        备注/说明列不进行空校验，只进行内容审核
        """
        blanks = []

        for table_idx, table in enumerate(doc.tables):
            # 跳过没有行的表格
            if not table.rows:
                continue

            # 识别备注列（列名包含"备注"、"说明"、"注释"、"其他"等，或是最后一列）
            remark_col_indices = set()
            if table.rows and table.rows[0].cells:
                for col_idx, cell in enumerate(table.rows[0].cells):
                    header_text = cell.text.strip()
                    if any(keyword in header_text for keyword in ['备注', '说明', '注释', '其他', '注意']):
                        remark_col_indices.add(col_idx)
                # 最后一列通常也是备注列
                remark_col_indices.add(len(table.rows[0].cells) - 1)

            for row_idx, row in enumerate(table.rows):
                for col_idx, cell in enumerate(row.cells):
                    text = cell.text.strip()

                    # 跳过表头和备注列的空校验
                    if row_idx == 0 or col_idx in remark_col_indices:
                        continue

                    # 空单元格
                    if not text:
                        blanks.append({
                            "type": "table",
                            "location": {
                                "type": "table",
                                "table_index": table_idx,
                                "row": row_idx,
                                "col": col_idx,
                                "text": ""
                            },
                            "description": f"表格单元格为空 (表格{table_idx+1}, 行{row_idx+1}, 列{col_idx+1})",
                            "table_position": f"表格{table_idx+1}"
                        })

                    # 包含占位符
                    elif self.COMBINED_PATTERN.search(text):
                        match = self.COMBINED_PATTERN.search(text)
                        blanks.append({
                            "type": "table",
                            "location": {
                                "type": "table",
                                "table_index": table_idx,
                                "row": row_idx,
                                "col": col_idx,
                                "text": match.group(0)
                            },
                            "description": f"表格单元格包含占位符: {match.group(0)}",
                            "table_position": f"表格{table_idx+1}",
                            "full_text": text
                        })

                    # 极短内容（且不是常见的固定值）
                    elif len(text) <= 2 and text not in ['/', '—', '√', '×', '✔', '✘']:
                        blanks.append({
                            "type": "table",
                            "location": {
                                "type": "table",
                                "table_index": table_idx,
                                "row": row_idx,
                                "col": col_idx,
                                "text": text
                            },
                            "description": f"表格单元格内容过短: {text}",
                            "table_position": f"表格{table_idx+1}",
                            "full_text": text
                        })

        print(f"[空白检测] 表格空白: 发现 {len(blanks)} 个")
        return blanks

    def detect_all(self, file_content: bytes, filename: str) -> List[Dict[str, Any]]:
        """
        检测所有空白内容
        """
        print(f"[空白检测] 开始检测，文件: {filename}")

        ext = filename.split(".")[-1].lower()
        if ext != "docx":
            print(f"[空白检测] 非Word文档，跳过空白检测")
            return []

        try:
            doc = Document(BytesIO(file_content))

            paragraph_blanks = self.detect_paragraph_blanks(doc)
            table_blanks = self.detect_table_blanks(doc)

            all_blanks = paragraph_blanks + table_blanks
            print(f"[空白检测] 检测完成，共发现 {len(all_blanks)} 个空白项")

            return all_blanks

        except Exception as e:
            print(f"[空白检测] 检测出错: {e}")
            return []

    def get_blank_summary(self, blanks: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        获取空白检测摘要
        """
        paragraph_count = sum(1 for b in blanks if b["type"] == "paragraph")
        table_count = sum(1 for b in blanks if b["type"] == "table")

        return {
            "total": len(blanks),
            "paragraph": paragraph_count,
            "table": table_count,
            "has_blanks": len(blanks) > 0
        }
