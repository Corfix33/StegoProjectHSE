"""Графический интерфейс StegoVault на CustomTkinter."""
from tkinter import filedialog

import customtkinter as ctk
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure

from src import gui_helpers as h

BROWSE = {"open": filedialog.askopenfilename,
          "save": filedialog.asksaveasfilename,
          "folder": filedialog.askdirectory}
ERROR_COLOR = "#ff6b6b"


def browse(entry, kind):
    """Открывает диалог выбора пути и записывает результат в поле.

    Args:
        entry (ctk.CTkEntry): Поле, куда попадёт выбранный путь.
        kind (str): Вид диалога: "open", "save" или "folder".
    """
    path = BROWSE[kind]()
    if path:
        entry.delete(0, "end")
        entry.insert(0, path)


class StegoApp(ctk.CTk):
    """Главное окно приложения с вкладками.

    Attributes:
        tabs (ctk.CTkTabview): Контейнер со всеми вкладками.
        chart_frame (ctk.CTkFrame): Рамка с графиком на вкладке пакетной
            проверки.
    """

    def __init__(self):
        """Создаёт окно и пять вкладок."""
        super().__init__()
        self.title("StegoVault")
        self.geometry("900x700")
        self.tabs = ctk.CTkTabview(self)
        self.tabs.pack(fill="both", expand=True, padx=10, pady=10)
        self.build_tab("Скрыть", h.hide_file, [
            ("Изображение-контейнер", "open"), ("Файл для скрытия", "open"),
            ("Куда сохранить результат (png)", "save"), ("Пароль", "pass")])
        self.build_tab("Извлечь", h.extract_file, [
            ("Изображение со скрытыми данными", "open"),
            ("Куда сохранить файл", "save"), ("Пароль", "pass")])
        self.build_tab("Анализ", h.analyze_image, [
            ("Путь к изображению", "open"),
            ("Путь для HTML-отчёта (необязательно)", "save"),
            ("Оригинал для тепловой карты (необязательно)", "open")])
        self.build_tab("Метаданные", h.clean_metadata, [
            ("Исходное изображение", "open"),
            ("Куда сохранить без метаданных", "save")])
        batch = self.build_tab("Пакетная проверка", self.batch_action, [
            ("Папка с изображениями", "folder"),
            ("Порог от 0 до 1 (по умолчанию 0.1)", "text")])
        self.chart_frame = ctk.CTkFrame(batch)
        self.chart_frame.pack(fill="both", expand=True, padx=10, pady=5)

    def build_tab(self, name, action, fields):
        """Создаёт вкладку: поля ввода, кнопку запуска и метку результата.

        Args:
            name (str): Название вкладки и текст кнопки.
            action (callable): Функция, получающая значения полей по порядку.
            fields (list[tuple]): Пары (подсказка, вид поля), где вид это
                "open", "save", "folder", "pass" или "text".

        Returns:
            ctk.CTkFrame: Созданная вкладка.
        """
        tab = self.tabs.add(name)
        entries = []
        for placeholder, kind in fields:
            row = ctk.CTkFrame(tab)
            row.pack(fill="x", padx=10, pady=6)
            entry = ctk.CTkEntry(row, placeholder_text=placeholder,
                                 show="*" if kind == "pass" else "")
            entry.pack(side="left", fill="x", expand=True, padx=5)
            if kind in BROWSE:
                ctk.CTkButton(row, text="Обзор", width=90,
                              command=lambda e=entry, k=kind: browse(e, k)
                              ).pack(side="left", padx=5)
            entries.append(entry)
        result = ctk.CTkLabel(tab, text="", wraplength=700)
        ctk.CTkButton(tab, text=name, command=lambda: self.run_and_show(
            result, action, [e.get() for e in entries])).pack(pady=10)
        result.pack(pady=10)
        return tab

    def run_and_show(self, label, action, values):
        """Выполняет действие и показывает результат или ошибку.

        Args:
            label (ctk.CTkLabel): Метка для сообщения.
            action (callable): Выполняемая функция.
            values (list[str]): Её аргументы.
        """
        try:
            label.configure(text=action(*values), text_color="white")
        except h.ERRORS as err:
            label.configure(text=f"Ошибка: {err}", text_color=ERROR_COLOR)

    def batch_action(self, folder, threshold_text):
        """Проверяет папку и рисует столбчатую диаграмму заполнения.

        Args:
            folder (str): Путь к папке с изображениями.
            threshold_text (str): Текст порога.

        Returns:
            str: Итоги проверки для показа пользователю.

        Raises:
            NotADirectoryError: Если папки нет.
            ValueError: Если порог неверный или нет изображений.
        """
        for widget in self.chart_frame.winfo_children():
            widget.destroy()
        results, summary = h.batch_check(folder, threshold_text)
        limit = summary["threshold"]
        figure = Figure(figsize=(7, 3))
        axes = figure.add_subplot(111)
        axes.bar([r["name"] for r in results],
                 [r["fill"] * 100 for r in results],
                 color=["#ff6b6b" if r["fill"] > limit else "#4dabf7"
                        for r in results])
        axes.axhline(limit * 100, linestyle="--")
        axes.set_ylabel("Заполнение, %")
        axes.tick_params(axis="x", labelrotation=45)
        figure.tight_layout()
        canvas = FigureCanvasTkAgg(figure, master=self.chart_frame)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="both", expand=True)
        return h.format_summary(summary)


def main():
    """Запускает графический интерфейс."""
    ctk.set_appearance_mode("dark")
    StegoApp().mainloop()


if __name__ == "__main__":
    main()