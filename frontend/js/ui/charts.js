/**
 * Canvas 图表绘制模块
 * 包含收益曲线、任务饼图、车辆利用率条形图
 */

/**
 * 收益曲线（最近 100 个点，带渐变填充）
 */
export class ScoreChart {
    constructor(canvasId) {
        this.canvas = document.getElementById(canvasId);
        this.ctx = this.canvas.getContext("2d");
        this.dpr = window.devicePixelRatio || 1;
        this.data = []; // { time, score }
        this._resize();
        window.addEventListener("resize", () => this._resize());
    }

    _resize() {
        const rect = this.canvas.parentElement.getBoundingClientRect();
        this.width = rect.width;
        this.height = rect.height;
        this.canvas.width = this.width * this.dpr;
        this.canvas.height = this.height * this.dpr;
        this.canvas.style.width = `${this.width}px`;
        this.canvas.style.height = `${this.height}px`;
        this.ctx.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
    }

    push(score) {
        this.data.push(score);
        if (this.data.length > 100) this.data.shift();
    }

    render() {
        const ctx = this.ctx;
        const w = this.width;
        const h = this.height;
        const pad = { top: 10, right: 10, bottom: 20, left: 40 };
        const chartW = w - pad.left - pad.right;
        const chartH = h - pad.top - pad.bottom;

        ctx.clearRect(0, 0, w, h);
        if (this.data.length < 2) return;

        const minScore = Math.min(...this.data);
        const maxScore = Math.max(...this.data);
        const range = maxScore - minScore || 1;

        const getX = (i) => pad.left + (i / (this.data.length - 1)) * chartW;
        const getY = (v) => pad.top + chartH - ((v - minScore) / range) * chartH;

        // 渐变填充
        const grad = ctx.createLinearGradient(0, pad.top, 0, pad.top + chartH);
        grad.addColorStop(0, "rgba(16, 185, 129, 0.35)");
        grad.addColorStop(1, "rgba(16, 185, 129, 0.0)");

        ctx.beginPath();
        ctx.moveTo(getX(0), getY(this.data[0]));
        for (let i = 1; i < this.data.length; i++) {
            ctx.lineTo(getX(i), getY(this.data[i]));
        }
        ctx.lineTo(getX(this.data.length - 1), pad.top + chartH);
        ctx.lineTo(getX(0), pad.top + chartH);
        ctx.closePath();
        ctx.fillStyle = grad;
        ctx.fill();

        // 曲线
        ctx.strokeStyle = "#10b981";
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.moveTo(getX(0), getY(this.data[0]));
        for (let i = 1; i < this.data.length; i++) {
            ctx.lineTo(getX(i), getY(this.data[i]));
        }
        ctx.stroke();

        // Y 轴标签
        ctx.fillStyle = "#94a3b8";
        ctx.font = "10px sans-serif";
        ctx.textAlign = "right";
        ctx.textBaseline = "middle";
        ctx.fillText(Math.round(maxScore).toString(), pad.left - 6, pad.top);
        ctx.fillText(Math.round(minScore).toString(), pad.left - 6, pad.top + chartH);
    }
}

/**
 * 任务分布环形图（donut chart），中心显示总数
 */
export class TaskPieChart {
    constructor(canvasId) {
        this.canvas = document.getElementById(canvasId);
        this.ctx = this.canvas.getContext("2d");
        this.dpr = window.devicePixelRatio || 1;
        this.stats = { PENDING: 0, ASSIGNED: 0, PICKED_UP: 0, DELIVERING: 0, COMPLETED: 0, FAILED: 0 };
        this._resize();
        window.addEventListener("resize", () => this._resize());
    }

    _resize() {
        const rect = this.canvas.parentElement.getBoundingClientRect();
        this.width = rect.width;
        this.height = rect.height;
        this.canvas.width = this.width * this.dpr;
        this.canvas.height = this.height * this.dpr;
        this.canvas.style.width = `${this.width}px`;
        this.canvas.style.height = `${this.height}px`;
        this.ctx.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
    }

    update(tasks) {
        const s = { PENDING: 0, ASSIGNED: 0, PICKED_UP: 0, DELIVERING: 0, COMPLETED: 0, FAILED: 0 };
        for (const t of tasks) {
            if (s[t.status] !== undefined) s[t.status]++;
        }
        this.stats = s;
    }

