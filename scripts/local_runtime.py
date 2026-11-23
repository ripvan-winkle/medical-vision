"""Operate the installed macOS dev workstation using its existing data and services."""

import fcntl
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from sqlalchemy.engine import make_url

from medical_vision_api.account_provisioning import (
    read_initial_passwords,
    verify_initial_logins,
)
from medical_vision_api.manage import prepare_accounts

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "apps/web"
STATE = ROOT / "storage/local/workstation"
PG = "medicalvision-v17-samples-pg"
LLM_ROOT = ROOT.parent / "medical-llm"
RAG = LLM_ROOT / "docs/local-notes/vision-invited-learning/run.py"
PORTS = {"web": 15173, "api": 18181, "rag": 56503}
CWD = {"web": WEB, "api": ROOT}
API_COMMAND = [sys.executable, "-m", "uvicorn", "medical_vision_api.ordinary:create_ordinary_app",
               "--factory", "--host", "127.0.0.1", "--port", "18181", "--no-access-log"]
WEB_COMMAND = [str(WEB / "node_modules/.bin/vite"), "--host", "127.0.0.1", "--port", "15173", "--strictPort"]


def output(*args):
    return subprocess.check_output(args, text=True, stderr=subprocess.DEVNULL).strip()


def listener(role):
    result = subprocess.run(["lsof", "-nP", "-t", f"-iTCP:{PORTS[role]}", "-sTCP:LISTEN"],
                            capture_output=True, text=True, check=False)
    pids = set(result.stdout.split())
    if len(pids) > 1:
        raise RuntimeError(f"{role} 端口上发现多个监听进程")
    return next(iter(pids), None)


def verify_owner(role, pid):
    actual = output("lsof", "-a", "-p", pid, "-d", "cwd", "-Fn").splitlines()
    args = output("ps", "-p", pid, "-o", "command=")
    marker = "medical_vision_api.ordinary:create_ordinary_app" if role == "api" else "vite"
    endpoints = output("lsof", "-nP", "-a", "-p", pid, f"-iTCP:{PORTS[role]}", "-sTCP:LISTEN", "-Fn")
    names = {line[1:] for line in endpoints.splitlines() if line.startswith("n")}
    if f"n{CWD[role]}" not in actual or marker not in args or names != {f"127.0.0.1:{PORTS[role]}"}:
        raise RuntimeError(f"{PORTS[role]} 被其他服务占用，未接管该端口")


def validate_config():
    from medical_vision_api.invited_learning import load_invitation

    url = make_url(os.environ["VISION_DATABASE_URL"])
    if (url.drivername, url.host, url.port, url.database) != ("postgresql+psycopg", "127.0.0.1", 15643, "vision_app") or url.query:
        raise RuntimeError("数据库配置与统一库 127.0.0.1:15643/vision_app 不符")
    if Path(os.environ["VISION_IMAGE_ROOT"]).resolve() != ROOT / "storage/v17-samples/images":
        raise RuntimeError("影像目录与统一库不配套")
    if Path(os.environ["PYTHONPATH"]).resolve() != ROOT / "apps/api/src":
        raise RuntimeError("API 源码路径与主目录不符")
    for key in ("VISION_IMAGE_ROOT", "VISION_SAMPLE_MANIFEST", "VISION_V03_CV_PYTHON",
                "VISION_V03_CV_MANIFEST", "VISION_V03_CV_WEIGHTS"):
        if not Path(os.environ[key]).exists():
            raise RuntimeError(f"缺少统一工作站配置的 {key}")
    services = load_invitation(Path(os.environ["VISION_INVITED_LEARNING_FILE"]))
    if not services.qwen or not services.vision_knowledge or services.vision_knowledge.keys.port != PORTS["rag"]:
        raise RuntimeError("请恢复统一工作站的 Qwen 与 RAG 私有配置")


def database(start=False):
    verify_container()
    if start:
        subprocess.run(["docker", "start", PG], check=True, stdout=subprocess.DEVNULL)
    if output("docker", "port", PG, "5432/tcp") != "127.0.0.1:15643":
        raise RuntimeError("统一库容器的端口映射不匹配")
    for _ in range(30 if start else 1):
        if subprocess.run(["docker", "exec", PG, "pg_isready", "-U", "vision_app", "-d", "vision_app"],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False).returncode == 0:
            return
        time.sleep(1)
    raise RuntimeError("统一库尚未就绪")


def verify_container():
    mapping = json.loads(output("docker", "inspect", "-f", "{{json .HostConfig.PortBindings}}", PG))
    if (mapping.get("5432/tcp") != [{"HostIp": "127.0.0.1", "HostPort": "15643"}]
            or output("docker", "inspect", "-f", "{{.HostConfig.AutoRemove}}", PG) != "false"):
        raise RuntimeError("数据库容器的持久化或端口配置不符，已中止操作")


