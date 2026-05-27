/**
 * 全局应用状态管理
 * 使用 Map 存储实体以实现 O(1) 查找，并支持增量更新与插值
 */

export class AppState {
    constructor() {
        /** @type {Map<number, object>} */
        this.vehicles = new Map();
        /** @type {Map<number, object>} */
        this.tasks = new Map();
        /** @type {Map<number, object>} */
        this.stations = new Map();

        this.currentTime = 0;
        this.score = 0;
        this.isRunning = false;
        this.strategy = "";
        this.speedMultiplier = 1;

        // 地图数据（静态，加载一次）
        this.mapNodes = new Map();
        this.mapEdges = [];
        this.mapBounds = null;
        this.warehouseNodeId = null;
    }

    /**
     * 从 DTO 增量更新状态
     * @param {object} dto SimStateDTO
     */
    updateFromDTO(dto) {
        this.currentTime = dto.current_time ?? this.currentTime;
        this.score = dto.score ?? this.score;
        this.isRunning = dto.is_running ?? this.isRunning;
        this.strategy = dto.strategy ?? this.strategy;
        this.speedMultiplier = dto.speed_multiplier ?? this.speedMultiplier;

        // 更新车辆：记录旧位置供插值使用
        if (dto.vehicles) {
            for (const v of dto.vehicles) {
                const existing = this.vehicles.get(v.id);
                if (existing) {
                    // 保存上一帧目标位置作为插值起点
                    v._prevX = existing._targetX ?? existing.x ?? v.x;
                    v._prevY = existing._targetY ?? existing.y ?? v.y;
                    v._targetX = v.x;
                    v._targetY = v.y;
                    v._updateTime = performance.now();
                    // 保留历史轨迹引用
                    v._trail = existing._trail || [];
                    if (v._trail.length > 50) v._trail.shift();
                    v._trail.push([v.x, v.y]);
                } else {
                    v._prevX = v.x;
                    v._prevY = v.y;
                    v._targetX = v.x;
                    v._targetY = v.y;
                    v._updateTime = performance.now();
                    v._trail = [[v.x, v.y]];
                }
                this.vehicles.set(v.id, v);
            }
        }

        // 更新任务
        if (dto.tasks) {
            for (const t of dto.tasks) {
                const existing = this.tasks.get(t.id);
                if (existing) {
                    t._createAnimStart = existing._createAnimStart;
                } else {
                    t._createAnimStart = performance.now();
                }
                this.tasks.set(t.id, t);
            }
        }

        // 更新充电站
        if (dto.stations) {
            for (const s of dto.stations) {
                this.stations.set(s.id, s);
            }
        }
    }

    /**
     * 设置地图静态数据
     * @param {object} mapDto MapDTO
     */
    setMapData(mapDto) {
        this.mapNodes.clear();
        if (mapDto.nodes) {
            for (const n of mapDto.nodes) {
                this.mapNodes.set(n.id, n);
            }
        }
        this.mapEdges = mapDto.edges || [];
        this.mapBounds = mapDto.bounds || null;
        this.warehouseNodeId = mapDto.warehouse_node_id ?? null;

        if (mapDto.stations) {
            for (const s of mapDto.stations) {
                this.stations.set(s.id, s);
            }
        }
    }

    getVehicleById(id) {
        return this.vehicles.get(id) || null;
    }

    getTaskById(id) {
        return this.tasks.get(id) || null;
    }

    getStationById(id) {
        return this.stations.get(id) || null;
    }

    getNodeById(id) {
        return this.mapNodes.get(id) || null;
    }

    /**
     * 获取所有车辆数组
     */
    getVehiclesArray() {
        return Array.from(this.vehicles.values());
    }

    /**
     * 获取所有任务数组
     */
    getTasksArray() {
        return Array.from(this.tasks.values());
    }

    /**
     * 获取所有充电站数组
     */
    getStationsArray() {
        return Array.from(this.stations.values());
    }
}
