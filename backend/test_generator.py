"""
测试数据生成器 - 为新能源物流调度系统生成仿真场景

本模块实现:
1. 根据规模生成网格状路网
2. 使用泊松过程生成任务流
3. 生成车辆初始状态
4. 场景的序列化与反序列化
"""

import json
import math
import random
from typing import Dict, List, Any

from config import (
    MAP_GRID_WIDTH_SMALL,
    MAP_GRID_HEIGHT_SMALL,
    MAP_GRID_WIDTH_MEDIUM,
    MAP_GRID_HEIGHT_MEDIUM,
    MAP_GRID_WIDTH_LARGE,
    MAP_GRID_HEIGHT_LARGE,
    MAP_PERTURBATION,
    POISSON_LAMBDA_SMALL,
    POISSON_LAMBDA_MEDIUM,
    POISSON_LAMBDA_LARGE,
    DEFAULT_NUM_VEHICLES,
    DEFAULT_NUM_TASKS,
    SIMULATION_DURATION_MINUTES,
    TASK_WEIGHT_MIN,
    TASK_WEIGHT_MAX,
    TASK_REWARD_BASE,
    TASK_REWARD_WEIGHT_FACTOR,
    TASK_DEADLINE_BUFFER,
    BATTERY_CONSUMPTION_BASE,
    SAFETY_FACTOR,
)
from models import Node, Edge, Task, Vehicle, ChargingStation, NodeType
from graph_engine import RoadNetwork


def generate_grid_like_map(size: str = "medium") -> RoadNetwork:
    """
    根据规模生成网格状路网。

    规模定义:
        small:  6x6 网格, 3 充电站, 5  辆车
        medium: 10x10网格, 5 充电站, 10 辆车
        large:  15x15网格, 8 充电站, 12 辆车
    """
    network = RoadNetwork()
    if size == "small":
        grid_w, grid_h = MAP_GRID_WIDTH_SMALL, MAP_GRID_HEIGHT_SMALL
    elif size == "medium":
        grid_w, grid_h = MAP_GRID_WIDTH_MEDIUM, MAP_GRID_HEIGHT_MEDIUM
    elif size == "large":
        grid_w, grid_h = MAP_GRID_WIDTH_LARGE, MAP_GRID_HEIGHT_LARGE
    else:
        raise ValueError(f"不支持的地图规模: {size}")

    network.build_grid_like_polygon(grid_w, grid_h, perturbation=MAP_PERTURBATION)
    return network


def generate_task_stream(
    network: RoadNetwork,
    duration_minutes: int = SIMULATION_DURATION_MINUTES,
    lambda_rate: float = 0.15,
    target_count: int = DEFAULT_NUM_TASKS,
) -> List[Task]:
    """
    使用泊松过程生成任务链。

    参数:
        network: 路网对象
        duration_minutes: 仿真总时长（分钟）
        lambda_rate: 泊松到达率
        target_count: 目标任务数量上限

    返回:
        按 create_time 排序的 Task 列表
    """
    task_list: List[Task] = []
    current_time = 0
    task_id = 0

    pickup_nodes = network.get_nodes_by_type(NodeType.PICKUP)
    delivery_nodes = network.get_nodes_by_type(NodeType.DELIVERY)

    if not pickup_nodes or not delivery_nodes:
        raise ValueError("路网中缺少 PICKUP 或 DELIVERY 类型节点")

    while current_time < duration_minutes and len(task_list) < target_count:
        # 指数分布间隔
        interval = random.expovariate(lambda_rate)
        current_time += max(1, int(interval))
        if current_time >= duration_minutes:
            break

        pickup_node = random.choice(pickup_nodes)
        delivery_node = random.choice(delivery_nodes)
        weight_kg = random.uniform(TASK_WEIGHT_MIN, TASK_WEIGHT_MAX)

        # 估算距离用于计算deadline
        distance = network.get_distance(pickup_node, delivery_node)
        # deadline = current_time + 预计行驶时间 * 1.5 + 30分钟缓冲
        # 假设平均速度 60km/h -> distance/60 小时 -> *60 分钟
        travel_est = int(distance * 60 / 60 * 1.5)
        deadline = current_time + travel_est + TASK_DEADLINE_BUFFER

        reward_base = TASK_REWARD_BASE + weight_kg * TASK_REWARD_WEIGHT_FACTOR + random.uniform(0, 20)

        task = Task(
            id=task_id,
            create_time=current_time,
            pickup_node_id=pickup_node,
            delivery_node_id=delivery_node,
            weight_kg=round(weight_kg, 2),
            deadline=deadline,
            reward_base=round(reward_base, 2),
        )
        task_list.append(task)
        task_id += 1

    # 按创建时间排序
    task_list.sort(key=lambda t: t.create_time)
    return task_list


