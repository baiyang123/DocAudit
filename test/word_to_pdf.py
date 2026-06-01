#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Word转PDF脚本
支持Windows（使用Microsoft Word或LibreOffice）和Linux（使用LibreOffice）
"""

import os
import sys
from pathlib import Path


def convert_with_win32com(docx_path, pdf_path):
    """使用win32com调用Microsoft Word进行转换（Windows）"""
    try:
        import win32com.client

        word = win32com.client.Dispatch("Word.Application")
        word.Visible = False

        doc = word.Documents.Open(str(docx_path.absolute()))
        doc.SaveAs(str(pdf_path.absolute()), FileFormat=17)  # 17 = PDF
        doc.Close()
        word.Quit()

        print(f"[OK] 转换成功: {pdf_path.name}")
        return True
    except Exception as e:
        print(f"[ERROR] win32com转换失败: {e}")
        return False


def convert_with_docx2pdf(docx_path, pdf_path):
    """使用docx2pdf库进行转换（Windows）"""
    try:
        from docx2pdf import convert

        convert(str(docx_path.absolute()), str(pdf_path.absolute()))
        print(f"[OK] 转换成功: {pdf_path.name}")
        return True
    except Exception as e:
        print(f"[ERROR] docx2pdf转换失败: {e}")
        return False


def convert_with_libreoffice(docx_path, pdf_path):
    """使用LibreOffice命令行进行转换（跨平台）"""
    import subprocess

    try:
        # Windows下LibreOffice路径
        if sys.platform == "win32":
            libreoffice_paths = [
                r"C:\Program Files\LibreOffice\program\soffice.exe",
                r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
                r"C:\Program Files\LibreOffice\program\soffice.com",
            ]
            soffice = None
            for path in libreoffice_paths:
                if os.path.exists(path):
                    soffice = path
                    break

            if not soffice:
                # 尝试从PATH查找
                soffice = "soffice"
        else:
            soffice = "soffice"

        cmd = [
            soffice,
            "--headless",
            "--convert-to", "pdf",
            "--outdir", str(pdf_path.parent.absolute()),
            str(docx_path.absolute())
        ]

        result = subprocess.run(cmd, capture_output=True, text=True)

        if result.returncode == 0:
            print(f"[OK] 转换成功: {pdf_path.name}")
            return True
        else:
            print(f"[ERROR] LibreOffice转换失败: {result.stderr}")
            return False
    except Exception as e:
        print(f"[ERROR] LibreOffice转换失败: {e}")
        return False


def convert_docx_to_pdf(docx_path, pdf_path=None):
    """
    将Word文档转换为PDF

    Args:
        docx_path: Word文档路径
        pdf_path: 输出PDF路径（可选，默认与docx同名）

    Returns:
        bool: 转换是否成功
    """
    docx_path = Path(docx_path)

    if not docx_path.exists():
        print(f"[ERROR] 文件不存在: {docx_path}")
        return False

    if pdf_path is None:
        pdf_path = docx_path.with_suffix(".pdf")
    else:
        pdf_path = Path(pdf_path)

    print(f"正在转换: {docx_path.name} -> {pdf_path.name}")

    # 尝试不同的转换方法
    # Windows优先使用win32com/docx2pdf，然后尝试LibreOffice
    if sys.platform == "win32":
        # 方法1: win32com
        if convert_with_win32com(docx_path, pdf_path):
            return True

        # 方法2: docx2pdf
        if convert_with_docx2pdf(docx_path, pdf_path):
            return True

    # 方法3: LibreOffice（跨平台）
    if convert_with_libreoffice(docx_path, pdf_path):
        return True

    print(f"[ERROR] 所有转换方法均失败，请安装Microsoft Word或LibreOffice")
    return False


def main():
    """主函数"""
    # 设置默认路径
    test_dir = Path(__file__).parent
    docx_file = test_dir / "保安合同_完整版（含签名）.docx"
    pdf_file = test_dir / "保安合同_完整版（含签名）.pdf"

    # 命令行参数支持
    if len(sys.argv) > 1:
        docx_file = Path(sys.argv[1])
        pdf_file = docx_file.with_suffix(".pdf")

    if len(sys.argv) > 2:
        pdf_file = Path(sys.argv[2])

    # 执行转换
    success = convert_docx_to_pdf(docx_file, pdf_file)

    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
