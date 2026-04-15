# SPC Detection System for Reported Metrics: "Numeric-Normal Narrative-Anomalous" Patterns

## Project Overview

metric-narrative-inconsistency-sentry is a verification tool for hospital disciplinary inspection offices, designed to detect anomalous patterns where reported health commission metrics show "numerically normal but narratively inconsistent" behavior.

### Core Problem

When hospitals report sensitive metrics (infection rates, critical value reporting rates, prescription compliance rates, etc.) to the health commission, a subtle anomaly exists:
- **The value itself is normal** (within EWMA control chart baseline)
- **But the text narrative contradicts the value** (e.g., "significant decrease" while the actual value increased)

This "numeric-normal narrative-anomalous" issue cannot be detected by traditional SPC control charts, because the values are indeed within statistical control limits.

### Solution

This system implements detection through the following modules:
1. **Data Simulation Layer**: Generates hospital metric time-series data + corresponding text narratives for the past 8 quarters
2. **EWMA Baseline Engine**: Trains baseline using historical data, determines whether current values are within baseline
3. **Text-Numeric Contradiction Rule Engine**: Detects 5 categories of narrative-value contradiction patterns
4. **CLI Color Alert Report**: Terminal outputs a list of suspicious metrics
5. **HTML Visualization Dashboard**: Interactive display of EWMA control charts and contradiction lists

## Technical Architecture

```
┌─────────────────────────────────────────────────────────┐
│                    CLI Entry (Python + Node.js)          │
├─────────────────────────────────────────────────────────┤
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐ │
│  │data_simulator│  │  ewma_engine  │  │contradiction │ │
│  │  Data        │  │  EWMA Baseline│  │_engine       │ │
│  │  Simulator   │  │  Engine       │  │  Contradict. │ │
│  └──────────────┘  └──────────────┘  └──────────────┘ │
│                            │                            │
│                     ┌──────┴──────┐                     │
│                     │report_gen   │                     │
│                     │  Report     │                     │
│                     │  Generator  │                     │
│                     └─────────────┘                     │
├─────────────────────────────────────────────────────────┤
│  Output: CLI Color Report + HTML Visualization Dashboard │
└─────────────────────────────────────────────────────────┘
```

## Tech Stack

- **Python**: Core engine (data simulation, EWMA calculation, contradiction detection, report generation)
- **TypeScript/Node.js**: CLI color output and HTML visualization
- **Chart.js**: EWMA control chart visualization
- **Jinja2**: HTML template rendering

## Supported Metric Types

| Metric ID | Metric Name | Unit | Normal Range |
|-----------|-------------|------|--------------|
| infection_rate | Infection Rate | % | 0-5% |
| critical_value_report | Critical Value Reporting Rate | % | 95-100% |
| prescription_pass | Prescription Compliance Rate | % | 90-100% |
| unplanned_reoperation | Unplanned Reoperation Rate | % | 0-3% |
| vte_prevention | VTE Prevention Rate | % | 80-100% |
| pressure_ulcer | Hospital-Acquired Pressure Ulcer Rate | % | 0-2% |

## Supported Contradiction Detection Rules

| Rule ID | Contradiction Description | Severity |
|---------|--------------------------|----------|
| 1 | "0 cases" but history shows non-zero trend | 5 |
| 2 | "Significant decrease" but value increased | 4 |
| 3 | "Flat compared to last quarter" but change > 5% | 4 |
| 4 | "Consistently stable" but standard deviation exceeds threshold | 3 |
| 5 | Value is normal but text mentions "abnormal fluctuation" | 2 |

## Installation

### Environment Requirements

- Python 3.8+
- Node.js 18+
- npm or yarn

### Installation Steps

```bash
# Clone the project
git clone <repository-url>
cd metric-narrative-inconsistency-sentry

# Install Python dependencies
python3 -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt

# Install Node.js dependencies
npm install

# Compile TypeScript
npm run build
```

## Quick Start

Run the demo script to experience the full workflow with one click:

```bash
# Linux/macOS
bash run_examples.sh

# Windows (Git Bash or WSL)
bash run_examples.sh
```

The demo script automatically:
1. Generates 8 quarters of simulated data (with 30% contradiction injection)
2. Runs Python CLI analysis
3. Generates HTML visualization report

## Usage

### 1. Generate Simulated Data (Optional)

If you don't have data yet, run the data simulator to generate test data:

```bash
python -m src.data_simulator --seasons=8 --contradiction-rate=0.3
```

Parameters:
- `--seasons`: Number of quarters to generate (default: 8)
- `--contradiction-rate`: Contradiction data injection ratio 0.0-1.0 (default: 0.3)

### 2. Run Analysis

**Python CLI:**

```bash
# Basic analysis
python -m src.cli analyze --data-dir=data

# Specify EWMA parameters
python -m src.cli analyze --lambda=0.2 --baseline-seasons=4

# Only show high-severity contradictions (threshold 4-5)
python -m src.cli analyze --severity-threshold=4

# Output JSON format results
python -m src.cli analyze --output-json

# Use custom rules configuration
python -m src.cli analyze --rules-config=data/contradiction_rules.yaml

# View full help
python -m src.cli analyze --help
```

