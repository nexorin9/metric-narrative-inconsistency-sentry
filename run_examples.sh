#!/bin/bash
# ============================================================
# metric-narrative-inconsistency-sentry 演示脚本
# 运行完整分析流程：数据生成 → 分析 → 报告生成
# ============================================================

set -e

PROJECT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$PROJECT_DIR"

echo "=============================================="
echo "  上报指标「数字正常叙述异常」SPC检测系统"
echo "  演示脚本"
echo "=============================================="
echo

# 检查 Python 环境
if ! command -v python3 &> /dev/null && ! command -v python &> /dev/null; then
    echo "❌ 错误: 未找到 Python"
    exit 1
fi

PYTHON_CMD="${PYTHON:-python3}"

# 检查 Node.js 环境
if ! command -v node &> /dev/null; then
    echo "⚠️  警告: 未找到 Node.js，将跳过 TypeScript CLI 演示"
    NODE_AVAILABLE=false
else
    NODE_AVAILABLE=true
fi

# 检查依赖
echo "[1/6] 检查依赖..."
if [ ! -d "venv" ] && [ ! -d "$PROJECT_DIR/venv" ]; then
    echo "⚠️  未找到虚拟环境，尝试使用系统 Python"
fi

# 生成模拟数据
echo
echo "[2/6] 生成模拟数据（8个季度，30%矛盾植入率）..."
$PYTHON_CMD -m src.data_simulator --seasons=8 --contradiction-rate=0.3

# 运行 Python CLI 分析
echo
echo "[3/6] 运行 Python CLI 分析..."
echo "----------------------------------------------"
$PYTHON_CMD -m src.cli analyze --data-dir=data --severity-threshold=3
echo "----------------------------------------------"

# 运行 Python CLI 生成 HTML 报告
echo
echo "[4/6] 生成 HTML 可视化报告..."
$PYTHON_CMD -m src.cli report --data-dir=data --output-dir=report_output

REPORT_FILE=$(ls -t report_output/metric-report-*.html 2>/dev/null | head -1 || echo "")
if [ -n "$REPORT_FILE" ]; then
    echo "✅ HTML 报告已生成: $REPORT_FILE"
else
    echo "⚠️  报告文件未找到"
fi

# Node.js CLI（如果可用）
if [ "$NODE_AVAILABLE" = true ]; then
    echo
    echo "[5/6] 运行 Node.js CLI 分析..."
    echo "----------------------------------------------"
    node dist/index.js analyze --data=data --severity-threshold=3
    echo "----------------------------------------------"

    echo
    echo "[6/6] 运行 Node.js CLI 生成报告..."
    node dist/index.js report --data=data --output=report_output
else
    echo
    echo "[5/6] 跳过 Node.js CLI（Node.js 不可用）"
    echo "[6/6] 跳过 Node.js CLI 报告生成"
fi

echo
echo "=============================================="
echo "  演示完成！"
echo "=============================================="
echo
echo "下一步："
echo "  • 查看 HTML 报告: open report_output/"
echo "  • 调整矛盾阈值: python -m src.cli analyze --severity-threshold=5"
echo "  • 自定义指标: 编辑 data/metrics_config.yaml"
echo "  • 自定义规则: 编辑 data/contradiction_rules.yaml"
echo
