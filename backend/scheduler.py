"""
调度策略模块
包含基础调度器抽象类与多种具体实现：最近优先、最大收益、协同、自适应、强化学习。
"""

import json
import os
import math
from abc import ABC, abstractmethod
from typing import List, Tuple, Optional, Dict, Any

from config import (
    TASK_REWARD_BASE,
    TASK_TIME_PENALTY_RATE,
    TASK_DISTANCE_PENALTY_RATE,
    BATTERY_CONSUMPTION_BASE,
    BATTERY_CONSUMPTION_LOAD_FACTOR,
    SAFETY_FACTOR,
    VEHICLE_SPEED_KMH,
)
from models import Vehicle, Task, VehicleStatus, TaskStatus


# ------------------------------------------------------------------------------
# 基础抽象类
# ------------------------------------------------------------------------------

class BaseScheduler(ABC):
    """
    调度器抽象基类。
    所有具体调度器必须实现 schedule 方法。
    """

    def __init__(self, name: str = "base"):
        self.name = name

    @abstractmethod
    def schedule(
        self,
        tasks: List[Task],
        vehicles: List[Vehicle],
        current_time: int,
        network: "RoadNetwork",
    ) -> List[Tuple[Vehicle, Task]]:
        """
        执行调度决策。

        :param tasks: 当前待处理的任务列表（PENDING）
        :param vehicles: 当前空闲车辆列表（IDLE）
        :param current_time: 当前仿真时间（分钟）
        :param network: 路网对象
        :return: List[(Vehicle, Task)] 分配结果
        """
        pass


# ------------------------------------------------------------------------------
# 最近优先调度器
# ------------------------------------------------------------------------------

class NearestFirstScheduler(BaseScheduler):
    """
    最近优先调度器。
    对每个 PENDING 任务，遍历 IDLE 车辆，计算到 pickup_node 的预计时间。
    选择时间最短且电量足够的车辆。
    """

    def __init__(self):
        super().__init__("nearest_first")

    def schedule(
        self,
        tasks: List[Task],
        vehicles: List[Vehicle],
        current_time: int,
        network: "RoadNetwork",
    ) -> List[Tuple[Vehicle, Task]]:
        assignments: List[Tuple[Vehicle, Task]] = []
        assigned_vehicles = set()
        assigned_tasks = set()

        # 按任务创建时间排序，保证公平
        sorted_tasks = sorted(tasks, key=lambda t: t.create_time)

        for task in sorted_tasks:
            if task.id in assigned_tasks:
                continue

            best_vehicle: Optional[Vehicle] = None
            best_time = float("inf")

            for vehicle in vehicles:
                if vehicle.id in assigned_vehicles:
                    continue
                if not vehicle.can_carry(task.weight_kg):
                    continue

                # 计算车辆到取货点的最短路径距离
                path, _ = network.get_shortest_path(vehicle.pos_node_id, task.pickup_node_id)
                if not path:
                    continue

                distance = 0.0
                for i in range(len(path) - 1):
                    edge = network.get_edge(path[i], path[i + 1])
                    if edge:
                        distance += edge.distance

                # 预计行驶时间（分钟）
                travel_time = (distance / max(1.0, vehicle.speed_kmh)) * 60.0

                # 电量检查：到取货点 + 取货点到送货点
                route_to_delivery, _ = network.get_shortest_path(task.pickup_node_id, task.delivery_node_id)
                delivery_distance = 0.0
                if route_to_delivery:
                    for i in range(len(route_to_delivery) - 1):
                        edge = network.get_edge(route_to_delivery[i], route_to_delivery[i + 1])
                        if edge:
                            delivery_distance += edge.distance

                total_distance = distance + delivery_distance
                load_factor = 1.0 + (task.weight_kg / vehicle.max_load_kg) * BATTERY_CONSUMPTION_LOAD_FACTOR
                required = total_distance * BATTERY_CONSUMPTION_BASE * load_factor * SAFETY_FACTOR
                if vehicle.battery_kwh < required:
                    continue

                if travel_time < best_time:
                    best_time = travel_time
                    best_vehicle = vehicle

            if best_vehicle:
                assignments.append((best_vehicle, task))
                assigned_vehicles.add(best_vehicle.id)
                assigned_tasks.add(task.id)

        return assignments


