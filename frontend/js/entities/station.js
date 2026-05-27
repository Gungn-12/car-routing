/**
 * 充电站实体渲染
 */

import { drawGlow } from "../utils/animation.js";
import { clamp } from "../utils/math.js";

export class StationEntity {
    constructor(stateObj) {
        this.id = stateObj.id;
        this.nodeId = stateObj.node_id;
        this.x = stateObj.x;
        this.y = stateObj.y;
        this.queueLength = stateObj.queue_length ?? 0;
        this.busyPiles = stateObj.busy_piles ?? 0;
        this.totalPiles = stateObj.total_piles ?? 5;
        this.currentLoadFactor = stateObj.current_load_factor ?? 0;
    }

    updateFromState(stateObj) {
        this.nodeId = stateObj.node_id;
        this.x = stateObj.x;
        this.y = stateObj.y;
        this.queueLength = stateObj.queue_length ?? 0;
        this.busyPiles = stateObj.busy_piles ?? 0;
        this.totalPiles = stateObj.total_piles ?? 5;
        this.currentLoadFactor = stateObj.current_load_factor ?? 0;
    }

    render(ctx, mapRenderer, now) {
        const s = mapRenderer.worldToScreen(this.x, this.y);
        const color = "#eab308";

        // 负荷光环（根据 load_factor 变化半径和颜色强度）
        const load = clamp(this.currentLoadFactor, 0, 1);
        const glowRadius = 20 + load * 30;
        const intensity = 0.3 + load * 0.5;
        drawGlow(ctx, s.x, s.y, glowRadius, load > 0.8 ? "#ef4444" : color, intensity);

        // 黄色闪电图标
        ctx.fillStyle = color;
        ctx.shadowColor = color;
        ctx.shadowBlur = 12;
        ctx.beginPath();
        ctx.arc(s.x, s.y, 8, 0, Math.PI * 2);
        ctx.fill();
        ctx.shadowBlur = 0;

        // 闪电符号
        ctx.strokeStyle = "#1a1a1a";
        ctx.lineWidth = 2;
        ctx.lineJoin = "round";
        ctx.beginPath();
        ctx.moveTo(s.x + 1, s.y - 5);
        ctx.lineTo(s.x - 3, s.y + 1);
        ctx.lineTo(s.x, s.y + 1);
        ctx.lineTo(s.x - 1, s.y + 5);
        ctx.lineTo(s.x + 3, s.y - 1);
        ctx.lineTo(s.x, s.y - 1);
        ctx.closePath();
        ctx.stroke();

        // 排队数字（红色小圆角矩形）
        if (this.queueLength > 0) {
            const qw = 18;
            const qh = 14;
            const qx = s.x + 10;
            const qy = s.y - 14;
            ctx.fillStyle = "#ef4444";
            ctx.beginPath();
            ctx.roundRect(qx, qy, qw, qh, 4);
            ctx.fill();
            ctx.fillStyle = "#fff";
            ctx.font = "bold 10px sans-serif";
            ctx.textAlign = "center";
            ctx.textBaseline = "middle";
            ctx.fillText(String(this.queueLength), qx + qw / 2, qy + qh / 2);
        }

        // 充电桩指示（小圆点阵列，绿=空闲，红=占用）
        const dotR = 2.5;
        const gap = 7;
        const startX = s.x - ((this.totalPiles - 1) * gap) / 2;
        const startY = s.y + 14;
        for (let i = 0; i < this.totalPiles; i++) {
            const dx = startX + i * gap;
            const isBusy = i < this.busyPiles;
            ctx.fillStyle = isBusy ? "#ef4444" : "#10b981";
            ctx.beginPath();
            ctx.arc(dx, startY, dotR, 0, Math.PI * 2);
            ctx.fill();
        }
    }
}
