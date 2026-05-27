/**
 * 绘制网格背景和坐标系
 */

export function drawGrid(ctx, mapRenderer, width, height) {
    const spacingWorld = 10; // 世界坐标每 10km 一条线
    const zoom = mapRenderer.zoom;

    // 计算当前视口对应的世界范围
    const tl = mapRenderer.screenToWorld(0, 0);
    const br = mapRenderer.screenToWorld(width, height);

    const startX = Math.floor(tl.x / spacingWorld) * spacingWorld;
    const endX = Math.ceil(br.x / spacingWorld) * spacingWorld;
    const startY = Math.floor(tl.y / spacingWorld) * spacingWorld;
    const endY = Math.ceil(br.y / spacingWorld) * spacingWorld;

    ctx.lineWidth = 1;
    ctx.strokeStyle = "#1e293b"; // 深色细网格线

    ctx.beginPath();
    for (let x = startX; x <= endX; x += spacingWorld) {
        const s = mapRenderer.worldToScreen(x, 0);
        ctx.moveTo(s.x, 0);
        ctx.lineTo(s.x, height);
    }
    for (let y = startY; y <= endY; y += spacingWorld) {
        const s = mapRenderer.worldToScreen(0, y);
        ctx.moveTo(0, s.y);
        ctx.lineTo(width, s.y);
    }
    ctx.stroke();

    // 坐标轴（原点）
    const origin = mapRenderer.worldToScreen(0, 0);
    if (origin.x >= 0 && origin.x <= width && origin.y >= 0 && origin.y <= height) {
        ctx.strokeStyle = "#334155";
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.moveTo(origin.x, 0);
        ctx.lineTo(origin.x, height);
        ctx.moveTo(0, origin.y);
        ctx.lineTo(width, origin.y);
        ctx.stroke();
    }
}
