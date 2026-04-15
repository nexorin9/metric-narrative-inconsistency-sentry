# 上报指标「数字正常叙述异常」SPC 检测系统

## 项目概述

metric-narrative-inconsistency-sentry 是一款面向医院纪检监察室的核查工具，用于检测卫健委上报指标中「数字在基线内但文本叙述异常」的反常模式。

### 核心问题

医院向卫健委上报敏感指标（感染率、危急值通报率、处方合格率等）时，存在一种隐蔽的异常：
- **数值本身正常**（在 EWMA 控制图基线内）
- **但文本叙述与数值矛盾**（如"显著下降"实际数值上升）

这类「数字正常叙述异常」的问题，传统 SPC 控制图无法发现，因为数值确实在统计控制限内。

### 解决方案

本系统通过以下模块实现检测：
1. **数据模拟层**：生成医院近 8 个季度的敏感指标时序数据 + 对应文本叙述
2. **EWMA 基线引擎**：用历史数据训练基线，判断当前数值是否在基线内
3. **文本-数值矛盾规则引擎**：检测 5 类叙述与数值的矛盾模式
4. **CLI 彩色告警报告**：终端输出可疑指标清单
5. **HTML 可视化看板**：交互式展示 EWMA 控制图和矛盾清单

## 技术架构

```
┌─────────────────────────────────────────────────────────┐
│                    CLI 入口 (Python + Node.js)          │
├─────────────────────────────────────────────────────────┤
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐ │
│  │data_simulator│  │  ewma_engine  │  │contradiction │ │
│  │   数据模拟器  │  │  EWMA基线引擎 │  │_engine 矛盾  │ │
│  └──────────────┘  └──────────────┘  └──────────────┘ │
│                            │                            │
│                     ┌──────┴──────┐                     │
│                     │report_gen   │                     │
│                     │  报告生成器  │                     │
│                     └─────────────┘                     │
├─────────────────────────────────────────────────────────┤
│  输出：CLI 彩色报告 + HTML 可视化看板                    │
└─────────────────────────────────────────────────────────┘
```

## 技术栈

- **Python**：核心引擎（数据模拟、EWMA 计算、矛盾检测、报告生成）
- **TypeScript/Node.js**：CLI 彩色输出和 HTML 可视化
- **Chart.js**：EWMA 控制图可视化
- **Jinja2**：HTML 模板渲染

## 支持的指标类型

| 指标ID | 指标名称 | 单位 | 正常范围 |
|--------|----------|------|----------|
| infection_rate | 感染率 | % | 0-5% |
| critical_value_report | 危急值通报率 | % | 95-100% |
| prescription_pass | 处方合格率 | % | 90-100% |
| unplanned_reoperation | 非计划再手术率 | % | 0-3% |
| vte_prevention | VTE预防率 | % | 80-100% |
| pressure_ulcer | 院内压疮发生率 | % | 0-2% |

## 支持的矛盾检测规则

| 规则ID | 矛盾描述 | 严重程度 |
|--------|----------|----------|
| 1 | 「0例」但历史非零趋势 | 5分 |
| 2 | 「显著下降」但数值上升 | 4分 |
| 3 | 「与上季度持平」但变化 > 5% | 4分 |
| 4 | 「持续稳定」但标准差超标 | 3分 |
| 5 | 数值正常但文本提及「异常波动」 | 2分 |

## 安装

### 环境要求

- Python 3.8+
- Node.js 18+
- npm 或 yarn

### 安装步骤

```bash
# 克隆项目
git clone <repository-url>
cd metric-narrative-inconsistency-sentry

# 安装 Python 依赖
python3 -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt

# 安装 Node.js 依赖
npm install

# 编译 TypeScript
npm run build
```

## 快速开始

运行演示脚本，一键体验完整流程：

```bash
# Linux/macOS
bash run_examples.sh

# Windows (Git Bash 或 WSL)
bash run_examples.sh
```