def ensure_listener(role, command, cwd):
    if pid := listener(role):
        verify_owner(role, pid)
        return
    log = STATE / f"{role}.log"
    with log.open("ab") as stream:
        child = subprocess.Popen(command, cwd=cwd, stdin=subprocess.DEVNULL, stdout=stream, stderr=stream,
                                 start_new_session=True, close_fds=True)
    for _ in range(40):
        if child.poll() is not None:
            break
        if listener(role):
            return
        time.sleep(0.5)
    raise RuntimeError(f"{role} 未按时就绪，请查看 {log}")


def check_rag():
    recovery = "请由 Medical LLM 维护者按知识服务运行手册检查或恢复原实例"
    if not listener("rag"):
        raise RuntimeError(f"RAG 56503 未监听。{recovery}")
    if not RAG.is_file() or not shutil.which("conda"):
        raise RuntimeError(f"缺少 Medical LLM 知识服务检查入口或 Conda。{recovery}")
    try:
        result = subprocess.run(
            ["conda", "run", "--no-capture-output", "-n", "medical", "python", "-B", str(RAG), "--check"],
            cwd=LLM_ROOT, stdout=subprocess.DEVNULL, timeout=45, check=False,
        )
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"RAG 56503 就绪检查超时。{recovery}") from None
    if result.returncode != 0:
        raise RuntimeError(f"RAG 56503 已监听，就绪检查未通过。{recovery}")


def check():
    database()
    for role in ("api", "web"):
        pid = listener(role)
        if not pid:
            raise RuntimeError(f"{role} 尚未运行")
        verify_owner(role, pid)
        if output("curl", "--noproxy", "*", "-fsS", "--max-time", "4",
                  f"http://127.0.0.1:{PORTS[role]}/api/ready") != '{"status":"ready"}':
            raise RuntimeError(f"{role} 就绪响应异常")
    sockets = output("lsof", "-nP", "-a", "-p", listener("api"), "-iTCP", "-sTCP:ESTABLISHED")
    if "->127.0.0.1:15643 " not in sockets:
        raise RuntimeError("未能确认当前 API 正连接统一业务库")
    check_rag()


def report_ready():
    print("主目录 dev · Web 15173 · API 18181 · PostgreSQL 15643 · Qwen 配置有效 · RAG 56503 签名和向量检查通过")


def stop():
    # Validate all listeners before switching off any part of the workstation.
    verify_container()
    owned = {role: pid for role in CWD if (pid := listener(role))}
    for role, pid in owned.items():
        verify_owner(role, pid)
    for role, pid in owned.items():
        if listener(role) != pid:
            raise RuntimeError(f"{role} 监听进程已变化，请重新检查")
        os.kill(int(pid), 15)
        for _ in range(50):
            if not listener(role):
                break
            time.sleep(0.2)
        else:
            raise RuntimeError(f"{role} 仍在运行，保留数据库")
    subprocess.run(["docker", "stop", PG], check=True)
    print("Vision 已停止。保留业务数据和 Medical LLM 管理的知识服务。")


def main(action):
    os.umask(0o077)
    STATE.mkdir(mode=0o700, parents=True, exist_ok=True)
    if action != "stop":
        validate_config()
    if action in ("up", "stop"):
        with (STATE / "lifecycle.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            if action == "stop":
                return stop()
            passwords = read_initial_passwords()
            running = listener("api")
            if running:
                verify_owner("api", running)
            database(start=True)
            prepare_accounts(passwords, require_current=bool(running))
            ensure_listener("api", API_COMMAND, ROOT)
            ensure_listener("web", WEB_COMMAND, WEB)
            check()
            verify_initial_logins(passwords, production=False)
            return report_ready()
    if action == "status":
        check()
        return report_ready()
    if action == "migrate" and listener("api"):
        raise RuntimeError("请先停止 API 写入并完成配套备份，再执行迁移")
    database(start=True)
    if action in ("api", "web"):
        if pid := listener(action):
            verify_owner(action, pid)
            print(f"{action} 已在运行")
            return
        os.chdir(CWD[action])
        command = API_COMMAND if action == "api" else WEB_COMMAND
        os.execv(command[0], command)
    os.execv(sys.executable, [sys.executable, "-m", "medical_vision_api.manage", action])


if __name__ == "__main__":
    try:
        main(sys.argv[1])
    except (OSError, KeyError, ValueError, subprocess.SubprocessError, RuntimeError) as error:
        sys.exit(f"工作站操作失败：{error}")
