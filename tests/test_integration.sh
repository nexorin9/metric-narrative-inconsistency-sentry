#!/bin/bash
#
# 集成测试脚本：端到端完整流程验证
# 流程：生成模拟数据 → 运行 Python EWMA 引擎 → 运行矛盾检测引擎 → 运行 Node.js CLI → 生成 HTML → 验证输出
#

set -e  # 遇到错误立即退出

# 颜色定义
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# 项目根目录（使用相对路径）
PROJECT_ROOT="."

# 测试输出目录
TEST_OUTPUT_DIR="test_output"
INTEGRATION_DATA_DIR="$TEST_OUTPUT_DIR/data"
INTEGRATION_REPORT_DIR="$TEST_OUTPUT_DIR/reports"

# 计数器
PASSED=0
FAILED=0

# 打印函数
print_header() {
    echo ""
    echo -e "${BLUE}========================================${NC}"
    echo -e "${BLUE}$1${NC}"
    echo -e "${BLUE}========================================${NC}"
}

print_test() {
    echo -e "${YELLOW}[TEST]${NC} $1"
}

print_pass() {
    echo -e "${GREEN}[PASS]${NC} $1"
    PASSED=$((PASSED + 1))
}

print_fail() {
    echo -e "${RED}[FAIL]${NC} $1"
    FAILED=$((FAILED + 1))
}

# 清理函数
cleanup() {
    echo ""
    print_header "清理测试输出目录"
    rm -rf "$TEST_OUTPUT_DIR"
    echo "清理完成"
}

# ==============================================================================
# 测试开始
# ==============================================================================

print_header "开始集成测试 - metric-narrative-inconsistency-sentry"

# 清理旧数据
cleanup

# 创建测试输出目录
mkdir -p "$INTEGRATION_DATA_DIR"
mkdir -p "$INTEGRATION_REPORT_DIR"

# ==============================================================================
# Step 1: 生成模拟数据
# ==============================================================================
print_header "Step 1: 生成模拟数据"

print_test "运行数据模拟器生成测试数据..."
python -m src.data_simulator \
    --seasons 8 \
    --contradiction-rate 0.3 \
    --data-dir "$INTEGRATION_DATA_DIR" \
    > "$TEST_OUTPUT_DIR/data_simulator.log" 2>&1

if [ -f "$INTEGRATION_DATA_DIR/metric_data.json" ]; then
    METRIC_COUNT=$(python -c "import json; data=json.load(open('$INTEGRATION_DATA_DIR/metric_data.json', encoding='utf-8')); print(len(data.get('metrics', [])))")
    print_pass "指标数据生成成功: $METRIC_COUNT 条记录"
else
    cat "$TEST_OUTPUT_DIR/data_simulator.log"
    print_fail "指标数据生成失败"
    cleanup
    exit 1
fi

if [ -f "$INTEGRATION_DATA_DIR/narrative_data.json" ]; then
    NARRATIVE_COUNT=$(python -c "import json; data=json.load(open('$INTEGRATION_DATA_DIR/narrative_data.json', encoding='utf-8')); print(len(data.get('narratives', [])))")
    print_pass "叙述数据生成成功: $NARRATIVE_COUNT 条记录"
else
    print_fail "叙述数据生成失败"
    cleanup
    exit 1
fi

# 验证数据结构
print_test "验证指标数据 JSON 格式..."
python -c "import json; json.load(open('$INTEGRATION_DATA_DIR/metric_data.json', encoding='utf-8'))" 2>/dev/null
if [ $? -eq 0 ]; then
    print_pass "指标数据 JSON 格式有效"
else
    print_fail "指标数据 JSON 格式无效"
    cleanup
    exit 1
fi

print_test "验证叙述数据 JSON 格式..."
python -c "import json; json.load(open('$INTEGRATION_DATA_DIR/narrative_data.json', encoding='utf-8'))" 2>/dev/null
if [ $? -eq 0 ]; then
    print_pass "叙述数据 JSON 格式有效"
else
    print_fail "叙述数据 JSON 格式无效"
    cleanup
    exit 1
fi

# ==============================================================================
# Step 2: 运行 EWMA 引擎
# ==============================================================================
print_header "Step 2: 运行 EWMA 控制图分析"

EWMA_OUTPUT="$INTEGRATION_DATA_DIR/ewma_results.json"

print_test "运行 Python EWMA 引擎..."
python -m src.ewma_engine \
    --data "$INTEGRATION_DATA_DIR/metric_data.json" \
    --lambda 0.3 \
    --baseline-seasons 6 \
    --output "$EWMA_OUTPUT" \
    > "$TEST_OUTPUT_DIR/ewma_engine.log" 2>&1

if [ $? -eq 0 ] && [ -f "$EWMA_OUTPUT" ]; then
    EWMA_METRICS=$(python -c "import json; data=json.load(open('$EWMA_OUTPUT', encoding='utf-8')); print(len(data.get('metric_results', [])))" 2>/dev/null || echo "0")
    print_pass "EWMA 分析成功: $EWMA_METRICS 个指标结果"
