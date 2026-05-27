/**
 * 仪表盘右侧栏更新逻辑
 */

import { formatTime, formatBattery, formatLoad } from "../utils/formatter.js";

const STATUS_LABELS = {
    IDLE: "空闲",
    RUNNING: "运行中",
    CHARGING: "充电中",
    WAITING_CHARGE: "等待充电",
    RETURNING: "返程中",
    RUNNING_TO_CHARGE: "前往充电",
};

const STATUS_COLORS = {
    IDLE: "#10b981",
    RUNNING: "#3b82f6",
    CHARGING: "#eab308",
    WAITING_CHARGE: "#94a3b8",
    RETURNING: "#8b5cf6",
    RUNNING_TO_CHARGE: "#f97316",
};

/**
 * 更新整个仪表盘
 * @param {AppState} state
 */
export function updateDashboard(state) {
    // 得分
    const scoreEl = document.getElementById("scoreValue");
    if (scoreEl) scoreEl.textContent = Math.round(state.score).toLocaleString();

    // 时间
    const timeEl = document.getElementById("simTimeValue");
    const headerTimeEl = document.getElementById("currentTime");
    const timeStr = formatTime(state.currentTime);
    if (timeEl) timeEl.textContent = timeStr;
    if (headerTimeEl) headerTimeEl.textContent = timeStr;

    // 车辆列表
    renderVehicleList(state.getVehiclesArray());

    // 任务统计
    renderTaskStats(state.getTasksArray());

    // 充电站统计
    renderStationStats(state.getStationsArray());
}

function renderVehicleList(vehicles) {
    const container = document.getElementById("vehicleList");
    const countEl = document.getElementById("vehicleCount");
    if (!container) return;
    if (countEl) countEl.textContent = vehicles.length;

    // 简单 diff：按 id 排序后比较 innerHTML 太重，这里直接重建（车辆数一般 <50）
    container.innerHTML = "";
    for (const v of vehicles) {
        const color = STATUS_COLORS[v.status] || STATUS_COLORS.IDLE;
        const label = STATUS_LABELS[v.status] || v.status;
        const batt = v.battery_percent ?? 100;
        const battColor = batt > 50 ? "#10b981" : batt > 20 ? "#f59e0b" : "#ef4444";

        const item = document.createElement("div");
        item.className = "vehicle-item";
        item.dataset.id = v.id;
        item.innerHTML = `
            <div class="vehicle-status-dot" style="background:${color};color:${color}"></div>
            <div class="vehicle-info">
                <div class="vehicle-id">V${v.id} · ${label}</div>
                <div class="vehicle-meta">载重 ${formatLoad(v.current_load ?? 0)} / ${formatLoad(v.max_load ?? 200)}</div>
            </div>
            <div class="vehicle-battery-wrap">
                <div class="vehicle-battery-bar">
                    <div class="vehicle-battery-fill" style="width:${batt}%;background:${battColor}"></div>
                </div>
                <div class="vehicle-battery-text">${formatBattery(batt)}</div>
            </div>
        `;
        container.appendChild(item);
    }
}

function renderTaskStats(tasks) {
    const counts = { PENDING: 0, ASSIGNED: 0, COMPLETED: 0, FAILED: 0 };
    for (const t of tasks) {
        if (counts[t.status] !== undefined) counts[t.status]++;
    }
    const set = (id, val) => {
        const el = document.getElementById(id);
        if (el) el.textContent = val;
    };
    set("statPending", counts.PENDING);
    set("statAssigned", counts.ASSIGNED);
    set("statCompleted", counts.COMPLETED);
    set("statFailed", counts.FAILED);
}

function renderStationStats(stations) {
    const container = document.getElementById("stationList");
    if (!container) return;
    container.innerHTML = "";
    for (const s of stations) {
        const loadPct = Math.round((s.current_load_factor ?? 0) * 100);
        const item = document.createElement("div");
        item.className = "station-item";
        item.innerHTML = `
            <div class="station-name">充电站 #${s.id}</div>
            <div class="station-load">负荷 ${loadPct}%</div>
            ${s.queue_length > 0 ? `<div class="station-queue">${s.queue_length}</div>` : ""}
        `;
        container.appendChild(item);
    }
}

/**
 * 高亮地图上对应车辆（在列表点击时调用）
 * @param {number} vehicleId
 */
export function highlightVehicle(vehicleId) {
    const container = document.getElementById("vehicleList");
    if (!container) return;
    for (const el of container.children) {
        el.classList.toggle("highlighted", Number(el.dataset.id) === vehicleId);
    }
}
