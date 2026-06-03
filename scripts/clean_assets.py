#!/usr/bin/env python3
"""
清理 templates/assets 目录中的旧构建文件
保留 favicon.ico 和最新被 index.html 引用的文件
"""
import os
import re
import glob

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS_DIR = os.path.join(BASE_DIR, "templates", "assets")
INDEX_HTML = os.path.join(BASE_DIR, "templates", "index.html")


def get_referenced_files():
    """从 index.html 中提取被引用的文件名"""
    if not os.path.exists(INDEX_HTML):
        return set()

    with open(INDEX_HTML, 'r', encoding='utf-8') as f:
        content = f.read()

    # 提取 /assets/xxx.js 和 /assets/xxx.css
    pattern = r'/assets/([-\w]+\.(?:js|css))'
    matches = re.findall(pattern, content)
    return set(matches)


def clean_assets():
    """清理未被引用的 assets 文件"""
    referenced = get_referenced_files()
    print(f"[清理] index.html 引用的文件: {referenced}")

    # 保留的文件列表
    keep_files = {"favicon.ico"}
    keep_files.update(referenced)

    # 查找所有 js 和 css 文件
    js_files = glob.glob(os.path.join(ASSETS_DIR, "*.js"))
    css_files = glob.glob(os.path.join(ASSETS_DIR, "*.css"))
    all_files = js_files + css_files

    removed_count = 0
    kept_count = 0

    for file_path in all_files:
        filename = os.path.basename(file_path)

        if filename in keep_files:
            kept_count += 1
            print(f"[保留] {filename}")
        else:
            os.remove(file_path)
            removed_count += 1
            print(f"[删除] {filename}")

    print(f"\n[完成] 保留 {kept_count} 个文件，删除 {removed_count} 个文件")


if __name__ == "__main__":
    clean_assets()
