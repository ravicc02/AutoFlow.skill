"""保留内置 Linux 底图的完整画布，只采纳改图结果中的终端正文。"""

from io import BytesIO
from pathlib import Path


LINUX_TERMINAL_BASE = Path(__file__).resolve().parents[1] / "assets" / "terminal" / "linux-terminal-base.png"
LINUX_FRAME_PROMPT = (
    "输出与参考图同一构图的完整画布，保留 VMware Workstation 标题栏、菜单栏、工具栏、"
    "Ubuntu 顶栏、Dock 和四周壁纸。不要裁剪底图、放大局部或移动窗口。只编辑终端正文。"
)
# 坐标仅适用于仓库内置底图，不用于判断用户另外提供的桌面样式。
_BASE_SIZE = (1672, 941)
_TERMINAL_BODY = (120, 190, 1555, 823)
_LAYOUT_ANCHORS = ((31, 324, 60, 346), (1585, 385, 1640, 450), (235, 848, 480, 872))
_MAX_ANCHOR_MEAN_DELTA = 60


def is_linux_terminal_base(path: str | Path | None) -> bool:
    return bool(path) and Path(path).expanduser().resolve() == LINUX_TERMINAL_BASE


def is_linux_canvas_size(size: tuple[int, int]) -> bool:
    width, height = size
    return width >= 320 and abs(16 * height - 9 * width) <= 8


def _scale_box(box, size):
    return tuple(round(coordinate * size[i % 2] / _BASE_SIZE[i % 2]) for i, coordinate in enumerate(box))


def _full_canvas(size):
    from PIL import Image

    if not is_linux_canvas_size(size):
        raise ValueError(f"未返回可对齐的 16:9 完整画布：{size[0]} × {size[1]}。")
    with Image.open(LINUX_TERMINAL_BASE) as image:
        if image.size != _BASE_SIZE:
            raise ValueError("内置 Linux 底图的尺寸已变化，需重新标定终端正文区域。")
        canvas = image.convert("RGB")
    return canvas if canvas.size == size else canvas.resize(size, Image.LANCZOS)


def composite_linux_terminal_edit(raw: bytes):
    from PIL import Image, ImageChops, ImageStat

    with Image.open(BytesIO(raw)) as image:
        edited = image.convert("RGB")
    canvas = _full_canvas(edited.size)
    # 同尺寸并不代表没有裁剪：先检查 Dock 与右、下方壁纸的位置。
    for anchor in _LAYOUT_ANCHORS:
        box = _scale_box(anchor, edited.size)
        difference = ImageChops.difference(canvas.crop(box), edited.crop(box))
        if max(ImageStat.Stat(difference).mean) > _MAX_ANCHOR_MEAN_DELTA:
            raise ValueError("改图未保留可对齐的完整画布，不能把来宾桌面或终端特写当作成图。")
    body = _scale_box(_TERMINAL_BODY, edited.size)
    pixels = edited.crop(body)
    if ImageChops.difference(canvas.crop(body), pixels).getbbox() is None:
        raise ValueError("终端正文没有改动。")
    canvas.paste(pixels, body)
    return canvas


def cached_linux_terminal_has_full_frame(path: Path) -> bool:
    from PIL import Image, ImageChops

    try:
        with Image.open(path) as image:
            canvas = _full_canvas(image.size)
            changed = ImageChops.difference(canvas, image.convert("RGB")).getbbox()
            left, top, right, bottom = _scale_box(_TERMINAL_BODY, image.size)
        return changed is not None and (
            left <= changed[0] < changed[2] <= right and top <= changed[1] < changed[3] <= bottom
        )
    except (OSError, ValueError):
        return False
