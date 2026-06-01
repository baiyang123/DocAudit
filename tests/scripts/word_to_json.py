#!/usr/bin/env python
# -*- coding: utf-8 -*-

"""
Word (DOCX) 转 JSON 转换脚本
支持段落、格式样式、标题级别、列表缩进及表格（含嵌套表格）的结构化提取。
"""

import os
import sys
import json
import argparse
from datetime import datetime

# 添加项目根目录到模块搜索路径，以便可以使用项目内的其他模块（如有需要）
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    from docx import Document
    from docx.document import Document as _Document
    from docx.oxml.text.paragraph import CT_P
    from docx.oxml.table import CT_Tbl
    from docx.table import _Cell, Table
    from docx.text.paragraph import Paragraph
except ImportError:
    print("错误：未找到 python-docx 库。请先安装它（pip install python-docx）。")
    sys.exit(1)

def iter_block_items(parent):
    """
    按文档中的自然物理顺序，依次产出段落和表格子项。
    parent 可以是 Document 或 _Cell 对象。
    """
    if isinstance(parent, _Document):
        parent_elm = parent.element.body
    elif isinstance(parent, _Cell):
        parent_elm = parent._tc
    else:
        raise ValueError("Parent 必须是 Document 或 _Cell 类型")

    for child in parent_elm.iterchildren():
        if isinstance(child, CT_P):
            yield Paragraph(child, parent)
        elif isinstance(child, CT_Tbl):
            yield Table(child, parent)

def parse_paragraph(paragraph, simple_mode=False):
    """
    解析段落，提取文本、样式、对齐方式、缩进及 Run 级别的样式。
    """
    p_text = paragraph.text
    p_style = paragraph.style.name if paragraph.style else "Normal"
    
    p_data = {
        "type": "paragraph",
        "text": p_text,
        "style": p_style
    }
    
    if simple_mode:
        return p_data

    # 详细模式下的段落级别元数据
    if paragraph.alignment is not None:
        p_data["alignment"] = str(paragraph.alignment)
    
    # 段落格式（缩进、间距等）
    try:
        p_format = paragraph.paragraph_format
        p_data["format"] = {
            "left_indent_pt": p_format.left_indent.pt if p_format.left_indent else None,
            "right_indent_pt": p_format.right_indent.pt if p_format.right_indent else None,
            "space_before_pt": p_format.space_before.pt if p_format.space_before else None,
            "space_after_pt": p_format.space_after.pt if p_format.space_after else None,
            "line_spacing": p_format.line_spacing if p_format.line_spacing else None,
        }
    except Exception:
        p_data["format"] = {}

    # Run 级别（富文本细粒度）解析
    runs_data = []
    for run in paragraph.runs:
        if not run.text:
            continue
        run_data = {
            "text": run.text
        }
        # 仅在非默认值时添加属性，使 JSON 更加紧凑
        if run.bold:
            run_data["bold"] = True
        if run.italic:
            run_data["italic"] = True
        if run.underline:
            run_data["underline"] = True
            
        try:
            if run.font:
                if run.font.name:
                    run_data["font_name"] = run.font.name
                if run.font.size:
                    run_data["font_size_pt"] = run.font.size.pt
                if run.font.color and run.font.color.rgb:
                    run_data["color_rgb"] = str(run.font.color.rgb)
        except Exception:
            pass
            
        runs_data.append(run_data)
        
    p_data["runs"] = runs_data
    return p_data

def parse_table(table, simple_mode=False):
    """
    递归解析表格，提取行、单元格，并支持单元格内嵌套表格的解析。
    """
    table_data = {
        "type": "table",
        "rows": []
    }
    
    for row in table.rows:
        row_data = {
            "cells": []
        }
        for cell in row.cells:
            # 递归解析单元格中的所有块元素（段落或嵌套表格）
            cell_blocks = parse_block_items(cell, simple_mode)
            
            cell_data = {
                "content": cell_blocks
            }
            if not simple_mode:
                try:
                    cell_data["width_pt"] = cell.width.pt if cell.width else None
                except Exception:
                    pass
            row_data["cells"].append(cell_data)
        table_data["rows"].append(row_data)
        
    return table_data

