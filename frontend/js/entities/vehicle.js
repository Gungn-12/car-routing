/**
 * 车辆实体渲染
 */

import { lerp, clamp } from "../utils/math.js";
import { drawGlow } from "../utils/animation.js";

const INTERPOLATION_DURATION = 1000; // ms

const STATUS_COLORS = {
    IDLE: "#10b981",
    RUNNING: "#3b82f6",
    CHARGING: "#eab308",
    WAITING_CHARGE: "#94a3b8",
    RETURNING: "#8b5cf6",
    RUNNING_TO_CHARGE: "#f97316",
};

export class VehicleEntity {
    constructor(stateObj) {
        this.id = stateObj.id;
        this.x = stateObj.x;
        this.y = stateObj.y;
        this.status = stateObj.status;
        this.batteryPercent = stateObj.battery_percent ?? 100;
        this.currentLoad = stateObj.current_load ?? 0;
        this.maxLoad = stateObj.max_load ?? 200;
        this.route = stateObj.route ?? [];
        this.targetTaskId = stateObj.target_task_id ?? null;
        this.chargeCount = stateObj.charge_count ?? 0;

        // 插值用
        this._prevX = stateObj.x;
        this._prevY = stateObj.y;
        this._targetX = stateObj.x;
        this._targetY = stateObj.y;
        this._updateTime = performance.now();
        this._trail = [];
    }

    updateFromState(stateObj) {
        this.status = stateObj.status;
        this.batteryPercent = stateObj.battery_percent ?? this.batteryPercent;
        this.currentLoad = stateObj.current_load ?? this.currentLoad;
        this.maxLoad = stateObj.max_load ?? this.maxLoad;
        this.route = stateObj.route ?? [];
        this.targetTaskId = stateObj.target_task_id ?? null;
        this.chargeCount = stateObj.charge_count ?? this.chargeCount;

        // 更新插值目标
        this._prevX = this._targetX;
        this._prevY = this._targetY;
        this._targetX = stateObj.x;
        this._targetY = stateObj.y;
        this._updateTime = performance.now();

        // 轨迹
        if (this._trail.length > 50) this._trail.shift();
        this._trail.push([stateObj.x, stateObj.y]);
    }

    interpolatePosition(now) {
        const elapsed = now - this._updateTime;
        const t = clamp(elapsed / INTERPOLATION_DURATION, 0, 1);
        return {
            x: lerp(this._prevX, this._targetX, t),
            y: lerp(this._prevY, this._targetY, t),
        };
    }

    render(ctx, mapRenderer, now) {
        const pos = this.interpolatePosition(now);
        const s = mapRenderer.worldToScreen(pos.x, pos.y);
        const color = STATUS_COLORS[this.status] || STATUS_COLORS.IDLE;
        const radius = 8;

        // 外圈光晕
        drawGlow(ctx, s.x, s.y, radius * 3, color, 0.35);

        // 车辆主体
        ctx.fillStyle = color;
        ctx.beginPath();
        ctx.arc(s.x, s.y, radius, 0, Math.PI * 2);
        ctx.fill();

        // 边框
        ctx.strokeStyle = "rgba(255,255,255,0.6)";
        ctx.lineWidth = 1.5;
        ctx.stroke();

        // 电量条（车辆正上方 24x4px，绿到红渐变）
        const barW = 24;
        const barH = 4;
        const barX = s.x - barW / 2;
        const barY = s.y - radius - 8;

        ctx.fillStyle = "#1e293b";
        ctx.fillRect(barX, barY, barW, barH);

        const battFill = clamp(this.batteryPercent / 100, 0, 1) * barW;
        const battColor = this.batteryPercent > 50 ? "#10b981" : this.batteryPercent > 20 ? "#f59e0b" : "#ef4444";
        ctx.fillStyle = battColor;
        ctx.fillRect(barX, barY, battFill, barH);

        // ID 标签
        ctx.fillStyle = "#f1f5f9";
        ctx.font = "10px sans-serif";
        ctx.textAlign = "center";
        ctx.textBaseline = "top";
        ctx.fillText(`V${this.id}`, s.x, s.y + radius + 4);

        // 方向箭头（如果 RUNNING 且 route 非空）
        if ((this.status === "RUNNING" || this.status === "RETURNING" || this.status === "RUNNING_TO_CHARGE") && this.route.length > 0) {
            const nextNode = mapRenderer.state.getNodeById(this.route[0]);
            if (nextNode) {
                const ns = mapRenderer.worldToScreen(nextNode.x, nextNode.y);
                const angle = Math.atan2(ns.y - s.y, ns.x - s.x);
                const arrowLen = 14;
                const ax = s.x + Math.cos(angle) * arrowLen;
                const ay = s.y + Math.sin(angle) * arrowLen;
                ctx.strokeStyle = color;
                ctx.lineWidth = 2;
                ctx.beginPath();
                ctx.moveTo(s.x, s.y);
                ctx.lineTo(ax, ay);
                ctx.stroke();

                // 箭头尖端
                ctx.fillStyle = color;
                ctx.beginPath();
                ctx.moveTo(ax, ay);
                ctx.lineTo(ax - 5 * Math.cos(angle - 0.4), ay - 5 * Math.sin(angle - 0.4));
                ctx.lineTo(ax - 5 * Math.cos(angle + 0.4), ay - 5 * Math.sin(angle + 0.4));
                ctx.closePath();
                ctx.fill();
            }
        }
    }

    renderTrail(ctx, mapRenderer) {
        if (this._trail.length < 2) return;
        ctx.strokeStyle = STATUS_COLORS[this.status] || STATUS_COLORS.IDLE;
        ctx.globalAlpha = 0.25;
        ctx.lineWidth = 2;
        ctx.lineCap = "round";
        ctx.lineJoin = "round";
        ctx.beginPath();
        const first = mapRenderer.worldToScreen(this._trail[0][0], this._trail[0][1]);
        ctx.moveTo(first.x, first.y);
        for (let i = 1; i < this._trail.length; i++) {
            const p = mapRenderer.worldToScreen(this._trail[i][0], this._trail[i][1]);
            ctx.lineTo(p.x, p.y);
        }
        ctx.stroke();
        ctx.globalAlpha = 1.0;
    }

    renderRoute(ctx, mapRenderer) {
        if (!this.route || this.route.length < 2) return;
        const color = STATUS_COLORS[this.status] || STATUS_COLORS.IDLE;
        ctx.strokeStyle = color;
        ctx.globalAlpha = 0.35;
        ctx.lineWidth = 2;
        ctx.setLineDash([6, 4]);
        ctx.beginPath();
        const startNode = mapRenderer.state.getNodeById(this.route[0]);
        if (startNode) {
            const s = mapRenderer.worldToScreen(startNode.x, startNode.y);
            ctx.moveTo(s.x, s.y);
        }
        for (let i = 1; i < this.route.length; i++) {
            const node = mapRenderer.state.getNodeById(this.route[i]);
            if (node) {
                const p = mapRenderer.worldToScreen(node.x, node.y);
                ctx.lineTo(p.x, p.y);
            }
        }
        ctx.stroke();
        ctx.setLineDash([]);
        ctx.globalAlpha = 1.0;
    }
}
