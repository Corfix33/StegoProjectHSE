"""StegoVault: кодеки изображений и метрики качества."""

import math
import zlib
from pathlib import Path

from PIL import Image

from .exceptions import (
    AuthenticationError,
    ContainerError as CryptoContainerError,
)


class CodecError(ValueError):
    """Общая ошибка работы стего-кодека."""

    pass


class CapacityError(CodecError):
    """В изображении недостаточно места для данных."""

    pass


class ContainerError(CodecError):
    """Скрытый контейнер не удалось прочитать."""

    pass


def open_image_copy(source):
    """Открывает изображение и возвращает копию в RGB или RGBA.

    Args:
        source: Путь к изображению или объект PIL.Image.Image.

    Returns:
        PIL.Image.Image: Независимая копия изображения.

    Raises:
        OSError: Если изображение не удаётся открыть или обработать.
        TypeError: Если передан неподдерживаемый тип источника.
    """
    if isinstance(source, Image.Image):
        image = source
    else:
        with Image.open(source) as file:
            image = file.copy()
    if "A" in image.getbands() or "transparency" in image.info:
        return image.convert("RGBA")
    return image.convert("RGB")


def build_bits_with_header(payload):
    """Преобразует байты файла и восьмибайтовый заголовок в биты.

    Args:
        payload (bytes): Подготовленные данные для записи.

    Returns:
        str: Длина, CRC32 длины и данные в виде нулей и единиц.

    Raises:
        TypeError: Если payload не является объектом bytes.
        OverflowError: Если длина не помещается в четыре байта.
    """
    if not isinstance(payload, bytes):
        raise TypeError("Нужны байты файла")
    size = len(payload)
    length = size.to_bytes(4, "big")
    check = zlib.crc32(length)
    header = length + check.to_bytes(4, "big")
    bits = ""
    for number in header + payload:
        bits += bin(number)[2:].zfill(8)
    return bits


def read_total_bit_count(bits):
    """Проверяет CRC32 длины и определяет общий размер записи.

    Args:
        bits (str): Строка битов с 64-битным заголовком.

    Returns:
        int: Количество битов заголовка и полезных данных.

    Raises:
        ContainerError: Если проверка CRC32 длины не прошла.
        ValueError: Если заголовок нельзя разобрать как двоичные числа.
    """
    size = int(bits[:32], 2)
    check = int(bits[32:64], 2)
    if zlib.crc32(size.to_bytes(4, "big")) != check:
        raise ContainerError("Заголовок не найден или испорчен")
    return 64 + size * 8


def decode_payload_bits(bits):
    """Восстанавливает байты файла из битов после заголовка.

    Args:
        bits (str): Строка с заголовком и битами полезных данных.

    Returns:
        bytes: Извлечённые данные.

    Raises:
        ValueError: Если фрагмент не является двоичным числом.
    """
    numbers = []
    for i in range(64, len(bits), 8):
        number = int(bits[i:i + 8], 2)
        numbers.append(number)
    return bytes(numbers)


def build_brightness_map(image):
    """Вычисляет яркость без учёта двух младших битов RGB.

    Args:
        image (PIL.Image.Image): Изображение в RGB или RGBA.

    Returns:
        list: Двумерная карта целочисленной яркости.

    Raises:
        OSError: Если не удаётся загрузить пиксели изображения.
    """
    pixels = image.load()
    gray = []
    for y in range(image.height):
        row = []
        for x in range(image.width):
            r, g, b = pixels[x, y][:3]
            r = r // 4 * 4
            g = g // 4 * 4
            b = b // 4 * 4
            value = (77 * r + 150 * g + 29 * b) // 256
            row.append(value)
        gray.append(row)
    return gray


