"""
仿真主循环引擎
负责状态推进、任务动态注入、车辆物理更新、充电决策、调度触发与统计。
"""

import threading
import time
from collections import deque
from typing import List, Dict, Optional, Tuple, Any

from config import (
    TIME_STEP_MINUTES,
    SIMULATION_DURATION_MINUTES,
    BATTERY_CONSUMPTION_BASE,
    BATTERY_CONSUMPTION_LOAD_FACTOR,
    VEHICLE_SPEED_KMH,
    CHARGE_POWER_KW,
    CHARGE_POWER_KW_SLOW,
    BATTERY_LOW_THRESHOLD,
    SAFETY_FACTOR,
    CHARGE_STATION_TOTAL_PILES,
    CHARGE_COST_PER_KWH,
    LOAD_FACTOR_PENALTY,
    TASK_REWARD_BASE,
    TASK_TIME_PENALTY_RATE,
    TASK_DISTANCE_PENALTY_RATE,
    PEAK_HOURS,
)
from models import (
    Vehicle,
    Task,
    ChargingStation,
    VehicleStatus,
    TaskStatus,
    SimStateDTO,
    VehicleStateDTO,
    TaskStateDTO,
    StationStateDTO,
)


class SimulationEngine:
    """
    新能源物流调度系统仿真引擎。

    支持动态任务注入、车辆状态机推进、充电站排队、调度策略触发与统计收集。
    所有内部状态通过 threading.Lock() 保护，支持外部线程安全地读取快照。
    """

    def __init__(
        self,
        network: "RoadNetwork",
        vehicles: List[Vehicle],
        stations: List[ChargingStation],
        scheduler: Any,
        scenario_tasks: Optional[List[Task]] = None,
    ):
        """
        初始化仿真引擎。

        :param network: 路网对象，需具备 get_shortest_path / get_nearest_station 等方法
        :param vehicles: 车辆列表
        :param stations: 充电站列表
        :param scheduler: 调度器实例，需实现 schedule(tasks, vehicles, current_time, network)
        :param scenario_tasks: 全部预生成任务（动态分批注入）
        """
        self.network = network
        self.vehicles = vehicles
        self.stations = stations
        self.scheduler = scheduler

        # 时间状态
        self.current_time = 0
        self.time_step = TIME_STEP_MINUTES
        self.max_time = SIMULATION_DURATION_MINUTES
        self.paused = False
        self.stopped = False

        # 任务池（动态分批）
        self.all_tasks: deque[Task] = deque()
        self.pending_tasks: List[Task] = []
        self.assigned_tasks: List[Task] = []
        self.completed_tasks: List[Task] = []
        self.failed_tasks: List[Task] = []

        # 初始化时只加载前 10 个任务到 all_tasks
        if scenario_tasks:
            self._full_task_list = list(scenario_tasks)
            self._task_load_index = 0
            self._load_next_tasks(10)

        # 统计
        self.total_score = 0.0
        self.total_distance_km = 0.0
        self.total_charge_time = 0
        self.total_response_time = 0.0
        self.completed_count = 0
        self.failed_count = 0

        # 并发锁
        self._lock = threading.Lock()

        # 调度触发标志
        self._need_reschedule = False

    # ------------------------------------------------------------------
    # 任务动态注入
    # ------------------------------------------------------------------

    def _load_next_tasks(self, batch_size: int = 15) -> None:
        """从 _full_task_list 中加载下一批任务到 all_tasks 队列。"""
        end = min(self._task_load_index + batch_size, len(self._full_task_list))
        for i in range(self._task_load_index, end):
            self.all_tasks.append(self._full_task_list[i])
        self._task_load_index = end

    def _release_pending_tasks(self) -> None:
        """将 all_tasks 中 create_time <= current_time 的任务释放到 pending_tasks。"""
        released = []
        while self.all_tasks and self.all_tasks[0].create_time <= self.current_time:
            task = self.all_tasks.popleft()
            task.status = TaskStatus.PENDING
            released.append(task)
        if released:
            self.pending_tasks.extend(released)
            self._need_reschedule = True

    def generate_tasks_dynamically(self) -> None:
        """
        关键！任务不是一次性加载，而是分批注入。
        当 current_time 接近已加载任务的最后一个 create_time 时，动态生成下一批（约 15 个）。
        """
        if not hasattr(self, "_full_task_list"):
            return

        # 若 all_tasks 已空且仍有未加载任务，立即补充
        if not self.all_tasks and self._task_load_index < len(self._full_task_list):
            self._load_next_tasks(15)
            return

        # 若 all_tasks 非空，检查是否接近最后一个任务的 create_time
        if self.all_tasks:
            last_create_time = self.all_tasks[-1].create_time
            if self.current_time >= last_create_time - 5:
                if self._task_load_index < len(self._full_task_list):
                    self._load_next_tasks(15)

    # ------------------------------------------------------------------
    # 单步推进
    # ------------------------------------------------------------------

    def step(self) -> None:
        """
        单步推进（1 分钟）。顺序：
        a. 动态任务注入 + 释放到 pending
        b. 更新车辆状态
        c. 触发调度
        d. 检查超时
        e. 时间前进
        """
        with self._lock:
            # a. 动态任务注入
            self.generate_tasks_dynamically()
            self._release_pending_tasks()

            # b. 更新车辆状态
            for vehicle in self.vehicles:
                self._update_vehicle(vehicle)

            # c. 触发调度
            idle_vehicles = [v for v in self.vehicles if v.status == VehicleStatus.IDLE]
            if self._need_reschedule or (idle_vehicles and self.pending_tasks):
                assignments = self.scheduler.schedule(
                    self.pending_tasks, idle_vehicles, self.current_time, self.network
                )
                for vehicle, task in assignments:
                    self._assign_task(vehicle, task)
                self._need_reschedule = False

            # d. 检查超时
            self._check_timeouts()

            # e. 时间前进
            self.current_time += self.time_step

    def _update_vehicle(self, vehicle: Vehicle) -> None:
        """根据车辆当前状态进行单步物理/逻辑更新。"""
        if vehicle.status == VehicleStatus.RUNNING:
            self._update_running_vehicle(vehicle)
        elif vehicle.status == VehicleStatus.RUNNING_TO_CHARGE:
            self._update_running_vehicle(vehicle)
        elif vehicle.status == VehicleStatus.CHARGING:
            self._update_charging_vehicle(vehicle)
        elif vehicle.status == VehicleStatus.WAITING_CHARGE:
            self._update_waiting_vehicle(vehicle)
        elif vehicle.status == VehicleStatus.IDLE:
            self._update_idle_vehicle(vehicle)
        elif vehicle.status == VehicleStatus.RETURNING:
            self._update_running_vehicle(vehicle)

    def _update_running_vehicle(self, vehicle: Vehicle) -> None:
        """
        RUNNING / RUNNING_TO_CHARGE / RETURNING 状态的车辆沿 route 前进。
        """
        if not vehicle.route_node_ids:
            # 无路径时回退 IDLE
            vehicle.edge_progress = 0.0
            vehicle.status = VehicleStatus.IDLE
            return

        # 当前位置 -> 下一节点
        current_node_id = vehicle.pos_node_id
        next_node_id = vehicle.route_node_ids[0]

        # 计算当前边通行时间（分钟）
        edge = self.network.get_edge(current_node_id, next_node_id)
        if edge is None:
            # 边异常，直接瞬移（容错）
            vehicle.pos_node_id = next_node_id
            vehicle.route_node_ids.pop(0)
            return

        travel_minutes = (edge.distance / max(1.0, edge.base_speed)) * 60.0
        # 考虑拥堵系数 (congestion 0-3，每级增加 20%)
        congestion_factor = 1.0 + edge.congestion * 0.2
        travel_minutes *= congestion_factor

        # 使用 edge_progress 累计进度：每 step 推进 1/travel_minutes
        vehicle.edge_progress += 1.0 / max(1.0, travel_minutes)

        # 更新世界坐标（线性插值）
        self._interpolate_position(
            vehicle, current_node_id, next_node_id,
            min(1.0, vehicle.edge_progress)
        )

        if vehicle.edge_progress >= 1.0:
            # 到达下一节点
            vehicle.edge_progress = 0.0
            # 扣除电量
            vehicle.consume_battery(edge.distance, vehicle.current_load_kg)
            vehicle.total_distance_km += edge.distance
            self.total_distance_km += edge.distance

            # 更新位置
            vehicle.pos_node_id = next_node_id
            vehicle.route_node_ids.pop(0)

            # 更新世界坐标到精确节点位置
            node = self.network.get_node(next_node_id)
            if node:
                vehicle.world_x = node.x
                vehicle.world_y = node.y
                vehicle.trail.append((node.x, node.y))

            # 到达后检查各种事件
            self._on_vehicle_arrive_node(vehicle, next_node_id)

        # 电量检查：若低于到达最近充电站所需电量的 1.2 倍，触发充电决策
        if vehicle.status in (VehicleStatus.RUNNING, VehicleStatus.RETURNING):
            nearest_station_ids = self.network.get_nearest_station(vehicle.pos_node_id)
            if nearest_station_ids:
                _, dist = self.network.get_shortest_path(vehicle.pos_node_id, nearest_station_ids[0])
                if vehicle.is_battery_critical(dist, vehicle.current_load_kg):
                    self.charge_decision(vehicle)

    def _interpolate_position(
        self, vehicle: Vehicle, from_node_id: int, to_node_id: int, ratio: float
    ) -> None:
        """在两点之间按 ratio 进行线性插值更新车辆世界坐标。"""
        from_node = self.network.get_node(from_node_id)
        to_node = self.network.get_node(to_node_id)
        if from_node and to_node:
            vehicle.world_x = from_node.x + (to_node.x - from_node.x) * ratio
            vehicle.world_y = from_node.y + (to_node.y - from_node.y) * ratio

    def _on_vehicle_arrive_node(self, vehicle: Vehicle, node_id: int) -> None:
        """车辆到达节点后的各类事件处理。"""
        # 1. 检查是否到达目标充电站（RUNNING_TO_CHARGE）
        if vehicle.status == VehicleStatus.RUNNING_TO_CHARGE:
            station = self._find_station_by_node(node_id)
            if station:
                if station.busy_piles < station.total_piles:
                    station.busy_piles += 1
                    vehicle.status = VehicleStatus.CHARGING
                    vehicle.charge_count += 1
                else:
                    station.queue_vehicle_ids.append(vehicle.id)
                    vehicle.status = VehicleStatus.WAITING_CHARGE
            return

        # 2. 检查是否到达 pickup_node（取货）
        if vehicle.target_task_id is not None:
            task = self._get_task_by_id(vehicle.target_task_id)
            if task and task.status == TaskStatus.ASSIGNED and node_id == task.pickup_node_id:
                # 装载
                vehicle.current_load_kg += task.weight_kg
                task.status = TaskStatus.PICKED_UP
                # 重新规划到 delivery_node 的路径
                route, _ = self.network.get_shortest_path(node_id, task.delivery_node_id)
                vehicle.route_node_ids = route[1:] if len(route) > 1 else []
                vehicle.edge_progress = 0.0
                return

            # 3. 检查是否到达 delivery_node（卸货）
            if task and task.status == TaskStatus.PICKED_UP and node_id == task.delivery_node_id:
                # 卸载
                vehicle.current_load_kg -= task.weight_kg
                task.status = TaskStatus.COMPLETED
                task.completion_time = self.current_time
                task.assigned_vehicle_id = vehicle.id
                vehicle.target_task_id = None
                vehicle.task_history.append(task.id)
                vehicle.status = VehicleStatus.IDLE
                vehicle.route_node_ids = []

                # 计分
                reward = self._calculate_reward(task, self.current_time)
                self.total_score += reward
                self.completed_count += 1
                self.completed_tasks.append(task)
                if task in self.assigned_tasks:
                    self.assigned_tasks.remove(task)
                self.total_response_time += (self.current_time - task.create_time)
                self._need_reschedule = True
                return

        # 4. 若 route 已空且状态为 RETURNING，则回到仓库后变 IDLE
        if vehicle.status == VehicleStatus.RETURNING and not vehicle.route_node_ids:
            vehicle.status = VehicleStatus.IDLE
            return

        # 5. 若 route 已空且仍有 target_task，说明异常，回 IDLE
        if not vehicle.route_node_ids and vehicle.status == VehicleStatus.RUNNING:
            vehicle.status = VehicleStatus.IDLE
            self._need_reschedule = True

    def _update_charging_vehicle(self, vehicle: Vehicle) -> None:
        """CHARGING 状态：增加电量，充满或足够后释放桩。"""
        station = self._find_station_by_vehicle(vehicle.id)
        if station is None:
            vehicle.status = VehicleStatus.IDLE
            return

        power = station.actual_power()  # kW
        # 1 分钟充电量 = power / 60 kWh
        charged = power / 60.0
        vehicle.battery_kwh = min(vehicle.battery_capacity_kwh, vehicle.battery_kwh + charged)
        vehicle.charge_time_total += 1
        self.total_charge_time += 1

        # 若电量 >= 80% 或已满，结束充电
        if vehicle.battery_kwh >= vehicle.battery_capacity_kwh * 0.8:
            station.busy_piles = max(0, station.busy_piles - 1)
            vehicle.status = VehicleStatus.IDLE
            self._need_reschedule = True
            # 尝试唤醒队列中的下一辆车
            self._wake_next_in_queue(station)

    def _update_waiting_vehicle(self, vehicle: Vehicle) -> None:
        """WAITING_CHARGE 状态：检查队列，若队首且有空闲桩，则占桩变 CHARGING。"""
        station = self._find_station_by_vehicle(vehicle.id)
        if station is None:
            vehicle.status = VehicleStatus.IDLE
            return

        if station.queue_vehicle_ids and station.queue_vehicle_ids[0] == vehicle.id:
            if station.busy_piles < station.total_piles:
                station.queue_vehicle_ids.pop(0)
                station.busy_piles += 1
                vehicle.status = VehicleStatus.CHARGING
                vehicle.charge_count += 1

    def _update_idle_vehicle(self, vehicle: Vehicle) -> None:
        """IDLE 状态：累计空闲时间；长时间无任务可考虑回仓库（可选）。"""
        vehicle.idle_time_total += 1
        # 若空闲超过 30 分钟且不在仓库，规划回仓库（简化：假设仓库 node_id = 0）
        # 这里仅做标记，实际回仓库逻辑可根据需求扩展
        # if vehicle.idle_time_total > 30 and vehicle.pos_node_id != 0:
        #     vehicle.status = VehicleStatus.RETURNING
        #     route = self.network.get_shortest_path(vehicle.pos_node_id, 0)
        #     vehicle.route_node_ids = route[1:] if len(route) > 1 else []

    def _wake_next_in_queue(self, station: ChargingStation) -> None:
        """充电完成后唤醒队列中的下一辆车（将在其 step 中处理）。"""
        # 空操作，等待车辆在自身 step 中检查
        pass

    # ------------------------------------------------------------------
    # 任务分配
    # ------------------------------------------------------------------

    def _assign_task(self, vehicle: Vehicle, task: Task) -> None:
        """
        将任务分配给车辆，规划路径 vehicle.pos -> task.pickup -> task.delivery。
        检查电量是否足够全程；不足则插入最近充电站。
        """
        # 规划路径
        route_to_pickup, _ = self.network.get_shortest_path(vehicle.pos_node_id, task.pickup_node_id)
        route_to_delivery, _ = self.network.get_shortest_path(task.pickup_node_id, task.delivery_node_id)

        # 合并路径（去重连接点）
        full_route = route_to_pickup[:-1] + route_to_delivery if route_to_pickup and route_to_delivery else []
        if not full_route:
            full_route = route_to_pickup or route_to_delivery or []

        # 计算全程距离与电量需求
        total_distance = 0.0
        for i in range(len(full_route) - 1):
            edge = self.network.get_edge(full_route[i], full_route[i + 1])
            if edge:
                total_distance += edge.distance

        # 检查电量是否足够（含 1.2 倍安全因子）
        load_factor = 1.0 + (task.weight_kg / vehicle.max_load_kg) * BATTERY_CONSUMPTION_LOAD_FACTOR
        required_battery = total_distance * BATTERY_CONSUMPTION_BASE * load_factor * SAFETY_FACTOR

        if vehicle.battery_kwh < required_battery:
            # 电量不足，插入最近充电站
            nearest = self.network.get_nearest_station(vehicle.pos_node_id)
            if nearest:
                station_node_id = nearest[0]
                route_to_station, _ = self.network.get_shortest_path(vehicle.pos_node_id, station_node_id)
                vehicle.route_node_ids = route_to_station[1:] if len(route_to_station) > 1 else []
                vehicle.edge_progress = 0.0
                vehicle.status = VehicleStatus.RUNNING_TO_CHARGE
                vehicle.target_task_id = task.id
                task.status = TaskStatus.ASSIGNED
                task.assign_time = self.current_time
                task.assigned_vehicle_id = vehicle.id
                # 从 pending 移除
                if task in self.pending_tasks:
                    self.pending_tasks.remove(task)
                return

        # 电量足够，直接出发
        vehicle.route_node_ids = full_route[1:] if len(full_route) > 1 else []
        vehicle.edge_progress = 0.0
        vehicle.status = VehicleStatus.RUNNING
        vehicle.target_task_id = task.id
        task.status = TaskStatus.ASSIGNED
        task.assign_time = self.current_time
        task.assigned_vehicle_id = vehicle.id

        # 从 pending 移除，加入 assigned
        if task in self.pending_tasks:
            self.pending_tasks.remove(task)
        self.assigned_tasks.append(task)

    def _calculate_reward(self, task: Task, completion_time: int) -> float:
        """
        计算任务完成奖励。
        reward = task.reward_base - max(0, (completion_time - task.create_time - expected_time) * TASK_TIME_PENALTY_RATE) - distance_penalty
        其中 expected_time 用直线距离估算。
        """
        pickup_node = self.network.get_node(task.pickup_node_id)
        delivery_node = self.network.get_node(task.delivery_node_id)
        if pickup_node and delivery_node:
            straight_distance = ((pickup_node.x - delivery_node.x) ** 2 + (pickup_node.y - delivery_node.y) ** 2) ** 0.5
        else:
            straight_distance = 0.0

        expected_time = (straight_distance / VEHICLE_SPEED_KMH) * 60.0  # 分钟
        time_penalty = max(0.0, (completion_time - task.create_time - expected_time) * TASK_TIME_PENALTY_RATE)
        distance_penalty = straight_distance * TASK_DISTANCE_PENALTY_RATE
        reward = task.reward_base - time_penalty - distance_penalty
        return max(0.0, reward)

    # ------------------------------------------------------------------
    # 充电决策
    # ------------------------------------------------------------------

    def charge_decision(self, vehicle: Vehicle) -> None:
        """
        查找所有可到达充电站，计算综合成本 = 行驶时间 + 排队等待时间 + 充电时间，选最优。
        若车辆当前有任务，仅规划去充电站，不取消任务。
        """
        candidates = []
        for station in self.stations:
            path, _ = self.network.get_shortest_path(vehicle.pos_node_id, station.node_id)
            if not path:
                continue
            distance = 0.0
            for i in range(len(path) - 1):
                edge = self.network.get_edge(path[i], path[i + 1])
                if edge:
                    distance += edge.distance

            # 行驶时间（分钟）
            travel_time = (distance / max(1.0, vehicle.speed_kmh)) * 60.0
            # 排队等待时间
            wait_time = station.waiting_time_estimate()
            # 充电时间（假设充到 80%）
            need_charge = vehicle.battery_capacity_kwh * 0.8 - vehicle.battery_kwh
            charge_time = (max(0.0, need_charge) / max(1.0, station.actual_power())) * 60.0

            total_cost = travel_time + wait_time + charge_time
            candidates.append((total_cost, station, path))

        if not candidates:
            return

        candidates.sort(key=lambda x: x[0])
        _, best_station, best_path = candidates[0]

        # 更新车辆状态为去充电
        vehicle.route_node_ids = best_path[1:] if len(best_path) > 1 else []
        vehicle.edge_progress = 0.0
        vehicle.status = VehicleStatus.RUNNING_TO_CHARGE

    # ------------------------------------------------------------------
    # 超时检查
    # ------------------------------------------------------------------

    def _check_timeouts(self) -> None:
        """将 pending_tasks 和 assigned_tasks 中已超时的任务标记为 FAILED 并扣分。"""
        for pool in [self.pending_tasks, self.assigned_tasks]:
            timed_out = [t for t in pool if self.current_time > t.deadline]
            for task in timed_out:
                task.status = TaskStatus.FAILED
                pool.remove(task)
                self.failed_tasks.append(task)
                self.failed_count += 1
                self.total_score -= task.penalty

    # ------------------------------------------------------------------
    # 线程安全快照
    # ------------------------------------------------------------------

    def get_state_snapshot(self) -> SimStateDTO:
        """线程安全地复制当前状态，返回 SimStateDTO。"""
        with self._lock:
            vehicle_dtos = []
            for v in self.vehicles:
                vehicle_dtos.append(
                    VehicleStateDTO(
                        id=v.id,
                        x=v.world_x,
                        y=v.world_y,
                        status=v.status.value,
                        battery_percent=v.battery_percent(),
                        current_load=v.current_load_kg,
                        max_load=v.max_load_kg,
                        target_task_id=v.target_task_id,
                        route=list(v.route_node_ids),
                        charge_count=v.charge_count,
                    )
                )

            task_dtos = []
            all_visible_tasks = (
                self.pending_tasks
                + self.completed_tasks
                + self.failed_tasks
                + list(self.all_tasks)
            )
            seen = set()
            for t in all_visible_tasks:
                if t.id in seen:
                    continue
                seen.add(t.id)
                task_dtos.append(
                    TaskStateDTO(
                        id=t.id,
                        create_time=t.create_time,
                        pickup_node_id=t.pickup_node_id,
                        delivery_node_id=t.delivery_node_id,
                        weight_kg=t.weight_kg,
                        status=t.status.value,
                        deadline=t.deadline,
                        assigned_vehicle_id=t.assigned_vehicle_id,
                    )
                )

            station_dtos = []
            for s in self.stations:
                node = self.network.get_node(s.node_id)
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

            return SimStateDTO(
                current_time=self.current_time,
                vehicles=vehicle_dtos,
                tasks=task_dtos,
                stations=station_dtos,
                score=self.total_score,
                is_running=not self.paused and not self.stopped,
                strategy=getattr(self.scheduler, "name", "unknown"),
                speed_multiplier=1,
            )

    def get_statistics(self) -> Dict[str, Any]:
        """返回仿真统计字典。"""
        with self._lock:
            avg_util = 0.0
            if self.vehicles:
                total_idle = sum(v.idle_time_total for v in self.vehicles)
                total_time = len(self.vehicles) * max(1, self.current_time)
                avg_util = 1.0 - (total_idle / total_time)

            avg_response = 0.0
            if self.completed_count > 0:
                avg_response = self.total_response_time / self.completed_count

            return {
                "total_score": round(self.total_score, 2),
                "completed_count": self.completed_count,
                "failed_count": self.failed_count,
                "pending_count": len(self.pending_tasks) + len(self.assigned_tasks) + len(self.all_tasks),
                "total_distance_km": round(self.total_distance_km, 2),
                "total_charge_time": self.total_charge_time,
                "avg_vehicle_utilization": round(avg_util, 4),
                "avg_response_time": round(avg_response, 2),
                "charge_station_wait_count": sum(len(s.queue_vehicle_ids) for s in self.stations),
            }

    # ------------------------------------------------------------------
    # 主循环
    # ------------------------------------------------------------------

    def run_loop(self, max_time: Optional[int] = None, speed_multiplier: float = 1.0) -> None:
        """
        阻塞式运行仿真主循环。

        :param max_time: 最大仿真时间（分钟），默认使用 SIMULATION_DURATION_MINUTES
        :param speed_multiplier: 加速倍数，越大 sleep 越短
        """
        if max_time is None:
            max_time = self.max_time

        self.paused = False
        self.stopped = False

        while self.current_time < max_time and not self.paused and not self.stopped:
            self.step()
            sleep_sec = (self.time_step / speed_multiplier) / 60.0
            if sleep_sec > 0:
                time.sleep(sleep_sec)

    # ------------------------------------------------------------------
    # 辅助查找
    # ------------------------------------------------------------------

    def _get_task_by_id(self, task_id: int) -> Optional[Task]:
        """根据任务 ID 查找任务（搜索所有池）。"""
        for t in (
            self.pending_tasks
            + self.assigned_tasks
            + self.completed_tasks
            + self.failed_tasks
            + list(self.all_tasks)
        ):
            if t.id == task_id:
                return t
        return None

    def _find_station_by_node(self, node_id: int) -> Optional[ChargingStation]:
        """根据节点 ID 查找充电站。"""
        for s in self.stations:
            if s.node_id == node_id:
                return s
        return None

    def _find_station_by_vehicle(self, vehicle_id: int) -> Optional[ChargingStation]:
        """根据车辆 ID 查找其所在的充电站（仅在 CHARGING / WAITING 时有效）。"""
        for s in self.stations:
            if vehicle_id in s.queue_vehicle_ids:
                return s
        # 若车辆正在充电，需通过位置匹配
        vehicle = None
        for v in self.vehicles:
            if v.id == vehicle_id:
                vehicle = v
                break
        if vehicle and vehicle.status in (VehicleStatus.CHARGING, VehicleStatus.WAITING_CHARGE):
            return self._find_station_by_node(vehicle.pos_node_id)
        return None