演示脚本会自动：
1. 生成 8 个季度模拟数据（含 30% 矛盾植入）
2. 运行 Python CLI 分析
3. 生成 HTML 可视化报告

## 使用方法

### 1. 生成模拟数据（可选）

如果还没有数据，运行数据模拟器生成测试数据：

```bash
python -m src.data_simulator --seasons=8 --contradiction-rate=0.3
```

参数说明：
- `--seasons`: 生成的季度数量（默认: 8）
- `--contradiction-rate`: 矛盾数据植入比例 0.0-1.0（默认: 0.3）

### 2. 运行分析

**Python CLI：**

```bash
# 基本分析
python -m src.cli analyze --data-dir=data

# 指定 EWMA 参数
python -m src.cli analyze --lambda=0.2 --baseline-seasons=4

# 只显示高严重程度的矛盾（阈值4-5）
python -m src.cli analyze --severity-threshold=4

# 输出 JSON 格式结果
python -m src.cli analyze --output-json

# 使用自定义规则配置
python -m src.cli analyze --rules-config=data/contradiction_rules.yaml

# 查看完整帮助
python -m src.cli analyze --help
```

**Node.js CLI：**

```bash
# 基本分析
node dist/index.js analyze --data=data

# 指定参数
node dist/index.js analyze --lambda=0.2 --baseline-seasons=4 --severity-threshold=4

# 查看帮助
node dist/index.js analyze --help
```

### 3. 生成 HTML 报告

**Python CLI：**

```bash
python -m src.cli report --data-dir=data --output-dir=report_output

# 使用自定义模板
python -m src.cli report --template=templates/dashboard.html.j2 --output-dir=report_output

# 查看帮助
python -m src.cli report --help
```

**Node.js CLI：**

```bash
node dist/index.js report --data=data --output=report_output

# 查看帮助
node dist/index.js report --help
```

### 参数说明

#### analyze 子命令参数

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `--data-dir` | 数据目录路径 | `data` |
| `--lambda` | EWMA 平滑系数（0.1-0.5），越小对历史越敏感 | `0.3` |
| `--baseline-seasons` | 用于训练基线的历史季度数 | `6` |
| `--severity-threshold` | 严重程度阈值（1-5），只显示 >= 此值的矛盾 | `1` |
| `--output-json` | 在终端输出完整 JSON 格式结果 | `False` |
| `--rules-config` | 矛盾检测规则配置文件路径（YAML） | 内置规则 |

#### report 子命令参数

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `--data-dir` | 包含 ewma_results.json 和 contradictions.json 的目录 | `data` |
| `--template` | HTML 模板文件路径 | `templates/dashboard.html.j2` |
| `--output-dir` | HTML 报告输出目录 | `report_output` |

### 4. 配置文件示例

查看示例配置文件：

```bash
# 指标配置示例
cat data/examples/metrics_config.example.yaml

# 矛盾规则配置示例
cat data/examples/contradiction_rules.example.yaml
```

自定义配置：

```bash
# 复制示例配置
cp data/examples/metrics_config.example.yaml data/metrics_config.yaml
cp data/examples/contradiction_rules.example.yaml data/contradiction_rules.yaml

# 编辑配置
vim data/metrics_config.yaml
vim data/contradiction_rules.yaml
```

## 目录结构

```
metric-narrative-inconsistency-sentry/
├── .gitignore
├── buymeacoffee.png
├── README.md
├── requirements.txt
├── package.json
├── pyproject.toml
├── run_examples.sh              # 演示脚本
├── data/
│   ├── metrics_config.yaml      # 指标配置
│   ├── contradiction_rules.yaml  # 矛盾检测规则配置
│   ├── metric_data.json         # 生成的指标数据（运行时）
│   ├── narrative_data.json       # 生成的叙述数据（运行时）
│   ├── ewma_results.json        # EWMA 分析结果（运行时）
│   ├── contradictions.json       # 矛盾检测结果（运行时）
│   └── examples/
│       ├── metrics_config.example.yaml      # 指标配置示例
│       └── contradiction_rules.example.yaml  # 规则配置示例
├── templates/
│   └── dashboard.html.j2        # HTML 报告 Jinja2 模板
├── src/
│   ├── __init__.py
│   ├── data_simulator.py        # 数据模拟器
│   ├── ewma_engine.py           # EWMA 控制图引擎
│   ├── contradiction_engine.py   # 矛盾检测规则引擎
│   ├── report_generator.py       # HTML 报告生成器
│   ├── cli.py                   # Python CLI 入口
│   └── validators.py            # 数据校验模块
└── dist/
    └── (编译后的 Node.js 文件)
```

