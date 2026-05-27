"""Pydantic数据模型 + 内部数据类定义"""

from enum import Enum
from typing import List, Optional, Tuple, Dict, Any
from pydantic import BaseModel, Field


# ==================== 枚举类型 ====================

class NodeType(str, Enum):
    WAREHOUSE = "WAREHOUSE"
    PICKUP = "PICKUP"
    DELIVERY = "DELIVERY"
    STATION = "STATION"
    INTERSECTION = "INTERSECTION"


class VehicleStatus(str, Enum):
    IDLE = "IDLE"
    RUNNING = "RUNNING"
    CHARGING = "CHARGING"
    WAITING_CHARGE = "WAITING_CHARGE"
    RETURNING = "RETURNING"
    RUNNING_TO_CHARGE = "RUNNING_TO_CHARGE"


class TaskStatus(str, Enum):
    PENDING = "PENDING"
    ASSIGNED = "ASSIGNED"
    PICKED_UP = "PICKED_UP"
    DELIVERING = "DELIVERING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class StrategyType(str, Enum):
    NEAREST_FIRST = "nearest_first"
    MAX_REWARD = "max_reward"
    COLLABORATIVE = "collaborative"
    ADAPTIVE = "adaptive"
    RL_AGENT = "rl_agent"


# ==================== 核心数据模型 ====================

class Node(BaseModel):
    id: int
    x: float
    y: float
    type: NodeType = NodeType.INTERSECTION


class Edge(BaseModel):
    u: int
    v: int
    distance: float
    base_speed: float = 60.0
    congestion: int = 0


class Task(BaseModel):
    id: int
    create_time: int
    pickup_node_id: int
    delivery_node_id: int
    weight_kg: float
    deadline: int
    reward_base: float = 100.0
    status: TaskStatus = TaskStatus.PENDING
    assign_time: Optional[int] = None
    completion_time: Optional[int] = None
    assigned_vehicle_id: Optional[int] = None
    penalty: float = 50.0


class Vehicle(BaseModel):
    id: int
    max_load_kg: float = 200.0
    battery_capacity_kwh: float = 80.0
    battery_kwh: float = 80.0
    current_load_kg: float = 0.0
    pos_node_id: int = 0
    target_node_id: Optional[int] = None
    status: VehicleStatus = VehicleStatus.IDLE
    speed_kmh: float = 60.0
    task_history: List[int] = Field(default_factory=list)
    route_node_ids: List[int] = Field(default_factory=list)
    target_task_id: Optional[int] = None
    trail: List[Tuple[float, float]] = Field(default_factory=list)
    world_x: float = 0.0
    world_y: float = 0.0
    total_distance_km: float = 0.0
    charge_count: int = 0
    charge_time_total: int = 0
    idle_time_total: int = 0
    edge_progress: float = 0.0  # 当前边的行驶进度 0.0~1.0

    def battery_percent(self) -> float:
        return (self.battery_kwh / self.battery_capacity_kwh) * 100.0

    def can_carry(self, weight: float) -> bool:
        return self.current_load_kg + weight <= self.max_load_kg

    def consume_battery(self, distance_km: float, load_kg: float) -> float:
        from config import BATTERY_CONSUMPTION_BASE, BATTERY_CONSUMPTION_LOAD_FACTOR
        load_factor = 1.0 + (load_kg / self.max_load_kg) * BATTERY_CONSUMPTION_LOAD_FACTOR
        consumed = distance_km * BATTERY_CONSUMPTION_BASE * load_factor
        self.battery_kwh = max(0.0, self.battery_kwh - consumed)
        return consumed

    def is_battery_critical(self, distance_to_station: float, load_kg: float = 0.0) -> bool:
        from config import BATTERY_CONSUMPTION_BASE, BATTERY_CONSUMPTION_LOAD_FACTOR, SAFETY_FACTOR
        load_factor = 1.0 + (load_kg / self.max_load_kg) * BATTERY_CONSUMPTION_LOAD_FACTOR
        required = distance_to_station * BATTERY_CONSUMPTION_BASE * load_factor * SAFETY_FACTOR
        return self.battery_kwh <= required


class ChargingStation(BaseModel):
    id: int
    node_id: int
    total_piles: int = 5
    busy_piles: int = 0
    queue_vehicle_ids: List[int] = Field(default_factory=list)
    charge_power_kw: float = 60.0
    current_load_factor: float = 0.0

    def actual_power(self) -> float:
        from config import LOAD_FACTOR_PENALTY
        return self.charge_power_kw * (1.0 - LOAD_FACTOR_PENALTY * self.busy_piles)

    def waiting_time_estimate(self) -> float:
        avg_charge_minutes = 30.0
        return len(self.queue_vehicle_ids) * avg_charge_minutes / max(1, self.total_piles - self.busy_piles)


# ==================== API DTOs ====================

class SimConfigDTO(BaseModel):
    map_size: str = "medium"  # small / medium / large
    strategy: str = "nearest_first"
    num_vehicles: int = 10
    duration_minutes: int = 300
    speed_multiplier: int = 1


class VehicleStateDTO(BaseModel):
    id: int
    x: float
    y: float
    status: str
    battery_percent: float
    current_load: float
    max_load: float
    target_task_id: Optional[int] = None
    route: List[int] = Field(default_factory=list)
    charge_count: int = 0


class TaskStateDTO(BaseModel):
    id: int
    create_time: int
    pickup_node_id: int
    delivery_node_id: int
    weight_kg: float
    status: str
    deadline: int
    assigned_vehicle_id: Optional[int] = None


class StationStateDTO(BaseModel):
    id: int
    node_id: int
    x: float
    y: float
    queue_length: int
    busy_piles: int
    total_piles: int
    current_load_factor: float


class SimStateDTO(BaseModel):
    current_time: int
    vehicles: List[VehicleStateDTO]
    tasks: List[TaskStateDTO]
    stations: List[StationStateDTO]
    score: float
    is_running: bool
    strategy: str
    speed_multiplier: int = 1


class MapDTO(BaseModel):
    nodes: List[Node]
    edges: List[Edge]
    stations: List[StationStateDTO]
    warehouse_node_id: int
    bounds: Dict[str, float]  # min_x, min_y, max_x, max_y


class StatisticsDTO(BaseModel):
    total_score: float
    completed_count: int
    failed_count: int
    pending_count: int
    total_distance_km: float
    total_charge_time: int
    avg_vehicle_utilization: float
    avg_response_time: float
    charge_station_wait_count: int


class ComparisonResultDTO(BaseModel):
    dynamic_score: float
    static_score: float
    dynamic_completed: int
    static_completed: int
    gap_percent: float
    analysis: str


class SuccessResponse(BaseModel):
    success: bool
    message: str


# ==================== 内部状态快照 ====================

class Scenario(BaseModel):
    map_nodes: List[Node]
    map_edges: List[Edge]
    vehicles: List[Vehicle]
    tasks: List[Task]
    stations: List[ChargingStation]
    warehouse_node_id: int
