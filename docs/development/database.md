# 数据库引入决策分析

**制定时间**: 2026-06-01
**问题**: 是否要引入数据库？用什么数据库？

---

## 📊 当前存储现状

### 现有数据存储方式

| 数据类型 | 存储方式 | 问题 |
|---------|---------|------|
| 审核结果 | 临时文件（temp/） | 无历史记录 |
| 规则配置 | JSON文件（rules/） | 可用，但需手动编辑 |
| 配置信息 | .env 文件 | 可用 |
| 用户数据 | ❌ 无 | 无法追踪 |
| 反馈数据 | ❌ 无 | 无法收集 |

### 问题分析

**当前痛点**：
1. ❌ 无法查看历史审核记录
2. ❌ 无法统计使用数据
3. ❌ 无法收集用户反馈
4. ❌ 无法做用户管理

**接下来的需求**：
1. ✅ 效果验证：需要存储人工标注和AI结果
2. ✅ 内部试点：需要统计使用数据
3. ✅ 持续优化：需要收集漏报反馈
4. ✅ 演示汇报：需要数据看板

---

## 🤔 是否需要数据库？

### 需要数据库的理由 ✅

| 理由 | 重要性 | 说明 |
|------|--------|------|
| 审核历史 | ⭐⭐⭐⭐ | 试点时需要回溯、统计 |
| 用户反馈 | ⭐⭐⭐⭐⭐ | 持续优化的核心数据 |
| 使用统计 | ⭐⭐⭐⭐ | 向sponsor展示效果 |
| 人工标注 | ⭐⭐⭐⭐ | 效果验证的基准数据 |
| 用户管理 | ⭐⭐⭐ | 后续多园区部署需要 |

### 可以继续用文件的理由 ❌

| 理由 | 问题 |
|------|------|
| 简单，无需额外依赖 | 数据量大时性能差 |
| 易于备份和迁移 | 查询和统计困难 |
| 开发快速 | 并写入可能有问题 |
| 学习成本低 | 关系查询困难 |

---

## 🎯 决策建议

### 建议：**引入轻量级数据库 SQLite**

**为什么是 SQLite？**

| 优势 | 说明 |
|------|------|
| ✅ 零配置 | 无需安装数据库服务 |
| ✅ 单文件 | 一个 .db 文件存储所有数据 |
| ✅ 易备份 | 复制文件即可备份 |
| ✅ SQL 支持 | 可以用 SQL 查询和统计 |
| ✅ Python 原生支持 | 无需额外依赖 |
| ✅ 并发安全 | 支持多进程读，单进程写 |

**不适合的情况**：
- ❌ 需要高并发写入（内部试点阶段不会）
- ❌ 需要分布式部署（内部试点阶段不会）
- ❌ 需要复杂事务（当前需求简单）

**何时升级到 MySQL/PostgreSQL？**
- 部署到多个园区，需要远程访问
- 并发用户超过 100
- 需要分布式部署

---

## 📋 数据库设计（SQLite）

### 表结构设计

