/**
 * 任务实体渲染
 */

import { drawGlow } from "../utils/animation.js";

const STATUS_COLORS = {
    PENDING: "#ef4444",
    ASSIGNED: "#f59e0b",
    PICKED_UP: "#8b5cf6",
    DELIVERING: "#ec4899",
    COMPLETED: "#10b981",
    FAILED: "#64748b",
};

export class TaskEntity {
    constructor(stateObj) {
        this.id = stateObj.id;
        this.status = stateObj.status;
        this.pickupNodeId = stateObj.pickup_node_id;
        this.deliveryNodeId = stateObj.delivery_node_id;
        this.weightKg = stateObj.weight_kg;
        this.deadline = stateObj.deadline;
        this.assignedVehicleId = stateObj.assigned_vehicle_id;
        this._createAnimStart = performance.now();
    }

    updateFromState(stateObj) {
        this.status = stateObj.status;
        this.assignedVehicleId = stateObj.assigned_vehicle_id;
        this.pickupNodeId = stateObj.pickup_node_id;
        this.deliveryNodeId = stateObj.delivery_node_id;
    }

    render(ctx, mapRenderer, now) {
        const state = mapRenderer.state;
        const color = STATUS_COLORS[this.status] || STATUS_COLORS.PENDING;

        if (this.status === "PENDING") {
            // 红色脉冲波纹 + 圆点
            const node = state.getNodeById(this.pickupNodeId);
            if (!node) return;
            const s = mapRenderer.worldToScreen(node.x, node.y);
            this.renderPulse(ctx, s.x, s.y, now, color);
            ctx.fillStyle = color;
            ctx.beginPath();
            ctx.arc(s.x, s.y, 5, 0, Math.PI * 2);
            ctx.fill();
        } else if (this.status === "ASSIGNED") {
            // 橙色圆点 + 虚线环
            const node = state.getNodeById(this.pickupNodeId);
            if (!node) return;
            const s = mapRenderer.worldToScreen(node.x, node.y);
            ctx.fillStyle = color;
            ctx.beginPath();
            ctx.arc(s.x, s.y, 5, 0, Math.PI * 2);
            ctx.fill();
            ctx.strokeStyle = color;
            ctx.lineWidth = 1.5;
            ctx.setLineDash([3, 3]);
            ctx.beginPath();
            ctx.arc(s.x, s.y, 9, 0, Math.PI * 2);
            ctx.stroke();
            ctx.setLineDash([]);
        } else if (this.status === "PICKED_UP" || this.status === "DELIVERING") {
            // 紫色圆点 + 指向 delivery 的箭头
            const node = state.getNodeById(this.deliveryNodeId);
            if (!node) return;
            const s = mapRenderer.worldToScreen(node.x, node.y);
            ctx.fillStyle = color;
            ctx.beginPath();
            ctx.arc(s.x, s.y, 5, 0, Math.PI * 2);
            ctx.fill();

            // 如果车辆已分配，画一条从车辆到目的地的连线
            if (this.assignedVehicleId != null) {
                const v = state.getVehicleById(this.assignedVehicleId);
                if (v) {
                    const vs = mapRenderer.worldToScreen(v.x, v.y);
                    ctx.strokeStyle = color;
                    ctx.globalAlpha = 0.3;
                    ctx.lineWidth = 1.5;
                    ctx.setLineDash([4, 4]);
                    ctx.beginPath();
                    ctx.moveTo(vs.x, vs.y);
                    ctx.lineTo(s.x, s.y);
                    ctx.stroke();
                    ctx.setLineDash([]);
                    ctx.globalAlpha = 1.0;
                }
            }
        } else if (this.status === "COMPLETED") {
            // 绿色圆点（缩小）
            const node = state.getNodeById(this.deliveryNodeId);
            if (!node) return;
            const s = mapRenderer.worldToScreen(node.x, node.y);
            ctx.fillStyle = color;
            ctx.beginPath();
            ctx.arc(s.x, s.y, 3.5, 0, Math.PI * 2);
            ctx.fill();
        } else if (this.status === "FAILED") {
            // 灰色叉号
            const node = state.getNodeById(this.deliveryNodeId) || state.getNodeById(this.pickupNodeId);
            if (!node) return;
            const s = mapRenderer.worldToScreen(node.x, node.y);
            ctx.strokeStyle = color;
            ctx.lineWidth = 2;
            ctx.beginPath();
            ctx.moveTo(s.x - 4, s.y - 4);
            ctx.lineTo(s.x + 4, s.y + 4);
            ctx.moveTo(s.x + 4, s.y - 4);
            ctx.lineTo(s.x - 4, s.y + 4);
            ctx.stroke();
        }
    }

    renderPulse(ctx, x, y, now, color) {
        const duration = 2000;
        const elapsed = (now - this._createAnimStart) % duration;
        const t = elapsed / duration;
        const radius = 5 + t * 20;
        const alpha = 1 - t;
        drawGlow(ctx, x, y, radius, color, alpha * 0.5);
    }
}
