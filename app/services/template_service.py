# template_manager.py
import os
import shutil
import sys
from typing import List, Dict, Any
from fastapi import HTTPException, UploadFile

# 设置UTF-8编码（Windows兼容）
if sys.platform == 'win32':
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

# 获取项目根目录（从 app/services 向上两级到项目根）
BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TEMPLATES_DIR = os.path.join(BASE_DIR, "templates", "contract_templates")

class TemplateManager:
    def __init__(self, templates_dir: str = TEMPLATES_DIR):
        self.templates_dir = templates_dir
        # 确保目录存在
        os.makedirs(self.templates_dir, exist_ok=True)

    def get_template_tree(self) -> Dict[str, Any]:
        """
        获取模板树形结构
        返回: {"categories": [{"name": "分类名", "path": "路径", "templates": [...]}]}
        """
        print(f"[Template Manager] Scanning: {self.templates_dir}")

        if not os.path.exists(self.templates_dir):
            print(f"[Template Manager] Directory not found")
            return {"categories": []}

        categories = []

        # 遍历一级目录（分类）
        for category_name in os.listdir(self.templates_dir):
            category_path = os.path.join(self.templates_dir, category_name)

            # 只处理目录
            if not os.path.isdir(category_path):
                continue

            print(f"[Template Manager] Category: {category_name}")

            templates = []
            # 遍历二级文件（模板）
            for filename in os.listdir(category_path):
                file_path = os.path.join(category_path, filename)

                # 只处理 docx 文件
                if not filename.endswith(".docx"):
                    continue

                # 获取文件大小
                file_size = os.path.getsize(file_path)

                template_info = {
                    "id": f"{category_name}/{filename}",
                    "name": filename,
                    "size": file_size,
                    "size_human": self._format_size(file_size)
                }
                templates.append(template_info)

            if templates:
                categories.append({
                    "name": category_name,
                    "path": category_name,
                    "templates": sorted(templates, key=lambda x: x["name"])
                })

        print(f"[Template Manager] Found {len(categories)} categories")
        return {"categories": categories}

    def get_template_path(self, template_id: str) -> str:
        """
        根据模板ID获取完整文件路径
        template_id 格式: "分类名/文件名.docx"
        """
        file_path = os.path.join(self.templates_dir, template_id)
        if not os.path.exists(file_path):
            raise HTTPException(status_code=404, detail=f"Template not found: {template_id}")
        return file_path

    def create_category(self, category_name: str) -> Dict[str, Any]:
        """
        创建新分类（文件夹）
        """
        # 验证分类名
        if not category_name or not category_name.strip():
            raise HTTPException(status_code=400, detail="Category name cannot be empty")

        # 移除非法字符
        safe_name = category_name.strip().replace("/", "").replace("\\", "").replace(":", "")
        category_path = os.path.join(self.templates_dir, safe_name)

        if os.path.exists(category_path):
            raise HTTPException(status_code=400, detail=f"Category already exists: {safe_name}")

        os.makedirs(category_path, exist_ok=True)
        print(f"[Template Manager] Created category: {safe_name}")

        return {
            "name": safe_name,
            "path": safe_name,
            "templates": []
        }

    def upload_template(self, category_name: str, file: UploadFile) -> Dict[str, Any]:
        """
        上传模板到指定分类
        """
        if not file.filename.endswith(".docx"):
            raise HTTPException(status_code=400, detail="Only .docx format is supported")

        category_path = os.path.join(self.templates_dir, category_name)
        if not os.path.exists(category_path):
            raise HTTPException(status_code=404, detail=f"Category not found: {category_name}")

        # 保存文件
        file_path = os.path.join(category_path, file.filename)
        if os.path.exists(file_path):
            raise HTTPException(status_code=400, detail=f"Template already exists: {file.filename}")

        with open(file_path, "wb") as f:
            content = file.file.read()
            f.write(content)

        print(f"[Template Manager] Uploaded: {category_name}/{file.filename}")

        return {
            "id": f"{category_name}/{file.filename}",
            "name": file.filename,
            "size": len(content),
            "size_human": self._format_size(len(content))
        }

    def delete_template(self, template_id: str) -> None:
        """
        删除模板
        """
        file_path = self.get_template_path(template_id)
        os.remove(file_path)
        print(f"[Template Manager] Deleted: {template_id}")

    def _format_size(self, size: int) -> str:
        """格式化文件大小"""
        for unit in ['B', 'KB', 'MB', 'GB']:
            if size < 1024:
                return f"{size:.1f} {unit}"
            size /= 1024
        return f"{size:.1f} TB"


# 全局实例
template_manager = TemplateManager()