def generate_vehicles(num: int, warehouse_node: int) -> List[Vehicle]:
    """
    生成指定数量的车辆，初始位置在仓库节点。

    参数:
        num: 车辆数量
        warehouse_node: 仓库节点ID

    返回:
        Vehicle 列表
    """
    vehicles: List[Vehicle] = []
    for i in range(num):
        vehicle = Vehicle(
            id=i,
            pos_node_id=warehouse_node,
            world_x=0.0,
            world_y=0.0,
        )
        vehicles.append(vehicle)
    return vehicles


def generate_scenario(size: str = "medium") -> Dict[str, Any]:
    """
    生成完整仿真场景。

    返回字典包含:
        map: RoadNetwork 对象
        vehicles: List[Vehicle]
        tasks: List[Task]
        stations: List[ChargingStation]
        warehouse_node_id: int
    """
    network = generate_grid_like_map(size)

    warehouse_node_id = network.get_nodes_by_type(NodeType.WAREHOUSE)[0]
    station_node_ids = network.get_nodes_by_type(NodeType.STATION)

    # 车辆数量根据规模调整
    if size == "small":
        num_vehicles = 5
        lambda_rate = POISSON_LAMBDA_SMALL
    elif size == "medium":
        num_vehicles = 10
        lambda_rate = POISSON_LAMBDA_MEDIUM
    elif size == "large":
        num_vehicles = 12
        lambda_rate = POISSON_LAMBDA_LARGE
    else:
        num_vehicles = DEFAULT_NUM_VEHICLES
        lambda_rate = POISSON_LAMBDA_MEDIUM

    vehicles = generate_vehicles(num_vehicles, warehouse_node_id)
    tasks = generate_task_stream(network, lambda_rate=lambda_rate)

    # 创建充电站对象
    stations: List[ChargingStation] = []
    for idx, sid in enumerate(station_node_ids):
        station = ChargingStation(id=idx, node_id=sid)
        stations.append(station)

    return {
        "map": network,
        "vehicles": vehicles,
        "tasks": tasks,
        "stations": stations,
        "warehouse_node_id": warehouse_node_id,
    }


def save_scenario(scenario: Dict[str, Any], filepath: str) -> None:
    """
    将场景序列化为 JSON 文件。
    注意: RoadNetwork 对象会被转换为可序列化的字典结构。
    """
    network: RoadNetwork = scenario["map"]
    data = {
        "nodes": [node.model_dump() for node in network.nodes.values()],
        "edges": [edge.model_dump() for edge in network.edges_map.values()],
        "vehicles": [v.model_dump() for v in scenario["vehicles"]],
        "tasks": [t.model_dump() for t in scenario["tasks"]],
        "stations": [s.model_dump() for s in scenario["stations"]],
        "warehouse_node_id": scenario["warehouse_node_id"],
    }
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def load_scenario(filepath: str) -> Dict[str, Any]:
    """
    从 JSON 文件反序列化场景，并重建 RoadNetwork 对象。
    """
    with open(filepath, "r", encoding="utf-8") as f:
        data = json.load(f)

    network = RoadNetwork()
    for n in data["nodes"]:
        node = Node(**n)
        network.nodes[node.id] = node
        network._adj.setdefault(node.id, [])
        network._next_node_id = max(network._next_node_id, node.id + 1)

    for e in data["edges"]:
        edge = Edge(**e)
        network.add_edge(edge.u, edge.v, edge.distance, edge.base_speed)

    vehicles = [Vehicle(**v) for v in data["vehicles"]]
    tasks = [Task(**t) for t in data["tasks"]]
    stations = [ChargingStation(**s) for s in data["stations"]]

    return {
        "map": network,
        "vehicles": vehicles,
        "tasks": tasks,
        "stations": stations,
        "warehouse_node_id": data["warehouse_node_id"],
    }
