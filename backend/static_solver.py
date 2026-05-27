"""
静态全局最优求解器模块
提供两种求解手段：
1. PuLP + CBC 精确求解（小规模，< 30 节点）
2. 遗传算法（GA）近似求解（中大规模）
3. Q-Learning 强化学习调度器训练
"""

import copy
import json
import math
import os
import random
from typing import Dict, List, Optional, Tuple

import numpy as np

from config import (
    GA_POPULATION_SIZE,
    GA_GENERATIONS,
    GA_CROSSOVER_RATE,
    GA_MUTATION_RATE,
    GA_ELITE_COUNT,
    GA_TIMEOUT_SECONDS,
    RL_LEARNING_RATE,
    RL_DISCOUNT_FACTOR,
    RL_EPSILON_START,
    RL_EPSILON_MIN,
    RL_EPSILON_DECAY,
    RL_EPISODES,
    BASE_DIR,
    TASK_REWARD_BASE,
    TASK_TIME_PENALTY_RATE,
    BATTERY_CONSUMPTION_BASE,
    BATTERY_CONSUMPTION_LOAD_FACTOR,
    SAFETY_FACTOR,
    VEHICLE_SPEED_KMH,
)
from models import Vehicle, Task, ChargingStation, VehicleStatus, TaskStatus, ComparisonResultDTO


# ==============================================================================
# PuLP 精确求解器（小规模）
# ==============================================================================

class PuLPSolver:
    """基于 PuLP + CBC 的 MILP 精确求解器，适用于小规模实例。"""

    def __init__(self):
        try:
            import pulp
            self.pulp = pulp
            self.available = True
        except ImportError:
            self.available = False

    def build_model(
        self,
        tasks: List[Task],
        vehicles: List[Vehicle],
        network,
    ):
        if not self.available:
            raise RuntimeError("PuLP 未安装")

        pulp = self.pulp
        model = pulp.LpProblem("E_VRP", pulp.LpMaximize)

        K = range(len(vehicles))
        T = range(len(tasks))
        node_ids = list(network.nodes.keys())
        N = range(len(node_ids))
        node_index = {nid: i for i, nid in enumerate(node_ids)}

        # 距离矩阵
        dist_matrix = {}
        for i, ni in enumerate(node_ids):
            for j, nj in enumerate(node_ids):
                if i == j:
                    dist_matrix[(i, j)] = 0.0
                else:
                    _, d = network.get_shortest_path(ni, nj)
                    dist_matrix[(i, j)] = d if d != float("inf") else 9999.0

        # 决策变量
        x = pulp.LpVariable.dicts(
            "x", (K, N, N), lowBound=0, upBound=1, cat="Binary"
        )
        y = pulp.LpVariable.dicts(
            "y", (K, T), lowBound=0, upBound=1, cat="Binary"
        )
        u = pulp.LpVariable.dicts(
            "u", (K, N), lowBound=0, cat="Continuous"
        )
        q = pulp.LpVariable.dicts(
            "q", (K, N), lowBound=0, cat="Continuous"
        )
        s = pulp.LpVariable.dicts(
            "s", (K, N), lowBound=0, cat="Continuous"
        )

        # 目标函数：最大化总收益 - 行驶成本 - 充电成本
        travel_cost_rate = 1.0
        model += (
            pulp.lpSum(
                y[k][t] * tasks[t].reward_base for k in K for t in T
            )
            - pulp.lpSum(
                x[k][i][j] * dist_matrix[(i, j)] * travel_cost_rate
                for k in K for i in N for j in N
            )
        ), "TotalProfit"

        warehouse_idx = 0
        for nid, node in network.nodes.items():
            if node.type.value == "WAREHOUSE":
                warehouse_idx = node_index[nid]
                break

        M = 10000.0

        for k in K:
            # 每辆车从仓库出发并回到仓库
            model += (
                pulp.lpSum(x[k][warehouse_idx][j] for j in N if j != warehouse_idx) == 1
            )
            model += (
                pulp.lpSum(x[k][i][warehouse_idx] for i in N if i != warehouse_idx) == 1
            )

            # 流量守恒
            for n in N:
                if n == warehouse_idx:
                    continue
                model += (
                    pulp.lpSum(x[k][i][n] for i in N)
                    == pulp.lpSum(x[k][n][j] for j in N)
                )

            # 载重上限
            for n in N:
                model += s[k][n] <= vehicles[k].max_load_kg

            # 电量非负
            for n in N:
                model += q[k][n] >= 0

            # 时间一致性（MTZ）
            for i in N:
                for j in N:
                    if i == j:
                        continue
                    model += (
                        u[k][j]
                        >= u[k][i]
                        + dist_matrix[(i, j)] / VEHICLE_SPEED_KMH * 60
                        - M * (1 - x[k][i][j])
                    )

        # 任务唯一分配
        for t in T:
            model += pulp.lpSum(y[k][t] for k in K) <= 1

        # 任务与路径关联（简化版：若车辆k负责任务t，则路径中必须经过 pickup 和 delivery）
        # 由于完整建模过于复杂，小规模下用简化约束保证基本可行性
        for k in K:
            for t in T:
                pickup_idx = node_index[tasks[t].pickup_node_id]
                delivery_idx = node_index[tasks[t].delivery_node_id]
                model += (
                    u[k][pickup_idx] <= u[k][delivery_idx] + M * (1 - y[k][t])
                )

        return model, x, y, u, q, s

    def solve(
        self,
        tasks: List[Task],
        vehicles: List[Vehicle],
        network,
    ) -> Tuple[float, Dict]:
        if not self.available:
            return 0.0, {}

        model, _, _, _, _, _ = self.build_model(tasks, vehicles, network)
        solver = self.pulp.PULP_CBC_CMD(msg=0, timeLimit=GA_TIMEOUT_SECONDS)
        model.solve(solver)

        if model.status != 1:  # 1 = Optimal
            return 0.0, {}

        return model.objective.value(), {}


