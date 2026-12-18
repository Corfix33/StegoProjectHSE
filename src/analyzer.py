"""Модуль стегоанализа изображений и генерации HTML-отчётов StegoVault."""
import base64
import html
import io
import math

import matplotlib.pyplot as plt
import numpy as np
from PIL import ExifTags, Image
from scipy.stats import chisquare


def read_md(image_path):
    """Считывает EXIF и текстовые метаданные изображения.

    Args:
        image_path (str | Path): Путь к файлу изображения.

    Returns:
        dict[str, str]: Словарь метаданных вида {поле: значение} без
            служебных полей.

    Raises:
        FileNotFoundError: Если файл изображения не найден.
        OSError: Если файл не удаётся открыть как изображение.
    """
    meta = {}
    skip = {
        "exif",
        "icc_profile",
        "dpi",
        "gamma",
        "jfif",
        "jfif_version",
        "jfif_unit",
        "jfif_density",
    }
    with Image.open(image_path) as img:
        for id, val in img.getexif().items():
            name = ExifTags.TAGS.get(id, str(id))
            if isinstance(val, bytes):
                val = val.decode("utf-8", errors="replace")
            meta[name] = str(val).strip("\x00 ")

        for key, val in img.info.items():
            if key.lower() not in skip:
                if isinstance(val, bytes):
                    val = val.decode("utf-8", errors="replace")
                meta[key] = str(val).strip("\x00 ")
    return meta


def del_md(image_path, output_path):
    """Сохраняет копию изображения без метаданных.

    Args:
        image_path (str | Path): Путь к исходному изображению.
        output_path (str | Path): Путь для сохранения очищенного изображения.

    Raises:
        FileNotFoundError: Если исходный файл не найден.
        OSError: Если не удаётся открыть или сохранить изображение.
    """
    with Image.open(image_path) as img:
        if img.mode == "P":
            img = img.convert("RGB")
        clean = Image.fromarray(np.array(img))
        clean.save(output_path)


def lsb(image_path, output_path=None):
    """Строит карту младших значащих битов (LSB) изображения.

    Args:
        image_path (str | Path): Путь к изображению.
        output_path (str | Path | None): Путь для сохранения LSB-карты.
            Если None, изображение не сохраняется на диск.

    Returns:
        PIL.Image.Image: Изображение LSB-карты в формате RGB.

    Raises:
        FileNotFoundError: Если файл изображения не найден.
        OSError: Если не удаётся открыть или сохранить изображение.
    """
    with Image.open(image_path) as img:
        arr = np.array(img.convert("RGB"), dtype=np.uint8)

    lsb = (arr & 1) * 255
    res = Image.fromarray(lsb)
    if output_path:
        res.save(output_path)
    return res


def tempc(orig_path, stego_path, output_path=None):
    """Строит тепловую карту попиксельных различий двух изображений.

    Args:
        orig_path (str | Path): Путь к исходному изображению.
        stego_path (str | Path): Путь к сравниваемому изображению.
        output_path (str | Path | None): Путь для сохранения тепловой карты.
            Если None, изображение не сохраняется на диск.

    Returns:
        PIL.Image.Image: Тепловая карта различий в палитре inferno.

    Raises:
        FileNotFoundError: Если один из файлов не найден.
        ValueError: Если размеры изображений не совпадают.
        OSError: Если не удаётся открыть или сохранить изображение.
    """
    with Image.open(orig_path) as orig, Image.open(stego_path) as stego:
        arr1 = np.array(orig.convert("RGB"), dtype=np.int16)
        arr2 = np.array(stego.convert("RGB"), dtype=np.int16)

    if arr1.shape != arr2.shape:
        raise ValueError("Размеры разные")

    diff = np.abs(arr1 - arr2).mean(axis=2)
    mxv = diff.max()
    if mxv > 0:
        norm = diff / mxv
    else:
        norm = diff

    temp = plt.get_cmap("inferno")
    clr = (temp(norm)[:, :, :3] * 255).astype(np.uint8)
    res = Image.fromarray(clr)
    if output_path:
        res.save(output_path)
    return res