# ------------------------------------------------------------------------------
# 最大收益调度器
# ------------------------------------------------------------------------------

class MaxRewardScheduler(BaseScheduler):
    """
    最大收益调度器。
    计算任务-车辆组合的"预期净收益" = reward_base - 时间惩罚 - 行驶成本 - 电量风险。
    用排序找出最优匹配。
    """

    def __init__(self):
        super().__init__("max_reward")

    def schedule(
        self,
        tasks: List[Task],
        vehicles: List[Vehicle],
        current_time: int,
        network: "RoadNetwork",
    ) -> List[Tuple[Vehicle, Task]]:
        assignments: List[Tuple[Vehicle, Task]] = []
        assigned_vehicles = set()
        assigned_tasks = set()

        # 构建所有可行的 (vehicle, task) 组合并计算收益
        candidates: List[Tuple[float, Vehicle, Task]] = []

        for task in tasks:
            for vehicle in vehicles:
                if not vehicle.can_carry(task.weight_kg):
                    continue

                path_to_pickup, _ = network.get_shortest_path(vehicle.pos_node_id, task.pickup_node_id)
                path_to_delivery, _ = network.get_shortest_path(task.pickup_node_id, task.delivery_node_id)
                if not path_to_pickup or not path_to_delivery:
                    continue

                pickup_distance = sum(
                    network.get_edge(path_to_pickup[i], path_to_pickup[i + 1]).distance
                    for i in range(len(path_to_pickup) - 1)
                    if network.get_edge(path_to_pickup[i], path_to_pickup[i + 1])
                )
                delivery_distance = sum(
                    network.get_edge(path_to_delivery[i], path_to_delivery[i + 1]).distance
                    for i in range(len(path_to_delivery) - 1)
                    if network.get_edge(path_to_delivery[i], path_to_delivery[i + 1])
                )
                total_distance = pickup_distance + delivery_distance

                # 电量风险检查
                load_factor = 1.0 + (task.weight_kg / vehicle.max_load_kg) * BATTERY_CONSUMPTION_LOAD_FACTOR
                required = total_distance * BATTERY_CONSUMPTION_BASE * load_factor * SAFETY_FACTOR
                if vehicle.battery_kwh < required:
                    continue

                # 预计完成时间
                travel_time = (total_distance / max(1.0, vehicle.speed_kmh)) * 60.0
                completion_time = current_time + travel_time

                # 时间惩罚
                time_penalty = max(0.0, (completion_time - task.create_time) * TASK_TIME_PENALTY_RATE)
                # 行驶成本（距离惩罚）
                distance_cost = total_distance * TASK_DISTANCE_PENALTY_RATE
                # 电量风险（电量越低风险越高）
                battery_risk = max(0.0, (1.0 - vehicle.battery_percent() / 100.0) * 50.0)

                net_reward = task.reward_base - time_penalty - distance_cost - battery_risk
                candidates.append((net_reward, vehicle, task))

        # 按净收益降序排序，贪心匹配
        candidates.sort(key=lambda x: x[0], reverse=True)

        for net_reward, vehicle, task in candidates:
            if vehicle.id in assigned_vehicles or task.id in assigned_tasks:
                continue
            assignments.append((vehicle, task))
            assigned_vehicles.add(vehicle.id)
            assigned_tasks.add(task.id)

        return assignments


# ------------------------------------------------------------------------------
# 协同调度器
# ------------------------------------------------------------------------------

