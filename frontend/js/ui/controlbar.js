/**
 * 控制栏事件绑定
 */

import {
    postStartSimulation,
    postPauseSimulation,
    postResumeSimulation,
    postResetSimulation,
    postRunStaticComparison,
} from "../api.js";

/**
 * 初始化控制栏
 * @param {AppState} state
 * @param {Function} onConfigChange 配置变化回调
 */
export function initControlbar(state, onConfigChange) {
    const strategySelect = document.getElementById("strategySelect");
    const btnStart = document.getElementById("btnStart");
    const btnPause = document.getElementById("btnPause");
    const btnReset = document.getElementById("btnReset");
    const speedBtns = document.querySelectorAll(".btn-speed");
    const compareModal = document.getElementById("compareModal");
    const compareBody = document.getElementById("compareBody");
    const modalClose = document.querySelector(".modal-close");

    // 策略切换：重置并重新启动
    if (strategySelect) {
        strategySelect.addEventListener("change", async () => {
            const strategy = strategySelect.value;
            try {
                await postResetSimulation();
                await postStartSimulation({
                    map_size: "medium",
                    strategy,
                    num_vehicles: 10,
                    duration_minutes: 300,
                    speed_multiplier: state.speedMultiplier || 1,
                });
                if (onConfigChange) onConfigChange({ strategy });
            } catch (err) {
                alert("启动仿真失败：" + err.message);
            }
        });
    }

    // 开始按钮
    if (btnStart) {
        btnStart.addEventListener("click", async () => {
            try {
                if (state.isRunning) return;
                const strategy = strategySelect ? strategySelect.value : "nearest_first";
                await postStartSimulation({
                    map_size: "medium",
                    strategy,
                    num_vehicles: 10,
                    duration_minutes: 300,
                    speed_multiplier: state.speedMultiplier || 1,
                });
            } catch (err) {
                alert("启动仿真失败：" + err.message);
            }
        });
    }

    // 暂停/恢复按钮
    if (btnPause) {
        btnPause.addEventListener("click", async () => {
            try {
                if (state.isRunning) {
                    await postPauseSimulation();
                    btnPause.textContent = "恢复";
                } else {
                    await postResumeSimulation();
                    btnPause.textContent = "暂停";
                }
            } catch (err) {
                alert("操作失败：" + err.message);
            }
        });
    }

    // 重置按钮
    if (btnReset) {
        btnReset.addEventListener("click", async () => {
            try {
                await postResetSimulation();
                if (btnPause) btnPause.textContent = "暂停";
            } catch (err) {
                alert("重置失败：" + err.message);
            }
        });
    }

    // 速度切换
    speedBtns.forEach((btn) => {
        btn.addEventListener("click", async () => {
            const speed = Number(btn.dataset.speed);
            state.speedMultiplier = speed;
            speedBtns.forEach((b) => b.classList.remove("active"));
            btn.classList.add("active");
            // 若仿真正在运行，需要后端支持动态调速；这里先更新前端状态
        });
    });
    // 默认选中 1x
    const defaultSpeed = document.querySelector('.btn-speed[data-speed="1"]');
    if (defaultSpeed) defaultSpeed.classList.add("active");

    // 静态对比按钮（若页面中存在）
    const btnCompare = document.getElementById("btnCompare");
    if (btnCompare) {
        btnCompare.addEventListener("click", async () => {
            try {
                btnCompare.disabled = true;
                const result = await postRunStaticComparison("nearest_first");
                showCompareModal(result);
            } catch (err) {
                alert("对比失败：" + err.message);
            } finally {
                btnCompare.disabled = false;
            }
        });
    }

    if (modalClose) {
        modalClose.addEventListener("click", hideCompareModal);
    }
    if (compareModal) {
        compareModal.querySelector(".modal-overlay")?.addEventListener("click", hideCompareModal);
    }

    function showCompareModal(data) {
        if (!compareBody || !compareModal) return;
        compareBody.innerHTML = `
            <table class="compare-table">
                <thead>
                    <tr><th>指标</th><th>动态调度</th><th>静态调度</th><th>差异</th></tr>
                </thead>
                <tbody>
                    <tr>
                        <td>总得分</td>
                        <td class="num">${Math.round(data.dynamic_score).toLocaleString()}</td>
                        <td class="num">${Math.round(data.static_score).toLocaleString()}</td>
                        <td class="num ${data.gap_percent >= 0 ? 'positive' : 'negative'}">${data.gap_percent >= 0 ? '+' : ''}${data.gap_percent.toFixed(1)}%</td>
                    </tr>
                    <tr>
                        <td>已完成任务</td>
                        <td class="num">${data.dynamic_completed}</td>
                        <td class="num">${data.static_completed}</td>
                        <td class="num ${data.dynamic_completed >= data.static_completed ? 'positive' : 'negative'}">${data.dynamic_completed - data.static_completed}</td>
                    </tr>
                </tbody>
            </table>
            <div class="compare-analysis">${data.analysis || ''}</div>
        `;
        compareModal.classList.remove("hidden");
    }

    function hideCompareModal() {
        if (compareModal) compareModal.classList.add("hidden");
    }
}