def chi2(image_path, step=5):
    """Выполняет последовательный тест хи-квадрат по долям изображения.

    Args:
        image_path (str | Path): Путь к изображению.
        step (int): Шаг увеличения анализируемой доли в процентах
            (по умолчанию 5).

    Returns:
        tuple[list[int], list[float]]: Список процентов проанализированных
            данных и список соответствующих значений p-value.

    Raises:
        FileNotFoundError: Если файл изображения не найден.
        ValueError: Если передан некорректный шаг step.
        OSError: Если не удаётся открыть изображение.
    """
    with Image.open(image_path) as img:
        data = np.array(img.convert("RGB"), dtype=np.uint8).ravel()  # перевод из матрицы пиклеселй RGB в список чисел (для подсчета каждого числа)

    perc = list(range(step, 101, step))
    val = []
    otv = len(data)

    for pct in perc:
        end = max(1, int(otv * pct / 100))  # проверяем по процент пиклей каждый шаг
        chunk = data[:end]
        hist = np.bincount(chunk, minlength=256)  # подсчет каждого числа
        chet = hist[0::2]
        nechet = hist[1::2]
        expected = (chet + nechet) / 2.0  # счет идельной стенографии для пары
        mask = expected > 0
        if not np.any(mask):
            val.append(0.0)
            continue
        obs = np.concatenate([chet[mask], nechet[mask]])  # сколько пикслей с таким-то и такми-то занчением
        exp = np.concatenate([expected[mask], expected[mask]])  # как будет если стега
        _, p_val = chisquare(obs, f_exp=exp)  # оценка есть ли стега (почти ровно - стега есть (1.0))
        val.append(float(p_val))

    return perc, val


def _shumnost(groups):
    """Вычисляет изменение яркости (шумность) внутри групп из 4 пикселей.

    Args:
        groups (np.ndarray): Двумерный массив формы (N, 4) со значениями
            пикселей.

    Returns:
        np.ndarray: Одномерный массив значений шумности для каждой группы.
    """
    return np.sum(np.abs(np.diff(groups, axis=1)), axis=1)


def _izmen(groups, mask_type):
    """Вычисляет доли групп с выросшей и упавшей шумностью после маски.

    Args:
        groups (np.ndarray): Двумерный массив формы (N, 4) со значениями
            пикселей.
        mask_type (int): Тип маски (1 — инверсия младшего бита,
            иначе — сдвиг чётных на -1 и нечётных на +1).

    Returns:
        tuple[float, float]: Доля групп, где шум вырос, и доля групп,
            где шум упал.
    """
    baseshumn = _shumnost(groups)  # сохран шумн 4 до изменений
    flipped = groups.copy()
    mid = flipped[:, 1:3]  # берет только срдние пиксели
    if mask_type == 1:
        flipped[:, 1:3] = mid ^ 1  # смена посл бита в ср пикслелях
    else:
        flipped[:, 1:3] = np.where(mid % 2 == 0, mid - 1, mid + 1)  # меняет средние пиксели если чет -1, нечет +1
    nowshumn = _shumnost(flipped)  # новая шумность после изменений
    total = len(groups)
    mshum = np.sum(nowshumn > baseshumn) / total  # шум вырос
    lshum = np.sum(nowshumn < baseshumn) / total  # шум упал
    return mshum, lshum


