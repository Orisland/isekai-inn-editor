# -*- coding: utf-8 -*-
"""存档工具窗口：改属性，或把所选存档调到周五 22:00。

从环境变量 APPDATA 下的 IsekaiNTRInn\\save 列出槽位，默认打开 save0。
两种操作都另存为下一个编号，所选原档不会被修改。不使用配置文件。
属性编辑默认打开 save0。跳转默认读取编号最大的存档，也可以改成 save0。
"""

from __future__ import annotations

import os
import sys
import traceback
from pathlib import Path
from typing import Any

import tkinter as tk
from tkinter import messagebox, ttk

from save_export import WeekendPlan, export_pre_weekend_save, plan_pre_weekend
from save_fields import (
    CHARACTERS,
    CHARM_FIELDS,
    PLAYER_FIELDS,
    RELATION_FIELDS,
    FieldSpec,
    all_fields,
    character_fields,
    export_edited_save,
    field_index,
    format_field,
    parse_field,
    parse_inventory_slot,
    read_field,
    read_inventory,
)
from weekend_skip import describe_slot, list_slot_saves, load_save, resolve_save_directory, weekday_name


DEFAULT_SLOT = 0
NO_SAVE_MESSAGE = "还没有存档。\n请先打开游戏，至少进入一次并让游戏生成一份存档，然后再使用本工具。"


def app_dir() -> Path:
    """脚本或 exe 所在目录，用来放启动失败时的日志。"""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