```sql
-- 1. 审核记录表
CREATE TABLE audit_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    filename TEXT NOT NULL,           -- 文件名
    file_size INTEGER,                -- 文件大小
    stance TEXT NOT NULL,             -- 立场：联东方/相对方/中立
    rule_category TEXT,               -- 规则分类
    result_json TEXT,                 -- 审核结果（JSON）
    duration REAL,                    -- 处理时长（秒）
    status TEXT,                      -- 状态：success/failed
    error_msg TEXT,                   -- 错误信息
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    user_id TEXT,                     -- 用户标识（可选）
    ip_address TEXT                   -- IP地址（可选）
);

-- 2. 人工标注表
CREATE TABLE human_annotations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    record_id INTEGER,                -- 关联的审核记录ID
    annotator TEXT NOT NULL,          -- 标注人
    clause_location TEXT,             -- 条款位置
    risk_type TEXT NOT NULL,          -- 风险类型
    risk_level TEXT NOT NULL,         -- 风险等级：high/medium/low
    risk_reason TEXT,                 -- 风险原因
    stance TEXT NOT NULL,             -- 立场
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (record_id) REFERENCES audit_records(id)
);

-- 3. 用户反馈表（漏报）
CREATE TABLE user_feedback (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    record_id INTEGER NOT NULL,       -- 关联的审核记录ID
    feedback_type TEXT NOT NULL,      -- 反馈类型：missed_risk/false_positive
    clause_location TEXT,             -- 条款位置
    risk_type TEXT,                   -- 风险类型
    risk_description TEXT,            -- 风险描述
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    user_id TEXT,                     -- 用户标识
    FOREIGN KEY (record_id) REFERENCES audit_records(id)
);

-- 4. 用户表（简单版）
CREATE TABLE users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,    -- 用户名
    role TEXT DEFAULT 'user',         -- 角色：admin/user
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    last_active DATETIME
);

-- 5. 使用统计表（预聚合）
CREATE TABLE usage_stats (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date DATE NOT NULL UNIQUE,       -- 日期
    audit_count INTEGER DEFAULT 0,    -- 审核数量
    unique_users INTEGER DEFAULT 0,   -- 活跃用户数
    avg_duration REAL,                -- 平均处理时长
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- 索引
CREATE INDEX idx_audit_created ON audit_records(created_at);
CREATE INDEX idx_audit_user ON audit_records(user_id);
CREATE INDEX idx_feedback_record ON user_feedback(record_id);
CREATE INDEX idx_annotation_record ON human_annotations(record_id);
```

### 数据关系

```
users (用户)
  │
  └─→ audit_records (审核记录)
        │
        ├─→ human_annotations (人工标注)
        └─→ user_feedback (用户反馈)
```

---

## 🛠️ 实现方案

### 方案一：快速集成（推荐）

**使用 SQLAlchemy ORM**

```python
# db.py
from sqlalchemy import create_engine, Column, Integer, String, Text, Float, DateTime, ForeignKey
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, relationship
from datetime import datetime

Base = declarative_base()

class AuditRecord(Base):
    __tablename__ = 'audit_records'

    id = Column(Integer, primary_key=True, autoincrement=True)
    filename = Column(String, nullable=False)
    file_size = Column(Integer)
    stance = Column(String, nullable=False)
    rule_category = Column(String)
    result_json = Column(Text)
    duration = Column(Float)
    status = Column(String)
    error_msg = Column(String)
    created_at = Column(DateTime, default=datetime.now)
    user_id = Column(String)
    ip_address = Column(String)

    annotations = relationship("HumanAnnotation", back_populates="audit_record")
    feedbacks = relationship("UserFeedback", back_populates="audit_record")

class HumanAnnotation(Base):
    __tablename__ = 'human_annotations'
    # ... (见上面表结构)
    audit_record = relationship("AuditRecord", back_populates="annotations")

# 数据库初始化
DATABASE_URL = "sqlite:///docaudit.db"
engine = create_engine(DATABASE_URL, echo=False)
SessionLocal = sessionmaker(bind=engine)
Base.metadata.create_all(engine)
```

**优点**：
- 代码结构清晰
- 易于维护和扩展
- 类型安全

---

### 方案二：极简实现（最快）

**直接用 sqlite3**

```python
# db.py
import sqlite3
import json
from datetime import datetime

DB_PATH = "docaudit.db"

def init_db():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    # 执行上面的 CREATE TABLE 语句
    conn.commit()
    conn.close()

def save_audit_record(filename, stance, result_json, duration, ...):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO audit_records
        (filename, stance, result_json, duration, created_at)
        VALUES (?, ?, ?, ?, ?)
    """, (filename, stance, json.dumps(result_json), duration, datetime.now()))
    conn.commit()
    record_id = cursor.lastrowid
    conn.close()
    return record_id
```

**优点**：
- 无需额外依赖
- 代码简单直接
- 性能好

---

## ⚖️ 方案对比

