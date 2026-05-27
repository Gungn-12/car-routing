/**
 * 绘制道路边
 * 根据拥堵度设置颜色和线宽
 */

const CONGESTION_STYLES = {
    0: { color: "#334155", width: 2 },
    1: { color: "#10b981", width: 3 },
    2: { color: "#f59e0b", width: 3 },
    3: { color: "#ef4444", width: 5 },
};

export function drawEdges(ctx, mapRenderer) {
    const state = mapRenderer.state;
    const edges = state.mapEdges;
    if (!edges || edges.length === 0) return;

    for (const e of edges) {
        const u = state.getNodeById(e.u);
        const v = state.getNodeById(e.v);
        if (!u || !v) continue;

        const su = mapRenderer.worldToScreen(u.x, u.y);
        const sv = mapRenderer.worldToScreen(v.x, v.y);

        const style = CONGESTION_STYLES[e.congestion] || CONGESTION_STYLES[0];

        ctx.strokeStyle = style.color;
        ctx.lineWidth = style.width;
        ctx.lineCap = "round";
        ctx.beginPath();
        ctx.moveTo(su.x, su.y);
        ctx.lineTo(sv.x, sv.y);
        ctx.stroke();
    }
}
