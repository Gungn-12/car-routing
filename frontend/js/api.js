/**
 * API 请求封装模块
 * 所有 HTTP 请求统一在此处理，包含错误捕获和超时控制
 */

const API_BASE = "/api";
const DEFAULT_TIMEOUT = 10000; // 10 秒超时

/**
 * 带超时的 fetch 封装
 * @param {string} url 请求地址
 * @param {object} options fetch 选项
 * @param {number} timeout 超时毫秒数
 * @returns {Promise<any>}
 */
async function fetchWithTimeout(url, options = {}, timeout = DEFAULT_TIMEOUT) {
    const controller = new AbortController();
    const id = setTimeout(() => controller.abort(), timeout);
    try {
        const res = await fetch(url, { ...options, signal: controller.signal });
        clearTimeout(id);
        if (!res.ok) {
            throw new Error(`HTTP ${res.status}: ${res.statusText}`);
        }
        return await res.json();
    } catch (err) {
        clearTimeout(id);
        if (err.name === "AbortError") {
            throw new Error("请求超时");
        }
        throw err;
    }
}

/**
 * 获取仿真当前状态
 */
export async function fetchSimulationState() {
    return fetchWithTimeout(`${API_BASE}/simulation/state`);
}

/**
 * 启动仿真
 * @param {object} config 配置对象 { map_size, strategy, num_vehicles, duration_minutes, speed_multiplier }
 */
export async function postStartSimulation(config) {
    return fetchWithTimeout(`${API_BASE}/simulation/start`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(config),
    });
}

/**
 * 暂停仿真
 */
export async function postPauseSimulation() {
    return fetchWithTimeout(`${API_BASE}/simulation/pause`, {
        method: "POST",
    });
}

/**
 * 恢复仿真
 */
export async function postResumeSimulation() {
    return fetchWithTimeout(`${API_BASE}/simulation/resume`, {
        method: "POST",
    });
}

/**
 * 重置仿真
 */
export async function postResetSimulation() {
    return fetchWithTimeout(`${API_BASE}/simulation/reset`, {
        method: "POST",
    });
}

/**
 * 获取地图数据
 */
export async function fetchMapData() {
    return fetchWithTimeout(`${API_BASE}/map`);
}

/**
 * 获取统计信息
 */
export async function fetchStatistics() {
    return fetchWithTimeout(`${API_BASE}/statistics`);
}

/**
 * 获取可用策略列表
 */
export async function fetchStrategies() {
    return fetchWithTimeout(`${API_BASE}/strategies`);
}

/**
 * 执行静态对比
 * @param {string} method 对比方法
 */
export async function postRunStaticComparison(method) {
    return fetchWithTimeout(`${API_BASE}/simulation/compare-static`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ method }),
    });
}
