#!/usr/bin/env python3
"""
一键启动 IoT Demo 后端 + 所有模拟传感器脚本。

用法:
    python3 start_demo.py

功能:
  1. 启动 FastAPI 后端 (uvicorn)
  2. 启动全部 5 个 edge_mock 模拟传感器脚本
  3. 终端打印前端访问地址
  4. 按 Ctrl+C 一次停止所有子进程

注意:
  请使用项目 venv 中的 Python 运行此脚本，以确保所有依赖可用:
      ./venv/bin/python start_demo.py
"""

import signal
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent

# 日志目录
LOG_DIR = PROJECT_ROOT / "logs"
LOG_DIR.mkdir(exist_ok=True)
BACKEND_HOST = "0.0.0.0"
BACKEND_PORT = 8000

MOCK_SCRIPTS = [
    "mock_machine_temp_01.py",
    "mock_machine_temp_02.py",
    "mock_env_th.py",
    "mock_prod_counter_01.py",
    "mock_prod_counter_02.py",
]

REQUIRED_PACKAGES = ["paho.mqtt", "influxdb_client", "fastapi", "uvicorn"]


def check_python_environment() -> None:
    """检查当前 Python 是否包含运行后端和模拟脚本所需的依赖。"""
    missing = []
    for package in REQUIRED_PACKAGES:
        try:
            __import__(package)
        except ImportError:
            missing.append(package)
    if missing:
        print("=" * 60)
        print("❌ 当前 Python 环境缺少以下依赖：")
        for pkg in missing:
            print(f"   - {pkg}")
        print()
        print(f"当前解释器: {sys.executable}")
        print("请使用项目 venv 运行此脚本:")
        print(f"    {PROJECT_ROOT / 'venv/bin/python'} start_demo.py")
        print("或先激活 venv 再执行：")
        print("    source venv/bin/activate")
        print("    python3 start_demo.py")
        print("=" * 60)
        sys.exit(1)


def parse_env() -> dict[str, str]:
    """从 .env 读取后端端口，没有则使用默认值。"""
    cfg = {}
    env_path = PROJECT_ROOT / ".env"
    if env_path.exists():
        with open(env_path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                if "=" in line:
                    k, v = line.split("=", 1)
                    v = v.split("#", 1)[0].strip()
                    cfg[k.strip()] = v
    return cfg


def wait_for_backend(port: int, timeout: int = 30) -> bool:
    """轮询后端 /api/health，确认服务已就绪。"""
    url = f"http://localhost:{port}/api/health"
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2) as resp:
                if resp.status == 200:
                    return True
        except Exception:
            time.sleep(0.5)
    return False


def main():
    check_python_environment()

    cfg = parse_env()
    backend_port = int(cfg.get("BACKEND_PORT", BACKEND_PORT))
    python = sys.executable
    frontend_url = f"http://localhost:{backend_port}/static/index.html"
    health_url = f"http://localhost:{backend_port}/api/health"

    print("=" * 60)
    print("  IoT Demo 一键启动")
    print(f"  Python: {python}")
    print("=" * 60)

    # 1. 启动后端
    print("[1/3] 启动 FastAPI 后端 ...")
    backend_cmd = [
        python, "-m", "uvicorn", "backend.main:app",
        "--host", BACKEND_HOST,
        "--port", str(backend_port),
    ]
    backend_log = open(LOG_DIR / "backend.log", "a")
    backend_proc = subprocess.Popen(
        backend_cmd,
        cwd=PROJECT_ROOT,
        stdout=backend_log,
        stderr=subprocess.STDOUT,
    )

    # 等待后端就绪
    print("[2/3] 等待后端就绪 ...")
    if not wait_for_backend(backend_port, timeout=30):
        print("❌ 后端未在 30 秒内启动，请检查日志。")
        backend_proc.terminate()
        sys.exit(1)
    print(f"    后端已就绪: {health_url}")

    # 2. 启动模拟传感器（使用与当前脚本相同的 Python 解释器）
    print(f"[3/3] 启动 5 个 edge_mock 模拟传感器脚本 ...")
    mock_procs = []
    mock_logs = []
    for i, script in enumerate(MOCK_SCRIPTS):
        log_file = open(LOG_DIR / f"mock_{i+1}_{script.replace('.py', '')}.log", "a")
        mock_logs.append(log_file)
        cmd = [python, script]
        proc = subprocess.Popen(
            cmd,
            cwd=PROJECT_ROOT / "edge_mock",
            stdout=log_file,
            stderr=subprocess.STDOUT,
        )
        mock_procs.append(proc)

    print("\n" + "=" * 60)
    print(f"  ✅ 前端地址: {frontend_url}")
    print(f"  健康检查: {health_url}")
    print(f"  日志目录: {LOG_DIR}")
    print("=" * 60)
    print("  按 Ctrl+C 停止所有服务\n")
    print("  (终端不再输出实时数据，请查看 logs/ 目录或前端页面)\n")

    # 3. 主循环：等待 Ctrl+C，然后统一清理子进程
    all_procs = [backend_proc] + mock_procs
    all_logs = [backend_log] + mock_logs
    shutting_down = False

    def _shutdown(signum, frame):
        nonlocal shutting_down
        if shutting_down:
            return
        shutting_down = True
        print("\n[shutdown] 正在停止所有服务 ...")
        for proc in all_procs:
            proc.terminate()
        time.sleep(1)
        for proc in all_procs:
            if proc.poll() is None:
                proc.kill()
        for lf in all_logs:
            try:
                lf.close()
            except Exception:
                pass
        print("[shutdown] 所有服务已停止。日志保存在 logs/ 目录。")
        sys.exit(0)

    # 显式注册信号处理器（先重置为 SIG_DFL 以覆盖 shell 对后台进程的 SIG_IGN）
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    signal.signal(signal.SIGTERM, signal.SIG_DFL)
    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)

    while True:
        time.sleep(1)
        for proc in all_procs:
            if proc.poll() is not None:
                print(f"[warn] 子进程 PID={proc.pid} 已退出 (code={proc.returncode})")


if __name__ == "__main__":
    main()
