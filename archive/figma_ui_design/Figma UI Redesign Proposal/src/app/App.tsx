import { useState, useRef, useEffect } from "react";
import { Button } from "./components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "./components/ui/card";
import { Badge } from "./components/ui/badge";
import { Progress } from "./components/ui/progress";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "./components/ui/tabs";
import { Alert, AlertDescription } from "./components/ui/alert";
import {
  AlertDialog,
  AlertDialogContent,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogAction,
  AlertDialogCancel,
} from "./components/ui/alert-dialog";
import {
  Drawer,
  DrawerClose,
  DrawerContent,
  DrawerHeader,
  DrawerTitle,
  DrawerTrigger,
} from "./components/ui/drawer";
import { Toaster } from "./components/ui/sonner";
import { toast } from "sonner";
import {
  FileText,
  Upload,
  CheckCircle2,
  AlertCircle,
  AlertTriangle,
  FileCheck,
  Download,
  RefreshCw,
  Building2,
  Shield,
  Sparkles,
  Loader2,
  X,
  ArrowRight,
  FileSearch,
  HelpCircle,
  ChevronRight,
  UploadCloud,
  FileQuestion,
  Mail
} from "lucide-react";

// ================= 类型定义 =================
export type AuditMode = "template" | "rule" | "generate";
export type RuleCategory = string | null;
export type AuditStandpoint = "liandong" | "counterparty" | "neutral";
type GenerationStage = "idle" | "generating" | "generated" | "auditing" | "complete";
type ReviewCategory = "blank" | "risk" | "company" | "header";

interface RuleCategoryOption {
  id: string;
  name: string;
  description?: string;
  rule_count?: number;
  total_rule_count?: number;
  filename?: string;
}

interface InferredRuleCategory {
  category: string | null;
  confidence: number;
  reasons: string[];
  candidates: Array<{ category: string; score: number; reasons?: string[] }>;
}

interface IgnoredReviewItem {
  id: string;
  category: ReviewCategory;
  title: string;
  reason: string;
  ignoredAt: string;
}

interface ReviewIssue {
  id: string;
  category: ReviewCategory;
  title: string;
  description: string;
  level?: string;
  suggestion?: string;
  location?: any;
}

interface Template {
  id: string;
  name: string;
  category: string;
}

interface BlankItem {
  description: string;
  location: {
    type: "paragraph" | "table" | "ai_detected" | "rule_detected";
    text?: string;
    position?: string;
    paragraph_index?: number;
    table_index?: number;
    row?: number;
    col?: number;
    confidence?: string;
    source?: string;
    field?: string;
    current?: string;
  };
}

interface ProgressStep {
  id: string;
  title: string;
  icon: string;
  status: "pending" | "active" | "completed" | "error";
  detail: string;
}

