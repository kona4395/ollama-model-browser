import tkinter as tk
import webbrowser
from datetime import datetime
from functools import partial
from queue import Empty, SimpleQueue
from threading import Thread
from tkinter import font, messagebox, ttk

from .catalog import (
    CAPABILITIES,
    LIBRARY_URL,
    WHERE_OPTIONS,
    Model,
    fetch_models,
    select_models,
)
from .i18n import LANGUAGES, Strings, system_language


AUTO_LANGUAGE = "Auto (OS)"
POLL_INTERVAL_MS = 100


def format_updated_at(value: datetime | None) -> str:
    if value is None:
        return "—"
    return value.astimezone().strftime("%Y-%m-%d %H:%M %z")


class ModelBrowser(ttk.Frame):
    def __init__(self, root: tk.Tk):
        super().__init__(root, padding=10)
        self.pack(fill="both", expand=True)

        self.models: list[Model] = []
        # Tkは別スレッドから操作できないため、取得結果はキュー経由で受け取る。
        self.results: SimpleQueue[list[Model] | Exception] = SimpleQueue()
        self.loading = False
        self.error: Exception | None = None
        self.sort_column = "updated_at"
        self.sort_descending = True

        self.strings: Strings = LANGUAGES[system_language()]
        self.language_to_code = {
            strings.language: code for code, strings in LANGUAGES.items()
        }
        self.language = tk.StringVar(value=AUTO_LANGUAGE)
        self.query = tk.StringVar()
        self.where = tk.StringVar(value="any")
        self.capabilities = {
            capability: tk.BooleanVar(value=False) for capability in CAPABILITIES
        }
        self.status = tk.StringVar()

        self.build_widgets()
        self.apply_language()
        self.query.trace_add("write", self.render)
        self.after_idle(self.refresh)

    def build_widgets(self) -> None:
        toolbar = ttk.Frame(self)
        toolbar.pack(fill="x", pady=(0, 8))
        self.refresh_button = ttk.Button(toolbar, command=self.refresh)
        self.refresh_button.pack(side="left")
        language_box = ttk.Combobox(
            toolbar,
            textvariable=self.language,
            state="readonly",
            width=24,
            values=[AUTO_LANGUAGE, *sorted(self.language_to_code, key=str.casefold)],
        )
        language_box.pack(side="right")
        language_box.bind("<<ComboboxSelected>>", self.change_language)

        controls = ttk.Frame(self)
        controls.pack(fill="x", pady=(0, 8))
        controls.columnconfigure(1, weight=1)

        self.search_label = ttk.Label(controls)
        self.search_label.grid(row=0, column=0, sticky="w", padx=(0, 8), pady=(0, 8))
        ttk.Entry(controls, textvariable=self.query).grid(
            row=0, column=1, sticky="ew", pady=(0, 8)
        )
        self.clear_query_button = ttk.Button(controls, command=self.clear_query)
        self.clear_query_button.grid(
            row=0, column=2, sticky="e", padx=(8, 0), pady=(0, 8)
        )

        self.where_label = ttk.Label(controls)
        self.where_label.grid(row=1, column=0, sticky="w", padx=(0, 8), pady=(0, 8))
        where_box = ttk.Frame(controls)
        where_box.grid(row=1, column=1, columnspan=2, sticky="w", pady=(0, 8))
        for where in WHERE_OPTIONS:
            ttk.Radiobutton(
                where_box,
                text=where.title(),
                variable=self.where,
                value=where,
                command=self.render,
            ).pack(side="left", padx=(0, 12))

        self.capabilities_label = ttk.Label(controls)
        self.capabilities_label.grid(row=2, column=0, sticky="w", padx=(0, 8))
        self.capability_box = ttk.Frame(controls)
        self.capability_buttons = [
            ttk.Checkbutton(
                self.capability_box,
                text=capability.title(),
                variable=variable,
                command=self.render,
            )
            for capability, variable in self.capabilities.items()
        ]
        self.capability_layout: tuple[list[tuple[int, int]], int] = ([], 0)
        self.capability_box.configure(
            height=max(button.winfo_reqheight() for button in self.capability_buttons)
        )
        self.capability_box.grid(row=2, column=1, sticky="ew")
        self.capability_box.bind("<Configure>", self.layout_capabilities)
        self.clear_capabilities_button = ttk.Button(
            controls, command=self.clear_capabilities
        )
        self.clear_capabilities_button.grid(row=2, column=2, sticky="e", padx=(8, 0))

        table = ttk.Frame(self)
        table.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(
            table,
            columns=("name", "updated_at"),
            show="headings",
            selectmode="browse",
        )
        self.tree.column("name", width=320, minwidth=150)
        self.tree.column("updated_at", width=280, minwidth=200, anchor="center")
        for column in self.tree["columns"]:
            self.tree.heading(column, command=partial(self.change_sort, column))
        scrollbar = ttk.Scrollbar(table, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<Double-1>", self.open_clicked_model)
        self.tree.bind("<Return>", self.open_selected_model)
        self.tree.bind("<Motion>", self.update_cursor)
        self.tree.bind("<Leave>", lambda _event: self.tree.configure(cursor=""))

        row_height = font.nametofont("TkDefaultFont").metrics("linespace") + 12
        ttk.Style(self).configure("Treeview", rowheight=row_height)
        ttk.Label(self, textvariable=self.status).pack(fill="x", pady=(8, 0))

    def change_language(self, _event: tk.Event | None = None) -> None:
        label = self.language.get()
        code = (
            system_language()
            if label == AUTO_LANGUAGE
            else self.language_to_code[label]
        )
        self.strings = LANGUAGES[code]
        self.apply_language()

    def apply_language(self) -> None:
        self.refresh_button.configure(text=self.strings.refresh)
        self.search_label.configure(text=self.strings.search)
        self.clear_query_button.configure(text=self.strings.clear)
        self.where_label.configure(text=self.strings.where_label)
        self.capabilities_label.configure(text=self.strings.capabilities_label)
        self.clear_capabilities_button.configure(text=self.strings.clear)
        self.render()

    def layout_capabilities(self, event: tk.Event) -> None:
        # 未マップ時の幅1と、配置・高さが変わらない<Configure>を無視する。
        if event.width <= 1:
            return
        x = 0
        y = 0
        row_height = 0
        rows = 1
        positions: list[tuple[int, int]] = []
        for button in self.capability_buttons:
            width = button.winfo_reqwidth()
            height = button.winfo_reqheight()
            if x > 0 and x + width > event.width:
                x = 0
                y += row_height + 4
                row_height = 0
                rows += 1
            positions.append((x, y))
            x += width + 12
            row_height = max(row_height, height)
        layout = (positions, y + row_height)
        if layout == self.capability_layout:
            return
        self.capability_layout = layout
        for button, (pos_x, pos_y) in zip(
            self.capability_buttons, positions, strict=True
        ):
            button.place(x=pos_x, y=pos_y)
        self.capability_box.configure(height=layout[1])
        self.capabilities_label.grid_configure(sticky="w" if rows == 1 else "nw")
        self.clear_capabilities_button.grid_configure(sticky="e" if rows == 1 else "ne")

    def clear_query(self) -> None:
        self.query.set("")

    def clear_capabilities(self) -> None:
        for variable in self.capabilities.values():
            variable.set(False)
        self.render()

    def refresh(self) -> None:
        if self.loading:
            return
        self.loading = True
        self.error = None
        self.refresh_button.state(["disabled"])
        self.render_status()
        Thread(target=self.load_models, daemon=True).start()
        self.after(POLL_INTERVAL_MS, self.poll_result)

    def load_models(self) -> None:
        try:
            self.results.put(fetch_models())
        except Exception as error:
            self.results.put(error)

    def poll_result(self) -> None:
        try:
            result = self.results.get_nowait()
        except Empty:
            self.after(POLL_INTERVAL_MS, self.poll_result)
            return

        self.loading = False
        self.refresh_button.state(["!disabled"])
        if isinstance(result, Exception):
            self.error = result
            self.render_status()
            messagebox.showerror(
                self.strings.error, str(result), parent=self.winfo_toplevel()
            )
        else:
            self.models = result
            self.render()

    def change_sort(self, column: str) -> None:
        if column == self.sort_column:
            self.sort_descending = not self.sort_descending
        else:
            self.sort_column = column
            self.sort_descending = column == "updated_at"
        self.render()

    def render(self, *_args: object) -> None:
        query = self.query.get()
        selected_capabilities = [
            capability
            for capability, variable in self.capabilities.items()
            if variable.get()
        ]
        self.clear_query_button.state(["!disabled" if query else "disabled"])
        self.clear_capabilities_button.state(
            ["!disabled" if selected_capabilities else "disabled"]
        )
        selected = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        for model in select_models(
            self.models,
            query,
            self.sort_column,
            self.sort_descending,
            self.where.get(),
            selected_capabilities,
        ):
            self.tree.insert(
                "",
                "end",
                iid=model.name,
                values=(model.name, format_updated_at(model.updated_at)),
            )
        if selected and self.tree.exists(selected[0]):
            self.tree.selection_set(selected[0])
            self.tree.focus(selected[0])

        for column, label in (
            ("name", self.strings.model),
            ("updated_at", self.strings.updated),
        ):
            arrow = ""
            if column == self.sort_column:
                arrow = " ▼" if self.sort_descending else " ▲"
            self.tree.heading(column, text=label + arrow)
        self.render_status()

    def render_status(self) -> None:
        if self.loading:
            self.status.set(self.strings.loading)
            return

        shown = len(self.tree.get_children())
        unknown = sum(model.updated_at is None for model in self.models)
        summary = (
            f"{self.strings.shown}: {shown}/{len(self.models)}"
            f"  |  {self.strings.unknown}: {unknown}"
        )
        if self.error is not None:
            summary = f"{self.strings.error}  |  {summary}"
        self.status.set(summary)

    def clicked_model(self, event: tk.Event) -> str:
        name = self.tree.identify_row(event.y)
        if not name or self.tree.identify_region(event.x, event.y) != "cell":
            return ""

        bbox = self.tree.bbox(name, "name")
        if not bbox:
            return ""
        x, _, width, _ = bbox
        return name if x <= event.x < x + width else ""

    def update_cursor(self, event: tk.Event) -> None:
        self.tree.configure(cursor="hand2" if self.clicked_model(event) else "")

    def open_clicked_model(self, event: tk.Event) -> None:
        if name := self.clicked_model(event):
            webbrowser.open_new_tab(f"{LIBRARY_URL}/{name}")

    def open_selected_model(self, _event: tk.Event | None = None) -> None:
        if selected := self.tree.selection():
            webbrowser.open_new_tab(f"{LIBRARY_URL}/{selected[0]}")


def main() -> None:
    root = tk.Tk()
    root.title("Ollama Model Browser")
    root.geometry("900x720")
    root.minsize(520, 340)
    ModelBrowser(root)
    root.mainloop()


if __name__ == "__main__":
    main()
