# StegoVault. Кодеки изображений и метрики качества.
import math
import zlib
from PIL import Image
from pathlib import Path
from .exceptions import AuthenticationError, ContainerError as CryptoContainerError


class CodecError(ValueError):
    pass


class CapacityError(CodecError):
    pass


class ContainerError(CodecError):
    pass

# Открываем картинку и получаем копию для работы.
def open_image_copy(source):
    if isinstance(source, Image.Image):
        image = source
    else:
        with Image.open(source) as file:
            image = file.copy()
    if "A" in image.getbands() or "transparency" in image.info:
        return image.convert("RGBA")
    return image.convert("RGB")


# Добавляем длину и её проверку, переводим всё в биты.
def build_bits_with_header(payload):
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

# Проверяем заголовок и узнаём, сколько бит читать вместе с ним.
def read_total_bit_count(bits):
    size = int(bits[:32], 2)
    check = int(bits[32:64], 2)
    if zlib.crc32(size.to_bytes(4, "big")) != check:
        raise ContainerError("Заголовок не найден или испорчен")
    return 64 + size * 8

# Пропускаем заголовок и собираем байты файла из битов.
def decode_payload_bits(bits):
    numbers = []
    for i in range(64, len(bits), 8):
        number = int(bits[i:i + 8], 2)
        numbers.append(number)
    return bytes(numbers)


# Вычисляем яркость пикселей без двух младших битов каждого цвета.
def build_brightness_map(image):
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

# По фильтру Собеля выбираем 1 или 2 бита на каждый цвет.
def choose_bits_per_channel(gray, x, y):
    left = max(0, x - 1)
    right = min(len(gray[0]) - 1, x + 1)
    top = max(0, y - 1)
    bottom = min(len(gray) - 1, y + 1)
    a = gray[top][left] + 2 * gray[y][left] + gray[bottom][left]
    b = gray[top][right] + 2 * gray[y][right] + gray[bottom][right]
    c = gray[top][left] + 2 * gray[top][x] + gray[top][right]
    d = gray[bottom][left] + 2 * gray[bottom][x] + gray[bottom][right]
    gx = b - a
    gy = d - c
    if gx ** 2 + gy ** 2 >= 96 ** 2:
        return 2
    return 1


# Выбираем все пиксели, только чётные или только нечётные.
def get_pixel_indices(image, slot):
    count = image.width * image.height
    if slot is None:
        return range(count)
    if slot == 0:
        return range(0, count, 2)
    if slot == 1:
        return range(1, count, 2)
    raise CodecError("Номер слота должен быть 0 или 1")

# Считаем, сколько байтов файла вместит LSB.
def lsb_capacity_bytes(source, *, slot=None):
    image = open_image_copy(source)
    gray = build_brightness_map(image)
    total = 0
    for i in get_pixel_indices(image, slot):
        x = i % image.width
        y = i // image.width
        total += 3 * choose_bits_per_channel(gray, x, y)
    return max(0, total // 8 - 8)

# Прячем данные в младших битах цветов RGB.
def hide_data_lsb(source, payload, *, slot=None):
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

# Читаем спрятанные байты из цветов RGB.
def read_data_lsb(source, *, slot=None):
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


# Шифруем два файла и записываем их в разные пиксели.
def hide_two_files(source, first, password1, second, password2, *, encrypt):
    if not password1 or not password2 or password1 == password2:
        raise CodecError("Нужны два разных непустых пароля")
    data1 = encrypt(first, password1)
    data2 = encrypt(second, password2)
    image = hide_data_lsb(source, data1, slot=0)
    image = hide_data_lsb(image, data2, slot=1)
    return image

# Пробуем пароль в обоих слотах и возвращаем открывшийся файл.
def read_file_by_password(source, password, *, decrypt):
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


# Находим вес одной координаты по формуле DCT.
def calculate_dct_weight(position, frequency):
    angle = math.pi * (2 * position + 1) * frequency / 16
    return math.cos(angle) / 2

# Строим таблицу весов для сравнения двух коэффициентов DCT.
def build_dct_weights():
    weights = []
    for y in range(8):
        row = []
        for x in range(8):
            first = calculate_dct_weight(y, 2) * calculate_dct_weight(x, 3)
            second = calculate_dct_weight(y, 3) * calculate_dct_weight(x, 2)
            row.append(first - second)
        weights.append(row)
    return weights

# Вычисляем разность коэффициентов блока. Положительная разность означает 1.
def compare_dct_coefficients(pixels, x0, y0, weights):
    total = 0
    for y in range(8):
        for x in range(8):
            blue = pixels[x0 + x, y0 + y][2]
            total += blue * weights[y][x]
    return total

# Записываем один бит в блок из 8 на 8 пикселей.
def write_bit_to_dct_block(pixels, x0, y0, weights, bit):
    if bit == "1":
        target = 18
    else:
        target = -18
    for attempt in range(4):
        current = compare_dct_coefficients(pixels, x0, y0, weights)
        if (target == 18 and current >= 18) or (target == -18 and current <= -18):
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

# Считаем, сколько байтов файла вместит DCT.
def dct_capacity_bytes(source):
    image = open_image_copy(source)
    columns = image.width // 8
    rows = image.height // 8
    return max(0, columns * rows // 8 - 8)

# Прячем байты в блоках синего канала по одному биту на блок.
def hide_data_dct(source, payload):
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

# Восстанавливаем байты из блоков DCT.
def read_data_dct(source):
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


# Считаем средний квадрат изменения цветов. Чем меньше, тем лучше.
def calculate_mse(original, changed):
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

# Оцениваем качество по PSNR в децибелах. Чем выше, тем лучше.
def calculate_psnr(original, changed):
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

# Эти две функции вызывают общий интерфейс и командная строка.
def hide(cover, data, output):
    """Записывает подготовленные байты в копию изображения без потерь."""
    extension = Path(output).suffix.lower()
    if extension not in (".png", ".bmp"):
        raise CodecError("Для сохранения выбери PNG или BMP")
    if Path(cover).resolve() == Path(output).resolve():
        raise CodecError("Для результата выбери другой файл")
    image = hide_data_lsb(cover, data)
    image.save(output)


def extract(stego):
    """Возвращает скрытые байты для расшифровки в src.crypto."""
    return read_data_lsb(stego)
