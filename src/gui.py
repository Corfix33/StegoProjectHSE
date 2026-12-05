"""Графический интерфейс StegoVault на CustomTkinter."""
from tkinter import filedialog

import customtkinter as ctk

from src import gui_helpers as helpers

TAB_HIDE = "Скрыть"
TAB_EXTRACT = "Извлечь"
TAB_ANALYZE = "Анализ"
TAB_BATCH = "Пакетная проверка"


def run_analysis(path_str):
    """Анализирует изображение и возвращает текст результата.

    Args:
        path_str (str): Путь к изображению.

    Returns:
        str: Строка с процентом заполнения.

    Raises:
        ValueError: Если путь неверный.
        FileNotFoundError: Если файл не найден.
        RuntimeError: Если модуль анализа ещё не реализован.
    """
    image = helpers.validate_image_path(path_str)
    try:
        from src.analyzer import rs_analysis
    except ImportError as err:
        raise RuntimeError("Модуль анализа пока не реализован") from err
    fill = rs_analysis(str(image))
    return f"{image.name}: заполнено {helpers.format_percent(fill)}"


class StegoApp(ctk.CTk):
    """Главное окно приложения с вкладками."""

    def __init__(self):
        """Создаёт окно и все вкладки."""
        super().__init__()
        self.title("StegoVault")
        self.geometry("900x600")

        self.tabs = ctk.CTkTabview(self)
        self.tabs.pack(fill="both", expand=True, padx=10, pady=10)

        for name in (TAB_HIDE, TAB_EXTRACT, TAB_BATCH):
            tab = self.tabs.add(name)
            ctk.CTkLabel(tab, text=f"Вкладка: {name}").pack(pady=20)

        self.build_analyze_tab(self.tabs.add(TAB_ANALYZE))

    def build_analyze_tab(self, tab):
        """Строит содержимое вкладки анализа.

        Args:
            tab (ctk.CTkFrame): Вкладка, в которую добавляются элементы.
        """
        row = ctk.CTkFrame(tab)
        row.pack(fill="x", padx=10, pady=20)

        self.analyze_path = ctk.CTkEntry(
            row, placeholder_text="Путь к изображению")
        self.analyze_path.pack(side="left", fill="x", expand=True, padx=5)

        ctk.CTkButton(row, text="Обзор", width=90,
                      command=self.choose_image).pack(side="left", padx=5)

        ctk.CTkButton(tab, text="Анализировать",
                      command=self.on_analyze).pack(pady=10)

        self.analyze_result = ctk.CTkLabel(tab, text="", wraplength=700)
        self.analyze_result.pack(pady=20)

    def choose_image(self):
        """Открывает диалог выбора файла и вставляет путь в поле."""
        path = filedialog.askopenfilename(
            filetypes=[("Изображения", "*.png *.bmp *.jpg *.jpeg")])
        if path:
            self.analyze_path.delete(0, "end")
            self.analyze_path.insert(0, path)

    def on_analyze(self):
        """Запускает анализ и показывает результат или ошибку."""
        try:
            text = run_analysis(self.analyze_path.get())
            self.analyze_result.configure(text=text, text_color="white")
        except (ValueError, OSError, RuntimeError) as err:
            self.analyze_result.configure(
                text=f"Ошибка: {err}", text_color="#ff6b6b")


def main():
    """Запускает графический интерфейс."""
    ctk.set_appearance_mode("dark")
    app = StegoApp()
    app.mainloop()


if __name__ == "__main__":
    main()