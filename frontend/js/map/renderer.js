/**
 * 地图渲染器
 * 负责 Canvas 初始化、视口变换与整体渲染调度
 */

import { drawGrid } from "./grid.js";
import { drawEdges } from "./edges.js";
import { drawNodes } from "./nodes.js";
import { VehicleEntity } from "../entities/vehicle.js";
import { TaskEntity } from "../entities/task.js";
import { StationEntity } from "../entities/station.js";

export class MapRenderer {
    constructor(canvasId, state) {
        this.canvas = document.getElementById(canvasId);
        if (!this.canvas) throw new Error(`Canvas #${canvasId} 未找到`);
        this.ctx = this.canvas.getContext("2d");
        this.state = state;

        // 视口参数
        this.centerX = 0;
        this.centerY = 0;
        this.zoom = 1; // 像素 / 世界单位

        // 高分辨率屏适配
        this.dpr = window.devicePixelRatio || 1;

        // 动画循环
        this._running = false;
        this._rafId = null;
        this._firstFrameLogged = false;

        // 实体渲染器缓存
        this._vehicleEntities = new Map();
        this._taskEntities = new Map();
        this._stationEntities = new Map();

        this._resize();
        console.log(`[MapRenderer] 初始化完成, canvas 尺寸 ${this.width}x${this.height}, DPR=${this.dpr}`);
        window.addEventListener("resize", () => this._resize());
        // DOM 完全加载后再确认一次尺寸，防止初始时 CSS 未计算完成
        if (document.readyState === "loading") {
            window.addEventListener("load", () => this._resize());
        } else {
            setTimeout(() => this._resize(), 0);
        }
        // 额外兜底：500ms 后再确认一次，确保 CSS 布局已稳定
        setTimeout(() => this._resize(), 500);
    }

    _resize() {
        const rect = this.canvas.parentElement.getBoundingClientRect();
        const oldW = this.width;
        const oldH = this.height;
        let w = rect.width;
        let h = rect.height;
        // 兜底：若父容器尚未布局，使用窗口尺寸估算
        if (w === 0 || h === 0) {
            const gridCol = this.canvas.closest(".app-grid");
            if (gridCol) {
                const gridRect = gridCol.getBoundingClientRect();
                w = gridRect.width - 340; // 减去 sidebar 宽度
                h = gridRect.height - 60 - 200; // 减去 header + footer
            }
        }
        if (w <= 0) w = 800;
        if (h <= 0) h = 500;
        this.width = w;
        this.height = h;
        this.canvas.width = w * this.dpr;
        this.canvas.height = h * this.dpr;
        this.canvas.style.width = `${w}px`;
        this.canvas.style.height = `${h}px`;
        this.ctx.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
        if (oldW !== this.width || oldH !== this.height) {
            console.log(`[MapRenderer] resize -> ${this.width}x${this.height}`);
        }
    }

    /**
     * 设置视口
     */
    setViewport(centerX, centerY, zoom) {
        this.centerX = centerX;
        this.centerY = centerY;
        this.zoom = zoom;
    }

    /**
     * 世界坐标 -> 屏幕坐标
     */
    worldToScreen(wx, wy) {
        return {
            x: (wx - this.centerX) * this.zoom + this.width / 2,
            y: (wy - this.centerY) * this.zoom + this.height / 2,
        };
    }

    /**
     * 屏幕坐标 -> 世界坐标
     */
    screenToWorld(sx, sy) {
        const z = this.zoom || 1;
        return {
            x: (sx - this.width / 2) / z + this.centerX,
            y: (sy - this.height / 2) / z + this.centerY,
        };
    }

