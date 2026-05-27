"""
FastAPI 应用入口
同时托管后端 API 与前端静态文件，实现"一键启动"。
"""

import os

import uvicorn
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware

from api.routes import router

# ------------------------------------------------------------------------------
# 应用实例
# ------------------------------------------------------------------------------

app = FastAPI(
    title="新能源物流车队协同调度仿真系统",
    description="基于 Web 全栈架构的 E-VRP 实时仿真与可视化平台，集成遗传算法与强化学习求解器。",
    version="1.0.0",
)

# ------------------------------------------------------------------------------
# 中间件
# ------------------------------------------------------------------------------

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ------------------------------------------------------------------------------
# 路由注册
# ------------------------------------------------------------------------------

app.include_router(router)

# ------------------------------------------------------------------------------
# 前端静态文件托管
# ------------------------------------------------------------------------------

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
FRONTEND_DIR = os.path.join(BASE_DIR, "../frontend")

if os.path.isdir(FRONTEND_DIR):
    app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
else:
    print(f"[警告] 前端目录不存在: {FRONTEND_DIR}")

# ------------------------------------------------------------------------------
# 启动入口
# ------------------------------------------------------------------------------

if __name__ == "__main__":
    print("=" * 60)
    print("新能源物流车队协同调度仿真系统")
    print("=" * 60)
    print("API 文档: http://localhost:8000/docs")
    print("前端界面: http://localhost:8000")
    print("=" * 60)
    uvicorn.run(app, host="0.0.0.0", port=8000)