class CollaborativeScheduler(BaseScheduler):
    """
    协同调度器。
    当任务 weight > max_load 时，拆分为两个子任务分配给两辆车（汇合节点选择使总路径最短的节点）。
    对于普通任务，退化为 MaxRewardScheduler 逻辑。
    """

    def __init__(self):
        super().__init__("collaborative")
        self._fallback = MaxRewardScheduler()

    def schedule(
        self,
        tasks: List[Task],
        vehicles: List[Vehicle],
        current_time: int,
        network: "RoadNetwork",
    ) -> List[Tuple[Vehicle, Task]]:
        assignments: List[Tuple[Vehicle, Task]] = []
        assigned_vehicles = set()
        assigned_tasks = set()

        # 先处理需要协同的重型任务
        heavy_tasks = [t for t in tasks if t.weight_kg > max(v.max_load_kg for v in vehicles)]
        normal_tasks = [t for t in tasks if t not in heavy_tasks]

        for task in heavy_tasks:
            # 拆分为两个子任务（各承担一半重量）
            sub_weight = task.weight_kg / 2.0

            # 找汇合点：使两辆车从当前位置到汇合点再到 pickup 的总路径最短
            # 简化：汇合点直接取 pickup_node
            rendezvous_node_id = task.pickup_node_id

            # 找两辆最近的空闲车辆
            eligible = [v for v in vehicles if v.id not in assigned_vehicles and v.can_carry(sub_weight)]
            if len(eligible) < 2:
                continue

            # 按到汇合点距离排序
            eligible.sort(
                key=lambda v: self._estimate_distance(v.pos_node_id, rendezvous_node_id, network)
            )
            v1, v2 = eligible[0], eligible[1]

            # 为两车分别创建子任务（共享同一个 delivery_node）
            sub_task_1 = Task(
                id=task.id * 1000 + 1,
                create_time=task.create_time,
                pickup_node_id=rendezvous_node_id,
                delivery_node_id=task.delivery_node_id,
                weight_kg=sub_weight,
                deadline=task.deadline,
                reward_base=task.reward_base / 2.0,
            )
            sub_task_2 = Task(
                id=task.id * 1000 + 2,
                create_time=task.create_time,
                pickup_node_id=rendezvous_node_id,
                delivery_node_id=task.delivery_node_id,
                weight_kg=sub_weight,
                deadline=task.deadline,
                reward_base=task.reward_base / 2.0,
            )

            assignments.append((v1, sub_task_1))
            assignments.append((v2, sub_task_2))
            assigned_vehicles.add(v1.id)
            assigned_vehicles.add(v2.id)
            assigned_tasks.add(task.id)

        # 剩余普通任务用 fallback 调度器处理
        remaining_tasks = [t for t in normal_tasks if t.id not in assigned_tasks]
        remaining_vehicles = [v for v in vehicles if v.id not in assigned_vehicles]
        fallback_assignments = self._fallback.schedule(
            remaining_tasks, remaining_vehicles, current_time, network
        )
        assignments.extend(fallback_assignments)

        return assignments

    @staticmethod
    def _estimate_distance(from_node_id: int, to_node_id: int, network: "RoadNetwork") -> float:
        """估算两节点间最短路径距离。"""
        path, _ = network.get_shortest_path(from_node_id, to_node_id)
        if not path:
            return float("inf")
        return sum(
            network.get_edge(path[i], path[i + 1]).distance
            for i in range(len(path) - 1)
            if network.get_edge(path[i], path[i + 1])
        )


# ------------------------------------------------------------------------------
# 自适应调度器
# ------------------------------------------------------------------------------

class AdaptiveScheduler(BaseScheduler):
    """
    自适应调度器。
    根据系统状态自动切换策略：
    - 空闲车辆多 -> NearestFirst
    - 空闲车辆少、任务多 -> MaxReward
    - 平均电量 < 30% -> 优先短距离任务（用 MaxReward 但加距离权重）
    """

    def __init__(self):
        super().__init__("adaptive")
        self._nearest = NearestFirstScheduler()
        self._max_reward = MaxRewardScheduler()

    def schedule(
        self,
        tasks: List[Task],
        vehicles: List[Vehicle],
        current_time: int,
        network: "RoadNetwork",
    ) -> List[Tuple[Vehicle, Task]]:
        idle_count = len(vehicles)
        pending_count = len(tasks)

        avg_battery = 0.0
        if vehicles:
            avg_battery = sum(v.battery_percent() for v in vehicles) / len(vehicles)

        # 决策逻辑
        if avg_battery < 30.0:
            # 电量紧张：优先短距离任务（MaxReward 本身会考虑距离成本）
            return self._max_reward.schedule(tasks, vehicles, current_time, network)
        elif idle_count >= pending_count * 0.5:
            # 空闲车辆多：NearestFirst 快速响应
            return self._nearest.schedule(tasks, vehicles, current_time, network)
        else:
            # 空闲车辆少、任务多：MaxReward 精打细算
            return self._max_reward.schedule(tasks, vehicles, current_time, network)


