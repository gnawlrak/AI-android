# agent/workflow.py - LLM 驱动的核心循环（perception → reasoning → action → verify）
# workflow 模式：LLM 规划多步任务，每步感知屏幕、推理动作、执行并验证变化。
import hashlib
import json

from config import LLM_MODEL, MAX_STEPS, MAX_RETRY


class WorkflowAgent:
    """LLM 驱动的手机自动化 Agent。

    核心循环：perception(截图+UI树) → reasoning(LLM 决策) → action(执行) → verify(验证变化)。
    不把截图 base64 发给 LLM（省 token），只发简化后的 ui_tree。
    注：可扩展为把截图发给多模态 VLM，只需在 _build_prompt 里追加 image_url 消息。
    """

    # LLM 输出的合法 action 集合
    VALID_ACTIONS = {"tap", "swipe", "input", "press", "launch", "done"}

    def __init__(self, device, llm_client, model=None):
        # llm_client: openai.OpenAI 实例（兼容 OpenAI/Claude/Gemini 的 OpenAI 兼容 API）
        self.device = device
        self.llm_client = llm_client
        self.model = model or LLM_MODEL

    def run(self, task, skill_prompt=""):
        """执行任务，返回执行结果 dict。

        Args:
            task: 自然语言任务描述
            skill_prompt: 匹配到的 skill 正文（拼到 prompt 里作为额外指导），可选
        Returns:
            {"success":bool, "steps":int, "history":[...], "final_activity":str, "reason":str}
        """
        history = []
        final_activity = ""

        for step in range(1, MAX_STEPS + 1):
            # ===== 1. perception 感知 =====
            try:
                before = self.device.screenshot()
            except Exception as e:
                history.append(self._history_entry(step, "", "perception",
                                                   "截图失败: {}".format(e)))
                break
            activity = before.get("activity", "")
            final_activity = activity
            ui_tree = before.get("ui_tree", []) or []

            # ===== 2. reasoning 推理 =====
            decision = self._reason(task, history, activity, ui_tree, skill_prompt)
            if decision is None:
                # LLM 连续失败，终止
                history.append(self._history_entry(
                    step, activity, "reasoning", "LLM 推理失败，终止任务"))
                return {"success": False, "steps": step, "history": history,
                        "final_activity": final_activity, "reason": "LLM 推理失败"}

            action = decision.get("action", "")
            target = decision.get("target", {}) or {}
            expect = decision.get("expect", "")
            thinking = decision.get("thinking", "")

            # action=done 表示任务完成
            if action == "done":
                history.append(self._history_entry(
                    step, activity, "done",
                    "任务完成: {}".format(decision.get("reason", ""))))
                return {"success": True, "steps": step, "history": history,
                        "final_activity": final_activity,
                        "reason": decision.get("reason", "任务完成")}

            # ===== 3. action 执行 =====
            action_desc = self._format_action_desc(action, target)
            try:
                self._execute_action(action, target, ui_tree)
            except Exception as e:
                # 执行失败（如 tap_text 找不到控件），记录后重新推理
                history.append(self._history_entry(
                    step, activity, action_desc, "执行失败: {}".format(e)))
                continue

            # 等待界面响应
            self.device.wait(800)

            # ===== 4. verify 验证 =====
            try:
                after = self.device.screenshot()
            except Exception:
                after = before
            verify_result = self._verify(before, after, expect)
            history.append(self._history_entry(
                step, activity, action_desc, verify_result))
            final_activity = after.get("activity", final_activity)

            # 记录 thinking 到最后一条历史，便于调试（不单独成步）
            history[-1]["thinking"] = thinking

        # 达到最大步数仍未完成
        return {"success": False, "steps": MAX_STEPS, "history": history,
                "final_activity": final_activity, "reason": "达到最大步数 {}".format(MAX_STEPS)}

    # ==================== reasoning 推理 ====================

    def _reason(self, task, history, activity, ui_tree, skill_prompt):
        """调用 LLM 决策下一步，返回解析后的 dict。失败返回 None。

        最多重试 MAX_RETRY 次（针对 JSON 解析失败 / API 异常）。
        """
        prompt = self._build_prompt(task, history, activity, ui_tree, skill_prompt)
        for attempt in range(MAX_RETRY):
            try:
                content = self._call_llm(prompt)
                decision = json.loads(content)
                # 校验 action 合法性
                if decision.get("action") in self.VALID_ACTIONS:
                    return decision
                # action 非法，提示后重试
                prompt = prompt + "\n\n注意：上次输出的 action 非法，请输出 {} 之一。".format(
                    ",".join(sorted(self.VALID_ACTIONS)))
            except json.JSONDecodeError:
                # JSON 解析失败，重试
                continue
            except Exception as e:
                # API 异常，重试
                print("[workflow] LLM 调用异常(尝试 {}): {}".format(attempt + 1, e))
                continue
        return None

    def _call_llm(self, prompt):
        """调用 LLM，强制 JSON 输出，返回原始文本内容。"""
        messages = [
            {
                "role": "system",
                "content": (
                    "你是一个 Android 手机自动化 Agent。通过分析 UI 树决定下一步动作，"
                    "完成用户的任务。你必须只输出合法 JSON。"
                ),
            },
            {"role": "user", "content": prompt},
        ]
        resp = self.llm_client.chat.completions.create(
            model=self.model,
            messages=messages,
            response_format={"type": "json_object"},
            temperature=0.2,
        )
        return resp.choices[0].message.content

    def _build_prompt(self, task, history, activity, ui_tree, skill_prompt):
        """构建发给 LLM 的 prompt。

        包含：任务、最近 5 步历史摘要、当前 activity、简化后的 ui_tree。
        不包含截图 base64（省 token）；如需 VLM 可在此扩展 image_url 消息。
        """
        recent = history[-5:] if len(history) > 5 else history
        history_lines = []
        for h in recent:
            history_lines.append("- 步骤{}: 在 {} 上执行 [{}], 结果: {}".format(
                h.get("step"), h.get("state_activity"), h.get("action"), h.get("result")))
        history_text = "\n".join(history_lines) if history_lines else "（暂无历史）"

        simplified = self._simplify_ui_tree(ui_tree)
        ui_text = json.dumps(simplified, ensure_ascii=False)
        # 防止 ui_text 过长截断（保留前 4000 字符）
        if len(ui_text) > 4000:
            ui_text = ui_text[:4000] + "...(截断)"

        skill_section = ""
        if skill_prompt:
            skill_section = "\n\n{}\n".format(skill_prompt)

        prompt = (
            "## 任务\n{task}\n"
            "{skill}\n"
            "## 当前状态\n"
            "当前 Activity: {activity}\n"
            "当前 UI 树（仅保留有 text 或 clickable 的节点）:\n{ui}\n\n"
            "## 操作历史（最近 5 步）\n{hist}\n\n"
            "## 可用动作\n"
            "tap|swipe|input|press|launch|done\n"
            "target.type 可选: text(点击该文字控件) | coords(坐标 [x,y]) | id(ui_tree 节点 id)\n"
            "  - tap: target.value 为 text/coords/id\n"
            "  - swipe: target.value 为 [[x1,y1],[x2,y2]] 起止坐标\n"
            "  - input: target.value 为要输入的文本\n"
            "  - press: target.value 为 back|home|recent\n"
            "  - launch: target.value 为包名\n"
            "  - done: 任务完成\n"
            "## 输出格式（严格 JSON）\n"
            '{{"thinking":"分析当前屏幕...","action":"动作名",'
            '"target":{{"type":"text|coords|id","value":"..."}},'
            '"expect":"执行后预期发生什么","reason":"为什么这么做"}}\n'
        ).format(task=task, skill=skill_section, activity=activity,
                 ui=ui_text, hist=history_text)
        return prompt

    # ==================== action 执行 ====================

    def _execute_action(self, action, target, ui_tree):
        """根据 LLM 决策执行动作。失败抛异常。"""
        ttype = (target or {}).get("type")
        tval = (target or {}).get("value")

        if action == "tap":
            x, y = self._resolve_point(ttype, tval, ui_tree)
            self.device.tap(x, y)
        elif action == "swipe":
            x1, y1, x2, y2 = self._resolve_swipe_points(tval, ui_tree)
            self.device.swipe(x1, y1, x2, y2, 300)
        elif action == "input":
            if not tval:
                raise ValueError("input 动作缺少要输入的文本")
            self.device.input(str(tval))
        elif action == "press":
            if not tval:
                raise ValueError("press 动作缺少 key")
            self.device.press(str(tval))
        elif action == "launch":
            if not tval:
                raise ValueError("launch 动作缺少 package")
            self.device.launch(str(tval))
        else:
            raise ValueError("未知 action: {}".format(action))

    def _resolve_point(self, ttype, tval, ui_tree):
        """把 target 解析成点击坐标 (x, y)。"""
        if ttype == "coords":
            # tval 形如 [x, y]
            return int(tval[0]), int(tval[1])
        if ttype == "text":
            return self._find_text_center(ui_tree, str(tval))
        if ttype == "id":
            return self._find_id_center(ui_tree, int(tval))
        raise ValueError("无法解析 tap 目标: type={}, value={}".format(ttype, tval))

    def _resolve_swipe_points(self, tval, ui_tree):
        """解析 swipe 的起止坐标，返回 (x1,y1,x2,y2)。"""
        # tval 形如 [[x1,y1],[x2,y2]]
        if isinstance(tval, list) and len(tval) == 2 and isinstance(tval[0], list):
            return int(tval[0][0]), int(tval[0][1]), int(tval[1][0]), int(tval[1][1])
        raise ValueError("swipe 目标需为 [[x1,y1],[x2,y2]]，实际: {}".format(tval))

    def _find_text_center(self, ui_tree, text):
        """在 ui_tree 找 text 匹配节点，返回 bounds 中心。找不到抛异常。"""
        for node in ui_tree:
            if node.get("text", "") == text:
                bounds = node.get("bounds")
                if bounds and len(bounds) == 4:
                    l, t, r, b = bounds
                    return (l + r) // 2, (t + b) // 2
        raise ValueError("未找到文字为 {!r} 的控件".format(text))

    def _find_id_center(self, ui_tree, node_id):
        """在 ui_tree 找 id 匹配节点，返回 bounds 中心。找不到抛异常。"""
        for node in ui_tree:
            if node.get("id") == node_id:
                bounds = node.get("bounds")
                if bounds and len(bounds) == 4:
                    l, t, r, b = bounds
                    return (l + r) // 2, (t + b) // 2
        raise ValueError("未找到 id={} 的控件".format(node_id))

    # ==================== verify 验证 ====================

    def _verify(self, before, after, expect):
        """对比执行前后状态，返回结果描述字符串。"""
        before_activity = before.get("activity", "")
        after_activity = after.get("activity", "")
        before_hash = self._ui_tree_hash(before.get("ui_tree", []) or [])
        after_hash = self._ui_tree_hash(after.get("ui_tree", []) or [])

        activity_changed = before_activity != after_activity
        tree_changed = before_hash != after_hash

        if not activity_changed and not tree_changed:
            return "点击无效，屏幕无变化"

        # 有变化，进一步检查是否符合 expect
        if expect:
            # 把 expect 中的关键词与 after 的 activity/ui 文本比对
            after_texts = self._collect_texts(after)
            after_blob = after_activity + " " + " ".join(after_texts)
            # 简单分词：按非字母数字汉字分割
            keywords = self._extract_keywords(expect)
            missed = [kw for kw in keywords if kw and kw not in after_blob]
            if missed:
                return "屏幕有变化但不符合预期(缺少关键词 {})".format(",".join(missed))
        return "屏幕发生变化{}".format(
            "，Activity: {}→{}".format(before_activity, after_activity) if activity_changed else "")

    def _ui_tree_hash(self, ui_tree):
        """计算 ui_tree 的哈希，用于检测变化。"""
        items = []
        for node in ui_tree:
            items.append((node.get("text", ""), node.get("desc", ""),
                          node.get("class", ""), tuple(node.get("bounds", []) or []),
                          node.get("clickable", False)))
        return hashlib.md5(repr(items).encode("utf-8")).hexdigest()

    def _collect_texts(self, ss):
        """收集 screenshot 结果里所有节点的 text/desc。"""
        texts = []
        for node in ss.get("ui_tree", []) or []:
            t = node.get("text", "")
            if t:
                texts.append(t)
            d = node.get("desc", "")
            if d:
                texts.append(d)
        return texts

    def _extract_keywords(self, expect):
        """从 expect 描述里提取关键词（长度>=2 的片段），用于验证。"""
        # 简单按空白和标点分割，保留长度>=2 的片段
        import re
        parts = re.split(r"[\s,，。.、;；!！?？:：]+", expect)
        return [p for p in parts if len(p) >= 2]

    # ==================== 辅助 ====================

    def _simplify_ui_tree(self, ui_tree):
        """简化 ui_tree：只保留有 text 或 clickable=True 的节点，精简字段。"""
        result = []
        for node in ui_tree:
            text = node.get("text", "")
            desc = node.get("desc", "")
            clickable = node.get("clickable", False)
            if not text and not desc and not clickable:
                continue
            result.append({
                "id": node.get("id"),
                "text": text,
                "desc": desc,
                "class": node.get("class", ""),
                "bounds": node.get("bounds"),
                "clickable": clickable,
            })
        return result

    def _format_action_desc(self, action, target):
        """格式化动作描述，用于 history 记录。"""
        if not target:
            return str(action)
        return "{} {}".format(action, target.get("value", ""))

    def _history_entry(self, step, state_activity, action, result):
        """构造一条 history 记录。"""
        return {
            "step": step,
            "state_activity": state_activity,
            "action": action,
            "result": result,
        }
