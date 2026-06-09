# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

合同智能审核系统 (Contract Intelligent Audit System) - An AI-powered contract audit platform supporting template validation, blank detection, risk analysis, and company verification.

### Technology Stack

- **Backend**: FastAPI (Python 3.8+)
- **Frontend**: React (built assets served via FastAPI StaticFiles)
- **AI**: DeepSeek API for contract analysis and blank detection
- **OCR**: Tesseract for image/PDF processing
- **External APIs**: Tianyancha (天眼查) for company information verification

## Development Commands

### Running the Application

```bash
# Development mode (with hot reload)
python run.py

# Or using uvicorn directly
uvicorn app.main:app --host 0.0.0.0 --port 8080 --reload
```

### Docker Deployment

```bash
# Build and start
docker-compose up -d

# View logs
docker-compose logs -f

# Stop
docker-compose down
```

### Testing

```bash
# Run all tests
pytest

# Run specific test directory
pytest tests/unit/
pytest tests/integration/

# Run specific test file
pytest tests/unit/test_blank_api.py
```

### Environment Setup

```bash
# Create virtual environment
python -m venv venv

# Activate (Windows)
venv\Scripts\activate

# Activate (Linux/Mac)
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

## Architecture

### Directory Structure

```
app/
├── main.py                    # FastAPI application entry point, API routes
├── config/
│   └── settings.py            # Environment configuration (API keys, feature flags)
├── core/                      # Core business logic
│   ├── audit_engine.py        # AI-powered contract audit engine
│   ├── blank_detector_v2.py   # Rule + AI hybrid blank detection
│   ├── rules.py               # Rule engine for contract validation
│   └── ai_risk_parser.py     # Parse AI responses into structured risk data
├── services/                  # Business services
│   ├── template_service.py    # Template CRUD operations
│   ├── template_validator.py # Template matching validation
│   ├── document_editor.py    # Document modification and temp file management
│   ├── document_intelligence.py  # Advanced document analysis (caching, quality summary)
│   ├── readable_text_extractor.py  # OCR text extraction from scanned documents
│   ├── supplement_generator.py  # AI-powered supplement agreement generation
│   ├── company_service.py    # Tianyancha company validation
│   └── tianyancha_client.py  # Tianyancha API client
├── parsers/                   # Document parsing utilities
│   ├── document_parser.py     # Contract text extraction
│   ├── header_comparator.py  # Compare headers between main contract and supplement
│   ├── template_differ.py    # Compare template with filled contract
│   └── audit_locations.py    # Attach document location metadata to audit findings
└── models/                    # Data models
```

### Key Design Patterns

**Streaming Audit Flow**: The main audit endpoint (`/api/audit/stream`) uses Server-Sent Events (SSE) to provide real-time progress updates. The audit pipeline executes multiple steps sequentially:

1. Template validation (if template selected)
2. Template difference extraction and audit
3. Blank detection (rule-based + AI filtering)
4. Contract text extraction
5. Header comparison (if main contract uploaded)
6. Company validation (Tianyancha)
7. Rule-based audit
8. Smart contract splitting
9. Concurrent AI chunk analysis (thread pool, max 10 workers)
10. Summary generation

**AI Standpoint Resolution**: The system audits contracts from different perspectives ("联东" for Liandong Group, or "neutral"). The `resolve_standpoint()` function detects if contract parties match the selected standpoint.

**Blank Detection (v2)**: Hybrid approach combining rule-based detection with AI filtering to reduce false positives while maintaining high recall.

### API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/` | GET | Frontend application (React SPA) |
| `/api/templates` | GET | Get template tree (categorized) |
| `/api/audit/stream` | POST | Stream audit progress (SSE) |
| `/api/generate/supplement` | POST | Generate supplement agreement |
| `/api/document/preview` | POST | Get document preview HTML |
| `/api/document/modify` | POST | Apply modifications to document |
| `/api/document/download` | GET | Download modified document |
| `/api/blank/v4/detect` | POST | V4 blank detection endpoint |
| `/api/document/intelligence/extract` | POST | Extract contract header fields from scanned documents |

### Environment Variables

Required in `.env` file:

```bash
DEEPSEEK_API_KEY=your_key_here        # Required for AI audit and blank detection
TIANYANCHA_API_TOKEN=your_token       # Optional: For company validation
ENABLE_COMPANY_VALIDATION=true        # Enable/disable company name validation
SKIP_LIANDONG_VALIDATION=true         # Skip validation for Liandong entities
```

## Rules Configuration

Contract validation rules are stored in `rules/` directory as JSON files:

- `rules/厂房定制类.json` - Factory/Plant customization contracts
- `rules/物业类.json` - Property service contracts
- `rules/保安类.json` - Security service contracts
- `rules/default.json` - Default rules for general contracts

Rules are applied based on `contract_category` parameter or inferred from template path.

## Document Processing Notes

- **Supported formats**: .docx (full support), .pdf (audit only), .jpg/.png (OCR then audit)
- **File size limit**: 20MB for uploads
- **Temp files**: Stored in `temp/` directory with session-based naming
- **Editing**: Only .docx files support online editing and modification

## Important Constants

From `app/main.py`:
- `MAX_AUDIT_FILE_SIZE = 20 * 1024 * 1024`
- `MAX_MAIN_CONTRACT_SIZE = 20 * 1024 * 1024`
- `HEADER_DUPLICATE_RULE_IDS = {"F001", "F006"}` - Risk IDs to filter out when header comparison is active
