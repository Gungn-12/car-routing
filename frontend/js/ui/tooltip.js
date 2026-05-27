/**
 * 工具提示管理
 */

const tooltipEl = document.getElementById("tooltip");

/**
 * 显示工具提示
 * @param {number} x 屏幕坐标 x
 * @param {number} y 屏幕坐标 y
 * @param {string} content HTML 内容
 */
export function showTooltip(x, y, content) {
    if (!tooltipEl) return;
    tooltipEl.innerHTML = content;
    tooltipEl.classList.remove("hidden");

    // 防止超出视口右边界
    const rect = tooltipEl.getBoundingClientRect();
    let left = x + 12;
    let top = y + 12;
    if (left + rect.width > window.innerWidth) {
        left = x - rect.width - 12;
    }
    if (top + rect.height > window.innerHeight) {
        top = y - rect.height - 12;
    }
    tooltipEl.style.left = `${left}px`;
    tooltipEl.style.top = `${top}px`;
}

/**
 * 隐藏工具提示
 */
export function hideTooltip() {
    if (!tooltipEl) return;
    tooltipEl.classList.add("hidden");
}
