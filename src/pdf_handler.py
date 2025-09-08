from PIL import Image, ImageEnhance
import logging
import os
import tempfile
import shutil
import cv2
import numpy as np
import re
from .poppler_setup import setup_poppler
from .wb_handler import WildberriesHandler

logger = logging.getLogger(__name__)


class PDFHandler:
    """
    Класс для работы с PDF файлами и извлечения страниц
    """

    def __init__(self):
        self.pages = []
        self.current_pdf = None
        self.wb_handler = WildberriesHandler()

    def load_pdf(self, pdf_path: str):
        """
        Загрузка PDF файла
        """
        try:
            logger.info(f"Загрузка PDF файла: {pdf_path}")

            # Проверяем стандартные пути установки Poppler
            possible_paths = [
                r"C:\Program Files\poppler\Library\bin",
                r"C:\Program Files (x86)\poppler\Library\bin",
                r"C:\poppler\Library\bin"
            ]

            # Ищем pdftoppm.exe
            poppler_path = None
            for path in possible_paths:
                if os.path.exists(os.path.join(path, 'pdftoppm.exe')):
                    poppler_path = path
                    logger.info(f"Найден Poppler в {path}")
                    break

            if not poppler_path:
                raise Exception(
                    "Poppler не найден. Пожалуйста, установите его:\n"
                    "1. Скачайте архив с https://github.com/oschwartz10612/poppler-windows/releases/\n"
                    "2. Распакуйте в C:\\Program Files\\poppler\n"
                    "3. Убедитесь, что файл C:\\Program Files\\poppler\\Library\\bin\\pdftoppm.exe существует"
                )

            # Создаем временную директорию
            with tempfile.TemporaryDirectory() as temp_dir:
                logger.debug(f"Создана временная директория: {temp_dir}")

                # Копируем PDF во временную директорию
                temp_pdf = os.path.join(temp_dir, "temp.pdf")
                shutil.copy2(pdf_path, temp_pdf)
                logger.debug(f"PDF скопирован во временный файл: {temp_pdf}")

                logger.debug(f"Используем Poppler из: {poppler_path}")

                # Конвертируем PDF в изображения
                from pdf2image import convert_from_path
                try:
                    self.pages = convert_from_path(
                        temp_pdf,
                        poppler_path=poppler_path,
                        dpi=200,
                        use_pdftocairo=True,  # Пробуем использовать pdftocairo вместо pdftoppm
                        first_page=1  # Явно указываем начало с первой страницы
                    )
                    # Проверяем, что все страницы загружены правильно
                    for i, page in enumerate(self.pages):
                        if page is None:
                            logger.warning(f"Страница {i+1} загружена как None")
                except Exception as e:
                    logger.error(f"Ошибка при конвертации PDF в изображения: {str(e)}")
                    # Пробуем альтернативный метод
                    logger.info("Пробуем альтернативный метод конвертации...")
                    self.pages = convert_from_path(
                        temp_pdf,
                        poppler_path=poppler_path,
                        dpi=200,
                        use_pdftocairo=False  # Используем pdftoppm
                    )
                logger.info(f"PDF успешно загружен. Страниц: {len(self.pages)}")
                self.current_pdf = pdf_path

        except Exception as e:
            logger.error(f"Ошибка при загрузке PDF: {str(e)}")
            raise

    def save_page_as_image(self, page_num: int, output_path: str = None):
        """
        Сохранение страницы как изображения
        """
        if not self.pages or page_num >= len(self.pages):
            raise Exception("Неверный номер страницы")

        if output_path:
            self.pages[page_num].save(output_path)
        else:
            # Создаем временный файл
            with tempfile.NamedTemporaryFile(suffix='.png', delete=False) as tmp_file:
                self.pages[page_num].save(tmp_file.name)
                return tmp_file.name

    def find_fbs_code_page(self, order_number: str) -> int:
        """
        Поиск страницы с конкретным номером заказа
        :param order_number: Номер заказа для поиска (например, '43922298-1010-1')
        :return: Номер страницы или -1, если не найдено
        """
        # Проверяем наличие Tesseract
        import pytesseract
        possible_tesseract_paths = [
            r"C:\Program Files\Tesseract-OCR\tesseract.exe",
            r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
            r"C:\Tesseract-OCR\tesseract.exe"
        ]

        tesseract_path = None
        for path in possible_tesseract_paths:
            if os.path.exists(path):
                tesseract_path = path
                logger.info(f"Найден Tesseract в {path}")
                break

        if not tesseract_path:
            raise Exception(
                "Tesseract не найден. Пожалуйста, убедитесь что он установлен в одной из директорий:\n" +
                "\n".join(possible_tesseract_paths)
            )

        # Устанавливаем путь к Tesseract
        pytesseract.pytesseract.tesseract_cmd = tesseract_path

        logger.info(f"Поиск страницы с номером заказа: {order_number}")

        # Очищаем номер заказа от возможных пробелов и дефисов
        order_number_clean = "".join(re.findall(r'\d+', str(order_number)))
        logger.debug(f"Очищенный номер заказа: {order_number_clean}")

        for page_num, page in enumerate(self.pages):
            try:
                # Конвертируем PIL Image в массив numpy
                img_np = np.array(page)

                # Конвертируем в оттенки серого
                gray = cv2.cvtColor(img_np, cv2.COLOR_RGB2GRAY)

                # Обрезаем верхнюю часть изображения (где находится номер заказа)
                height = gray.shape[0]
                top_section = gray[:int(height * 0.3), :]

                # Применяем пороговое значение для получения черно-белого изображения
                _, binary = cv2.threshold(top_section, 128, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)

                # Конвертируем обратно в PIL Image для OCR
                top_pil = Image.fromarray(binary)

                # Сохраняем для отладки
                debug_path = f"debug_page_{page_num + 1}.png"
                top_pil.save(debug_path)
                logger.debug(f"Сохранено отладочное изображение: {debug_path}")

                # Распознаем текст
                text = pytesseract.image_to_string(top_pil, config='--psm 6')
                logger.debug(f"Распознанный текст на странице {page_num + 1}:\n{text}")

                # Очищаем текст от всего кроме цифр и дефисов
                text_clean = re.sub(r'[^0-9\-]', '', text)
                logger.debug(f"Очищенный текст: {text_clean}")

                # Проверяем разные варианты форматирования
                text_nums_only = "".join(re.findall(r'\d+', text_clean))
                if order_number_clean in text_nums_only:
                    logger.info(f"Найден номер заказа на странице {page_num + 1}")
                    return page_num

                # Проверяем с дефисами
                order_parts = re.findall(r'\d+', order_number)
                if len(order_parts) > 1:
                    order_with_dashes = "-".join(order_parts)
                    if order_with_dashes in text_clean:
                        logger.info(f"Найден номер заказа (с дефисами) на странице {page_num + 1}")
                        return page_num

            except Exception as e:
                logger.error(f"Ошибка при обработке страницы {page_num + 1}: {str(e)}")
                continue

        logger.warning(f"Номер заказа {order_number} не найден в документе")
        return -1
        
    def find_wb_code_page(self, order_number: str, znd_number: str = None) -> int:
        """
        Поиск страницы с конкретным номером заказа Wildberries
        :param order_number: Номер заказа Wildberries для поиска
        :param znd_number: Номер ЗНД, для которого ищем заказ (для дополнительной проверки)
        :return: Номер страницы или -1, если не найдено
        """
        return self.wb_handler.find_wb_order_page(self.pages, order_number, znd_number)


