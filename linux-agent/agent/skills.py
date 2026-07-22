# agent/skills.py - Skill 系统（参考 OpenPocket 的 Markdown skill）
# 加载 Markdown skill 文件，按任务文本匹配，给 LLM 提供额外 prompt 指导。
# skill 文件格式：开头 YAML frontmatter（name/description/trigger_keywords）+ Markdown 正文
import os

import yaml


class SkillManager:
    """管理 skill 的加载、匹配与 prompt 生成。

    每个 skill 是一个 dict：{name, description, trigger_keywords, body}
    body 是 Markdown 正文，作为给 LLM 的额外指导拼到 workflow prompt 里。
    """

    def __init__(self, skills_dir):
        self.skills_dir = skills_dir
        # skills 列表，每项 {name, description, trigger_keywords, body, path}
        self.skills = []
        if skills_dir and os.path.isdir(skills_dir):
            self.load_skills(skills_dir)

    def load_skills(self, skills_dir):
        """加载目录下所有 .md 文件作为 skill。返回 skills 列表。"""
        self.skills = []
        if not os.path.isdir(skills_dir):
            return self.skills
        for fname in sorted(os.listdir(skills_dir)):
            if not fname.endswith(".md"):
                continue
            path = os.path.join(skills_dir, fname)
            try:
                skill = self._parse_skill_file(path)
                if skill:
                    self.skills.append(skill)
            except Exception as e:
                # 单个 skill 解析失败不影响其他 skill
                print("[skills] 解析 {} 失败: {}".format(fname, e))
        return self.skills

    def _parse_skill_file(self, path):
        """解析单个 skill Markdown 文件，返回 dict。"""
        with open(path, "r", encoding="utf-8") as f:
            content = f.read()
        meta, body = self._split_frontmatter(content)
        if not meta:
            # 无 frontmatter 的文件不作为 skill
            return None
        return {
            "name": meta.get("name", os.path.splitext(os.path.basename(path))[0]),
            "description": meta.get("description", ""),
            "trigger_keywords": meta.get("trigger_keywords", []) or [],
            "body": body.strip(),
            "path": path,
        }

    def _split_frontmatter(self, content):
        """拆分 frontmatter 与正文，返回 (meta_dict, body_str)。"""
        content = content.lstrip("\ufeff")
        if not content.startswith("---"):
            return {}, content
        rest = content[3:]
        end_idx = rest.find("\n---")
        if end_idx == -1:
            return {}, content
        front_str = rest[:end_idx]
        body_str = rest[end_idx + 4:].lstrip("\n")
        try:
            meta = yaml.safe_load(front_str) or {}
        except yaml.YAMLError:
            meta = {}
        return meta, body_str

    def match_skill(self, task):
        """根据任务文本匹配 skill。

        匹配规则：task 包含任一 trigger_keywords 即命中。
        返回第一个匹配的 skill dict，无匹配返回 None。
        """
        if not task:
            return None
        for skill in self.skills:
            for kw in skill.get("trigger_keywords", []):
                if kw and kw in task:
                    return skill
        return None

    def get_skill_prompt(self, task):
        """返回匹配 skill 的正文，用于拼到 workflow agent 的 prompt 里。

        无匹配返回空字符串。
        """
        skill = self.match_skill(task)
        if not skill:
            return ""
        header = "## Skill 指导：{}\n{}".format(
            skill.get("name", ""), skill.get("description", ""))
        return "{}\n\n{}".format(header, skill.get("body", ""))
