# document_parser.py
import os
from io import BytesIO
from docx import Document
import PyPDF2
# from PIL import Image
# import pytesseract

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

# def extract_text_from_image(file_content: bytes) -> str:
#     print(f"[图片解析] 开始解析图片，大小：{len(file_content)} 字节")
#     try:
#         image = Image.open(BytesIO(file_content))
#         print(f"[图片解析] 图片格式：{image.format}，尺寸：{image.size}")
#         text = pytesseract.image_to_string(image, lang="chi_sim")
#         print(f"[图片解析] 成功解析，提取文本长度：{len(text)} 字符")
#         return text
#     except Exception as e:
#         print(f"[图片解析] 失败：{str(e)}")
#         raise ValueError(f"解析图片失败，请确认文件是有效的图片格式：{str(e)}")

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
