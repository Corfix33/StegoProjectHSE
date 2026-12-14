import numpy as np
from PIL import ExifTags, Image
import matplotlib.pyplot as plt
from scipy.stats import chisquare

#Чтение метаданных
def check_metadata(image_path):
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
        for tag_id, val in img.getexif().items():
            name = ExifTags.TAGS.get(tag_id, str(tag_id)) #Переводит id в слова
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
def delete_metadata(image_path, output_path):
    with Image.open(image_path) as img:
        if img.mode == "P":
            img = img.convert("RGB")
        clean = Image.fromarray(np.array(img)) #np.array - расстановка пикселей, Image.fromarray пересобирает картинку из этих пикслей без метаданных
        clean.save(output_path)

#lsb карта картинки
def lsb_card(image_path, output_path=None):
    with Image.open(image_path) as img:
        arr = np.array(img.convert("RGB"), dtype=np.uint8) #перевод в 3 канала RGB, где каждый канал (0-255) яркость цвета и потом яркость переводится в биты

    lsb = (arr & 1) * 255 #последний бит в макс яркости
    res = Image.fromarray(lsb)
    if output_path:
        res.save(output_path)
    return res

#Темп карта
def diff_card(orig_path, stego_path, output_path=None):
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
    colored = (temp(norm)[:, :, :3] * 255).astype(np.uint8) #норм цвет 3 канала
    res = Image.fromarray(colored)
    if output_path:
        res.save(output_path)
    return res

#хи квадр
def chi2(image_path, step=5):
    with Image.open(image_path) as img:
        data = np.array(img.convert("RGB"), dtype=np.uint8).ravel()

    perc = list(range(step, 101, step))
    val = []
    otv = len(data)

    for pct in perc:
        end = max(1, int(otv * pct / 100))
        chunk = data[:end]
        hist = np.bincount(chunk, minlength=256)
        chet = hist[0::2]
        nechet = hist[1::2]
        expected = (chet + nechet) / 2.0
        mask = expected > 0
        if not np.any(mask):
            val.append(0.0)
            continue
        obs = np.concatenate([chet[mask], nechet[mask]])
        exp = np.concatenate([expected[mask], expected[mask]])
        _, p_val = chisquare(obs, f_exp=exp)
        val.append(float(p_val))

    return perc, val