def _ocenkakanala(channel):
    """Оценивает процент спрятанных данных в одном цветовом канале (RS-анализ).

    Args:
        channel (np.ndarray): Двумерный массив значений одного канала RGB.

    Returns:
        float: Оценка процента скрытых данных в канале от 0.0 до 100.0.
    """
    flat = channel.ravel().astype(np.int16)
    size = (len(flat) // 4) * 4  # сколько пикселей в 4, лишние откидываем
    if size == 0:
        return 0.0

    groups = flat[:size].reshape(-1, 4)
    inv_groups = groups ^ 1  # инверсия пикселей для картинки для сравнения с картинкой без стеги
    # готовые доли шумности до и после изменений
    rm, sm = _izmen(groups, 1)
    r_m, s_m = _izmen(groups, -1)
    rm_inv, sm_inv = _izmen(inv_groups, 1)
    r_m_inv, s_m_inv = _izmen(inv_groups, -1)

    d0 = rm - sm
    d1 = rm_inv - sm_inv
    d_0 = r_m - s_m
    d_1 = r_m_inv - s_m_inv

    # процент спрятанных данных в канале
    a = 2 * (d1 + d0)
    b = d_0 - d_1 - d1 - 3 * d0
    c = d0 - d_0

    disc = b * b - 4 * a * c
    if disc < 0 or abs(a) < 1e-9:
        return 0.0

    sqrt_d = math.sqrt(disc)
    x1 = (-b + sqrt_d) / (2 * a)
    x2 = (-b - sqrt_d) / (2 * a)
    x = x1 if abs(x1) < abs(x2) else x2  # берем корень ближе к нулю, тк более вероятно что там меньше спрятанных данных

    if abs(x - 0.5) < 1e-9:
        return 0.0

    p = x / (x - 0.5)  # перевод корня в процент зашифр данных
    return max(0.0, min(1.0, p)) * 100.0


def rs_analys(image_path):
    """Выполняет RS-анализ по каждому каналу RGB и вычисляет среднее.

    Args:
        image_path (str | Path): Путь к изображению.

    Returns:
        dict[str, float]: Словарь с оценкой процента скрытых данных для
            каналов 'r', 'g', 'b' и средним значением 'avg'.

    Raises:
        FileNotFoundError: Если файл изображения не найден.
        OSError: Если не удаётся открыть изображение.
    """
    with Image.open(image_path) as img:
        arr = np.array(img.convert("RGB"), dtype=np.uint8)

    rcanal = _ocenkakanala(arr[:, :, 0])
    gcanal = _ocenkakanala(arr[:, :, 1])
    bcanal = _ocenkakanala(arr[:, :, 2])
    avg = (rcanal + gcanal + bcanal) / 3.0

    return {
        "r": round(rcanal, 2),
        "g": round(gcanal, 2),
        "b": round(bcanal, 2),
        "avg": round(avg, 2),
    }


def all_analyz(image_path, orig_path=None):
    """Выполняет комплексный анализ изображения и формирует вердикт.

    Args:
        image_path (str | Path): Путь к проверяемому изображению.
        orig_path (str | Path | None): Путь к оригинальному изображению
            для построения тепловой карты различий (необязательно).

    Returns:
        dict: Словарь с результатами анализа (image_path, metadata,
            chi2_percents, chi2_p_values, chi2_max, rs, lsb_img,
            diff_img, verdict).

    Raises:
        FileNotFoundError: Если изображение или оригинал не найдены.
        ValueError: Если размеры изображения и оригинала не совпадают.
        OSError: Если не удаётся открыть изображение.
    """
    metad = read_md(image_path)
    lsb_img = lsb(image_path)
    chi_pct, chi_p = chi2(image_path)
    rs = rs_analys(image_path)

    diff_img = None
    if orig_path is not None:
        diff_img = tempc(orig_path, image_path)

    chi_max = max(chi_p) if chi_p else 0.0
    rs_avg = rs["avg"]

    if rs_avg >= 15.0 or chi_max >= 0.95:
        verdict = "Большой шанс на стеганографию"
    elif rs_avg >= 5.0 or chi_max >= 0.5:
        verdict = "Средний риск стеганографии"
    else:
        verdict = "Картинка без скрытых данных"

    return {
        "image_path": str(image_path),
        "metadata": metad,
        "chi2_percents": chi_pct,
        "chi2_p_values": chi_p,
        "chi2_max": round(chi_max, 4),
        "rs": rs,
        "lsb_img": lsb_img,
        "diff_img": diff_img,
        "verdict": verdict,
    }


def _img_in_html(pil_img):
    """Кодирует изображение Pillow в строку base64 формата PNG.

    Args:
        pil_img (PIL.Image.Image): Объект изображения.

    Returns:
        str: Строка base64 для вставки в HTML.

    Raises:
        AttributeError: Если передан объект без метода save.
    """
    buf = io.BytesIO()
    pil_img.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode("ascii")


def _chi2_in_html(percents, p_values):
    """Строит график теста хи-квадрат и кодирует его в base64 формата PNG.

    Args:
        percents (list[int]): Проценты проанализированных данных (ось X).
        p_values (list[float]): Значения p-value (ось Y).

    Returns:
        str: Строка base64 с изображением графика.

    Raises:
        ValueError: Если длины списков percents и p_values не совпадают.
    """
    fig, ax = plt.subplots(figsize=(6, 3.5))
    ax.plot(percents, p_values, marker="o")
    ax.set_ylim(-0.05, 1.05)
    ax.set_xlabel("Проанализировано")
    ax.set_ylabel("p-value")
    ax.set_title("Тест хи-квадрат")
    ax.grid(True)

    buf = io.BytesIO()
    fig.savefig(buf, format="PNG", bbox_inches="tight")
    plt.close(fig)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def export_html(result, output_path):
    """Экспортирует результаты анализа в HTML-файл.

    Args:
        result (dict): Словарь результатов из функции all_analyz.
        output_path (str | Path): Путь для сохранения HTML-отчёта.

    Raises:
        KeyError: Если в словаре result отсутствуют обязательные ключи.
        OSError: Если не удаётся записать файл по указанному пути.
    """
    meta = result["metadata"]
    if meta:
        rows = []
        for key, val in meta.items():
            k = html.escape(str(key))
            v = html.escape(str(val))
            rows.append(f"<tr><td>{k}</td><td>{v}</td></tr>")
        meta_html = (
            "<table><tr><th>Поле</th><th>Значение</th></tr>"
            + "".join(rows)
            + "</table>"
        )
    else:
        meta_html = "<p>Метаданные не найдены.</p>"

    chi_b64 = _chi2_in_html(
        result["chi2_percents"], result["chi2_p_values"]
    )
    lsb_b64 = _img_in_html(result["lsb_img"])

    diff_block = ""
    if result["diff_img"] is not None:
        diff_b64 = _img_in_html(result["diff_img"])
        diff_block = (
            "<h2>Тепловая карта различий</h2>"
            f'<img src="data:image/png;base64,{diff_b64}" alt="diff">'
        )

    rs = result["rs"]
    path_text = html.escape(result["image_path"])
    verdict = html.escape(result["verdict"])

    page = f"""<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="utf-8">
<title>Отчёт StegoVault</title>
<style>
body {{ font-family: Arial, sans-serif; margin: 24px; max-width: 900px; }}
table {{ border-collapse: collapse; width: 100%; }}
th, td {{ border: 1px solid #ccc; padding: 6px 10px; text-align: left; }}
img {{ max-width: 100%; border: 1px solid #ddd; margin: 8px 0; }}
</style>
</head>
<body>
<h1>Отчёт анализа StegoVault</h1>
<p><b>Файл:</b> {path_text}</p>
<p><b>Вердикт:</b> {verdict}</p>
<h2>Статистика</h2>
<ul>
<li>Макс. p-value (хи-квадрат): {result["chi2_max"]}</li>
<li>RS-анализ (среднее): {rs["avg"]}% (R: {rs["r"]}%, G: {rs["g"]}%, B: {rs["b"]}%)</li>
</ul>
<h2>График хи-квадрат</h2>
<img src="data:image/png;base64,{chi_b64}" alt="chi2">
<h2>LSB-карта</h2>
<img src="data:image/png;base64,{lsb_b64}" alt="lsb">
{diff_block}
<h2>Метаданные</h2>
{meta_html}
</body>
</html>
"""

    with open(output_path, "w", encoding="utf-8") as f:
        f.write(page)