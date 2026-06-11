# main.py
import time
import os
import asyncio
import uuid
import concurrent.futures
import threading
import base64
from pydantic import BaseModel, Field
from fastapi import FastAPI, File, UploadFile, HTTPException, Form, BackgroundTasks
from fastapi.responses import HTMLResponse, StreamingResponse, FileResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
import uvicorn
from typing import Any, Optional

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core.audit_engine import audit_contract, audit_contract_stream_with_rules, audit_contract_chunked_stream
from app.services.template_service import template_manager
from app.services.template_validator import TemplateValidator
from app.core.blank_detector_v2 import blank_detector_v2
from app.services.document_service import DocxPreview
from app.services.document_editor import document_editor
from app.services.company_service import CompanyValidator
from app.services.supplement_generator import supplement_generator
from app.parsers.header_comparator import compare_headers
from app.config.settings import TIANYANCHA_API_TOKEN, ENABLE_COMPANY_VALIDATION, SKIP_LIANDONG_VALIDATION
from app.core.ai_risk_parser import parse_ai_risks
from app.parsers.audit_locations import attach_docx_location
from app.core.rules import infer_rule_category, list_rule_categories

app = FastAPI()

MAX_AUDIT_FILE_SIZE = 20 * 1024 * 1024
MAX_MAIN_CONTRACT_SIZE = 20 * 1024 * 1024
MAX_TEMPLATE_FILE_SIZE = 20 * 1024 * 1024
MAX_PREVIEW_FILE_SIZE = 20 * 1024 * 1024


class FinalReviewRequest(BaseModel):
    original_audit_result: str = ""
    included_risks: list[dict[str, Any]] = Field(default_factory=list)
    included_blanks: list[dict[str, Any]] = Field(default_factory=list)
    included_company_issues: list[dict[str, Any]] = Field(default_factory=list)
    included_header_issues: list[dict[str, Any]] = Field(default_factory=list)
    standpoint: str = "liandong"


async def read_upload_file_limited(file: UploadFile, max_size: int, label: str = "文件") -> bytes:
    content = await file.read()
    if len(content) > max_size:
        max_mb = max_size // 1024 // 1024
        raise HTTPException(status_code=413, detail=f"{label}大小不能超过 {max_mb}MB")
    return content


def sse_event(payload: dict) -> str:
    import json
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


HEADER_DUPLICATE_RULE_IDS = {"F001", "F006"}
HEADER_DUPLICATE_KEYWORDS = [
    "签约主体", "原合同名称", "合同名称", "合同编号", "原合同编号", "主合同编号",
    "厂房编号", "房产编号", "物业编号", "房屋编号", "房产位置", "厂房位置", "房屋位置",
    "签约面积", "预测建筑面积", "房产面积", "房屋面积",
]
FIXED_CLAUSE_DUPLICATE_KEYWORDS = [
    "固定条款", "原合同继续适用", "除本补充协议约定的事项外", "未约定的",
    "按原合同执行", "按照原合同约定执行", "组成部分", "冲突适用补充协议",
    "有冲突之处", "以本补充协议为准", "适用本补充协议", "签约生效",
    "生效份数", "同等法律效力",
]


def _risk_text(item: dict) -> str:
    return " ".join(
        str(item.get(key) or "")
        for key in ("id", "name", "title", "description", "suggestion", "advice", "reason", "clause", "matched_content", "excel_reference")
    )


def _is_header_or_fixed_clause_risk(item: dict) -> bool:
    text = _risk_text(item)
    if item.get("id") in HEADER_DUPLICATE_RULE_IDS:
        return True
    return any(keyword in text for keyword in HEADER_DUPLICATE_KEYWORDS + FIXED_CLAUSE_DUPLICATE_KEYWORDS)


def filter_header_duplicate_risks(items: list) -> list:
    """移除已由抬头对比覆盖的风险项，避免警告风险重复展示。"""
    return [item for item in (items or []) if not _is_header_or_fixed_clause_risk(item)]

# 允许跨域
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# BASE_DIR 指向项目��目录（main.py 现在在 app/ 目录下）
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 挂载静态文件目录用于加载 React 前端打包后的 JS 和 CSS 资源
assets_dir = os.path.join(BASE_DIR, "templates", "assets")
os.makedirs(assets_dir, exist_ok=True)
app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

# 处理 favicon 请求 - 直接返回文件（vite 把 public 目录内容复制到 templates 根目录）
from fastapi.responses import FileResponse
@app.get("/favicon.ico", include_in_schema=False)
async def favicon():
    return FileResponse(os.path.join(BASE_DIR, "templates", "favicon.ico"))

TEMPLATE_PATH = os.path.join(BASE_DIR, "templates", "index.html")

@app.get("/", response_class=HTMLResponse)
async def root():
    print(f"[INFO] 收到首页请求")
    try:
        with open(TEMPLATE_PATH, "r", encoding="utf-8") as f:
            html_content = f.read()
        print(f"[INFO] 成功加载前端页面，大小：{len(html_content)} 字符")
        return HTMLResponse(content=html_content)
    except FileNotFoundError:
        print(f"[ERROR] 前端页面不存在：{TEMPLATE_PATH}")
        raise HTTPException(status_code=404, detail="前端页面文件不存在")


@app.get("/api/rule-categories")
async def get_rule_categories():
    """动态返回 rules 目录下可用的业务规则分类。"""
    return {"categories": list_rule_categories()}


@app.post("/api/rules/infer-category")
async def infer_rule_category_api(file: UploadFile = File(...)):
    """上传合同后自动识别最可能适用的规则分类。"""
    from app.parsers.document_parser import extract_contract_text

    content = await read_upload_file_limited(file, MAX_AUDIT_FILE_SIZE)
    text = extract_contract_text(content, file.filename)
    if not text or len(text.strip()) < 10:
        raise HTTPException(status_code=400, detail="文件内容过少或无法解析，无法识别业务类型")
    return infer_rule_category(text, file.filename)

