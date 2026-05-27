/**
 * 数学工具函数
 */

/**
 * 线性插值
 * @param {number} a 起点
 * @param {number} b 终点
 * @param {number} t 比例 0~1
 */
export function lerp(a, b, t) {
    return a + (b - a) * t;
}

/**
 * 限制数值范围
 */
export function clamp(val, min, max) {
    return Math.max(min, Math.min(max, val));
}

/**
 * 二维欧氏距离
 */
export function dist(x1, y1, x2, y2) {
    const dx = x2 - x1;
    const dy = y2 - y1;
    return Math.sqrt(dx * dx + dy * dy);
}

/**
 * 根据地图节点自动计算最佳视口
 * @param {Map<number, object>} mapNodes 节点 Map
 * @param {number} canvasWidth 画布宽度
 * @param {number} canvasHeight 画布高度
 * @param {number} padding 边距像素
 * @returns {{centerX: number, centerY: number, zoom: number}}
 */
export function fitViewToMap(mapNodes, canvasWidth, canvasHeight, padding = 40) {
    if (!mapNodes || mapNodes.size === 0) {
        return { centerX: 0, centerY: 0, zoom: 1 };
    }
    let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
    for (const n of mapNodes.values()) {
        if (n.x < minX) minX = n.x;
        if (n.x > maxX) maxX = n.x;
        if (n.y < minY) minY = n.y;
        if (n.y > maxY) maxY = n.y;
    }
    const worldW = maxX - minX;
    const worldH = maxY - minY;
    const availableW = Math.max(1, canvasWidth - padding * 2);
    const availableH = Math.max(1, canvasHeight - padding * 2);
    const scaleX = availableW / (worldW || 1);
    const scaleY = availableH / (worldH || 1);
    const zoom = Math.max(0.01, Math.min(scaleX, scaleY));
    return {
        centerX: (minX + maxX) / 2,
        centerY: (minY + maxY) / 2,
        zoom,
    };
}
