---
name: DocAudit
description: Internal AI-assisted contract review workspace for Liando legal and business development teams.
colors:
  action-blue: "#2563eb"
  action-blue-hover: "#1d4ed8"
  action-blue-soft: "#eff6ff"
  slate-ink: "#0f172a"
  slate-text: "#334155"
  slate-muted: "#64748b"
  slate-line: "#e2e8f0"
  slate-panel: "#f8fafc"
  paper: "#ffffff"
  blank-rose: "#e11d48"
  blank-rose-soft: "#fff1f2"
  risk-amber: "#f59e0b"
  risk-amber-soft: "#fffbeb"
  pass-emerald: "#10b981"
  pass-emerald-soft: "#ecfdf5"
typography:
  display:
    fontFamily: "ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif"
    fontSize: "1.5rem"
    fontWeight: 700
    lineHeight: 1.25
    letterSpacing: "0"
  headline:
    fontFamily: "ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif"
    fontSize: "1.125rem"
    fontWeight: 600
    lineHeight: 1.5
    letterSpacing: "0"
  title:
    fontFamily: "ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif"
    fontSize: "0.875rem"
    fontWeight: 600
    lineHeight: 1.375
    letterSpacing: "0"
  body:
    fontFamily: "ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif"
    fontSize: "0.875rem"
    fontWeight: 400
    lineHeight: 1.625
    letterSpacing: "0"
  label:
    fontFamily: "ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif"
    fontSize: "0.75rem"
    fontWeight: 600
    lineHeight: 1.35
    letterSpacing: "0"
rounded:
  xs: "4px"
  sm: "6px"
  md: "8px"
  lg: "12px"
spacing:
  xs: "4px"
  sm: "8px"
  md: "12px"
  lg: "16px"
  xl: "24px"
  xxl: "32px"
components:
  button-primary:
    backgroundColor: "{colors.action-blue}"
    textColor: "{colors.paper}"
    rounded: "{rounded.md}"
    padding: "8px 16px"
    height: "36px"
  button-primary-hover:
    backgroundColor: "{colors.action-blue-hover}"
    textColor: "{colors.paper}"
    rounded: "{rounded.md}"
    padding: "8px 16px"
    height: "36px"
  button-secondary:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.slate-text}"
    rounded: "{rounded.md}"
    padding: "8px 16px"
    height: "36px"
  result-card:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.slate-text}"
    rounded: "{rounded.lg}"
    padding: "16px"
  tab:
    backgroundColor: "{colors.slate-panel}"
    textColor: "{colors.slate-muted}"
    rounded: "{rounded.xs}"
    padding: "0 12px"
    height: "44px"
---

# Design System: DocAudit

## 1. Overview

**Creative North Star: "The Review Desk"**

DocAudit should feel like a clear, well-lit review desk for contract work: the document is central, the evidence is close, and the next action is never hidden. The interface is modern because it reduces friction, not because it decorates AI output. Its job is to help legal and business development users find blank items and clause risks, locate them in the contract, revise them, and move on.

The visual system is restrained: cool neutral surfaces, one reliable action blue, and semantic colors reserved for review states. It rejects chatbot-centered layouts, marketing hero treatment, decorative color, and toy-like AI styling. It should be dense enough for real work while still giving the user enough air to compare a problem list against the contract preview.

**Key Characteristics:**

- Task-first workspace with the contract preview and issue list as the primary surface.
- Restrained color with blue for action, rose for blanks or high-risk failures, amber for clause risk, and emerald for pass or completion.
- Familiar product UI patterns: steps, tabs, panels, progress, upload zones, buttons, chips, and inline document highlighting.
- AI output is structured, brief, and tied to exact contract locations.
- Responsive behavior serves the workflow: desktop is split view, laptop is compact split view, mobile stacks review results before document preview.

## 2. Colors

The palette is a restrained office palette: cool slate neutrals carry the interface, blue marks action and active progress, and semantic tones mark review outcomes.

### Primary

- **Process Blue**: Use for primary actions, active steps, progress, selected states, and AI summary accents. It should stay rare enough that a blue element always means "continue, selected, or currently processing."
- **Process Blue Soft**: Use as a low-chroma background for active progress rows, AI summary containers, and selected tool states.

### Secondary

- **Blank Rose**: Use for missing required information, high-risk blanks, failed checks, destructive warnings, and unsupported-file notices.
- **Risk Amber**: Use for clause risks, comparison warnings, incomplete values, and items that need review but are not blocking.
- **Pass Emerald**: Use for completed steps, verified companies, no-risk empty states, saved edits, and successful completion.

### Neutral

- **Slate Ink**: Primary headings and dense labels.
- **Slate Text**: Body text, result descriptions, and table values.
- **Slate Muted**: Help text, metadata, file sizes, timestamps, and secondary labels.
- **Slate Line**: Borders, dividers, inactive tab separators, upload-zone outlines.
- **Slate Panel**: App background, toolbar bands, inactive step rows, and document canvas surrounds.
- **Paper**: Main cards, document preview pages, upload surfaces, and editable content.

### Named Rules

**The One Action Color Rule.** Blue is reserved for action, selection, and active progress. Do not use blue as decoration.

**The Semantic Color Rule.** Rose, amber, and emerald must always communicate state. Do not use them for branding, icons without status meaning, or decorative accents.

**The Contract First Rule.** Backgrounds must remain quiet enough that contract text and highlighted locations are the highest-contrast reading surface.

## 3. Typography

**Display Font:** System sans stack with platform fallbacks.
**Body Font:** System sans stack with platform fallbacks.
**Label/Mono Font:** Use the same system sans for labels. Use monospace only for technical IDs, API paths, or debug output.

**Character:** The typography is compact, plain, and workmanlike. It should feel like a reliable office tool, not a brand campaign or legal PDF.