**Node.js CLI:**

```bash
# Basic analysis
node dist/index.js analyze --data=data

# Specify parameters
node dist/index.js analyze --lambda=0.2 --baseline-seasons=4 --severity-threshold=4

# View help
node dist/index.js analyze --help
```

### 3. Generate HTML Report

**Python CLI:**

```bash
python -m src.cli report --data-dir=data --output-dir=report_output

# Use custom template
python -m src.cli report --template=templates/dashboard.html.j2 --output-dir=report_output

# View help
python -m src.cli report --help
```

**Node.js CLI:**

```bash
node dist/index.js report --data=data --output=report_output

# View help
node dist/index.js report --help
```

### Parameter Reference

#### analyze subcommand parameters

| Parameter | Description | Default |
|-----------|-------------|---------|
| `--data-dir` | Data directory path | `data` |
| `--lambda` | EWMA smoothing coefficient (0.1-0.5), smaller = more sensitive to history | `0.3` |
| `--baseline-seasons` | Number of historical quarters for baseline training | `6` |
| `--severity-threshold` | Severity threshold (1-5), only show contradictions >= this value | `1` |
| `--output-json` | Output complete JSON format results to terminal | `False` |
| `--rules-config` | Contradiction detection rules config file path (YAML) | Built-in rules |

#### report subcommand parameters

| Parameter | Description | Default |
|-----------|-------------|---------|
| `--data-dir` | Directory containing ewma_results.json and contradictions.json | `data` |
| `--template` | HTML template file path | `templates/dashboard.html.j2` |
| `--output-dir` | HTML report output directory | `report_output` |

### 4. Configuration File Examples

View example configuration files:

```bash
# Metrics config example
cat data/examples/metrics_config.example.yaml

# Contradiction rules config example
cat data/examples/contradiction_rules.example.yaml
```

Custom configuration:

```bash
# Copy example configs
cp data/examples/metrics_config.example.yaml data/metrics_config.yaml
cp data/examples/contradiction_rules.example.yaml data/contradiction_rules.yaml

# Edit configuration
vim data/metrics_config.yaml
vim data/contradiction_rules.yaml
```

## Directory Structure

```
metric-narrative-inconsistency-sentry/
├── .gitignore
├── buymeacoffee.png
├── README.md
├── README_EN.md
├── requirements.txt
├── package.json
├── pyproject.toml
├── run_examples.sh              # Demo script
├── data/
│   ├── metrics_config.yaml      # Metrics configuration
│   ├── contradiction_rules.yaml  # Contradiction detection rules config
│   ├── metric_data.json         # Generated metric data (runtime)
│   ├── narrative_data.json       # Generated narrative data (runtime)
│   ├── ewma_results.json        # EWMA analysis results (runtime)
│   ├── contradictions.json       # Contradiction detection results (runtime)
│   └── examples/
│       ├── metrics_config.example.yaml      # Metrics config example
│       └── contradiction_rules.example.yaml  # Rules config example
├── templates/
│   └── dashboard.html.j2        # HTML report Jinja2 template
├── src/
│   ├── __init__.py
│   ├── data_simulator.py        # Data simulator
│   ├── ewma_engine.py           # EWMA control chart engine
│   ├── contradiction_engine.py   # Contradiction detection rule engine
│   ├── report_generator.py       # HTML report generator
│   ├── cli.py                   # Python CLI entry
│   └── validators.py            # Data validation module
└── dist/
    └── (Compiled Node.js files)
```

## Configuration Reference

For complete configuration examples, refer to files in `data/examples/`.

### Metrics Configuration (data/metrics_config.yaml)

Each metric contains the following fields:

```yaml
metrics:
  - id: infection_rate           # Unique metric identifier
    name: Hospital Infection Rate  # Display name
    unit: "%"                    # Unit
    normal_range: [0.5, 2.0]    # Normal fluctuation range
    target: 1.0                  # Target value
    fluctuation_coeff: 0.3       # Fluctuation coefficient (for data simulation)
    description: "Hospital infection incidence rate"  # Description
```

### Contradiction Rules Configuration (data/contradiction_rules.yaml)

Each rule contains:

```yaml
rules:
  - id: 1                        # Rule ID
    name: ZERO_VS_HISTORY        # Rule name
    description: "0 cases" but history shows non-zero trend  # Rule description
    trigger_keywords: ["0例"]    # Trigger keywords
    value_threshold: 0.001       # Value threshold
    severity_score: 5            # Severity score (1-5)
```

### Environment Variables (Optional)

Create a `.env` file to configure environment variables (see `.env.example`):

```bash
# Copy example configuration
cp .env.example .env

# Edit configuration
vim .env
```

#### Environment Variable Reference