## 配置说明

完整配置示例请参考 `data/examples/` 目录下的文件。

### 指标配置 (data/metrics_config.yaml)

每个指标包含以下字段：

```yaml
metrics:
  - id: infection_rate           # 指标唯一标识
    name: 院内感染率             # 显示名称
    unit: "%"                    # 单位
    normal_range: [0.5, 2.0]    # 正常波动范围
    target: 1.0                  # 目标值
    fluctuation_coeff: 0.3       # 波动系数（用于数据模拟）
    description: "医院感染发生率"  # 描述
```

### 矛盾规则配置 (data/contradiction_rules.yaml)

每条规则包含：

```yaml
rules:
  - id: 1                        # 规则ID
    name: ZERO_VS_HISTORY        # 规则名称
    description: 「0 例」但历史非零趋势  # 规则描述
    trigger_keywords: ["0例"]    # 触发关键词
    value_threshold: 0.001       # 数值阈值
    severity_score: 5            # 严重程度评分（1-5）
```

### 环境变量（可选）

创建 `.env` 文件配置环境变量（参考 `.env.example`）：

```bash
# 复制示例配置
cp .env.example .env

# 编辑配置
vim .env
```

#### 环境变量说明

| 变量名 | 说明 | 默认值 |
|--------|------|--------|
| `LOG_LEVEL` | 日志级别 (DEBUG, INFO, WARNING, ERROR, CRITICAL) | `INFO` |
| `DATA_DIR` | 数据目录 | `data` |
| `REPORT_OUTPUT_DIR` | 报告输出目录 | `report_output` |
| `API_PORT` | API 服务器端口 | `8000` |
| `LAMBDA` | EWMA 平滑系数（0.1-0.5），越小对历史越敏感 | `0.3` |
| `BASELINE_SEASONS` | 用于训练基线的历史季度数 | `6` |
| `SEVERITY_THRESHOLD` | 严重程度阈值（1-5），只显示 >= 此值的矛盾 | `1` |
| `RULES_CONFIG` | 矛盾检测规则配置文件路径（YAML） | 内置规则 |
| `CONFIG` | 指标配置文件路径（YAML） | 内置配置 |
| `VERBOSE` | 是否启用详细日志 (true/false) | `false` |
| `WEBHOOK_URL` | Webhook 告警推送 URL（可选） | - |
| `MULTI_HOSPITAL` | 多医院模式 (true/false) | `false` |

## 开发

### 运行测试

```bash
# Python 测试
pytest

# Node.js 测试
npm test

# 集成测试
bash tests/test_integration.sh
```

### 代码格式

```bash
# Python (ruff)
ruff check src/

# Node.js
npm run lint
```

## Web API

本系统提供 FastAPI Web API 服务，方便集成到医院现有系统。

### 启动 API 服务器

```bash
# 使用 Python 直接启动
python -m src.api_server --host=0.0.0.0 --port=8000

# 或通过 CLI 启动
python -m src.cli api --host=0.0.0.0 --port=8000
```

启动后可访问 Swagger 文档：`http://localhost:8000/docs`

### API 端点说明

#### 健康检查

```
GET /health
```

返回服务状态和基本信息。

**响应示例：**
```json
{
  "status": "healthy",
  "version": "1.0.0",
  "timestamp": "2026-04-16T10:30:00",
  "reports_count": 5
}
```