else
    cat "$TEST_OUTPUT_DIR/ewma_engine.log"
    print_fail "EWMA 分析失败"
    cleanup
    exit 1
fi

# 验证 EWMA 结果结构
print_test "验证 EWMA 结果结构..."
python -c "
import json
data = json.load(open('$EWMA_OUTPUT', encoding='utf-8'))
for m in data.get('metric_results', [])[:1]:
    assert 'metric_id' in m, 'missing metric_id'
    assert 'baseline' in m, 'missing baseline'
    assert 'ucl' in m['baseline'], 'missing ucl in baseline'
    assert 'lcl' in m['baseline'], 'missing lcl in baseline'
    assert 'current_values' in m, 'missing current_values'
    for cv in m['current_values']:
        assert 'ewma_value' in cv, 'missing ewma_value in current_values'
print('OK')
" 2>/dev/null
if [ $? -eq 0 ]; then
    print_pass "EWMA 结果结构完整"
else
    print_fail "EWMA 结果结构不完整"
    cleanup
    exit 1
fi

# ==============================================================================
# Step 3: 运行矛盾检测引擎
# ==============================================================================
print_header "Step 3: 运行文本-数值矛盾检测"

CONTRADICTIONS_OUTPUT="$INTEGRATION_DATA_DIR/contradictions.json"

print_test "运行 Python 矛盾检测引擎..."
python -m src.contradiction_engine \
    --ewma-results "$EWMA_OUTPUT" \
    --narrative-data "$INTEGRATION_DATA_DIR/narrative_data.json" \
    --output "$CONTRADICTIONS_OUTPUT" \
    > "$TEST_OUTPUT_DIR/contradiction_engine.log" 2>&1

if [ $? -eq 0 ] && [ -f "$CONTRADICTIONS_OUTPUT" ]; then
    CONTRADICTION_COUNT=$(python -c "import json; data=json.load(open('$CONTRADICTIONS_OUTPUT', encoding='utf-8')); print(len(data.get('contradictions', [])))" 2>/dev/null || echo "0")
    print_pass "矛盾检测成功: $CONTRADICTION_COUNT 条矛盾"
else
    cat "$TEST_OUTPUT_DIR/contradiction_engine.log"
    print_fail "矛盾检测失败"
    cleanup
    exit 1
fi

# ==============================================================================
# Step 4: 运行 Python CLI 完整分析
# ==============================================================================
print_header "Step 4: 运行 Python CLI 完整分析"

print_test "运行 Python CLI analyze 命令（彩色报告模式）..."
python -m src.cli analyze \
    --data-dir "$INTEGRATION_DATA_DIR" \
    > "$TEST_OUTPUT_DIR/python_cli_stdout.log" 2>&1

if [ $? -eq 0 ]; then
    print_pass "Python CLI analyze 命令执行成功"
else
    cat "$TEST_OUTPUT_DIR/python_cli_stdout.log"
    print_fail "Python CLI analyze 命令执行失败"
    cleanup
    exit 1
fi

# ==============================================================================
# Step 5: 运行 Node.js CLI
# ==============================================================================
print_header "Step 5: 运行 Node.js CLI"

print_test "编译 TypeScript..."
npm run build > "$TEST_OUTPUT_DIR/npm_build.log" 2>&1
if [ $? -eq 0 ]; then
    print_pass "TypeScript 编译成功"
else
    cat "$TEST_OUTPUT_DIR/npm_build.log"
    print_fail "TypeScript 编译失败"
    cleanup
    exit 1
fi

print_test "运行 Node.js CLI analyze 命令..."
node dist/index.js analyze \
    --data "$INTEGRATION_DATA_DIR" \
    > "$TEST_OUTPUT_DIR/node_cli_stdout.log" 2>&1

if [ $? -eq 0 ]; then
    print_pass "Node.js CLI analyze 命令执行成功"
else
    cat "$TEST_OUTPUT_DIR/node_cli_stdout.log"
    print_fail "Node.js CLI analyze 命令执行失败"
    cleanup
    exit 1
fi

# ==============================================================================
# Step 6: 生成 HTML 报告
# ==============================================================================
print_header "Step 6: 生成 HTML 报告"

print_test "运行 Python CLI report 命令..."
python -m src.cli report \
    --data-dir "$INTEGRATION_DATA_DIR" \
    --output-dir "$INTEGRATION_REPORT_DIR" \
    > "$TEST_OUTPUT_DIR/python_report_stdout.log" 2>&1

if [ $? -eq 0 ]; then
    print_pass "Python CLI report 命令执行成功"
else
    cat "$TEST_OUTPUT_DIR/python_report_stdout.log"
    print_fail "Python CLI report 命令执行失败"
    cleanup
    exit 1
fi

