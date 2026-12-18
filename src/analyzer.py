import numpy as np
from PIL import ExifTags, Image
import matplotlib.pyplot as plt
from scipy.stats import chisquare
import math

#Чтение метаданных
def read_md(image_path):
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
    } #Служебные поля в метаданных
    with Image.open(image_path) as img:
        for id, val in img.getexif().items():
            name = ExifTags.TAGS.get(id, str(id)) #Переводит id в слова
            if isinstance(val, bytes):
                val = val.decode("utf-8", errors="replace")
            meta[name] = str(val).strip("\x00 ")

        #нормально-читаемые метаданные
        for key, val in img.info.items():
            if key.lower() not in skip:
                if isinstance(val, bytes):
                    val = val.decode("utf-8", errors="replace")
                meta[key] = str(val).strip("\x00 ")
    return meta

#Скрытие метаданных
def del_md(image_path, output_path):
    with Image.open(image_path) as img:
        if img.mode == "P":
            img = img.convert("RGB")
        clean = Image.fromarray(np.array(img)) #np.array - расстановка пикселей, Image.fromarray пересобирает картинку из этих пикслей без метаданных
        clean.save(output_path)

#lsb карта картинки
def lsb(image_path, output_path=None):
    with Image.open(image_path) as img:
        arr = np.array(img.convert("RGB"), dtype=np.uint8) #перевод в 3 канала RGB, где каждый канал (0-255) яркость цвета и потом яркость переводится в биты

    lsb = (arr & 1) * 255 #последний бит в макс яркости
    res = Image.fromarray(lsb)
    if output_path:
        res.save(output_path)
    return res

#Темп карта
def tempc(orig_path, stego_path, output_path=None):
    with Image.open(orig_path) as orig, Image.open(stego_path) as stego:
        arr1 = np.array(orig.convert("RGB"), dtype=np.int16)
        arr2 = np.array(stego.convert("RGB"), dtype=np.int16)

    if arr1.shape != arr2.shape:
        raise ValueError("Размеры разные")
    
    diff = np.abs(arr1 - arr2).mean(axis=2) #насколько изменился пиксель
    mxv = diff.max()
    if mxv > 0:
        norm = diff / mxv #разница между пикселями
    else:
        norm = diff

    temp = plt.get_cmap("inferno") #перевод цветов
    clr = (temp(norm)[:, :, :3] * 255).astype(np.uint8) #норм цвет 3 канала
    res = Image.fromarray(clr)
    if output_path:
        res.save(output_path)
    return res

#хи квадр
def chi2(image_path, step=5):
    with Image.open(image_path) as img:
        data = np.array(img.convert("RGB"), dtype=np.uint8).ravel() #перевод из матрицы пиклеселй RGB в список чисел (для подсчета каждого числа)

    perc = list(range(step, 101, step))
    val = []
    otv = len(data)

    for pct in perc:
        end = max(1, int(otv * pct / 100)) #проверяем по процент пиклей каждый шаг
        chunk = data[:end]
        hist = np.bincount(chunk, minlength=256) #подсчет каждого числа
        chet = hist[0::2]
        nechet = hist[1::2]
        expected = (chet + nechet) / 2.0 #счет идельной стенографии для пары
        mask = expected > 0
        if not np.any(mask):
            val.append(0.0)
            continue
        obs = np.concatenate([chet[mask], nechet[mask]]) #сколько пикслей с таким-то и такми-то занчением
        exp = np.concatenate([expected[mask], expected[mask]]) #как будет если стега
        _, p_val = chisquare(obs, f_exp=exp) #оценка есть ли стега (почти ровно - стега есть (1.0))
        val.append(float(p_val))

    return perc, val

#насколько меняется яркость внутри 4 пикселей (ВСПФ)
def _shumnost(groups):
    return np.sum(np.abs(np.diff(groups, axis=1)), axis=1)


#сколько процентов изменились в 4 пикселях (ВСПФ)
def _izmen(groups, mask_type):
    baseshumn = _shumnost(groups) #сохран шумн 4 до изменений
    flipped = groups.copy() 
    mid = flipped[:, 1:3]  #берет только срдние пиксели
    if mask_type == 1:
        flipped[:, 1:3] = mid ^ 1  #смена посл бита в ср пикслелях
    else:
        flipped[:, 1:3] = np.where(mid % 2 == 0, mid - 1, mid + 1)  #меняет средние пиксели если чет -1, нечет +1
    nowshumn = _shumnost(flipped) #новая шумность после изменений
    total = len(groups)
    mshum = np.sum(nowshumn > baseshumn) / total  #шум вырос
    lshum = np.sum(nowshumn < baseshumn) / total  #шум упал
    return mshum, lshum


#оценка процента спрятанных данных в канале (ВСПФ)
def _ocenkakanala(channel):
    flat = channel.ravel().astype(np.int16)
    size = (len(flat) // 4) * 4  #сколько пикселей в 4, лишние откидываем
    if size == 0:
        return 0.0

    groups = flat[:size].reshape(-1, 4)
    inv_groups = groups ^ 1  #инверсия пикселей для картинки для сравнения с картинкой без стеги
    #готовые доли шумности до и после изменений
    rm, sm = _izmen(groups, 1)
    r_m, s_m = _izmen(groups, -1)
    rm_inv, sm_inv = _izmen(inv_groups, 1)
    r_m_inv, s_m_inv = _izmen(inv_groups, -1)

    d0 = rm - sm
    d1 = rm_inv - sm_inv
    d_0 = r_m - s_m
    d_1 = r_m_inv - s_m_inv

    #процент спрятанных данных в канале
    a = 2 * (d1 + d0)
    b = d_0 - d_1 - d1 - 3 * d0
    c = d0 - d_0

    disc = b * b - 4 * a * c
    if disc < 0 or abs(a) < 1e-9:
        return 0.0

    sqrt_d = math.sqrt(disc)
    x1 = (-b + sqrt_d) / (2 * a)
    x2 = (-b - sqrt_d) / (2 * a)
    x = x1 if abs(x1) < abs(x2) else x2  #берем корень ближе к нулю, тк более вероятно что там меньше спрятанных данных

    if abs(x - 0.5) < 1e-9:
        return 0.0

    p = x / (x - 0.5)  #перевод корня в процент зашифр данных
    return max(0.0, min(1.0, p)) * 100.0


#анализ сколько процентов спрятанных данных в каждом канале
def rs_analys(image_path):
    with Image.open(image_path) as img:
        arr = np.array(img.convert("RGB"), dtype=np.uint8)

    rcanal = _ocenkakanala(arr[:, :, 0])
    gcabal = _ocenkakanala(arr[:, :, 1])
    bcanal = _ocenkakanala(arr[:, :, 2])
    avg = (rcanal + gcabal + bcanal) / 3.0  #средний процент спрятанных данных по всем каналам

    return {
        "r": round(rcanal, 2),
        "g": round(gcabal, 2),
        "b": round(bcanal, 2),
        "avg": round(avg, 2),
    }