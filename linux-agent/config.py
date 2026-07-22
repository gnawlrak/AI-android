# config.py - DroidClaw Linux 端配置模块
# 集中管理设备连接、LLM、目录等配置项，支持环境变量覆盖
import os

# ===== 设备端（Android HTTP API）配置 =====
# Android 端暴露 HTTP API 的主机地址，可用环境变量 DEVICE_HOST 覆盖
DEVICE_HOST = os.environ.get("DEVICE_HOST", "127.0.0.1")
# Android 端 HTTP API 端口，默认 8765
DEVICE_PORT = int(os.environ.get("DEVICE_PORT", "8765"))

# ===== LLM 配置（OpenAI 兼容 API，可对接 Claude/Gemini 等）=====
LLM_API_KEY = os.environ.get("LLM_API_KEY", "")
LLM_BASE_URL = os.environ.get("LLM_BASE_URL", "https://api.openai.com/v1")
LLM_MODEL = os.environ.get("LLM_MODEL", "gpt-4o-mini")

# ===== 目录配置 =====
# 项目根目录（本文件所在目录）
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
# flow 宏文件目录（确定性 YAML 任务）
FLOWS_DIR = os.environ.get("FLOWS_DIR", os.path.join(BASE_DIR, "flows"))
# skill 提示词文件目录（Markdown，给 LLM 的额外指导）
SKILLS_DIR = os.environ.get("SKILLS_DIR", os.path.join(BASE_DIR, "skills"))

# ===== Agent 行为参数 =====
# workflow 模式最大执行步数，防止无限循环
MAX_STEPS = int(os.environ.get("MAX_STEPS", "20"))
# 单步动作失败最大重试次数
MAX_RETRY = int(os.environ.get("MAX_RETRY", "3"))

# ===== HTTP 调用超时（秒）=====
HTTP_TIMEOUT = 10
