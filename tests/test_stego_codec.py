import io
import math
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

from src import stego_codec as c
from src import crypto, gui_helpers

encrypt_for_test = crypto.encrypt
decrypt_for_test = crypto.decrypt


def create_test_image(h=215, w=323, channels=4):
    rng = np.random.default_rng(42)
    return Image.fromarray(rng.integers(256, size=(h, w, channels), dtype=np.uint8))

# Сохраняем и заново открываем PNG в памяти.
def reopen_as_png(image):
    file = io.BytesIO()
    image.save(file, format="PNG")
    file.seek(0)
    with Image.open(file) as saved:
        return saved.copy()


class TestLSB(unittest.TestCase):
    def test_lsb_at_capacity(self):
        for img in (create_test_image(), create_test_image(channels=3), Image.new("RGB", (319, 211), "gray")):
            for slot in (None, 0, 1):
                with self.subTest(mode=img.mode, slot=slot):
                    n = c.lsb_capacity_bytes(img, slot=slot)
                    data = np.random.default_rng(7).bytes(n)
                    out = reopen_as_png(c.hide_data_lsb(img, data, slot=slot))
                    self.assertEqual(c.read_data_lsb(out, slot=slot), data)
                    self.assertEqual(c.lsb_capacity_bytes(out, slot=slot), n)
                    with self.assertRaises(c.CapacityError):
                        c.hide_data_lsb(img, data + b"x", slot=slot)

    def test_lsb_uses_more_bits_at_edges(self):
        flat = Image.new("RGB", (32, 32))
        edge = flat.copy()
        edge.paste("white", (16, 0, 32, 32))
        self.assertEqual(c.lsb_capacity_bytes(flat), 32*32*3//8 - 8)
        self.assertEqual(c.lsb_capacity_bytes(edge) - c.lsb_capacity_bytes(flat), 2*32*3//8)
        data = bytes([255]) * c.lsb_capacity_bytes(edge)
        result = c.hide_data_lsb(edge, data)
        self.assertEqual(result.getpixel((8, 12)), (1, 1, 1))
        self.assertEqual(result.getpixel((15, 12)), (3, 3, 3))
        self.assertEqual(c.read_data_lsb(result), data)

    def test_lsb_preserves_original_alpha_and_high_bits(self):
        img = create_test_image()
        original = np.array(img)
        result = np.array(c.hide_data_lsb(img, bytes(range(256))))
        np.testing.assert_array_equal(original, np.array(img))
        np.testing.assert_array_equal(result[:, :, 3], original[:, :, 3])
        np.testing.assert_array_equal(result & 252, original & 252)

    def test_lsb_empty_data_and_small_images(self):
        small = Image.new("RGB", (1, 22))
        self.assertEqual(c.read_data_lsb(c.hide_data_lsb(small, b"")), b"")
        with self.assertRaises(c.CapacityError):
            c.hide_data_lsb(Image.new("RGB", (7, 3)), b"")
        with self.assertRaises(c.ContainerError):
            c.read_data_lsb(Image.new("RGB", (1, 1)))

    def test_lsb_rejects_corrupt_header(self):
        img = c.hide_data_lsb(create_test_image(), b"hello")
        r, g, b, a = img.getpixel((0, 0))
        img.putpixel((0, 0), (r ^ 1, g, b, a))
        with self.assertRaises(c.ContainerError):
            c.read_data_lsb(img)

    def test_lsb_path_with_cyrillic_and_spaces(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "Тест с пробелами.png"
            create_test_image().save(path)
            encoded = c.hide_data_lsb(str(path), b"\0\xff\0")
            encoded.save(path)
            self.assertEqual(c.read_data_lsb(path), b"\0\xff\0")


class TestDual(unittest.TestCase):
    def test_dual_password_opens_correct_file(self):
        out = reopen_as_png(c.hide_two_files(create_test_image(), b"", "один", b"\xff\0", "два", encrypt=encrypt_for_test))
        self.assertEqual(c.read_file_by_password(out, "один", decrypt=decrypt_for_test), b"")
        self.assertEqual(c.read_file_by_password(out, "два", decrypt=decrypt_for_test), b"\xff\0")
        with self.assertRaises(c.ContainerError):
            c.read_file_by_password(out, "ошибка", decrypt=decrypt_for_test)

    def test_dual_rejects_empty_or_equal_passwords(self):
        for a, b in [("a", "a"), ("a", ""), ("", "b")]:
            with self.assertRaises(c.CodecError):
                c.hide_two_files(create_test_image(), b"1", a, b"2", b, encrypt=encrypt_for_test)

    def test_dual_slots_do_not_overwrite_each_other(self):
        img = c.hide_data_lsb(create_test_image(), b"second", slot=1)
        result = c.hide_data_lsb(img, b"first", slot=0)
        self.assertEqual(c.read_data_lsb(result, slot=1), b"second")
        self.assertEqual(c.read_data_lsb(result, slot=0), b"first")


class TestDCT(unittest.TestCase):
    def test_dct_capacity_and_unmodified_edges(self):
        for img in [create_test_image(537, 519), Image.new("RGB", (160, 160), "black"),
                    Image.new("RGB", (160, 160), "white"), Image.new("L", (89, 92), 123)]:
            with self.subTest(size=img.size, mode=img.mode):
                w, h = img.size
                n = (w//8)*(h//8)//8 - 8
                self.assertEqual(c.dct_capacity_bytes(img), n)
                data = np.random.default_rng(9).bytes(n)
                out = reopen_as_png(c.hide_data_dct(img, data))
                self.assertEqual(c.read_data_dct(out), data)
                before = np.array(img.convert("RGBA"))
                after = np.array(out.convert("RGBA"))
                np.testing.assert_array_equal(before[:, :, [0, 1, 3]], after[:, :, [0, 1, 3]])
                np.testing.assert_array_equal(before[h//8*8:], after[h//8*8:])
                np.testing.assert_array_equal(before[:, w//8*8:], after[:, w//8*8:])
                with self.assertRaises(c.CapacityError):
                    c.hide_data_dct(img, data + b"x")

    def test_dct_minimum_image_size(self):
        img = Image.new("RGB", (64, 64))
        self.assertEqual(c.read_data_dct(c.hide_data_dct(img, b"")), b"")
        with self.assertRaises(c.CapacityError):
            c.hide_data_dct(Image.new("RGB", (63, 64)), b"")
        with self.assertRaises(c.ContainerError):
            c.read_data_dct(img)


class TestMetrics(unittest.TestCase):
    def test_mse_and_psnr_known_values(self):
        black = Image.new("RGB", (1, 1))
        white = Image.new("RGB", (1, 1), "white")
        self.assertEqual(c.calculate_mse(black, white), 65025)
        self.assertEqual(c.calculate_psnr(black, white), 0)
        self.assertEqual(c.calculate_mse(black, black), 0)
        self.assertEqual(c.calculate_psnr(black, black), math.inf)
        self.assertAlmostEqual(c.calculate_psnr(black, Image.new("RGB", (1, 1), (1, 1, 1))), 48.1308, 4)

    def test_mse_rejects_different_image_sizes(self):
        with self.assertRaises(c.CodecError):
            c.calculate_mse(create_test_image(), create_test_image(215, 324))


class TestTeamInterface(unittest.TestCase):
    def test_encrypted_file_roundtrip(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            cover = root / "фото.png"
            secret = root / "данные.bin"
            stego = root / "результат.png"
            restored = root / "копия.bin"
            Image.new("RGB", (128, 128), "gray").save(cover)
            secret.write_bytes(bytes(range(256)))
            password = "test-password"
            gui_helpers.hide_file(str(cover), str(secret), str(stego), password)
            gui_helpers.extract_file(str(stego), str(restored), password)
            self.assertEqual(restored.read_bytes(), secret.read_bytes())

    def test_reject_lossy_output(self):
        with self.assertRaises(c.CodecError):
            c.hide("cover.png", b"test", "output.jpg")


if __name__ == "__main__":
    unittest.run_demo_menu()
