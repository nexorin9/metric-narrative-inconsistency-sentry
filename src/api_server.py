"""
FastAPI Web API 服务器

提供 REST API 接口：
- POST /analyze: 上传数据返回分析结果
- GET /report/{report_id}: 获取 HTML 报告路径
- GET /health: 健康检查

方便集成到现有医院系统。
"""

import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from fastapi import FastAPI, HTTPException, UploadFile, File, Form, Body
from fastapi.responses import JSONResponse, HTMLResponse, FileResponse
from pydantic import BaseModel

from src.ewma_engine import process_metrics, load_metrics_from_yaml
from src.contradiction_engine import process_contradictions
from src.report_generator import generate_report
from src.validators import validate_metric_data, validate_narrative_data


# 严重程度评分映射
SEVERITY_SCORES = {
    1: 5,  # ZERO_VS_HISTORY - 最严重
    2: 4,  # DIRECTION_MISMATCH
    3: 4,  # STABLE_VS_CHANGE
    4: 3,  # STABLE_VS_VARIANCE
    5: 2,  # NORMAL_VS_ALERT - 最轻微
}


# 存储生成的报告
reports_store: dict[str, dict[str, Any]] = {}


app = FastAPI(
    title="指标「数字正常叙述异常」SPC 检测 API",
    description="上报指标异常检测服务，提供 EWMA 控制图分析和文本-数值矛盾检测",
    version="1.0.0",
)


class AnalyzeRequest(BaseModel):
    """分析请求模型"""
    metric_data: dict[str, Any]
    narrative_data: dict[str, Any]
    lambda_: float = 0.3
    baseline_seasons: int = 6
    rules_config_path: Optional[str] = None
    config_path: Optional[str] = None


class AnalyzeResponse(BaseModel):
    """分析响应模型"""
    analysis_id: str
    ewma_results: dict[str, Any]
    contradictions: dict[str, Any]
    summary: dict[str, Any]


class ReportResponse(BaseModel):
    """报告响应模型"""
    report_id: str
    report_path: str
    report_url: str
    created_at: str


class HealthResponse(BaseModel):
    """健康检查响应模型"""
    status: str
    version: str
    timestamp: str
    reports_count: int


@app.get("/health", response_model=HealthResponse, tags=["系统"])
async def health_check():
    """
    健康检查接口

    返回服务状态和基本信息。
    """
    return HealthResponse(
        status="healthy",
        version="1.0.0",
        timestamp=datetime.now().isoformat(),
        reports_count=len(reports_store),
    )


@app.post("/analyze", response_model=AnalyzeResponse, tags=["分析"])
async def analyze(
    metric_data: dict[str, Any] = Body(..., description="指标时序数据"),
    narrative_data: dict[str, Any] = Body(..., description="叙述文本数据"),
    lambda_: float = Form(0.3, description="EWMA 平滑系数"),
    baseline_seasons: int = Form(6, description="用于训练基线的季度数"),
    rules_config: Optional[str] = Form(None, description="规则配置文件路径"),
    config: Optional[str] = Form(None, description="指标配置文件路径"),
):
    """
    运行指标分析和矛盾检测

    上传指标数据和叙述文本，返回 EWMA 控制图分析和矛盾检测结果。
    """
    # 生成分析 ID
    analysis_id = str(uuid.uuid4())[:8]

    # 数据校验
    metric_validation = validate_metric_data(metric_data)
    if not metric_validation.valid:
        raise HTTPException(
            status_code=400,
            detail={
                "error": "指标数据校验失败",
                "errors": [
                    {"field": e.field_path, "message": e.message, "value": e.value}
                    for e in metric_validation.errors
                ],
                "warnings": metric_validation.warnings,
            }
        )

    narrative_validation = validate_narrative_data(narrative_data)
    if not narrative_validation.valid:
        raise HTTPException(
            status_code=400,
            detail={
                "error": "叙述数据校验失败",
                "errors": [
                    {"field": e.field_path, "message": e.message, "value": e.value}
                    for e in narrative_validation.errors
                ],
                "warnings": narrative_validation.warnings,
            }
        )

    # 加载指标配置
    metric_configs = None
    if config:
        try:
            metric_configs = load_metrics_from_yaml(config)
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"加载指标配置失败: {str(e)}")

    # EWMA 分析
    try:
        ewma_results = process_metrics(
            metric_data,
            lambda_=lambda_,
            baseline_seasons=baseline_seasons,
            metric_configs=metric_configs,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"EWMA 分析失败: {str(e)}")

    # 矛盾检测
    try:
        contradictions = process_contradictions(
            ewma_results,
            narrative_data,
            metric_data,
            rules_config,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"矛盾检测失败: {str(e)}")

    # 添加严重程度评分
    for contr in contradictions.get("contradictions", []):
        rule = contr.get("rule", 5)
        contr["severity_score"] = SEVERITY_SCORES.get(rule, 2)

    # 按严重程度排序
    contradictions["contradictions"] = sorted(
        contradictions.get("contradictions", []),
        key=lambda x: x.get("severity_score", 0),
        reverse=True,
    )

    # 生成摘要
    total_metrics = len(ewma_results.get("metric_results", []))
    total_contradictions = contradictions.get("total_contradictions", 0)
    metrics_with_contr = len(set(
        (c["metric_id"], c["season"])
        for c in contradictions.get("contradictions", [])
    ))

    # 统计基线内情况
    total_current = sum(len(r["current_values"]) for r in ewma_results.get("metric_results", []))
    within_bounds = sum(
        sum(1 for v in r["current_values"] if v.get("is_within_bounds", True))
        for r in ewma_results.get("metric_results", [])
    )

    summary = {
        "total_metrics": total_metrics,
        "total_contradictions": total_contradictions,
        "metrics_with_contradictions": metrics_with_contr,
        "baseline_hit_rate": within_bounds / total_current if total_current > 0 else 0,
        "lambda": lambda_,
        "baseline_seasons": baseline_seasons,
    }

    return AnalyzeResponse(
        analysis_id=analysis_id,
        ewma_results=ewma_results,
        contradictions=contradictions,
        summary=summary,
    )


