import qrcode
from PIL import Image

class QRGenerator:
    """
    Класс для генерации QR-кодов по спецификации Wildberries
    """
    def __init__(self):
        self.qr = qrcode.QRCode(
            version=1,
            error_correction=qrcode.constants.ERROR_CORRECT_L,
            box_size=10,
            border=4,
        )

    def generate_qr(self, data: str) -> Image:
        """
        Генерация QR-кода
        :param data: Данные для кодирования
        :return: PIL Image с QR-кодом
        """
        self.qr.clear()
        self.qr.add_data(data)
        self.qr.make(fit=True)
        
        return self.qr.make_image(fill_color="black", back_color="white")

    def save_qr(self, data: str, path: str):
        """
        Генерация и сохранение QR-кода в файл
        :param data: Данные для кодирования
        :param path: Путь для сохранения
        """
        qr_image = self.generate_qr(data)
        qr_image.save(path)



