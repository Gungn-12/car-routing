# 新能源物流车队协同调度仿真系统

基于 Web 全栈架构的新能源物流车队协同调度仿真平台，集成自定义图算法、遗传算法（GA）与强化学习（Q-Learning）求解器，支持实时任务生成、车辆轨迹仿真与可视化对比分析。

---

## 项目简介

本项目为数据结构课程实训作品，面向"电动车辆路径规划（E-VRP）"场景：在一个网格状多边形地图中，10 辆新能源物流车需要协同完成约 100 个动态生成的取送货任务，同时兼顾电量约束、充电站排队与截止时间惩罚。系统提供 5 种调度策略（含强化学习智能体），并支持动态仿真与静态全局最优的对比分析。

---

## 技术栈

- **后端**：Python 3.10+, FastAPI, Pydantic, PuLP/CBC, 原生多线程
- **前端**：原生 HTML5 + ES6 Module, Canvas 2D, 无第三方框架
- **算法**：
  - 最短路径：基于 heapq 的 Dijkstra（手写，无 NetworkX）
  - 连通性：并查集（Union-Find）
  - 静态求解：遗传算法（GA）+ PuLP 线性规划（可选）
  - 动态策略：Q-Learning（ε-贪心）强化学习智能体
  - 任务生成：泊松过程模拟实时任务流

---

## 快速开始

### 1. 克隆仓库

```bash
git clone https://github.com/Gungn-12/car-routing.git
cd car-routing
```

### 2. 安装依赖

```bash
cd backend
pip install -r requirements.txt
```

依赖列表：
- fastapi
- uvicorn
- pydantic
- pulp（可选，用于静态线性规划对比）

### 3. 启动服务

```bash
python main.py
```

服务启动后：
- 前端界面：`http://localhost:8000`
- API 文档：`http://localhost:8000/docs`

### 4. 使用仿真

1. 打开浏览器访问 `http://localhost:8000`
2. 在顶部选择调度策略（最近优先 / 最大收益 / 协同调度 / 自适应 / 强化学习）
3. 点击"开始"启动仿真
4. 观察地图上的车辆实时运行、任务状态与图表统计
5. 可使用鼠标滚轮缩放地图，悬停查看车辆/任务/节点详情

---

## 项目结构

```
ev_routing_web/
├── backend/                    # FastAPI 后端
│   ├── main.py                 # 应用入口，托管前端静态文件
│   ├── api/
│   │   └── routes.py           # REST API 路由
│   ├── simulation_service.py   # 仿真服务单例（生命周期管理）
│   ├── simulation_engine.py    # 核心仿真引擎（主循环、车辆状态机）
│   ├── scheduler.py            # 5 种调度策略实现
│   ├── static_solver.py        # 静态全局最优求解器（GA / PuLP）
│   ├── graph_engine.py         # 路网、Dijkstra、并查集、地图生成
│   ├── models.py               # Pydantic DTO 与内部数据类
│   ├── test_generator.py       # 场景生成器（车辆、任务、地图）
│   └── config.py               # 全局配置与超参数
│
├── frontend/                   # 前端（纯原生 JS + Canvas）
│   ├── index.html              # 主页面
│   ├── css/
│   │   ├── style.css           # 布局与主题
│   │   └── components.css      # 组件样式
│   └── js/
│       ├── main.js             # 入口：初始化、事件绑定、轮询
│       ├── state.js            # 全局状态管理（增量更新）
│       ├── api.js              # HTTP 请求封装
│       ├── map/
│       │   ├── renderer.js     # Canvas 渲染器与视口管理
│       │   ├── grid.js         # 网格背景绘制
│       │   ├── edges.js        # 道路边绘制（拥堵配色）
│       │   └── nodes.js        # 节点绘制（仓库/取货/送货/充电站）
│       ├── entities/
│       │   ├── vehicle.js      # 车辆实体渲染（插值、轨迹、电量条）
│       │   ├── task.js         # 任务实体渲染（脉冲/状态图标）
│       │   └── station.js      # 充电站实体渲染（负荷光环/排队）
│       ├── ui/
│       │   ├── dashboard.js    # 侧边栏仪表盘更新
│       │   ├── controlbar.js   # 控制栏事件绑定
│       │   ├── charts.js       # Canvas 图表（收益曲线/饼图/利用率）
│       │   └── tooltip.js      # 鼠标悬停提示
│       └── utils/
│           ├── math.js         # 数学工具（lerp / clamp / fitView）
│           ├── formatter.js    # 格式化（时间/电量/载重）
│           └── animation.js    # 动画工具（缓动/光晕）
│
├── report/                     # 实训报告（可放置 PDF）
├── video/                      # 演示视频（可放置 MP4）
└── README.md
```

