# agent/flow.py - 确定性 flow 执行器（0 LLM 调用）
# 解析并执行 YAML 宏任务，按步骤确定性执行，不调用 LLM。
# 支持变量替换 {{var}}、tap_text（UI 树文字匹配点击）、断言等。
import re
import time

import yaml


class FlowExecutor:
    """执行确定性 YAML flow 宏。

    flow 文件结构：开头 YAML frontmatter（name/description/trigger_keywords），
    随后是 steps 列表（每个步骤是含 action 字段的 dict）。
    """

    # 变量替换正则：匹配 {{var_name}}
    VAR_PATTERN = re.compile(r"\{\{\s*(\w+)\s*\}\}")

    def load_flow(self, path):
        """加载并解析 YAML flow 文件，返回 dict。

        返回结构：{name, description, trigger_keywords, steps:[...]}
        若文件无 frontmatter，则整体作为 steps 列表。
        """
        with open(path, "r", encoding="utf-8") as f:
            content = f.read()
        meta, body = self._split_frontmatter(content)
        steps = yaml.safe_load(body) if body.strip() else []
        if steps is None:
            steps = []
        result = dict(meta) if meta else {}
        result["steps"] = steps
        result.setdefault("name", "")
        result.setdefault("description", "")
        result.setdefault("trigger_keywords", [])
        return result

    def _split_frontmatter(self, content):
        """把文件内容拆成 (frontmatter_dict, body_str)。

        支持 YAML frontmatter（首行 --- ... ---）。无 frontmatter 时返回 ({}, 原文)。
        """
        content = content.lstrip("\ufeff")
        if not content.startswith("---"):
            return {}, content
        # 去掉首个 ---
        rest = content[3:]
        # 找下一个 ---
        end_idx = rest.find("\n---")
        if end_idx == -1:
            return {}, content
        front_str = rest[:end_idx]
        body_str = rest[end_idx + 4:]  # 跳过 \n---
        # 去掉 body 开头的换行
        body_str = body_str.lstrip("\n")
        try:
            meta = yaml.safe_load(front_str) or {}
        except yaml.YAMLError:
            meta = {}
        return meta, body_str

    def run(self, flow_data, device, variables=None):
        """按步骤执行 flow。

        Args:
            flow_data: load_flow 返回的 dict（含 steps）
            device: DeviceClient 实例
            variables: 变量字典，用于替换步骤里的 {{var}}
        Returns:
            {"success":bool, "logs":[...], "name":str}
            logs 每项：{step, action, status:"success"|"fail", duration_ms, error?}
        """
        variables = variables or {}
        # 先对整个 flow 做变量替换（深拷贝避免污染原数据）
        steps = self._substitute(flow_data.get("steps", []), variables)
        logs = []
        name = flow_data.get("name", "")
        for i, step in enumerate(steps):
            action = step.get("action", "unknown")
            t0 = time.time()
            try:
                self._exec_step(step, device)
                duration_ms = int((time.time() - t0) * 1000)
                logs.append({
                    "step": i + 1,
                    "action": action,
                    "status": "success",
                    "duration_ms": duration_ms,
                })
            except Exception as e:
                duration_ms = int((time.time() - t0) * 1000)
                logs.append({
                    "step": i + 1,
                    "action": action,
                    "status": "fail",
                    "duration_ms": duration_ms,
                    "error": str(e),
                    "params": {k: v for k, v in step.items() if k != "action"},
                })
                # 任意步骤失败则整体失败并返回（确定性 flow 不跳过失败步骤）
                return {"success": False, "logs": logs, "name": name}
        return {"success": True, "logs": logs, "name": name}

    # ==================== 变量替换 ====================

    def _substitute(self, obj, variables):
        """递归替换 obj 里的 {{var}} 占位符。支持 str/list/dict。"""
        if isinstance(obj, str):
            return self._substitute_str(obj, variables)
        if isinstance(obj, list):
            return [self._substitute(x, variables) for x in obj]
        if isinstance(obj, dict):
            return {k: self._substitute(v, variables) for k, v in obj.items()}
        return obj

    def _substitute_str(self, s, variables):
        """替换字符串里的 {{var}}。未定义变量保留原样并发出警告（不抛异常）。"""
        def repl(m):
            key = m.group(1)
            if key in variables:
                return str(variables[key])
            # 变量未定义，保留原占位符（便于排查）
            return m.group(0)
        return self.VAR_PATTERN.sub(repl, s)

    # ==================== 步骤执行 ====================

    def _exec_step(self, step, device):
        """执行单个步骤。失败抛异常，由 run 捕获记录日志。"""
        action = step.get("action")
        if action == "launch":
            device.launch(step["package"], step.get("activity"))
        elif action == "tap":
            device.tap(step["x"], step["y"])
        elif action == "tap_text":
            self._tap_text(device, step["text"])
        elif action == "swipe":
            device.swipe(step["x1"], step["y1"], step["x2"], step["y2"],
                         step.get("duration", 300))
        elif action == "swipe_up":
            self._swipe_direction(device, "up")
        elif action == "swipe_down":
            self._swipe_direction(device, "down")
        elif action == "swipe_left":
            self._swipe_direction(device, "left")
        elif action == "swipe_right":
            self._swipe_direction(device, "right")
        elif action == "input":
            # 可选先点击输入框（tap_text 或 x/y），再输入文本
            if "tap_text" in step:
                self._tap_text(device, step["tap_text"])
                device.wait(300)
            elif "x" in step and "y" in step:
                device.tap(step["x"], step["y"])
                device.wait(300)
            device.input(step["text"])
        elif action == "press":
            device.press(step["key"])
        elif action == "wait":
            device.wait(step["ms"])
        elif action == "screenshot":
            # 拍照但不做断言
            device.screenshot()
        elif action == "assert_activity":
            self._assert_activity(device, step["activity"])
        elif action == "assert_text":
            self._assert_text(device, step["text"])
        else:
            raise ValueError("未知 flow 步骤 action: {}".format(action))

    def _tap_text(self, device, text):
        """在 UI 树里找 text 匹配节点，点击其 bounds 中心。

        匹配规则：node["text"] == 目标文字（精确匹配）。
        找不到则抛异常。
        """
        ss = device.screenshot()
        ui_tree = ss.get("ui_tree", []) or []
        for node in ui_tree:
            if node.get("text", "") == text:
                bounds = node.get("bounds")
                if not bounds or len(bounds) != 4:
                    continue
                l, t, r, b = bounds
                cx = (l + r) // 2
                cy = (t + b) // 2
                device.tap(cx, cy)
                return
        raise ValueError("tap_text 未找到文字为 {!r} 的控件".format(text))

    def _swipe_direction(self, device, direction):
        """四向滑动：用屏幕中间和默认距离。"""
        w, h = self._screen_size(device)
        cx, cy = w // 2, h // 2
        if direction == "up":
            device.swipe(cx, int(h * 0.75), cx, int(h * 0.25), 300)
        elif direction == "down":
            device.swipe(cx, int(h * 0.25), cx, int(h * 0.75), 300)
        elif direction == "left":
            device.swipe(int(w * 0.8), cy, int(w * 0.2), cy, 300)
        elif direction == "right":
            device.swipe(int(w * 0.2), cy, int(w * 0.8), cy, 300)

    def _screen_size(self, device):
        """从 screenshot 的 ui_tree 推断屏幕物理尺寸，回退 1080x2400。"""
        try:
            ss = device.screenshot()
        except Exception:
            return 1080, 2400
        ui_tree = ss.get("ui_tree", []) or []
        max_r = max_b = 0
        for node in ui_tree:
            bounds = node.get("bounds")
            if not bounds or len(bounds) != 4:
                continue
            l, t, r, b = bounds
            if r > max_r:
                max_r = r
            if b > max_b:
                max_b = b
        if max_r <= 0 or max_b <= 0:
            return 1080, 2400
        return max_r, max_b

    def _assert_activity(self, device, expected):
        """断言当前 Activity 等于 expected，不符合抛异常。"""
        cur = device.get_activity().get("activity", "")
        if cur != expected:
            raise AssertionError(
                "assert_activity 失败: 期望 {!r}, 实际 {!r}".format(expected, cur))

    def _assert_text(self, device, text):
        """断言当前 UI 树里存在 text，没有抛异常。"""
        ss = device.screenshot()
        ui_tree = ss.get("ui_tree", []) or []
        for node in ui_tree:
            if node.get("text", "") == text:
                return
        raise AssertionError("assert_text 失败: 未在屏幕找到文字 {!r}".format(text))