#### 运行分析

```
POST /analyze
```

上传指标数据和叙述文本，返回 EWMA 控制图分析和矛盾检测结果。

**请求体（JSON）：**
```json
{
  "metric_data": { /* 指标时序数据 */ },
  "narrative_data": { /* 叙述文本数据 */ },
  "lambda_": 0.3,
  "baseline_seasons": 6,
  "rules_config": null,
  "config": null
}
```

**响应示例：**
```json
{
  "analysis_id": "a1b2c3d4",
  "ewma_results": { /* EWMA 分析结果 */ },
  "contradictions": { /* 矛盾检测结果 */ },
  "summary": {
    "total_metrics": 6,
    "total_contradictions": 19,
    "metrics_with_contradictions": 6,
    "baseline_hit_rate": 0.25,
    "lambda": 0.3,
    "baseline_seasons": 6
  }
}
```

#### 生成报告

```
POST /report
```

上传 EWMA 分析结果和矛盾检测结果，生成交互式 HTML 报告。

**表单参数：**
- `ewma_results`：EWMA 分析结果 JSON 文件
- `contradictions`：矛盾检测结果 JSON 文件
- `output_dir`：报告输出目录（默认: report_output）

**响应示例：**
```json
{
  "report_id": "20260416-103000",
  "report_path": "report_output/metric-report-20260416-103000.html",
  "report_url": "/report/20260416-103000",
  "created_at": "2026-04-16T10:30:00"
}
```

#### 获取报告

```
GET /report/{report_id}
```

根据报告 ID 返回对应的 HTML 报告文件。

#### 列出所有报告

```
GET /reports
```

返回所有已生成的报告列表。

### API 错误处理

API 使用标准 HTTP 状态码：

| 状态码 | 说明 |
|--------|------|
| 200 | 请求成功 |
| 400 | 请求参数错误或数据校验失败 |
| 404 | 报告不存在 |
| 500 | 服务器内部错误 |

**错误响应示例：**
```json
{
  "detail": {
    "error": "指标数据校验失败",
    "errors": [
      {"field": "metrics[0].value", "message": "数值类型错误", "value": "abc"}
    ],
    "warnings": []
  }
}
```

## 常见问题

**Q: 矛盾检测结果是确定的吗？**
A: 不是。本系统输出的是「可疑矛盾清单」，供人工复核。最终判断和责任归属由纪检监察室确定。

**Q: 支持导入真实 HIS 数据吗？**
A: 支持 CSV/Excel 格式导入，使用 `--input-format` 参数指定格式。

**Q: 如何调整矛盾检测的敏感度？**
A: 使用 `--severity-threshold` 参数，设置只显示严重程度 >= 该阈值的矛盾。

**Q: 多医院数据如何处理？**
A: 使用 `--hospitals` 参数生成多医院数据，各医院独立计算基线和矛盾检测，HTML 看板支持 Tab 切换查看各医院数据。

**Q: EWMA 参数如何选择？**
A: 可使用 `--auto-tune` 参数让系统自动遍历最优参数组合（lambda 0.1-0.5，基线季度数 4-7），输出最优参数到 `data/optimal_params.json`。

**Q: 数据回放模式有什么用途？**
A: 使用 `--replay` 参数可按时间线逐条演示数据分析和矛盾告警，适合向领导汇报或培训演示。

**Q: 支持哪些数据格式？**
A: 支持 JSON（默认）、CSV 和 Excel 格式导入。使用 `--input-format` 参数指定格式。

**Q: 如何在 Docker 环境中运行？**
A: 使用 `docker-compose up` 启动完整服务（Python + Node.js + API 服务 + 数据卷），详细配置见 `docker-compose.yml`。

---

## 支持作者

如果您觉得这个项目对您有帮助，欢迎打赏支持！
Wechat:gdgdmp
![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| 币种 | 地址 |
|------|------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