---

## 核心 API

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/simulation/start` | 启动仿真（含配置） |
| POST | `/api/simulation/pause` | 暂停仿真 |
| POST | `/api/simulation/resume` | 恢复仿真 |
| POST | `/api/simulation/reset` | 重置仿真 |
| GET  | `/api/simulation/state` | 获取当前仿真状态快照 |
| GET  | `/api/map` | 获取地图静态数据 |
| GET  | `/api/statistics` | 获取累计统计指标 |
| GET  | `/api/strategies` | 获取可用策略列表 |
| POST | `/api/simulation/compare-static` | 静态求解对比分析 |

---

## 核心算法说明

### 1. 路网与最短路径

- 使用**邻接表**存储路网，边权重为通行时间（分钟）
- **Dijkstra 算法**：基于 Python 内置 `heapq` 实现，时间复杂度 O((V+E)logV)
- **并查集**：地图生成后检查全图连通性，确保任意两点可达

### 2. 车辆状态机

车辆在仿真中处于以下状态之一：
- `IDLE`：空闲等待任务
- `RUNNING`：行驶中（取货或送货）
- `CHARGING`：正在充电
- `WAITING_CHARGE`：在充电站排队等待
- `RETURNING`：返回仓库
- `RUNNING_TO_CHARGE`：前往充电站

行驶过程采用**边进度累计**（`edge_progress`）模拟真实轨迹，避免大跨度跳跃。

### 3. 动态任务生成

基于**泊松过程**实时生成任务：
- 每个时间步按 λ 概率产生新任务
- 任务包含取货点、送货点、重量、截止时间与基础收益
- 超时未完成的任务标记为 `FAILED` 并扣除惩罚分

### 4. 调度策略

| 策略 | 说明 |
|------|------|
| nearest_first | 最近优先：为每辆车分配距离最近的待处理任务 |
| max_reward | 最大收益：优先选择收益高且时间窗口宽裕的任务 |
| collaborative | 协同调度：考虑车辆负载与电量，全局负载均衡 |
| adaptive | 自适应：根据当前系统状态动态切换规则 |
| rl_agent | 强化学习：基于 Q-Learning 训练的智能决策体 |

### 5. 强化学习（Q-Learning）

- **状态空间**：离散化车辆电量、当前负载、时间窗口紧迫度
- **动作空间**：选择下一个目标任务（或前往充电站）
- **奖励函数**：完成任务收益 - 行驶能耗 - 超时惩罚 - 充电等待成本
- **训练方式**：在线 ε-贪心探索，Q-Table 持久化到 `q_table.json`

### 6. 静态全局最优求解

对同一批任务运行静态求解器，与动态策略结果对比：
- **遗传算法（GA）**：种群 80，迭代 100 代，染色体编码任务分配序列
- **PuLP + CBC**：将问题建模为 MILP，求解下界参考（可选）

---

## 关键设计决策

- **无 Gurobi**：使用开源 PuLP/CBC 与手写遗传算法，降低环境依赖
- **无前端框架**：纯原生 ES6 Module + Canvas 2D，减少构建步骤，直接运行
- **线程安全**：后台仿真线程 + `threading.Lock`，前端轮询无阻塞
- **高分辨率屏适配**：`devicePixelRatio` 感知，Canvas 物理像素与 CSS 像素分离

---

## 作者

数据结构课程实训项目
