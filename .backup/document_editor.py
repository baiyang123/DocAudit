# document_editor.py
import os
import tempfile
from typing import Dict, Any, List
from docx import Document
from io import BytesIO

class DocumentEditor:
    """
    文档编辑器 - 支持修改Word文档内容
    """

    def __init__(self):
        # 临时存储修改后的文档
        self.temp_dir = tempfile.gettempdir()
        self.temp_files = {}  # {session_id: file_path}
        self.original_filenames = {}  # {session_id: original_filename}

    def apply_modifications(self, file_content: bytes, filename: str, modifications: List[Dict[str, Any]]) -> bytes:
        """
        应用修改到文档
        modifications: [{"location": {...}, "new_text": "xxx"}]
        """
        print(f"[文档编辑] 开始修改文档，共 {len(modifications)} 处修改")

        ext = filename.split(".")[-1].lower()
        if ext != "docx":
            raise ValueError("只支持修改Word文档(.docx)")

        try:
            # 加载文档
            doc = Document(BytesIO(file_content))

            for mod in modifications:
                location = mod.get("location", {})
                new_text = mod.get("new_text", "")

                if location.get("type") == "paragraph":
                    # 修改段落
                    para_idx = location.get("paragraph_index")
                    if para_idx is not None and para_idx < len(doc.paragraphs):
                        old_text = doc.paragraphs[para_idx].text
                        # 替换占位符或整体替换
                        if "text" in location and location["text"]:
                            # 替换特定文本
                            doc.paragraphs[para_idx].text = old_text.replace(location["text"], new_text)
                        else:
                            # 整体替换
                            doc.paragraphs[para_idx].text = new_text
                        print(f"[文档编辑] 修改段落 {para_idx}: '{old_text[:30]}...' -> '{new_text[:30]}...'")

                elif location.get("type") == "table":
                    # 修改表格单元格
                    table_idx = location.get("table_index")
                    row = location.get("row")
                    col = location.get("col")

                    if (table_idx is not None and table_idx < len(doc.tables) and
                        row is not None and col is not None):
                        table = doc.tables[table_idx]
                        if row < len(table.rows) and col < len(table.rows[row].cells):
                            old_text = table.rows[row].cells[col].text
                            table.rows[row].cells[col].text = new_text
                            print(f"[文档编辑] 修改表格 {table_idx}[{row},{col}]: '{old_text}' -> '{new_text}'")

            # 保存到内存
            output = BytesIO()
            doc.save(output)
            output.seek(0)
            result = output.read()

            print(f"[文档编辑] 修改完成，文档大小: {len(result)} bytes")
            return result

        except Exception as e:
            print(f"[文档编辑] 修改失败: {e}")
            raise

    def save_temp_file(self, file_content: bytes, session_id: str, filename: str) -> str:
        """
        保存临时文件（用于下载）
        """
        temp_path = os.path.join(self.temp_dir, f"doc_audit_{session_id}_{filename}")

        with open(temp_path, "wb") as f:
            f.write(file_content)

        self.temp_files[session_id] = temp_path
        self.original_filenames[session_id] = filename  # 保存原始文件名
        print(f"[文档编辑] 保存临时文件: {temp_path}")

        return temp_path

    def get_temp_file(self, session_id: str) -> str:
        """
        获取临时文件路径
        """
        return self.temp_files.get(session_id)

    def get_original_filename(self, session_id: str) -> str:
        """
        获取原始文件名
        """
        return self.original_filenames.get(session_id)

    def cleanup_temp_file(self, session_id: str) -> None:
        """
        清理临时文件
        """
        if session_id in self.temp_files:
            try:
                os.remove(self.temp_files[session_id])
                del self.temp_files[session_id]
                print(f"[文档编辑] 清理临时文件: {session_id}")
            except:
                pass

    def get_download_filename(self, original_filename: str, modified: bool = True) -> str:
        """
        生成下载文件名
        """
        if not modified:
            return original_filename

        name, ext = os.path.splitext(original_filename)
        return f"{name}_已修改{ext}"


# 全局实例
document_editor = DocumentEditor()
