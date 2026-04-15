#!/bin/bash
# 安装脚本 - metric-narrative-inconsistency-sentry

set -e

echo "正在创建 Python 虚拟环境..."
python3 -m venv venv

echo "正在激活虚拟环境..."
source venv/bin/activate  # Linux/macOS
# Windows: venv\Scripts\activate

echo "正在安装 Python 依赖..."
pip install -r requirements.txt

echo "正在安装 Node.js 依赖..."
npm install

echo "正在编译 TypeScript..."
npm run build

echo ""
echo "安装完成！"
echo ""
echo "激活虚拟环境: source venv/bin/activate"
echo "运行分析: python -m src.cli analyze --data-dir=data"
echo "生成报告: python -m src.cli report --data-dir=data --report-output-dir=report_output"
