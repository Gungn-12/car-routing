"""
FastAPI REST API 路由层
提供前后端通信的所有 HTTP 端点
"""

from typing import List

from fastapi import APIRouter, HTTPException

from models import (
    SimConfigDTO,
    SimStateDTO,
    MapDTO,
    StatisticsDTO,
    ComparisonResultDTO,
    SuccessResponse,
)
from simulation_service import get_simulation_service

router = APIRouter(prefix="/api")


# ------------------------------------------------------------------------------
# 仿真控制
# ------------------------------------------------------------------------------

@router.post("/simulation/start", response_model=SuccessResponse)
async def start_simulation(config: SimConfigDTO):
    """启动新仿真。若已有仿真在运行，会先自动重置。"""
    service = get_simulation_service()
    return service.start(config)


@router.post("/simulation/pause", response_model=SuccessResponse)
async def pause_simulation():
    """暂停当前仿真。"""
    service = get_simulation_service()
    return service.pause()


@router.post("/simulation/resume", response_model=SuccessResponse)
async def resume_simulation():
    """恢复已暂停的仿真。"""
    service = get_simulation_service()
    return service.resume()


@router.post("/simulation/reset", response_model=SuccessResponse)
async def reset_simulation():
    """重置仿真，清空所有状态。"""
    service = get_simulation_service()
    return service.reset()


@router.post("/simulation/speed", response_model=SuccessResponse)
async def set_speed(speed: int):
    """设置仿真倍速（1 / 5 / 10 / 50）。"""
    service = get_simulation_service()
    return service.set_speed(speed)


# ------------------------------------------------------------------------------
# 状态查询
# ------------------------------------------------------------------------------

@router.get("/simulation/state", response_model=SimStateDTO)
async def get_simulation_state():
    """获取当前仿真状态的完整快照。前端每秒轮询此接口。"""
    service = get_simulation_service()
    return service.get_state()


@router.get("/map", response_model=MapDTO)
async def get_map_data():
    """获取当前地图静态数据（节点、边、充电站）。前端初始化时调用一次即可。"""
    service = get_simulation_service()
    return service.get_map_data()


@router.get("/statistics", response_model=StatisticsDTO)
async def get_statistics():
    """获取累计统计指标。"""
    service = get_simulation_service()
    return service.get_statistics()


# ------------------------------------------------------------------------------
# 策略与对比
# ------------------------------------------------------------------------------

@router.get("/strategies", response_model=List[str])
async def get_available_strategies():
    """返回所有支持的调度策略标识符。"""
    return [
        "nearest_first",
        "max_reward",
        "collaborative",
        "adaptive",
        "rl_agent",
    ]


@router.post("/simulation/compare-static", response_model=ComparisonResultDTO)
async def run_static_comparison(method: str = "ga"):
    """
    对当前已出现的任务运行静态全局最优求解，并与动态策略结果对比。
    method: "pulp" | "ga" | "rl"
    """
    service = get_simulation_service()
    return service.run_static_solver(method)