### Hierarchy

- **Display** (700, 1.5rem, 1.25): Page-level product title only. Avoid hero-scale headings.
- **Headline** (600, 1.125rem, 1.5): Panel headers such as "智能分析明细" and "在线协同编辑预览".
- **Title** (600, 0.875rem, 1.375): Result titles, upload labels, step names, and card headings.
- **Body** (400, 0.875rem, 1.625): Contract-adjacent explanations, risk descriptions, and empty-state copy. Cap prose at 65 to 75 characters where possible, but allow dense contract excerpts and tables to run wider.
- **Label** (600, 0.75rem, 1.35): Metadata, chips, tabs, progress detail, risk badges, and field labels.

### Named Rules

**The No Display Drama Rule.** Do not use oversized marketing headings, decorative type, or display fonts. This product starts in the task.

**The Scan First Rule.** Result titles, risk levels, and locations must be scannable before the user reads the full explanation.

## 4. Elevation

DocAudit uses a hybrid of tonal layering and low elevation. Most surfaces are separated by borders and background contrast. Shadows are allowed only for major work panels, hover feedback, and the document preview page, where a small lift helps the preview read as paper.

### Shadow Vocabulary

- **Panel Rest** (`box-shadow: 0 1px 2px rgb(15 23 42 / 0.06)`): Main cards and persistent panels.
- **Panel Hover** (`box-shadow: 0 4px 10px rgb(15 23 42 / 0.08)`): Clickable result rows and cards on hover.
- **Document Page** (`box-shadow: 0 4px 12px rgb(15 23 42 / 0.12)`): The editable document preview surface only.

### Named Rules

**The Flat Until Useful Rule.** Surfaces are flat at rest. Elevation appears when it clarifies clickability, active work, or document paper.

**The Border Before Shadow Rule.** Use `Slate Line` borders first. If a component needs a heavy shadow to be understood, the structure is wrong.

## 5. Components

### Buttons

- **Shape:** Gently squared product controls (8px radius).
- **Primary:** Process Blue background, Paper text, medium weight, 36px default height, icon plus label when the action is concrete.
- **Hover / Focus:** Darken to Process Blue Hover. Use a clear focus ring, not a glow. Keep transitions around 150 to 200ms.
- **Secondary / Ghost / Tertiary:** Paper or transparent background, Slate Text, Slate Line border where needed. Use for back, re-audit, remove file, and secondary document actions.

### Chips

- **Style:** Compact labels with 4px to 6px radius. Risk chips use semantic color plus text, for example "高风险", never color alone.
- **State:** Selected filters should combine stronger text, background tint, and an active indicator. Counts should be small, stable circles or pills that do not shift tab widths.

### Cards / Containers

- **Corner Style:** 12px radius for work panels and result rows, 8px radius for nested fields or suggestion boxes.
- **Background:** Paper for primary work surfaces, Slate Panel for inactive or surrounding regions, semantic soft backgrounds for result severity.
- **Shadow Strategy:** Use Panel Rest for main surfaces and Panel Hover only on clickable result items.
- **Border:** Use Slate Line or low-chroma semantic borders. Never use thick side-stripe borders.
- **Internal Padding:** 16px for result rows, 24px for panel content, 32px for upload and empty states.

### Inputs / Fields

- **Style:** Paper background, Slate Line border, 8px radius, 36px to 40px height for controls.
- **Focus:** Process Blue border or ring with no layout shift.
- **Error / Disabled:** Rose text and soft rose background for errors, muted slate for disabled states. Keep disabled text readable.

### Navigation

- **Style, typography, default/hover/active states, mobile treatment.** Use predictable step navigation and result tabs. Tabs should be compact, text-first, and stable in width. On mobile, stack the upload flow and result panes vertically; keep "空白项" and "条款风险" reachable before secondary checks.

### Signature Component: Issue-to-Document Locator

The issue list and document preview are the core product pair. Every blank item or risk row should expose a direct location action. Clicking it scrolls the preview, focuses the paragraph or table cell, and applies a temporary highlight that is visible in office lighting. Location copy should be explicit, for example "第 4 段" or "表格第 2 行，第 3 列".

### Signature Component: Audit Progress Stream

Progress rows should show step name, state, and short detail. Active uses Process Blue, completed uses Pass Emerald, failed uses Blank Rose, and pending uses muted slate. Avoid theatrical AI loading language. The user needs to know what is running and whether it is stuck.

## 6. Do's and Don'ts

### Do:

- **Do** prioritize "空白项" and "条款风险" in the result hierarchy.
- **Do** make every issue row actionable with a clear location affordance.
- **Do** use Process Blue only for primary actions, active progress, and selected states.
- **Do** pair semantic color with text labels such as "高风险", "警告", "通过", and "不一致".
- **Do** keep the contract preview visually calmer than the issue highlights.
- **Do** use familiar product patterns: upload zones, tabs, progress rows, split panes, inline editing, and clear buttons.
- **Do** keep motion minimal and tied to state: loading, focus, save, progress, scroll-to-location, and highlight.

### Don't:

- **Don't** make the interface colorful or decorative with too many competing colors.
- **Don't** make it chatbot-centered or place every action around a conversation box.
- **Don't** make it look like a marketing website with oversized hero copy, large promotional images, or sales language.
- **Don't** crowd every screen with buttons and information. Dense is acceptable; clutter is not.
- **Don't** make it feel old, gray, heavy, or oppressive like a dated legal system.
- **Don't** make it feel lightweight or toy-like. Contract review needs credibility.
- **Don't** use gradient text, decorative glassmorphism, thick side-stripe borders, or generic AI SaaS hero-metric patterns.
- **Don't** rely on color alone to communicate risk, status, or priority.