def parse_block_items(parent, simple_mode=False):
    """
    遍历父容器（文档或单元格）中的块级元素。
    """
    blocks = []
    for block in iter_block_items(parent):
        if isinstance(block, Paragraph):
            # 过滤掉完全空白的无用段落以精简 JSON，除非它们有特殊样式或包含其它 Run 元素
            if not block.text.strip() and len(block.runs) == 0:
                continue
            blocks.append(parse_paragraph(block, simple_mode))
        elif isinstance(block, Table):
            blocks.append(parse_table(block, simple_mode))
    return blocks

def docx_to_dict(file_path, simple_mode=False):
    """
    读取 docx 文件并返回结构化的 dict 对象。
    """
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"文件不存在: {file_path}")
        
    doc = Document(file_path)
    
    # 提取核心文档属性
    metadata = {
        "filename": os.path.basename(file_path),
        "parser": "word_to_json.py",
        "timestamp": datetime.now().isoformat(),
    }
    
    try:
        props = doc.core_properties
        if props.title:
            metadata["title"] = props.title
        if props.author:
            metadata["author"] = props.author
        if props.created:
            metadata["created"] = props.created.isoformat()
        if props.modified:
            metadata["modified"] = props.modified.isoformat()
        if props.subject:
            metadata["subject"] = props.subject
        if props.keywords:
            metadata["keywords"] = props.keywords
    except Exception as e:
        metadata["metadata_error"] = str(e)

    # 递归提取正文内容
    content = parse_block_items(doc, simple_mode)
    
    # 统计段落和表格总数
    def count_blocks(blocks):
        paras = 0
        tables = 0
        for b in blocks:
            if b["type"] == "paragraph":
                paras += 1
            elif b["type"] == "table":
                tables += 1
                # 递归统计单元格内的块
                for row in b["rows"]:
                    for cell in row["cells"]:
                        p, t = count_blocks(cell["content"])
                        paras += p
                        tables += t
        return paras, tables
        
    paragraph_count, table_count = count_blocks(content)
    metadata["paragraph_count"] = paragraph_count
    metadata["table_count"] = table_count

    return {
        "metadata": metadata,
        "content": content
    }

def run_self_test():
    """
    自动查找 test 目录下的一个示例 docx 文件进行解析，并输出成果预览。
    """
    print("\n" + "="*60)
    print("[测试] 启动 Word 转 JSON 自动测试模式...")
    print("="*60)
    
    test_dir = os.path.dirname(os.path.abspath(__file__))
    docx_files = [f for f in os.listdir(test_dir) if f.endswith('.docx') and not f.startswith('~$')]
    
    if not docx_files:
        print("[错误] 未在 test 目录下找到任何 .docx 文件，无法进行自测试。")
        return False
        
    # 优先选个文本不太大的，比如“保安合同_完整版（含签名）.docx”
    preferred = "保安合同_完整版（含签名）.docx"
    if preferred in docx_files:
        target_name = preferred
    else:
        target_name = docx_files[0]
        
    target_file = os.path.join(test_dir, target_name)
    print(f"[文件] 发现示例文件: {target_file}")
    
    output_file = target_file.rsplit('.', 1)[0] + ".json"
    print(f"[转换] 正在转换并输出到: {output_file} ...")
    
    try:
        result = docx_to_dict(target_file, simple_mode=False)
        
        # 写入 JSON
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(result, f, indent=4, ensure_ascii=False)
            
        print("[成功] 转换成功！")
        print("\n[统计] 解析统计信息:")
        print(f"   文件名: {result['metadata']['filename']}")
        print(f"   段落总数 (含表格内): {result['metadata']['paragraph_count']}")
        print(f"   表格总数 (含嵌套表): {result['metadata']['table_count']}")
        if "created" in result['metadata']:
            print(f"   创建时间: {result['metadata']['created']}")
            
        print("\n[预览] 前几段内容预览 (JSON格式):")
        # 预览前5个主要块级元素
        preview_blocks = result['content'][:5]
        print(json.dumps(preview_blocks, indent=2, ensure_ascii=False))
        
        print("\n" + "="*60)
        print(f"[完成] 自测试通过！生成的 JSON 文件已保存在：\n{output_file}")
        print("="*60 + "\n")
        return True
    except Exception as e:
        print(f"[错误] 自测试失败，发生错误: {str(e)}")
        import traceback
        traceback.print_exc()
        return False

