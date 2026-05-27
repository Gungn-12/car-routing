/**
 * 入口文件
 * 初始化所有模块并驱动主循环
 */

import { AppState } from "./state.js";
import { MapRenderer } from "./map/renderer.js";
import {
  fetchMapData,
  fetchSimulationState,
  postStartSimulation,
} from "./api.js";
import { updateDashboard, highlightVehicle } from "./ui/dashboard.js";
import { initControlbar } from "./ui/controlbar.js";
import { ScoreChart, TaskPieChart, VehicleUtilChart } from "./ui/charts.js";
import { showTooltip, hideTooltip } from "./ui/tooltip.js";
import { formatTime, formatBattery, formatLoad } from "./utils/formatter.js";
import { fitViewToMap } from "./utils/math.js";

const debugLines = [];
function debug(msg) {
  debugLines.push(msg);
  console.log("[main]", msg);
  const el = document.getElementById("debugOverlay");
  if (el) el.textContent = debugLines.join("\n");
}

window.onerror = (msg, url, line, col, err) => {
  debug(`全局错误: ${msg} @ ${url}:${line}:${col}`);
  return false;
};
window.onunhandledrejection = (e) => {
  debug(`未处理 Promise 拒绝: ${e.reason}`);
};

(async function main() {
  debug("脚本开始执行");
  const state = new AppState();
  debug("AppState 创建成功");

  let mapRenderer;
  try {
    mapRenderer = new MapRenderer("mapCanvas", state);
    debug(`MapRenderer 创建成功, 尺寸 ${mapRenderer.width}x${mapRenderer.height}`);
    mapRenderer.enableWheelZoom();
    debug("滚轮缩放已启用");
  } catch (err) {
    debug(`MapRenderer 初始化失败: ${err.message}`);
    throw err;
  }

  // 图表实例
  const scoreChart = new ScoreChart("scoreChart");
  const taskPieChart = new TaskPieChart("taskPieChart");
  const utilChart = new VehicleUtilChart("utilChart");

  // 1. 获取地图数据并设置静态背景
  try {
    debug("正在请求地图数据...");
    const mapData = await fetchMapData();
    debug(`地图数据获取成功: ${mapData.nodes?.length ?? 0} 节点, ${mapData.edges?.length ?? 0} 条边`);
    state.setMapData(mapData);
    const view = fitViewToMap(
      state.mapNodes,
      mapRenderer.width,
      mapRenderer.height,
      40
    );
    debug(`设置视口: center(${view.centerX.toFixed(1)}, ${view.centerY.toFixed(1)}) zoom=${view.zoom.toFixed(3)}`);
    mapRenderer.setViewport(view.centerX, view.centerY, view.zoom);
  } catch (err) {
    debug(`获取地图失败: ${err.message}`);
    console.error("获取地图失败:", err);
  }

  // 2. 启动渲染循环
  debug("启动地图渲染循环");
  mapRenderer.start();

  // 3. 启动状态轮询
  let lastScore = null;
  const pollInterval = setInterval(async () => {
    try {
      const dto = await fetchSimulationState();
      state.updateFromDTO(dto);
      updateDashboard(state);

      // 更新图表数据
      if (lastScore !== state.score) {
        scoreChart.push(state.score);
        lastScore = state.score;
      }
      taskPieChart.update(state.getTasksArray());
      utilChart.update(state.getVehiclesArray());
    } catch (err) {
      console.error("轮询状态失败:", err);
    }
  }, 1000);

  // 4. 图表渲染循环（与地图渲染分离，降低耦合）
  function chartLoop() {
    scoreChart.render();
    taskPieChart.render();
    utilChart.render();
    requestAnimationFrame(chartLoop);
  }
  requestAnimationFrame(chartLoop);

  // 5. 初始化控制栏
  initControlbar(state, () => {
    // 配置变化回调
  });

  // 6. Canvas 鼠标事件：悬停检测与 tooltip
  const canvas = document.getElementById("mapCanvas");
  if (canvas) {
    canvas.addEventListener("mousemove", (e) => {
      const rect = canvas.getBoundingClientRect();
      const sx = e.clientX - rect.left;
      const sy = e.clientY - rect.top;
      const worldPos = mapRenderer.screenToWorld(sx, sy);

      // 检测最近车辆
      let nearest = null;
      let nearestDist = 12; // 像素阈值
      for (const v of state.getVehiclesArray()) {
        const s = mapRenderer.worldToScreen(v.x, v.y);
        const d = Math.hypot(s.x - sx, s.y - sy);
        if (d < nearestDist) {
          nearestDist = d;
          nearest = { type: "vehicle", data: v, screen: s };
        }
      }

      // 检测最近任务
      for (const t of state.getTasksArray()) {
        const nodeId =
          t.status === "COMPLETED" || t.status === "FAILED" || t.status === "DELIVERING"
            ? t.delivery_node_id
            : t.pickup_node_id;
        const node = state.getNodeById(nodeId);
        if (!node) continue;
        const s = mapRenderer.worldToScreen(node.x, node.y);
        const d = Math.hypot(s.x - sx, s.y - sy);
        if (d < nearestDist) {
          nearestDist = d;
          nearest = { type: "task", data: t, screen: s };
        }
      }

      // 检测最近节点
      for (const n of state.mapNodes.values()) {
        const s = mapRenderer.worldToScreen(n.x, n.y);
        const d = Math.hypot(s.x - sx, s.y - sy);
        if (d < nearestDist) {
          nearestDist = d;
          nearest = { type: "node", data: n, screen: s };
        }
      }

      if (nearest) {
        canvas.style.cursor = "pointer";
        const content = buildTooltipContent(nearest);
        showTooltip(e.clientX, e.clientY, content);
      } else {
        canvas.style.cursor = "crosshair";
        hideTooltip();
      }
    });

    canvas.addEventListener("mouseleave", () => {
      hideTooltip();
    });

    // 点击车辆高亮侧边栏
    canvas.addEventListener("click", (e) => {
      const rect = canvas.getBoundingClientRect();
      const sx = e.clientX - rect.left;
      const sy = e.clientY - rect.top;
      for (const v of state.getVehiclesArray()) {
        const s = mapRenderer.worldToScreen(v.x, v.y);
        const d = Math.hypot(s.x - sx, s.y - sy);
        if (d < 12) {
          highlightVehicle(v.id);
          break;
        }
      }
    });
  }

  // 侧边栏车辆列表点击高亮地图
  document.addEventListener("click", (e) => {
    const item = e.target.closest(".vehicle-item");
    if (item) {
      const id = Number(item.dataset.id);
      highlightVehicle(id);
    }
  });

  // 构建 tooltip 内容
  function buildTooltipContent(nearest) {
    if (nearest.type === "vehicle") {
      const v = nearest.data;
      return `
        <div class="tooltip-row"><span class="tooltip-label">车辆</span><span class="tooltip-value">V${v.id}</span></div>
        <div class="tooltip-row"><span class="tooltip-label">状态</span><span class="tooltip-value">${v.status}</span></div>
        <div class="tooltip-row"><span class="tooltip-label">电量</span><span class="tooltip-value">${formatBattery(v.battery_percent ?? 0)}</span></div>
        <div class="tooltip-row"><span class="tooltip-label">载重</span><span class="tooltip-value">${formatLoad(v.current_load ?? 0)}</span></div>
      `;
    }
    if (nearest.type === "task") {
      const t = nearest.data;
      return `
        <div class="tooltip-row"><span class="tooltip-label">任务</span><span class="tooltip-value">T${t.id}</span></div>
        <div class="tooltip-row"><span class="tooltip-label">状态</span><span class="tooltip-value">${t.status}</span></div>
        <div class="tooltip-row"><span class="tooltip-label">重量</span><span class="tooltip-value">${formatLoad(t.weight_kg ?? 0)}</span></div>
        <div class="tooltip-row"><span class="tooltip-label">截止</span><span class="tooltip-value">${formatTime(t.deadline ?? 0)}</span></div>
      `;
    }
    if (nearest.type === "node") {
      const n = nearest.data;
      return `
        <div class="tooltip-row"><span class="tooltip-label">节点</span><span class="tooltip-value">#${n.id}</span></div>
        <div class="tooltip-row"><span class="tooltip-label">类型</span><span class="tooltip-value">${n.type}</span></div>
        <div class="tooltip-row"><span class="tooltip-label">坐标</span><span class="tooltip-value">(${n.x.toFixed(1)}, ${n.y.toFixed(1)})</span></div>
      `;
    }
    return "";
  }

  // 初始化成功后隐藏调试层
  setTimeout(() => {
    const el = document.getElementById("debugOverlay");
    if (el) {
      el.style.transition = "opacity 0.5s ease";
      el.style.opacity = "0";
      setTimeout(() => el.remove(), 600);
    }
    debug("初始化完成");
  }, 800);

  // 页面卸载时清理
  window.addEventListener("beforeunload", () => {
    clearInterval(pollInterval);
    mapRenderer.stop();
  });
})();
