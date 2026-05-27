/**
 * 动画与特效工具函数
 */

/**
 * 线性缓动
 */
export function easeLinear(t) {
    return t;
}

/**
 * 三次方缓出
 */
export function easeOutCubic(t) {
    return 1 - Math.pow(1 - t, 3);
}

/**
 * 创建脉冲动画对象
 * @param {number} startTime 开始时间戳（performance.now）
 * @param {number} duration 周期时长 ms
 * @returns {object} { getPhase(now) -> 0..1 }
 */
export function createPulseAnimation(startTime, duration = 2000) {
    return {
        getPhase(now) {
            const elapsed = (now - startTime) % duration;
            return elapsed / duration;
        },
    };
}

/**
 * 绘制径向光晕
 * @param {CanvasRenderingContext2D} ctx
 * @param {number} x 屏幕坐标 x
 * @param {number} y 屏幕坐标 y
 * @param {number} radius 光晕半径
 * @param {string} color 中心颜色
 * @param {number} intensity 强度 0~1
 */
export function drawGlow(ctx, x, y, radius, color, intensity = 0.6) {
    const grad = ctx.createRadialGradient(x, y, 0, x, y, radius);
    const alpha = Math.floor(intensity * 255)
        .toString(16)
        .padStart(2, "0");
    grad.addColorStop(0, color + alpha);
    grad.addColorStop(0.4, color + "40");
    grad.addColorStop(1, color + "00");
    ctx.fillStyle = grad;
    ctx.beginPath();
    ctx.arc(x, y, radius, 0, Math.PI * 2);
    ctx.fill();
}
