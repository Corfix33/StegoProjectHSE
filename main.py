"""Консольный интерфейс StegoVault."""
import argparse
import getpass
import importlib
import sys
from pathlib import Path

from src import gui_helpers as helpers


class CliError(Exception):
    """Ошибка работы консольного интерфейса."""


def load_function(module_name, func_name):
    """Находит функцию в модуле проекта.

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
        raise CliError(
            f"Функция {module_name}.{func_name} пока не реализована"
        ) from err


def get_password(args):
    """Берёт пароль из аргумента или спрашивает у пользователя.

    Args:
        args (argparse.Namespace): Разобранные аргументы команды.

    Returns:
        str: Проверенный пароль.

    Raises:
        ValueError: Если пароль слишком короткий.
    """
    password = args.password or getpass.getpass("Пароль: ")
    return helpers.validate_password(password)


def cmd_hide(args):
    """Шифрует файл и прячет его в изображение.

    Args:
        args (argparse.Namespace): Аргументы cover, file, output, password.

    Raises:
        FileNotFoundError: Если файл для скрытия не найден.
        CliError: Если нужные модули не реализованы.
    """
    cover = helpers.validate_image_path(args.cover)
    secret = Path(args.file)
    if not secret.is_file():
        raise FileNotFoundError(f"Файл не найден: {secret.as_posix()}")
    password = get_password(args)
    encrypt = load_function("crypto", "encrypt_data")
    hide = load_function("stego_codec", "hide")
    hide(str(cover), encrypt(secret.read_bytes(), password), args.output)
    print(f"Готово: {args.output}")


def cmd_extract(args):
    """Извлекает и расшифровывает файл из изображения.

    Args:
        args (argparse.Namespace): Аргументы stego, output, password.

    Raises:
        CliError: Если нужные модули не реализованы.
    """
    stego = helpers.validate_image_path(args.stego)
    password = get_password(args)
    extract = load_function("stego_codec", "extract")
    decrypt = load_function("crypto", "decrypt_data")
    data = decrypt(extract(str(stego)), password)
    Path(args.output).write_bytes(data)
    print(f"Извлечено {helpers.format_size(len(data))}: {args.output}")


def cmd_analyze(args):
    """Оценивает заполненность изображения скрытыми данными.

    Args:
        args (argparse.Namespace): Аргументы image и report.

    Raises:
        CliError: Если модуль анализа не реализован.
    """
    image = helpers.validate_image_path(args.image)
    rs_analysis = load_function("analyzer", "rs_analysis")
    fill = rs_analysis(str(image))
    print(f"{image.name}: заполнено {helpers.format_percent(fill)}")
    if args.report:
        export = load_function("analyzer", "export_html_report")
        export(str(image), args.report)
        print(f"Отчёт сохранён: {args.report}")


def cmd_batch(args):
    """Проверяет все изображения в папке.

    Args:
        args (argparse.Namespace): Аргументы folder и threshold.

    Raises:
        CliError: Если модуль анализа не реализован.
        ValueError: Если в папке нет изображений.
    """
    images = helpers.collect_images(args.folder)
    rs_analysis = load_function("analyzer", "rs_analysis")
    results = [{"name": p.name, "fill": rs_analysis(str(p))}
               for p in images]
    summary = helpers.aggregate_batch_results(results, args.threshold)
    print(f"Проверено: {summary['total']}")
    print(f"Подозрительных: {summary['suspicious']}")
    print(f"Среднее заполнение: "
          f"{helpers.format_percent(summary['average_fill'])}")
    for name in summary["suspicious_names"]:
        print(f"  - {name}")


def build_parser():
    """Создаёт разборщик аргументов командной строки.

    Returns:
        argparse.ArgumentParser: Готовый разборщик с командами.
    """
    parser = argparse.ArgumentParser(
        prog="main.py", description="StegoVault: стеганография и стегоанализ")
    sub = parser.add_subparsers(dest="command", required=True)

    hide = sub.add_parser("hide", help="спрятать файл в изображение")
    hide.add_argument("cover", help="изображение-контейнер")
    hide.add_argument("file", help="файл, который нужно спрятать")
    hide.add_argument("-o", "--output", required=True,
                      help="куда сохранить результат")
    hide.add_argument("-p", "--password", help="пароль (иначе спросим)")
    hide.set_defaults(func=cmd_hide)

    extract = sub.add_parser("extract", help="извлечь файл из изображения")
    extract.add_argument("stego", help="изображение со скрытыми данными")
    extract.add_argument("-o", "--output", required=True,
                         help="куда сохранить извлечённый файл")
    extract.add_argument("-p", "--password", help="пароль (иначе спросим)")
    extract.set_defaults(func=cmd_extract)

    analyze = sub.add_parser("analyze", help="проанализировать изображение")
    analyze.add_argument("image", help="изображение для анализа")
    analyze.add_argument("-r", "--report", help="путь для HTML-отчёта")
    analyze.set_defaults(func=cmd_analyze)

    batch = sub.add_parser("batch", help="проверить папку с изображениями")
    batch.add_argument("folder", help="папка с изображениями")
    batch.add_argument("-t", "--threshold", type=float, default=0.1,
                       help="порог подозрительности от 0 до 1")
    batch.set_defaults(func=cmd_batch)
    return parser


def main(argv=None):
    """Точка входа: разбирает аргументы и запускает команду.

    Args:
        argv (list[str] | None): Аргументы; по умолчанию sys.argv.

    Returns:
        int: Код возврата: 0 при успехе, 1 при ошибке.
    """
    args = build_parser().parse_args(argv)
    try:
        args.func(args)
    except (CliError, ValueError, OSError) as err:
        print(f"Ошибка: {err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