def choose_bits_per_channel(gray, x, y):
    """Определяет глубину записи по перепаду яркости Собеля.

    Args:
        gray (list): Двумерная карта яркости.
        x (int): Горизонтальная координата пикселя.
        y (int): Вертикальная координата пикселя.

    Returns:
        int: Число битов на канал, 1 или 2.

    Raises:
        IndexError: Если карта пуста или координаты выходят за её
            границы.
    """
    left = max(0, x - 1)
    right = min(len(gray[0]) - 1, x + 1)
    top = max(0, y - 1)
    bottom = min(len(gray) - 1, y + 1)
    # Начало формулы стандартного оператора Собеля (маски 3 на 3).
    # Справка: https://homepages.inf.ed.ac.uk/rbf/HIPR2/sobel.htm
    # Реализация на Python и выбор порога относятся к этому проекту.
    a = gray[top][left] + 2 * gray[y][left] + gray[bottom][left]
    b = gray[top][right] + 2 * gray[y][right] + gray[bottom][right]
    c = gray[top][left] + 2 * gray[top][x] + gray[top][right]
    d = gray[bottom][left] + 2 * gray[bottom][x] + gray[bottom][right]
    gx = b - a
    gy = d - c
    # Конец формулы оператора Собеля.
    if gx ** 2 + gy ** 2 >= 96 ** 2:
        return 2
    return 1


def get_pixel_indices(image, slot):
    """Выбирает номера пикселей для одного из режимов записи.

    Args:
        image (PIL.Image.Image): Изображение-контейнер.
        slot (int or None): 0 для чётных, 1 для нечётных; None для всех.

    Returns:
        range: Последовательность номеров пикселей.

    Raises:
        CodecError: Если номер слота не равен 0, 1 или None.
    """
    count = image.width * image.height
    if slot is None:
        return range(count)
    if slot == 0:
        return range(0, count, 2)
    if slot == 1:
        return range(1, count, 2)
    raise CodecError("Номер слота должен быть 0 или 1")