| Variable | Description | Default |
|----------|-------------|---------|
| `LOG_LEVEL` | Log level (DEBUG, INFO, WARNING, ERROR, CRITICAL) | `INFO` |
| `DATA_DIR` | Data directory | `data` |
| `REPORT_OUTPUT_DIR` | Report output directory | `report_output` |
| `API_PORT` | API server port | `8000` |
| `LAMBDA` | EWMA smoothing coefficient (0.1-0.5), smaller = more sensitive to history | `0.3` |
| `BASELINE_SEASONS` | Number of historical quarters for baseline training | `6` |
| `SEVERITY_THRESHOLD` | Severity threshold (1-5), only show contradictions >= this value | `1` |
| `RULES_CONFIG` | Contradiction detection rules config file path (YAML) | Built-in rules |
| `CONFIG` | Metrics configuration file path (YAML) | Built-in config |
| `VERBOSE` | Enable verbose logging (true/false) | `false` |
| `WEBHOOK_URL` | Webhook alert push URL (optional) | - |
| `MULTI_HOSPITAL` | Multi-hospital mode (true/false) | `false` |

## Development

### Running Tests

```bash
# Python tests
pytest

# Node.js tests
npm test

# Integration tests
bash tests/test_integration.sh
```

### Code Formatting

```bash
# Python (ruff)
ruff check src/

# Node.js
npm run lint
```

## Web API

This system provides a FastAPI Web API service for easy integration with existing hospital systems.

### Starting the API Server

```bash
# Start directly with Python
python -m src.api_server --host=0.0.0.0 --port=8000

# Or via CLI
python -m src.cli api --host=0.0.0.0 --port=8000
```

After starting, access the Swagger documentation at: `http://localhost:8000/docs`

### API Endpoint Reference

#### Health Check

```
GET /health
```

Returns service status and basic information.

**Response Example:**
```json
{
  "status": "healthy",
  "version": "1.0.0",
  "timestamp": "2026-04-16T10:30:00",
  "reports_count": 5
}
```

#### Run Analysis

```
POST /analyze
```

Upload metric data and narrative text, returns EWMA control chart analysis and contradiction detection results.

**Request Body (JSON):**
```json
{
  "metric_data": { /* metric time-series data */ },
  "narrative_data": { /* narrative text data */ },
  "lambda": 0.3,
  "baseline_seasons": 6,
  "rules_config": null,
  "config": null
}
```

**Response Example:**
```json
{
  "analysis_id": "a1b2c3d4",
  "ewma_results": { /* EWMA analysis results */ },
  "contradictions": { /* contradiction detection results */ },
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

#### Generate Report

```
POST /report
```

Upload EWMA analysis results and contradiction detection results, generate interactive HTML report.

**Form Parameters:**
- `ewma_results`: EWMA analysis results JSON file
- `contradictions`: Contradiction detection results JSON file
- `output_dir`: Report output directory (default: report_output)

**Response Example:**
```json
{
  "report_id": "20260416-103000",
  "report_path": "report_output/metric-report-20260416-103000.html",
  "report_url": "/report/20260416-103000",
  "created_at": "2026-04-16T10:30:00"
}
```

#### Get Report

```
GET /report/{report_id}
```

Returns the corresponding HTML report file based on report ID.

#### List All Reports

```
GET /reports
```

Returns a list of all generated reports.

### API Error Handling

The API uses standard HTTP status codes:

| Status Code | Description |
|-------------|-------------|
| 200 | Request successful |
| 400 | Request parameter error or data validation failed |
| 404 | Report not found |
| 500 | Server internal error |

**Error Response Example:**
```json
{
  "detail": {
    "error": "Metric data validation failed",
    "errors": [
      {"field": "metrics[0].value", "message": "Value type error", "value": "abc"}
    ],
    "warnings": []
  }
}
```

## FAQ

**Q: Are contradiction detection results deterministic?**
A: No. This system outputs a "suspicious contradiction list" for manual review. Final judgment and responsibility attribution are determined by the disciplinary inspection office.

**Q: Does it support importing real HIS data?**
A: Yes. Supports CSV/Excel format import using the `--input-format` parameter.

**Q: How to adjust the sensitivity of contradiction detection?**
A: Use the `--severity-threshold` parameter to set only showing contradictions with severity >= that threshold.

**Q: How to handle multi-hospital data?**
A: Use the `--hospitals` parameter to generate multi-hospital data. Each hospital's baseline and contradiction detection are calculated independently. The HTML dashboard supports Tab switching to view data from different hospitals.

**Q: How to choose EWMA parameters?**
A: Use the `--auto-tune` parameter to let the system automatically search for the optimal parameter combination (lambda 0.1-0.5, baseline quarters 4-7), and output optimal parameters to `data/optimal_params.json`.

**Q: What is the data replay mode for?**
A: Using the `--replay` parameter allows step-by-step demonstration of data analysis and contradiction alerts along the timeline, suitable for leadership briefings or training demonstrations.

**Q: What data formats are supported?**
A: Supports JSON (default), CSV, and Excel format import. Use the `--input-format` parameter to specify format.

**Q: How to run in Docker environment?**
A: Use `docker-compose up` to start the complete service (Python + Node.js + API service + data volumes). See `docker-compose.yml` for detailed configuration.
