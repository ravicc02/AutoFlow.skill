"""解析生图跟随参数以及终端参考底图，不读取宿主账户。"""

from datetime import datetime
from pathlib import Path


TERMINAL_BASES = {
    platform: Path(__file__).resolve().parents[1] / "assets" / "terminal" / f"{platform}-terminal-base.png"
    for platform in ("linux", "windows")
}


def terminal_reference(image: dict, config_dir: Path) -> tuple[str | None, Path | None]:
    platform = image.get("terminal_os")
    if platform is not None and platform not in ("linux", "windows"):
        raise ValueError("terminal_os 只接受 linux 或 windows。")
    raw = image.get("reference_image")
    if raw is not None and not isinstance(raw, str):
        raise ValueError("reference_image 必须是图片路径。")
    reference = (config_dir / Path(raw).expanduser()).resolve() if raw else TERMINAL_BASES.get(platform)
    if reference is not None and not reference.is_file():
        raise ValueError(f"reference_image 不存在：{reference}；不能改用文生图。")
    for name, base in TERMINAL_BASES.items():
        if reference == base:
            if platform and name != platform:
                raise ValueError("reference_image 与 terminal_os 不匹配。")
            platform = name
            break
    return platform, reference


def request_username(username: str | None = None, *, terminal: bool = False) -> str:
    if username is not None and (not isinstance(username, str) or not username.strip() or not username.isprintable()):
        raise ValueError("username 必须是非空的单行用户名。")
    if username is None:
        if terminal:
            raise ValueError("终端生图缺少 username；请提供实操会话中可使用的用户名，或静态示例明确指定的用户名。")
        return "anonymous"
    if terminal and username.strip().casefold() == "anonymous":
        raise ValueError("终端生图的 username 不能使用通用的 anonymous。")
    return username.strip()


def request_time(value: str | None = None, *, field: str = "current_time") -> str:
    if value is None:
        return datetime.now().astimezone().isoformat(timespec="seconds")
    try:
        stamp = datetime.fromisoformat(value)
        if stamp.utcoffset() is None:
            raise ValueError
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field} 必须为带时区的 ISO 8601 日期时间。") from exc
    return stamp.isoformat(timespec="seconds")


def resolve_request_context(config: dict, image: dict, *, terminal: bool) -> dict:
    anchor = config.get("scene_anchor") or {}
    if not isinstance(anchor, dict):
        raise ValueError("scene_anchor 必须为对象。")
    username = image.get("username")
    clock_time = image.get("clock_time")
    return {
        "username": request_username(anchor.get("username") if username is None else username, terminal=terminal),
        "current_time": request_time(config.get("current_time")),
        "clock_time": request_time(clock_time, field="clock_time") if clock_time is not None else None,
    }


def context_prompt(prompt: str, username: str, current_time: str, *, linux: bool = False, windows: bool = False,
                   clock_time: str | None = None) -> str:
    parts = [prompt, f"生图上下文（不是终端输出，不改写原始记录）：\nusername: {username}\ncurrent_time: {current_time}",
             "仅在本图允许修改身份或时钟区域时使用这些值。不要因此更改参考图其他内容、改写日志时间或添加说明标签。"]
    if linux:
        parts.append(
            "输出与参考图同一构图的完整画布。只编辑终端正文，保留原有桌面、窗口和四周留白；"
            "如有 VMware Workstation 外框、Ubuntu 顶栏或 Dock，也全部保留。不要裁剪、放大局部或移动窗口。"
        )
    if windows:
        clock = datetime.fromisoformat(clock_time or current_time)
        parts.append(
            f"保留完整 Windows 桌面、终端和任务栏。右下角的时钟区只改文字，两行右对齐："
            f"上行 {clock:%H:%M}，下行 {clock.year}/{clock.month}/{clock.day}。不要省略日期或时间。"
        )
    return "\n\n".join(parts)