def main():
    parser = argparse.ArgumentParser(
        description="将 Word (.docx) 文件转换为结构化的 JSON 格式，保留排版顺序、文本样式和表格结构。"
    )
    parser.add_argument(
        "input", 
        nargs="?",
        help="输入 Word (.docx) 文件的路径。如果传入目录，将转换该目录下所有的 .docx 文件。"
    )
    parser.add_argument(
        "-o", "--output", 
        help="输出 JSON 文件的路径。如果输入为目录，此项将作为输出 JSON 目录。"
    )
    parser.add_argument(
        "-s", "--simple", 
        action="store_true", 
        help="极简模式：不解析 Run 级别文字细节（粗体/斜体/字体/颜色等）和缩进，仅保留段落文本及表格结构。"
    )
    parser.add_argument(
        "--no-pretty", 
        action="store_true", 
        help="不进行美化格式输出：不采用缩进排版，直接输出单行紧凑 JSON（可节省空间）。"
    )
    parser.add_argument(
        "-v", "--verbose", 
        action="store_true", 
        help="显示详细日志输出。"
    )

    args = parser.parse_args()

    # 如果没有任何参数，则启动自测试模式
    if args.input is None:
        run_self_test()
        return

    input_path = os.path.abspath(args.input)
    indent_val = None if args.no_pretty else 4

    if os.path.isdir(input_path):
        # 目录批量转换
        print(f"[目录] 批量处理目录: {input_path}")
        docx_files = [f for f in os.listdir(input_path) if f.endswith('.docx') and not f.startswith('~$')]
        
        if not docx_files:
            print("[警告] 目录中没有找到可转换 .docx 文件。")
            return
            
        out_dir = os.path.abspath(args.output) if args.output else input_path
        os.makedirs(out_dir, exist_ok=True)
        
        success_count = 0
        for docx_file in docx_files:
            file_path = os.path.join(input_path, docx_file)
            out_file_name = docx_file.rsplit('.', 1)[0] + ".json"
            out_file_path = os.path.join(out_dir, out_file_name)
            
            if args.verbose:
                print(f"[转换] 正在转换 {docx_file} -> {out_file_name} ...")
                
            try:
                data = docx_to_dict(file_path, simple_mode=args.simple)
                with open(out_file_path, 'w', encoding='utf-8') as f:
                    json.dump(data, f, indent=indent_val, ensure_ascii=False)
                success_count += 1
            except Exception as e:
                print(f"[失败] 转换失败 {docx_file}: {str(e)}")
                
        print(f"[完成] 批量处理完成！成功转换 {success_count}/{len(docx_files)} 个文档。")
        
    else:
        # 单文件转换
        if not os.path.exists(input_path):
            print(f"[错误] 输入文件不存在: {input_path}")
            sys.exit(1)
            
        out_path = args.output
        if not out_path:
            out_path = input_path.rsplit('.', 1)[0] + ".json"
            
        if args.verbose:
            print(f"[转换] 正在转换: {input_path}")
            print(f"[输出] 输出目标: {out_path}")
            
        try:
            data = docx_to_dict(input_path, simple_mode=args.simple)
            with open(out_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=indent_val, ensure_ascii=False)
            print(f"[成功] 转换完成！JSON 已保存至: {out_path}")
        except Exception as e:
            print(f"[错误] 转换过程中发生错误: {str(e)}")
            if args.verbose:
                import traceback
                traceback.print_exc()
            sys.exit(1)

if __name__ == "__main__":
    main()
