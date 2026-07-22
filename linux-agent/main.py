# main.py - DroidClaw Linux 端 CLI 入口
# 用法：
#   python main.py "发微信给妈妈说我到了"
#   python main.py --flow wechat_send --var contact=妈妈 --var message=我到了
#   python main.py --list-flows
# 从 config.py 读配置，环境变量可覆盖；初始化设备/LLM/Agent 后执行任务。
import argparse
import os
import sys

# 确保能 import 同目录下的模块（config/device/agent）
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import config
from device.client import DeviceClient
from agent.core import Agent


def parse_var(s):
    """解析 --var KEY=VALUE 参数。"""
    if "=" not in s:
        raise argparse.ArgumentTypeError("--var 需为 KEY=VALUE 形式，如 contact=妈妈")
    k, v = s.split("=", 1)
    return k.strip(), v


def init_llm_client():
    """初始化 OpenAI 兼容 LLM 客户端。

    flow 模式不需要 LLM，故即使未配置 key 也允许启动；
    仅在进入 workflow 模式真正调用时才会因 key 缺失报错。
    """
    try:
        from openai import OpenAI
    except ImportError:
        print("[warn] 未安装 openai 库，workflow 模式不可用（flow 模式仍可运行）")
        return None
    api_key = config.LLM_API_KEY
    if not api_key:
        print("[warn] 未配置 LLM_API_KEY，workflow 模式调用 LLM 时将失败")
    return OpenAI(api_key=api_key, base_url=config.LLM_BASE_URL)


def print_flow_result(result):
    """打印 flow 模式执行结果。"""
    print("\n===== Flow 执行结果 =====")
    print("flow: {}".format(result.get("name", "")))
    print("成功: {}".format("是" if result.get("success") else "否"))
    print("步骤日志:")
    for log in result.get("logs", []):
        status = "✓" if log.get("status") == "success" else "✗"
        line = "  [{}] 步骤{} {} ({}ms)".format(
            status, log.get("step"), log.get("action"), log.get("duration_ms", 0))
        if log.get("error"):
            line += " | 错误: {}".format(log["error"])
            if log.get("params"):
                line += " | 参数: {}".format(log["params"])
        print(line)


def print_workflow_result(result):
    """打印 workflow 模式执行结果。"""
    print("\n===== Workflow 执行结果 =====")
    print("成功: {}".format("是" if result.get("success") else "否"))
    print("步数: {}".format(result.get("steps", 0)))
    print("最终 Activity: {}".format(result.get("final_activity", "")))
    print("原因: {}".format(result.get("reason", "")))
    print("操作历史:")
    for h in result.get("history", []):
        print("  步骤{} [{}] {} → {}".format(
            h.get("step"), h.get("state_activity", ""),
            h.get("action"), h.get("result")))


def main():
    parser = argparse.ArgumentParser(
        description="DroidClaw 风格双模式 AI 手机自动化 Agent（Linux 端）")
    parser.add_argument("task", nargs="?", default=None,
                        help="自然语言任务，如 \"发微信给妈妈说我到了\"")
    parser.add_argument("--flow", default=None,
                        help="指定 flow 名执行（确定性模式，0 LLM 调用）")
    parser.add_argument("--var", action="append", default=[], type=parse_var,
                        help="flow 变量，KEY=VALUE，可多次指定")
    parser.add_argument("--list-flows", action="store_true",
                        help="列出所有可用 flow")
    parser.add_argument("--host", default=None,
                        help="Android 设端主机地址（覆盖配置）")
    parser.add_argument("--port", default=None, type=int,
                        help="Android 设端端口（覆盖配置）")
    args = parser.parse_args()

    # ===== 初始化设备客户端并健康检查 =====
    device = DeviceClient(host=args.host, port=args.port)
    try:
        health = device.health()
        if health.get("status") != "ok":
            print("[error] 设备健康检查返回异常: {}".format(health))
            sys.exit(1)
        print("[info] 设备已连接: {}".format(device.base_url))
    except Exception as e:
        print("[error] 无法连接 Android 设端 {}: {}".format(device.base_url, e))
        sys.exit(1)

    # ===== 初始化 LLM 客户端 =====
    llm_client = init_llm_client()

    # ===== 初始化 Agent =====
    agent = Agent(device, llm_client, config.FLOWS_DIR, config.SKILLS_DIR)

    # ===== --list-flows：列出 flow 后退出 =====
    if args.list_flows:
        print("\n可用 flow 列表:")
        flows = agent.list_flows()
        if not flows:
            print("  （无）")
        for f in flows:
            print("  - {} : {}".format(f["name"], f["description"]))
            print("      触发关键词: {}".format(f["trigger_keywords"]))
            print("      文件: {}".format(f["path"]))
        return

    # ===== 执行任务 =====
    if args.flow:
        # 指定 flow 执行
        variables = {k: v for k, v in args.var}
        result = agent.run_flow(args.flow, variables)
        print_flow_result(result)
    elif args.task:
        # 自动匹配 flow 或走 workflow
        result = agent.run(args.task)
        # 根据返回结构判断是 flow 还是 workflow 结果
        if "logs" in result:
            print_flow_result(result)
        else:
            print_workflow_result(result)
    else:
        parser.print_help()
        print("\n[error] 请提供任务文本或指定 --flow")
        sys.exit(1)


if __name__ == "__main__":
    main()