export default function App() {
  // ================= 核心工作流状态 (Derive UI states directly) =================
  const [uploadedFile, setUploadedFile] = useState<File | null>(null);
  const [mainContractFile, setMainContractFile] = useState<File | null>(null);
  const [isAuditing, setIsAuditing] = useState(false);
  const [sessionId, setSessionId] = useState<string | null>(null);

  // 基础配置状态
  const [auditMode, setAuditMode] = useState<AuditMode>("template");
  const [selectedRuleCategory, setSelectedRuleCategory] = useState<RuleCategory>(null);
  const [selectedTemplate, setSelectedTemplate] = useState<Template | null>(null);
  // 默认联东方立场，不需要选择
  const auditStandpoint: AuditStandpoint = "liandong";

  // 主体选择弹窗状态
  const [partySelectionOpen, setPartySelectionOpen] = useState(false);
  const [detectedParties, setDetectedParties] = useState<string[]>([]);
  const [selectedParty, setSelectedParty] = useState<string | null>(null);
  const [partyConfirmed, setPartyConfirmed] = useState(false);
  const [reauditConfirmOpen, setReauditConfirmOpen] = useState(false);

  // 接口获取与进度数据
  const [templateCategories, setTemplateCategories] = useState<any[]>([]);
  const [isLoadingTemplates, setIsLoadingTemplates] = useState(false);
  const [selectedCategoryName, setSelectedCategoryName] = useState<string>("");
  const [ruleCategories, setRuleCategories] = useState<RuleCategoryOption[]>([]);
  const [isLoadingRuleCategories, setIsLoadingRuleCategories] = useState(false);
  const [isInferringRuleCategory, setIsInferringRuleCategory] = useState(false);
  const [inferredRuleCategory, setInferredRuleCategory] = useState<InferredRuleCategory | null>(null);
  const [isRuleCategoryPickerOpen, setIsRuleCategoryPickerOpen] = useState(false);
  const [isRuleCategoryManuallyChanged, setIsRuleCategoryManuallyChanged] = useState(false);
  const [auditProgress, setAuditProgress] = useState(0);
  const [progressStepsState, setProgressStepsState] = useState<ProgressStep[]>([]);
  const [templateMismatchError, setTemplateMismatchError] = useState<string | null>(null);
  const [generationRequirement, setGenerationRequirement] = useState("");
  const [generationDraftFile, setGenerationDraftFile] = useState<File | null>(null);
  const [generationMissingFields, setGenerationMissingFields] = useState<string[]>([]);
  const [isGenerating, setIsGenerating] = useState(false);
  const [generationStage, setGenerationStage] = useState<GenerationStage>("idle");
  const [generatedSupplementFileName, setGeneratedSupplementFileName] = useState("");

  // 审计结果指标
  const [blanks, setBlanks] = useState<BlankItem[]>([]);
  const [ruleResults, setRuleResults] = useState<any[]>([]);
  const [companyValidation, setCompanyValidation] = useState<any>(null);
  const [headerComparison, setHeaderComparison] = useState<any>(null);
  const [auditResultText, setAuditResultText] = useState<string>("");
  const [aiRisks, setAiRisks] = useState<any[]>([]);
  const [canEdit, setCanEdit] = useState(true);
  const [modifications, setModifications] = useState<any[]>([]);
  const [ignoredItems, setIgnoredItems] = useState<Record<string, IgnoredReviewItem>>({});
  const [finalReviewText, setFinalReviewText] = useState("");
  const [finalReviewGeneratedAt, setFinalReviewGeneratedAt] = useState<string | null>(null);
  const [finalReviewSourceKey, setFinalReviewSourceKey] = useState("");
  const [isGeneratingFinalReview, setIsGeneratingFinalReview] = useState(false);
  const [riskReplacementDrafts, setRiskReplacementDrafts] = useState<Record<string, string>>({});
  const [applyingRiskReplacementId, setApplyingRiskReplacementId] = useState<string | null>(null);

  // 在线文档预览 HTML
  const [previewHtml, setPreviewHtml] = useState<string>("");
  const [isLoadingPreview, setIsLoadingPreview] = useState(false);
  const [activeResultTab, setActiveResultTab] = useState("blanks");

  // 帮助文档抽屉
  const [helpDrawerOpen, setHelpDrawerOpen] = useState(false);

  const fileInputRef = useRef<HTMLInputElement>(null);
  const mainContractInputRef = useRef<HTMLInputElement>(null);
  const generationDraftInputRef = useRef<HTMLInputElement>(null);
  const previewRef = useRef<HTMLDivElement>(null);

  // 初始化拉取合同模板
  useEffect(() => {
    const loadTemplates = async () => {
      setIsLoadingTemplates(true);
      try {
        const response = await fetch("/api/templates");
        if (!response.ok) throw new Error("加载模板失败");
        const data = await response.json();
        setTemplateCategories(data.categories || []);
        if (data.categories && data.categories.length > 0) {
          setSelectedCategoryName(data.categories[0].name);
        }
      } catch (error) {
        console.error("加载模板失败:", error);
        toast.error("加载标准模板失败，请检查服务状态");
      } finally {
        setIsLoadingTemplates(false);
      }
    };
    loadTemplates();
  }, []);

  useEffect(() => {
    const loadRuleCategories = async () => {
      setIsLoadingRuleCategories(true);
      try {
        const response = await fetch("/api/rule-categories");
        if (!response.ok) throw new Error("加载规则分类失败");
        const data = await response.json();
        setRuleCategories(data.categories || []);
      } catch (error) {
        console.error("加载规则分类失败:", error);
        toast.error("加载规则分类失败，请检查服务状态");
      } finally {
        setIsLoadingRuleCategories(false);
      }
    };
    loadRuleCategories();
  }, []);

  // 绑定预览区段落双击/输入在线保存事件
  useEffect(() => {
    if (!previewRef.current || !previewHtml || isLoadingPreview || isAuditing) return;
    const container = previewRef.current;

    // 1. 标记空白项高亮
    if (blanks && blanks.length > 0) {
      blanks.forEach((blank, idx) => {
        const loc = blank.location;
        if (!loc) return;
        if (loc.type === "paragraph") {
          const el = container.querySelector(`[data-index="${loc.paragraph_index}"]`);
          if (el) {
            el.classList.add("blank-item", "editable-element");
            el.setAttribute("data-blank-index", String(idx));
            el.setAttribute("data-blank-data", JSON.stringify(blank));
          }
        } else if (loc.type === "table") {
          const tableIdx = loc.table_index !== undefined ? loc.table_index : 0;
          const el = container.querySelector(`[data-table-index="${tableIdx}"][data-row="${loc.row}"][data-col="${loc.col}"]`);
          if (el) {
            el.classList.add("blank-item", "editable-element");
            el.setAttribute("data-blank-index", String(idx));
            el.setAttribute("data-blank-data", JSON.stringify(blank));
          }
        }
      });
    }

    // 2. 绑定事件
    const editableElements = container.querySelectorAll("[data-index], [data-row]");
    editableElements.forEach(el => {
      el.setAttribute("contenteditable", "true");
      el.classList.add("editable-element");

      let originalText = "";

      const handleFocus = () => {
        el.classList.add("editing");
        originalText = (el as HTMLElement).innerText;
      };

      const handleBlur = async () => {
        const newText = (el as HTMLElement).innerText;
        el.classList.remove("editing");

        // 如果用户只是点击定位，但并没有修改任何文字，直接返回，不触发保存和删除
        if (newText.trim() === originalText.trim()) {
          return;
        }

        const blankDataStr = el.getAttribute("data-blank-data");
        if (blankDataStr) {
          try {
            const blank = JSON.parse(blankDataStr);
            await saveDirectEdit(blank.location, newText);
          } catch (e) {
            console.error(e);
          }
        } else {
          const dataIndex = el.getAttribute("data-index");
          const dataTableIndex = el.getAttribute("data-table-index");
          const dataRow = el.getAttribute("data-row");
          const dataCol = el.getAttribute("data-col");
          
          let loc: any = null;
          if (dataIndex !== null && dataTableIndex === null) {
            loc = { type: "paragraph", paragraph_index: parseInt(dataIndex) };
          } else if (dataRow !== null && dataCol !== null) {
            loc = { 
              type: "table", 
              table_index: dataTableIndex !== null ? parseInt(dataTableIndex) : 0, 
              row: parseInt(dataRow), 
              col: parseInt(dataCol) 
            };
          }
          
          if (loc) {
            await saveDirectEdit(loc, newText);
          }
        }
      };

      el.addEventListener("blur", handleBlur);
      el.addEventListener("focus", handleFocus);

      (el as any)._cleanup = () => {
        el.removeEventListener("blur", handleBlur);
        el.removeEventListener("focus", handleFocus);
      };
    });

    return () => {
      editableElements.forEach(el => {
        if ((el as any)._cleanup) {
          (el as any)._cleanup();
        }
      });
    };
  }, [previewHtml, blanks, isAuditing, sessionId, isLoadingPreview]);

  // 调用修改接口保存编辑内容
  const saveDirectEdit = async (location: any, newText: string) => {
    const modification = { location, new_text: newText };
    const updatedModifications = [...modifications, modification];
    setModifications(updatedModifications);

    try {
      const formData = new FormData();
      formData.append("file", uploadedFile!);
      formData.append("modifications", JSON.stringify(updatedModifications));
      if (sessionId) {
        formData.append("session_id", sessionId);
      }

      const response = await fetch("/api/document/modify", {
        method: "POST",
        body: formData
      });

      if (!response.ok) throw new Error("保存修改失败");
      const result = await response.json();

      if (result.success) {
        setSessionId(result.session_id);
        if (result.html) {
          setPreviewHtml(result.html);
        }
        toast.success("✓ 修改内容已实时保存");

        // 填完自动将空白项从左侧列表剔除
        setBlanks(prevBlanks => {
          const idx = prevBlanks.findIndex(b => 
            b.location && b.location.type === location.type &&
            (location.type === "paragraph" 
              ? b.location.paragraph_index === location.paragraph_index 
              : b.location.table_index === location.table_index && b.location.row === location.row && b.location.col === location.col
            )
          );
          if (idx !== -1) {
            const next = [...prevBlanks];
            next.splice(idx, 1);
            return next;
          }
          return prevBlanks;
        });

        // 在后台获取修改后的文件，并同步到 uploadedFile 状态
        // 这样点击“重新扫描”时，就会扫描最新的已修改版本
        try {
          const downloadResponse = await fetch(`/api/document/download?session_id=${encodeURIComponent(result.session_id)}`);
          if (downloadResponse.ok) {
            const blob = await downloadResponse.blob();
            const modifiedFile = new File([blob], uploadedFile!.name, { type: uploadedFile!.type });
            setUploadedFile(modifiedFile);
          }
        } catch (downloadErr) {
          console.error("无法在后台同步修改后的文档文件:", downloadErr);
        }
        return true;
      }
    } catch (e) {
      console.error(e);
      toast.error("网络异常，保存修改失败");
    }
    return false;
  };

  const resetReviewDecisionState = () => {
    setIgnoredItems({});
    setFinalReviewText("");
    setFinalReviewGeneratedAt(null);
    setFinalReviewSourceKey("");
    setIsGeneratingFinalReview(false);
    setRiskReplacementDrafts({});
    setApplyingRiskReplacementId(null);
  };

  const getRiskReplacementDraft = (risk: any) => {
    return riskReplacementDrafts[risk.id] ?? String(risk.replacementText || "");
  };

  const handleApplyRiskReplacement = async (risk: any) => {
    if (!risk.location) {
      toast.error("该风险未定位到具体段落，暂不能替换。");
      return;
    }
    const draft = getRiskReplacementDraft(risk).trim();
    if (!draft) {
      toast.error("建议替换文本为空，不能替换。");
      return;
    }

    setApplyingRiskReplacementId(risk.id);
    try {
      const saved = await saveDirectEdit(risk.location, draft);
      if (saved) {
        toast.success("已替换定位段落，可重新扫描确认风险是否消除");
      }
    } finally {
      setApplyingRiskReplacementId(null);
    }
  };

  const handleStartAudit = async (
    fileToUpload?: File,
    skipPartyCheck?: boolean,
    auditOptions?: { mode?: AuditMode; ruleCategory?: RuleCategory }
  ) => {
    const targetFile = fileToUpload || uploadedFile;
    if (!targetFile) {
      toast.error("请先选择或拖拽合同文件！");
      return;
    }

    setIsAuditing(true);
    setAuditProgress(0);
    setModifications([]);
    setSessionId(null);
    setTemplateMismatchError(null);
    setPreviewHtml("");
    resetReviewDecisionState();

    const steps: ProgressStep[] = [
      { id: "template_validation", title: "模板校验", icon: "📋", status: "pending", detail: "等待中..." },
      { id: "blank_detection", title: "空白检测", icon: "🔍", status: "pending", detail: "等待中..." },
      { id: "extract_text", title: "文本提取", icon: "📄", status: "pending", detail: "等待中..." },
      { id: "header_comparison", title: "抬头对比", icon: "📋", status: "pending", detail: "等待中..." },
      { id: "rule_audit", title: "规则审核", icon: "⚖️", status: "pending", detail: "等待中..." },
      { id: "company_validation", title: "公司核验", icon: "🏢", status: "pending", detail: "等待中..." },
      { id: "split_text", title: "智能切分", icon: "✂️", status: "pending", detail: "等待中..." },
      { id: "audit_chunk", title: "AI审核", icon: "🤖", status: "pending", detail: "等待中..." },
      { id: "summary", title: "生成报告", icon: "📊", status: "pending", detail: "等待中..." }
    ];
    setProgressStepsState(steps);

    const formData = new FormData();
    formData.append("file", targetFile);
    if (mainContractFile) {
      formData.append("main_contract", mainContractFile);
    }
    // 如果用户已确认主体选择，跳过主体检测
    if (skipPartyCheck) {
      formData.append("skip_party_check", "true");
    }

    const effectiveMode = auditOptions?.mode || auditMode;
    const effectiveRuleCategory = auditOptions?.ruleCategory || selectedRuleCategory;

    if (effectiveMode === "template" && selectedTemplate) {
      formData.append("template_path", selectedTemplate.id);
    } else if (effectiveMode === "rule" && effectiveRuleCategory) {
      formData.append("contract_category", effectiveRuleCategory);
    }

    try {
      const response = await fetch("/api/audit/stream", {
        method: "POST",
        body: formData
      });

      if (!response.ok) throw new Error("启动审核响应失败");
      const reader = response.body?.getReader();
      if (!reader) throw new Error("流响应读取异常");

      const decoder = new TextDecoder();
      let buffer = "";

      const normalizeStepId = (id?: string) => {
        if (id === "split_and_detect") return "blank_detection";
        return id || "template_validation";
      };

      const updateStep = (id: string | undefined, status: "pending" | "active" | "completed" | "error", detail: string) => {
        const stepId = normalizeStepId(id);
        setProgressStepsState(prev => prev.map(s => s.id === stepId ? { ...s, status, detail } : s));
      };

      const applyServerProgress = (value?: number) => {
        if (typeof value === "number") {
          setAuditProgress((current) => Math.max(current, value));
        }
      };

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split("\n\n");
        buffer = lines.pop() || "";

        for (const line of lines) {
          if (line.startsWith("data: ")) {
            try {
              const data = JSON.parse(line.substring(6));
              switch (data.type) {
                case "start":
                  updateStep("template_validation", "active", "启动模板合规核算...");
                  applyServerProgress(data.progress);
                  break;

                case "progress": {
                  const stepId = normalizeStepId(data.step);
                  updateStep(stepId, "active", data.message);
                  applyServerProgress(data.progress);
                  break;
                }

                case "template_validation":
                  if (data.valid) {
                    const similarity = data.similarity !== undefined ? ` (相似度: ${(data.similarity * 100).toFixed(1)}%)` : "";
                    updateStep("template_validation", "completed", data.skipped ? `跳过校验` : `已匹配${similarity}`);
                    updateStep("blank_detection", "active", "检测未填空白字段...");
                    applyServerProgress(data.progress);
                  } else {
                    // 模板校验失败，重置所有状态返回首页
                    updateStep("template_validation", "error", data.message);
                    setIsAuditing(false);
                    setUploadedFile(null);
                    setMainContractFile(null);
                    setSessionId(null);
                    setBlanks([]);
                    setRuleResults([]);
                    setAiRisks([]);
                    setCompanyValidation(null);
                    setHeaderComparison(null);
                    setAuditResultText("");
                    setProgressStepsState([]);
                    setAuditProgress(0);
                    setModifications([]);
                    setTemplateMismatchError(null);
                    setPreviewHtml("");
                    resetReviewDecisionState();
                    toast.error(`合同与模板不符: ${data.message}`);
                    return;
                  }
                  break;

                case "blank_detection":
                  updateStep("blank_detection", "completed", `发现 ${data.count} 处缺漏项`);
                  setBlanks(data.blanks || []);
                  applyServerProgress(data.progress);
                  break;

                case "company_validation":
                  if (data.skipped) {
                    updateStep("company_validation", "completed", `跳过主体验证`);
                  } else {
                    const list = data.results?.results || (Array.isArray(data.results) ? data.results : []);
                    const passed = list.filter((r: any) => r.status === "pass").length;
                    updateStep("company_validation", "completed", `核验完毕 - 通过${passed}项`);
                  }
                  setCompanyValidation(data);
                  applyServerProgress(data.progress);
                  break;

                case "extract_text_complete":
                  updateStep("extract_text", "completed", "文本解析完毕");
                  applyServerProgress(data.progress);
                  break;

                case "rule_category_inferred":
                  setInferredRuleCategory({
                    category: data.category || null,
                    confidence: data.confidence || 0,
                    reasons: data.reasons || [],
                    candidates: data.candidates || []
                  });
                  if (data.category) {
                    setSelectedRuleCategory(data.category);
                    setIsRuleCategoryManuallyChanged(false);
                    updateStep("rule_audit", "active", `已识别业务类型：${data.category}`);
                  }
                  break;

                case "header_comparison":
                  if (data.skipped) {
                    updateStep("header_comparison", "completed", `跳过抬头对比`);
                  } else {
                    const items = data.items || [];
                    const matched = items.filter((i: any) => i.matched).length;
                    updateStep("header_comparison", "completed", `对比完毕 - 一致${matched}项`);
                  }
                  setHeaderComparison(data);
                  applyServerProgress(data.progress);
                  break;

                case "rule_audit":
                  setRuleResults(data.results || []);
                  if (data.category && data.category !== "默认") {
                    setSelectedRuleCategory(data.category);
                  }
                  updateStep("rule_audit", "completed", `扫描出 ${data.count || 0} 个条款警告`);
                  applyServerProgress(data.progress);
                  break;

                case "split_complete":
                  updateStep("split_text", "completed", `切分为 ${data.total_chunks} 个段落`);
                  applyServerProgress(data.progress);
                  break;

                case "audit_chunk":
                  updateStep("audit_chunk", "active", `AI 扫描中 ${data.chunk_index + 1}/${data.total_chunks}...`);
                  break;

                case "chunk_complete": {
                  const match = data.message?.match(/\((\d+)\/(\d+)\)/);
                  if (match && parseInt(match[1]) >= parseInt(match[2])) {
                    updateStep("audit_chunk", "completed", "扫描核对完毕");
                  }
                  break;
                }

                case "chunks_all_complete":
                  updateStep("audit_chunk", "completed", "AI审核全部完成");
                  applyServerProgress(data.progress);
                  break;

                case "complete":
                  updateStep("summary", "completed", "分析总结报告已就绪");
                  setSessionId(data.session_id);
                  setCanEdit(data.can_edit);
                  setAuditResultText(data.audit_result);
                  setAiRisks(data.ai_risks || []);
                  setGenerationStage((stage) => stage === "auditing" ? "complete" : stage);
                  applyServerProgress(data.progress);

                  if (data.can_edit) {
                    await loadPreviewHtml(targetFile);
                  }

                  setTimeout(() => {
                    setIsAuditing(false);
                    toast.success("合同分析圆满完成！");
                  }, 500);
                  break;

                case "party_selection_required":
                  setIsAuditing(false);
                  setDetectedParties(data.parties || []);
                  setSelectedParty(null);
                  setPartySelectionOpen(true);
                  break;

                case "error":
                  throw new Error(data.message || "未知接口异常");
              }
            } catch (e) {
              console.error(e);
            }
          }
        }
      }
    } catch (error: any) {
      console.error(error);
      toast.error(error.message || "请求服务器时发生异常");
      // 重置所有状态返回首页
      setIsAuditing(false);
      setUploadedFile(null);
      setMainContractFile(null);
      setSessionId(null);
      setBlanks([]);
      setRuleResults([]);
      setAiRisks([]);
      setCompanyValidation(null);
      setHeaderComparison(null);
      setAuditResultText("");
      setProgressStepsState([]);
      setAuditProgress(0);
      setModifications([]);
      setTemplateMismatchError(null);
      setPreviewHtml("");
      resetReviewDecisionState();
    }
  };

  const loadPreviewHtml = async (file: File) => {
    setIsLoadingPreview(true);
    try {
      const formData = new FormData();
      formData.append("file", file);

      const response = await fetch("/api/document/preview", {
        method: "POST",
        body: formData
      });
      if (!response.ok) throw new Error("加载文档预览失败");
      const data = await response.json();
      setPreviewHtml(data.html || "");
    } catch (error) {
      console.error(error);
      setPreviewHtml('<p class="text-rose-600 text-center p-8">在线文档预览渲染异常，暂不支持该文件格式直接编辑。</p>');
    } finally {
      setIsLoadingPreview(false);
    }
  };

  const validateAndSetFile = (file: File, isMainContract: boolean) => {
    if (!isMainContract && auditMode === "generate") {
      toast.info("补充协议生成模式下无需从右侧上传审核合同，请使用左侧生成材料。");
      return;
    }

    const allowedExtensions = [".docx", ".pdf"];
    const fileName = file.name.toLowerCase();
    const hasValidExtension = allowedExtensions.some(ext => fileName.endsWith(ext));

    if (!hasValidExtension) {
      toast.error("只支持 .docx 或 .pdf 格式！");
      return;
    }

    const maxSize = isMainContract ? 20 * 1024 * 1024 : 10 * 1024 * 1024;
    if (file.size > maxSize) {
      toast.error(`文件大小不能超过 ${isMainContract ? "20MB" : "10MB"}！`);
      return;
    }

    if (isMainContract) {
      setMainContractFile(file);
      toast.success("主合同关联成功");
    } else {
      setUploadedFile(file);
      toast.success("合同上传成功");
      prepareRuleAuditAndStart(file);
    }
  };

  const inferRuleCategoryFromFile = async (file: File) => {
    setIsInferringRuleCategory(true);
    try {
      const formData = new FormData();
      formData.append("file", file);
      const response = await fetch("/api/rules/infer-category", {
        method: "POST",
        body: formData
      });
      if (!response.ok) throw new Error("业务类型识别失败");
      const data = await response.json();
      const inferred: InferredRuleCategory = {
        category: data.category || null,
        confidence: data.confidence || 0,
        reasons: data.reasons || [],
        candidates: data.candidates || []
      };
      setInferredRuleCategory(inferred);
      if (inferred.category) {
        setSelectedRuleCategory(inferred.category);
        setIsRuleCategoryManuallyChanged(false);
      }
      return inferred;
    } catch (error) {
      console.error("业务类型识别失败:", error);
      setInferredRuleCategory(null);
      toast.info("业务类型置信度较低，将先使用通用规则和 AI 审核。");
      return null;
    } finally {
      setIsInferringRuleCategory(false);
    }
  };

  const resolveRuleCategoryForAudit = async (file: File, skipConfirm = false) => {
    if (selectedRuleCategory) {
      return selectedRuleCategory;
    }

    const inferred = await inferRuleCategoryFromFile(file);
    if (!inferred?.category) {
      return null;
    }

    if (inferred.confidence >= 0.85 || skipConfirm) {
      return inferred.category;
    }

    if (inferred.confidence >= 0.6) {
      toast.info(`已识别业务类型：${inferred.category}，置信度 ${(inferred.confidence * 100).toFixed(0)}%，将按该类型继续审核。`);
      return inferred.category;
    }

      toast.info("业务类型置信度较低，将先使用通用规则和 AI 审核。");
    return null;
  };

  const prepareRuleAuditAndStart = async (file: File) => {
    if (auditMode !== "rule") {
      handleStartAudit(file);
      return;
    }
    const category = await resolveRuleCategoryForAudit(file);
    await handleStartAudit(file, false, { mode: "rule", ruleCategory: category });
  };

  const handleFileDropSelect = (file: File) => {
    validateAndSetFile(file, false);
  };

  const handleDrop = (e: React.DragEvent<HTMLDivElement>, isMainContract: boolean, isGenerationDraft = false) => {
    e.preventDefault();
    const file = e.dataTransfer.files?.[0];
    if (!file) return;

    if (isGenerationDraft) {
      validateAndSetDraftFile(file);
      return;
    }

    validateAndSetFile(file, isMainContract);
  };

  const handleFileSelect = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) {
      validateAndSetFile(file, false);
    }
  };

  const handleMainContractSelect = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) {
      validateAndSetFile(file, true);
    }
  };

  const validateAndSetDraftFile = (file: File) => {
    const fileName = file.name.toLowerCase();
    if (!fileName.endsWith(".docx") && !fileName.endsWith(".pdf")) {
      toast.error("草稿只支持 .docx 或 .pdf 格式");
      return;
    }
    if (file.size > 10 * 1024 * 1024) {
      toast.error("草稿文件大小不能超过 10MB");
      return;
    }
    setGenerationDraftFile(file);
    toast.success("草稿已关联");
  };

  const handleGenerationDraftSelect = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) {
      validateAndSetDraftFile(file);
    }
  };

  const fileFromBase64 = (base64: string, filename: string, mimeType: string) => {
    const binary = window.atob(base64);
    const bytes = new Uint8Array(binary.length);
    for (let i = 0; i < binary.length; i += 1) {
      bytes[i] = binary.charCodeAt(i);
    }
    return new File([bytes], filename, { type: mimeType });
  };

  const handleGenerateSupplement = async () => {
    if (!generationRequirement.trim() && !generationDraftFile) {
      toast.error("请先输入生成要求，或上传一份补充协议草稿");
      return;
    }

    setIsGenerating(true);
    setGenerationStage("generating");
    setGenerationMissingFields([]);
    setGeneratedSupplementFileName("");
    setAuditProgress(8);
    setProgressStepsState([
      { id: "generate", title: "生成补充协议", icon: "✨", status: "active", detail: "正在根据模板和输入材料生成文档..." },
      { id: "audit_generated", title: "审核生成文档", icon: "📄", status: "pending", detail: "等待生成完成后启动审核..." }
    ]);
    setUploadedFile(null);
    setSessionId(null);
    setPreviewHtml("");
    setTemplateMismatchError(null);
    resetReviewDecisionState();

    const formData = new FormData();
    formData.append("requirement", generationRequirement);
    if (mainContractFile) {
      formData.append("main_contract", mainContractFile);
    }
    if (generationDraftFile) {
      formData.append("draft", generationDraftFile);
    }

    try {
      const response = await fetch("/api/generate/supplement", {
        method: "POST",
        body: formData
      });
      const data = await response.json();
      if (!response.ok || data.success === false) {
        throw new Error(data.detail || data.error || "补充协议生成失败");
      }
      if (!data.file_base64) {
        throw new Error("生成接口未返回文件内容");
      }

      const generatedFile = fileFromBase64(
        data.file_base64,
        data.filename || "补充协议-生成.docx",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
      );
      setGenerationStage("generated");
      setGeneratedSupplementFileName(generatedFile.name);
      setAuditProgress(25);
      setProgressStepsState([
        { id: "generate", title: "生成补充协议", icon: "✨", status: "completed", detail: `已生成：${generatedFile.name}` },
        { id: "audit_generated", title: "审核生成文档", icon: "📄", status: "active", detail: "正在启动补充协议审核..." }
      ]);
      setUploadedFile(generatedFile);
      setAuditMode("rule");
      setGenerationMissingFields(data.missing_fields || []);
      setGenerationStage("auditing");
      toast.success("补充协议已生成，开始自动审核");
      const ruleGeneration = data.source_summary?.rule_generation;
      if (ruleGeneration?.status === "low_confidence" && ruleGeneration.message) {
        toast.info(ruleGeneration.message);
      }
      const category = await resolveRuleCategoryForAudit(generatedFile, true);
      await handleStartAudit(generatedFile, true, { mode: "rule", ruleCategory: category });
    } catch (error: any) {
      console.error(error);
      toast.error(error.message || "生成补充协议时发生异常");
    } finally {
      setIsGenerating(false);
    }
  };

  const handleModeChange = (mode: AuditMode) => {
    setAuditMode(mode);
    setSelectedTemplate(null);
    setSelectedRuleCategory(null);
    setInferredRuleCategory(null);
    setIsRuleCategoryPickerOpen(false);
    setIsRuleCategoryManuallyChanged(false);
    setTemplateMismatchError(null);
  };

  const handleTemplateSelect = (template: any, catName: string) => {
    setSelectedTemplate({
      id: template.id,
      name: template.name,
      category: catName
    });
  };

  const handleReaudit = async () => {
    if (!uploadedFile) return;
    setReauditConfirmOpen(true);
  };

  const handleDownload = () => {
    if (!sessionId) return;
    window.open(`/api/document/download?session_id=${encodeURIComponent(sessionId)}`, "_blank");
  };

  const handleResetWorkspace = () => {
    setUploadedFile(null);
    setMainContractFile(null);
    setIsAuditing(false);
    setSessionId(null);
    setBlanks([]);
    setRuleResults([]);
    setAiRisks([]);
    setCompanyValidation(null);
    setHeaderComparison(null);
    setAuditResultText("");
    setProgressStepsState([]);
    setAuditProgress(0);
    setModifications([]);
    setTemplateMismatchError(null);
    setPreviewHtml("");
    setIsGenerating(false);
    setGenerationStage("idle");
    setGeneratedSupplementFileName("");
    setGenerationMissingFields([]);
    setSelectedRuleCategory(null);
    setInferredRuleCategory(null);
    setIsRuleCategoryPickerOpen(false);
    setIsRuleCategoryManuallyChanged(false);
    resetReviewDecisionState();
    // 清空补充协议生成输入
    setGenerationRequirement("");
    setGenerationDraftFile(null);
  };

  // 辅助统计计算
  const getMergedRisks = () => {
    const ruleRisks = ruleResults.map((r: any, idx: number) => ({
      type: "rule",
      id: `rule-${idx}`,
      title: r.name || r.title || "规则安全警示",
      level: r.level === "高" || r.level === "high" ? "高" : r.level === "低" ? "低" : "中",
      description: r.description || r.reason || "触及审核规则条款。",
      suggestion: r.suggestion || r.advice || "",
      replacementText: r.reference_text || "",
      replacementSource: r.reference_text ? "reference_text" : "",
      approvers: r.approvers || "",
      location: r.location || null
    }));

    const parsedAi = aiRisks.map((r: any, idx: number) => ({
      type: "ai",
      id: `ai-${idx}`,
      title: r.title || "AI 智能条款风险",
      level: r.level === "高" ? "高" : r.level === "低" ? "低" : "中",
      description: r.description || "AI 智能识别潜在利益偏袒风险点。",
      suggestion: r.suggestion || "",
      replacementText: r.replacement_text || r.reference_text || r.suggestion || r.advice || "",
      replacementSource: r.replacement_text || r.reference_text ? "replacement_text" : (r.suggestion || r.advice ? "suggestion" : ""),
      location: r.location || null
    }));

    return [...ruleRisks, ...parsedAi];
  };

  const getCompanyResults = () => {
    if (!companyValidation) return [];
    const list = companyValidation.results?.results || companyValidation.results || [];
    return Array.isArray(list) ? list : [];
  };

  const getCompanySummary = () => {
    const list = getCompanyResults();
    const summary = companyValidation.results?.summary || companyValidation.summary || {};
    return {
      passed: typeof summary.passed === "number" ? summary.passed : list.filter((c: any) => c.status === "pass").length,
      failed: typeof summary.failed === "number" ? summary.failed : list.filter((c: any) => c.status === "fail").length,
      warning: typeof summary.warning === "number" ? summary.warning : list.filter((c: any) => c.status === "warning").length,
      dishonest: typeof summary.dishonest === "number" ? summary.dishonest : list.filter((c: any) => c.dishonest_check?.status === "hit").length,
    };
  };

  const getHeaderComparisonItems = () => {
    if (!headerComparison || !headerComparison.items) return [];
    return Array.isArray(headerComparison.items) ? headerComparison.items : [];
  };

  const getBlankIssueId = (index: number) => `blank-${index}`;
  const getCompanyIssueId = (index: number) => `company-${index}`;
  const getHeaderIssueId = (index: number) => `header-${index}`;

  const getCategoryLabel = (category: ReviewCategory) => {
    const labels: Record<ReviewCategory, string> = {
      blank: "空白项",
      risk: "条款风险",
      company: "主体核验",
      header: "抬头对比"
    };
    return labels[category];
  };

  const getIssueActionLabel = (category: ReviewCategory) => {
    const labels: Record<ReviewCategory, string> = {
      blank: "确认无需填写",
      risk: "忽略风险",
      company: "确认无须处理",
      header: "确认差异可接受"
    };
    return labels[category];
  };

  const getBlankLocationText = (blank: BlankItem) => {
    const loc = blank.location;
    if (!loc) return "未定位";
    if (loc.type === "paragraph" && loc.paragraph_index !== undefined) return `第 ${loc.paragraph_index + 1} 段`;
    if (loc.type === "table" && loc.row !== undefined && loc.col !== undefined) return `表格第 ${loc.row + 1} 行, 第 ${loc.col + 1} 列`;
    return loc.position || "标准输入字段";
  };

  const getReviewIssues = (): ReviewIssue[] => {
    const blankIssues = blanks.map((blank, index) => ({
      id: getBlankIssueId(index),
      category: "blank" as ReviewCategory,
      title: blank.description || "待填写空白项",
      description: `位置：${getBlankLocationText(blank)}`,
      location: blank.location
    }));

    const riskIssues = getMergedRisks().map((risk: any) => ({
      id: risk.id,
      category: "risk" as ReviewCategory,
      title: risk.title,
      description: risk.description,
      level: risk.level,
      suggestion: risk.suggestion,
      location: risk.location
    }));

    const companyIssues = getCompanyResults()
      .map((comp: any, index: number) => ({ comp, index }))
      .filter(({ comp }: any) => comp.status !== "pass")
      .map(({ comp, index }: any) => ({
        id: getCompanyIssueId(index),
        category: "company" as ReviewCategory,
        title: comp.contract_name || "未知主体",
        description: comp.dishonest_check?.status === "hit"
          ? `命中失信被执行人记录 ${comp.dishonest_check.total || 0} 条`
          : comp.reason || comp.suggestion || "主体核验存在异常或警示。",
        level: comp.dishonest_check?.status === "hit" ? "高" : comp.status === "warning" ? "警示" : comp.status === "skipped" || comp.skip ? "跳过" : "异常",
        suggestion: comp.suggestion
      }));

    const headerIssues = getHeaderComparisonItems()
      .map((item: any, index: number) => ({ item, index }))
      .filter(({ item }: any) => !item.matched)
      .map(({ item, index }: any) => ({
        id: getHeaderIssueId(index),
        category: "header" as ReviewCategory,
        title: item.field_name || "抬头字段不一致",
        description: `补充协议：${item.supplement_value || "缺省"}；主合同：${item.main_value || "缺省"}`,
        level: "不符",
        suggestion: item.suggestion
      }));

    return [...blankIssues, ...riskIssues, ...companyIssues, ...headerIssues];
  };

  const getIssuesByCategory = (category: ReviewCategory) => {
    return getReviewIssues().filter(issue => issue.category === category);
  };

  const getPendingIssues = (category?: ReviewCategory) => {
    return getReviewIssues().filter(issue => (!category || issue.category === category) && !ignoredItems[issue.id]);
  };

  const getIgnoredIssues = (category?: ReviewCategory) => {
    return getReviewIssues().filter(issue => (!category || issue.category === category) && ignoredItems[issue.id]);
  };

  const getFinalReviewSourceKey = () => {
    const pendingIds = getPendingIssues().map(issue => issue.id).sort();
    const ignoredIds = Object.keys(ignoredItems).sort();
    return JSON.stringify({ pendingIds, ignoredIds });
  };

  const confirmIgnoreIssue = (issue: ReviewIssue) => {
    setIgnoredItems(prev => ({
      ...prev,
      [issue.id]: {
        id: issue.id,
        category: issue.category,
        title: issue.title,
        reason: "用户确认该项可忽略",
        ignoredAt: new Date().toLocaleString("zh-CN")
      }
    }));
    toast.success("已从终审风险中移除，可随时恢复。");
  };

  const restoreIgnoredIssue = (issueId: string) => {
    setIgnoredItems(prev => {
      const next = { ...prev };
      delete next[issueId];
      return next;
    });
    toast.success("已恢复纳入终审。");
  };

  const getFinalReviewConclusion = () => {
    const pending = getPendingIssues();
    const hasBlockingIssue = pending.some(issue =>
      issue.level === "高" || issue.category === "company" || issue.category === "header"
    );
    if (pending.length === 0) return "可进入签署流程";
    return hasBlockingIssue ? "建议暂缓签署" : "建议修改后签署";
  };

  const issueToPayload = (issue: ReviewIssue) => ({
    id: issue.id,
    category: issue.category,
    title: issue.title,
    level: issue.level || "",
    description: issue.description || "",
    suggestion: issue.suggestion || "",
    location: issue.location || null
  });

  const handleGenerateFinalReview = async () => {
    const sourceKey = getFinalReviewSourceKey();
    setIsGeneratingFinalReview(true);
    setActiveResultTab("summary");

    try {
      const response = await fetch("/api/audit/final-review", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          original_audit_result: auditResultText,
          included_risks: getPendingIssues("risk").map(issueToPayload),
          included_blanks: getPendingIssues("blank").map(issueToPayload),
          included_company_issues: getPendingIssues("company").map(issueToPayload),
          included_header_issues: getPendingIssues("header").map(issueToPayload),
          standpoint: auditStandpoint
        })
      });
      const data = await response.json();
      if (!response.ok || data.success === false) {
        throw new Error(data.detail || data.error || "生成终审意见失败");
      }

      setFinalReviewText(data.final_review || "");
      setFinalReviewGeneratedAt(data.generated_at || new Date().toLocaleString("zh-CN"));
      setFinalReviewSourceKey(sourceKey);
      toast.success("终审意见已由大模型重新生成。");
    } catch (error: any) {
      console.error(error);
      toast.error(error.message || "生成终审意见失败");
    } finally {
      setIsGeneratingFinalReview(false);
    }
  };

  const currentReviewSourceKey = getFinalReviewSourceKey();
  const isFinalReviewOutdated = Boolean(finalReviewText && finalReviewSourceKey !== currentReviewSourceKey);

  // 问题与文档定位联动
  const jumpToBlankLocation = (blank: BlankItem) => {
    const loc = blank.location;
    if (!loc || !previewRef.current) return;
    const container = previewRef.current;

    if (loc.type === "paragraph" && loc.paragraph_index !== undefined) {
      const el = container.querySelector(`[data-index="${loc.paragraph_index}"]`);
      if (el) {
        el.scrollIntoView({ behavior: "smooth", block: "center" });
        el.classList.add("highlighted");
        setTimeout(() => el.classList.remove("highlighted"), 3000);
        (el as HTMLElement).focus();
      }
    } else if (loc.type === "table" && loc.row !== undefined && loc.col !== undefined) {
      const el = container.querySelector(`[data-row="${loc.row}"][data-col="${loc.col}"]`);
      if (el) {
        el.scrollIntoView({ behavior: "smooth", block: "center" });
        el.classList.add("highlighted");
        setTimeout(() => el.classList.remove("highlighted"), 3000);
        (el as HTMLElement).focus();
      }
    }
  };

  const jumpToRiskLocation = (loc: any) => {
    if (!loc || !previewRef.current) {
      toast.error("该分析为全局建议，未指向具体文档段落。");
      return;
    }
    const container = previewRef.current;
    let el: Element | null = null;

    if ((loc.type === "paragraph" || loc.paragraph_index !== undefined) && loc.paragraph_index !== undefined) {
      el = container.querySelector(`[data-index="${loc.paragraph_index}"]`);
    } else if ((loc.type === "table" || (loc.row !== undefined && loc.col !== undefined)) && loc.row !== undefined && loc.col !== undefined) {
      const tableSelector = loc.table_index !== undefined ? `[data-table-index="${loc.table_index}"]` : "";
      el = container.querySelector(`${tableSelector}[data-row="${loc.row}"][data-col="${loc.col}"]`)
        || container.querySelector(`[data-row="${loc.row}"][data-col="${loc.col}"]`);
    }

    if (el) {
      el.scrollIntoView({ behavior: "smooth", block: "center" });
      el.classList.add("highlighted");
      setTimeout(() => el.classList.remove("highlighted"), 3000);
      (el as HTMLElement).focus();
    } else {
      toast.error("无法在预览画布中找到对应位置。");
    }
  };

  const getRiskSuggestionMeta = (risk: any) => {
    const suggestion = String(risk.suggestion || "");
    const hasOptions = /方案[一二三四五六七八九十\d]|选项[一二三四五六七八九十\d]/.test(suggestion);
    if (hasOptions) {
      return {
        title: "可选修改方案",
        icon: "☑️",
        titleClass: "text-[#1e48aa]",
        boxClass: "bg-[#eff6ff]/45 border-[#bfdbfe] text-[#334155]",
      };
    }
    return {
      title: "修改建议",
      icon: "💡",
      titleClass: "text-[#10b981]",
      boxClass: "bg-white border-[#e2e8f0] text-[#334155]",
    };
  };

  const renderIssueDecisionControls = (issue: ReviewIssue, locateAction?: () => void, locateLabel = "定位对应位置") => {
    const ignored = ignoredItems[issue.id];

    if (ignored) {
      return (
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
          <Button
            variant="outline"
            size="sm"
            disabled
            className="bg-[#f8fafc] border-[#e2e8f0] text-sm h-9 text-[#64748b] disabled:opacity-100 disabled:cursor-default"
          >
            已忽略
          </Button>
          <Button
            variant="outline"
            size="sm"
              onClick={() => restoreIgnoredIssue(issue.id)}
            className="bg-white border-[#e2e8f0] text-sm h-9 text-[#2563eb] font-semibold hover:bg-[#eff6ff] hover:text-[#1d4ed8] transition-all"
          >
            恢复纳入终审
          </Button>
        </div>
      );
    }

    return (
      <div className="space-y-2.5">
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
          {locateAction && (
            <Button
              variant="outline"
              size="sm"
              onClick={locateAction}
              className="bg-white border-[#e2e8f0] text-sm h-9 text-[#64748b] hover:text-[#0f172a] transition-all"
            >
              {locateLabel}
            </Button>
          )}
          <Button
            variant="outline"
            size="sm"
            onClick={() => confirmIgnoreIssue(issue)}
            className="bg-white border-[#e2e8f0] text-sm h-9 text-[#334155] hover:bg-[#f8fafc] transition-all"
          >
            {getIssueActionLabel(issue.category)}
          </Button>
        </div>
      </div>
    );
  };

  const renderReviewPrepBar = () => {
    const pendingBlank = getPendingIssues("blank").length;
    const pendingRisk = getPendingIssues("risk").length;
    const pendingCompany = getPendingIssues("company").length;
    const pendingHeader = getPendingIssues("header").length;
    const ignoredCount = getIgnoredIssues().length;

    return (
      <div className="mx-4 mt-3 rounded-xl border border-[#e2e8f0] bg-white p-3 shadow-sm shrink-0 space-y-3">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
          <div className="min-w-0 pr-2">
            <div className="flex items-center gap-1.5 text-[#0f172a]">
              <FileCheck className="size-4 text-[#2563eb]" />
              <span className="text-sm font-bold">终审准备</span>
            </div>
            <p className="mt-1 text-xs text-[#64748b] leading-relaxed">
              仅根据当前纳入终审的事项生成终审意见。
            </p>
          </div>
          <Button
            onClick={handleGenerateFinalReview}
            disabled={isGeneratingFinalReview}
            className="min-h-11 h-auto w-full sm:w-auto min-w-[174px] rounded-xl bg-[#2563eb] hover:bg-[#1d4ed8] text-white text-sm font-bold shrink-0 px-4 py-2.5 leading-none flex-row flex-nowrap whitespace-nowrap overflow-visible"
          >
            {isGeneratingFinalReview ? <Loader2 className="mr-1.5 size-4 animate-spin" /> : <Sparkles className="mr-1.5 size-4" />}
            <span className="whitespace-nowrap">{isGeneratingFinalReview ? "生成中..." : "生成终审意见"}</span>
          </Button>
        </div>

        <div className="grid grid-cols-5 gap-1.5 text-center">
          {[
            { label: "空白", value: pendingBlank, color: "text-[#e11d48]" },
            { label: "风险", value: pendingRisk, color: "text-[#f59e0b]" },
            { label: "主体", value: pendingCompany, color: "text-[#e11d48]" },
            { label: "抬头", value: pendingHeader, color: "text-[#e11d48]" },
            { label: "已忽略", value: ignoredCount, color: "text-[#64748b]" }
          ].map((item) => (
            <div key={item.label} className="rounded-lg bg-[#f8fafc] border border-[#e2e8f0] py-2">
              <div className={`text-base font-bold leading-none ${item.color}`}>{item.value}</div>
              <div className="mt-1 text-[11px] text-[#64748b]">{item.label}</div>
            </div>
          ))}
        </div>
      </div>
    );
  };

  // ================= 视图状态判断 =================
  const isIdle = !uploadedFile && !isAuditing && !isGenerating && !sessionId;
  const isRunning = isAuditing || isGenerating;
  const isFinished = !isAuditing && sessionId;
  const isGenerationFlowActive = generationStage !== "idle" && generationStage !== "complete";
  const isReviewUploadDisabled = auditMode === "generate";
  const shouldShowRuleCategoryMeta = auditMode === "rule" || Boolean(inferredRuleCategory) || Boolean(selectedRuleCategory);
  const ruleCategoryMetaTitle = selectedRuleCategory || "未识别";
  const ruleCategoryMetaMethod = selectedRuleCategory
    ? isRuleCategoryManuallyChanged
      ? "手动指定"
      : "自动识别"
    : "通用规则 + AI";
  const ruleCategoryMetaConfidence = inferredRuleCategory?.confidence
    ? ` · 置信度 ${(inferredRuleCategory.confidence * 100).toFixed(0)}%`
    : "";
  const ruleCategoryMetaReason = inferredRuleCategory?.reasons?.[0]
    ? ` · ${inferredRuleCategory.reasons[0]}`
    : "";
  const isRuleCategoryLowConfidence = Boolean(inferredRuleCategory && inferredRuleCategory.confidence > 0 && inferredRuleCategory.confidence < 0.6);
  const ruleCategoryStatusTitle = isInferringRuleCategory
    ? "正在识别适用规则..."
    : selectedRuleCategory
    ? `规则库：${selectedRuleCategory}`
    : inferredRuleCategory
    ? "规则库：未识别"
    : "规则库：上传后自动识别";
  const ruleCategoryStatusDescription = selectedRuleCategory
    ? isRuleCategoryManuallyChanged
      ? "识别方式：用户手动指定，本次审核会优先使用该规则库。"
      : "识别方式：系统自动识别，本次审核会使用该规则库。"
    : inferredRuleCategory
    ? "未能稳定识别规则库，将先使用通用规则和 AI 审核。"
    : "系统会读取 rules 目录下的分类，按标题、正文关键词和规则命中情况匹配审核依据。";

  return (
    <div className="h-screen bg-[#f8fafc] text-[#334155] font-sans flex flex-col antialiased overflow-hidden">
      <Toaster position="top-right" richColors />

      {/* 主体选择弹窗 */}
      <AlertDialog open={partySelectionOpen} onOpenChange={setPartySelectionOpen}>
        <AlertDialogContent className="sm:max-w-md">
          <AlertDialogHeader>
            <AlertDialogTitle className="text-base flex items-center gap-2">
              <AlertTriangle className="size-5 text-amber-500" />
              未识别到联东相关主体
            </AlertDialogTitle>
            <AlertDialogDescription className="text-sm text-[#64748b] leading-relaxed pt-1">
              系统未在合同中找到联东关联方。请选择本次审查所代表的合同主体。
            </AlertDialogDescription>
          </AlertDialogHeader>

          <div className="py-3 space-y-2">
            {detectedParties.map((party, index) => (
              <button
                key={index}
                onClick={() => setSelectedParty(party)}
                className={`w-full text-left px-4 py-3 rounded-xl border transition-all ${
                  selectedParty === party
                    ? "border-[#2563eb] bg-[#eff6ff]/60 shadow-sm"
                    : "border-[#e2e8f0] bg-white hover:bg-[#f8fafc]"
                }`}
              >
                <div className="flex items-center justify-between">
                  <span className={`text-sm font-medium ${selectedParty === party ? "text-[#2563eb]" : "text-[#0f172a]"}`}>
                    {party}
                  </span>
                  {selectedParty === party && (
                    <CheckCircle2 className="size-4 text-[#2563eb]" />
                  )}
                </div>
              </button>
            ))}
          </div>

          <div className="flex justify-end gap-2 pt-1">
            <AlertDialogCancel className="h-9 px-4 text-sm rounded-lg">取消审核</AlertDialogCancel>
            <Button
              size="sm"
              className="h-9 px-5 text-sm rounded-lg bg-[#2563eb] hover:bg-[#1d4ed8]"
              disabled={!selectedParty}
              onClick={() => {
                setPartySelectionOpen(false);
                setPartyConfirmed(true);
                handleStartAudit(undefined, true);
              }}
            >
              确认并继续审核
            </Button>
          </div>
        </AlertDialogContent>
      </AlertDialog>

      {/* 重新扫描确认弹窗 */}
      <AlertDialog open={reauditConfirmOpen} onOpenChange={setReauditConfirmOpen}>
        <AlertDialogContent className="sm:max-w-md">
          <AlertDialogHeader>
            <AlertDialogTitle className="text-base flex items-center gap-2 text-[#0f172a]">
              <RefreshCw className="size-5 text-[#2563eb]" />
              重新扫描合同
            </AlertDialogTitle>
            <AlertDialogDescription className="text-sm text-[#64748b] leading-relaxed pt-1">
              系统将基于当前修改后的合同内容重新执行审核，并刷新空白项、风险和终审准备状态。
            </AlertDialogDescription>
          </AlertDialogHeader>

          <AlertDialogFooter>
            <AlertDialogCancel className="h-9 px-4 text-sm rounded-lg border-[#e2e8f0] text-[#334155] hover:bg-[#f8fafc]">
              取消
            </AlertDialogCancel>
            <AlertDialogAction
              onClick={() => {
                setReauditConfirmOpen(false);
                handleStartAudit();
              }}
              className="h-9 px-5 text-sm rounded-lg bg-[#2563eb] hover:bg-[#1d4ed8] text-white"
            >
              确认重新扫描
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>

      {/* 顶部常驻极简工作台导航 */}
      <header className="sticky top-0 z-50 border-b border-[#e2e8f0] bg-white px-6 py-3.5 flex items-center justify-between shrink-0">
        <div className="flex items-center gap-2.5">
          <div className="flex size-9 items-center justify-center rounded-lg bg-[#2563eb] text-white">
            <FileCheck className="size-5" />
          </div>
          <div>
            <h1 className="text-lg font-semibold tracking-tight text-[#1e48aa]">DocAudit 智能审查工作台</h1>
            <p className="text-xs text-[#64748b] font-medium uppercase tracking-wider">The Review Desk</p>
          </div>
        </div>
        <div className="flex items-center gap-2 shrink-0">
          {/* 帮助按钮 */}
          <Drawer open={helpDrawerOpen} onOpenChange={setHelpDrawerOpen} direction="right">
            <DrawerTrigger asChild>
              <button
                type="button"
                style={{
                  display: "inline-flex",
                  flexDirection: "row",
                  flexWrap: "nowrap",
                  alignItems: "center",
                  justifyContent: "center",
                  whiteSpace: "nowrap",
                }}
                className="h-9 min-w-[72px] shrink-0 gap-1.5 rounded-md border border-transparent px-3 text-sm font-medium text-[#64748b] transition-all hover:bg-[#f8fafc] hover:text-[#334155]"
              >
                <HelpCircle className="size-4" />
                <span className="hidden sm:inline whitespace-nowrap">帮助</span>
              </button>
            </DrawerTrigger>
            <DrawerContent className="w-full sm:max-w-md">
              <div className="max-h-[85vh] overflow-y-auto">
                <DrawerHeader className="border-b border-[#e2e8f0] pb-4">
                  <div className="flex items-center justify-between">
                    <DrawerTitle className="text-lg font-semibold text-[#1e48aa]">使用帮助</DrawerTitle>
                    <DrawerClose asChild>
                      <Button variant="ghost" size="sm" className="h-8 w-8 rounded-full p-0">
                        <X className="size-4" />
                      </Button>
                    </DrawerClose>
                  </div>
                </DrawerHeader>

                <div className="p-6 space-y-6">
                  {/* 快速开始 */}
                  <section>
                    <h3 className="text-base font-bold text-[#0f172a] mb-3 flex items-center gap-2">
                      <UploadCloud className="size-4 text-[#2563eb]" />
                      快速开始
                    </h3>
                    <div className="space-y-3 text-sm text-[#334155]">
                      <div className="flex gap-3">
                        <span className="flex-shrink-0 w-5 h-5 rounded-full bg-[#2563eb] text-white flex items-center justify-center text-[10px] font-bold">1</span>
                        <p>选择审查模式：模板校验或规则审核</p>
                      </div>
                      <div className="flex gap-3">
                        <span className="flex-shrink-0 w-5 h-5 rounded-full bg-[#2563eb] text-white flex items-center justify-center text-[10px] font-bold">2</span>
                        <p>上传合同文件（.docx 或 .pdf）</p>
                      </div>
                      <div className="flex gap-3">
                        <span className="flex-shrink-0 w-5 h-5 rounded-full bg-[#2563eb] text-white flex items-center justify-center text-[10px] font-bold">3</span>
                        <p>等待AI自动审核完成</p>
                      </div>
                      <div className="flex gap-3">
                        <span className="flex-shrink-0 w-5 h-5 rounded-full bg-[#2563eb] text-white flex items-center justify-center text-[10px] font-bold">4</span>
                        <p>查看审核结果，定位并修改问题</p>
                      </div>
                    </div>
                  </section>

                  {/* 文件要求 */}
                  <section>
                    <h3 className="text-base font-bold text-[#0f172a] mb-3 flex items-center gap-2">
                      <FileText className="size-4 text-[#2563eb]" />
                      文件要求
                    </h3>
                    <div className="bg-[#f8fafc] rounded-lg p-3 text-sm text-[#334155] space-y-2">
                      <div className="flex items-center justify-between">
                        <span>支持格式</span>
                        <span className="font-medium text-[#0f172a]">.docx、.pdf</span>
                      </div>
                      <div className="flex items-center justify-between">
                        <span>文件大小</span>
                        <span className="font-medium text-[#0f172a]">≤ 10MB</span>
                      </div>
                      <div className="flex items-center justify-between">
                        <span>编码要求</span>
                        <span className="font-medium text-[#0f172a]">UTF-8</span>
                      </div>
                    </div>
                  </section>

                  {/* 常见问题 */}
                  <section>
                    <h3 className="text-base font-bold text-[#0f172a] mb-3 flex items-center gap-2">
                      <FileQuestion className="size-4 text-[#2563eb]" />
                      常见问题
                    </h3>
                    <div className="space-y-3">
                      <details className="group">
                        <summary className="text-sm font-medium text-[#0f172a] cursor-pointer list-none flex items-center justify-between p-2 rounded hover:bg-[#f8fafc]">
                          <span>上传失败怎么办？</span>
                          <ChevronRight className="size-3.5 transition-transform group-open:rotate-90" />
                        </summary>
                        <p className="text-sm text-[#64748b] mt-2 px-2 pb-2">
                          请检查文件格式是否为 .docx 或 .pdf，文件大小是否超过 10MB。建议使用最新版本的浏览器。
                        </p>
                      </details>
                      <details className="group">
                        <summary className="text-sm font-medium text-[#0f172a] cursor-pointer list-none flex items-center justify-between p-2 rounded hover:bg-[#f8fafc]">
                          <span>审核需要多长时间？</span>
                          <ChevronRight className="size-3.5 transition-transform group-open:rotate-90" />
                        </summary>
                        <p className="text-sm text-[#64748b] mt-2 px-2 pb-2">
                          通常 30 秒到 2 分钟，具体取决于文件大小和复杂程度。
                        </p>
                      </details>
                      <details className="group">
                        <summary className="text-sm font-medium text-[#0f172a] cursor-pointer list-none flex items-center justify-between p-2 rounded hover:bg-[#f8fafc]">
                          <span>移动端如何使用？</span>
                          <ChevronRight className="size-3.5 transition-transform group-open:rotate-90" />
                        </summary>
                        <p className="text-sm text-[#64748b] mt-2 px-2 pb-2">
                          移动端支持完整的审核功能，建议使用 Chrome 或 Safari 浏览器以获得最佳体验。
                        </p>
                      </details>
                    </div>
                  </section>

                  {/* 联系支持 */}
                  <section className="pt-4 border-t border-[#e2e8f0]">
                    <h3 className="text-base font-bold text-[#0f172a] mb-3 flex items-center gap-2">
                      <Mail className="size-4 text-[#2563eb]" />
                      联系支持
                    </h3>
                    <div className="bg-[#eff6ff] rounded-lg p-3 text-sm">
                      <p className="text-[#2563eb]">如有问题，请联系：baiy</p>
                    </div>
                  </section>
                </div>
              </div>
            </DrawerContent>
          </Drawer>

          {(isRunning || isFinished) && (
            <Button variant="outline" size="sm" onClick={handleResetWorkspace} className="border-[#e2e8f0] text-sm h-9 min-w-[118px] text-[#334155] hover:bg-[#f8fafc] transition-all rounded-md flex-row flex-nowrap whitespace-nowrap">
              <RefreshCw className="mr-1.5 size-3" />
              <span className="hidden sm:inline whitespace-nowrap">上传新合同</span>
            </Button>
          )}
        </div>
      </header>

      {/* 核心双栏一体化主面板 */}
      <main className="flex-1 flex flex-col md:flex-row overflow-y-auto md:overflow-hidden min-h-0 bg-[#f1f5f9] p-3 md:p-4 gap-3 md:gap-4">
        
        {/* 左栏：配置与审计明细控制面板 */}
        <div className="w-full md:w-[450px] bg-white border border-[#e2e8f0] rounded-lg shadow-[0_0_5px_rgba(191,191,191,0.61)] flex flex-col shrink-0 min-h-0 overflow-hidden h-[540px] md:h-auto">
          
          {/* A. 准备状态配置面板 */}
          {isIdle && (
            <div className="flex-1 flex flex-col overflow-y-auto p-4 space-y-4">
              <div>
                <h2 className="text-base font-semibold text-[#1e48aa] uppercase tracking-wider mb-3.5">1. 选择审查模式</h2>
                <div className="grid grid-cols-3 gap-2.5">
                  <button
                    onClick={() => handleModeChange("template")}
                    className={`flex flex-col gap-2 rounded-xl border p-4 text-left transition-all hover:bg-[#f8fafc] ${
                      auditMode === "template"
                        ? "border-[#2563eb] bg-[#eff6ff]/30"
                        : "border-[#e2e8f0] bg-white"
                    }`}
                  >
                    <FileText className={`size-5 ${auditMode === "template" ? "text-[#2563eb]" : "text-[#64748b]"}`} />
                    <div>
                      <span className="font-bold text-lg text-[#0f172a] block">模板对照审核</span>
                      <span className="text-base text-[#64748b] mt-1 block leading-normal">模板对照审核</span>
                    </div>
                  </button>

                  <button
                    onClick={() => handleModeChange("rule")}
                    className={`flex flex-col gap-2 rounded-xl border p-4 text-left transition-all hover:bg-[#f8fafc] ${
                      auditMode === "rule"
                        ? "border-[#2563eb] bg-[#eff6ff]/30"
                        : "border-[#e2e8f0] bg-white"
                    }`}
                  >
                    <FileCheck className={`size-5 ${auditMode === "rule" ? "text-[#2563eb]" : "text-[#64748b]"}`} />
                    <div>
                      <span className="font-bold text-lg text-[#0f172a] block">补充协议审核</span>
                      <span className="text-base text-[#64748b] mt-1 block leading-normal">抬头及条款审核</span>
                    </div>
                  </button>

                  <button
                    onClick={() => handleModeChange("generate")}
                    className={`flex flex-col gap-2 rounded-xl border p-4 text-left transition-all hover:bg-[#f8fafc] ${
                      auditMode === "generate"
                        ? "border-[#2563eb] bg-[#eff6ff]/30"
                        : "border-[#e2e8f0] bg-white"
                    }`}
                  >
                    <Sparkles className={`size-5 ${auditMode === "generate" ? "text-[#2563eb]" : "text-[#64748b]"}`} />
                    <div>
                      <span className="font-bold text-lg text-[#0f172a] block">补充协议生成</span>
                      <span className="text-base text-[#64748b] mt-1 block leading-normal">生成并审核</span>
                    </div>
                  </button>
                </div>
              </div>

              {/* 模板审查模式列表 */}
              {auditMode === "template" && (
                <div className="space-y-3 flex-1 flex flex-col min-h-0 border-t border-[#e2e8f0] pt-4">
                  <h2 className="text-base font-semibold text-[#1e48aa] uppercase tracking-wider">2. 选定标准模板</h2>
                  
                  {isLoadingTemplates ? (
                    <div className="flex-1 flex flex-col items-center justify-center text-sm text-[#64748b] gap-2">
                      <Loader2 className="size-5 animate-spin text-[#2563eb]" />
                      正在加载标准库模板...
                    </div>
                  ) : (
                    <div className="flex-1 flex flex-col min-h-0 border border-[#e2e8f0] rounded-xl overflow-hidden shadow-sm">
                      {/* 分类滑条 */}
                      <div className="bg-[#f8fafc] border-b border-[#e2e8f0] p-1.5 flex gap-1 overflow-x-auto shrink-0 [scrollbar-width:none] [-ms-overflow-style:none] [&::-webkit-scrollbar]:hidden">
                        {templateCategories.map(cat => (
                          <button
                            key={cat.name}
                            onClick={() => setSelectedCategoryName(cat.name)}
                            className={`px-3 py-1.5 text-base rounded-lg font-bold transition-all shrink-0 ${
                              selectedCategoryName === cat.name
                                ? "bg-[#2563eb] text-white shadow-sm"
                                : "text-[#64748b] hover:bg-[#e2e8f0]/40"
                            }`}
                          >
                            {cat.name}
                          </button>
                        ))}
                      </div>

                      {/* 模板单选列表 */}
                      <div className="flex-1 overflow-y-auto p-2 space-y-1.5 scrollbar-thin">
                        {templateCategories.filter(c => c.name === selectedCategoryName).map(category => (
                          <div key={category.name} className="space-y-1">
                            {category.templates?.map((tmpl: any) => {
                              const isSelected = selectedTemplate?.id === tmpl.id;
                              return (
                                <button
                                  key={tmpl.id}
                                  onClick={() => setSelectedTemplate({ id: tmpl.id, name: tmpl.name, category: category.name })}
                                  className={`w-full text-left px-3.5 py-2.5 rounded-lg border text-base flex items-center justify-between transition-all ${
                                    isSelected
                                      ? "border-[#2563eb] bg-[#eff6ff]/20 font-bold"
                                      : "border-transparent bg-white hover:bg-[#f8fafc]"
                                  }`}
                                >
                                  <div className="min-w-0">
                                    <p className="text-[#0f172a] truncate text-base font-semibold">{tmpl.name}</p>
                                    {tmpl.size_human && <span className="text-base text-[#64748b] font-normal mt-0.5 block">大小: {tmpl.size_human}</span>}
                                  </div>
                                  {isSelected && <span className="text-[#2563eb] font-bold text-base">✓ 已选</span>}
                                </button>
                              );
                            })}
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              )}

              {/* 规则校验模式分类 */}
              {auditMode === "rule" && (
                <div className="space-y-3 flex-1 border-t border-[#e2e8f0] pt-4">
                  <h2 className="text-base font-semibold text-[#1e48aa] uppercase tracking-wider mb-3">2. 识别适用规则</h2>
                  <div className={`rounded-xl border bg-[#f8fafc] p-4 space-y-3 ${
                    isRuleCategoryLowConfidence ? "border-[#fde68a]" : selectedRuleCategory ? "border-[#dbeafe]" : "border-[#e2e8f0]"
                  }`}>
                    <div className="flex items-start justify-between gap-3">
                      <div className="min-w-0">
                        <p className="text-sm font-bold text-[#0f172a]">{ruleCategoryStatusTitle}</p>
                        <p className="text-sm text-[#64748b] mt-1 leading-normal">{ruleCategoryStatusDescription}</p>
                      </div>
                      {isInferringRuleCategory ? (
                        <Loader2 className="size-4 animate-spin text-[#2563eb] shrink-0 mt-0.5" />
                      ) : (selectedRuleCategory || inferredRuleCategory) ? (
                        <button
                          type="button"
                          onClick={() => setIsRuleCategoryPickerOpen((open) => !open)}
                          className="text-xs font-semibold text-[#2563eb] hover:text-[#1e48aa] shrink-0 mt-0.5"
                        >
                          {isRuleCategoryPickerOpen ? "收起调整" : selectedRuleCategory ? "识别不对？调整" : "手动选择"}
                        </button>
                      ) : null}
                    </div>

                    {(selectedRuleCategory || inferredRuleCategory) && (
                      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs">
                        <span className={isRuleCategoryLowConfidence ? "font-semibold text-[#b45309]" : "font-semibold text-[#1e48aa]"}>
                          {inferredRuleCategory?.confidence
                            ? `置信度 ${(inferredRuleCategory.confidence * 100).toFixed(0)}%`
                            : "等待识别结果"}
                        </span>
                        {isRuleCategoryManuallyChanged && inferredRuleCategory?.category && inferredRuleCategory.category !== selectedRuleCategory && (
                          <span className="text-[#64748b]">原识别：{inferredRuleCategory.category}</span>
                        )}
                        {(inferredRuleCategory?.reasons.length ?? 0) > 0 && (
                          <span className="text-[#64748b] truncate max-w-full">依据：{inferredRuleCategory.reasons.join("；")}</span>
                        )}
                      </div>
                    )}

                    {!selectedRuleCategory && !inferredRuleCategory && (
                      <button
                        type="button"
                        onClick={() => setIsRuleCategoryPickerOpen((open) => !open)}
                        className="text-xs font-semibold text-[#2563eb] hover:text-[#1e48aa]"
                      >
                        {isRuleCategoryPickerOpen ? "收起手动选择" : "需要提前指定？手动选择规则库"}
                      </button>
                    )}

                    {isRuleCategoryPickerOpen && (
                      <div className="space-y-1.5">
                        <label className="block text-sm font-bold text-[#0f172a]">手动指定规则分类</label>
                        <select
                          value={selectedRuleCategory || ""}
                          onChange={(e) => {
                            setSelectedRuleCategory(e.target.value || null);
                            setIsRuleCategoryManuallyChanged(Boolean(e.target.value));
                          }}
                          disabled={isLoadingRuleCategories}
                          className="w-full rounded-lg border border-[#e2e8f0] bg-white px-3 py-2.5 text-sm text-[#334155] outline-none focus:border-[#2563eb] focus:ring-2 focus:ring-[#eff6ff]"
                        >
                          <option value="">不指定，自动识别；未识别则仅用通用规则</option>
                          {ruleCategories.map(category => (
                            <option key={category.id} value={category.id}>
                              {category.name}{category.rule_count !== undefined ? `（${category.rule_count}条）` : ""}
                            </option>
                          ))}
                        </select>
                      </div>
                    )}
                  </div>

                  {/* 抬头比对主合同配置 */}
                  <div className="border-t border-[#e2e8f0] pt-4 mt-4">
                    <h2 className="text-base font-semibold text-[#1e48aa] uppercase tracking-wider mb-3">3. 抬头对照主合同 (可选)</h2>
                    <div
                      onDrop={(e) => handleDrop(e, true)}
                      onDragOver={(e) => e.preventDefault()}
                      className={`border border-dashed rounded-xl p-4.5 text-center cursor-pointer transition-all ${
                        mainContractFile ? "border-[#2563eb] bg-[#eff6ff]/10" : "border-[#e2e8f0] bg-[#f8fafc]/30 hover:bg-white"
                      }`}
                    >
                      {mainContractFile ? (
                        <div className="flex items-center justify-between text-left text-sm">
                          <span className="font-semibold text-[#0f172a] truncate max-w-[260px] text-sm">{mainContractFile.name}</span>
                          <button onClick={(e) => { e.stopPropagation(); setMainContractFile(null); }} className="text-[#64748b] hover:text-[#e11d48] text-sm font-semibold">
                            清除
                          </button>
                        </div>
                      ) : (
                        <div onClick={() => mainContractInputRef.current?.click()} className="space-y-1">
                          <p className="text-sm text-[#334155] font-semibold">拖入或关联对照主合同 Word/PDF</p>
                          <p className="text-sm text-[#64748b]">限制 20MB 以内</p>
                        </div>
                      )}
                      <input ref={mainContractInputRef} type="file" className="hidden" accept=".docx,.pdf,application/msword,application/vnd.openxmlformats-officedocument.wordprocessingml.document,application/pdf" onChange={handleMainContractSelect} />
                    </div>
                  </div>
                </div>
              )}

              {auditMode === "generate" && (
                <div className="space-y-3 flex-1 border-t border-[#e2e8f0] pt-4">
                  <h2 className="text-base font-semibold text-[#1e48aa] uppercase tracking-wider mb-3">2. 输入生成材料</h2>
                  <p className="text-sm text-[#64748b] leading-relaxed -mt-1">
                    请至少填写自然语言要求或上传补充协议草稿；主合同仅用于补齐抬头和核对原合同信息，不能单独生成。
                  </p>

                  <div className="space-y-2">
                    <label className="text-sm font-bold text-[#0f172a] block">自然语言要求 <span className="font-normal text-[#64748b]">（可作为生成依据）</span></label>
                    <textarea
                      value={generationRequirement}
                      onChange={(e) => setGenerationRequirement(e.target.value)}
                      placeholder="例如：将付款节点调整为签约后7日内支付30%，交付验收后支付60%，剩余10%作为质保金。"
                      className="w-full min-h-[130px] resize-none rounded-xl border border-[#e2e8f0] bg-white p-3 text-sm leading-relaxed text-[#334155] outline-none transition-all focus:border-[#2563eb] focus:ring-2 focus:ring-[#eff6ff]"
                    />
                  </div>

                  <div className="border-t border-[#e2e8f0] pt-4 mt-4">
                    <h3 className="text-sm font-bold text-[#0f172a] mb-2">补充协议草稿 <span className="font-normal text-[#64748b]">（可作为生成依据）</span></h3>
                    <div
                      onDrop={(e) => handleDrop(e, false, true)}
                      onDragOver={(e) => e.preventDefault()}
                      onClick={() => !generationDraftFile && generationDraftInputRef.current?.click()}
                      className={`border border-dashed rounded-xl p-4 text-center cursor-pointer transition-all ${
                        generationDraftFile ? "border-[#2563eb] bg-[#eff6ff]/10" : "border-[#e2e8f0] bg-[#f8fafc]/30 hover:bg-white"
                      }`}
                    >
                      {generationDraftFile ? (
                        <div className="flex items-center justify-between text-left text-sm">
                          <span className="font-semibold text-[#0f172a] truncate max-w-[260px] text-sm">{generationDraftFile.name}</span>
                          <button onClick={(e) => { e.stopPropagation(); setGenerationDraftFile(null); }} className="text-[#64748b] hover:text-[#e11d48] text-sm font-semibold">
                            清除
                          </button>
                        </div>
                      ) : (
                        <div className="space-y-1">
                          <p className="text-sm text-[#334155] font-semibold">拖入已有草稿 Word/PDF</p>
                          <p className="text-sm text-[#64748b]">可只传草稿，也可配合文字要求</p>
                        </div>
                      )}
                      <input ref={generationDraftInputRef} type="file" className="hidden" accept=".docx,.pdf,application/msword,application/vnd.openxmlformats-officedocument.wordprocessingml.document,application/pdf" onChange={handleGenerationDraftSelect} />
                    </div>
                  </div>

                  <div className="border-t border-[#e2e8f0] pt-4 mt-4">
                    <h3 className="text-sm font-bold text-[#0f172a] mb-2">关联主合同 <span className="font-normal text-[#64748b]">（辅助材料，可选）</span></h3>
                    <div
                      onDrop={(e) => handleDrop(e, true)}
                      onDragOver={(e) => e.preventDefault()}
                      onClick={() => !mainContractFile && mainContractInputRef.current?.click()}
                      className={`border border-dashed rounded-xl p-4 text-center cursor-pointer transition-all ${
                        mainContractFile ? "border-[#2563eb] bg-[#eff6ff]/10" : "border-[#e2e8f0] bg-[#f8fafc]/30 hover:bg-white"
                      }`}
                    >
                      {mainContractFile ? (
                        <div className="flex items-center justify-between text-left text-sm">
                          <span className="font-semibold text-[#0f172a] truncate max-w-[260px] text-sm">{mainContractFile.name}</span>
                          <button onClick={(e) => { e.stopPropagation(); setMainContractFile(null); }} className="text-[#64748b] hover:text-[#e11d48] text-sm font-semibold">
                            清除
                          </button>
                        </div>
                      ) : (
                        <div className="space-y-1">
                          <p className="text-sm text-[#334155] font-semibold">拖入主合同 Word/PDF</p>
                          <p className="text-sm text-[#64748b]">用于补齐抬头和核对原合同信息，不能单独作为生成要求</p>
                        </div>
                      )}
                      <input ref={mainContractInputRef} type="file" className="hidden" accept=".docx,.pdf,application/msword,application/vnd.openxmlformats-officedocument.wordprocessingml.document,application/pdf" onChange={handleMainContractSelect} />
                    </div>
                  </div>

                  {generationMissingFields.length > 0 && (
                    <Alert className="border-[#fef3c7] bg-[#fffbeb] text-[#92400e]">
                      <AlertDescription className="text-sm leading-relaxed">
                        生成文档仍有待补字段：{generationMissingFields.join("、")}
                      </AlertDescription>
                    </Alert>
                  )}

                  <Button
                    onClick={handleGenerateSupplement}
                    disabled={isGenerating || (!generationRequirement.trim() && !generationDraftFile)}
                    className="w-full h-11 rounded-lg bg-[#2563eb] hover:bg-[#1d4ed8] text-white text-sm font-bold"
                  >
                    {isGenerating ? <Loader2 className="mr-2 size-4 animate-spin" /> : <Sparkles className="mr-2 size-4" />}
                    生成并审核
                  </Button>
                </div>
              )}
            </div>
          )}

          {/* B. 运行中状态进度条面板 */}
          {isRunning && (
            <div className="flex-1 flex flex-col overflow-y-auto p-5 space-y-6">
              <div className="space-y-2">
                <span className="text-sm text-[#2563eb] bg-[#eff6ff] font-bold px-2.5 py-1 rounded-full inline-block">正在并发审查中</span>
                <h2 className="text-[#0f172a] font-bold text-lg leading-snug">AI 正在根据规范实时审计</h2>
                <p className="text-base text-[#64748b]">系统正在执行文本切分，并将并发调用大模型和规则库核对条款。</p>
              </div>

              {isGenerationFlowActive && (
                <div className="rounded-xl border border-[#dbeafe] bg-[#eff6ff]/60 p-3.5 text-sm text-[#1e3a8a] leading-relaxed">
                  {generationStage === "generating"
                    ? "正在生成补充协议，审核尚未开始。"
                    : generatedSupplementFileName
                    ? `补充协议已生成：${generatedSupplementFileName}，正在审核这份生成文档。`
                    : "补充协议已生成，正在进入审核流程。"}
                </div>
              )}

              <div>
                <div className="mb-2 flex items-center justify-between text-sm font-bold">
                  <span className="text-[#64748b]">整体审核流程</span>
                  <span className="text-[#2563eb]">{Math.round(auditProgress)}%</span>
                </div>
                <Progress value={auditProgress} className="h-2 bg-[#f1f5f9] text-[#2563eb]" />
              </div>

              <div className="space-y-2.5 flex-1 overflow-y-auto pr-1">
                {progressStepsState.map((step) => {
                  const isActive = step.status === "active";
                  const isCompleted = step.status === "completed";
                  const isError = step.status === "error";

                  return (
                    <div
                      key={step.id}
                      className={`flex items-center gap-3.5 rounded-xl border p-3.5 transition-all ${
                        isActive 
                          ? "border-[#eff6ff] bg-[#eff6ff]/30 shadow-sm" 
                          : isCompleted 
                          ? "border-[#ecfdf5] bg-[#ecfdf5]/10" 
                          : isError 
                          ? "border-[#fff1f2] bg-[#fff1f2]/10" 
                          : "border-transparent opacity-50"
                      }`}
                    >
                      <div className={`flex size-8 shrink-0 items-center justify-center rounded-lg text-xs font-bold ${
                        isActive 
                          ? "bg-[#2563eb] text-white animate-pulse" 
                          : isCompleted 
                          ? "bg-[#10b981] text-white" 
                          : isError 
                          ? "bg-[#e11d48] text-white" 
                          : "bg-[#f1f5f9] text-[#64748b]"
                      }`}>
                        {isActive ? <Loader2 className="size-4 animate-spin" /> : isCompleted ? "✓" : step.icon}
                      </div>
                      <div className="min-w-0">
                        <p className="font-bold text-base text-[#0f172a] leading-none">{step.title}</p>
                        <p className={`text-sm mt-1 truncate ${
                          isActive ? "text-[#2563eb] font-semibold" : isCompleted ? "text-[#10b981]" : isError ? "text-[#e11d48]" : "text-[#64748b]"
                        }`}>{step.detail}</p>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          {/* C. 结果状态审计列表面板 */}
          {isFinished && (
            <div className="flex-1 flex flex-col min-h-0">
              <Tabs value={activeResultTab} onValueChange={setActiveResultTab} className="flex-1 flex flex-col min-h-0">
                {renderReviewPrepBar()}

                <TabsList className="flex items-center justify-start rounded-xl bg-[#f1f5f9] p-1 border border-[#e2e8f0] mx-4 my-3 h-11 shrink-0 gap-1 !w-auto max-w-[calc(100%-2rem)] overflow-x-auto overflow-y-hidden [scrollbar-width:none] [-ms-overflow-style:none] [&::-webkit-scrollbar]:hidden">
                  <TabsTrigger 
                    value="blanks" 
                    className="text-sm font-bold py-1.5 px-3 rounded-lg transition-all text-[#64748b] data-[state=active]:bg-white data-[state=active]:text-[#2563eb] data-[state=active]:shadow-sm focus:outline-none focus:ring-0 focus-visible:ring-0 cursor-pointer whitespace-nowrap flex-none min-w-fit"
                  >
                    空白项
                  </TabsTrigger>
                  <TabsTrigger 
                    value="risks" 
                    className="text-sm font-bold py-1.5 px-3 rounded-lg transition-all text-[#64748b] data-[state=active]:bg-white data-[state=active]:text-[#2563eb] data-[state=active]:shadow-sm focus:outline-none focus:ring-0 focus-visible:ring-0 cursor-pointer whitespace-nowrap flex-none min-w-fit"
                  >
                    警告风险
                  </TabsTrigger>
                  <TabsTrigger 
                    value="company" 
                    className="text-sm font-bold py-1.5 px-3 rounded-lg transition-all text-[#64748b] data-[state=active]:bg-white data-[state=active]:text-[#2563eb] data-[state=active]:shadow-sm focus:outline-none focus:ring-0 focus-visible:ring-0 cursor-pointer whitespace-nowrap flex-none min-w-fit"
                  >
                    主体核验
                  </TabsTrigger>
                  <TabsTrigger 
                    value="header" 
                    className="text-sm font-bold py-1.5 px-3 rounded-lg transition-all text-[#64748b] data-[state=active]:bg-white data-[state=active]:text-[#2563eb] data-[state=active]:shadow-sm focus:outline-none focus:ring-0 focus-visible:ring-0 cursor-pointer whitespace-nowrap flex-none min-w-fit"
                  >
                    抬头对比
                  </TabsTrigger>
                  <TabsTrigger 
                    value="summary" 
                    className="text-sm font-bold py-1.5 px-3 rounded-lg transition-all text-[#64748b] data-[state=active]:bg-white data-[state=active]:text-[#2563eb] data-[state=active]:shadow-sm focus:outline-none focus:ring-0 focus-visible:ring-0 cursor-pointer whitespace-nowrap flex-none min-w-fit"
                  >
                    终审意见
                  </TabsTrigger>
                </TabsList>

                <div className="flex-1 min-h-0 overflow-y-auto p-4 scrollbar-thin">
                  
                  {/* 1. 空白待填列表 */}
                  <TabsContent value="blanks" className="mt-0 space-y-3">
                    {blanks.length === 0 ? (
                      <div className="text-center py-10 bg-[#ecfdf5] border border-[#d1fae5] rounded-xl p-6">
                        <CheckCircle2 className="mx-auto size-9 text-[#10b981] mb-2" />
                        <p className="font-semibold text-[#0f172a] text-base">所有空白项目已填写完毕！</p>
                        <p className="text-sm text-[#64748b] mt-1 leading-normal">检测到待签署文件格式规整且数据齐全。</p>
                      </div>
                    ) : (
                      blanks.map((blank, index) => {
                        const issue: ReviewIssue = {
                          id: getBlankIssueId(index),
                          category: "blank",
                          title: blank.description,
                          description: `位置：${getBlankLocationText(blank)}`,
                          location: blank.location
                        };
                        const ignored = Boolean(ignoredItems[issue.id]);

                        return (
                          <div key={index} className={`rounded-xl border p-3.5 space-y-3 transition-all ${
                            ignored
                              ? "border-[#e2e8f0] bg-[#f8fafc]/70 opacity-85"
                              : "border-[#fecdd3] bg-[#fff1f2]/60 hover:bg-[#fff1f2]"
                          }`}>
                            <div className="flex items-start gap-2">
                              <AlertCircle className={`mt-0.5 size-4 shrink-0 ${ignored ? "text-[#94a3b8]" : "text-[#e11d48]"}`} />
                              <div className="flex-1 min-w-0">
                                <div className="flex items-start justify-between gap-2">
                                  <p className="font-semibold text-[#0f172a] text-sm leading-normal break-words">{blank.description}</p>
                                  {ignored && (
                                    <Badge variant="outline" className="border-[#e2e8f0] bg-white text-[#64748b] text-[10px] shrink-0">
                                      已忽略
                                    </Badge>
                                  )}
                                </div>
                                {blank.location && (
                                  <span className="mt-1 text-sm text-[#64748b] font-medium block">
                                    位置：{getBlankLocationText(blank)}
                                  </span>
                                )}
                              </div>
                            </div>
                            {renderIssueDecisionControls(issue, () => jumpToBlankLocation(blank), "定位此空白处")}
                          </div>
                        );
                      })
                    )}
                  </TabsContent>

                  {/* 2. 条款风险列表 */}
                  <TabsContent value="risks" className="mt-0 space-y-3">
                    {getMergedRisks().length === 0 ? (
                      <div className="text-center py-10 bg-[#ecfdf5] border border-[#d1fae5] rounded-xl p-6">
                        <CheckCircle2 className="mx-auto size-9 text-[#10b981] mb-2" />
                        <p className="font-semibold text-[#0f172a] text-base">条款完美通过！</p>
                        <p className="text-sm text-[#64748b] mt-1">未检测到任何偏袒或违背园区利益的风险点。</p>
                      </div>
                    ) : (
                      getMergedRisks().map((risk) => {
                        const isHigh = risk.level === "高";
                        const suggestionMeta = getRiskSuggestionMeta(risk);
                        const canReplaceRisk = Boolean(risk.location) && Boolean(risk.replacementText);
                        const replacementDraft = getRiskReplacementDraft(risk);
                        const issue: ReviewIssue = {
                          id: risk.id,
                          category: "risk",
                          title: risk.title,
                          description: risk.description,
                          level: risk.level,
                          suggestion: risk.suggestion,
                          location: risk.location
                        };
                        const ignored = Boolean(ignoredItems[issue.id]);

                        return (
                          <div key={risk.id} className={`rounded-xl border p-3.5 space-y-2.5 transition-all ${
                            ignored
                              ? "border-[#e2e8f0] bg-[#f8fafc]/70 opacity-85"
                              : isHigh 
                              ? "border-[#fef3c7] bg-[#fffbeb]/90 hover:bg-[#fffbeb]" 
                              : "border-[#e2e8f0] bg-[#f8fafc]/50 hover:bg-[#f8fafc]"
                          }`}>
                            <div className="flex items-center justify-between">
                              <Badge className={`text-sm font-bold px-2 py-0.5 rounded border-none shadow-none ${
                                isHigh ? "bg-[#f59e0b] text-white" : "bg-[#64748b]/20 text-[#334155]"
                              }`}>
                                {risk.level}风险
                              </Badge>
                              <span className="text-sm text-[#64748b] font-medium">{risk.type === "ai" ? "🤖 AI分析" : "⚖️ 规章核算"}</span>
                            </div>

                            <div>
                              <h4 className="font-bold text-base text-[#0f172a] leading-snug">{risk.title}</h4>
                              <p className="mt-1 text-sm text-[#334155] leading-normal">{risk.description}</p>
                            </div>

                            {risk.suggestion && !canReplaceRisk && (
                              <div className={`rounded-lg border px-3 py-2 text-sm leading-relaxed ${suggestionMeta.boxClass}`}>
                                <div className={`mb-1 font-bold ${suggestionMeta.titleClass}`}>
                                  {suggestionMeta.icon} {suggestionMeta.title}
                                </div>
                                <div className="whitespace-pre-wrap">{risk.suggestion}</div>
                              </div>
                            )}

                            {risk.approvers && (
                              <div className="space-y-1.5">
                                <div className="text-sm font-bold text-[#1e48aa]">👥 添加审核人</div>
                                <div className="rounded-lg bg-[#f8fafc] px-3 py-2 text-sm leading-relaxed text-[#334155] whitespace-pre-wrap">
                                  {risk.approvers}
                                </div>
                              </div>
                            )}


                            {canReplaceRisk && (
                              <div className="space-y-2">
                                <div className="flex items-center justify-between gap-2">
                                  <div className="text-sm font-bold text-[#1e48aa]">💡 修改建议</div>
                                  <span className="text-xs text-[#64748b]">{risk.type === "ai" ? "AI 建议文本，可编辑" : "规则参考文本，可编辑"}</span>
                                </div>
                                <textarea
                                  value={replacementDraft}
                                  onChange={(event) => setRiskReplacementDrafts(prev => ({
                                    ...prev,
                                    [risk.id]: event.target.value
                                  }))}
                                  className="w-full min-h-[116px] rounded-lg border border-[#dbeafe] bg-white px-3 py-2 text-sm leading-relaxed text-[#334155] outline-none focus:border-[#2563eb] focus:ring-2 focus:ring-[#bfdbfe]/60 resize-y shadow-none"
                                />
                                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                                  <Button
                                    variant="outline"
                                    size="sm"
                                    onClick={() => jumpToRiskLocation(risk.location)}
                                    className="bg-white border-[#e2e8f0] text-sm h-9 text-[#475569] hover:bg-[#f8fafc] hover:text-[#0f172a]"
                                  >
                                    定位该条款段落
                                  </Button>
                                  <Button
                                    size="sm"
                                    onClick={() => handleApplyRiskReplacement(risk)}
                                    disabled={applyingRiskReplacementId === risk.id || !replacementDraft.trim()}
                                    className="bg-[#2563eb] hover:bg-[#1d4ed8] text-white text-sm h-9 font-semibold"
                                  >
                                    {applyingRiskReplacementId === risk.id ? "替换中..." : "替换定位段落"}
                                  </Button>
                                </div>
                              </div>
                            )}

                            {renderIssueDecisionControls(
                              issue,
                              risk.location && !canReplaceRisk ? () => jumpToRiskLocation(risk.location) : undefined,
                              "定位该条款段落"
                            )}
                          </div>
                        );
                      })
                    )}
                  </TabsContent>

                  {/* 3. 主体工商验证 */}
                  <TabsContent value="company" className="mt-0 space-y-3">
                    {companyValidation?.skipped ? (
                      <div className="text-center py-10 text-[#64748b] bg-[#f8fafc] border border-[#e2e8f0] rounded-md">
                        <Building2 className="mx-auto size-9 text-[#e2e8f0] mb-2" />
                        <p className="font-semibold text-[#0f172a] text-base">工商验证已跳过</p>
                      </div>
                    ) : getCompanyResults().length === 0 ? (
                      <div className="text-center py-10 text-[#64748b] bg-[#f8fafc] border border-[#e2e8f0] rounded-md">
                        <Building2 className="mx-auto size-9 text-[#e2e8f0] mb-2" />
                        <p className="font-semibold text-[#0f172a] text-base">未提取到工商签约主体</p>
                      </div>
                    ) : (
                      <div className="space-y-3">
                        <div className="grid grid-cols-4 gap-2 text-center bg-[#f8fafc] p-2 rounded-lg border border-[#e2e8f0]">
                          <div>
                            <div className="text-lg font-bold text-[#10b981]">{getCompanySummary().passed}</div>
                            <div className="text-sm text-[#64748b]">一致</div>
                          </div>
                          <div>
                            <div className="text-lg font-bold text-[#e11d48]">{getCompanySummary().failed}</div>
                            <div className="text-sm text-[#64748b]">不符</div>
                          </div>
                          <div>
                            <div className="text-lg font-bold text-[#f59e0b]">{getCompanySummary().warning}</div>
                            <div className="text-sm text-[#64748b]">警示</div>
                          </div>
                          <div>
                            <div className="text-lg font-bold text-[#b91c1c]">{getCompanySummary().dishonest}</div>
                            <div className="text-sm text-[#64748b]">失信</div>
                          </div>
                        </div>

                        {getCompanyResults().map((comp: any, idx: number) => {
                          const isPass = comp.status === "pass";
                          const isWarning = comp.status === "warning";
                          const isSkip = comp.skip || comp.status === "skipped";
                          const dishonestCheck = comp.dishonest_check;
                          const dishonestHit = dishonestCheck?.status === "hit";
                          const issue: ReviewIssue = {
                            id: getCompanyIssueId(idx),
                            category: "company",
                            title: comp.contract_name || "未知主体",
                            description: dishonestHit ? `命中失信被执行人记录 ${dishonestCheck.total || 0} 条` : comp.reason || comp.suggestion || "主体核验存在异常或警示。",
                            level: dishonestHit ? "高" : isWarning ? "警示" : isSkip ? "跳过" : "异常",
                            suggestion: comp.suggestion
                          };
                          const ignored = Boolean(ignoredItems[issue.id]);

                          return (
                            <div
                              key={idx}
                              className={`rounded-xl border px-4 py-3 space-y-3 ${
                                ignored
                                  ? "border-[#e2e8f0] bg-[#f8fafc]/70 opacity-85"
                                  : dishonestHit
                                  ? "border-[#fecdd3] bg-[#fff7f7]"
                                  : isPass
                                  ? "border-[#d1fae5] bg-white"
                                  : isWarning
                                  ? "border-[#fef3c7] bg-[#fffbeb]/35"
                                  : isSkip
                                  ? "border-[#e2e8f0] bg-[#f8fafc]/30"
                                  : "border-[#fecdd3] bg-[#fff1f2]/30"
                              }`}
                            >
                              <div className="flex items-start justify-between gap-3">
                                <div className="min-w-0">
                                  <div className="font-bold text-sm text-[#0f172a] truncate max-w-[320px]">{comp.contract_name || "未知主体"}</div>
                                  {comp.official_name && (
                                    <div className="mt-1 text-sm text-[#475569] leading-normal">
                                      <span className="text-[#64748b]">登记名称：</span>
                                      <span className="font-semibold text-[#0f172a]">{comp.official_name}</span>
                                    </div>
                                  )}
                                </div>
                                <Badge variant={isPass && !dishonestHit ? "outline" : isWarning ? "secondary" : "destructive"} className="text-[10px] rounded-full border-none shadow-none px-2 py-0.5 shrink-0">
                                  {dishonestHit ? "失信命中" : isPass ? "一致" : isWarning ? "警示" : isSkip ? "跳过" : "异常"}
                                </Badge>
                              </div>

                              <div className="flex flex-wrap gap-2 text-xs">
                                <span className={`rounded-full px-2 py-1 font-semibold ${
                                  isPass && !dishonestHit ? "bg-[#ecfdf5] text-[#047857]" : "bg-[#fff1f2] text-[#be123c]"
                                }`}>
                                  工商核验：{isPass && !dishonestHit ? "基本一致" : isWarning ? "需复核" : isSkip ? "已跳过" : "异常"}
                                </span>
                                {dishonestCheck && !isSkip && (
                                  <span className={`rounded-full px-2 py-1 font-semibold ${
                                    dishonestHit
                                      ? "bg-[#fee2e2] text-[#b91c1c]"
                                      : dishonestCheck.status === "warning"
                                      ? "bg-[#fef3c7] text-[#92400e]"
                                      : "bg-[#ecfdf5] text-[#047857]"
                                  }`}>
                                    失信核验：{dishonestHit ? `命中 ${dishonestCheck.total || 0} 条` : dishonestCheck.status === "warning" ? "未完成" : "未命中"}
                                  </span>
                                )}
                              </div>

                              {comp.reason && (
                                <p className="text-sm text-[#64748b] leading-normal">{comp.reason}</p>
                              )}

                              {dishonestHit && dishonestCheck.items?.length > 0 && (
                                <div className="rounded-lg border border-[#fecdd3] bg-white p-2 text-sm text-[#991b1b] leading-relaxed space-y-1.5">
                                  {dishonestCheck.items.slice(0, 2).map((item: any, itemIdx: number) => (
                                    <div key={itemIdx}>
                                      <div className="font-semibold">{item.casecode || "未披露案号"} · {item.courtname || "未披露法院"}</div>
                                      <div className="text-xs text-[#b45309]">{item.performance || "履行情况未披露"}{item.disrupttypename ? `｜${item.disrupttypename}` : ""}</div>
                                    </div>
                                  ))}
                                </div>
                              )}

                              {dishonestCheck?.status === "warning" && !isSkip && (
                                <p className="text-sm text-[#92400e] leading-normal">{dishonestCheck.reason}</p>
                              )}

                              {comp.suggestion && (
                                <div className={`rounded-lg px-3 py-2 text-sm leading-relaxed ${
                                  dishonestHit
                                    ? "bg-[#fff1f2] text-[#991b1b]"
                                    : "bg-[#f8fafc] text-[#475569]"
                                }`}>
                                  核验建议：{comp.suggestion}
                                </div>
                              )}

                              {!isPass && renderIssueDecisionControls(issue)}
                            </div>
                          );
                        })}
                      </div>
                    )}
                  </TabsContent>

                  {/* 4. 抬头对比结果 */}
                  <TabsContent value="header" className="mt-0 space-y-3">
                    {getHeaderComparisonItems().length === 0 ? (
                      <div className="text-center py-10 text-[#64748b] bg-[#f8fafc] border border-[#e2e8f0] rounded-md p-6">
                        <FileText className="mx-auto size-9 text-[#e2e8f0] mb-2" />
                        <p className="font-semibold text-[#0f172a] text-base">未关联任何主合同</p>
                      </div>
                    ) : (
                      <div className="space-y-3">
                        {getHeaderComparisonItems().map((item: any, idx: number) => {
                          const issue: ReviewIssue = {
                            id: getHeaderIssueId(idx),
                            category: "header",
                            title: item.field_name || "抬头字段不一致",
                            description: `补充协议：${item.supplement_value || "缺省"}；主合同：${item.main_value || "缺省"}`,
                            level: "不符",
                            suggestion: item.suggestion
                          };
                          const ignored = Boolean(ignoredItems[issue.id]);

                          return (
                            <div key={idx} className={`rounded-xl border p-3.5 space-y-2 ${
                              ignored
                                ? "border-[#e2e8f0] bg-[#f8fafc]/70 opacity-85"
                                : item.matched ? "border-[#d1fae5] bg-[#ecfdf5]/40" : "border-[#fecdd3] bg-[#fff1f2]/30"
                            }`}>
                              <div className="flex items-center justify-between">
                                <span className="font-bold text-sm text-[#0f172a]">{item.field_name}</span>
                                <Badge variant={item.matched ? "outline" : "destructive"} className="text-[10px] rounded-full border-none shadow-none">
                                  {item.matched ? "✓ 一致" : ignored ? "已忽略" : "❌ 不符"}
                                </Badge>
                              </div>

                              <div className="grid grid-cols-2 gap-2 text-sm leading-relaxed">
                                <div className="bg-white p-2 rounded-lg border border-[#e2e8f0]">
                                  <p className="text-[#64748b] text-xs mb-0.5">补充协议</p>
                                  <p className="font-bold text-[#334155] break-all">{item.supplement_value || "缺省"}</p>
                                </div>
                                <div className="bg-white p-2 rounded-lg border border-[#e2e8f0]">
                                  <p className="text-[#64748b] text-xs mb-0.5">主合同</p>
                                  <p className="font-bold text-[#334155] break-all">{item.main_value || "缺省"}</p>
                                </div>
                              </div>

                              {!item.matched && item.suggestion && (
                                <p className="text-sm text-[#e11d48] font-semibold bg-[#fff1f2] p-1.5 rounded-lg mt-1">整改方案：{item.suggestion}</p>
                              )}

                              {!item.matched && renderIssueDecisionControls(issue)}
                            </div>
                          );
                        })}
                      </div>
                    )}
                  </TabsContent>

                  {/* 5. 终审意见 */}
                  <TabsContent value="summary" className="mt-0 space-y-3">
                    <div className="rounded-xl border border-[#e2e8f0] bg-white p-4 space-y-3">
                      <div className="flex items-start justify-between gap-3">
                        <div className="min-w-0">
                          <div className="flex items-center gap-1.5 text-[#2563eb]">
                            <Sparkles className="size-4" />
                            <h4 className="font-bold text-base">终审意见</h4>
                          </div>
                          <p className="mt-1 text-sm text-[#64748b] leading-relaxed">
                            {finalReviewGeneratedAt ? `生成时间：${finalReviewGeneratedAt}` : "请先在上方生成终审意见。"}
                          </p>
                        </div>
                        {finalReviewText && (
                          <Button
                            variant="outline"
                            size="sm"
                            onClick={handleGenerateFinalReview}
                            disabled={isGeneratingFinalReview}
                            className="h-8 border-[#e2e8f0] bg-white text-xs text-[#334155] hover:bg-[#f8fafc] shrink-0"
                          >
                            {isGeneratingFinalReview && <Loader2 className="mr-1.5 size-3 animate-spin" />}
                            重新生成
                          </Button>
                        )}
                      </div>
                      {isFinalReviewOutdated && (
                        <div className="rounded-lg border border-[#fef3c7] bg-[#fffbeb] px-3 py-2 text-sm text-[#92400e] leading-relaxed">
                          忽略状态已变化，当前终审意见可能过期，请重新生成。
                        </div>
                      )}

                      <div className="rounded-lg border border-[#eff6ff] bg-[#eff6ff]/20 p-3 text-[#334155] text-sm leading-relaxed whitespace-pre-wrap font-normal min-h-[180px]">
                        {isGeneratingFinalReview
                          ? "大模型正在根据原始审核报告和当前纳入终审的问题重新生成意见..."
                          : finalReviewText || "请点击“生成终审意见”，系统将根据当前纳入终审的问题重新生成可沟通的最终结论。"}
                      </div>
                    </div>
                  </TabsContent>
                </div>
              </Tabs>
            </div>
          )}
        </div>

        {/* 右栏：沉浸式“评审书桌”合同渲染区 */}
        <div className="flex-1 flex flex-col items-center justify-start min-h-0 w-full mt-4 md:mt-0">
          
          {/* A. 准备阶段：全画幅拖拽上传桌面 */}
          {isIdle && (
            <div className="w-full max-w-[1000px] flex-1 flex flex-col justify-between items-center p-4 md:p-6 bg-white border border-[#e2e8f0] rounded-lg shadow-[0_0_5px_rgba(191,191,191,0.61)] min-h-[420px] md:min-h-[500px]">
              {/* 头部空状态说明 */}
              <div className="w-full text-center border-b border-[#e2e8f0] pb-6">
                <span className="text-sm text-[#2563eb] bg-[#eff6ff] font-bold px-2.5 py-0.5 rounded-full inline-block mb-2">准备就绪</span>
                <h3 className="font-semibold text-xl text-[#1e48aa]">请上传需要审核的合同文本</h3>
                <p className="text-base text-[#64748b] mt-1.5">可在左侧选定模板大类，然后将需要审计的 Word / PDF 文件直接拖入下方书桌</p>
              </div>

              {/* 黄金拖拽落舱 */}
              <div 
                onDrop={(e) => {
                  e.preventDefault();
                  if (!isReviewUploadDisabled) {
                    handleDrop(e, false);
                  }
                }}
                onDragOver={(e) => e.preventDefault()}
                onClick={() => {
                  if (!isReviewUploadDisabled) {
                    fileInputRef.current?.click();
                  }
                }}
                aria-disabled={isReviewUploadDisabled}
                className={`w-full flex-1 max-w-[680px] border-2 border-dashed transition-all rounded-lg flex flex-col items-center justify-center py-10 md:py-12 px-4 md:px-8 mt-6 md:mt-8 mb-4 md:mb-6 group ${
                  isReviewUploadDisabled
                    ? "border-[#cbd5e1] bg-[#f1f5f9]/70 cursor-not-allowed"
                    : "border-[#e2e8f0] hover:border-[#2563eb] hover:bg-[#f8fafc]/50 cursor-pointer"
                }`}
              >
                <Upload className={`size-10 transition-all mb-3.5 ${
                  isReviewUploadDisabled
                    ? "text-[#94a3b8]"
                    : "text-[#64748b]/40 group-hover:text-[#2563eb] group-hover:scale-105"
                }`} />
                <p className="font-semibold text-lg text-[#1e48aa]">
                  {isReviewUploadDisabled ? "生成模式下无需上传审核合同" : "将文件拖入此区域，或点击浏览本地文件"}
                </p>
                <p className="text-base text-[#64748b] mt-1.5 text-center leading-normal max-w-md">
                  {isReviewUploadDisabled
                    ? "请在左侧填写生成要求，按需关联主合同或草稿；生成完成后系统会自动进入审核。"
                    : "支持 Word (.docx)、PDF，大小限制 10MB 以内。上传后将全自动在后台运行扫描。"}
                </p>
                <input ref={fileInputRef} type="file" className="hidden" accept=".docx,.pdf,application/msword,application/vnd.openxmlformats-officedocument.wordprocessingml.document,application/pdf" onChange={handleFileSelect} disabled={isReviewUploadDisabled} />
              </div>

              <div className="w-full border-t border-[#e2e8f0] pt-4.5 text-center">
                <p className="text-xs text-[#64748b] font-medium tracking-wide">联东产业园专用合同智能审核系统底盘 · 由数智化大模型团队支持</p>
              </div>
            </div>
          )}

          {/* B. 运行阶段：纸张骨架呼吸扫描屏 */}
          {isRunning && (
            <div className="w-full max-w-[1000px] flex-1 bg-white border border-[#e2e8f0] rounded-xl shadow-[0_4px_12px_rgba(15,23,42,0.12)] p-6 md:p-8 flex flex-col justify-start relative overflow-hidden min-h-[450px] md:min-h-[550px]">
              {/* 极光激光扫描线 */}
              <div className="absolute left-0 right-0 h-1 bg-gradient-to-r from-transparent via-[#2563eb] to-transparent shadow-[0_0_10px_#2563eb,0_0_20px_#3b82f6] animate-laser-scan z-10"></div>
              
              {/* 模拟文档标题 */}
              <div className="flex justify-between items-center border-b border-[#e2e8f0] pb-6 mb-8 shrink-0">
                <div className="flex items-center gap-2">
                  <Loader2 className="size-4 animate-spin text-[#2563eb]" />
                  <span className="text-sm font-bold text-[#0f172a] truncate max-w-[240px]">{uploadedFile?.name || "合同文档"}</span>
                </div>
                <span className="text-xs text-[#2563eb] font-bold bg-[#eff6ff] px-2.5 py-0.5 rounded-full animate-pulse shrink-0">
                  AI 智能合同扫描审计中...
                </span>
              </div>

              {/* 模拟文档主体内容排版 */}
              <div className="flex-1 space-y-8 opacity-65 select-none animate-pulse-soft">
                {/* 第一段 */}
                <div className="space-y-3">
                  <div className="w-1/3 h-5 bg-[#f1f5f9] rounded-sm"></div>
                  <div className="w-full h-3.5 bg-[#f1f5f9] rounded-sm"></div>
                  <div className="w-full h-3.5 bg-[#f1f5f9] rounded-sm"></div>
                  <div className="w-4/5 h-3.5 bg-[#f1f5f9] rounded-sm"></div>
                </div>

                {/* 第二段 - 模拟表格 */}
                <div className="space-y-2.5">
                  <div className="w-1/4 h-4 bg-[#f1f5f9] rounded-sm"></div>
                  <div className="border border-[#e2e8f0] rounded-sm overflow-hidden">
                    <div className="grid grid-cols-4 bg-[#f8fafc] border-b border-[#e2e8f0] h-8 items-center px-3">
                      <div className="w-12 h-3 bg-[#e2e8f0] rounded-sm"></div>
                      <div className="w-16 h-3 bg-[#e2e8f0] rounded-sm"></div>
                      <div className="w-14 h-3 bg-[#e2e8f0] rounded-sm"></div>
                      <div className="w-10 h-3 bg-[#e2e8f0] rounded-sm"></div>
                    </div>
                    <div className="grid grid-cols-4 border-b border-[#e2e8f0] h-8 items-center px-3">
                      <div className="w-14 h-2.5 bg-[#f1f5f9] rounded-sm"></div>
                      <div className="w-10 h-2.5 bg-[#f1f5f9] rounded-sm"></div>
                      <div className="w-16 h-2.5 bg-[#f1f5f9] rounded-sm"></div>
                      <div className="w-12 h-2.5 bg-[#f1f5f9] rounded-sm"></div>
                    </div>
                    <div className="grid grid-cols-4 h-8 items-center px-3">
                      <div className="w-10 h-2.5 bg-[#f1f5f9] rounded-sm"></div>
                      <div className="w-12 h-2.5 bg-[#f1f5f9] rounded-sm"></div>
                      <div className="w-14 h-2.5 bg-[#f1f5f9] rounded-sm"></div>
                      <div className="w-8 h-2.5 bg-[#f1f5f9] rounded-sm"></div>
                    </div>
                  </div>
                </div>

                {/* 第三段 */}
                <div className="space-y-3">
                  <div className="w-1/5 h-4.5 bg-[#f1f5f9] rounded-sm"></div>
                  <div className="w-full h-3.5 bg-[#f1f5f9] rounded-sm"></div>
                  <div className="w-11/12 h-3.5 bg-[#f1f5f9] rounded-sm"></div>
                </div>

                {/* 底部印章处模拟 */}
                <div className="pt-8 flex justify-between">
                  <div className="space-y-2">
                    <div className="w-24 h-3 bg-[#f1f5f9] rounded-sm"></div>
                    <div className="w-32 h-3 bg-[#f1f5f9] rounded-sm"></div>
                  </div>
                  <div className="space-y-2 mr-12 relative">
                    <div className="w-24 h-3 bg-[#f1f5f9] rounded-sm"></div>
                    <div className="w-32 h-3 bg-[#f1f5f9] rounded-sm"></div>
                    {/* 模拟红色公章 */}
                    <div className="absolute -top-3 -right-6 size-12 rounded-full border-2 border-red-500/20 flex items-center justify-center rotate-12">
                      <div className="size-8 rounded-full border border-dashed border-red-500/10"></div>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* C. 结果阶段：高度还原 A4 纸张预览与协同画布 */}
          {isFinished && (
            <div className="w-full max-w-[1000px] flex-1 flex flex-col min-h-[500px] md:min-h-0 bg-white border border-[#e2e8f0] rounded-xl shadow-[0_4px_12px_rgba(15,23,42,0.12)] overflow-hidden">
              {/* 纸张顶部控制台 */}
              <div className="bg-[#f8fafc] border-b border-[#e2e8f0] px-4 md:px-6 py-3 flex flex-col sm:flex-row gap-2 sm:gap-0 justify-between sm:items-center shrink-0">
                <div className="min-w-0">
                  <div className="text-sm font-bold text-[#0f172a] truncate max-w-[200px] sm:max-w-[400px] flex items-center gap-1.5">
                    <span className="w-1.5 h-3 bg-[#2563eb] rounded-sm shrink-0"></span>
                    {uploadedFile?.name}
                  </div>
                  <p className="text-xs text-[#64748b] mt-0.5 leading-relaxed">
                    {canEdit ? "本文档可直接双击文本行原地编辑" : "当前格式仅支持只读审查"}
                    {shouldShowRuleCategoryMeta && (
                      <span className="ml-2 text-[#475569]">
                        规则分类：{ruleCategoryMetaTitle}（{ruleCategoryMetaMethod}{ruleCategoryMetaConfidence}{ruleCategoryMetaReason}）
                      </span>
                    )}
                  </p>
                </div>
                <div className="flex flex-nowrap gap-2 shrink-0">
                  {canEdit && (
                    <Button variant="outline" size="sm" onClick={handleReaudit} className="border-[#e2e8f0] bg-white text-sm h-9 min-w-[98px] text-[#334155] font-semibold hover:bg-[#f8fafc] flex-row flex-nowrap whitespace-nowrap">
                      <RefreshCw className="mr-1 size-3" />
                      <span className="whitespace-nowrap">重新扫描</span>
                    </Button>
                  )}
                  {canEdit && (
                    <Button size="sm" onClick={handleDownload} className="bg-[#2563eb] hover:bg-[#1d4ed8] text-white text-sm h-9 min-w-[112px] font-semibold shadow-sm flex-row flex-nowrap whitespace-nowrap">
                      <Download className="mr-1 size-3" />
                      <span className="whitespace-nowrap">导出 Word</span>
                    </Button>
                  )}
                </div>
              </div>

              {/* 真实纸张排版包裹器 */}
              <div className="flex-1 overflow-y-auto p-3 md:p-6 bg-[#f1f5f9] w-full scrollbar-thin">
                {isLoadingPreview ? (
                  <div className="min-h-[400px] flex flex-col items-center justify-center text-sm text-[#64748b] gap-2.5">
                    <Loader2 className="size-5 animate-spin text-[#2563eb]" />
                    正在拉取并重新格式化文档结构...
                  </div>
                ) : previewHtml ? (
                  <div 
                    ref={previewRef}
                    className="document-preview bg-white mx-auto shadow-[0_0_5px_rgba(191,191,191,0.61)] border border-[#e2e8f0] rounded-lg p-4 md:p-8 w-full max-w-full md:max-w-[760px] min-h-[450px] md:min-h-[550px] text-[#334155] leading-relaxed text-sm select-text"
                    dangerouslySetInnerHTML={{ __html: previewHtml }}
                  />
                ) : (
                  <div className="min-h-[400px] flex flex-col items-center justify-center p-8 text-center text-[#64748b]">
                    <FileText className="size-10 text-[#e2e8f0] mb-3" />
                    <h4 className="font-semibold text-base text-[#1e48aa]">暂无文档预览</h4>
                    <p className="text-sm text-[#64748b] max-w-sm mt-1">
                      此文件格式暂不支持生成富文本预览。您可直接阅读左侧各维度的审查报告。
                    </p>
                  </div>
                )}
              </div>
            </div>
          )}
        </div>
      </main>
    </div>
  );
}