@app.post("/upload", response_class=HTMLResponse)
async def upload_file(file: UploadFile = File(...)):
    start_time = time.time()
    print(f"\n[INFO] 收到文件上传请求：{file.filename} (类型：{file.content_type})")
    
    content = await read_upload_file_limited(file, MAX_AUDIT_FILE_SIZE)
    print(f"[INFO] 读取文件内容，大小：{len(content)} 字节")
    
    try:
        print(f"[INFO] 开始审核合同...")
        result_text = audit_contract(content, file.filename)
        elapsed = time.time() - start_time
        print(f"[INFO] 审核完成，耗时：{elapsed:.2f} 秒")
        print(f"[INFO] 审核结果长度：{len(result_text)} 字符")
        # 将换行符转为<br>以便在 HTML 中显示
        result_html = result_text.replace("\n", "<br>")
        return result_html
    except HTTPException as e:
        print(f"[ERROR] HTTP 异常：{e.status_code} - {e.detail}")
        raise e
    except Exception as e:
        print(f"[ERROR] 未知错误：{str(e)}")
        raise HTTPException(status_code=500, detail=f"处理文件时发生未知错误：{str(e)}")

async def generate_stream(file_content: bytes, filename: str):
    try:
        for chunk in audit_contract_stream_with_rules(file_content, filename):
            yield chunk
            await asyncio.sleep(0)
    except HTTPException as e:
        yield f"<span style='color: red;'>错误：{e.detail}</span>"
    except Exception as e:
        yield f"<span style='color: red;'>未知错误：{str(e)}</span>"

@app.post("/upload/stream")
async def upload_file_stream(file: UploadFile = File(...)):
    print(f"\n[INFO] 收到流式文件上传请求：{file.filename} (类型：{file.content_type})")
    content = await read_upload_file_limited(file, MAX_AUDIT_FILE_SIZE)
    print(f"[INFO] 读取文件内容，大小：{len(content)} 字节")
    return StreamingResponse(generate_stream(content, file.filename), media_type="text/html")

async def generate_chunked_stream(file_content: bytes, filename: str):
    """在后台线程中运行同步生成器，避免阻塞事件循环"""
    import queue
    import threading

    result_queue = queue.Queue()

    def run_sync_generator():
        """在后台线��中运行同步生成器"""
        try:
            for chunk in audit_contract_chunked_stream(file_content, filename):
                result_queue.put(("data", chunk))
            result_queue.put(("done", None))
        except HTTPException as e:
            result_queue.put(("error", f"<span style='color: red;'>错误：{e.detail}</span>"))
        except Exception as e:
            result_queue.put(("error", f"<span style='color: red;'>未知错误：{str(e)}</span>"))

    # 启动后台线程
    thread = threading.Thread(target=run_sync_generator, daemon=True)
    thread.start()

    # 异步读取队列中的数据
    while True:
        try:
            # 使用短暂的超时，定期让出控制权
            msg_type, data = result_queue.get(timeout=0.1)
            if msg_type == "data":
                yield data
            elif msg_type == "done":
                break
            elif msg_type == "error":
                yield data
                break
        except queue.Empty:
            # 队列为空，让出控制权，让其他协程运行
            await asyncio.sleep(0.05)
            continue

    # 等待线程结束
    thread.join(timeout=2)

@app.post("/upload/chunked")
async def upload_file_chunked(file: UploadFile = File(...)):
    print(f"\n[INFO] 收到分拆审核请求：{file.filename} (类型：{file.content_type})")
    content = await read_upload_file_limited(file, MAX_AUDIT_FILE_SIZE)
    print(f"[INFO] 读取文件内容，大小：{len(content)} 字节")
    return StreamingResponse(generate_chunked_stream(content, file.filename), media_type="text/html")


# ==================== 新增API接口 ====================

@app.get("/api/templates")
async def get_templates():
    """获取模板列表（两级分类）"""
    print("[API] 获取模板列表")
    return template_manager.get_template_tree()


@app.get("/api/templates/{path:path}")
async def download_template(path: str):
    """下载模板文件"""
    print(f"[API] 下载模板: {path}")
    try:
        file_path = template_manager.get_template_path(path)
        return FileResponse(
            file_path,
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            filename=os.path.basename(path)
        )
    except HTTPException as e:
        raise e


@app.post("/api/templates/upload")
async def upload_template(
    category: str = Form(...),
    file: UploadFile = File(...)
):
    """上传新模板到指定分类"""
    print(f"[API] 上传模板到分类: {category}, 文件: {file.filename}")
    return template_manager.upload_template(category, file)


@app.post("/api/categories")
async def create_category(name: str = Form(...)):
    """创建新分类"""
    print(f"[API] 创建新分类: {name}")
    return template_manager.create_category(name)


@app.post("/api/validate-template")
async def validate_template(
    file: UploadFile = File(...),
    template_path: Optional[str] = Form(None)
):
    """校验上传文档是否与模板匹配"""
    print(f"[API] 校验模板: {template_path}, 文件: {file.filename}")

    if not template_path:
        return {"valid": True, "message": "未选择模板，跳过校验"}

    content = await read_upload_file_limited(file, MAX_AUDIT_FILE_SIZE)

    # 读取模板文件
    try:
        template_file_path = template_manager.get_template_path(template_path)
        with open(template_file_path, "rb") as f:
            template_content = f.read()
    except:
        return {"valid": True, "message": "无法读取模板，跳过校验"}

    # 执行校验
    validator = TemplateValidator()
    result = validator.validate(template_content, content, file.filename)

    return result


