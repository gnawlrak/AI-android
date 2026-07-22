# device/actions.py - 28 个原子动作定义（参考 DroidClaw 设计，分 6 类）
# 每个动作是独立函数，接收 device(DeviceClient) 和参数，返回结果 dict。
# 注释中标注【真实实现】或【占位/模拟】，便于区分能力边界。
# Android 端仅暴露基础 HTTP 端点（tap/swipe/input/press/launch/wait/screenshot），
# 因此部分高级编辑/剪贴板动作为模拟或占位实现，需 Android 端扩展后才能真正生效。

# ===== 动作类计数（共 28 个，分 6 类）=====
# screen(4):  screenshot, get_activity, wait, save_screenshot
# input(13):  tap, double_tap, long_press, swipe, swipe_up, swipe_down,
#             swipe_left, swipe_right, input_text, clear_text, select_all, copy, paste
# app(3):     launch, force_stop, list_recent
# system(3):  press_back, press_home, press_recent
# clipboard(2): get_clipboard, set_clipboard
# device(2):  get_info, list_packages


def _screen_size(device):
    """辅助函数：从 screenshot 的 ui_tree 推断屏幕物理尺寸。

    遍历所有节点的 bounds，取最大 right 和最大 bottom 作为屏幕宽高。
    返回 (width, height)。推断失败时回退到 1080x2400 常见尺寸。
    """
    try:
        ss = device.screenshot()
    except Exception:
        return 1080, 2400
    ui_tree = ss.get("ui_tree", []) or []
    max_right = 0
    max_bottom = 0
    for node in ui_tree:
        bounds = node.get("bounds")
        if not bounds or len(bounds) != 4:
            continue
        l, t, r, b = bounds
        if r > max_right:
            max_right = r
        if b > max_bottom:
            max_bottom = b
    if max_right <= 0 or max_bottom <= 0:
        return 1080, 2400
    return max_right, max_bottom


def _bounds_center(bounds):
    """辅助函数：计算 bounds [l,t,r,b] 的中心点 (cx, cy)。"""
    l, t, r, b = bounds
    return (l + r) // 2, (t + b) // 2


# ==================== screen 类（4 个）====================

def act_screenshot(device, **kwargs):
    """【真实实现】截图，返回 image(base64)/ui_tree/activity。"""
    return device.screenshot()


def act_get_activity(device, **kwargs):
    """【真实实现】获取当前前台 Activity。"""
    return device.get_activity()


def act_wait(device, ms=1000, **kwargs):
    """【真实实现】等待 ms 毫秒。"""
    return device.wait(ms)


def act_save_screenshot(device, path="screenshot.png", **kwargs):
    """【真实实现】截图并保存到本地文件（base64 解码后写入）。

    返回 {"success":bool,"path":str}。
    """
    import base64
    try:
        ss = device.screenshot()
        image_b64 = ss.get("image", "")
        if not image_b64:
            return {"success": False, "path": path, "error": "no image data"}
        with open(path, "wb") as f:
            f.write(base64.b64decode(image_b64))
        return {"success": True, "path": path}
    except Exception as e:
        return {"success": False, "path": path, "error": str(e)}


# ==================== input 类（13 个）====================

def act_tap(device, x, y, **kwargs):
    """【真实实现】点击坐标 (x, y)。"""
    return device.tap(x, y)


def act_double_tap(device, x, y, **kwargs):
    """【真实实现】双击：两次 tap 中间短暂间隔（模拟双击）。"""
    device.tap(x, y)
    device.wait(100)
    return device.tap(x, y)


def act_long_press(device, x, y, duration=1000, **kwargs):
    """【真实实现】长按：用 swipe 同点 + 长 duration 模拟（起点终点相同）。"""
    return device.swipe(x, y, x, y, duration)


def act_swipe(device, x1, y1, x2, y2, duration=300, **kwargs):
    """【真实实现】从 (x1,y1) 滑动到 (x2,y2)。"""
    return device.swipe(x1, y1, x2, y2, duration)


def act_swipe_up(device, **kwargs):
    """【真实实现】向上滑动（屏幕中间，从下到上）。"""
    w, h = _screen_size(device)
    cx = w // 2
    return device.swipe(cx, int(h * 0.75), cx, int(h * 0.25), 300)


def act_swipe_down(device, **kwargs):
    """【真实实现】向下滑动（屏幕中间，从上到下）。"""
    w, h = _screen_size(device)
    cx = w // 2
    return device.swipe(cx, int(h * 0.25), cx, int(h * 0.75), 300)


def act_swipe_left(device, **kwargs):
    """【真实实现】向左滑动（屏幕中间，从右到左）。"""
    w, h = _screen_size(device)
    cy = h // 2
    return device.swipe(int(w * 0.8), cy, int(w * 0.2), cy, 300)


def act_swipe_right(device, **kwargs):
    """【真实实现】向右滑动（屏幕中间，从左到右）。"""
    w, h = _screen_size(device)
    cy = h // 2
    return device.swipe(int(w * 0.2), cy, int(w * 0.8), cy, 300)


def act_input_text(device, text, **kwargs):
    """【真实实现】输入文本（需先聚焦输入框）。"""
    return device.input(text)


def act_clear_text(device, **kwargs):
    """【模拟实现】清空当前输入框文本。

    基础 HTTP API 无删除键，这里用 select_all + input 空串覆盖来变通，
    效果取决于输入法。真正可靠需 Android 端扩展 delete/clear 端点。
    """
    act_select_all(device)
    device.wait(100)
    return device.input("")


