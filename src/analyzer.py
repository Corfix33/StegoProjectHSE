import numpy as np
from PIL import ExifTags, Image

#Чтение метаданных
def audit_metadata(image_path):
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
    } #Служебные поля
    with Image.open(image_path) as img:
        for tag_id, val in img.getexif().items():
            name = ExifTags.TAGS.get(tag_id, str(tag_id)) #Переводит номера (tag_id) в понятные слова
            if isinstance(val, bytes):
                val = val.decode("utf-8", errors="replace")
            meta[name] = str(val).strip("\x00 ")

        for key, val in img.info.items():
            if key.lower() not in skip:
                if isinstance(val, bytes):
                    val = val.decode("utf-8", errors="replace")
                meta[key] = str(val).strip("\x00 ")
    return meta

#Скрытие метаданных
def strip_metadata(image_path, output_path):
    with Image.open(image_path) as img:
        if img.mode == "P":
            img = img.convert("RGB")
        clean = Image.fromarray(np.array(img)) #очистка
        clean.save(output_path) #сохранение очищ картинки