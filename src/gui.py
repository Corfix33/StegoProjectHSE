"""Графический интерфейс StegoVault на CustomTkinter."""
from pathlib import Path
from tkinter import filedialog

import customtkinter as ctk

from main import CliError, load_function
from src import gui_helpers as helpers

TAB_HIDE = "Скрыть"
TAB_EXTRACT = "Извлечь"
TAB_ANALYZE = "Анализ"
TAB_BATCH = "Пакетная проверка"
ERROR_COLOR = "#ff6b6b"
IMAGE_TYPES = [("Изображения", "*.png *.bmp *.jpg *.jpeg")]
ALL_TYPES = [("Все файлы", "*.*")]
DEFAULT_THRESHOLD = 0.1
THRESHOLD_ERROR = "Порог должен быть числом от 0 до 1"
CHART_BG = "#2b2b2b"


def run_analysis(path_str):
    """Анализирует изображение и возвращает текст результата.

    Args:
        path_str (str): Путь к изображению.

    Returns:
        str: Строка с процентом заполнения.

    Raises:
        ValueError: Если путь пустой или формат не поддерживается.
        FileNotFoundError: Если файл не найден.
        CliError: Если модуль анализа ещё не реализован.
    """
    image = helpers.validate_image_path(path_str)
    rs_analysis = load_function("analyzer", "rs_analysis")
    fill = rs_analysis(str(image))
    return f"{image.name}: заполнено {helpers.format_percent(fill)}"


def run_hide(cover_str, secret_str, output_str, password):
    """Шифрует файл и прячет его в изображение.

    Args:
        cover_str (str): Путь к изображению-контейнеру.
        secret_str (str): Путь к файлу, который нужно спрятать.
        output_str (str): Путь для сохранения результата.
        password (str): Пароль для шифрования.

    Returns:
        str: Сообщение об успехе.

    Raises:
        ValueError: Если пароль короткий или не указан путь результата.
        FileNotFoundError: Если файл или изображение не найдены.
        CliError: Если нужные модули ещё не реализованы.
    """
    cover = helpers.validate_image_path(cover_str)
    secret = Path(secret_str.strip())
    if not secret.is_file():
        raise FileNotFoundError(f"Файл не найден: {secret.as_posix()}")
    if not output_str.strip():
        raise ValueError("Путь для результата не указан")
    password = helpers.validate_password(password)
    encrypt = load_function("crypto", "encrypt_data")
    hide = load_function("stego_codec", "hide")
    hide(str(cover), encrypt(secret.read_bytes(), password), output_str)
    return f"Готово: {output_str}"


def run_extract(stego_str, output_str, password):
    """Извлекает и расшифровывает файл из изображения.

    Args:
        stego_str (str): Путь к изображению со скрытыми данными.
        output_str (str): Путь для сохранения извлечённого файла.
        password (str): Пароль для расшифровки.

    Returns:
        str: Сообщение с размером извлечённых данных.

    Raises:
        ValueError: Если пароль короткий или не указан путь результата.
        FileNotFoundError: Если изображение не найдено.
        CliError: Если нужные модули ещё не реализованы.
    """
    stego = helpers.validate_image_path(stego_str)
    if not output_str.strip():
        raise ValueError("Путь для результата не указан")
    password = helpers.validate_password(password)
    extract = load_function("stego_codec", "extract")
    decrypt = load_function("crypto", "decrypt_data")
    data = decrypt(extract(str(stego)), password)
    Path(output_str).write_bytes(data)
    return f"Извлечено {helpers.format_size(len(data))}: {output_str}"


def parse_threshold(text):
    """Переводит текст порога в число.

    Args:
        text (str): Введённый порог. Пустая строка означает порог по умолчанию.

    Returns:
        float: Порог от 0 до 1.

    Raises:
        ValueError: Если это не число или оно вне диапазона от 0 до 1.
    """
    text = text.strip().replace(",", ".")
    if not text:
        return DEFAULT_THRESHOLD
    try:
        value = float(text)
    except ValueError as err:
        raise ValueError(THRESHOLD_ERROR) from err
    if not 0 <= value <= 1:
        raise ValueError(THRESHOLD_ERROR)
    return value


def format_batch_summary(summary):
    """Собирает текст итогов пакетной проверки.

    Args:
        summary (dict): Результат helpers.aggregate_batch_results.

    Returns:
        str: Многострочный текст для показа пользователю.
    """
    text = (f"Проверено файлов: {summary['total']}\n"
            f"Подозрительных: {summary['suspicious']}\n"
            f"Среднее заполнение: "
            f"{helpers.format_percent(summary['average_fill'])}")
    if summary["suspicious_names"]:
        text += "\nПодозрительные: " + ", ".join(summary["suspicious_names"])
    return text