def act_select_all(device, **kwargs):
    """【占位实现】全选当前输入框文本。

    Android 端基础 API 无全选端点。此处返回占位结果，
    真正实现需 Android 端扩展（如发送 Ctrl+A 或长按弹出菜单选全选）。
    """
    return {"success": True, "note": "select_all 为占位实现，需 Android 端扩展"}


def act_copy(device, **kwargs):
    """【占位实现】复制选中文本到剪贴板。

    基础 API 无复制端点，返回占位结果。需 Android 端扩展 Ctrl+C。
    """
    return {"success": True, "note": "copy 为占位实现，需 Android 端扩展"}


def act_paste(device, **kwargs):
    """【占位实现】粘贴剪贴板内容到当前输入框。

    基础 API 无粘贴端点，返回占位结果。需 Android 端扩展 Ctrl+V。
    """
    return {"success": True, "note": "paste 为占位实现，需 Android 端扩展"}


# ==================== app 类（3 个）====================

def act_launch(device, package, activity=None, **kwargs):
    """【真实实现】启动应用，activity 可选。"""
    return device.launch(package, activity)


def act_force_stop(device, package=None, **kwargs):
    """【模拟实现】强制停止应用。

    基础 API 无 force-stop 端点，用 press home 模拟回到桌面（让应用退到后台）。
    真正 force-stop 需 Android 端扩展。
    """
    return device.press("home")


def act_list_recent(device, **kwargs):
    """【真实实现】打开最近任务列表（press recent）。"""
    return device.press("recent")


# ==================== system 类（3 个）====================

def act_press_back(device, **kwargs):
    """【真实实现】按返回键。"""
    return device.press("back")


def act_press_home(device, **kwargs):
    """【真实实现】按 Home 键。"""
    return device.press("home")


def act_press_recent(device, **kwargs):
    """【真实实现】按最近任务键。"""
    return device.press("recent")


# ==================== clipboard 类（2 个）====================

def act_get_clipboard(device, **kwargs):
    """【占位实现】获取剪贴板内容。

    Android 端基础 API 无剪贴板读取端点。此处返回占位结果，
    真正实现需 Android 端扩展 ClipboardManager 读取端点。
    """
    return {"success": True, "text": "", "note": "get_clipboard 为占位实现，需 Android 端扩展"}


def act_set_clipboard(device, text="", **kwargs):
    """【模拟实现】设置剪贴板内容。

    基础 API 无剪贴板写入端点，题目要求"通过 input 实现"，
    即用 input 端点变通（如先聚焦输入框再 input），但无法真正写入系统剪贴板。
    真正实现需 Android 端扩展 ClipboardManager 写入端点。
    """
    try:
        device.input(text)
        return {"success": True, "text": text, "note": "set_clipboard 用 input 模拟，非真正系统剪贴板"}
    except Exception as e:
        return {"success": False, "error": str(e)}


# ==================== device 类（2 个）====================

def act_get_info(device, **kwargs):
    """【真实实现】获取设备信息：从 screenshot 提取屏幕物理尺寸 + 当前 Activity。"""
    try:
        ss = device.screenshot()
        w, h = _screen_size(device)
        return {
            "success": True,
            "screen_width": w,
            "screen_height": h,
            "activity": ss.get("activity", ""),
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


def act_list_packages(device, **kwargs):
    """【占位实现】列出已安装应用包名。

    Android 端基础 API 无包列表端点，返回空列表占位。
    真正实现需 Android 端扩展 PackageManager 查询端点。
    """
    return {"success": True, "packages": [], "note": "list_packages 为占位实现，需 Android 端扩展"}


# ==================== 动作注册表 ====================
# 把所有动作函数注册到一个 dict，便于按名字分发调用。
# 键名与 YAML flow 里的 action 名、workflow 里的 action 名对齐。
ACTIONS = {
    # screen 类
    "screenshot": act_screenshot,
    "get_activity": act_get_activity,
    "wait": act_wait,
    "save_screenshot": act_save_screenshot,
    # input 类
    "tap": act_tap,
    "double_tap": act_double_tap,
    "long_press": act_long_press,
    "swipe": act_swipe,
    "swipe_up": act_swipe_up,
    "swipe_down": act_swipe_down,
    "swipe_left": act_swipe_left,
    "swipe_right": act_swipe_right,
    "input_text": act_input_text,
    "clear_text": act_clear_text,
    "select_all": act_select_all,
    "copy": act_copy,
    "paste": act_paste,
    # app 类
    "launch": act_launch,
    "force_stop": act_force_stop,
    "list_recent": act_list_recent,
    # system 类
    "press_back": act_press_back,
    "press_home": act_press_home,
    "press_recent": act_press_recent,
    # clipboard 类
    "get_clipboard": act_get_clipboard,
    "set_clipboard": act_set_clipboard,
    # device 类
    "get_info": act_get_info,
    "list_packages": act_list_packages,
}


def dispatch(device, action_name, **kwargs):
    """按名字分发执行原子动作。

    Args:
        device: DeviceClient 实例
        action_name: ACTIONS 注册表里的动作名
        **kwargs: 传给动作函数的参数
    Returns:
        动作函数返回的结果 dict
    Raises:
        ValueError: 未知动作名
    """
    fn = ACTIONS.get(action_name)
    if fn is None:
        raise ValueError("未知动作: {}".format(action_name))
    return fn(device, **kwargs)
