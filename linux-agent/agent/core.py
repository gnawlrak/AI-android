# agent/core.py - Agent 统一入口（双模式调度：flow 确定性 / workflow LLM）
# 根据 task 文本自动匹配 flow（0 LLM 调用），否则启动 LLM workflow 模式。
import os

from config import FLOWS_DIR, SKILLS_DIR
from agent.flow import FlowExecutor
from agent.workflow import WorkflowAgent
from agent.skills import SkillManager


class Agent:
    """双模式 Agent 统一入口。

    - flow 模式：task 命中某 flow 的 trigger_keywords → 确定性执行（0 LLM 调用）
    - workflow 模式：未命中 flow → LLM 驱动的 perception/reasoning/action/verify 循环
    """

    def __init__(self, device, llm_client, flows_dir=None, skills_dir=None):
        self.device = device
        self.llm_client = llm_client
        self.flows_dir = flows_dir or FLOWS_DIR
        self.skills_dir = skills_dir or SKILLS_DIR

        # 各执行器/管理器
        self.flow_executor = FlowExecutor()
        self.skill_manager = SkillManager(self.skills_dir)
        self.workflow_agent = WorkflowAgent(device, llm_client)

        # 已加载的 flow 列表，每项 {name, description, trigger_keywords, path, data}
        self.flows = []
        self._load_flows()

    def _load_flows(self):
        """扫描 FLOWS_DIR 下所有 .yaml/.yml 文件并加载。"""
        self.flows = []
        if not self.flows_dir or not os.path.isdir(self.flows_dir):
            return
        for fname in sorted(os.listdir(self.flows_dir)):
            if not (fname.endswith(".yaml") or fname.endswith(".yml")):
                continue
            path = os.path.join(self.flows_dir, fname)
            try:
                data = self.flow_executor.load_flow(path)
                self.flows.append({
                    "name": data.get("name", os.path.splitext(fname)[0]),
                    "description": data.get("description", ""),
                    "trigger_keywords": data.get("trigger_keywords", []) or [],
                    "path": path,
                    "data": data,
                })
            except Exception as e:
                print("[core] 加载 flow {} 失败: {}".format(fname, e))

    def list_flows(self):
        """列出所有可用 flow，返回 [{name, description, trigger_keywords, path}]。"""
        return [{"name": f["name"], "description": f["description"],
                 "trigger_keywords": f["trigger_keywords"], "path": f["path"]}
                for f in self.flows]

    def match_flow(self, task):
        """根据 task 文本匹配 flow。返回匹配的 flow dict，无匹配返回 None。"""
        if not task:
            return None
        for flow in self.flows:
            for kw in flow.get("trigger_keywords", []):
                if kw and kw in task:
                    return flow
        return None

    def run(self, task):
        """执行任务：先尝试匹配 flow，否则走 workflow 模式。

        Returns:
            flow 模式返回 FlowExecutor.run 的结果（含 logs）
            workflow 模式返回 WorkflowAgent.run 的结果（含 history）
        """
        matched = self.match_flow(task)
        if matched:
            print("匹配到 flow: {}，0 LLM 调用".format(matched["name"]))
            return self.run_flow(matched["name"], {})

        print("未匹配 flow，启动 LLM workflow 模式")
        # 匹配 skill 作为额外 prompt 指导
        skill_prompt = self.skill_manager.get_skill_prompt(task)
        if skill_prompt:
            print("匹配到 skill 提示，已注入 prompt")
        return self.workflow_agent.run(task, skill_prompt)

    def run_flow(self, name, variables=None):
        """按名字执行指定 flow，支持传入变量。

        Args:
            name: flow 名（frontmatter 里的 name，或文件名去扩展名）
            variables: 变量字典，替换 flow 里的 {{var}}
        Returns:
            FlowExecutor.run 的结果
        """
        variables = variables or {}
        flow = None
        for f in self.flows:
            if f["name"] == name or os.path.splitext(os.path.basename(f["path"]))[0] == name:
                flow = f
                break
        if flow is None:
            return {"success": False, "error": "未找到 flow: {}".format(name), "logs": []}
        print("执行 flow: {}（0 LLM 调用）".format(flow["name"]))
        return self.flow_executor.run(flow["data"], self.device, variables)
