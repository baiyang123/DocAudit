# docx_preview.py
from typing import Optional
from docx import Document
from io import BytesIO
from docx.enum.text import WD_ALIGN_PARAGRAPH

class DocxPreview:
    """
    Word文档预览 - 将docx转换为HTML
    """

    def __init__(self):
        pass

    def _escape_html(self, text: str) -> str:
        """转义HTML特殊字符"""
        return (text
                .replace("&", "&amp;")
                .replace("<", "&lt;")
                .replace(">", "&gt;")
                .replace('"', "&quot;")
                .replace("\n", "<br>"))

    def _render_paragraph(self, para, index: int) -> str:
        """渲染段落为HTML"""
        text = para.text.strip()
        if not text:
            return ""

        # 检查对齐方式
        alignment = ""
        if para.alignment == WD_ALIGN_PARAGRAPH.CENTER:
            alignment = "text-align: center;"
        elif para.alignment == WD_ALIGN_PARAGRAPH.RIGHT:
            alignment = "text-align: right;"

        # 检查是否是标题（根据样式或格式）
        is_title = False
        if para.style.name.startswith('Heading'):
            is_title = True
        elif len(text) < 50 and text.endswith(('：', ':', '。')):
            # 可能是标题
            pass

        tag = "h3" if is_title else "p"

        return f'<{tag} data-type="paragraph" data-index="{index}" style="{alignment}">{self._escape_html(text)}</{tag}>'

    def _render_table(self, table, table_index: int) -> str:
        """渲染表格为HTML"""
        html = f'<table data-type="table" data-index="{table_index}" class="preview-table">'

        for row_idx, row in enumerate(table.rows):
            html += "<tr>"
            for col_idx, cell in enumerate(row.cells):
                text = self._escape_html(cell.text.strip())
                # 第一行作为表头
                tag = "th" if row_idx == 0 else "td"
                html += f'<{tag} data-type="cell" data-table-index="{table_index}" data-row="{row_idx}" data-col="{col_idx}">{text}</{tag}>'
            html += "</tr>"

        html += "</table>"
        return html

    def to_html(self, file_content: bytes, filename: str) -> str:
        """
        将docx转换为HTML预览
        """
        print(f"[文档预览] 开始转换，文件: {filename}")

        ext = filename.split(".")[-1].lower()
        if ext != "docx":
            # 非docx文件，返回纯文本
            return f'<div class="preview-text" data-type="text">非Word文档，仅显示文本内容：<br>{self._escape_html(str(file_content[:500], "utf-8", errors="ignore"))}...</div>'

        try:
            doc = Document(BytesIO(file_content))

            html_parts = []
            html_parts.append('<div class="document-preview">')

            # 渲染段落
            para_index = 0
            for para in doc.paragraphs:
                para_html = self._render_paragraph(para, para_index)
                if para_html:
                    html_parts.append(para_html)
                para_index += 1

            # 渲染表格
            for table_idx, table in enumerate(doc.tables):
                table_html = self._render_table(table, table_idx)
                html_parts.append(table_html)

            html_parts.append('</div>')

            result = "\n".join(html_parts)
            print(f"[文档预览] 转换完成，HTML长度: {len(result)} 字符")

            return result

        except Exception as e:
            print(f"[文档预览] 转换出错: {e}")
            return f'<div class="preview-error">预览转换失败: {self._escape_html(str(e))}</div>'

    def get_preview_with_blanks(self, file_content: bytes, filename: str, blanks: list) -> dict:
        """
        获取带空白标记的预览
        """
        html = self.to_html(file_content, filename)

        # 为空白项添加高亮class
        for blank in blanks:
            loc = blank["location"]
            if loc["type"] == "paragraph":
                # 段落空白：在HTML中标记段落
                idx = loc["paragraph_index"]
                html = html.replace(
                    f'data-index="{idx}"',
                    f'data-index="{idx}" class="blank-item" data-blank-type="paragraph"'
                )
            elif loc["type"] == "table":
                # 表格空白：标记单元格
                html = html.replace(
                    f'data-row="{loc["row"]}" data-col="{loc["col"]}"',
                    f'data-row="{loc["row"]}" data-col="{loc["col"]}" class="blank-item" data-blank-type="table"'
                )

        return {
            "html": html,
            "blank_count": len(blanks)
        }

    def get_text_content(self, file_content: bytes, filename: str) -> str:
        """
        获取文档纯文本内容（用于PDF/图片）
        """
        if filename.endswith(".docx"):
            try:
                doc = Document(BytesIO(file_content))
                return "\n".join([p.text for p in doc.paragraphs if p.text.strip()])
            except:
                return "无法提取文本内容"
        else:
            # 对于已提取的文本内容
            return str(file_content, "utf-8", errors="ignore")
