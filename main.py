"""Консольный интерфейс StegoVault."""
import argparse
import getpass
import sys

from src import gui_helpers as h


def get_password(args):
    """Берёт пароль из аргумента или спрашивает у пользователя.

    Args:
        args (argparse.Namespace): Разобранные аргументы команды.

    Returns:
        str: Пароль (проверка длины выполняется позже, в helpers).
    """
    return args.password or getpass.getpass("Пароль: ")


def build_parser():
    """Создаёт разборщик аргументов командной строки.

    Returns:
        argparse.ArgumentParser: Разборщик с командами hide, extract,
            analyze, clean и batch.
    """
    parser = argparse.ArgumentParser(prog="main.py", description="StegoVault")
    sub = parser.add_subparsers(dest="command", required=True)

    hide = sub.add_parser("hide", help="спрятать файл в изображение")
    hide.add_argument("cover", help="изображение-контейнер")
    hide.add_argument("file", help="файл, который нужно спрятать")
    extract = sub.add_parser("extract", help="извлечь файл из изображения")
    extract.add_argument("stego", help="изображение со скрытыми данными")
    for cmd in (hide, extract):
        cmd.add_argument("-o", "--output", required=True,
                         help="путь результата")
        cmd.add_argument("-p", "--password", help="пароль (иначе спросим)")

    analyze = sub.add_parser("analyze", help="проанализировать изображение")
    analyze.add_argument("image", help="изображение для анализа")
    analyze.add_argument("-r", "--report", help="путь для HTML-отчёта")
    analyze.add_argument("--orig", help="оригинал для тепловой карты")

    clean = sub.add_parser("clean", help="удалить метаданные изображения")
    clean.add_argument("image", help="исходное изображение")
    clean.add_argument("-o", "--output", required=True,
                       help="путь для очищенного файла")

    batch = sub.add_parser("batch", help="проверить папку с изображениями")
    batch.add_argument("folder", help="папка с изображениями")
    batch.add_argument("-t", "--threshold", default="", help="порог от 0 до 1")
    return parser


def run(args):
    """Выполняет выбранную команду.

    Args:
        args (argparse.Namespace): Результат разбора командной строки.

    Returns:
        str: Текст для вывода пользователю.
    """
    if args.command == "hide":
        return h.hide_file(args.cover, args.file, args.output,
                           get_password(args))
    if args.command == "extract":
        return h.extract_file(args.stego, args.output, get_password(args))
    if args.command == "analyze":
        return h.analyze_image(args.image, args.report, args.orig)
    if args.command == "clean":
        return h.clean_metadata(args.image, args.output)
    return h.format_summary(h.batch_check(args.folder, args.threshold)[1])


def main(argv=None):
    """Точка входа: разбирает аргументы и запускает команду.

    Args:
        argv (list[str] | None): Аргументы; по умолчанию sys.argv.

    Returns:
        int: 0 при успехе, 1 при ошибке.
    """
    args = build_parser().parse_args(argv)
    try:
        print(run(args))
    except h.ERRORS as err:
        print(f"Ошибка: {err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())