def run_batch(folder_str, threshold_str=""):
    """Анализирует все изображения в папке.

    Args:
        folder_str (str): Путь к папке с изображениями.
        threshold_str (str): Порог заполнения (пусто = по умолчанию).

    Returns:
        tuple: (results, summary, threshold), где results это список
            словарей {"name", "fill"}, summary это итоги агрегации.

    Raises:
        NotADirectoryError: Если папка не найдена.
        ValueError: Если в папке нет изображений или порог неверный.
        CliError: Если модуль анализа ещё не реализован.
    """
    images = helpers.collect_images(folder_str)
    if not images:
        raise ValueError("В папке нет изображений")
    threshold = parse_threshold(threshold_str)
    rs_analysis = load_function("analyzer", "rs_analysis")
    results = [{"name": p.name, "fill": rs_analysis(str(p))}
               for p in images]
    summary = helpers.aggregate_batch_results(results, threshold)
    return results, summary, threshold


class StegoApp(ctk.CTk):
    """Главное окно приложения с вкладками."""

    def __init__(self):
        """Создаёт окно и все вкладки."""
        super().__init__()
        self.title("StegoVault")
        self.geometry("900x700")

        self.tabs = ctk.CTkTabview(self)
        self.tabs.pack(fill="both", expand=True, padx=10, pady=10)

        self.build_hide_tab(self.tabs.add(TAB_HIDE))
        self.build_extract_tab(self.tabs.add(TAB_EXTRACT))
        self.build_analyze_tab(self.tabs.add(TAB_ANALYZE))
        self.build_batch_tab(self.tabs.add(TAB_BATCH))

    def add_path_row(self, parent, placeholder, types, save=False,
                     folder=False):
        """Добавляет строку: поле пути и кнопку выбора файла или папки.

        Args:
            parent (ctk.CTkFrame): Вкладка, куда добавляется строка.
            placeholder (str): Подсказка в пустом поле.
            types (list): Типы файлов для диалога выбора.
            save (bool): True для диалога сохранения, False для открытия.
            folder (bool): True для выбора папки вместо файла.

        Returns:
            ctk.CTkEntry: Поле, из которого потом читается путь.
        """
        row = ctk.CTkFrame(parent)
        row.pack(fill="x", padx=10, pady=6)
        entry = ctk.CTkEntry(row, placeholder_text=placeholder)
        entry.pack(side="left", fill="x", expand=True, padx=5)

        def choose():
            if folder:
                path = filedialog.askdirectory()
            elif save:
                path = filedialog.asksaveasfilename(filetypes=types)
            else:
                path = filedialog.askopenfilename(filetypes=types)
            if path:
                entry.delete(0, "end")
                entry.insert(0, path)

        ctk.CTkButton(row, text="Обзор", width=90,
                      command=choose).pack(side="left", padx=5)
        return entry

    def add_password_row(self, parent):
        """Добавляет поле пароля, символы в нём скрыты.

        Args:
            parent (ctk.CTkFrame): Вкладка, куда добавляется поле.

        Returns:
            ctk.CTkEntry: Поле пароля.
        """
        entry = ctk.CTkEntry(parent, placeholder_text="Пароль", show="*")
        entry.pack(fill="x", padx=15, pady=6)
        return entry

    def run_and_show(self, label, action, *args):
        """Выполняет действие и показывает результат или ошибку.

        Args:
            label (ctk.CTkLabel): Метка, где показывается сообщение.
            action (callable): Функция, которую нужно выполнить.
            *args: Аргументы для этой функции.
        """
        try:
            label.configure(text=action(*args), text_color="white")
        except (CliError, ValueError, OSError) as err:
            label.configure(text=f"Ошибка: {err}", text_color=ERROR_COLOR)

    def build_hide_tab(self, tab):
        """Строит вкладку скрытия файла в изображении.

        Args:
            tab (ctk.CTkFrame): Вкладка, в которую добавляются элементы.
        """
        cover = self.add_path_row(tab, "Изображение-контейнер", IMAGE_TYPES)
        secret = self.add_path_row(tab, "Файл для скрытия", ALL_TYPES)
        output = self.add_path_row(
            tab, "Куда сохранить результат (png)", IMAGE_TYPES, save=True)
        password = self.add_password_row(tab)
        result = ctk.CTkLabel(tab, text="", wraplength=700)
        ctk.CTkButton(
            tab, text="Скрыть",
            command=lambda: self.run_and_show(
                result, run_hide, cover.get(), secret.get(),
                output.get(), password.get())).pack(pady=10)
        result.pack(pady=10)

    def build_extract_tab(self, tab):
        """Строит вкладку извлечения файла из изображения.

        Args:
            tab (ctk.CTkFrame): Вкладка, в которую добавляются элементы.
        """
        stego = self.add_path_row(tab, "Изображение со скрытыми данными",
                                  IMAGE_TYPES)
        output = self.add_path_row(
            tab, "Куда сохранить извлечённый файл", ALL_TYPES, save=True)
        password = self.add_password_row(tab)
        result = ctk.CTkLabel(tab, text="", wraplength=700)
        ctk.CTkButton(
            tab, text="Извлечь",
            command=lambda: self.run_and_show(
                result, run_extract, stego.get(), output.get(),
                password.get())).pack(pady=10)
        result.pack(pady=10)

    def build_analyze_tab(self, tab):
        """Строит вкладку анализа изображения.

        Args:
            tab (ctk.CTkFrame): Вкладка, в которую добавляются элементы.
        """
        image = self.add_path_row(tab, "Путь к изображению", IMAGE_TYPES)
        result = ctk.CTkLabel(tab, text="", wraplength=700)
        ctk.CTkButton(
            tab, text="Анализировать",
            command=lambda: self.run_and_show(
                result, run_analysis, image.get())).pack(pady=10)
        result.pack(pady=10)

    def build_batch_tab(self, tab):
        """Строит вкладку пакетной проверки папки с графиком.

        Args:
            tab (ctk.CTkFrame): Вкладка, в которую добавляются элементы.
        """
        folder = self.add_path_row(tab, "Папка с изображениями", None,
                                   folder=True)
        threshold = ctk.CTkEntry(
            tab, placeholder_text="Порог от 0 до 1 (по умолчанию 0.1)")
        threshold.pack(fill="x", padx=15, pady=6)
        self.batch_result = ctk.CTkLabel(tab, text="", wraplength=700)
        self.chart_frame = ctk.CTkFrame(tab)
        ctk.CTkButton(
            tab, text="Проверить папку",
            command=lambda: self.on_batch(
                folder.get(), threshold.get())).pack(pady=10)
        self.batch_result.pack(pady=5)
        self.chart_frame.pack(fill="both", expand=True, padx=10, pady=5)

    def on_batch(self, folder_str, threshold_str):
        """Запускает пакетную проверку, показывает итоги и график.

        Args:
            folder_str (str): Путь к папке.
            threshold_str (str): Текст порога.
        """
        self.clear_chart()
        try:
            results, summary, threshold = run_batch(
                folder_str, threshold_str)
        except (CliError, ValueError, OSError) as err:
            self.batch_result.configure(
                text=f"Ошибка: {err}", text_color=ERROR_COLOR)
            return
        self.batch_result.configure(
            text=format_batch_summary(summary), text_color="white")
        self.draw_chart(results, threshold)

    def clear_chart(self):
        """Удаляет старый график из рамки."""
        for widget in self.chart_frame.winfo_children():
            widget.destroy()

    def draw_chart(self, results, threshold):
        """Рисует столбчатую диаграмму заполнения по файлам.

        Args:
            results (list[dict]): Элементы вида {"name", "fill"}.
            threshold (float): Порог, рисуется горизонтальной линией.
        """
        try:
            from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
            from matplotlib.figure import Figure
        except ImportError:
            ctk.CTkLabel(self.chart_frame,
                         text="Для графика установите matplotlib").pack()
            return
        figure = Figure(figsize=(7, 3), facecolor=CHART_BG)
        axes = figure.add_subplot(111, facecolor=CHART_BG)
        names = [r["name"] for r in results]
        fills = [r["fill"] * 100 for r in results]
        colors = ["#ff6b6b" if r["fill"] > threshold else "#4dabf7"
                  for r in results]
        axes.bar(names, fills, color=colors)
        axes.axhline(threshold * 100, color="white", linestyle="--")
        axes.set_ylabel("Заполнение, %", color="white")
        axes.tick_params(colors="white", labelrotation=45)
        figure.tight_layout()
        canvas = FigureCanvasTkAgg(figure, master=self.chart_frame)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="both", expand=True)


def main():
    """Запускает графический интерфейс."""
    ctk.set_appearance_mode("dark")
    app = StegoApp()
    app.mainloop()


if __name__ == "__main__":
    main()
