# -*- coding: utf-8 -*-
"""把所选存档另存为新槽位，并可选地调到周五 22:00。

原档只读。不读取、也不写出任何配置文件。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from save_fields import apply_edits, apply_inventory
from weekend_skip import (
    compute_target_friday,
    convert_to_pre_weekend,
    increment_save_path,
    inspect_save_layout,
    load_save,
    write_save,
)


@dataclass(frozen=True)
class WeekendPlan:
    """跳转前就能告诉界面的结果：原天数、目标周五，以及不阻止写入的注意。"""

    original_day: int
    target_day: int
    warnings: list[str]


def plan_pre_weekend(save: dict[str, Any]) -> WeekendPlan:
    """检查存档结构并算出目标周五。不修改传入的字典。"""
    errors, warnings = inspect_save_layout(save)
    if errors:
        raise ValueError("存档结构和跳转不匹配：" + "；".join(errors))
    current_day = int(save.get("time_controller_state", {}).get("day", save.get("day_count", 0)))
    return WeekendPlan(
        original_day=current_day,
        target_day=compute_target_friday(current_day),
        warnings=list(warnings),
    )


def export_pre_weekend_save(
    source: Path,
    edits: dict[str, Any] | None = None,
    inventory: list[dict[str, Any] | None] | None = None,
) -> tuple[Path, WeekendPlan]:
    """
    重新读取 source，按需要套用属性修改和背包，再调到周五 22:00，写入下一个空编号。

    edits 为空时不改属性。inventory 为 None 时不改背包。source 本身不改。
    """
    if not source.is_file():
        raise FileNotFoundError(f"找不到存档：{source}")

    save = load_save(source)
    plan = plan_pre_weekend(save)
    if edits:
        apply_edits(save, edits)
    if inventory is not None:
        apply_inventory(save, inventory)
    convert_to_pre_weekend(save)
    destination = increment_save_path(source)
    write_save(save, destination)
    return destination, plan