@app.post("/report", response_model=ReportResponse, tags=["报告"])
async def create_report(
    ewma_results: UploadFile = File(..., description="EWMA 分析结果 JSON 文件"),
    contradictions: UploadFile = File(..., description="矛盾检测结果 JSON 文件"),
    output_dir: str = Form("report_output", description="报告输出目录"),
):
    """
    生成 HTML 可视化报告

    上传 EWMA 分析结果和矛盾检测结果，生成交互式 HTML 报告。
    """
    # 读取上传的文件
    try:
        ewma_data = await ewma_results.read()
        ewma_json = json.loads(ewma_data.decode("utf-8"))
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"读取 EWMA 结果文件失败: {str(e)}")

    try:
        contr_data = await contradictions.read()
        contr_json = json.loads(contr_data.decode("utf-8"))
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"读取矛盾检测结果文件失败: {str(e)}")

    # 生成报告
    try:
        report_path = generate_report(ewma_json, contr_json, output_dir=output_dir)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"生成报告失败: {str(e)}")

    # 生成报告 ID
    report_id = Path(report_path).stem.replace("metric-report-", "")

    # 存储报告信息
    reports_store[report_id] = {
        "report_path": report_path,
        "created_at": datetime.now().isoformat(),
    }

    return ReportResponse(
        report_id=report_id,
        report_path=report_path,
        report_url=f"/report/{report_id}",
        created_at=datetime.now().isoformat(),
    )


@app.get("/report/{report_id}", response_class=HTMLResponse, tags=["报告"])
async def get_report(report_id: str):
    """
    获取 HTML 报告

    根据报告 ID 返回对应的 HTML 报告文件。
    """
    # 查找报告
    report_info = reports_store.get(report_id)
    if not report_info:
        raise HTTPException(status_code=404, detail=f"报告不存在: {report_id}")

    report_path = report_info["report_path"]
    if not Path(report_path).exists():
        raise HTTPException(status_code=404, detail=f"报告文件不存在: {report_path}")

    return FileResponse(
        path=report_path,
        media_type="text/html",
        filename=Path(report_path).name,
    )


@app.get("/reports", response_model=list[ReportResponse], tags=["报告"])
async def list_reports():
    """
    列出所有生成的报告

    返回报告 ID、路径和创建时间。
    """
    reports = []
    for report_id, info in reports_store.items():
        reports.append(ReportResponse(
            report_id=report_id,
            report_path=info["report_path"],
            report_url=f"/report/{report_id}",
            created_at=info["created_at"],
        ))
    return reports


import json


def start_server(host: str = "0.0.0.0", port: int = 8000):
    """启动 API 服务器"""
    import uvicorn
    uvicorn.run(app, host=host, port=port)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="指标 SPC 检测 API 服务器")
    parser.add_argument("--host", type=str, default="0.0.0.0", help="服务器地址")
    parser.add_argument("--port", type=int, default=8000, help="服务器端口")

    args = parser.parse_args()
    start_server(host=args.host, port=args.port)