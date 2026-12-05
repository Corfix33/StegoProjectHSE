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
IMAGE_TYPES = [("Изображения", ".png .bmp .jpg .jpeg")]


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


class StegoApp(ctk.CTk):
    """Главное окно приложения с вкладками."""

    def __init__(self):
        """Создаёт окно и все вкладки."""
        super().__init__()
        self.title("StegoVault")
        self.geometry("900x600")

        self.tabs = ctk.CTkTabview(self)
        self.tabs.pack(fill="both", expand=True, padx=10, pady=10)

        self.build_hide_tab(self.tabs.add(TAB_HIDE))
        self.build_extract_tab(self.tabs.add(TAB_EXTRACT))
        self.build_analyze_tab(self.tabs.add(TAB_ANALYZE))
        ctk.CTkLabel(self.tabs.add(TAB_BATCH),
                     text="Скоро будет готово").pack(pady=20)

    def add_path_row(self, parent, placeholder, types=None, save=False):
        """Добавляет строку: поле пути и кнопку выбора файла.

        Args:
            parent (ctk.CTkFrame): Вкладка, куда добавляется строка.
            placeholder (str): Подсказка в пустом поле.
            types (list | None): Типы файлов для диалога; None, если любые.
            save (bool): True для диалога сохранения, False для открытия.

        Returns:
            ctk.CTkEntry: Поле, из которого потом читается путь.
        """
        row = ctk.CTkFrame(parent)
        row.pack(fill="x", padx=10, pady=6)
        entry = ctk.CTkEntry(row, placeholder_text=placeholder)
        entry.pack(side="left", fill="x", expand=True, padx=5)

        def choose():
            options = {"filetypes": types} if types else {}
            if save:
                path = filedialog.asksaveasfilename(**options)
            else:
                path = filedialog.askopenfilename(**options)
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
        entry = ctk.CTkEntry(parent, placeholder_text="Пароль", show="●")
        entry.pack(fill="x", padx=15, pady=6)
        return entry

    def run_and_show(self, label, action):
        """Выполняет действие и показывает результат или ошибку.

        Args:
            label (ctk.CTkLabel): Метка, где показывается сообщение.
            action (callable): Функция без аргументов, возвращающая текст.
        """
        try:
            text = action()
            label.configure(text=text, text_color="white")
        except (CliError, ValueError, OSError) as err:
            label.configure(text=f"Ошибка: {err}", text_color=ERROR_COLOR)

    def build_hide_tab(self, tab):
        """Строит вкладку скрытия файла в изображении.

        Args:
            tab (ctk.CTkFrame): Вкладка, в которую добавляются элементы.
        """
        cover = self.add_path_row(tab, "Изображение-контейнер", IMAGE_TYPES)
        secret = self.add_path_row(tab, "Файл для скрытия")
        output = self.add_path_row(
            tab, "Куда сохранить результат (png)", IMAGE_TYPES, save=True)
        password = self.add_password_row(tab)
        result = ctk.CTkLabel(tab, text="", wraplength=700)

        def on_click():
            self.run_and_show(result, lambda: run_hide(
                cover.get(), secret.get(), output.get(), password.get()))

        ctk.CTkButton(tab, text="Скрыть", command=on_click).pack(pady=10)
        result.pack(pady=10)

    def build_extract_tab(self, tab):
        """Строит вкладку извлечения файла из изображения.

        Args:
            tab (ctk.CTkFrame): Вкладка, в которую добавляются элементы.
        """
        stego = self.add_path_row(
            tab, "Изображение со скрытыми данными", IMAGE_TYPES)
        output = self.add_path_row(
            tab, "Куда сохранить извлечённый файл", save=True)
        password = self.add_password_row(tab)
        result = ctk.CTkLabel(tab, text="", wraplength=700)

        def on_click():
            self.run_and_show(result, lambda: run_extract(
                stego.get(), output.get(), password.get()))

        ctk.CTkButton(tab, text="Извлечь", command=on_click).pack(pady=10)
        result.pack(pady=10)

    def build_analyze_tab(self, tab):
        """Строит вкладку анализа изображения.

        Args:
            tab (ctk.CTkFrame): Вкладка, в которую добавляются элементы.
        """
        image = self.add_path_row(tab, "Путь к изображению", IMAGE_TYPES)
        result = ctk.CTkLabel(tab, text="", wraplength=700)

        def on_click():
            self.run_and_show(result, lambda: run_analysis(image.get()))

        ctk.CTkButton(tab, text="Анализировать",
                      command=on_click).pack(pady=10)
        result.pack(pady=10)


def main():
    """Запускает графический интерфейс."""
    ctk.set_appearance_mode("dark")
    app = StegoApp()
    app.mainloop()


if __name__ == "__main__":
    main()