class SaveEditorApp:
    """选择一个存档、修改列出的属性，再写成新槽位。"""

    def __init__(self, root: tk.Tk, save_dir: Path | None = None) -> None:
        self.root = root
        self.root.title("存档工具")
        self.root.minsize(640, 640)
        self.directory, self.directory_source = resolve_save_directory(
            str(save_dir) if save_dir is not None else None
        )
        self._loading = False
        self.dirty = False
        self.loaded_path: Path | None = None
        self.loaded_label = ""
        self.jump_follow_latest = True
        self.jump_pinned_number: int | None = None
        self.slot_by_label: dict[str, tuple[int, Path]] = {}
        self.vars: dict[str, tk.Variable] = {}
        self.inputs: dict[str, tk.Widget] = {}
        self.switch_text: dict[str, tk.StringVar] = {}
        self.present: dict[str, bool] = {}
        self.inventory_vars: list[tuple[tk.StringVar, tk.StringVar, tk.IntVar]] = []
        self.inventory_ready = False
        self.inventory_body: ttk.Frame | None = None

        self._build_layout()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.refresh_slots(prefer_number=DEFAULT_SLOT)

    def _build_layout(self) -> None:
        outer = ttk.Frame(self.root, padding=12)
        outer.grid(row=0, column=0, sticky="nsew")
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)
        outer.columnconfigure(0, weight=1)
        outer.rowconfigure(2, weight=1)

        intro = ttk.Label(
            outer,
            text=(
                "属性编辑默认打开 save0（系统自动存档），也可以改选其他槽位。"
                "「生成新存档」只写入下面改过的属性。"
                "「跳到周五晚上」默认读取编号最大的存档，可在「跳转」里改成 save0；"
                "它会把那份存档调到最近的周五 22:00，人放到 2 楼卧室门口。"
                "两件事都另存为新编号，原档不会被覆盖。"
            ),
            wraplength=600,
            justify="left",
        )
        intro.grid(row=0, column=0, sticky="ew")

        picker = ttk.Frame(outer)
        picker.grid(row=1, column=0, sticky="ew", pady=(10, 8))
        picker.columnconfigure(1, weight=1)

        ttk.Label(picker, text="属性").grid(row=0, column=0, sticky="w")
        self.slot_var = tk.StringVar()
        self.slot_box = ttk.Combobox(picker, textvariable=self.slot_var, state="readonly")
        self.slot_box.grid(row=0, column=1, sticky="ew", padx=(8, 8))
        self.slot_box.bind("<<ComboboxSelected>>", self._on_slot_selected)
        ttk.Button(picker, text="刷新列表", command=self._on_refresh_clicked).grid(row=0, column=2)
        ttk.Button(picker, text="重新读取", command=self._on_reload_clicked).grid(row=0, column=3, padx=(8, 0))

        ttk.Label(picker, text="跳转").grid(row=1, column=0, sticky="w", pady=(6, 0))
        self.jump_var = tk.StringVar()
        self.jump_box = ttk.Combobox(picker, textvariable=self.jump_var, state="readonly")
        self.jump_box.grid(row=1, column=1, sticky="ew", padx=(8, 8), pady=(6, 0))
        self.jump_box.bind("<<ComboboxSelected>>", self._on_jump_source_selected)
        ttk.Label(picker, text="默认数字最大，可改成 save0").grid(
            row=1, column=2, columnspan=2, sticky="w", pady=(6, 0)
        )

        self.dir_var = tk.StringVar(value=self._directory_text())
        ttk.Label(picker, textvariable=self.dir_var).grid(row=2, column=0, columnspan=3, sticky="w", pady=(6, 0))
        ttk.Button(picker, text="打开存档文件夹", command=self._open_save_folder).grid(
            row=2, column=3, sticky="e", pady=(6, 0)
        )

        self.notebook = ttk.Notebook(outer)
        self.notebook.grid(row=2, column=0, sticky="nsew")
        self._build_page("主角", PLAYER_FIELDS)
        for character_id, display_name in CHARACTERS:
            self._build_page(display_name, character_fields(character_id))
        self._build_page("关系", RELATION_FIELDS)
        self._build_page("护符", CHARM_FIELDS)
        self._build_inventory_page()

        actions = ttk.Frame(outer)
        actions.grid(row=3, column=0, sticky="ew", pady=(10, 0))
        actions.columnconfigure(2, weight=1)
        self.export_button = ttk.Button(actions, text="生成新存档", command=self._on_export_clicked)
        self.export_button.grid(row=0, column=0, sticky="w")
        self.weekend_button = ttk.Button(actions, text="跳到周五晚上", command=self._on_weekend_clicked)
        self.weekend_button.grid(row=0, column=1, sticky="w", padx=(8, 0))
        self.status_var = tk.StringVar(value="")
        ttk.Label(actions, textvariable=self.status_var).grid(row=0, column=2, sticky="w", padx=(12, 0))

    def _add_scroll_page(self, title: str) -> ttk.Frame:
        """加一页可滚动的表单。滚轮只在指针停在这一页时生效。"""
        page = ttk.Frame(self.notebook)
        self.notebook.add(page, text=title)
        canvas = tk.Canvas(page, highlightthickness=0, borderwidth=0)
        bar = ttk.Scrollbar(page, command=canvas.yview)
        inner = ttk.Frame(canvas, padding=8)
        window_id = canvas.create_window((0, 0), window=inner, anchor="nw")

        def on_inner(_event: object) -> None:
            canvas.configure(scrollregion=canvas.bbox("all"))

        def on_canvas(event: tk.Event) -> None:
            canvas.itemconfigure(window_id, width=event.width)

        def wheel(event: tk.Event) -> None:
            canvas.yview_scroll(int(-event.delta / 120), "units")

        def enter(_event: object) -> None:
            canvas.bind_all("<MouseWheel>", wheel)

        def leave(_event: object) -> None:
            canvas.unbind_all("<MouseWheel>")

        inner.bind("<Configure>", on_inner)
        canvas.bind("<Configure>", on_canvas)
        canvas.bind("<Enter>", enter)
        canvas.bind("<Leave>", leave)
        inner.bind("<Enter>", enter)
        inner.bind("<Leave>", leave)
        canvas.configure(yscrollcommand=bar.set)
        canvas.grid(row=0, column=0, sticky="nsew")
        bar.grid(row=0, column=1, sticky="ns")
        page.rowconfigure(0, weight=1)
        page.columnconfigure(0, weight=1)
        return inner

    def _build_page(self, title: str, specs: tuple[FieldSpec, ...]) -> None:
        page = self._add_scroll_page(title)
        for row, spec in enumerate(specs):
            ttk.Label(page, text=spec.label, width=16).grid(row=row, column=0, sticky="w", pady=3)
            variable, widget = self._make_input(page, spec)
            widget.grid(row=row, column=1, sticky="w", pady=3)
            variable.trace_add("write", self._mark_dirty)
            self.vars[spec.field_id] = variable
            self.inputs[spec.field_id] = widget
            self.present[spec.field_id] = True

    def _make_input(self, parent: ttk.Frame, spec: FieldSpec) -> tuple[tk.Variable, tk.Widget]:
        if spec.kind == "bool":
            return self._make_switch(parent, spec)
        variable = tk.StringVar()
        width = 42 if spec.kind == "csv" else 28
        widget = ttk.Entry(parent, textvariable=variable, width=width)
        return variable, widget

    def _make_switch(self, parent: ttk.Frame, spec: FieldSpec) -> tuple[tk.IntVar, ttk.Frame]:
        """只有开和关的属性用一根短滑块，拖到右端是开，左端是关。"""
        variable = tk.IntVar(value=0)
        holder = ttk.Frame(parent)
        scale = tk.Scale(
            holder,
            from_=0,
            to=1,
            orient="horizontal",
            resolution=1,
            showvalue=False,
            length=56,
            sliderlength=14,
            width=12,
            variable=variable,
            highlightthickness=0,
        )
        caption = tk.StringVar(value=spec.off_text)
        scale.pack(side="left")
        ttk.Label(holder, textvariable=caption, width=8).pack(side="left", padx=(4, 0))

        def sync(*_args: object) -> None:
            caption.set(spec.on_text if variable.get() else spec.off_text)

        variable.trace_add("write", sync)
        self.switch_text[spec.field_id] = caption
        holder.scale = scale  # type: ignore[attr-defined]
        return variable, holder

    def _set_input_enabled(self, field_id: str, enabled: bool) -> None:
        self.present[field_id] = enabled
        widget = self.inputs[field_id]
        scale = getattr(widget, "scale", None)
        if scale is not None:
            scale.configure(state="normal" if enabled else "disabled")
            return
        widget.state(["!disabled"] if enabled else ["disabled"])

    def _build_inventory_page(self) -> None:
        page = self._add_scroll_page("物品")
        ttk.Label(
            page,
            text="物品编号留空表示这个格子为空。启用用右侧滑块，拖到右端是启用。",
        ).grid(row=0, column=0, columnspan=4, sticky="w", pady=(0, 6))
        self.inventory_body = ttk.Frame(page)
        self.inventory_body.grid(row=1, column=0, sticky="nw")

    def _fill_inventory(self, slots: list[dict[str, Any] | None] | None) -> None:
        body = self.inventory_body
        if body is None:
            return
        for child in body.winfo_children():
            child.destroy()
        self.inventory_vars = []
        self.inventory_ready = slots is not None
        if slots is None:
            ttk.Label(body, text="这份存档没有背包。").grid(row=0, column=0, sticky="w")
            return
        for index, slot in enumerate(slots, start=1):
            ttk.Label(body, text=str(index), width=4).grid(row=index, column=0, sticky="w", pady=2)
            item_var = tk.StringVar(value="" if slot is None else slot["item_id"])
            count_var = tk.StringVar(value="" if slot is None else str(slot["quantity"]))
            active_var = tk.IntVar(value=0 if slot is None else int(bool(slot["is_active"])))
            ttk.Entry(body, textvariable=item_var, width=28).grid(row=index, column=1, sticky="w", padx=(0, 6))
            ttk.Entry(body, textvariable=count_var, width=8).grid(row=index, column=2, sticky="w", padx=(0, 6))
            scale = tk.Scale(
                body,
                from_=0,
                to=1,
                orient="horizontal",
                resolution=1,
                showvalue=False,
                length=56,
                sliderlength=14,
                width=12,
                variable=active_var,
                highlightthickness=0,
            )
            scale.grid(row=index, column=3, sticky="w")
            item_var.trace_add("write", self._mark_dirty)
            count_var.trace_add("write", self._mark_dirty)
            active_var.trace_add("write", self._mark_dirty)
            self.inventory_vars.append((item_var, count_var, active_var))

    def collect_inventory(self) -> list[dict[str, Any] | None] | None:
        """没有背包时返回 None，表示这次不改物品。"""
        if not self.inventory_ready:
            return None
        slots: list[dict[str, Any] | None] = []
        errors: list[str] = []
        for index, (item_var, count_var, active_var) in enumerate(self.inventory_vars, start=1):
            try:
                slots.append(parse_inventory_slot(item_var.get(), count_var.get(), active_var.get()))
            except ValueError as exc:
                errors.append(f"第 {index} 格：{exc}")
        if errors:
            raise ValueError("\n".join(errors))
        return slots

    def _directory_text(self) -> str:
        return f"目录：{self.directory}（{self.directory_source}）"

    def _open_save_folder(self) -> None:
        """用系统文件管理器打开当前存档目录。"""
        folder = self.directory
        if not folder.is_dir():
            self._notify_no_save()
            return
        try:
            os.startfile(folder)
        except OSError as exc:
            messagebox.showerror("存档工具", f"无法打开存档目录：\n{exc}")

    def _clear_slot_lists(self) -> None:
        self.slot_by_label = {}
        self.slot_box.configure(values=())
        self.slot_var.set("")
        self.jump_box.configure(values=())
        self.jump_var.set("")
        self.loaded_path = None
        self._set_actions_enabled(False)

    def _notify_no_save(self) -> None:
        """目录不存在，或里面没有 save数字.json 时，告诉用户先去游戏里生成存档。"""
        self._clear_slot_lists()
        self._set_status("还没有存档")
        messagebox.showinfo("存档工具", NO_SAVE_MESSAGE)

    def _mark_dirty(self, *_args: object) -> None:
        if self._loading:
            return
        self.dirty = True

    def _set_status(self, text: str) -> None:
        self.status_var.set(text)

    def _set_actions_enabled(self, enabled: bool) -> None:
        state = ["!disabled"] if enabled else ["disabled"]
        self.export_button.state(state)
        self.weekend_button.state(state)

    def refresh_slots(self, prefer_number: int | None = None) -> None:
        """重新扫描存档目录。prefer_number 存在时选中它，否则尽量保持当前槽位。"""
        self.dir_var.set(self._directory_text())
        if not self.directory.is_dir():
            self._notify_no_save()
            return

        slots = list_slot_saves(self.directory)
        labels: list[str] = []
        mapping: dict[str, tuple[int, Path]] = {}
        for number, path in slots:
            label = self._slot_label(number, path)
            labels.append(label)
            mapping[label] = (number, path)
        self.slot_by_label = mapping
        self.slot_box.configure(values=labels)

        if not labels:
            self._notify_no_save()
            return

        target_number = prefer_number
        if target_number is None and self.loaded_path is not None:
            target_number = self._number_of(self.loaded_path)
        chosen = self._label_for_number(target_number)
        if chosen is None:
            chosen = self._label_for_number(DEFAULT_SLOT) or labels[0]
        self.slot_var.set(chosen)
        self._refresh_jump_choices(labels)
        self._set_actions_enabled(True)
        self.load_selected()

    def _refresh_jump_choices(self, slot_labels: list[str]) -> None:
        """跳转来源默认跟着编号最大的存档。用户改成某个槽位后，刷新时保留那个选择。"""
        if not slot_labels:
            self.jump_box.configure(values=())
            self.jump_var.set("")
            return
        latest_label = f"数字最大    {slot_labels[-1]}"
        self.jump_box.configure(values=(latest_label, *slot_labels))
        if not self.jump_follow_latest and self.jump_pinned_number is not None:
            pinned = self._label_for_number(self.jump_pinned_number)
            if pinned is not None:
                self.jump_var.set(pinned)
                return
            self.jump_follow_latest = True
            self.jump_pinned_number = None
        self.jump_follow_latest = True
        self.jump_var.set(latest_label)

    def _on_jump_source_selected(self, _event: object | None = None) -> None:
        label = self.jump_var.get()
        if label.startswith("数字最大"):
            self.jump_follow_latest = True
            self.jump_pinned_number = None
            return
        selected = self.slot_by_label.get(label)
        if selected is None:
            return
        self.jump_follow_latest = False
        self.jump_pinned_number = selected[0]

    def resolve_jump_source(self) -> tuple[int, Path]:
        """按当前跳转选项找到要读的存档。选「数字最大」时重新扫描，不沿用旧编号。"""
        slots = list_slot_saves(self.directory)
        if not slots:
            raise FileNotFoundError(NO_SAVE_MESSAGE)
        if self.jump_follow_latest:
            return slots[-1]
        for number, path in slots:
            if number == self.jump_pinned_number:
                return number, path
        pinned = self.jump_pinned_number
        raise FileNotFoundError(f"找不到 save{pinned}.json")

    def _slot_label(self, number: int, path: Path) -> str:
        try:
            summary = describe_slot(load_save(path))
        except Exception as exc:
            summary = f"无法读取：{exc}"
        return f"save{number}.json    {summary}"

    def _label_for_number(self, number: int | None) -> str | None:
        if number is None:
            return None
        for label, (slot_number, _path) in self.slot_by_label.items():
            if slot_number == number:
                return label
        return None

    def _number_of(self, path: Path) -> int | None:
        for slot_number, slot_path in self.slot_by_label.values():
            if slot_path == path:
                return slot_number
        return None

    def current_selection(self) -> tuple[int, Path] | None:
        return self.slot_by_label.get(self.slot_var.get())

    def _confirm_discard(self) -> bool:
        if not self.dirty:
            return True
        return messagebox.askyesno("放弃修改", "当前修改还没生成新存档。换一份存档会丢掉这些修改。继续吗？")

    def _on_slot_selected(self, _event: object | None = None) -> None:
        if self._loading:
            return
        selected = self.current_selection()
        if selected is None or (self.loaded_path is not None and selected[1] == self.loaded_path):
            return
        if not self._confirm_discard():
            self.slot_var.set(self.loaded_label)
            return
        self.load_selected()

    def _on_refresh_clicked(self) -> None:
        if not self._confirm_discard():
            return
        current = self.current_selection()
        prefer = current[0] if current is not None else DEFAULT_SLOT
        self.refresh_slots(prefer_number=prefer)

    def _on_reload_clicked(self) -> None:
        if not self._confirm_discard():
            return
        self.load_selected()

    def load_selected(self) -> None:
        """把所选存档的属性填进输入框。读失败时不清空上一次成功的内容。"""
        selected = self.current_selection()
        if selected is None:
            self._set_status("没有可读取的存档")
            return
        number, path = selected
        try:
            save = load_save(path)
        except Exception as exc:
            messagebox.showerror("读取失败", f"无法读取 {path.name}：\n{exc}")
            self._set_status(f"读取 {path.name} 失败")
            return

        self._fill_form(save)
        self.loaded_path = path
        self.loaded_label = self.slot_var.get()
        self.dirty = False
        note = ""
        if number != DEFAULT_SLOT:
            note = f"。默认槽位是 save{DEFAULT_SLOT}.json"
        self._set_status(f"已读取 {path.name}{note}")

    def _fill_form(self, save: dict[str, Any]) -> None:
        self._loading = True
        try:
            for spec in all_fields():
                self._fill_one(save, spec)
            self._fill_inventory(read_inventory(save))
        finally:
            self._loading = False

    def _fill_one(self, save: dict[str, Any], spec: FieldSpec) -> None:
        variable = self.vars[spec.field_id]
        value = read_field(save, spec)
        if value is None:
            self._set_input_enabled(spec.field_id, False)
            if spec.kind == "bool":
                variable.set(0)
            else:
                variable.set("")
            return
        self._set_input_enabled(spec.field_id, True)
        if spec.kind == "bool":
            variable.set(1 if value else 0)
        else:
            variable.set(format_field(spec, value))

    def collect_edits(self) -> dict[str, Any]:
        """收集可编辑且原档存在的字段。类型不对时抛出 ValueError。"""
        edits: dict[str, Any] = {}
        errors: list[str] = []
        specs = field_index()
        for field_id, spec in specs.items():
            if not self.present.get(field_id, False):
                continue
            try:
                edits[field_id] = parse_field(spec, self.vars[field_id].get())
            except ValueError as exc:
                errors.append(f"{spec.label}：{exc}")
        if errors:
            raise ValueError("\n".join(errors))
        return edits

    def _collect_sheet(self) -> tuple[dict[str, Any], list[dict[str, Any] | None] | None]:
        """同时收集属性页和物品页。物品页没有背包时，第二项是 None。"""
        return self.collect_edits(), self.collect_inventory()

    def _on_export_clicked(self) -> None:
        if self.loaded_path is None or not self.loaded_path.is_file():
            messagebox.showerror("无法生成", "请先选择一份存在的存档。")
            return
        try:
            edits, inventory = self._collect_sheet()
        except ValueError as exc:
            messagebox.showerror("输入无效", str(exc))
            return

        source_name = self.loaded_path.name
        if not messagebox.askyesno(
            "生成新存档",
            f"根据 {source_name} 生成下一个编号的新存档。\n{source_name} 不会被修改。",
        ):
            return

        try:
            destination = export_edited_save(self.loaded_path, edits, inventory)
        except Exception as exc:
            messagebox.showerror("生成失败", str(exc))
            self._set_status("生成失败")
            return

        self.dirty = False
        produced_name = destination.name
        source_number = self._number_of(self.loaded_path)
        self.refresh_slots(prefer_number=source_number)
        self._set_status(f"已生成 {produced_name}，{source_name} 未修改")
        messagebox.showinfo(
            "完成",
            f"已生成 {produced_name}\n位置：{destination.parent}\n{source_name} 未修改。",
        )

    def _weekend_summary(self, source_name: str, plan: WeekendPlan) -> str:
        original = plan.original_day
        target = plan.target_day
        lines = [
            f"根据 {source_name} 生成新存档。",
            (
                f"第 {original} 天（{weekday_name(original)}）调到"
                f"第 {target} 天（{weekday_name(target)}）22:00，人在 2 楼卧室门口。"
            ),
            f"睡觉后是第 {target + 1} 天（{weekday_name(target + 1)}）。",
            f"{source_name} 不会被修改。",
        ]
        if plan.warnings:
            lines.append("注意：" + " ".join(plan.warnings))
        return "\n".join(lines)

    def _on_weekend_clicked(self) -> None:
        try:
            _number, source = self.resolve_jump_source()
        except FileNotFoundError as exc:
            messagebox.showerror("无法跳转", str(exc))
            return
        if not source.is_file():
            messagebox.showerror("无法跳转", f"找不到存档：{source}")
            return
        try:
            plan = plan_pre_weekend(load_save(source))
        except Exception as exc:
            messagebox.showerror("无法跳转", str(exc))
            return

        source_name = source.name
        summary = self._weekend_summary(source_name, plan)
        form_matches = self.loaded_path is not None and source.resolve() == self.loaded_path.resolve()
        edits = None
        inventory = None
        if self.dirty and form_matches:
            include_edits = messagebox.askyesnocancel(
                "跳到周五晚上",
                summary + "\n\n界面上有还没写入的属性修改。\n是：新档带上这些属性。\n否：只跳时间。\n取消：先不生成。",
            )
            if include_edits is None:
                return
            if include_edits:
                try:
                    edits, inventory = self._collect_sheet()
                except ValueError as exc:
                    messagebox.showerror("输入无效", str(exc))
                    return
        else:
            if self.dirty and self.loaded_path is not None:
                summary += f"\n\n界面上的属性修改来自 {self.loaded_path.name}，这次跳转不会带上。"
            if not messagebox.askyesno("跳到周五晚上", summary):
                return

        try:
            destination, written = export_pre_weekend_save(source, edits, inventory)
        except Exception as exc:
            messagebox.showerror("跳转失败", str(exc))
            self._set_status("跳转失败")
            return

        self.dirty = False
        produced_name = destination.name
        attribute_number = self._number_of(self.loaded_path) if self.loaded_path is not None else DEFAULT_SLOT
        self.refresh_slots(prefer_number=attribute_number)
        self._set_status(
            f"已生成 {produced_name}：由 {source_name} 调到第 {written.target_day} 天（{weekday_name(written.target_day)}）22:00，原档未修改"
        )
        messagebox.showinfo(
            "完成",
            f"已生成 {produced_name}\n"
            f"来源 {source_name}：第 {written.original_day} 天（{weekday_name(written.original_day)}）"
            f" → 第 {written.target_day} 天（{weekday_name(written.target_day)}）22:00\n"
            f"{source_name} 未修改。",
        )

    def _on_close(self) -> None:
        if self.dirty and not messagebox.askyesno("退出", "还有修改没生成新存档。仍要退出吗？"):
            return
        self.root.destroy()


def report_fatal(exc: BaseException) -> None:
    """窗口化启动时没有控制台，把异常写到 exe 旁边并尽量弹出提示。"""
    text = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
    log_path = app_dir() / "存档工具-错误日志.txt"
    try:
        log_path.write_text(text, encoding="utf-8")
    except Exception:
        log_path = None
    try:
        root = tk.Tk()
        root.withdraw()
        detail = str(exc) if log_path is None else f"{exc}\n\n详情已写入：\n{log_path}"
        messagebox.showerror("存档工具", detail)
        root.destroy()
    except Exception:
        pass


def main() -> int:
    try:
        root = tk.Tk()
        SaveEditorApp(root)
        root.mainloop()
        return 0
    except Exception as exc:
        report_fatal(exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
