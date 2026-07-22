# device/client.py - Android 设备 HTTP API 客户端封装
# 封装 Android 端暴露的所有 HTTP 端点，供 Agent 和动作模块调用
import base64

import requests

from config import DEVICE_HOST, DEVICE_PORT, HTTP_TIMEOUT


class DeviceClient:
    """封装 Android 端 HTTP API 的客户端。

    所有方法直接对应 Android 端暴露的 HTTP 端点，
    使用 requests 库发起请求，统一超时 HTTP_TIMEOUT 秒。
    """

    def __init__(self, host=None, port=None, timeout=None):
        # 允许外部覆盖配置，默认取 config.py
        self.host = host or DEVICE_HOST
        self.port = port or DEVICE_PORT
        self.timeout = timeout or HTTP_TIMEOUT
        # 基础 URL，如 http://127.0.0.1:8765
        self.base_url = "http://{}:{}".format(self.host, self.port)

    def _get(self, path):
        """发起 GET 请求，返回解析后的 JSON dict。"""
        url = self.base_url + path
        resp = requests.get(url, timeout=self.timeout)
        resp.raise_for_status()
        return resp.json()

    def _post(self, path, body=None):
        """发起 POST 请求，返回解析后的 JSON dict。"""
        url = self.base_url + path
        resp = requests.post(url, json=body or {}, timeout=self.timeout)
        resp.raise_for_status()
        return resp.json()

    def health(self):
        """健康检查：GET /health，返回 {"status":"ok"} 表示设备端在线。"""
        return self._get("/health")

    def screenshot(self):
        """截图：POST /screenshot。

        返回 dict，包含：
        - image: base64 编码的 PNG 截图字符串
        - ui_tree: UI 节点数组，每个节点含 id/text/desc/class/bounds/clickable
        - activity: 当前前台 Activity，如 "com.xx/.MainActivity"
        """
        return self._post("/screenshot")

    def tap(self, x, y):
        """点击：POST /tap，请求体 {"x":int,"y":int}。"""
        return self._post("/tap", {"x": int(x), "y": int(y)})

    def swipe(self, x1, y1, x2, y2, duration=300):
        """滑动：POST /swipe，duration 单位毫秒。"""
        return self._post("/swipe", {
            "x1": int(x1), "y1": int(y1),
            "x2": int(x2), "y2": int(y2),
            "duration": int(duration),
        })

    def input(self, text):
        """输入文本：POST /input，请求体 {"text":string}。"""
        return self._post("/input", {"text": text})

    def press(self, key):
        """按键：POST /press，key 取值 back|home|recent。"""
        return self._post("/press", {"key": key})

    def launch(self, package, activity=None):
        """启动应用：POST /launch，activity 可选。"""
        body = {"package": package}
        if activity is not None:
            body["activity"] = activity
        return self._post("/launch", body)

    def get_activity(self):
        """获取当前前台 Activity：GET /activity。"""
        return self._get("/activity")

    def wait(self, ms):
        """等待：POST /wait，ms 毫秒。"""
        return self._post("/wait", {"ms": int(ms)})

    def decode_screenshot_image(self, ss_result=None):
        """辅助方法：把 screenshot() 返回的 image(base64) 解码为 bytes。

        可传入已有的 screenshot 结果，否则重新截图。
        主要给需要本地处理图片的场景（如 PIL 打开）使用。
        """
        if ss_result is None:
            ss_result = self.screenshot()
        image_b64 = ss_result.get("image", "")
        if not image_b64:
            return b""
        return base64.b64decode(image_b64)