| 方案 | 优点 | 缺点 | 适用场景 |
|------|------|------|---------|
| **继续用文件** | 零依赖 | 无法查询统计 | 仅用于存储临时数据 |
| **SQLite + sqlite3** | 简单、无依赖 | 代码稍显冗长 | 快速实现、小规模 |
| **SQLite + SQLAlchemy** | 代码优雅、易维护 | 多一个依赖 | 规模化、长期维护 |
| **MySQL/PostgreSQL** | 功能强大、支持远程 | 部署复杂、需要服务器 | 多园区部署 |

---

## 🎯 决策建议

### 当前阶段（效果验证 + 内部试点）

**推荐：SQLite + sqlite3 直接操作**

**理由**：
1. ✅ 零额外依赖（Python 内置）
2. ✅ 单文件，易于备份和迁移
3. ✅ 开发快速，1-2天完成基础功能
4. ✅ 支持所有当前需求
5. ✅ 后期可无缝迁移到 SQLAlchemy 或 MySQL

### 实现优先级

| 优先级 | 任务 | 预计时间 |
|--------|------|---------|
| P0 | 创建数据库和表结构 | 0.5天 |
| P0 | 审核记录保存 | 0.5天 |
| P0 | 人工标注保存 | 0.5天 |
| P1 | 用户反馈保存 | 0.5天 |
| P1 | 简单查询统计 | 0.5天 |
| P2 | 数据看板页面 | 1天 |

---

## 📅 实现计划

### Day 1: 数据库基础
- [ ] 创建 db.py
- [ ] 实现数据库初始化
- [ ] 创建所有表

### Day 2: 核心功能
- [ ] 审核记录保存（在 main.py 集成）
- [ ] 人工标注保存（提供导入功能）
- [ ] 基础查询功能

### Day 3: 扩展功能
- [ ] 用户反馈保存
- [ ] 使用统计功能
- [ ] 简单的数据看板

---

## 💡 快速启动代码

```python
# db.py - 最小实现
import sqlite3
import json
from datetime import datetime
from typing import Optional, List, Dict

DB_PATH = "docaudit.db"

def init_db():
    """初始化数据库"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    # 审核记录表
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS audit_records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            filename TEXT NOT NULL,
            stance TEXT NOT NULL,
            result_json TEXT,
            duration REAL,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    """)

    conn.commit()
    conn.close()

def save_audit(filename: str, stance: str, result: Dict, duration: float) -> int:
    """保存审核记录"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO audit_records (filename, stance, result_json, duration)
        VALUES (?, ?, ?, ?)
    """, (filename, stance, json.dumps(result, ensure_ascii=False), duration))
    conn.commit()
    record_id = cursor.lastrowid
    conn.close()
    return record_id

def get_stats(days: int = 7) -> Dict:
    """获取统计数据"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("""
        SELECT
            COUNT(*) as total,
            AVG(duration) as avg_duration
        FROM audit_records
        WHERE created_at >= datetime('now', '-' || ? || ' days')
    """, (days,))
    row = cursor.fetchone()
    conn.close()
    return {"total": row[0], "avg_duration": row[1]}
```

---

## 🔄 后续迁移路径

**SQLite → MySQL/PostgreSQL**

如果未来需要迁移：
1. SQLAlchemy 方案：只需改 DATABASE_URL
2. sqlite3 方案：重写 db.py（但 SQL 基本不变）

迁移成本不大，现在无需过度设计。

---

## ✅ 决策结论

**现在就引入 SQLite**

**理由**：
1. 支撑接下来的效果验证和内部试点
2. 零配置，单文件，易于管理
3. 后期可无缝升级

**不要做的**：
- ❌ 不要引入 MySQL/PostgreSQL（过度设计）
- ❌ 不要用 ORM（除非你熟悉）
- ❌ 不要过度设计表结构

**要做的**：
- ✅ 用 SQLite + sqlite3 直接操作
- ✅ 先实现核心表（audit_records, human_annotations）
- ✅ 后期按需扩展

---

*决策的核心原则：满足当前需求，不过度设计*