@app.post("/api/audit")
async def audit_contract_new(
    file: UploadFile = File(...),
    template_path: Optional[str] = Form(None),
    contract_category: Optional[str] = Form(None)
):
    """
    新的审核接口 - 支持空白检测、分段审核、位置标记

    参数:
    - file: 上传的合同文件
    - template_path: 模板路径（可选，用于模板校验和推断规则分类）
    - contract_category: 合同分类（可选，直接指定 rules 目录中的规则分类）
                       当指定此项时，可独立于模板使用规则审核
    """
    print(f"\n[API] 收到审核请求：{file.filename}, 模板: {template_path}, 分类: {contract_category}")

    # 确定使用的规则分类
    final_category = contract_category if contract_category else None
    if final_category:
        print(f"[API] 使用指定的合同分类: {final_category}")

    content = await read_upload_file_limited(file, MAX_AUDIT_FILE_SIZE)
    ext = file.filename.split(".")[-1].lower()

    # 判断文件类型
    can_edit = (ext == "docx")

    result = {
        "file_type": ext,
        "can_edit": can_edit,
        "filename": file.filename,
        "sections": [],
        "blanks": [],
        "template_validation": None,
        "company_validation": None
    }

    # 1. 模板校验（如果选择了模板）
    if template_path and can_edit:
        try:
            template_file_path = template_manager.get_template_path(template_path)
            with open(template_file_path, "rb") as f:
                template_content = f.read()

            validator = TemplateValidator()
            validation = validator.validate(template_content, content, file.filename)
            result["template_validation"] = validation

            if not validation.get("valid"):
                result["error"] = "模板校验失败，请使用正确的模板"
                return result
        except Exception as e:
            print(f"[API] 模板校验出错: {e}")

    # 2. 公司名称验证（天眼查）
    if ENABLE_COMPANY_VALIDATION and can_edit:
        try:
            validator = CompanyValidator(api_token=TIANYANCHA_API_TOKEN)
            validation_result = validator.validate_contract(content, file.filename, skip_liandong=SKIP_LIANDONG_VALIDATION)

            result["company_validation"] = {
                "summary": validation_result.get("summary", {}),
                "results": validation_result.get("results", []),
                "issues": validation_result.get("issues", [])
            }

            print(f"[API] 公司名称验证完成: {result['company_validation']['summary']}")
        except Exception as e:
            print(f"[API] 公司名称验证出错: {e}")

    # 3. 空白检测（规则 + AI 筛选）
    if can_edit:
        try:
            contract_type = "保安服务合同" if "保安" in file.filename else "物业服务合同" if "物业" in file.filename else ""
            blank_detection_result = blank_detector_v2.detect(content, file.filename, contract_type)
            detected_blanks = blank_detection_result.get("blanks", [])

            # 转换为前端期望的格式
            formatted_blanks = []
            for blank in detected_blanks:
                formatted_blank = {
                    'description': f"{blank.get('field', '未知字段')}",
                    'location': {
                        'type': 'rule_detected',
                        'text': blank.get('current', ''),
                        'position': blank.get('position', ''),
                        'confidence': blank.get('confidence', '中'),
                        'source': blank.get('source', 'rule')
                    }
                }
                formatted_blanks.append(formatted_blank)

            result["blanks"] = formatted_blanks
            result["blank_summary"] = {
                "total": len(formatted_blanks),
                "high": blank_detection_result.get("summary", {}).get("high", 0),
                "medium": blank_detection_result.get("summary", {}).get("medium", 0),
                "low": blank_detection_result.get("summary", {}).get("low", 0)
            }
        except Exception as e:
            print(f"[API] 空白检测出错: {e}")
            # 失败时使用旧的方式
            try:
                detector = BlankDetector()
                blanks = detector.detect_all(content, file.filename)
                result["blanks"] = blanks
                result["blank_summary"] = detector.get_blank_summary(blanks)
            except Exception as e2:
                print(f"[API] 备用空白检测也出错: {e2}")

    # 4. LLM审核
    try:
        # 使用现有的流式审核接口
        print("[API] 开始LLM审核...")

        # 生成session id用于后续下载
        session_id = str(uuid.uuid4())
        result["session_id"] = session_id

        # 保存原始文件到临时目录
        document_editor.save_temp_file(content, session_id, file.filename)

        # TODO: 这里应该调用改造后的audit_engine，返回分段+位置的结果
        # 暂时使用原有接口
        audit_result = audit_contract(content, file.filename)

        # 将审核结果解析为sections格式（临时方案）
        result["audit_result"] = audit_result

    except HTTPException as e:
        result["error"] = e.detail
    except Exception as e:
        result["error"] = f"审核出错: {str(e)}"
        print(f"[API] 审核出错: {e}")

    return result


@app.post("/api/document/preview")
async def preview_document(file: UploadFile = File(...)):
    """获取文档预览HTML"""
    print(f"[API] 生成文档预览: {file.filename}")

    content = await read_upload_file_limited(file, MAX_PREVIEW_FILE_SIZE)

    preview = DocxPreview()
    html = preview.to_html(content, file.filename)

    return {"html": html, "filename": file.filename}


@app.post("/api/generate/supplement")
async def generate_supplement(
    requirement: str = Form(""),
    main_contract: Optional[UploadFile] = File(None),
    draft: Optional[UploadFile] = File(None),
):
    """根据自然语言、草稿和可选主合同生成补充协议。"""
    requirement = requirement if isinstance(requirement, str) else ""
    main_contract = main_contract if hasattr(main_contract, "read") else None
    draft = draft if hasattr(draft, "read") else None

    print(
        "[API] 生成补充协议: "
        f"需求长度={len(requirement or '')}, "
        f"主合同={main_contract.filename if main_contract else '无'}, "
        f"草稿={draft.filename if draft else '无'}"
    )

    if not (requirement or "").strip() and not draft:
        raise HTTPException(status_code=400, detail="请填写生成诉求或上传补充协议草稿")

    main_content = None
    main_filename = ""
    if main_contract:
        main_content = await read_upload_file_limited(main_contract, MAX_MAIN_CONTRACT_SIZE, "主合同")
        main_filename = main_contract.filename

    draft_content = None
    draft_filename = ""
    if draft:
        draft_content = await read_upload_file_limited(draft, MAX_AUDIT_FILE_SIZE, "补充协议草稿")
        draft_filename = draft.filename

    try:
        result = supplement_generator.generate(
            requirement_text=requirement or "",
            main_contract_content=main_content,
            main_contract_filename=main_filename,
            draft_content=draft_content,
            draft_filename=draft_filename,
        )
    except Exception as e:
        print(f"[API] 生成补充协议失败: {e}")
        raise HTTPException(status_code=500, detail=f"生成补充协议失败: {str(e)}")

    session_id = str(uuid.uuid4())
    filename = result["filename"]
    content = result["content"]
    document_editor.save_temp_file(content, session_id, filename)

    preview = DocxPreview()
    html = preview.to_html(content, filename)

    return {
        "success": True,
        "session_id": session_id,
        "filename": filename,
        "html": html,
        "download_url": f"/api/document/download?session_id={session_id}",
        "file_base64": base64.b64encode(content).decode("ascii"),
        "filled_fields": result.get("filled_fields", []),
        "missing_fields": result.get("missing_fields", []),
        "generated_clauses": result.get("generated_clauses", []),
        "main_contract_fields": result.get("main_contract_fields", {}),
        "main_contract_field_details": result.get("main_contract_field_details", {}),
        "main_contract_needs_review": result.get("main_contract_needs_review", False),
        "main_contract_quality": result.get("main_contract_quality", {}),
        "source_summary": result.get("source_summary", {}),
        "can_audit": True,
    }


