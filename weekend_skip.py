# -*- coding: utf-8 -*-
"""
IsekaiNTRInn 存档修改脚本：把「正常状态」存档调整到「下一个周末的前一晚」。

背景规律（由 save25 / save31 / save34 三个存档对比得出）：
    游戏用绝对天数 day % 7 判断周末，与 days_in_current_state 计数器无关。
        day % 7 == 6  -> 周六（周末第 1 天）
        day % 7 == 0  -> 周日（周末第 2 天）
        day % 7 == 5  -> 周五（本脚本要停留的“周末前一晚”）
    因此只要把天数调到最近的一个周五、时间设为 22:00、并把玩家放到 2 楼卧室门口，
    进游戏读档后走到床边睡觉，天数 +1 变周六，world_state 会自动切换为 weekend。

本脚本只改动“时间 + 玩家位置 + 时间相关的待处理项”，不触碰任何剧情/角色养成数据，
以保证可反复用于任意正常状态存档。

存档目录默认按环境变量识别，不再手写用户名：
    %APPDATA%\\IsekaiNTRInn\\save
    即 C:\\Users\\<当前用户>\\AppData\\Roaming\\IsekaiNTRInn\\save
APPDATA 不存在时，改用 %USERPROFILE%\\AppData\\Roaming\\IsekaiNTRInn\\save。

对照新版本存档（save0 至 save98）后：day % 7 与 world_state 的对应关系仍然成立，
脚本要写的时间、位置、scheduled_events、reply_info 都还在。
phase2_random_slot_key 已从新存档消失，因此只在旧档残留该字段时才更新。

--latest 只处理目录里编号最大的 saveN.json。配套的「最新存档跳转.bat」会留住窗口，
每次回车都重新识别一次再转换。
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import traceback
from pathlib import Path
from typing import Any

# ---- 周期常量 ---------------------------------------------------------------
FRIDAY_MOD = 5          # day % 7 == 5 即周五
DAYS_PER_WEEK = 7
NIGHT_HOUR = 22         # 周五晚上 22 点，睡觉即跨天到周末

# ---- 卧室门口位置（取自旧存档 save34：2 楼卧室门口）--------------------------
# 新存档 save0 站在 2 楼时 y 仍是 2130，与这里的 2130.5 同层。
# x=2620.2 没有新的“站在门口”样本，所以坐标保持不动。
BEDROOM_DOOR = {
    "x": 2620.2,
    "y": 2130.5,
    "level_id": 0,       # 旅馆地图
    "direction": -1,
    "action": "wait",
    "flip": True,
}
INN_FLOOR = 2            # 卧室所在楼层
INN_LEVEL_ID = 0        # 旅馆地图 id

# ---- 显示用：星期名 ---------------------------------------------------------
_WEEKDAY_NAMES = {6: "周六", 0: "周日", 1: "周一", 2: "周二", 3: "周三", 4: "周四", 5: "周五"}


def weekday_name(day: int) -> str:
    """把天数换算成中文星期名，仅用于打印摘要。"""
    return _WEEKDAY_NAMES.get(day % DAYS_PER_WEEK, "未知")


def compute_target_friday(current_day: int) -> int:
    """
    根据当前天数，算出“最近一个可用于跳周末的周五”的天数。

    - 周一~周四：返回本周的周五。
    - 周五当天：返回当天（只需把时间挪到晚上）。
    - 周末（周六/周日）：跳过当前周末，返回下一周的周五。
    输入输出均为纯数字，便于单元测试。
    """
    offset = (FRIDAY_MOD - (current_day % DAYS_PER_WEEK) + DAYS_PER_WEEK) % DAYS_PER_WEEK
    return current_day + offset


# ---- 单项修改：各自单一职责，接收整个存档 dict 并原地修改 --------------------
def apply_time_shift(save: dict[str, Any], target_day: int) -> None:
    """把存档内所有“当前时间”相关字段统一设为：目标周五 22:00。"""
    time_state = save.setdefault("time_controller_state", {})
    time_state["day"] = target_day
    time_state["hour"] = NIGHT_HOUR
    time_state["minute"] = 0

    save["day_count"] = target_day
    save["game_time"] = NIGHT_HOUR
    save["hour_check"] = 0
    save["min_check"] = 0

    # 旧档才有这个每日随机种子。新版本存档已去掉该字段，不要再写回去。
    if "phase2_random_slot_key" in save:
        save["phase2_random_slot_key"] = [target_day, NIGHT_HOUR]


def apply_player_position(save: dict[str, Any]) -> None:
    """把玩家强制放到 2 楼卧室门口，读档后走两步即可睡觉。"""
    snapshots = save.setdefault("character_snapshots", {})
    player = snapshots.setdefault("player", {})
    player.update(BEDROOM_DOOR)

    save["player_original_x"] = BEDROOM_DOOR["x"]
    save["player_original_y"] = BEDROOM_DOOR["y"]
    save["current_floor"] = INN_FLOOR
    save["current_level_id"] = INN_LEVEL_ID

    locations = save.setdefault("character_locations", {})
    locations["player"] = "inn"


def clear_stale_pending(save: dict[str, Any]) -> None:
    """
    清理与“具体日期”绑定的待处理项，防止跳天后触发过期事件。
    置为与「周末早晨存档 save25」相同的空状态即可，属于合法值。
    """
    save["scheduled_events"] = []
    save["reply_info"] = None


def convert_to_pre_weekend(save: dict[str, Any]) -> tuple[int, int]:
    """
    执行完整转换，返回 (原天数, 目标天数)，供调用方打印摘要。
    通过组合上面三个单一职责函数完成，便于分别测试与扩展。
    """
    current_day = int(save.get("time_controller_state", {}).get("day", save.get("day_count", 0)))
    target_day = compute_target_friday(current_day)

    apply_time_shift(save, target_day)
    apply_player_position(save)
    clear_stale_pending(save)
    return current_day, target_day


# ---- 文件读写 ---------------------------------------------------------------
def load_save(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as fp:
        return json.load(fp)


def write_save(save: dict[str, Any], path: Path) -> None:
    with path.open("w", encoding="utf-8") as fp:
        json.dump(save, fp, ensure_ascii=False, indent=4)


def increment_save_path(input_path: Path) -> Path:
    """
    生成“文件名数字 +1”的新路径，例如 save31.json -> save32.json。
    若目标已存在则继续 +1 直到找到空槽，避免覆盖已有存档。
    文件名末尾没有数字时退化为追加 _1 / _2 ...。
    """
    stem, suffix = input_path.stem, input_path.suffix
    match = re.match(r"^(.*?)(\d+)$", stem)
    if match:
        base, start = match.group(1), int(match.group(2)) + 1
        make = lambda n: input_path.with_name(f"{base}{n}{suffix}")
    else:
        base, start = stem, 1
        make = lambda n: input_path.with_name(f"{base}_{n}{suffix}")

    n = start
    candidate = make(n)
    while candidate.exists():
        n += 1
        candidate = make(n)
    return candidate


def resolve_output_path(input_path: Path, output: str | None, in_place: bool) -> Path:
    """确定输出路径：--in-place 覆盖原文件；-o 指定路径；否则文件名数字 +1。"""
    if in_place:
        return input_path
    if output:
        return Path(output)
    return increment_save_path(input_path)


# 只把 save0.json 这种槽位档当作可选存档，避开 ng_plus.json、seen_events.json。
_SLOT_FILE_NAME = re.compile(r"^save(\d+)\.json$", re.IGNORECASE)
_SLOT_TOKEN = re.compile(r"^(?:save)?(\d+)(?:\.json)?$", re.IGNORECASE)

_REQUIRED_TOP_LEVEL = (
    "day_count",
    "game_time",
    "hour_check",
    "min_check",
    "player_original_x",
    "player_original_y",
    "current_floor",
    "current_level_id",
    "scheduled_events",
    "reply_info",
)
_REQUIRED_PLAYER_KEYS = ("x", "y", "level_id", "direction", "action", "flip")


def resolve_save_directory(override: str | None = None) -> tuple[Path, str]:
    """
    确定存档目录，并返回（目录, 识别依据）。

    优先使用 --save-dir。否则读环境变量 APPDATA，拼出
    %APPDATA%\\IsekaiNTRInn\\save。APPDATA 不存在时，用 USERPROFILE 下的
    AppData\\Roaming\\IsekaiNTRInn\\save。
    """
    if override:
        return Path(override), "参数 --save-dir"

    appdata = os.environ.get("APPDATA")
    if appdata:
        return Path(appdata) / "IsekaiNTRInn" / "save", "环境变量 APPDATA"

    profile = os.environ.get("USERPROFILE")
    if profile:
        roaming = Path(profile) / "AppData" / "Roaming" / "IsekaiNTRInn" / "save"
        return roaming, "环境变量 USERPROFILE"

    fallback = Path.home() / "AppData" / "Roaming" / "IsekaiNTRInn" / "save"
    return fallback, "用户主目录"


def list_slot_saves(save_dir: Path) -> list[tuple[int, Path]]:
    """列出目录中的 save<数字>.json，按槽位编号升序。"""
    found: list[tuple[int, Path]] = []
    for path in save_dir.iterdir():
        match = _SLOT_FILE_NAME.match(path.name)
        if path.is_file() and match:
            found.append((int(match.group(1)), path))
    found.sort(key=lambda item: item[0])
    return found


def latest_slot_save(save_dir: Path) -> tuple[int, Path]:
    """返回编号最大的槽位存档。目录里没有 save数字.json 时抛出 FileNotFoundError。"""
    slots = list_slot_saves(save_dir)
    if not slots:
        raise FileNotFoundError("这个目录里没有 save数字.json 槽位存档")
    return slots[-1]


def collect_latest_input(save_dir: Path, source: str) -> list[Path]:
    """定位编号最大的存档。调用时重新扫描目录，不沿用上一次的结果。"""
    if not save_dir.is_dir():
        raise FileNotFoundError(f"找不到存档目录：{save_dir}（识别依据：{source}）")

    number, path = latest_slot_save(save_dir)
    print(f"[目录] {save_dir}")
    print(f"    识别依据：{source}")
    print(f"[最新] 数字最大的存档是 {path.name}（编号 {number}）")
    return [path]


def inspect_save_layout(save: dict[str, Any]) -> tuple[list[str], list[str]]:
    """
    检查存档是否仍包含脚本要改的字段。

    返回 (错误, 注意)。有错误时不能写盘；注意只提示，不阻止转换。
    world_state 不在脚本改写范围内，所以周末档只给注意，不当成结构损坏。
    """
    errors: list[str] = []
    warnings: list[str] = []

    time_state = save.get("time_controller_state")
    if not isinstance(time_state, dict):
        errors.append("缺少 time_controller_state")
    else:
        for key in ("day", "hour", "minute"):
            if key not in time_state:
                errors.append(f"time_controller_state 缺少 {key}")

    for key in _REQUIRED_TOP_LEVEL:
        if key not in save:
            errors.append(f"缺少 {key}")

    snapshots = save.get("character_snapshots")
    player = snapshots.get("player") if isinstance(snapshots, dict) else None
    if not isinstance(player, dict):
        errors.append("缺少 character_snapshots.player")
    else:
        for key in _REQUIRED_PLAYER_KEYS:
            if key not in player:
                errors.append(f"玩家位置缺少 {key}")

    if not isinstance(save.get("character_locations"), dict):
        errors.append("缺少 character_locations")

    if "world_state" not in save:
        warnings.append("没有 world_state。脚本不写这个字段，睡觉后能否进入周末取决于游戏自己的跨天逻辑。")
    elif save.get("world_state") != "normal":
        world = save.get("world_state")
        warnings.append(
            f"world_state 是 {world}，脚本不会改它。"
            "本工具按正常状态存档设计；从周末档跳到周五后，读档时游戏仍可能把它当成周末。"
        )
    return errors, warnings


def describe_slot(save: dict[str, Any]) -> str:
    """给槽位菜单用的一行摘要：天数、星期、时刻、world_state。"""
    time_state = save.get("time_controller_state")
    time_state = time_state if isinstance(time_state, dict) else {}
    day = int(time_state.get("day", save.get("day_count", 0)))
    hour = int(time_state.get("hour", save.get("game_time", 0)))
    minute = int(time_state.get("minute", 0))
    world = save.get("world_state", "未知")
    return f"第 {day} 天（{weekday_name(day)}）{hour:02d}:{minute:02d}  {world}"


def format_slot_menu(slots: list[tuple[int, Path]]) -> list[str]:
    """把槽位读出来排成菜单。单个文件读失败时仍保留该行，避免整份列表中断。"""
    lines: list[str] = []
    for number, path in slots:
        try:
            summary = describe_slot(load_save(path))
        except Exception as exc:
            summary = f"无法读取：{exc}"
        lines.append(f"  {number:>3}  {path.name:<14} {summary}")
    return lines


def parse_slot_choice(text: str, available: dict[int, Path]) -> list[Path]:
    """
    解析用户输入的槽位编号。空输入表示取消。
    接受空格、英文逗号和中文逗号。重复编号只保留第一次。
    """
    raw = text.strip()
    if not raw:
        return []

    chosen: list[Path] = []
    seen: set[int] = set()
    for part in re.split(r"[\s,，]+", raw):
        if not part:
            continue
        if not re.fullmatch(r"\d+", part):
            raise ValueError(f"无法识别的编号：{part}")
        number = int(part)
        if number not in available:
            raise ValueError(f"没有编号 {number} 的存档")
        if number in seen:
            continue
        seen.add(number)
        chosen.append(available[number])
    return chosen


def prompt_for_slots(save_dir: Path, source: str) -> list[Path]:
    """打印自动识别到的存档目录，并让用户选择槽位。"""
    slots = list_slot_saves(save_dir)
    print(f"[目录] {save_dir}")
    print(f"    识别依据：{source}")
    if not slots:
        raise FileNotFoundError("这个目录里没有 save数字.json 槽位存档")

    print("[槽位] 输入编号即可转换，多个用空格或逗号分隔；直接回车取消")
    for line in format_slot_menu(slots):
        print(line)
    try:
        text = input("\n要转换的编号：")
    except (EOFError, KeyboardInterrupt):
        print()
        return []
    return parse_slot_choice(text, {number: path for number, path in slots})


def resolve_input_token(token: str, save_dir: Path) -> Path:
    """
    把用户给的一个参数解析成存档文件。

    已经存在的路径直接使用（拖拽文件）。纯编号、saveN、saveN.json
    则到自动识别的存档目录里找。
    """
    direct = Path(token)
    if direct.is_file():
        return direct

    match = _SLOT_TOKEN.fullmatch(token)
    if match:
        candidate = save_dir / f"save{int(match.group(1))}.json"
        if candidate.is_file():
            return candidate
        raise FileNotFoundError(f"存档目录里没有 {candidate.name}：{save_dir}")

    raise FileNotFoundError(f"找不到输入存档：{token}")


def collect_inputs(tokens: list[str], save_dir: Path, source: str) -> list[Path]:
    """
    汇总本次要处理的存档。

    全部参数都是已存在的文件时，不再要求存档目录存在，拖拽用法保持原样。
    没有参数，或参数是槽位编号时，才使用自动识别的目录。
    """
    if tokens and all(Path(token).is_file() for token in tokens):
        return [Path(token) for token in tokens]

    if not save_dir.is_dir():
        raise FileNotFoundError(f"找不到存档目录：{save_dir}（识别依据：{source}）")

    if not tokens:
        return prompt_for_slots(save_dir, source)

    print(f"[目录] {save_dir}")
    print(f"    识别依据：{source}")
    return [resolve_input_token(token, save_dir) for token in tokens]


def _enable_utf8_console() -> None:
    """在 Windows 控制台切换到 UTF-8，避免中文打印乱码；非 Windows 或失败时静默跳过。"""
    if sys.platform != "win32":
        return
    try:
        import ctypes

        ctypes.windll.kernel32.SetConsoleOutputCP(65001)
        ctypes.windll.kernel32.SetConsoleCP(65001)
    except Exception:
        pass
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(encoding="utf-8")


def _pause_if_needed(should_pause: bool) -> None:
    """双击运行时停住窗口，避免处理结果一闪而过。"""
    if not should_pause:
        return
    try:
        input("\n按回车键关闭窗口……")
    except (EOFError, KeyboardInterrupt):
        pass


def process_one(input_path: Path, output: str | None, in_place: bool) -> None:
    """处理单个存档文件；异常向上抛出由调用方统一收集。"""
    if not input_path.is_file():
        raise FileNotFoundError(f"找不到输入存档：{input_path}")

    save = load_save(input_path)
    errors, warnings = inspect_save_layout(save)
    if errors:
        detail = "；".join(errors)
        raise ValueError(f"存档结构和脚本不匹配：{detail}")
    for warning in warnings:
        print(f"[注意] {input_path.name}：{warning}")
    print(f"[检查] {input_path.name} 的时间、位置、待处理事件字段仍与脚本一致")

    output_path = resolve_output_path(input_path, output, in_place)

    if in_place:
        backup_path = input_path.with_suffix(input_path.suffix + ".bak")
        shutil.copy2(input_path, backup_path)
        print(f"[备份] 原存档已备份到：{backup_path}")

    original_day, target_day = convert_to_pre_weekend(save)
    write_save(save, output_path)

    print(f"[完成] {input_path.name} -> {output_path.name}")
    print(f"    原时间：第 {original_day} 天（{weekday_name(original_day)}）")
    print(f"    新时间：第 {target_day} 天（{weekday_name(target_day)}）22:00，玩家已置于 2 楼卧室门口")
    print(f"    睡觉后 -> 第 {target_day + 1} 天（{weekday_name(target_day + 1)}）进入周末")


def main(argv: list[str] | None = None) -> int:
    _enable_utf8_console()
    parser = argparse.ArgumentParser(
        description="把 IsekaiNTRInn 正常状态存档调整到下一个周末前（周五 22:00，卧室门口）。"
    )
    parser.add_argument(
        "input",
        nargs="*",
        help="存档路径、saveN.json 或槽位编号。省略时列出自动识别到的存档目录供选择",
    )
    parser.add_argument("-o", "--output", help="输出路径（仅单文件时有效）；缺省为文件名数字 +1")
    parser.add_argument("--in-place", action="store_true", help="直接覆盖原文件（会先生成 .bak 备份）")
    parser.add_argument(
        "--save-dir",
        help="存档目录。省略时使用环境变量 APPDATA 下的 IsekaiNTRInn\\save",
    )
    parser.add_argument(
        "--latest",
        action="store_true",
        help="只处理存档目录里编号最大的 saveN.json，并另存为下一个编号",
    )
    parser.add_argument("--no-pause", action="store_true", help="结束后不暂停（脚本/批处理调用时使用）")
    args = parser.parse_args(argv)

    if args.latest and args.input:
        print("[错误] --latest 不能再指定存档路径或槽位编号。", file=sys.stderr)
        return 1

    if args.output and len(args.input) > 1:
        print("[错误] -o/--output 只能用于单个输入文件。", file=sys.stderr)
        return 1

    # 判定是否为“拖拽/双击”式运行：未显式关掉暂停，且没走脚本化的 -o/--in-place。
    should_pause = not args.no_pause and not args.output and not args.in_place
    save_dir, source = resolve_save_directory(args.save_dir)

    try:
        if args.latest:
            inputs = collect_latest_input(save_dir, source)
        else:
            inputs = collect_inputs(args.input, save_dir, source)
    except (FileNotFoundError, ValueError) as exc:
        print(f"[错误] {exc}", file=sys.stderr)
        _pause_if_needed(should_pause)
        return 1
    except Exception as exc:
        print(f"[错误] {exc}", file=sys.stderr)
        traceback.print_exc()
        _pause_if_needed(should_pause)
        return 1

    if not inputs:
        print("[取消] 没有选择存档。")
        _pause_if_needed(should_pause)
        return 0

    failures = 0
    for input_path in inputs:
        try:
            process_one(input_path, args.output, args.in_place)
        except Exception as exc:  # 拖拽场景下要保证窗口不闪退、并给出可读错误
            failures += 1
            print(f"[错误] 处理 {input_path} 失败：{exc}", file=sys.stderr)
            traceback.print_exc()

    _pause_if_needed(should_pause)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
