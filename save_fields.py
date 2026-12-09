# -*- coding: utf-8 -*-
"""存档属性的读取、校验和另存。

只描述「改哪些字段、写成什么类型」。不弹出界面，也不覆盖传入的原档。
人物名来自存档里的文本键：heroine 对应美雪，heroine2 对应灯里。
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from weekend_skip import increment_save_path, load_save, write_save


@dataclass(frozen=True)
class FieldSpec:
    """一个可编辑字段。path 是从存档根走到该值的键序列。"""

    field_id: str
    label: str
    kind: str
    path: tuple[str, ...]
    off_text: str = "无"
    on_text: str = "有"


def _field(
    field_id: str,
    label: str,
    kind: str,
    path: tuple[str, ...],
    off_text: str = "无",
    on_text: str = "有",
) -> FieldSpec:
    return FieldSpec(field_id, label, kind, path, off_text, on_text)


PLAYER_FIELDS: tuple[FieldSpec, ...] = (
    _field("player_health", "当前体力", "int", ("player_health",)),
    _field("base_player_max_health", "体力上限", "int", ("base_player_max_health",)),
    _field("power", "力量", "int", ("power",)),
    _field("base_power", "基础力量", "int", ("base_power",)),
    _field("base_player_damage", "攻击", "int", ("base_player_damage",)),
    _field("base_player_speed", "移速", "int", ("base_player_speed",)),
    _field("base_regen", "生命恢复", "int", ("base_regen",)),
    _field("food", "饱食", "int", ("food",)),
    _field("water", "水分", "int", ("water",)),
    _field("gold", "金钱", "int", ("gold",)),
    _field("play_point", "玩乐点", "int", ("play_point",)),
    _field("base_maxplay_point", "玩乐点上限", "int", ("base_maxplay_point",)),
    _field("versatile", "多才多艺", "int", ("versatile",)),
    _field("training_count", "训练次数", "int", ("training_count",)),
    _field("inn_work_count", "旅馆打工次数", "int", ("inn_work_count",)),
    _field("bandit_defeat_count", "山贼击败", "int", ("bandit_defeat_count",)),
    _field("status_app_level", "状态等级", "int", ("status_app_level",)),
    _field("dialogue_interval_time", "对话间隔", "int", ("dialogue_interval_time",)),
    _field("slot_memo", "存档备注", "str", ("slot_memo",)),
)

RELATION_FIELDS: tuple[FieldSpec, ...] = (
    _field("npc1_weight_to_miyuki", "NPC1→美雪权重", "int", ("npc1_weight_to_miyuki",)),
    _field("npc2_weight_to_miyuki", "NPC2→美雪权重", "int", ("npc2_weight_to_miyuki",)),
    _field("npc3_weight_to_miyuki", "NPC3→美雪权重", "int", ("npc3_weight_to_miyuki",)),
    _field("npc4_weight_to_miyuki", "NPC4→美雪权重", "int", ("npc4_weight_to_miyuki",)),
    _field("npc1_weight_to_akari", "NPC1→灯里权重", "int", ("npc1_weight_to_akari",)),
    _field("npc2_weight_to_akari", "NPC2→灯里权重", "int", ("npc2_weight_to_akari",)),
    _field("npc3_weight_to_akari", "NPC3→灯里权重", "int", ("npc3_weight_to_akari",)),
    _field("npc4_weight_to_akari", "NPC4→灯里权重", "int", ("npc4_weight_to_akari",)),
    _field("loc_player", "主角所在地", "str", ("character_locations", "player")),
    _field("loc_heroine", "美雪所在地", "str", ("character_locations", "heroine")),
    _field("loc_heroine2", "灯里所在地", "str", ("character_locations", "heroine2")),
    _field("loc_npc1", "NPC1所在地", "str", ("character_locations", "npc1")),
    _field("loc_npc2", "NPC2所在地", "str", ("character_locations", "npc2")),
    _field("loc_npc3", "NPC3所在地", "str", ("character_locations", "npc3")),
    _field("loc_npc4", "NPC4所在地", "str", ("character_locations", "npc4")),
)

CHARM_FIELDS: tuple[FieldSpec, ...] = (
    _field("charm_bonus_power", "额外力量", "int", ("active_minigame_charms", "bonus_power")),
    _field("charm_bonus_hp", "额外生命", "int", ("active_minigame_charms", "bonus_hp")),
    _field("charm_atk_spd", "攻击速度", "float", ("active_minigame_charms", "minigame_atk_spd")),
    _field("charm_pickup", "拾取范围", "float", ("active_minigame_charms", "pickup_radius_bonus")),
    _field("charm_gem", "宝石概率", "float", ("active_minigame_charms", "extra_gem_chance")),
    _field("charm_slow", "敌人减速", "float", ("active_minigame_charms", "global_enemy_slow")),
    _field("charm_miyuki_cdr", "美雪技能冷却", "float", ("active_minigame_charms", "miyuki_skill_cdr")),
    _field("charm_akari_cdr", "灯里技能冷却", "float", ("active_minigame_charms", "akari_skill_cdr")),
    _field("charm_start_augment", "开局强化", "int", ("active_minigame_charms", "start_with_augment")),
    _field("charm_better_augment", "强化品质", "int", ("active_minigame_charms", "better_augment_chance")),
)

# 女主页里的短标签。页标题本身已经写了美雪或灯里。
# 剧情开关、任务、正在进行的事件不放进这里。
_HEROINE_ROWS: tuple[tuple[str, str, str, str, str], ...] = (
    ("lewdness", "淫乱", "int", "无", "有"),
    ("corruption", "堕落", "int", "无", "有"),
    ("estrus", "发情", "int", "无", "有"),
    ("affection_player", "对主角好感", "int", "无", "有"),
    ("affection_npc1", "对NPC1好感", "int", "无", "有"),
    ("affection_npc2", "对NPC2好感", "int", "无", "有"),
    ("affection_npc3", "对NPC3好感", "int", "无", "有"),
    ("affection_npc4", "对NPC4好感", "int", "无", "有"),
    ("mouth_dev", "口部开发", "int", "无", "有"),
    ("breast_dev", "胸部开发", "int", "无", "有"),
    ("vagina_dev", "阴道开发", "int", "无", "有"),
    ("anal_dev", "后庭开发", "int", "无", "有"),
    ("bust_size", "胸围", "float", "无", "有"),
    ("waist_size", "腰围", "float", "无", "有"),
    ("hip_size", "臀围", "float", "无", "有"),
    ("cup_size", "罩杯", "str", "无", "有"),
    ("is_virgin", "处女", "bool", "否", "是"),
    ("is_pregnant", "怀孕", "bool", "未孕", "怀孕"),
    ("pregnancy_day", "怀孕天数", "int", "无", "有"),
    ("ovulation_day", "排卵日", "int", "无", "有"),
    ("conceived_by", "受孕者", "str", "无", "有"),
    ("current_mood", "心情", "str", "无", "有"),
    ("current_state_text_key", "状态文本", "str", "无", "有"),
    ("current_clothing_state", "服装", "str", "无", "有"),
    ("underwear_style_key", "内衣", "str", "无", "有"),
    ("unlocked_erounderwear", "情趣内衣", "bool", "未解锁", "已解锁"),
    ("recent_partner", "最近对象", "str", "无", "有"),
    ("first_partner", "初次对象", "str", "无", "有"),
    ("first_date", "初次日期", "str", "无", "有"),
    ("harassment_count", "骚扰次数", "int", "无", "有"),
    ("kiss_count", "接吻次数", "int", "无", "有"),
    ("handjob_count", "手交次数", "int", "无", "有"),
    ("blowjob_count", "口交次数", "int", "无", "有"),
    ("paizuri_count", "乳交次数", "int", "无", "有"),
    ("sex_count", "性交次数", "int", "无", "有"),
    ("anal_sex_count", "后庭次数", "int", "无", "有"),
    ("masturbation_count", "自慰次数", "int", "无", "有"),
    ("orgasm_count", "高潮次数", "int", "无", "有"),
    ("player_sex_count", "与主角次数", "int", "无", "有"),
    ("swallowed_total_ml", "吞咽总量", "float", "无", "有"),
    ("creampie_total_ml", "中出总量", "float", "无", "有"),
    ("creampie_count", "中出次数", "int", "无", "有"),
    ("accumulated_job_bonus", "打工奖金", "int", "无", "有"),
    ("favorite_person_key", "喜欢的人", "str", "无", "有"),
    ("favorite_thing_key", "喜欢的事物", "str", "无", "有"),
    ("favorite_food_key", "喜欢的食物", "str", "无", "有"),
    ("hobby_key", "爱好", "str", "无", "有"),
    ("favorite_position_key", "喜欢的体位", "str", "无", "有"),
    ("skills", "技能", "csv", "无", "有"),
)

_PERMANENT_ROWS: tuple[tuple[str, str], ...] = (
    ("womb_tattoo", "子宫纹身"),
    ("nipple_piercing", "乳环"),
    ("semen_stain", "精液痕迹"),
    ("dog_lead", "项圈"),
)

CHARACTERS: tuple[tuple[str, str], ...] = (
    ("heroine", "美雪"),
    ("heroine2", "灯里"),
)


def character_fields(character_id: str) -> tuple[FieldSpec, ...]:
    """生成某一位女主的字段定义。field_id 带上角色 id，避免两人重名。"""
    specs: list[FieldSpec] = []
    for key, label, kind, off_text, on_text in _HEROINE_ROWS:
        specs.append(
            _field(
                f"{character_id}.{key}",
                label,
                kind,
                ("heroine_ura_status", character_id, key),
                off_text,
                on_text,
            )
        )
    for key, label in _PERMANENT_ROWS:
        specs.append(
            _field(
                f"{character_id}.permanent.{key}",
                label,
                "bool",
                ("heroine_ura_status", character_id, "permanent_conditions", key),
            )
        )
    return tuple(specs)


def all_fields() -> tuple[FieldSpec, ...]:
    """主角、关系、护符，然后是美雪和灯里。"""
    specs = list(PLAYER_FIELDS)
    specs.extend(RELATION_FIELDS)
    specs.extend(CHARM_FIELDS)
    for character_id, _display_name in CHARACTERS:
        specs.extend(character_fields(character_id))
    return tuple(specs)


def field_index() -> dict[str, FieldSpec]:
    return {spec.field_id: spec for spec in all_fields()}


def _parent_and_key(save: dict[str, Any], path: tuple[str, ...]) -> tuple[dict[str, Any], str] | None:
    """走到父节点。路径中任一截不存在时返回 None，调用方不得补出新键。"""
    node: Any = save
    for key in path[:-1]:
        if not isinstance(node, dict) or key not in node or not isinstance(node[key], dict):
            return None
        node = node[key]
    if not isinstance(node, dict) or path[-1] not in node:
        return None
    return node, path[-1]


def read_field(save: dict[str, Any], spec: FieldSpec) -> Any | None:
    """读取字段。存档没有这个键时返回 None。"""
    found = _parent_and_key(save, spec.path)
    if found is None:
        return None
    parent, key = found
    return parent[key]


def format_field(spec: FieldSpec, value: Any) -> str:
    """把存档里的值变成输入框文本。布尔值不走这里。"""
    if spec.kind == "int":
        return str(int(value))
    if spec.kind == "float":
        return format(float(value), "g")
    if spec.kind == "csv":
        if isinstance(value, list):
            return ", ".join(str(item) for item in value)
        return str(value)
    return str(value)


def parse_field(spec: FieldSpec, raw: Any) -> Any:
    """把界面上的输入转成要写回存档的类型。空值和类型不对时抛出 ValueError。"""
    if spec.kind == "bool":
        if isinstance(raw, (int, float)) and not isinstance(raw, bool):
            return float(raw) >= 0.5
        return bool(raw)

    text = str(raw).strip()
    if spec.kind == "csv":
        return [part.strip() for part in re.split(r"[,，]", text) if part.strip()]
    if spec.kind == "str":
        return text
    if text == "":
        raise ValueError("不能为空")
    if spec.kind == "int":
        if not re.fullmatch(r"[+-]?\d+", text):
            raise ValueError("需要整数")
        return int(text)
    if spec.kind == "float":
        try:
            return float(text)
        except ValueError as exc:
            raise ValueError("需要数字") from exc
    raise ValueError(f"未知字段类型：{spec.kind}")


def read_inventory(save: dict[str, Any]) -> list[dict[str, Any] | None] | None:
    """读出背包格子。没有背包时返回 None。空格子用 None。"""
    raw = save.get("player_inventory")
    if not isinstance(raw, list):
        return None
    slots: list[dict[str, Any] | None] = []
    for item in raw:
        if not isinstance(item, dict) or "item_id" not in item:
            slots.append(None)
            continue
        slots.append(
            {
                "item_id": str(item.get("item_id", "")),
                "quantity": int(item.get("quantity", 1)),
                "is_active": bool(item.get("is_active", True)),
            }
        )
    return slots


def parse_inventory_slot(item_id: str, quantity: str, active: Any) -> dict[str, Any] | None:
    """物品编号留空表示这个格子为空。有编号时数量必须是非负整数。"""
    name = item_id.strip()
    count_text = quantity.strip()
    if name == "" and count_text == "":
        return None
    if name == "":
        raise ValueError("有数量但没有物品编号")
    if not re.fullmatch(r"[+-]?\d+", count_text):
        raise ValueError("数量需要整数")
    count = int(count_text)
    if count < 0:
        raise ValueError("数量不能为负")
    enabled = bool(active)
    if isinstance(active, (int, float)) and not isinstance(active, bool):
        enabled = float(active) >= 0.5
    return {"item_id": name, "quantity": count, "is_active": enabled}


def apply_inventory(save: dict[str, Any], slots: list[dict[str, Any] | None]) -> None:
    """按原格子数量写回背包。原物品上的其他键会保留。"""
    current = save.get("player_inventory")
    if not isinstance(current, list):
        raise ValueError("原档缺少 player_inventory")
    if len(slots) != len(current):
        raise ValueError("物品格数量和原档不一致")

    merged: list[dict[str, Any] | None] = []
    for original, edited in zip(current, slots):
        if edited is None:
            merged.append(None)
            continue
        base = dict(original) if isinstance(original, dict) else {}
        base.update(edited)
        merged.append(base)
    save["player_inventory"] = merged


def apply_edits(save: dict[str, Any], edits: dict[str, Any]) -> None:
    """
    把已解析的值写进存档字典。

    只更新原档已经存在的键。缺少字段时整批中止，避免写出半份修改。
    edits 的键是 field_id。
    """
    specs = field_index()
    unknown = [field_id for field_id in edits if field_id not in specs]
    if unknown:
        raise ValueError("未知字段：" + "、".join(unknown))

    missing: list[str] = []
    located: list[tuple[dict[str, Any], str, Any]] = []
    for field_id, value in edits.items():
        spec = specs[field_id]
        found = _parent_and_key(save, spec.path)
        if found is None:
            missing.append(spec.label)
            continue
        parent, key = found
        located.append((parent, key, value))
    if missing:
        raise ValueError("原档缺少字段：" + "、".join(missing))

    for parent, key, value in located:
        parent[key] = value


def export_edited_save(
    source: Path,
    edits: dict[str, Any],
    inventory: list[dict[str, Any] | None] | None = None,
) -> Path:
    """
    重新读取 source，套用 edits 和背包，写到编号 +1 的新文件。

    inventory 为 None 时不改背包。source 本身只读，不改写。
    """
    if not source.is_file():
        raise FileNotFoundError(f"找不到存档：{source}")

    save = load_save(source)
    apply_edits(save, edits)
    if inventory is not None:
        apply_inventory(save, inventory)
    destination = increment_save_path(source)
    write_save(save, destination)
    return destination