@app.post("/api/audit/final-review")
async def generate_final_review(payload: FinalReviewRequest):
    """基于原始审核报告和未忽略事项生成可沟通的终审意见。"""
    included_total = (
        len(payload.included_risks)
        + len(payload.included_blanks)
        + len(payload.included_company_issues)
        + len(payload.included_header_issues)
    )
    print(
        "[API] 生成终审意见: "
        f"原报告长度={len(payload.original_audit_result or '')}, "
        f"纳入事项={included_total}"
    )

    try:
        from app.core.audit_engine import build_final_review_prompt, call_deepseek_api

        prompt = build_final_review_prompt(
            original_audit_result=payload.original_audit_result,
            included_risks=payload.included_risks,
            included_blanks=payload.included_blanks,
            included_company_issues=payload.included_company_issues,
            included_header_issues=payload.included_header_issues,
            standpoint=payload.standpoint,
        )
        final_review = call_deepseek_api(prompt, payload.standpoint)
    except HTTPException:
        raise
    except Exception as e:
        print(f"[API] 生成终审意见失败: {e}")
        raise HTTPException(status_code=500, detail=f"生成终审意见失败: {str(e)}")

    return {
        "success": True,
        "final_review": final_review,
        "included_count": included_total,
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }


@app.post("/api/document/modify")
async def modify_document(
    file: UploadFile = File(...),
    modifications: str = Form(...),  # JSON字符串
    session_id: Optional[str] = None
):
    """
    修改文档内容
    modifications: JSON字符串，格式 [{"location": {...}, "new_text": "..."}]
    """
    print(f"[API] 修改文档: {file.filename}")

    import json

    try:
        modifications_list = json.loads(modifications)
    except:
        raise HTTPException(status_code=400, detail="modifications 格式错误")

    content = await read_upload_file_limited(file, MAX_AUDIT_FILE_SIZE)

    try:
        # 应用修改
        modified_content = document_editor.apply_modifications(content, file.filename, modifications_list)

        # 保存修改后的文件
        new_session_id = session_id or str(uuid.uuid4())
        temp_path = document_editor.save_temp_file(modified_content, new_session_id, file.filename)

        # 返回新的预览
        preview = DocxPreview()
        html = preview.to_html(modified_content, file.filename)

        return {
            "success": True,
            "session_id": new_session_id,
            "html": html,
            "modifications_count": len(modifications_list)
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"修改失败: {str(e)}")


@app.get("/api/document/download")
async def download_document(session_id: str):
    """下载修改后的文档"""
    print(f"[API] 下载文档 session: {session_id}")

    temp_path = document_editor.get_temp_file(session_id)
    if not temp_path or not os.path.exists(temp_path):
        raise HTTPException(status_code=404, detail="文档不存在或已过期")

    # 获取原始文件名
    original_filename = document_editor.get_original_filename(session_id)

    # 如果没有保存原始文件名，从临时路径中提取
    if not original_filename:
        basename = os.path.basename(temp_path)
        # 格式: doc_audit_{session_id}_{original_filename}
        # 去掉 doc_audit_ 前缀和 session_id
        parts = basename.split('_', 2)  # 分成最多3部分
        if len(parts) >= 3:
            original_filename = parts[2]
        else:
            original_filename = basename

    filename = document_editor.get_download_filename(original_filename, modified=True)

    # 处理中文文件名编码
    from fastapi.responses import Response
    import urllib.parse

    # 读取文件内容
    with open(temp_path, 'rb') as f:
        content = f.read()

    # URL编码文件名以支持中文
    encoded_filename = urllib.parse.quote(filename)

    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{encoded_filename}"
        }
    )


@app.post("/api/blank/v4/detect")
async def detect_blanks_v4(
    file: UploadFile = File(...),
    contract_type: Optional[str] = Form(None)
):
    """
    V4 空白项检测接口 - 规则 + AI 混合检测
    返回按置信度分类的空白项
    """
    import json
    from app.parsers.document_parser import extract_contract_text

    print(f"\n[API] V4空白项检测：{file.filename}, 类型: {contract_type}")

    content = await read_upload_file_limited(file, MAX_AUDIT_FILE_SIZE)
    filename = file.filename

    # 推断合同类型
    if not contract_type:
        if "保安" in filename:
            contract_type = "保安服务合同"
        elif "物业" in filename:
            contract_type = "物业服务合同"
        elif "租赁" in filename:
            contract_type = "租赁合同"
        elif "采购" in filename:
            contract_type = "采购合同"
        else:
            contract_type = ""

    try:
        result = blank_detector_v4.detect(content, filename, contract_type)

        # 格式化输出
        formatted_result = {
            "total": result["total"],
            "summary": {
                "high": len(result["high_confidence"]),
                "medium": len(result["medium_confidence"]),
                "low": len(result["low_confidence"])
            },
            "blanks": []
        }

        # 合并所有空白项，并添加置信度标签
        for blank in result.get("all", []):
            formatted_result["blanks"].append({
                "field": blank.get("field", "未知字段"),
                "position": blank.get("position", ""),
                "current": blank.get("current", ""),
                "context": blank.get("context", ""),
                "confidence": blank.get("confidence_label", "中"),
                "need_review": blank.get("need_review", False),
                "rule": blank.get("rule", ""),
                "chunk_title": blank.get("chunk_title", "")
            })

        return formatted_result

    except Exception as e:
        print(f"[API] V4空白项检测出错: {e}")
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"空白项检测失败: {str(e)}")


