"""
图算法引擎 - 新能源物流调度系统的核心路网与路径计算模块

本模块实现:
1. 基于邻接表的路网存储结构
2. 基于 heapq 的 Dijkstra 最短路径算法
3. Floyd-Warshall 全源最短路径
4. 网格状多边形地图生成（含并查集连通性检查）
5. 拥堵模型与动态通行时间计算
6. 最近充电站查询
"""

import heapq
import math
import random
from typing import Dict, List, Optional, Tuple, Any

from config import (
    MAP_SPACING,
    MAP_EDGE_DENSITY,
    PEAK_HOURS,
    CONGESTION_LEVELS,
)
from models import Node, Edge, NodeType


class DisjointSet:
    """并查集（Union-Find），用于检查图连通性"""

    def __init__(self, n: int):
        self.parent = list(range(n))
        self.rank = [0] * n

    def find(self, x: int) -> int:
        """带路径压缩的查找"""
        if self.parent[x] != x:
            self.parent[x] = self.find(self.parent[x])
        return self.parent[x]

    def union(self, x: int, y: int) -> bool:
        """按秩合并，返回是否发生了合并"""
        rx, ry = self.find(x), self.find(y)
        if rx == ry:
            return False
        if self.rank[rx] < self.rank[ry]:
            rx, ry = ry, rx
        self.parent[ry] = rx
        if self.rank[rx] == self.rank[ry]:
            self.rank[rx] += 1
        return True

    def count_components(self) -> int:
        """返回当前连通分量个数"""
        roots = set()
        for i in range(len(self.parent)):
            roots.add(self.find(i))
        return len(roots)


