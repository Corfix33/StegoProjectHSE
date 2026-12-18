"""Общая логика CLI и GUI: проверки, форматирование и операции над файлами."""
import importlib
from pathlib import Path

IMAGE_EXTENSIONS = {".png", ".bmp", ".jpg", ".jpeg"}
MIN_PASSWORD_LENGTH = 8
DEFAULT_THRESHOLD = 0.1
THRESHOLD_ERROR = "Порог должен быть числом от 0 до 1"


class CliError(Exception):
    """Нужная функция другого модуля проекта ещё не реализована."""


ERRORS = (CliError, ValueError, OSError)


def load_function(module_name, func_name):
    """Находит функцию в модуле пакета src.

    Args:
        module_name (str): Имя модуля внутри пакета src.
        func_name (str): Имя функции в этом модуле.

    Returns:
        callable: Найденная функция.

    Raises:
        CliError: Если модуль или функция ещё не реализованы.
    """
    try:
        module = importlib.import_module(f"src.{module_name}")
        return getattr(module, func_name)
    except (ImportError, AttributeError) as err:
        raise CliError(f"{module_name}.{func_name} не реализована") from err


def validate_file(path_str, extensions=None):
    """Проверяет, что путь указывает на существующий файл.

    Args:
        path_str (str): Путь, введённый пользователем.
        extensions (set[str] | None): Допустимые расширения или None.

    Returns:
        pathlib.Path: Проверенный путь.

    Raises:
        FileNotFoundError: Если файла нет.
        ValueError: Если расширение не входит в extensions.
    """
    path = Path(path_str.strip())
    if not path.is_file():
        raise FileNotFoundError(f"Файл не найден: {path.as_posix()}")
    if extensions and path.suffix.lower() not in extensions:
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
        raise ValueError(f"Пароль короче {MIN_PASSWORD_LENGTH} символов")
    return password


def validate_output(path_str):
    """Проверяет, что путь для результата не пустой.

    Args:
        path_str (str): Путь, введённый пользователем.

    Returns:
        str: Путь без пробелов по краям.

    Raises:
        ValueError: Если путь пустой.
    """
    if not path_str.strip():
        raise ValueError("Путь для результата не указан")
    return path_str.strip()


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


def parse_threshold(text):
    """Переводит текст порога в число.

    Args:
        text (str): Порог; пустая строка означает DEFAULT_THRESHOLD.

    Returns:
        float: Порог от 0 до 1.

    Raises:
        ValueError: Если это не число или оно вне диапазона от 0 до 1.
    """
    text = text.strip().replace(",", ".")
    try:
        value = float(text) if text else DEFAULT_THRESHOLD
    except ValueError as err:
        raise ValueError(THRESHOLD_ERROR) from err
    if not 0 <= value <= 1:
        raise ValueError(THRESHOLD_ERROR)
    return value


def collect_images(folder_str):
    """Собирает изображения из папки.

    Args:
        folder_str (str): Путь к папке.

    Returns:
        list[pathlib.Path]: Отсортированный список изображений.

    Raises:
        NotADirectoryError: Если папки не существует.
    """
    folder = Path(folder_str.strip())
    if not folder.is_dir():
        raise NotADirectoryError(f"Папка не найдена: {folder.as_posix()}")
    return sorted(p for p in folder.iterdir()
                  if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS)


def aggregate_batch_results(results, threshold=DEFAULT_THRESHOLD):
    """Подводит итоги пакетной проверки.

    Args:
        results (list[dict]): Элементы вида {"name": str, "fill": float}.
        threshold (float): Порог, выше которого файл подозрителен.

    Returns:
        dict: Ключи total, suspicious, average_fill, suspicious_names,
            threshold.

    Raises:
        ValueError: Если список результатов пуст.
    """
    if not results:
        raise ValueError("Нет изображений для проверки")
    names = [r["name"] for r in results if r["fill"] > threshold]
    return {"total": len(results), "suspicious": len(names),
            "average_fill": sum(r["fill"] for r in results) / len(results),
            "suspicious_names": names, "threshold": threshold}


def format_summary(summary):
    """Собирает текст итогов пакетной проверки.

    Args:
        summary (dict): Результат aggregate_batch_results.

    Returns:
        str: Многострочный текст для пользователя.
    """
    lines = [f"Проверено: {summary['total']}",
             f"Подозрительных: {summary['suspicious']}",
             "Среднее заполнение: "
             + format_percent(summary["average_fill"])]
    return "\n".join(lines + [f"  - {n}" for n in summary["suspicious_names"]])