# ==============================================================================
# 遗传算法求解器（中大规模）
# ==============================================================================

class GASolver:
    """遗传算法近似求解器，适用于中大规模 E-VRP。"""

    def __init__(
        self,
        population_size: int = GA_POPULATION_SIZE,
        generations: int = GA_GENERATIONS,
        crossover_rate: float = GA_CROSSOVER_RATE,
        mutation_rate: float = GA_MUTATION_RATE,
        elite_count: int = GA_ELITE_COUNT,
    ):
        self.population_size = population_size
        self.generations = generations
        self.crossover_rate = crossover_rate
        self.mutation_rate = mutation_rate
        self.elite_count = elite_count

    def encode_chromosome(
        self, tasks: List[Task], vehicles: List[Vehicle]
    ) -> List[int]:
        """染色体编码：每个基因表示负责任务的车辆编号，-1 表示放弃。"""
        chromosome = []
        for _ in tasks:
            if random.random() < 0.1:
                chromosome.append(-1)
            else:
                chromosome.append(random.randint(0, len(vehicles) - 1))
        return chromosome

    def decode_chromosome(
        self,
        chromosome: List[int],
        tasks: List[Task],
        vehicles: List[Vehicle],
        network,
    ) -> Dict:
        """解码为路径方案：每辆车用最近邻启发式确定访问顺序。"""
        vehicle_tasks = {v.id: [] for v in vehicles}
        for t_idx, v_idx in enumerate(chromosome):
            if v_idx >= 0:
                vehicle_tasks[vehicles[v_idx].id].append(tasks[t_idx])

        solution = {"vehicle_routes": {}, "total_distance": 0.0, "score": 0.0}
        for v in vehicles:
            t_list = vehicle_tasks[v.id]
            if not t_list:
                continue
            # 最近邻排序
            route = []
            current = v.pos_node_id
            unvisited = set(range(len(t_list)))
            while unvisited:
                best_idx = min(
                    unvisited,
                    key=lambda i: network.get_shortest_path(
                        current, t_list[i].pickup_node_id
                    )[1],
                )
                task = t_list[best_idx]
                route.append(("pickup", task))
                route.append(("delivery", task))
                current = task.delivery_node_id
                unvisited.remove(best_idx)
            solution["vehicle_routes"][v.id] = route
        return solution

    def select_parents(
        self, population: List[List[int]], fitness_scores: List[float]
    ) -> Tuple[List[int], List[int]]:
        """锦标赛选择。"""
        def tournament():
            contenders = random.sample(range(len(population)), min(3, len(population)))
            return max(contenders, key=lambda i: fitness_scores[i])
        return population[tournament()], population[tournament()]

    def crossover(
        self, p1: List[int], p2: List[int]
    ) -> Tuple[List[int], List[int]]:
        """顺序交叉（OX）。"""
        if random.random() > self.crossover_rate or len(p1) < 2:
            return p1[:], p2[:]
        size = len(p1)
        a, b = sorted(random.sample(range(size), 2))
        c1 = [-1] * size
        c2 = [-1] * size
        c1[a:b] = p1[a:b]
        c2[a:b] = p2[a:b]

        def fill(child, parent):
            used = set(child[a:b])
            idx = b % size
            for gene in parent[b:] + parent[:b]:
                if gene not in used:
                    child[idx] = gene
                    idx = (idx + 1) % size
                    if idx == a:
                        break
            return child

        return fill(c1, p2), fill(c2, p1)

    def mutate(self, chromosome: List[int], num_vehicles: int) -> List[int]:
        """交换变异 + 重分配变异。"""
        ch = chromosome[:]
        if random.random() < self.mutation_rate and len(ch) >= 2:
            i, j = random.sample(range(len(ch)), 2)
            ch[i], ch[j] = ch[j], ch[i]
        if random.random() < self.mutation_rate:
            idx = random.randint(0, len(ch) - 1)
            ch[idx] = random.randint(-1, num_vehicles - 1)
        return ch

    def evaluate_fitness(
        self,
        chromosome: List[int],
        tasks: List[Task],
        vehicles: List[Vehicle],
        network,
    ) -> float:
        """适应度 = 总收益 - 空驶惩罚 - 电量死亡惩罚 - 超时惩罚。"""
        score = 0.0
        penalty = 0.0
        vehicle_tasks = {v.id: [] for v in vehicles}
        for t_idx, v_idx in enumerate(chromosome):
            if v_idx >= 0:
                vehicle_tasks[vehicles[v_idx].id].append(tasks[t_idx])

        for v in vehicles:
            t_list = vehicle_tasks[v.id]
            if not t_list:
                continue
            dist_sum = 0.0
            current = v.pos_node_id
            battery = v.battery_kwh
            time_acc = 0.0
            for task in t_list:
                # 取货
                d1 = network.get_shortest_path(current, task.pickup_node_id)[1]
                dist_sum += d1
                time_acc += d1 / VEHICLE_SPEED_KMH * 60
                load_factor = 1.0 + (task.weight_kg / v.max_load_kg) * BATTERY_CONSUMPTION_LOAD_FACTOR
                battery -= d1 * BATTERY_CONSUMPTION_BASE * load_factor
                if battery < 0:
                    penalty += 5000.0
                # 送货
                d2 = network.get_shortest_path(task.pickup_node_id, task.delivery_node_id)[1]
                dist_sum += d2
                time_acc += d2 / VEHICLE_SPEED_KMH * 60
                battery -= d2 * BATTERY_CONSUMPTION_BASE * load_factor
                if battery < 0:
                    penalty += 5000.0
                # 收益
                reward = task.reward_base
                if time_acc > task.deadline:
                    reward -= (time_acc - task.deadline) * TASK_TIME_PENALTY_RATE
                score += max(0, reward)
                current = task.delivery_node_id
            penalty += dist_sum * 0.5
        return score - penalty

    def run(
        self,
        tasks: List[Task],
        vehicles: List[Vehicle],
        network,
    ) -> Tuple[float, List[int], Dict]:
        """遗传算法主循环。"""
        population = [
            self.encode_chromosome(tasks, vehicles)
            for _ in range(self.population_size)
        ]
        best_chromosome = None
        best_fitness = float("-inf")

        for gen in range(self.generations):
            fitness_scores = [
                self.evaluate_fitness(ch, tasks, vehicles, network)
                for ch in population
            ]

            # 精英保留
            sorted_idx = sorted(
                range(len(population)), key=lambda i: fitness_scores[i], reverse=True
            )
            if fitness_scores[sorted_idx[0]] > best_fitness:
                best_fitness = fitness_scores[sorted_idx[0]]
                best_chromosome = population[sorted_idx[0]][:]

            new_population = [population[i][:] for i in sorted_idx[:self.elite_count]]

            while len(new_population) < self.population_size:
                p1, p2 = self.select_parents(population, fitness_scores)
                c1, c2 = self.crossover(p1, p2)
                c1 = self.mutate(c1, len(vehicles))
                c2 = self.mutate(c2, len(vehicles))
                new_population.append(c1)
                if len(new_population) < self.population_size:
                    new_population.append(c2)

            population = new_population

        decoded = self.decode_chromosome(best_chromosome, tasks, vehicles, network)
        return best_fitness, best_chromosome, decoded