# 验证 HTML 文件
HTML_FILES=$(find "$INTEGRATION_REPORT_DIR" -name "metric-report-*.html" 2>/dev/null | wc -l)
if [ "$HTML_FILES" -gt 0 ]; then
    print_pass "HTML 报告生成成功: $HTML_FILES 个文件"
else
    print_fail "HTML 报告文件不存在"
    cleanup
    exit 1
fi

# 验证 HTML 文件大小
LATEST_HTML=$(find "$INTEGRATION_REPORT_DIR" -name "metric-report-*.html" -type f -exec ls -t {} + | head -1)
HTML_SIZE=$(wc -c < "$LATEST_HTML" 2>/dev/null || echo "0")
if [ "$HTML_SIZE" -gt 1000 ]; then
    print_pass "HTML 报告文件大小正常: ${HTML_SIZE} bytes"
else
    print_fail "HTML 报告文件过小: ${HTML_SIZE} bytes"
    cleanup
    exit 1
fi

# 验证 HTML 内容包含必要元素
print_test "验证 HTML 报告包含必要元素..."
if grep -q "Chart" "$LATEST_HTML" 2>/dev/null && grep -q "矛盾" "$LATEST_HTML" 2>/dev/null; then
    print_pass "HTML 报告包含 Chart.js 和矛盾清单"
else
    print_fail "HTML 报告缺少必要元素"
    cleanup
    exit 1
fi

print_test "运行 Node.js CLI report 命令..."
node dist/index.js report \
    --data "$INTEGRATION_DATA_DIR" \
    --output "$INTEGRATION_REPORT_DIR" \
    > "$TEST_OUTPUT_DIR/node_report_stdout.log" 2>&1

if [ $? -eq 0 ]; then
    print_pass "Node.js CLI report 命令执行成功"
else
    cat "$TEST_OUTPUT_DIR/node_report_stdout.log"
    print_fail "Node.js CLI report 命令执行失败"
    cleanup
    exit 1
fi

# ==============================================================================
# Step 7: 验证输出数据一致性
# ==============================================================================
print_header "Step 7: 验证输出数据一致性"

print_test "比对 EWMA 和矛盾检测结果..."
EWMA_METRICS=$(python -c "import json; data=json.load(open('$EWMA_OUTPUT', encoding='utf-8')); print(len(data.get('metric_results', [])))")
CONTRADICTIONS=$(python -c "import json; data=json.load(open('$CONTRADICTIONS_OUTPUT', encoding='utf-8')); print(len(data.get('contradictions', [])))")
if [ "$EWMA_METRICS" -gt 0 ] && [ "$CONTRADICTIONS" -gt 0 ]; then
    print_pass "EWMA: $EWMA_METRICS 指标, 矛盾: $CONTRADICTIONS 条"
else
    print_fail "EWMA 或矛盾检测无结果"
    cleanup
    exit 1
fi

# 验证矛盾结构完整性
print_test "验证矛盾记录结构完整性..."
python -c "
import json
data = json.load(open('$CONTRADICTIONS_OUTPUT', encoding='utf-8'))
for c in data.get('contradictions', [])[:3]:
    assert 'metric_name' in c, 'missing metric_name'
    assert 'season' in c, 'missing season'
    assert 'rule' in c, 'missing rule'
    assert 'severity_score' in c, 'missing severity_score'
print('OK')
" 2>/dev/null
if [ $? -eq 0 ]; then
    print_pass "矛盾记录结构完整"
else
    print_fail "矛盾记录结构不完整"
    cleanup
    exit 1
fi

# ==============================================================================
# Step 8: 运行 pytest 单元测试
# ==============================================================================
print_header "Step 8: 运行 pytest 单元测试"

print_test "运行 pytest..."
pytest tests/ -v --tb=short > "$TEST_OUTPUT_DIR/pytest_output.log" 2>&1
PYTEST_EXIT=$?
if [ $PYTEST_EXIT -eq 0 ]; then
    # 提取测试统计
    PYTEST_SUMMARY=$(grep -E "passed" "$TEST_OUTPUT_DIR/pytest_output.log" | tail -1)
    print_pass "pytest 单元测试全部通过: $PYTEST_SUMMARY"
else
    cat "$TEST_OUTPUT_DIR/pytest_output.log"
    print_fail "pytest 单元测试失败"
    cleanup
    exit 1
fi

# ==============================================================================
# 测试完成
# ==============================================================================
print_header "集成测试完成"

# 清理测试输出（保留测试输出用于调试）
echo ""
echo "========================================"
echo "测试结果汇总"
echo "========================================"
echo -e "${GREEN}通过:${NC} $PASSED"
echo -e "${RED}失败:${NC} $FAILED"
echo ""

# 如果全部通过，清理测试输出
if [ $FAILED -eq 0 ]; then
    echo -e "${GREEN}全部测试通过！${NC}"
    cleanup
    exit 0
else
    echo -e "${RED}有测试失败，保留测试输出用于调试:${NC}"
    echo "测试输出目录: $TEST_OUTPUT_DIR"
    exit 1
fi