# ------------------------------------------------------------------------------
# 强化学习调度器
# ------------------------------------------------------------------------------

class RLScheduler(BaseScheduler):
    """
    强化学习调度器。
    使用预训练的 Q-Table 做决策（Q-Table 由 static_solver.py 中的 RLTrainer 训练后保存为 JSON，此处加载使用）。

    状态空间离散化为：(空闲车辆数档位, 待处理任务数档位, 平均电量档位, 高峰/平峰)。
    动作空间: 0=NearestFirst, 1=MaxReward, 2=Collaborative。
    """

    def __init__(self, q_table_path: Optional[str] = None):
        super().__init__("rl_agent")
        self.q_table: Dict[str, List[float]] = {}
        self._nearest = NearestFirstScheduler()
        self._max_reward = MaxRewardScheduler()
        self._collaborative = CollaborativeScheduler()

        if q_table_path and os.path.exists(q_table_path):
            with open(q_table_path, "r", encoding="utf-8") as f:
                raw = json.load(f)
                # JSON key 必须是字符串，转回 list
                self.q_table = {k: v for k, v in raw.items()}

    def _discretize_state(
        self,
        tasks: List[Task],
        vehicles: List[Vehicle],
        current_time: int,
    ) -> str:
        """
        将连续状态离散化为字符串键。
        档位划分：
        - 空闲车辆数: 0-2, 3-5, 6-10, 10+
        - 待处理任务数: 0-5, 6-15, 16-30, 30+
        - 平均电量: <30%, 30-60%, >60%
        - 高峰/平峰: 根据 PEAK_HOURS 判断
        """
        idle_count = len(vehicles)
        pending_count = len(tasks)

        avg_battery = 0.0
        if vehicles:
            avg_battery = sum(v.battery_percent() for v in vehicles) / len(vehicles)

        # 车辆数档位
        if idle_count <= 2:
            v_level = 0
        elif idle_count <= 5:
            v_level = 1
        elif idle_count <= 10:
            v_level = 2
        else:
            v_level = 3

        # 任务数档位
        if pending_count <= 5:
            t_level = 0
        elif pending_count <= 15:
            t_level = 1
        elif pending_count <= 30:
            t_level = 2
        else:
            t_level = 3

        # 电量档位
        if avg_battery < 30.0:
            b_level = 0
        elif avg_battery < 60.0:
            b_level = 1
        else:
            b_level = 2

        # 高峰判断
        hour = (current_time // 60) % 24
        is_peak = any(start <= hour <= end for start, end in PEAK_HOURS)
        peak_level = 1 if is_peak else 0

        return f"{v_level}_{t_level}_{b_level}_{peak_level}"

    def _select_action(self, state_key: str) -> int:
        """根据 Q-Table 选择最优动作；若状态未见过，默认返回 0 (NearestFirst)。"""
        if state_key in self.q_table:
            q_values = self.q_table[state_key]
            return int(q_values.index(max(q_values)))
        return 0

    def schedule(
        self,
        tasks: List[Task],
        vehicles: List[Vehicle],
        current_time: int,
        network: "RoadNetwork",
    ) -> List[Tuple[Vehicle, Task]]:
        state_key = self._discretize_state(tasks, vehicles, current_time)
        action = self._select_action(state_key)

        if action == 0:
            return self._nearest.schedule(tasks, vehicles, current_time, network)
        elif action == 1:
            return self._max_reward.schedule(tasks, vehicles, current_time, network)
        elif action == 2:
            return self._collaborative.schedule(tasks, vehicles, current_time, network)
        else:
            return self._nearest.schedule(tasks, vehicles, current_time, network)
