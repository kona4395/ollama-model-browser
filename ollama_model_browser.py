import tkinter as tk
import webbrowser
from datetime import datetime
from functools import partial
from queue import Empty, SimpleQueue
from threading import Thread
from tkinter import font, messagebox, ttk

from catalog import LIBRARY_URL, Model, fetch_models, select_models
from i18n import LANGUAGES, Strings, system_language


AUTO_LANGUAGE = "Auto (OS)"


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
        self.status = tk.StringVar()

        self.build_widgets()
        self.apply_language()
        self.query.trace_add("write", self.render)
        self.where.trace_add("write", self.render)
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

        search = ttk.Frame(self)
        search.pack(fill="x", pady=(0, 8))
        self.search_label = ttk.Label(search)
        self.search_label.pack(side="left", padx=(0, 8))
        ttk.Entry(search, textvariable=self.query).pack(
            side="left", fill="x", expand=True
        )
        self.clear_button = ttk.Button(search, command=self.clear_query)
        self.clear_button.pack(side="left", padx=(8, 0))

        filters = ttk.Frame(self)
        filters.pack(fill="x", pady=(0, 8))
        self.filter_label = ttk.Label(filters)
        self.filter_label.pack(side="left", padx=(0, 8))
        self.filter_buttons: dict[str, ttk.Radiobutton] = {}
        for where in ("any", "local", "cloud"):
            button = ttk.Radiobutton(filters, variable=self.where, value=where)
            button.pack(side="left", padx=(0, 12))
            self.filter_buttons[where] = button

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
        self.clear_button.configure(text=self.strings.clear)
        self.filter_label.configure(text=self.strings.filter_label)
        for where, label in (
            ("any", self.strings.filter_any),
            ("local", self.strings.filter_local),
            ("cloud", self.strings.filter_cloud),
        ):
            self.filter_buttons[where].configure(text=label)
        self.render()

    def clear_query(self) -> None:
        self.query.set("")

    def refresh(self) -> None:
        if self.loading:
            return
        self.loading = True
        self.error = None
        self.refresh_button.state(["disabled"])
        self.render_status()
        Thread(target=self.load_models, daemon=True).start()
        self.after(100, self.poll_result)

    def load_models(self) -> None:
        try:
            self.results.put(fetch_models())
        except Exception as error:
            self.results.put(error)

    def poll_result(self) -> None:
        try:
            result = self.results.get_nowait()
        except Empty:
            self.after(100, self.poll_result)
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
        selected = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        for model in select_models(
            self.models,
            self.query.get(),
            self.sort_column,
            self.sort_descending,
            self.where.get(),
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
