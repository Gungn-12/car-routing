"""全局配置常量 - 全组严格遵守，避免单位混乱"""

import os

# ==================== 仿真核心配置 ====================
TIME_STEP_MINUTES = 1
SIMULATION_SPEED_OPTIONS = [1, 5, 10, 50]
DEFAULT_NUM_VEHICLES = 10
DEFAULT_NUM_TASKS = 100
SIMULATION_DURATION_MINUTES = 300  # 5小时仿真

# ==================== 车辆物理参数 ====================
BATTERY_CONSUMPTION_BASE = 0.15  # kWh/km (空载)
BATTERY_CONSUMPTION_LOAD_FACTOR = 0.3
VEHICLE_SPEED_KMH = 60
CHARGE_POWER_KW = 60
CHARGE_POWER_KW_SLOW = 30  # 涓流充电功率
BATTERY_LOW_THRESHOLD = 0.2  # 电量低于20%触发充电决策
SAFETY_FACTOR = 1.2

# ==================== 充电站参数 ====================
CHARGE_STATION_TOTAL_PILES = 5
CHARGE_COST_PER_KWH = 0.5
LOAD_FACTOR_PENALTY = 0.05  # 每10%负荷降低功率5%

# ==================== 任务与评分 ====================
TASK_WEIGHT_MIN = 10
TASK_WEIGHT_MAX = 100
TASK_REWARD_BASE = 100
TASK_REWARD_WEIGHT_FACTOR = 0.5
TASK_TIME_PENALTY_RATE = 2.0  # 每分钟延迟惩罚
TASK_DISTANCE_PENALTY_RATE = 1.0
TASK_DEADLINE_BUFFER = 30  # 基础缓冲分钟数

# ==================== 地图配置 ====================
MAP_GRID_WIDTH_SMALL = 6
MAP_GRID_HEIGHT_SMALL = 6
MAP_GRID_WIDTH_MEDIUM = 10
MAP_GRID_HEIGHT_MEDIUM = 10
MAP_GRID_WIDTH_LARGE = 15
MAP_GRID_HEIGHT_LARGE = 15
MAP_PERTURBATION = 0.3
MAP_SPACING = 10  # 网格间距 km
MAP_EDGE_DENSITY = 0.15  # 对角线边比例

# ==================== 拥堵模型 ====================
CONGESTION_UPDATE_INTERVAL = 15  # 分钟
PEAK_HOURS = [(7, 9), (17, 19)]  # 早高峰、晚高峰
CONGESTION_LEVELS = 4  # 0-3

# ==================== 泊松任务流 ====================
POISSON_LAMBDA_SMALL = 0.08
POISSON_LAMBDA_MEDIUM = 0.15
POISSON_LAMBDA_LARGE = 0.25

# ==================== 遗传算法配置 ====================
GA_POPULATION_SIZE = 100
GA_GENERATIONS = 200
GA_CROSSOVER_RATE = 0.8
GA_MUTATION_RATE = 0.15
GA_ELITE_COUNT = 5
GA_TIMEOUT_SECONDS = 300

# ==================== Q-Learning 强化学习配置 ====================
RL_LEARNING_RATE = 0.1
RL_DISCOUNT_FACTOR = 0.9
RL_EPSILON_START = 1.0
RL_EPSILON_MIN = 0.05
RL_EPSILON_DECAY = 0.995
RL_EPISODES = 5000

# ==================== 视觉配色（前后端统一） ====================
NODE_COLORS = {
    "WAREHOUSE": "#3b82f6",
    "PICKUP": "#10b981",
    "DELIVERY": "#f59e0b",
    "STATION": "#eab308",
    "INTERSECTION": "#64748b",
}

VEHICLE_STATUS_COLORS = {
    "IDLE": "#10b981",
    "RUNNING": "#3b82f6",
    "CHARGING": "#eab308",
    "WAITING_CHARGE": "#94a3b8",
    "RETURNING": "#8b5cf6",
    "RUNNING_TO_CHARGE": "#f97316",
}

TASK_STATUS_COLORS = {
    "PENDING": "#ef4444",
    "ASSIGNED": "#f59e0b",
    "PICKED_UP": "#8b5cf6",
    "DELIVERING": "#ec4899",
    "COMPLETED": "#10b981",
    "FAILED": "#64748b",
}

# ==================== 路径 ====================
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SCENARIO_DIR = os.path.join(BASE_DIR, "../scenarios")
os.makedirs(SCENARIO_DIR, exist_ok=True)
