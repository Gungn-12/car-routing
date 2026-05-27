"""
仿真服务单例模块
管理 SimulationEngine 的生命周期，提供线程安全的状态访问接口。
"""

import threading
import time
from typing import Optional, Dict, Any, List

from config import (
    DEFAULT_NUM_VEHICLES,
    SIMULATION_DURATION_MINUTES,
    SIMULATION_SPEED_OPTIONS,
)
from models import (
    SimStateDTO,
    SimConfigDTO,
    VehicleStateDTO,
    TaskStateDTO,
    StationStateDTO,
    MapDTO,
    StatisticsDTO,
    ComparisonResultDTO,
    SuccessResponse,
    StrategyType,
)

# 延迟导入 engine 与 scheduler，避免循环依赖


class SimulationService:
    """
    仿真服务单例类。

    职责：
    1. 持有唯一的 SimulationEngine 实例
    2. 在后台线程中运行仿真主循环
    3. 提供线程安全的 get_state / get_statistics 接口
    4. 支持启动、暂停、恢复、重置操作
    """

    _instance: Optional["SimulationService"] = None
    _instance_lock = threading.Lock()

    def __new__(cls, *args, **kwargs):
        if cls._instance is None:
            with cls._instance_lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if self._initialized:
            return
        self._initialized = True

        self.engine: Optional[Any] = None
        self._engine_lock = threading.Lock()
        self._sim_thread: Optional[threading.Thread] = None
        self._speed_multiplier: int = 1

    # ------------------------------------------------------------------
    # 生命周期管理
    # ------------------------------------------------------------------

    def start(self, config: SimConfigDTO) -> SuccessResponse:
        """
        根据配置启动新仿真。若已有仿真在运行，先重置再启动。
        """
        with self._engine_lock:
            self._reset_internal()
            self._speed_multiplier = config.speed_multiplier or 1

            # 生成场景
            from test_generator import generate_scenario
            scenario = generate_scenario(config.map_size)

            # 选择调度器
            scheduler = self._create_scheduler(config.strategy)

            # 创建引擎
            from simulation_engine import SimulationEngine
            self.engine = SimulationEngine(
                network=scenario["map"],
                vehicles=scenario["vehicles"],
                stations=scenario["stations"],
                scheduler=scheduler,
                scenario_tasks=scenario["tasks"],
            )
            self.engine.max_time = config.duration_minutes

            # 启动后台线程
            self._sim_thread = threading.Thread(
                target=self._run_loop,
                args=(config.duration_minutes, self._speed_multiplier),
                daemon=True,
            )
            self._sim_thread.start()

        return SuccessResponse(success=True, message="仿真已启动")

    def pause(self) -> SuccessResponse:
        with self._engine_lock:
            if self.engine:
                self.engine.paused = True
                return SuccessResponse(success=True, message="仿真已暂停")
        return SuccessResponse(success=False, message="仿真未运行")

    def resume(self) -> SuccessResponse:
        with self._engine_lock:
            if self.engine:
                self.engine.paused = False
                # 若线程已结束，重新启动
                if self._sim_thread is None or not self._sim_thread.is_alive():
                    self._sim_thread = threading.Thread(
                        target=self._run_loop,
                        args=(self.engine.max_time, self._speed_multiplier),
                        daemon=True,
                    )
                    self._sim_thread.start()
                return SuccessResponse(success=True, message="仿真已恢复")
        return SuccessResponse(success=False, message="仿真未运行")

    def reset(self) -> SuccessResponse:
        with self._engine_lock:
            self._reset_internal()
        return SuccessResponse(success=True, message="仿真已重置")

    def _reset_internal(self) -> None:
        """内部重置：停止引擎并清理线程引用（调用方必须持有 _engine_lock）。"""
        if self.engine:
            self.engine.stopped = True
            self.engine = None
        if self._sim_thread and self._sim_thread.is_alive():
            # 线程为 daemon，直接丢弃引用即可
            pass
        self._sim_thread = None

    def _run_loop(self, max_time: int, speed_multiplier: int) -> None:
        """后台线程入口，调用引擎的 run_loop。"""
        if self.engine:
            self.engine.run_loop(max_time=max_time, speed_multiplier=speed_multiplier)

    # ------------------------------------------------------------------
    # 状态与统计查询
    # ------------------------------------------------------------------

    def get_state(self) -> SimStateDTO:
        """获取当前仿真状态快照。"""
        with self._engine_lock:
            if self.engine:
                dto = self.engine.get_state_snapshot()
                dto.speed_multiplier = self._speed_multiplier
                return dto
        # 返回空状态
        return SimStateDTO(
            current_time=0,
            vehicles=[],
            tasks=[],
            stations=[],
            score=0.0,
            is_running=False,
            strategy="none",
            speed_multiplier=self._speed_multiplier,
        )

    def get_statistics(self) -> StatisticsDTO:
        """获取仿真统计信息。"""
        with self._engine_lock:
            if self.engine:
                stats = self.engine.get_statistics()
                return StatisticsDTO(**stats)
        return StatisticsDTO(
            total_score=0.0,
            completed_count=0,
            failed_count=0,
            pending_count=0,
            total_distance_km=0.0,
            total_charge_time=0,
            avg_vehicle_utilization=0.0,
            avg_response_time=0.0,
            charge_station_wait_count=0,
        )

    def get_map_data(self) -> MapDTO:
        """
        获取当前仿真场景的地图数据。
        若引擎未启动，则生成一个默认 medium 场景并返回其地图。
        """
        with self._engine_lock:
            if self.engine:
                network = self.engine.network
                stations = self.engine.stations
                warehouse_node_id = self._infer_warehouse_node_id(network)
            else:
                from test_generator import generate_scenario
                scenario = generate_scenario("medium")
                network = scenario["map"]
                stations = scenario["stations"]
                warehouse_node_id = scenario["warehouse_node_id"]

        nodes = list(network.nodes.values())
        edges = list(network.edges_map.values())

        station_dtos = []
        for s in stations:
            node = network.nodes.get(s.node_id)
            station_dtos.append(
                StationStateDTO(
                    id=s.id,
                    node_id=s.node_id,
                    x=node.x if node else 0.0,
                    y=node.y if node else 0.0,
                    queue_length=len(s.queue_vehicle_ids),
                    busy_piles=s.busy_piles,
                    total_piles=s.total_piles,
                    current_load_factor=s.current_load_factor,
                )
            )

        xs = [n.x for n in nodes]
        ys = [n.y for n in nodes]
        bounds = {
            "min_x": min(xs) if xs else 0.0,
            "min_y": min(ys) if ys else 0.0,
            "max_x": max(xs) if xs else 0.0,
            "max_y": max(ys) if ys else 0.0,
        }

        return MapDTO(
            nodes=nodes,
            edges=edges,
            stations=station_dtos,
            warehouse_node_id=warehouse_node_id,
            bounds=bounds,
        )

    def _infer_warehouse_node_id(self, network) -> int:
        """从路网中推断仓库节点 ID。"""
        from models import NodeType
        for nid, node in network.nodes.items():
            if node.type == NodeType.WAREHOUSE:
                return nid
        # 兜底：返回第一个节点
        return next(iter(network.nodes.keys()), 0)

    # ------------------------------------------------------------------
    # 调度器工厂
    # ------------------------------------------------------------------

    @staticmethod
    def _create_scheduler(strategy: str):
        """根据策略名称创建对应调度器实例。"""
        from scheduler import (
            NearestFirstScheduler,
            MaxRewardScheduler,
            CollaborativeScheduler,
            AdaptiveScheduler,
            RLScheduler,
        )
        from config import BASE_DIR
        import os

        mapping = {
            "nearest_first": NearestFirstScheduler,
            "max_reward": MaxRewardScheduler,
            "collaborative": CollaborativeScheduler,
            "adaptive": AdaptiveScheduler,
            "rl_agent": RLScheduler,
        }
        cls = mapping.get(strategy, NearestFirstScheduler)
        if cls is RLScheduler:
            q_path = os.path.join(BASE_DIR, "q_table.json")
            return RLScheduler(q_table_path=q_path)
        return cls()

    def set_speed(self, speed: int) -> SuccessResponse:
        """设置仿真速度倍数。"""
        if speed not in SIMULATION_SPEED_OPTIONS:
            return SuccessResponse(success=False, message=f"不支持的速度: {speed}")
        with self._engine_lock:
            self._speed_multiplier = speed
            if self.engine:
                # run_loop 每次 step 都会读取 speed_multiplier，直接修改即可
                pass
        return SuccessResponse(success=True, message=f"速度已设置为 {speed}x")

    def run_static_solver(self, method: str = "ga") -> ComparisonResultDTO:
        """运行静态全局最优求解并与动态策略对比。"""
        with self._engine_lock:
            if self.engine is None:
                return ComparisonResultDTO(
                    dynamic_score=0.0,
                    static_score=0.0,
                    dynamic_completed=0,
                    static_completed=0,
                    gap_percent=0.0,
                    analysis="仿真未运行，无法进行对比。",
                )

            engine = self.engine
            tasks = [t for t in engine.completed_tasks + engine.failed_tasks + engine.pending_tasks]
            tasks = sorted(tasks, key=lambda t: t.create_time)
            vehicles = engine.vehicles
            network = engine.network
            dynamic_score = engine.score
            dynamic_completed = len(engine.completed_tasks)

        if not tasks:
            return ComparisonResultDTO(
                dynamic_score=dynamic_score,
                static_score=0.0,
                dynamic_completed=dynamic_completed,
                static_completed=0,
                gap_percent=0.0,
                analysis="当前无任务数据。",
            )

        if method == "pulp":
            from static_solver import PuLPSolver
            solver = PuLPSolver()
            if not solver.available:
                method = "ga"
            else:
                try:
                    static_score, _ = solver.solve(tasks, vehicles, network)
                    static_completed = len([t for t in tasks if t.status.value == "COMPLETED"])
                    from static_solver import compare_results
                    return compare_results(dynamic_score, dynamic_completed, static_score, static_completed)
                except Exception as e:
                    print(f"[PuLP] 求解失败: {e}，回退到遗传算法")
                    method = "ga"

        if method in ("ga", "rl"):
            from static_solver import GASolver
            ga = GASolver(population_size=80, generations=100)
            static_score, _, _ = ga.run(tasks, vehicles, network)
            static_completed = len([t for t in tasks if t.status.value == "COMPLETED"])
            from static_solver import compare_results
            return compare_results(dynamic_score, dynamic_completed, static_score, static_completed)

        return ComparisonResultDTO(
            dynamic_score=dynamic_score,
            static_score=0.0,
            dynamic_completed=dynamic_completed,
            static_completed=0,
            gap_percent=0.0,
            analysis="未知求解方法。",
        )


# 模块级便捷函数，供路由层直接调用
_service: Optional[SimulationService] = None


def get_simulation_service() -> SimulationService:
    global _service
    if _service is None:
        _service = SimulationService()
    return _service
