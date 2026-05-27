/**
 * 绘制不同类型节点
 * 仓库=蓝色方块带发光、取货点=绿色圆点带包裹图标、送货点=橙色圆点带房屋图标、
 * 充电站=黄色闪电符号带脉冲光环、路口=灰色小点
 */

import { drawGlow } from "../utils/animation.js";

const NODE_COLORS = {
    WAREHOUSE: "#3b82f6",
    PICKUP: "#10b981",
    DELIVERY: "#f59e0b",
    STATION: "#eab308",
    INTERSECTION: "#64748b",
};

export function drawNodes(ctx, mapRenderer) {
    const state = mapRenderer.state;
    for (const node of state.mapNodes.values()) {
        const s = mapRenderer.worldToScreen(node.x, node.y);
        const type = node.type || "INTERSECTION";
        const color = NODE_COLORS[type] || NODE_COLORS.INTERSECTION;

        switch (type) {
            case "WAREHOUSE":
                drawWarehouse(ctx, s.x, s.y, color);
                break;
            case "PICKUP":
                drawPickup(ctx, s.x, s.y, color);
                break;
            case "DELIVERY":
                drawDelivery(ctx, s.x, s.y, color);
                break;
            case "STATION":
                drawStationNode(ctx, s.x, s.y, color);
                break;
            default:
                drawIntersection(ctx, s.x, s.y, color);
        }
    }
}

function drawWarehouse(ctx, x, y, color) {
    const size = 10;
    drawGlow(ctx, x, y, 24, color, 0.5);
    ctx.fillStyle = color;
    ctx.shadowColor = color;
    ctx.shadowBlur = 12;
    ctx.fillRect(x - size / 2, y - size / 2, size, size);
    ctx.shadowBlur = 0;
    // 内部小方块装饰
    ctx.fillStyle = "rgba(255,255,255,0.3)";
    ctx.fillRect(x - size / 4, y - size / 4, size / 2, size / 2);
}

function drawPickup(ctx, x, y, color) {
    const r = 6;
    drawGlow(ctx, x, y, 18, color, 0.4);
    ctx.fillStyle = color;
    ctx.shadowColor = color;
    ctx.shadowBlur = 10;
    ctx.beginPath();
    ctx.arc(x, y, r, 0, Math.PI * 2);
    ctx.fill();
    ctx.shadowBlur = 0;
    // 包裹图标（简化为小矩形）
    ctx.fillStyle = "rgba(255,255,255,0.8)";
    ctx.fillRect(x - 3, y - 3, 6, 6);
}

function drawDelivery(ctx, x, y, color) {
    const r = 6;
    drawGlow(ctx, x, y, 18, color, 0.4);
    ctx.fillStyle = color;
    ctx.shadowColor = color;
    ctx.shadowBlur = 10;
    ctx.beginPath();
    ctx.arc(x, y, r, 0, Math.PI * 2);
    ctx.fill();
    ctx.shadowBlur = 0;
    // 房屋图标（简化为三角形屋顶+矩形）
    ctx.fillStyle = "rgba(255,255,255,0.8)";
    ctx.beginPath();
    ctx.moveTo(x, y - 4);
    ctx.lineTo(x - 4, y + 2);
    ctx.lineTo(x + 4, y + 2);
    ctx.closePath();
    ctx.fill();
}

function drawStationNode(ctx, x, y, color) {
    drawGlow(ctx, x, y, 20, color, 0.5);
    ctx.fillStyle = color;
    ctx.shadowColor = color;
    ctx.shadowBlur = 14;
    ctx.beginPath();
    ctx.arc(x, y, 7, 0, Math.PI * 2);
    ctx.fill();
    ctx.shadowBlur = 0;
    // 闪电符号
    ctx.strokeStyle = "#1a1a1a";
    ctx.lineWidth = 2;
    ctx.lineJoin = "round";
    ctx.beginPath();
    ctx.moveTo(x + 1, y - 4);
    ctx.lineTo(x - 3, y + 1);
    ctx.lineTo(x, y + 1);
    ctx.lineTo(x - 1, y + 4);
    ctx.lineTo(x + 3, y - 1);
    ctx.lineTo(x, y - 1);
    ctx.closePath();
    ctx.stroke();
}

function drawIntersection(ctx, x, y, color) {
    ctx.fillStyle = color;
    ctx.beginPath();
    ctx.arc(x, y, 2.5, 0, Math.PI * 2);
    ctx.fill();
}
