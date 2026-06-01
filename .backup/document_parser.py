# document_parser.py
import os
import sys
from io import BytesIO
from docx import Document
import PyPDF2
from PIL import Image
import pytesseract

# 配置 Tesseract 路径（Windows 环境需要）
if sys.platform == "win32":
    # Windows 环境下，尝试从常见位置查找 tesseract
    possible_paths = [
        r"C:\Program Files\Tesseract-OCR\tesseract.exe",
        r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
        r"C:\Users\{}\AppData\Local\Programs\Tesseract-OCR\tesseract.exe".format(os.getenv("USERNAME", "")),
    ]
    for path in possible_paths:
        if os.path.exists(path):
            pytesseract.pytesseract.tesseract_cmd = path
            print(f"[OCR配置] 找到 Tesseract: {path}")
            break
    else:
        # 如果没有找到，尝试使用系统 PATH
        print("[OCR配置] 未找到 Tesseract，将使用系统 PATH")

# Docker/Linux 环境下 tesseract 通常在 /usr/bin/tesseract

def extract_text_from_docx(file_content: bytes) -> str:
    print(f"[DOCX解析] 开始解析docx文件，大小：{len(file_content)} 字节")
    try:
        doc = Document(BytesIO(file_content))
        text = "\n".join([para.text for para in doc.paragraphs])
        print(f"[DOCX解析] 成功解析，提取文本长度：{len(text)} 字符")
        return text
    except Exception as e:
        print(f"[DOCX解析] 失败：{str(e)}")
        raise ValueError(f"解析docx文件失败，请确认文件是有效的Word文档：{str(e)}")

def extract_text_from_pdf(file_content: bytes) -> str:
    print(f"[PDF解析] 开始解析PDF文件，大小：{len(file_content)} 字节")
    try:
        reader = PyPDF2.PdfReader(BytesIO(file_content))
        text = ""
        page_count = len(reader.pages)
        print(f"[PDF解析] 总页数：{page_count}")
        for i, page in enumerate(reader.pages):
            page_text = page.extract_text()
            if page_text:
                text += page_text
            print(f"[PDF解析] 第{i+1}页提取字符数：{len(page_text) if page_text else 0}")
        print(f"[PDF解析] 完成，总文本长度：{len(text)} 字符")
        return text
    except Exception as e:
        print(f"[PDF解析] 失败：{str(e)}")
        raise ValueError(f"解析PDF文件失败，请确认文件是有效的PDF文档：{str(e)}")

def extract_text_from_image(file_content: bytes) -> str:
    print(f"[图片解析] 开始解析图片，大小：{len(file_content)} 字节")
    try:
        image = Image.open(BytesIO(file_content))
        print(f"[图片解析] 图片格式：{image.format}，尺寸：{image.size}")
        # 使用中文OCR
        text = pytesseract.image_to_string(image, lang="chi_sim")
        print(f"[图片解析] 成功解析，提取文本长度：{len(text)} 字符")
        return text
    except Exception as e:
        print(f"[图片解析] 失败：{str(e)}")
        raise ValueError(f"解析图片失败，请确认文件是有效的图片格式：{str(e)}")

def extract_contract_text(file_content: bytes, filename: str) -> str:
    ext = os.path.splitext(filename)[1].lower()
    print(f"[解析器] 文件：{filename}，扩展名：{ext}")
    if ext == ".docx":
        return extract_text_from_docx(file_content)
    elif ext == ".pdf":
        return extract_text_from_pdf(file_content)
    elif ext in [".jpg", ".jpeg", ".png", ".gif", ".bmp", ".tiff"]:
        return extract_text_from_image(file_content)
    else:
        print(f"[解析器] 不支持的文件格式：{ext}")
        raise ValueError(f"不支持的文件格式：{ext}")


def extract_attachment_list(doc) -> list:
    """
    从文档中提取附件列表（从"十三、附件"或类似章节）
    返回: ["附件一：xxx", "附件二：xxx", ...]
    """
    import re
    attachments = []

    # 查找附件章节
    for i, para in enumerate(doc.paragraphs):
        text = para.text.strip()
        # 匹配"十三、附件"或类似章节
        if re.match(r'^[一二三四五六七八九十百千]+、\s*附件', text):
            # 向后查找附件列表
            for j in range(i+1, min(i+20, len(doc.paragraphs))):
                next_text = doc.paragraphs[j].text.strip()
                if not next_text:
                    continue
                # 匹配附件格式：附件X、xxx 或 附件X：xxx
                match = re.match(r'^附件[一二三四五六七八九十百千\d]+[、：:.]\s*(.+)', next_text)
                if match:
                    attachments.append(next_text)
                # 如果遇到其他章节，停止
                elif re.match(r'^[一二三四五六七八九十百千]+、', next_text):
                    break
            break

    return attachments


def extract_contract_with_tables(file_content: bytes, filename: str) -> dict:
    """
    提取合同内容，包括段落和表格
    返回: {"text": "...", "tables": [{"title": "...", "content": "...", "rows": 10, "cols": 4}]}
    """
    ext = os.path.splitext(filename)[1].lower()
    print(f"[解析器] 文件：{filename}，扩展名：{ext}")

    if ext != ".docx":
        # 非 Word 文档，只返回文本
        return {
            "text": extract_contract_text(file_content, filename),
            "tables": [],
            "has_tables": False
        }

    try:
        from docx import Document
        doc = Document(BytesIO(file_content))

        # 提取段落文本
        text = "\n".join([para.text for para in doc.paragraphs])

        # 提取附件列表
        attachment_list = extract_attachment_list(doc)

        # 提取表格
        tables = []
        for i, table in enumerate(doc.tables):
            # 获取表格内容
            table_text = []
            for row in table.rows:
                row_text = [cell.text.strip() for cell in row.cells]
                table_text.append(" | ".join(row_text))

            table_content = "\n".join(table_text)

            # 获取标题（优先从内容中识别附件标题）
            title = f"表格{i+1}"

            # 检查第一行是否包含附件标题
            if table.rows and table.rows[0].cells:
                first_row_text = table_text[0] if table_text else ""
                # 查找"附件"关键词
                for cell_text in table.rows[0].cells:
                    cell_text_clean = cell_text.text.strip()
                    if cell_text_clean.startswith("附件"):
                        title = cell_text_clean
                        break
                # 如果第一行没找到，检查整个第一行文本
                if title == f"表格{i+1}" and "附件" in first_row_text:
                    # 从第一行提取附件标题
                    parts = first_row_text.split(" | ")
                    for part in parts:
                        part = part.strip()
                        if part.startswith("附件") and len(part) > 5:
                            title = part
                            break

                # 如果还是没有找到，尝试从附件列表中按顺序匹配
                if title == f"表格{i+1}" and attachment_list and i < len(attachment_list):
                    title = attachment_list[i]

            tables.append({
                "index": i,
                "title": title,
                "content": table_content,
                "rows": len(table.rows),
                "cols": len(table.columns),
                "char_count": len(table_content)
            })

        print(f"[解析器] 提取文本：{len(text)} 字符，表格：{len(tables)} 个")

        return {
            "text": text,
            "tables": tables,
            "has_tables": len(tables) > 0
        }

    except Exception as e:
        print(f"[解析器] 表格提取失败：{str(e)}")
        return {
            "text": extract_text_from_docx(file_content),
            "tables": [],
            "has_tables": False
        }