    render() {
        const ctx = this.ctx;
        const w = this.width;
        const h = this.height;
        const cx = w / 2;
        const cy = h / 2;
        const radius = Math.min(w, h) / 2 - 16;
        const innerRadius = radius * 0.55;

        ctx.clearRect(0, 0, w, h);

        const colors = {
            PENDING: "#ef4444",
            ASSIGNED: "#f59e0b",
            PICKED_UP: "#8b5cf6",
            DELIVERING: "#ec4899",
            COMPLETED: "#10b981",
            FAILED: "#64748b",
        };

        const total = Object.values(this.stats).reduce((a, b) => a + b, 0);
        if (total === 0) {
            ctx.fillStyle = "#64748b";
            ctx.font = "12px sans-serif";
            ctx.textAlign = "center";
            ctx.textBaseline = "middle";
            ctx.fillText("暂无数据", cx, cy);
            return;
        }

        let startAngle = -Math.PI / 2;
        for (const [status, count] of Object.entries(this.stats)) {
            if (count === 0) continue;
            const angle = (count / total) * Math.PI * 2;
            ctx.fillStyle = colors[status];
            ctx.beginPath();
            ctx.arc(cx, cy, radius, startAngle, startAngle + angle);
            ctx.arc(cx, cy, innerRadius, startAngle + angle, startAngle, true);
            ctx.closePath();
            ctx.fill();
            startAngle += angle;
        }

        // 中心总数
        ctx.fillStyle = "#f1f5f9";
        ctx.font = "bold 18px sans-serif";
        ctx.textAlign = "center";
        ctx.textBaseline = "bottom";
        ctx.fillText(String(total), cx, cy + 2);
        ctx.font = "11px sans-serif";
        ctx.fillStyle = "#94a3b8";
        ctx.textBaseline = "top";
        ctx.fillText("任务总数", cx, cy + 4);
    }
}

/**
 * 车辆利用率水平条形图
 */
export class VehicleUtilChart {
    constructor(canvasId) {
        this.canvas = document.getElementById(canvasId);
        this.ctx = this.canvas.getContext("2d");
        this.dpr = window.devicePixelRatio || 1;
        this.data = []; // { id, utilization }
        this._resize();
        window.addEventListener("resize", () => this._resize());
    }

    _resize() {
        const rect = this.canvas.parentElement.getBoundingClientRect();
        this.width = rect.width;
        this.height = rect.height;
        this.canvas.width = this.width * this.dpr;
        this.canvas.height = this.height * this.dpr;
        this.canvas.style.width = `${this.width}px`;
        this.canvas.style.height = `${this.height}px`;
        this.ctx.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
    }

    update(vehicles) {
        this.data = vehicles
            .map((v) => ({
                id: v.id,
                utilization: v.utilization ?? 0, // 后端可能提供
            }))
            .sort((a, b) => b.utilization - a.utilization);
        // 若后端未提供利用率，用简单估算：非 IDLE 时间比例无法直接获取，这里先展示 0
    }

    render() {
        const ctx = this.ctx;
        const w = this.width;
        const h = this.height;
        const pad = { top: 8, right: 10, bottom: 8, left: 36 };
        const chartW = w - pad.left - pad.right;
        const chartH = h - pad.top - pad.bottom;

        ctx.clearRect(0, 0, w, h);
        if (this.data.length === 0) return;

        const barH = Math.min(14, (chartH - (this.data.length - 1) * 4) / this.data.length);
        const maxUtil = Math.max(...this.data.map((d) => d.utilization), 1);

        ctx.font = "10px sans-serif";
        ctx.textAlign = "right";
        ctx.textBaseline = "middle";

        this.data.forEach((d, i) => {
            const y = pad.top + i * (barH + 4);
            const bw = (d.utilization / maxUtil) * chartW;

            // 标签
            ctx.fillStyle = "#94a3b8";
            ctx.fillText(`V${d.id}`, pad.left - 6, y + barH / 2);

            // 背景条
            ctx.fillStyle = "#334155";
            ctx.fillRect(pad.left, y, chartW, barH);

            // 填充
            ctx.fillStyle = "#3b82f6";
            ctx.fillRect(pad.left, y, bw, barH);
        });
    }
}
