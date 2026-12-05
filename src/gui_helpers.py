"""Вспомогательные функции для CLI и GUI: проверка, форматирование, агрегация."""
from pathlib import Path

IMAGE_EXTENSIONS = {".png", ".bmp", ".jpg", ".jpeg"}
MIN_PASSWORD_LENGTH = 8


def validate_image_path(path_str):
    """Проверяет путь к изображению.

    Args:
        path_str (str): Путь к файлу, введённый пользователем.

    Returns:
        pathlib.Path: Проверенный путь.

    Raises:
        ValueError: Если путь пустой или формат не поддерживается.
        FileNotFoundError: Если файл не существует.
    """
    if not path_str or not path_str.strip():
        raise ValueError("Путь к файлу не указан")
    path = Path(path_str.strip().strip('"'))
    if not path.is_file():
        raise FileNotFoundError(f"Файл не найден: {path.as_posix()}")
    if path.suffix.lower() not in IMAGE_EXTENSIONS:
        raise ValueError(f"Неподдерживаемый формат: {path.suffix}")
    return path


def validate_password(password):
    """Проверяет длину пароля.

    Args:
        password (str): Введённый пароль.

    Returns:
        str: Тот же пароль, если он подходит.

    Raises:
        ValueError: Если пароль короче MIN_PASSWORD_LENGTH.
    """
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(
            f"Пароль должен быть не короче {MIN_PASSWORD_LENGTH} символов")
    return password


def format_size(num_bytes):
    """Переводит размер в байтах в читаемую строку.

    Args:
        num_bytes (int): Размер в байтах.

    Returns:
        str: Например, "2.0 КБ".

    Raises:
        ValueError: Если размер отрицательный.
    """
    if num_bytes < 0:
        raise ValueError("Размер не может быть отрицательным")
    size = float(num_bytes)
    for unit in ("Б", "КБ", "МБ"):
        if size < 1024:
            return f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} ГБ"


def format_percent(ratio):
    """Переводит долю от 0 до 1 в строку с процентами.

    Args:
        ratio (float): Доля заполнения.

    Returns:
        str: Например, "12.5%".

    Raises:
        ValueError: Если доля вне диапазона от 0 до 1.
    """
    if not 0 <= ratio <= 1:
        raise ValueError("Доля должна быть от 0 до 1")
    return f"{ratio * 100:.1f}%"


def collect_images(folder_str):
    """Собирает изображения из папки для пакетной обработки.

    Args:
        folder_str (str): Путь к папке.

    Returns:
        list[pathlib.Path]: Отсортированный список изображений.

    Raises:
        NotADirectoryError: Если папка не существует.
    """
    folder = Path(folder_str.strip().strip('"'))
    if not folder.is_dir():
        raise NotADirectoryError(f"Папка не найдена: {folder.as_posix()}")
    return sorted(p for p in folder.iterdir()
                  if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS)


def aggregate_batch_results(results, threshold=0.1):
    """Агрегирует результаты пакетной проверки.

    Args:
        results (list[dict]): Элементы вида {"name": str, "fill": float}.
        threshold (float): Порог заполнения, выше которого файл подозрителен.

    Returns:
        dict: Ключи total, suspicious, average_fill, suspicious_names.

    Raises:
        ValueError: Если список результатов пуст.
    """
    if not results:
        raise ValueError("Нет результатов для агрегации")
    suspicious = [r["name"] for r in results if r["fill"] > threshold]
    average = sum(r["fill"] for r in results) / len(results)
    return {
        "total": len(results),
        "suspicious": len(suspicious),
        "average_fill": average,
        "suspicious_names": suspicious,
    }