@app.post("/api/audit/stream")
async def audit_contract_stream(
    file: UploadFile = File(...),
    main_contract: Optional[UploadFile] = File(None),
    template_path: Optional[str] = Form(None),
    contract_category: Optional[str] = Form(None),
    skip_party_check: Optional[str] = Form(None),
):
    """
    流式审核接口 - 返回JSON���式的进度更新

    参数:
    - file: 上传的合同文件（补充协议）
    - main_contract: 主合同文件（可选，用于抬头对比）
    - template_path: 模板路径（可选，用于模板校验和推断规则分类）
    - contract_category: 合同分类（可选，直接指定 rules 目录中的规则分类）
                       当指定此项时，可独立于模板使用规则审核
    """
    # 默认使用联东方立场
    selected_standpoint = "liandong"
    print(f"\n[API] 收到���式审核请求：{file.filename}, 主合同: {main_contract.filename if main_contract else '无'}, 模板: {template_path}, 分类: {contract_category}, 立场: {selected_standpoint}")

    import json
    from app.parsers.document_parser import extract_contract_text
    from app.core.rules import run_rule_audit

    # 确定使用的规则分类
    # 优先级：contract_category参数 > 从template_path提取 > None(使用默认规则)
    final_category = None

    if contract_category:
        # 直接使用指定的分类
        final_category = contract_category
        print(f"[API] 使用指定的合同分类: {final_category}")
    elif template_path:
        # 从模板路径中提取分类
        # template_path 格式: "分类名/文件名.docx"
        parts = template_path.split('/')
        if len(parts) > 0:
            extracted_category = parts[0]
            # 映射到规则文件名
            category_map = {
                '厂房定制/销售合同补充协议': '厂房定制/销售合同补充协议',
                '厂房定制销售合同补充协议': '厂房定制/销售合同补充协议',
                '厂房租赁合同补充协议': '厂房租赁合同补充协议',
                '物业类': '物业类',
                '保安类': '保安类'
            }
            final_category = category_map.get(extracted_category, extracted_category)
            print(f"[API] 从模板路径提取合同分类: {final_category}")

    if final_category:
        print(f"[API] 将使用规则分类: {final_category}")

    # 先读取文件内容
    content = await read_upload_file_limited(file, MAX_AUDIT_FILE_SIZE)
    filename = file.filename
    ext = filename.split(".")[-1].lower()
    can_edit = (ext == "docx")

    # 如果有主合同，也提前读取主合同内容
    main_contract_content = None
    main_contract_filename = None
    if main_contract:
        try:
            main_contract_content = await read_upload_file_limited(main_contract, MAX_MAIN_CONTRACT_SIZE, "主合同")
            main_contract_filename = main_contract.filename
            print(f"[API] 主合同已读取，大小：{len(main_contract_content)} 字节")
        except Exception as e:
            print(f"[API] 读取主合同失败: {e}")
            main_contract_content = None
            main_contract_filename = None

    async def generate_audit_stream():
        try:

            # 发送开始状态
            yield f"data: {json.dumps({'type': 'start', 'message': '开始审核合同...', 'progress': 5})}\n\n"
            await asyncio.sleep(0.1)

            # 1. 模板校验
            template_content = None  # 存储模板内容供后续使用
            if template_path and can_edit:
                yield f"data: {json.dumps({'type': 'progress', 'step': 'template_validation', 'message': '正在校验模板匹配度...', 'progress': 10})}\n\n"
                await asyncio.sleep(0.1)
                try:
                    template_file_path = template_manager.get_template_path(template_path)
                    with open(template_file_path, "rb") as f:
                        template_content = f.read()

                    validator = TemplateValidator()
                    validation = validator.validate(template_content, content, filename)
                    similarity = validation.get('similarity', 0)

                    # 三级判断
                    if similarity >= 0.8:
                        # 相似度 >= 80%，直接通过
                        yield f"data: {json.dumps({'type': 'template_validation', 'valid': True, 'skipped': False, 'progress': 15, 'message': validation.get('message', '模板校验通过'), 'similarity': similarity})}\n\n"
                    elif similarity < 0.6:
                        # 相似度 < 60%，直接拒绝
                        yield f"data: {json.dumps({'type': 'template_validation', 'valid': False, 'message': validation.get('message', '模板不匹配')})}\n\n"
                        yield f"data: {json.dumps({'type': 'error', 'message': '模板校验失败，相似度过低，请确认使用了正确的模板'})}\n\n"
                        return
                    else:
                        # 相似度 60%-79%，AI 二次确认
                        yield f"data: {json.dumps({'type': 'progress', 'step': 'template_ai_confirm', 'message': f'相似度为 {similarity:.1%}，正在使用 AI 二次确认...', 'progress': 12})}\n\n"
                        await asyncio.sleep(0.1)

                        from app.core.audit_engine import ai_confirm_template_consistency
                        ai_result = ai_confirm_template_consistency(
                            validation.get('template_titles', []),
                            validation.get('uploaded_titles', []),
                            similarity
                        )

                        if ai_result.get('consistent'):
                            # AI 认为一致，放行
                            msg = f'AI 二次确认通过：{ai_result.get("reason", "")}'
                            yield f"data: {json.dumps({'type': 'template_validation', 'valid': True, 'skipped': False, 'progress': 15, 'message': msg, 'similarity': similarity, 'ai_confirmed': True})}\n\n"
                        else:
                            # AI 认为不一致，拒绝
                            msg = f'AI 二次确认不通过：{ai_result.get("reason", "模板结构不一致")}'
                            yield f"data: {json.dumps({'type': 'template_validation', 'valid': False, 'message': msg})}\n\n"
                            yield f"data: {json.dumps({'type': 'error', 'message': '模板校验失败，请使用正确的模板'})}\n\n"
                            return
                except Exception as e:
                    yield f"data: {json.dumps({'type': 'progress', 'step': 'template_validation', 'message': f'模板校验出错: {str(e)}'})}\n\n"
            else:
                # 没有选择模板或无法编辑，跳过模板校验
                yield f"data: {json.dumps({'type': 'template_validation', 'valid': True, 'skipped': True, 'progress': 15, 'message': '未选择模板，跳过校验'})}\n\n"
                await asyncio.sleep(0.1)

            # 1.5 模板差异审核（如果选择了模板且校验通过）
            use_template_audit = template_content and can_edit and template_path
            diff_result = None  # 存储差异结果供后续使用
            if use_template_audit:
                yield f"data: {json.dumps({'type': 'progress', 'step': 'template_diff', 'message': '正在对比模板与填写内容...', 'progress': 25})}\n\n"
                await asyncio.sleep(0.1)
                try:
                    from app.parsers.template_differ import TemplateDiffer

                    differ = TemplateDiffer(template_content)
                    diff_result = differ.compare_and_extract_differences(content, filename)

                    # 检查是否有错误
                    if "error" in diff_result:
                        yield f"data: {json.dumps({'type': 'error', 'message': diff_result['error']})}\n\n"
                        return

                    paragraph_diffs = diff_result.get("paragraph_diffs", [])
                    table_diffs = diff_result.get("table_diffs", [])
                    summary = diff_result.get("summary", {})

                    total_diffs = len(paragraph_diffs) + len(table_diffs)

                    # 检查是否有警告
                    if "warning" in summary:
                        yield f"data: {json.dumps({'type': 'warning', 'message': summary['warning']})}\n\n"

                    yield f"data: {json.dumps({'type': 'template_diff', 'progress': 30, 'diff_count': total_diffs, 'differences': diff_result, 'summary': summary})}\n\n"
                    await asyncio.sleep(0.1)

                except Exception as e:
                    # 对比失败 - 按用户要求报错终止
                    print(f"[API] 模板对比失败: {e}")
                    import traceback
                    traceback.print_exc()
                    yield f"data: {json.dumps({'type': 'error', 'message': f'模板对比失败: {str(e)}，请确认使用了正确的模板'})}\n\n"
                    return

            # 2. 空白检测（已移除 - 现在由 audit_contract_chunked_stream 中的AI判空处理）
            # 注：旧的空白检测使用正则表达式，新的AI判空更准确且已集成到分拆审核中

            # 3. 提取文本
            yield f"data: {json.dumps({'type': 'progress', 'step': 'extract_text', 'message': '正在提取合同文本...', 'progress': 35})}\n\n"
            await asyncio.sleep(0.1)  # 给前端时间显示进度
            contract_text = extract_contract_text(content, filename)

            if not contract_text or len(contract_text.strip()) < 20:
                yield f"data: {json.dumps({'type': 'error', 'message': '文件内容过少或无法解析'})}\n\n"
                return

            # 发送文本提取完成消息
            yield f"data: {json.dumps({'type': 'extract_text_complete', 'message': f'文本提取完成，共 {len(contract_text)} 字符', 'progress': 40})}\n\n"
            await asyncio.sleep(0.1)

            effective_category = final_category

            if not effective_category and not template_path:
                inferred = infer_rule_category(contract_text, filename)
                effective_category = inferred.get("category")
                if effective_category:
                    print(f"[API] 自动识别合同分类: {effective_category}, 置信度: {inferred.get('confidence')}")
                    yield sse_event({
                        'type': 'rule_category_inferred',
                        'category': effective_category,
                        'confidence': inferred.get('confidence', 0),
                        'reasons': inferred.get('reasons', []),
                        'candidates': inferred.get('candidates', []),
                    })
                else:
                    print("[API] 未能可靠识别合同分类，将仅使用通用规则")
                    yield sse_event({
                        'type': 'rule_category_inferred',
                        'category': None,
                        'confidence': 0,
                        'reasons': [],
                        'candidates': inferred.get('candidates', []),
                    })
                await asyncio.sleep(0.1)

            # 4. 检测联东相关方（如果用户未确认跳过）
            if not skip_party_check:
                from app.core.audit_engine import LIANDONG_KEYWORDS
                header_text = contract_text[:3000]
                has_liandong = any(kw in header_text for kw in LIANDONG_KEYWORDS)

                if not has_liandong:
                    # 没有检测到联东相关方，提取合同主体供用户选择
                    validator = CompanyValidator(TIANYANCHA_API_TOKEN)
                    parties = validator.extract_party_info_from_text(contract_text)

                    # 提取主体名称列表（去重）
                    party_names = []
                    seen = set()
                    for party in parties:
                        name = party.get('name', '').strip()
                        if name and name not in seen and len(name) > 2:
                            seen.add(name)
                            party_names.append(name)

                    if party_names:
                        yield f"data: {json.dumps({'type': 'party_selection_required', 'message': '未在合同中识别到联东相关方，请选择本次审查所代表的合同主体', 'parties': party_names}, ensure_ascii=False)}\n\n"
                        return
                    else:
                        # 无法提取主体，继续审核（使用默认立场）
                        print(f'API: 无法提取合同主体，使用默认联东方立场')

            # 5. 抬头对比（如果有上传主合同）
            if main_contract_content:
                yield f"data: {json.dumps({'type': 'progress', 'step': 'header_comparison', 'message': '正在对比抬头信息...', 'progress': 45})}\n\n"
                await asyncio.sleep(0.1)
                try:
                    comparison_result = compare_headers(
                        supplement_content=content,
                        supplement_filename=filename,
                        main_content=main_contract_content,
                        main_filename=main_contract_filename
                    )

                    # 发送抬头对比结果
                    yield f"data: {json.dumps({'type': 'header_comparison', 'progress': 55, 'items': comparison_result.get('items', []), 'summary': comparison_result.get('summary', {})})}\n\n"
                    await asyncio.sleep(0.1)

                    # 如果有不匹配的字段，发送警告
                    mismatched_count = comparison_result.get('summary', {}).get('mismatched', 0)
                    if mismatched_count > 0:
                        yield f"data: {json.dumps({'type': 'warning', 'message': f'发现 {mismatched_count} 个抬头字段与主合同不一致'})}\n\n"

                except Exception as e:
                    print(f"[API] 抬头对比出错: {e}")
                    import traceback
                    traceback.print_exc()
                    yield f"data: {json.dumps({'type': 'header_comparison', 'skipped': True, 'progress': 55, 'message': f'抬头对比出错: {str(e)}'})}\n\n"
            else:
                # 没有上传主合同，跳过抬头对比
                yield f"data: {json.dumps({'type': 'header_comparison', 'skipped': True, 'progress': 55, 'message': '未上传主合同，跳过抬头对比'})}\n\n"
                await asyncio.sleep(0.1)

            # 5. 规则审核
            yield f"data: {json.dumps({'type': 'progress', 'step': 'rule_audit', 'message': '正在执行规则审核...', 'progress': 60})}\n\n"
            await asyncio.sleep(0.1)
            try:
                rule_results = filter_header_duplicate_risks(
                    run_rule_audit(contract_text, category=effective_category, file_content=content, filename=filename)
                )
                yield f"data: {json.dumps({'type': 'rule_audit', 'progress': 65, 'results': rule_results, 'count': len(rule_results), 'category': effective_category or '默认'})}\n\n"
                await asyncio.sleep(0.1)
            except Exception as e:
                yield f"data: {json.dumps({'type': 'progress', 'step': 'rule_audit', 'message': f'规则审核出错: {str(e)}'})}\n\n"

            # 4.5. 公司名称验证（天眼查）
            company_validation_results = None
            if ENABLE_COMPANY_VALIDATION and can_edit:
                yield f"data: {json.dumps({'type': 'progress', 'step': 'company_validation', 'message': '正在验证合同主体工商信息...', 'progress': 68})}\n\n"
                await asyncio.sleep(0.1)
                try:
                    validator = CompanyValidator(api_token=TIANYANCHA_API_TOKEN)
                    validation_result = validator.validate_contract(content, filename, skip_liandong=SKIP_LIANDONG_VALIDATION)

                    # 格式化输出
                    company_validation_results = {
                        "summary": validation_result.get("summary", {}),
                        "results": validation_result.get("results", []),
                        "issues": validation_result.get("issues", [])
                    }

                    yield f"data: {json.dumps({'type': 'company_validation', 'progress': 70, 'results': company_validation_results})}\n\n"
                    await asyncio.sleep(0.1)

                    # 如果有严重问题，添加警告
                    if company_validation_results["issues"]:
                        high_issues = [i for i in company_validation_results["issues"] if i.get("level") == "high"]
                        if high_issues:
                            issue_names = [
                                str(i.get("contract_name") or i.get("official_name") or "未知主体")
                                for i in high_issues
                            ]
                            names_str = "、".join(issue_names)
                            yield f"data: {json.dumps({'type': 'warning', 'message': f'发现主体核验高风险: {names_str}'})}\n\n"

                except Exception as e:
                    print(f"[API] 公司名称验证出错: {e}")
                    import traceback
                    traceback.print_exc()
                    yield f"data: {json.dumps({'type': 'progress', 'step': 'company_validation', 'message': f'公司验证出错: {str(e)}'})}\n\n"
            else:
                # 跳过公司验证
                skip_reason = "配置已禁用" if not ENABLE_COMPANY_VALIDATION else "文件格式不支持"
                yield f"data: {json.dumps({'type': 'company_validation', 'skipped': True, 'progress': 70, 'message': f'跳过公司验证: {skip_reason}'})}\n\n"
                await asyncio.sleep(0.1)

            # 5.5. 模板差异审核（如果有模板且差异已提取）
            if use_template_audit and diff_result:
                yield f"data: {json.dumps({'type': 'progress', 'step': 'template_audit', 'message': '正在审核填写项...', 'progress': 75})}\n\n"
                await asyncio.sleep(0.1)

                try:
                    from app.core.audit_engine import build_template_based_audit_prompt, call_deepseek_api

                    # 构建模板差异审核提示词
                    prompt = build_template_based_audit_prompt(diff_result, selected_standpoint)

                    # 调用AI审核
                    audit_result = call_deepseek_api(prompt, selected_standpoint)

                    print(f"[模板差异审核] 审核完成，结果长度：{len(audit_result)} 字符")

                    # 解析风险
                    ai_risks = filter_header_duplicate_risks(parse_ai_risks(audit_result))
                    for risk in ai_risks:
                        attach_docx_location(risk, content, filename, "clause", "description")

                    # 空白项检测（模板模式也需要检测空白项）
                    yield f"data: {json.dumps({'type': 'progress', 'step': 'blank_detection', 'message': '正在检测空白项...', 'progress': 85})}\n\n"
                    await asyncio.sleep(0.1)

                    # 推断合同类型
                    contract_type = ""
                    if "保安" in filename:
                        contract_type = "保安服务合同"
                    elif "物业" in filename:
                        contract_type = "物业服务合同"
                    elif "租赁" in filename:
                        contract_type = "租赁合同"

                    # 使用V2检测器：规则检测 + AI筛选
                    blank_detection_result = blank_detector_v2.detect(content, filename, contract_type)
                    detected_blanks = blank_detection_result.get("blanks", [])

                    # 转换为前端期望的格式
                    formatted_blanks = []
                    for blank in detected_blanks:
                        field = blank.get('field', '未知字段')
                        reason = blank.get('reason', '')
                        position = blank.get('position', '')

                        desc_parts = [field]
                        if reason:
                            desc_parts.append(f": {reason}")
                        if position:
                            desc_parts.append(f"（{position}）")
                        description = "".join(desc_parts)

                        formatted_blank = {
                            'description': description,
                            'location': {
                                'type': blank.get('location', {}).get('type', 'ai_detected'),
                                'text': blank.get('current', ''),
                                'position': blank.get('position', ''),
                                'confidence': blank.get('confidence', '中'),
                                'source': blank.get('source', 'ai'),
                                'field': field,
                                'paragraph_index': blank.get('location', {}).get('paragraph_index'),
                                'table_index': blank.get('location', {}).get('table_index'),
                                'row': blank.get('location', {}).get('row'),
                                'col': blank.get('location', {}).get('col')
                            }
                        }
                        formatted_blanks.append(formatted_blank)

                    # 发送空白检测结果
                    yield f"data: {json.dumps({'type': 'blank_detection', 'progress': 90, 'blanks': formatted_blanks, 'count': len(formatted_blanks)})}\n\n"
                    await asyncio.sleep(0.1)

                    # 保存session
                    session_id = str(uuid.uuid4())
                    document_editor.save_temp_file(content, session_id, filename)

                    # 发送最终结果
                    yield sse_event({'type': 'complete', 'session_id': session_id, 'can_edit': can_edit, 'audit_result': audit_result, 'ai_risks': ai_risks, 'progress': 100, 'template_mode': True})
                    return

                except Exception as e:
                    print(f"[API] 模板差异审核失败: {e}")
                    import traceback
                    traceback.print_exc()
                    yield f"data: {json.dumps({'type': 'error', 'message': f'模板差异审核失败: {str(e)}'})}\n\n"
                    return

            # 5. 智能切分和空白项检测（规则 + AI）
            yield f"data: {json.dumps({'type': 'progress', 'step': 'split_and_detect', 'message': '正在检测空白项...', 'progress': 72})}\n\n"
            await asyncio.sleep(0.1)

            # 推断合同类型
            contract_type = ""
            if "保安" in filename:
                contract_type = "保安服务合同"
            elif "物业" in filename:
                contract_type = "物业服务合同"
            elif "租赁" in filename:
                contract_type = "租赁合同"

            # 使用V2检测器：规则检测 + AI筛选
            blank_detection_result = blank_detector_v2.detect(content, filename, contract_type)
            detected_blanks = blank_detection_result.get("blanks", [])

            # 转换为前端期望的格式
            formatted_blanks = []
            for blank in detected_blanks:
                field = blank.get('field', '未知字段')
                reason = blank.get('reason', '')
                position = blank.get('position', '')

                desc_parts = [field]
                if reason:
                    desc_parts.append(f": {reason}")
                if position:
                    desc_parts.append(f"（{position}）")
                description = "".join(desc_parts)

                formatted_blank = {
                    'description': description,
                    'location': {
                        'type': blank.get('location', {}).get('type', 'ai_detected'),
                        'text': blank.get('current', ''),
                        'position': blank.get('position', ''),
                        'confidence': blank.get('confidence', '中'),
                        'source': blank.get('source', 'ai'),
                        'field': field,
                        'paragraph_index': blank.get('location', {}).get('paragraph_index'),
                        'table_index': blank.get('location', {}).get('table_index'),
                        'row': blank.get('location', {}).get('row'),
                        'col': blank.get('location', {}).get('col')
                    }
                }
                formatted_blanks.append(formatted_blank)


            # 发送空白检测结果
            yield f"data: {json.dumps({'type': 'blank_detection', 'progress': 76, 'blanks': formatted_blanks, 'count': len(formatted_blanks)})}\n\n"
            await asyncio.sleep(0.1)

            # 智能切分用于后续审核
            from app.core.audit_engine import smart_split_contract_with_tables
            chunks = smart_split_contract_with_tables(content, filename)
            total_chunks = len(chunks)

            yield f"data: {json.dumps({'type': 'split_complete', 'progress': 80, 'total_chunks': total_chunks, 'message': f'已将合同切分为 {total_chunks} 个片段'})}\n\n"
            await asyncio.sleep(0.1)


            # 6. 并发审核片段
            chunk_results = [None] * total_chunks  # 预分配结果数组
            start_time = time.time()

            from app.core.audit_engine import build_audit_prompt, call_deepseek_api

            def audit_chunk_with_index(chunk_info):
                """审核单个片段，返回 (index, result)"""
                index, chunk = chunk_info
                chunk_title = chunk.get("title", f"片段{index+1}") if isinstance(chunk, dict) else f"片段{index+1}"
                chunk_content = chunk["content"] if isinstance(chunk, dict) else chunk
                print(f"[并发审核] 片段 {index+1} 开始 - 线程: {threading.current_thread().name}")
                chunk_start = time.time()
                prompt = build_audit_prompt(chunk_content, selected_standpoint)
                result = call_deepseek_api(prompt, selected_standpoint)
                chunk_elapsed = time.time() - chunk_start
                print(f"[并发审核] 片段 {index+1} 完成 - 耗时: {chunk_elapsed:.2f}秒")
                return index, result, chunk_title

            # 使用线程池并发审核（最多10个并发）
            max_workers = min(total_chunks, 10)
            print(f"[并发审核] 启动 {max_workers} 个工作线程，共 {total_chunks} 个任务")

            with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="audit") as executor:
                # 提交所有任务
                futures = {
                    executor.submit(audit_chunk_with_index, (i, chunk)): i
                    for i, chunk in enumerate(chunks)
                }
                print(f"[并发审核] 已提交 {len(futures)} 个任务")

                # 收集完成的结果
                for future in concurrent.futures.as_completed(futures):
                    index = futures[future]  # 先获取 index，避免异常时无法访问
                    try:
                        _, result, chunk_title = future.result()
                        chunk_results[index] = result  # 按原始顺序存储
                    except Exception as e:
                        # 单个片段失败不影响其他片段
                        print(f"[API] 片段审核出错: {e}")
                        import traceback
                        traceback.print_exc()
                        # 设置一个默认的错误结果
                        chunk_results[index] = f"片段{index+1}审核失败: {str(e)}"

            total_elapsed = time.time() - start_time
            print(f"[并发审核] 所有片段完成 - 总耗时: {total_elapsed:.2f}秒")

            # 发送全部完成消息
            yield f"data: {json.dumps({'type': 'chunks_all_complete', 'progress': 92, 'total_chunks': total_chunks, 'message': f'✅ 所有 {total_chunks} 个片段审核完成！'})}\n\n"

            # 7. 汇总结果
            if total_chunks > 1:
                yield f"data: {json.dumps({'type': 'progress', 'step': 'summary', 'message': '正在生成汇总报告...', 'progress': 95})}\n\n"
                from app.core.audit_engine import build_summary_prompt, call_deepseek_api_stream
                summary_prompt = build_summary_prompt(chunk_results, selected_standpoint)

                # 流式输出汇总
                summary_text = ""
                for chunk in call_deepseek_api_stream(summary_prompt, selected_standpoint):
                    summary_text += chunk
                    # 可以选择性地发送中间更新
                audit_result = summary_text
            else:
                audit_result = chunk_results[0] if chunk_results else ""

            # 8. 保存session
            ai_risks = filter_header_duplicate_risks(parse_ai_risks(audit_result))
            for risk in ai_risks:
                attach_docx_location(risk, content, filename, "clause", "description")

            session_id = str(uuid.uuid4())
            document_editor.save_temp_file(content, session_id, filename)

            # 发送最终结果
            yield sse_event({'type': 'complete', 'session_id': session_id, 'can_edit': can_edit, 'audit_result': audit_result, 'ai_risks': ai_risks, 'progress': 100})

        except HTTPException as e:
            yield f"data: {json.dumps({'type': 'error', 'message': e.detail})}\n\n"
        except Exception as e:
            yield f"data: {json.dumps({'type': 'error', 'message': f'审核出错: {str(e)}'})}\n\n"

    return StreamingResponse(generate_audit_stream(), media_type="text/event-stream")

if __name__ == "__main__":
    print("[INFO] 启动合同审核服务...")
    uvicorn.run(app, host="0.0.0.0", port=8080)
