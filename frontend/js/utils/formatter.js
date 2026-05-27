/**
 * 格式化工具函数
 */

/**
 * 将分钟数格式化为 HH:MM
 * @param {number} minutes
 * @returns {string}
 */
export function formatTime(minutes) {
    const h = Math.floor(minutes / 60);
    const m = Math.floor(minutes % 60);
    return `${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}`;
}

/**
 * 格式化电量百分比
 * @param {number} percent
 * @returns {string}
 */
export function formatBattery(percent) {
    return `${Math.round(percent)}%`;
}

/**
 * 格式化距离
 * @param {number} km
 * @returns {string}
 */
export function formatDistance(km) {
    if (km < 1) {
        return `${(km * 1000).toFixed(0)}m`;
    }
    return `${km.toFixed(1)}km`;
}

/**
 * 格式化载重
 * @param {number} kg
 * @returns {string}
 */
export function formatLoad(kg) {
    return `${Math.round(kg)}kg`;
}
