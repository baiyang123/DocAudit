# template_validator.py
import re
from typing import Dict, List, Any
from docx import Document
from io import BytesIO

class TemplateValidator:
    """
    模板校验器 - 校验上传文档是否与选定模板匹配
    """

    # 标题正则模式（匹配中文数字标题、阿拉伯数字标题等）
    TITLE_PATTERNS = [
        r'^[一二三四五六七八九十]+[、\.]\s*(.+)$',  # 一、xxx
        r'^\d+[、\.]\s*(.+)$',  # 1、xxx 或 1. xxx
        r'^第[一二三四五六七八九十]+[章节条款篇]\s*(.+)$',  # 第一章、第一条
        r'^\d+\.\d+\s*(.+)$',  # 1.1 xxx
    ]

    def __init__(self, similarity_threshold: float = 0.8):
        self.similarity_threshold = similarity_threshold

    def extract_titles(self, doc: Document) -> List[Dict[str, Any]]:
        """
        从文档中提取标题列表
        返回: [{"text": "标题文字", "level": 1, "index": 段落索引}]
        """
        titles = []

        for i, para in enumerate(doc.paragraphs):
            text = para.text.strip()
            if not text:
                continue

            # 检查是否匹配标题模式
            for pattern in self.TITLE_PATTERNS:
                match = re.match(pattern, text)
                if match:
                    titles.append({
                        "text": text,
                        "content": match.group(1) if match.groups() else text,
                        "index": i
                    })
                    break

        print(f"[模板校验] 提取到 {len(titles)} 个标题")
        return titles

    def calculate_similarity(self, titles1: List[str], titles2: List[str]) -> float:
        """
        计算两个标题列表的相似度
        使用简单的编辑距离算法
        """
        if not titles1 or not titles2:
            return 0.0

        # 使用集合计算交集
        set1 = set(titles1)
        set2 = set(titles2)

        intersection = len(set1 & set2)
        union = len(set1 | set2)

        if union == 0:
            return 0.0

        similarity = intersection / union
        print(f"[模板校验] 标题相似度: {similarity:.2%} (交集:{intersection}, 并集:{union})")
        return similarity

    def validate(self, template_file: bytes, uploaded_file: bytes, filename: str) -> Dict[str, Any]:
        """
        校验上传文档是否与模板匹配
        """
        print(f"[模板校验] 开始校验，上传文件: {filename}")

        # 解析模板
        try:
            template_doc = Document(BytesIO(template_file))
            template_titles = self.extract_titles(template_doc)
            template_title_texts = [t["content"] for t in template_titles]
            print(f"[模板校验] 模板标题: {template_title_texts[:5]}...")
        except Exception as e:
            print(f"[模板校验] 解析模板失败: {e}")
            return {"valid": True, "message": "无法解析模板，跳过校验", "similarity": 0}

        # 解析上传文档
        try:
            ext = filename.split(".")[-1].lower()
            if ext == "docx":
                uploaded_doc = Document(BytesIO(uploaded_file))
                uploaded_titles = self.extract_titles(uploaded_doc)
                uploaded_title_texts = [t["content"] for t in uploaded_titles]
            else:
                # PDF/图片无法提取结构，跳过校验
                return {"valid": True, "message": "非Word文档，跳过模板校验", "similarity": 0}

            print(f"[模板校验] 上传文档标题: {uploaded_title_texts[:5]}...")

            # 计算相似度
            if not template_titles:
                return {"valid": True, "message": "模板无标题结构，跳过校验", "similarity": 0}

            similarity = self.calculate_similarity(template_title_texts, uploaded_title_texts)

            # 判断是否通过
            if similarity >= self.similarity_threshold:
                return {
                    "valid": True,
                    "message": f"模板校验通过，相似度 {similarity:.1%}",
                    "similarity": similarity,
                    "template_titles": template_title_texts,
                    "uploaded_titles": uploaded_title_texts
                }
            else:
                missing = set(template_title_texts) - set(uploaded_title_texts)
                return {
                    "valid": False,
                    "message": f"模板校验失败，相似度仅 {similarity:.1%}，请确认使用了正确的模板",
                    "similarity": similarity,
                    "missing_titles": list(missing),
                    "template_titles": template_title_texts,
                    "uploaded_titles": uploaded_title_texts
                }

        except Exception as e:
            print(f"[模板校验] 校验过程出错: {e}")
            return {"valid": True, "message": f"校验出错，跳过: {str(e)}", "similarity": 0}