    enableWheelZoom() {
        const canvas = this.canvas;
        canvas.addEventListener("wheel", (e) => {
            e.preventDefault();
            const rect = canvas.getBoundingClientRect();
            const mx = e.clientX - rect.left;
            const my = e.clientY - rect.top;

            // 鼠标对应的世界坐标
            const worldBefore = this.screenToWorld(mx, my);

            // 调整 zoom
            const scale = 1 - e.deltaY * 0.001;
            let newZoom = this.zoom * scale;
            newZoom = Math.max(0.2, Math.min(newZoom, 10));

            this.zoom = newZoom;

            // 以鼠标为中心重新计算视口中心
            this.centerX = worldBefore.x - (mx - this.width / 2) / newZoom;
            this.centerY = worldBefore.y - (my - this.height / 2) / newZoom;
        }, { passive: false });
    }

    start() {
        if (this._running) return;
        this._running = true;
        console.log("[MapRenderer] 渲染循环启动");
        const loop = (ts) => {
            if (!this._running) return;
            this.renderFrame(ts);
            this._rafId = requestAnimationFrame(loop);
        };
        this._rafId = requestAnimationFrame(loop);
    }

    stop() {
        this._running = false;
        if (this._rafId) {
            cancelAnimationFrame(this._rafId);
            this._rafId = null;
        }
    }

    /**
     * 单帧渲染
     */
    renderFrame(timestamp) {
        if (!this._firstFrameLogged) {
            this._firstFrameLogged = true;
            console.log("[MapRenderer] 首帧渲染");
        }
        try {
            const ctx = this.ctx;
            const w = this.width;
            const h = this.height;

            // 若画布尺寸异常，跳过本帧
            if (w <= 0 || h <= 0) {
                console.warn("[MapRenderer] 画布尺寸异常，跳过渲染", w, h);
                return;
            }

            // 清空画布并填充背景色（防止透明黑）
            ctx.clearRect(0, 0, w, h);
            ctx.fillStyle = "#0f172a";
            ctx.fillRect(0, 0, w, h);

            // 若地图数据尚未加载，显示提示文字
            if (!this.state.mapNodes || this.state.mapNodes.size === 0) {
                ctx.fillStyle = "#94a3b8";
                ctx.font = "16px sans-serif";
                ctx.textAlign = "center";
                ctx.textBaseline = "middle";
                ctx.fillText("正在加载地图数据...", w / 2, h / 2);
                return;
            }

            // 1. 网格背景
            drawGrid(ctx, this, w, h);

            // 2. 道路边
            drawEdges(ctx, this);

            // 3. 节点
            drawNodes(ctx, this);

            // 4. 车辆轨迹
            for (const v of this.state.getVehiclesArray()) {
                let ve = this._vehicleEntities.get(v.id);
                if (!ve) {
                    ve = new VehicleEntity(v);
                    this._vehicleEntities.set(v.id, ve);
                }
                ve.updateFromState(v);
                ve.renderTrail(ctx, this);
            }

            // 5. 规划路径（虚线）
            for (const v of this.state.getVehiclesArray()) {
                const ve = this._vehicleEntities.get(v.id);
                if (ve) ve.renderRoute(ctx, this);
            }

            // 6. 车辆
            for (const v of this.state.getVehiclesArray()) {
                const ve = this._vehicleEntities.get(v.id);
                if (ve) ve.render(ctx, this, timestamp);
            }

            // 7. 任务
            for (const t of this.state.getTasksArray()) {
                let te = this._taskEntities.get(t.id);
                if (!te) {
                    te = new TaskEntity(t);
                    this._taskEntities.set(t.id, te);
                }
                te.updateFromState(t);
                te.render(ctx, this, timestamp);
            }

            // 8. 充电站特效
            for (const s of this.state.getStationsArray()) {
                let se = this._stationEntities.get(s.id);
                if (!se) {
                    se = new StationEntity(s);
                    this._stationEntities.set(s.id, se);
                }
                se.updateFromState(s);
                se.render(ctx, this, timestamp);
            }
        } catch (err) {
            console.error("[MapRenderer] 渲染帧错误:", err);
        }
    }
}