def lsb_capacity_bytes(source, *, slot=None):
    """Вычисляет количество доступных байтов без заголовка LSB.

    Args:
        source: Путь к изображению или объект PIL.Image.Image.
        slot (int or None): Номер слота или None для всех пикселей.

    Returns:
        int: Вместимость полезных данных в байтах.

    Raises:
        CodecError: Если указан неправильный номер слота.
        OSError: Если изображение не удаётся прочитать.
    """
    image = open_image_copy(source)
    gray = build_brightness_map(image)
    total = 0
    for i in get_pixel_indices(image, slot):
        x = i % image.width
        y = i // image.width
        total += 3 * choose_bits_per_channel(gray, x, y)
    return max(0, total // 8 - 8)


def hide_data_lsb(source, payload, *, slot=None):
    """Встраивает данные адаптивным LSB в копию изображения.

    Args:
        source: Путь к изображению или объект PIL.Image.Image.
        payload (bytes): Подготовленные данные для записи.
        slot (int or None): Номер слота или None для всех пикселей.

    Returns:
        PIL.Image.Image: Копия изображения со скрытыми данными.

    Raises:
        CapacityError: Если данные с заголовком не помещаются.
        CodecError: Если указан неправильный номер слота.
        TypeError: Если payload не является объектом bytes.
        OverflowError: Если длина не помещается в заголовок.
        OSError: Если изображение не удаётся прочитать.
    """
    image = open_image_copy(source)
    pixels = image.load()
    gray = build_brightness_map(image)
    bits = build_bits_with_header(payload)
    pos = 0
    for i in get_pixel_indices(image, slot):
        x = i % image.width
        y = i // image.width
        colors = list(pixels[x, y])
        for k in range(choose_bits_per_channel(gray, x, y)):
            weight = 2 ** k
            for channel in range(3):
                old = colors[channel] // weight % 2
                new = int(bits[pos])
                colors[channel] += (new - old) * weight
                pos += 1
                if pos == len(bits):
                    pixels[x, y] = tuple(colors)
                    return image
        pixels[x, y] = tuple(colors)
    raise CapacityError("Данные не помещаются в картинку")


def read_data_lsb(source, *, slot=None):
    """Извлекает данные, записанные адаптивным LSB.

    Args:
        source: Путь к изображению или объект PIL.Image.Image.
        slot (int or None): Номер слота или None для всех пикселей.

    Returns:
        bytes: Прочитанные полезные данные.

    Raises:
        ContainerError: Если заголовок неверен или данных не хватает.
        CodecError: Если указан неправильный номер слота.
        OSError: Если изображение не удаётся прочитать.
    """
    image = open_image_copy(source)
    pixels = image.load()
    gray = build_brightness_map(image)
    bits = ""
    need = 64
    for i in get_pixel_indices(image, slot):
        x = i % image.width
        y = i // image.width
        colors = pixels[x, y]
        for k in range(choose_bits_per_channel(gray, x, y)):
            weight = 2 ** k
            for channel in range(3):
                bit = colors[channel] // weight % 2
                bits += str(bit)
                if len(bits) == 64:
                    need = read_total_bit_count(bits)
                if len(bits) == need:
                    return decode_payload_bits(bits)
    raise ContainerError("Недостаточно данных для чтения")


def hide_two_files(source, first, password1, second, password2, *, encrypt):
    """Шифрует два файла и помещает их в независимые слоты.

    Args:
        source: Путь к изображению или объект PIL.Image.Image.
        first (bytes): Данные первого файла.
        password1 (str): Пароль первого файла.
        second (bytes): Данные второго файла.
        password2 (str): Пароль второго файла.
        encrypt (callable): Функция шифрования данных с паролем.

    Returns:
        PIL.Image.Image: Копия изображения с двумя контейнерами.

    Raises:
        CodecError: Если пароли пустые или совпадают.
        CapacityError: Если один из контейнеров не помещается.
        OSError: Если изображение не удаётся прочитать.
        TypeError: Если функция шифрования вернула не bytes.

    Исключения, возникшие внутри encrypt, передаются вызывающему коду.
    """
    if not password1 or not password2 or password1 == password2:
        raise CodecError("Нужны два разных непустых пароля")
    data1 = encrypt(first, password1)
    data2 = encrypt(second, password2)
    image = hide_data_lsb(source, data1, slot=0)
    image = hide_data_lsb(image, data2, slot=1)
    return image


def read_file_by_password(source, password, *, decrypt):
    """Пробует расшифровать оба слота указанным паролем.

    Args:
        source: Путь к изображению или объект PIL.Image.Image.
        password (str): Пароль для поиска подходящего файла.
        decrypt (callable): Функция расшифровки данных с паролем.

    Returns:
        bytes: Данные первого успешно расшифрованного контейнера.

    Raises:
        ContainerError: Если оба слота не открываются этим паролем.
        OSError: Если изображение не удаётся прочитать.

    Необработанные исключения decrypt передаются вызывающему коду.
    """
    for slot in range(2):
        try:
            packet = read_data_lsb(source, slot=slot)
        except ContainerError:
            continue
        try:
            data = decrypt(packet, password)
        except (AuthenticationError, CryptoContainerError):
            continue
        if data is not None:
            return data
    raise ContainerError("Пароль не подошёл или данные повреждены")


def calculate_dct_weight(position, frequency):
    """Вычисляет вес координаты для ненулевой частоты DCT-II.

    Args:
        position (int): Координата внутри блока, от 0 до 7.
        frequency (int): Индекс ненулевой частоты DCT.

    Returns:
        float: Значение косинусного веса.

    Raises:
        TypeError: Если координата или частота не являются числами.
    """
    # Начало формулы ортонормированной DCT-II, N = 8, k > 0.
    # Справка: https://docs.scipy.org/doc/scipy/tutorial/fft.html
    angle = math.pi * (2 * position + 1) * frequency / 16
    return math.cos(angle) / 2
    # Конец формулы DCT-II.


def build_dct_weights():
    """Строит таблицу весов разности коэффициентов DCT.

    Args:
        Нет параметров.

    Returns:
        list: Матрица 8 на 8 для разности DCT[2, 3] и DCT[3, 2].

    Raises:
        Нет ожидаемых исключений при обычном вызове.
    """
    weights = []
    for y in range(8):
        row = []
        for x in range(8):
            first = calculate_dct_weight(y, 2) * calculate_dct_weight(x, 3)
            second = calculate_dct_weight(y, 3) * calculate_dct_weight(x, 2)
            row.append(first - second)
        weights.append(row)
    return weights


def compare_dct_coefficients(pixels, x0, y0, weights):
    """Вычисляет разность двух коэффициентов DCT синего канала.

    Args:
        pixels: Таблица доступа к цветам RGB или RGBA.
        x0 (int): Координата левого края блока.
        y0 (int): Координата верхнего края блока.
        weights (list): Матрица весов размером 8 на 8.

    Returns:
        float: Разность коэффициентов DCT[2, 3] и DCT[3, 2].

    Raises:
        IndexError: Если обращение выходит за границы блока или весов.
    """
    total = 0
    for y in range(8):
        for x in range(8):
            blue = pixels[x0 + x, y0 + y][2]
            total += blue * weights[y][x]
    return total


def write_bit_to_dct_block(pixels, x0, y0, weights, bit):
    """Изменяет синий канал блока так, чтобы записать один бит.

    Args:
        pixels: Таблица доступа к цветам RGB или RGBA.
        x0 (int): Координата левого края блока.
        y0 (int): Координата верхнего края блока.
        weights (list): Матрица весов размером 8 на 8.
        bit (str): Символ "0" или "1".

    Returns:
        None: Пиксели блока изменяются на месте.

    Raises:
        CodecError: Если за четыре попытки бит записать не удалось.
        IndexError: Если обращение выходит за границы блока или весов.
    """
    if bit == "1":
        target = 18
    else:
        target = -18
    for attempt in range(4):
        current = compare_dct_coefficients(pixels, x0, y0, weights)
        if (
            (target == 18 and current >= 18)
            or (target == -18 and current <= -18)
        ):
            return
        change = (target - current) / 2
        for y in range(8):
            for x in range(8):
                colors = list(pixels[x0 + x, y0 + y])
                blue = round(colors[2] + change * weights[y][x])
                colors[2] = max(0, min(255, blue))
                pixels[x0 + x, y0 + y] = tuple(colors)
        if compare_dct_coefficients(pixels, x0, y0, weights) * target > 0:
            return
    raise CodecError("Не удалось записать бит в блок")


def dct_capacity_bytes(source):
    """Вычисляет вместимость DCT с вычетом заголовка.

    Args:
        source: Путь к изображению или объект PIL.Image.Image.

    Returns:
        int: Количество доступных байтов полезных данных.

    Raises:
        OSError: Если изображение не удаётся прочитать.
    """
    image = open_image_copy(source)
    columns = image.width // 8
    rows = image.height // 8
    return max(0, columns * rows // 8 - 8)


def hide_data_dct(source, payload):
    """Скрывает данные в полных блоках 8 на 8 пикселей.

    Args:
        source: Путь к изображению или объект PIL.Image.Image.
        payload (bytes): Подготовленные данные для записи.

    Returns:
        PIL.Image.Image: Копия изображения со скрытыми данными.

    Raises:
        CapacityError: Если блоков не хватает для данных с заголовком.
        CodecError: Если не удаётся записать бит в блок.
        TypeError: Если payload не является объектом bytes.
        OverflowError: Если длина не помещается в заголовок.
        OSError: Если изображение не удаётся прочитать.
    """
    image = open_image_copy(source)
    pixels = image.load()
    bits = build_bits_with_header(payload)
    columns = image.width // 8
    rows = image.height // 8
    if len(bits) > columns * rows:
        raise CapacityError("Не хватает блоков 8 на 8")
    weights = build_dct_weights()
    for i in range(len(bits)):
        x0 = i % columns * 8
        y0 = i // columns * 8
        write_bit_to_dct_block(pixels, x0, y0, weights, bits[i])
    return image


def read_data_dct(source):
    """Извлекает скрытые данные из блоков 8 на 8 пикселей.

    Args:
        source: Путь к изображению или объект PIL.Image.Image.

    Returns:
        bytes: Прочитанные полезные данные.

    Raises:
        ContainerError: Если заголовок неверен или блоков не хватает.
        OSError: Если изображение не удаётся прочитать.
    """
    image = open_image_copy(source)
    pixels = image.load()
    columns = image.width // 8
    rows = image.height // 8
    weights = build_dct_weights()
    bits = ""
    need = 64
    for i in range(columns * rows):
        x0 = i % columns * 8
        y0 = i // columns * 8
        if compare_dct_coefficients(pixels, x0, y0, weights) > 0:
            bits += "1"
        else:
            bits += "0"
        if len(bits) == 64:
            need = read_total_bit_count(bits)
        if len(bits) == need:
            return decode_payload_bits(bits)
    raise ContainerError("Не хватает блоков для чтения")


def calculate_mse(original, changed):
    """Вычисляет средний квадрат изменения цветов RGB.

    Args:
        original: Исходное изображение или путь к нему.
        changed: Изменённое изображение или путь к нему.

    Returns:
        float: Средний квадрат разности RGB; альфа-канал не учитывается.

    Raises:
        CodecError: Если размеры изображений различаются.
        OSError: Если изображение не удаётся прочитать.
    """
    first = open_image_copy(original)
    second = open_image_copy(changed)
    if first.size != second.size:
        raise CodecError("Размеры картинок должны совпадать")
    a = first.load()
    b = second.load()
    total = 0
    for y in range(first.height):
        for x in range(first.width):
            for channel in range(3):
                diff = a[x, y][channel] - b[x, y][channel]
                total += diff ** 2
    count = first.width * first.height * 3
    return total / count


def calculate_psnr(original, changed):
    """Оценивает близость изображений в децибелах по MSE.

    Args:
        original: Исходное изображение или путь к нему.
        changed: Изменённое изображение или путь к нему.

    Returns:
        float: PSNR в децибелах; бесконечность при нулевом MSE.

    Raises:
        CodecError: Если размеры изображений различаются.
        OSError: Если изображение не удаётся прочитать.
    """
    error = calculate_mse(original, changed)
    if error == 0:
        return math.inf
    return 10 * math.log10(255 ** 2 / error)


# Прежние имена для совместимости с модулями команды.
load_image = open_image_copy
make_bits = build_bits_with_header
get_size = read_total_bit_count
get_payload = decode_payload_bits
brightness = build_brightness_map
depth = choose_bits_per_channel
pixel_numbers = get_pixel_indices
lsb_capacity = lsb_capacity_bytes
embed_lsb = hide_data_lsb
extract_lsb = read_data_lsb
embed_dual = hide_two_files
extract_dual = read_file_by_password
wave = calculate_dct_weight
make_weights = build_dct_weights
difference = compare_dct_coefficients
write_block = write_bit_to_dct_block
dct_capacity = dct_capacity_bytes
embed_dct = hide_data_dct
extract_dct = read_data_dct
mse = calculate_mse
psnr = calculate_psnr


def hide(cover, data, output):
    """Сохраняет изображение со скрытыми байтами в PNG или BMP.

    Args:
        cover: Путь к исходному изображению.
        data (bytes): Подготовленные данные для скрытия.
        output: Путь к выходному изображению.

    Returns:
        None: Результат сохраняется в файл output.

    Raises:
        CodecError: Если расширение неверно или пути совпадают.
        CapacityError: Если данные с заголовком не помещаются.
        TypeError: Если data не является объектом bytes.
        OverflowError: Если длина не помещается в заголовок.
        OSError: Если не удаётся открыть или сохранить изображение.
    """
    extension = Path(output).suffix.lower()
    if extension not in (".png", ".bmp"):
        raise CodecError("Для сохранения выбери PNG или BMP")
    if Path(cover).resolve() == Path(output).resolve():
        raise CodecError("Для результата выбери другой файл")
    image = hide_data_lsb(cover, data)
    image.save(output)


def extract(stego):
    """Возвращает скрытые байты для расшифровки в src.crypto.

    Args:
        stego: Путь к изображению или объект PIL.Image.Image.

    Returns:
        bytes: Полезные данные, извлечённые методом LSB.

    Raises:
        ContainerError: Если заголовок неверен или данных не хватает.
        OSError: Если изображение не удаётся прочитать.
    """
    return read_data_lsb(stego)