def hide_file(cover, secret, output, password):
    """Шифрует файл и прячет его в изображение.

    Args:
        cover (str): Путь к изображению-контейнеру.
        secret (str): Путь к файлу, который нужно спрятать.
        output (str): Путь для сохранения результата.
        password (str): Пароль для шифрования.

    Returns:
        str: Сообщение об успехе.

    Raises:
        FileNotFoundError: Если изображение или файл не найдены.
        ValueError: Если пароль, формат или путь результата неверны.
        CliError: Если модули шифрования или кодека не реализованы.
    """
    cover = validate_file(cover, IMAGE_EXTENSIONS)
    secret = validate_file(secret)
    output = validate_output(output)
    password = validate_password(password)
    encrypt = load_function("crypto", "encrypt")
    hide = load_function("stego_codec", "hide")
    hide(str(cover), encrypt(secret.read_bytes(), password), output)
    return f"Готово: {output}"


def extract_file(stego, output, password):
    """Извлекает и расшифровывает файл из изображения.

    Args:
        stego (str): Путь к изображению со скрытыми данными.
        output (str): Путь для сохранения извлечённого файла.
        password (str): Пароль для расшифровки.

    Returns:
        str: Сообщение с размером извлечённых данных.

    Raises:
        FileNotFoundError: Если изображение не найдено.
        ValueError: Если пароль, формат или путь результата неверны.
        CliError: Если модули кодека или шифрования не реализованы.
    """
    stego = validate_file(stego, IMAGE_EXTENSIONS)
    output = validate_output(output)
    password = validate_password(password)
    extract = load_function("stego_codec", "extract")
    decrypt = load_function("crypto", "decrypt")
    data = decrypt(extract(str(stego)), password)
    Path(output).write_bytes(data)
    return f"Извлечено {len(data)} байт: {output}"


def analyze_image(path, report=None, orig=None):
    """Оценивает заполненность изображения скрытыми данными.

    Args:
        path (str): Путь к изображению.
        report (str | None): Путь для HTML-отчёта; None если не нужен.
        orig (str | None): Путь к оригиналу для тепловой карты; None если
            не нужен.

    Returns:
        str: Процент заполнения и, если нужно, путь к отчёту.

    Raises:
        FileNotFoundError: Если изображение или оригинал не найдены.
        ValueError: Если формат не поддерживается, не указан путь отчёта
            при заданном оригинале или размеры изображений не совпадают.
        CliError: Если модуль анализа не реализован.
    """
    image = validate_file(path, IMAGE_EXTENSIONS)
    report_path = report.strip() if report else ""
    orig_path = orig.strip() if orig else ""
    if orig_path and not report_path:
        raise ValueError("Для тепловой карты укажите путь для HTML-отчёта")
    if report_path:
        orig_str = (
            str(validate_file(orig_path, IMAGE_EXTENSIONS))
            if orig_path else None
        )
        all_analyz = load_function("analyzer", "all_analyz")
        export_html = load_function("analyzer", "export_html")
        result = all_analyz(str(image), orig_str)
        export_html(result, report_path)
        fill = result["rs"]["avg"] / 100.0
        return (f"{image.name}: заполнено {format_percent(fill)}\n"
                f"Отчёт сохранён: {report_path}")
    rs_analys = load_function("analyzer", "rs_analys")
    fill = rs_analys(str(image))["avg"] / 100.0
    return f"{image.name}: заполнено {format_percent(fill)}"


def clean_metadata(path, output):
    """Удаляет метаданные изображения и сохраняет очищенную копию.

    Args:
        path (str): Путь к исходному изображению.
        output (str): Путь для сохранения очищенного файла.

    Returns:
        str: Сообщение об успешной очистке.

    Raises:
        FileNotFoundError: Если исходный файл не найден.
        ValueError: Если формат не поддерживается или путь пустой.
        CliError: Если модуль анализа не реализован.
    """
    image = validate_file(path, IMAGE_EXTENSIONS)
    out = validate_output(output)
    load_function("analyzer", "del_md")(str(image), out)
    return f"Метаданные удалены: {out}"


def batch_check(folder, threshold_text=""):
    """Анализирует все изображения в папке.

    Args:
        folder (str): Путь к папке с изображениями.
        threshold_text (str): Порог; пустая строка означает по умолчанию.

    Returns:
        tuple: (results, summary): список {"name", "fill"} и итоги.

    Raises:
        NotADirectoryError: Если папки нет.
        ValueError: Если порог неверный или в папке нет изображений.
        CliError: Если модуль анализа не реализован.
    """
    threshold = parse_threshold(threshold_text)
    rs_analys = load_function("analyzer", "rs_analys")
    results = [{"name": p.name, "fill": rs_analys(str(p))["avg"] / 100.0}
               for p in collect_images(folder)]
    return results, aggregate_batch_results(results, threshold)