class RoadNetwork:
    """
    路网类：管理节点、边，并提供路径规划、拥堵计算、地图生成等功能。

    属性:
        nodes: Dict[int, Node] - 节点ID到Node对象的映射
        edges_map: Dict[Tuple[int,int], Edge] - (u,v)到Edge对象的映射（u<v）
        _adj: Dict[int, List[Tuple[int, float]]] - 邻接表，存储邻居节点ID和边权（分钟）
    """

    def __init__(self):
        self.nodes: Dict[int, Node] = {}
        self.edges_map: Dict[Tuple[int, int], Edge] = {}
        self._adj: Dict[int, List[Tuple[int, float]]] = {}
        self._next_node_id = 0

    # ==================== 基础增删查 ====================

    def add_node(self, node_id: int, x: float, y: float, node_type: NodeType = NodeType.INTERSECTION) -> Node:
        """添加节点到路网"""
        node = Node(id=node_id, x=x, y=y, type=node_type)
        self.nodes[node_id] = node
        if node_id not in self._adj:
            self._adj[node_id] = []
        self._next_node_id = max(self._next_node_id, node_id + 1)
        return node

    def add_edge(self, u: int, v: int, distance: float, base_speed: float = 60.0, capacity: float = 1.0) -> Edge:
        """
        添加无向边（双向）。
        边权在运行期根据拥堵动态计算，这里只存储静态属性。
        """
        if u not in self.nodes or v not in self.nodes:
            raise ValueError(f"节点 {u} 或 {v} 不存在")
        if u == v:
            raise ValueError("自环边不允许")

        # 保证 edges_map 的 key 有序
        key = (u, v) if u < v else (v, u)
        edge = Edge(u=u, v=v, distance=distance, base_speed=base_speed)
        self.edges_map[key] = edge

        # 双向邻接表（初始边权按 base_speed 计算，后续查询会重新算）
        weight = self._compute_edge_weight(edge, 0, 0)  # 默认无拥堵、非高峰
        if v not in [n for n, _ in self._adj.get(u, [])]:
            self._adj.setdefault(u, []).append((v, weight))
        if u not in [n for n, _ in self._adj.get(v, [])]:
            self._adj.setdefault(v, []).append((u, weight))
        return edge

    def get_edge(self, u: int, v: int) -> Optional[Edge]:
        """根据两端节点ID返回边对象"""
        key = (u, v) if u < v else (v, u)
        return self.edges_map.get(key)

    def _compute_edge_weight(self, edge: Edge, congestion: int, time_of_day: Optional[int]) -> float:
        """计算单条边的通行时间（分钟）"""
        # 高峰速度折扣
        is_peak = False
        if time_of_day is not None:
            for start, end in PEAK_HOURS:
                if start <= (time_of_day % 1440) / 60 <= end:
                    is_peak = True
                    break
        speed_factor = 0.6 if is_peak else 1.0
        # 拥堵折扣
        congestion_factor = 1.0 - congestion * 0.15
        actual_speed = edge.base_speed * speed_factor * congestion_factor
        actual_speed = max(1.0, actual_speed)  # 防止除零
        minutes = (edge.distance / actual_speed) * 60.0
        return minutes

    def get_node(self, node_id: int) -> Optional[Node]:
        """根据节点ID返回节点对象"""
        return self.nodes.get(node_id)

    def get_neighbors(self, node_id: int) -> List[int]:
        """返回相邻节点ID列表"""
        return [n for n, _ in self._adj.get(node_id, [])]

    def get_nodes_by_type(self, node_type: NodeType) -> List[int]:
        """按类型返回节点ID列表"""
        return [nid for nid, node in self.nodes.items() if node.type == node_type]

    def get_distance(self, u: int, v: int) -> float:
        """计算两节点间的欧几里得距离（km）"""
        if u not in self.nodes or v not in self.nodes:
            raise ValueError("节点不存在")
        nu, nv = self.nodes[u], self.nodes[v]
        return math.hypot(nu.x - nv.x, nu.y - nv.y)

    def get_congestion_level(self, u: int, v: int, current_time: int) -> int:
        """
        根据时间和伪随机哈希返回拥堵等级 0-3。
        保证同一时刻同一条边结果稳定。
        """
        key = (min(u, v), max(u, v), current_time // 15)
        # 用哈希种子保证可复现的"随机"拥堵
        rng = random.Random(hash(key))
        base = rng.randint(0, CONGESTION_LEVELS - 1)
        # 高峰期整体拥堵提升1级
        hour = (current_time % 1440) / 60
        is_peak = any(start <= hour <= end for start, end in PEAK_HOURS)
        if is_peak:
            base = min(CONGESTION_LEVELS - 1, base + 1)
        return base

    def get_travel_time(self, u: int, v: int, current_time: int) -> float:
        """返回从u到v在当前时刻的预计通行时间（分钟）"""
        key = (u, v) if u < v else (v, u)
        edge = self.edges_map.get(key)
        if edge is None:
            raise ValueError(f"边 ({u},{v}) 不存在")
        congestion = self.get_congestion_level(u, v, current_time)
        return self._compute_edge_weight(edge, congestion, current_time)

    # ==================== 最短路径算法 ====================

    def get_shortest_path(self, source: int, target: int, time_of_day: Optional[int] = None) -> Tuple[List[int], float]:
        """
        使用 heapq 实现 Dijkstra 算法求最短路径。

        参数:
            source: 起点节点ID
            target: 终点节点ID
            time_of_day: 当前仿真时间（分钟），用于计算拥堵和高峰折扣

        返回:
            (path_node_list, total_cost_minutes)
        """
        if source not in self.nodes or target not in self.nodes:
            raise ValueError("起点或终点不存在")
        if source == target:
            return ([source], 0.0)

        # 初始化距离表和前驱表
        dist: Dict[int, float] = {nid: float('inf') for nid in self.nodes}
        prev: Dict[int, Optional[int]] = {nid: None for nid in self.nodes}
        dist[source] = 0.0

        # 优先队列: (累计距离, 节点ID)
        heap = [(0.0, source)]
        visited = set()

        while heap:
            d_u, u = heapq.heappop(heap)
            if u in visited:
                continue
            visited.add(u)
            if u == target:
                break

            for v, _ in self._adj.get(u, []):
                key = (u, v) if u < v else (v, u)
                edge = self.edges_map[key]
                congestion = self.get_congestion_level(u, v, time_of_day or 0)
                weight = self._compute_edge_weight(edge, congestion, time_of_day)
                new_dist = d_u + weight
                if new_dist < dist[v]:
                    dist[v] = new_dist
                    prev[v] = u
                    heapq.heappush(heap, (new_dist, v))

        if dist[target] == float('inf'):
            return ([], float('inf'))

        # 回溯路径
        path = []
        cur = target
        while cur is not None:
            path.append(cur)
            cur = prev[cur]
        path.reverse()
        return (path, dist[target])

    def get_all_pairs_shortest_paths(self) -> Dict[Tuple[int, int], Tuple[List[int], float]]:
        """
        小规模(<50节点)使用 Floyd-Warshall 算法计算全源最短路径。
        返回 Dict[(u,v), (path, cost)]，包含所有可达点对。
        """
        n = len(self.nodes)
        if n >= 50:
            raise ValueError("节点数>=50，不建议使用Floyd-Warshall")

        node_list = sorted(self.nodes.keys())
        idx_map = {nid: i for i, nid in enumerate(node_list)}
        size = n

        # 初始化距离矩阵和前驱矩阵
        INF = float('inf')
        dist_mat = [[INF] * size for _ in range(size)]
        next_mat = [[-1] * size for _ in range(size)]

        for i in range(size):
            dist_mat[i][i] = 0.0
            next_mat[i][i] = i

        # 填充边
        for u, neighbors in self._adj.items():
            iu = idx_map[u]
            for v, w in neighbors:
                iv = idx_map[v]
                if w < dist_mat[iu][iv]:
                    dist_mat[iu][iv] = w
                    next_mat[iu][iv] = iv

        # Floyd-Warshall
        for k in range(size):
            for i in range(size):
                if dist_mat[i][k] == INF:
                    continue
                for j in range(size):
                    if dist_mat[k][j] == INF:
                        continue
                    if dist_mat[i][j] > dist_mat[i][k] + dist_mat[k][j]:
                        dist_mat[i][j] = dist_mat[i][k] + dist_mat[k][j]
                        next_mat[i][j] = next_mat[i][k]

        result: Dict[Tuple[int, int], Tuple[List[int], float]] = {}
        for u in node_list:
            for v in node_list:
                iu, iv = idx_map[u], idx_map[v]
                if dist_mat[iu][iv] == INF:
                    continue
                # 重建路径
                path = []
                cur = iu
                path.append(node_list[cur])
                while cur != iv:
                    cur = next_mat[cur][iv]
                    if cur == -1:
                        break
                    path.append(node_list[cur])
                result[(u, v)] = (path, dist_mat[iu][iv])
        return result

    # ==================== 充电站查询 ====================

    def get_nearest_station(self, node_id: int, current_battery_kwh: float = float("inf"), min_threshold: float = 0.0) -> List[int]:
        """
        返回从当前节点能到达的最近充电站列表（按距离排序）。
        能到达的定义：到该充电站的最短路径距离对应的耗电量 <= current_battery_kwh - min_threshold。

        参数:
            node_id: 当前节点ID
            current_battery_kwh: 当前电量(kWh)
            min_threshold: 最低保留电量(kWh)
        """
        from config import BATTERY_CONSUMPTION_BASE, SAFETY_FACTOR

        if node_id not in self.nodes:
            raise ValueError("节点不存在")

        stations = self.get_nodes_by_type(NodeType.STATION)
        reachable = []
        for sid in stations:
            path, cost_min = self.get_shortest_path(node_id, sid)
            if not path:
                continue
            # 估算耗电: 距离km * 基础耗电 * 安全系数
            distance_km = 0.0
            for i in range(len(path) - 1):
                distance_km += self.get_distance(path[i], path[i + 1])
            required_kwh = distance_km * BATTERY_CONSUMPTION_BASE * SAFETY_FACTOR
            if required_kwh <= current_battery_kwh - min_threshold:
                reachable.append((sid, distance_km))

        reachable.sort(key=lambda x: x[1])
        return [sid for sid, _ in reachable]

    # ==================== 地图生成 ====================

    def build_grid_like_polygon(self, grid_w: int, grid_h: int, perturbation: float = 0.3) -> Dict[str, Any]:
        """
        生成网格状多边形路网。

        步骤:
            a. 生成 (grid_w+1)*(grid_h+1) 个网格节点，坐标为整数网格点乘以 MAP_SPACING(10km)
            b. 对每个节点坐标加入随机扰动
            c. 横向和纵向连接相邻节点形成基础边
            d. 随机添加15%的对角线边
            e. 使用并查集检查连通性，若不连通则添加边直到连通
            f. 计算每条边欧几里得距离作为权重
            g. 随机选择2-3个非边界节点作为充电站，1个中心节点作为仓库，其余为客户点

        返回:
            字典，包含 warehouse_node_id, station_node_ids 等生成信息
        """
        self.nodes.clear()
        self.edges_map.clear()
        self._adj.clear()
        self._next_node_id = 0

        cols, rows = grid_w + 1, grid_h + 1
        total_nodes = cols * rows
        node_id_grid = [[-1] * rows for _ in range(cols)]

        # a. 生成网格节点
        for i in range(cols):
            for j in range(rows):
                nid = self._next_node_id
                self._next_node_id += 1
                node_id_grid[i][j] = nid
                base_x = i * MAP_SPACING
                base_y = j * MAP_SPACING
                # b. 随机扰动
                dx = random.uniform(-perturbation, perturbation) * MAP_SPACING
                dy = random.uniform(-perturbation, perturbation) * MAP_SPACING
                self.add_node(nid, base_x + dx, base_y + dy, NodeType.INTERSECTION)

        # 辅助函数：获取节点ID
        def nid_at(i, j):
            return node_id_grid[i][j]

        edges_added = []

        # c. 横向和纵向基础边
        for i in range(cols):
            for j in range(rows):
                u = nid_at(i, j)
                if i + 1 < cols:
                    v = nid_at(i + 1, j)
                    dist = self.get_distance(u, v)
                    self.add_edge(u, v, dist)
                    edges_added.append((u, v))
                if j + 1 < rows:
                    v = nid_at(i, j + 1)
                    dist = self.get_distance(u, v)
                    self.add_edge(u, v, dist)
                    edges_added.append((u, v))

        # d. 随机添加对角线边（约15%）
        diag_candidates = []
        for i in range(cols - 1):
            for j in range(rows - 1):
                u = nid_at(i, j)
                v1 = nid_at(i + 1, j + 1)
                v2 = nid_at(i + 1, j - 1) if j - 1 >= 0 else None
                diag_candidates.append((u, v1))
                if v2 is not None:
                    diag_candidates.append((u, v2))
        random.shuffle(diag_candidates)
        num_diag = int(len(diag_candidates) * MAP_EDGE_DENSITY)
        for u, v in diag_candidates[:num_diag]:
            key = (u, v) if u < v else (v, u)
            if key not in self.edges_map:
                dist = self.get_distance(u, v)
                self.add_edge(u, v, dist)
                edges_added.append((u, v))

        # e. 并查集检查连通性，若不连通则添加边直到连通
        ds = DisjointSet(total_nodes)
        for u, v in edges_added:
            ds.union(u, v)

        # 收集所有可能边用于补连通
        all_possible = []
        for i in range(cols):
            for j in range(rows):
                u = nid_at(i, j)
                for di, dj in [(1, 0), (0, 1), (1, 1), (1, -1), (2, 0), (0, 2)]:
                    ni, nj = i + di, j + dj
                    if 0 <= ni < cols and 0 <= nj < rows:
                        v = nid_at(ni, nj)
                        all_possible.append((u, v))
        random.shuffle(all_possible)

        for u, v in all_possible:
            if ds.count_components() == 1:
                break
            key = (u, v) if u < v else (v, u)
            if key not in self.edges_map:
                dist = self.get_distance(u, v)
                self.add_edge(u, v, dist)
                ds.union(u, v)

        # g. 分配节点类型
        # 中心节点作为仓库
        center_i, center_j = cols // 2, rows // 2
        warehouse_nid = nid_at(center_i, center_j)
        self.nodes[warehouse_nid].type = NodeType.WAREHOUSE

        # 非边界节点候选
        interior_nodes = []
        for i in range(1, cols - 1):
            for j in range(1, rows - 1):
                interior_nodes.append(nid_at(i, j))
        interior_nodes = [n for n in interior_nodes if n != warehouse_nid]
        random.shuffle(interior_nodes)

        # 随机2-3个充电站
        num_stations = random.choice([2, 3])
        station_nids = interior_nodes[:num_stations]
        for sid in station_nids:
            self.nodes[sid].type = NodeType.STATION

        # 其余非仓库节点随机分配为 PICKUP 或 DELIVERY
        remaining = [n for n in self.nodes if n not in [warehouse_nid] + station_nids]
        random.shuffle(remaining)
        for idx, nid in enumerate(remaining):
            if idx % 2 == 0:
                self.nodes[nid].type = NodeType.PICKUP
            else:
                self.nodes[nid].type = NodeType.DELIVERY

        return {
            "warehouse_node_id": warehouse_nid,
            "station_node_ids": station_nids,
            "total_nodes": total_nodes,
            "total_edges": len(self.edges_map),
        }