# ==============================================================================
# Q-Learning 强化学习训练器
# ==============================================================================

class RLTrainer:
    """基于 Q-Learning 的调度策略训练器。"""

    def __init__(self):
        self.lr = RL_LEARNING_RATE
        self.gamma = RL_DISCOUNT_FACTOR
        self.epsilon = RL_EPSILON_START
        self.epsilon_min = RL_EPSILON_MIN
        self.epsilon_decay = RL_EPSILON_DECAY
        self.q_table: Dict[str, List[float]] = {}
        self.actions = [0, 1, 2]  # Nearest, MaxReward, Collaborative

    def _discretize_state(
        self,
        idle_vehicles: int,
        pending_tasks: int,
        avg_battery: float,
        current_time: int,
    ) -> str:
        v_level = min(idle_vehicles // 2, 3)
        t_level = min(pending_tasks // 3, 3)
        b_level = 0 if avg_battery > 60 else (1 if avg_battery > 30 else 2)
        hour = (current_time // 60) % 24
        is_peak = 1 if any(start <= hour <= end for start, end in [(7, 9), (17, 19)]) else 0
        return f"{v_level}_{t_level}_{b_level}_{is_peak}"

    def _get_q(self, state: str) -> List[float]:
        if state not in self.q_table:
            self.q_table[state] = [0.0, 0.0, 0.0]
        return self.q_table[state]

    def train_episode(
        self,
        engine,
        max_time: int = 300,
    ) -> float:
        """单轮训练：运行一次仿真并更新 Q-Table。"""
        from scheduler import NearestFirstScheduler, MaxRewardScheduler, CollaborativeScheduler

        schedulers = [
            NearestFirstScheduler(),
            MaxRewardScheduler(),
            CollaborativeScheduler(),
        ]

        total_reward = 0.0
        prev_score = 0.0
        state = None
        action = None

        # 重置引擎
        engine.current_time = 0
        engine.score = 0.0
        for v in engine.vehicles:
            v.status = VehicleStatus.IDLE
            v.battery_kwh = v.battery_capacity_kwh
            v.current_load_kg = 0.0
            v.route_node_ids = []
            v.target_task_id = None

        for t in engine.all_tasks:
            t.status = TaskStatus.PENDING
            t.assign_time = None
            t.completion_time = None
            t.assigned_vehicle_id = None

        engine.pending_tasks = []
        engine.completed_tasks = []
        engine.failed_tasks = []

        while engine.current_time < max_time:
            idle_count = len([v for v in engine.vehicles if v.status == VehicleStatus.IDLE])
            pending_count = len(engine.pending_tasks)
            avg_battery = (
                sum(v.battery_percent() for v in engine.vehicles) / len(engine.vehicles)
                if engine.vehicles else 0.0
            )
            new_state = self._discretize_state(idle_count, pending_count, avg_battery, engine.current_time)
            q_values = self._get_q(new_state)

            # ε-greedy 选择动作
            if random.random() < self.epsilon:
                new_action = random.choice(self.actions)
            else:
                new_action = q_values.index(max(q_values))

            # 执行一步仿真（使用选中的调度器）
            engine.scheduler = schedulers[new_action]
            engine.step()

            # 计算奖励
            score_delta = engine.score - prev_score
            timeout_penalty = len(engine.failed_tasks) * 50.0
            idle_penalty = idle_count * 0.5
            reward = score_delta - timeout_penalty - idle_penalty
            total_reward += reward

            # Q-Learning 更新
            if state is not None:
                old_q = self._get_q(state)[action]
                next_max = max(self._get_q(new_state))
                self.q_table[state][action] = old_q + self.lr * (
                    reward + self.gamma * next_max - old_q
                )

            state = new_state
            action = new_action
            prev_score = engine.score

        # ε 衰减
        self.epsilon = max(self.epsilon_min, self.epsilon * self.epsilon_decay)
        return total_reward

    def train(
        self,
        engine,
        episodes: int = RL_EPISODES,
    ):
        """训练多轮。"""
        print(f"[RL] 开始训练 {episodes} 轮...")
        for ep in range(episodes):
            total_r = self.train_episode(engine)
            if (ep + 1) % 500 == 0:
                print(f"[RL] Episode {ep + 1}/{episodes}, ε={self.epsilon:.3f}, reward={total_r:.1f}")
        print("[RL] 训练完成")

    def save_qtable(self, filepath: str):
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(self.q_table, f, ensure_ascii=False, indent=2)

    def load_qtable(self, filepath: str):
        if os.path.exists(filepath):
            with open(filepath, "r", encoding="utf-8") as f:
                self.q_table = json.load(f)


# ==============================================================================
# 对比分析
# ==============================================================================

def compare_results(
    dynamic_score: float,
    dynamic_completed: int,
    static_score: float,
    static_completed: int,
) -> ComparisonResultDTO:
    """生成动态策略与静态最优的对比结果。"""
    gap = 0.0
    if static_score > 0:
        gap = (static_score - dynamic_score) / static_score * 100.0

    analysis = (
        f"动态策略相比静态最优有 {gap:.1f}% 的收益差距。"
        f"动态完成 {dynamic_completed} 个任务，静态完成 {static_completed} 个任务。"
        "差距主要来源于：1) 动态策略无法预知未来任务，导致车辆空驶或提前回仓；"
        "2) 充电决策缺乏全局视角，可能选择次优充电站；"
        "3) 任务到达的随机性增加了系统不确定性。"
    )

    return ComparisonResultDTO(
        dynamic_score=dynamic_score,
        static_score=static_score,
        dynamic_completed=dynamic_completed,
        static_completed=static_completed,
        gap_percent=gap,
        analysis=analysis,
    )
