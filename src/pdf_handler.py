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
        
        # Кэш для результатов OCR
        self.ocr_cache = {}
        
        # Максимальный размер кэша
        self.max_cache_size = 1000
        
        # Флаг для использования параллельной обработки
        self.use_parallel = os.environ.get('YANDEX_PARALLEL', '1') == '1'  # По умолчанию включена
        
        # Настройки OCR для разных сценариев
        self.ocr_config_fast = '--psm 6 --oem 3'
        self.ocr_config_normal = '--psm 3 --oem 3'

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
                
    def get_image_hash(self, img):
        """
        Создает простой хеш изображения для использования в качестве ключа кэша
        :param img: Изображение в формате numpy array
        :return: Строковый хеш изображения
        """
        # Уменьшаем изображение до 32x32 и преобразуем в черно-белое для создания хеша
        small = cv2.resize(img, (32, 32))
        _, small_bw = cv2.threshold(small, 128, 255, cv2.THRESH_BINARY)
        # Создаем хеш на основе значений пикселей
        return str(hash(small_bw.tobytes()))
    
    def perform_ocr(self, img, config=None):
        """
        Выполняет OCR с кэшированием результатов
        :param img: Изображение для OCR (PIL.Image)
        :param config: Конфигурация для Tesseract
        :return: Распознанный текст
        """
        import pytesseract
        
        if config is None:
            config = self.ocr_config_fast
            
        # Конвертируем PIL Image в numpy array для хеширования
        img_np = np.array(img)
        
        # Создаем ключ для кэша на основе хеша изображения и конфигурации
        cache_key = f"{self.get_image_hash(img_np)}_{config}"
        
        # Проверяем, есть ли результат в кэше
        if cache_key in self.ocr_cache:
            logger.debug("Использован кэшированный результат OCR")
            return self.ocr_cache[cache_key]
        
        # Если результата нет в кэше, выполняем OCR
        text = pytesseract.image_to_string(img, config=config)
        
        # Сохраняем результат в кэше
        if len(self.ocr_cache) >= self.max_cache_size:
            # Если кэш переполнен, очищаем его частично
            keys_to_remove = list(self.ocr_cache.keys())[:self.max_cache_size // 2]
            for key in keys_to_remove:
                del self.ocr_cache[key]
                
        self.ocr_cache[cache_key] = text
        return text
        
    def preprocess_image(self, img_np, enhance_contrast=True):
        """
        Предварительная обработка изображения для улучшения качества OCR
        :param img_np: Изображение в формате numpy array
        :param enhance_contrast: Флаг для усиления контраста
        :return: Обработанное изображение в формате numpy array
        """
        # Конвертируем в оттенки серого, если изображение цветное
        if len(img_np.shape) == 3 and img_np.shape[2] == 3:
            gray = cv2.cvtColor(img_np, cv2.COLOR_RGB2GRAY)
        else:
            gray = img_np
            
        # Применяем CLAHE для улучшения контраста
        if enhance_contrast:
            clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8,8))
            gray = clahe.apply(gray)
            
        # Применяем размытие по Гауссу для уменьшения шума
        blurred = cv2.GaussianBlur(gray, (5, 5), 0)
        
        # Применяем пороговое значение для получения черно-белого изображения
        _, binary = cv2.threshold(blurred, 128, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)
        
        return binary

    def _process_fbs_page(self, page_data, order_number_clean, order_parts):
        """
        Обработка одной страницы для поиска номера заказа
        :param page_data: Кортеж (номер_страницы, изображение_страницы)
        :param order_number_clean: Очищенный номер заказа (только цифры)
        :param order_parts: Части номера заказа для поиска с дефисами
        :return: Номер страницы, если найден номер заказа, иначе None
        """
        page_num, page = page_data
        
        try:
            # Конвертируем PIL Image в массив numpy
            img_np = np.array(page)
            
            # Быстрая проверка: если это страница с QR-кодом, обрабатываем её особым образом
            try:
                # Используем детектор QR-кодов для быстрой проверки
                gray = cv2.cvtColor(img_np, cv2.COLOR_RGB2GRAY)
                qr_detector = cv2.QRCodeDetector()
                retval, decoded_info, _, _ = qr_detector.detectAndDecodeMulti(gray)
                
                if retval:
                    logger.info(f"Обнаружены QR-коды на странице {page_num + 1}: {decoded_info}")
                    
                    # Проверяем, содержит ли QR-код нужный номер заказа
                    for info in decoded_info:
                        if order_number_clean in info:
                            logger.info(f"QR-код содержит искомый номер заказа: {info}")
                            return page_num
            except Exception as qr_error:
                logger.debug(f"QR-код не обнаружен на странице {page_num + 1}: {str(qr_error)}")
            
            # Используем оптимизированную предобработку изображения
            binary = self.preprocess_image(img_np, enhance_contrast=True)
            
            # Обрезаем верхнюю часть изображения (где находится номер заказа)
            height = binary.shape[0]
            top_section = binary[:int(height * 0.3), :]
            
            # Конвертируем обратно в PIL Image для OCR
            top_pil = Image.fromarray(top_section)
            
            # Распознаем текст с кэшированием (быстрый режим)
            text = self.perform_ocr(top_pil, config=self.ocr_config_fast)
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
            if len(order_parts) > 1:
                order_with_dashes = "-".join(order_parts)
                if order_with_dashes in text_clean:
                    logger.info(f"Найден номер заказа (с дефисами) на странице {page_num + 1}")
                    return page_num
            
            # Если не нашли в верхней части, пробуем более детальный анализ
            # Применяем OCR с другими настройками для повышения точности
            text_normal = self.perform_ocr(top_pil, config=self.ocr_config_normal)
            text_clean_normal = re.sub(r'[^0-9\-]', '', text_normal)
            text_nums_only_normal = "".join(re.findall(r'\d+', text_clean_normal))
            
            # Проверяем результаты детального анализа
            if order_number_clean in text_nums_only_normal:
                logger.info(f"Найден номер заказа (детальный анализ) на странице {page_num + 1}")
                return page_num
                
            # Проверяем с дефисами в детальном анализе
            if len(order_parts) > 1:
                order_with_dashes = "-".join(order_parts)
                if order_with_dashes in text_clean_normal:
                    logger.info(f"Найден номер заказа с дефисами (детальный анализ) на странице {page_num + 1}")
                    return page_num
                    
            return None
            
        except Exception as e:
            logger.error(f"Ошибка при обработке страницы {page_num + 1}: {str(e)}")
            return None
            
    def find_fbs_code_page(self, order_number: str, skip_pages=None) -> int:
        """
        Поиск страницы с конкретным номером заказа
        :param order_number: Номер заказа для поиска (например, '43922298-1010-1')
        :param skip_pages: Список страниц, которые нужно пропустить при поиске
        :return: Номер страницы или -1, если не найдено
        """
        if skip_pages is None:
            skip_pages = []
            
        logger.info(f"Поиск страницы с номером заказа: {order_number}")

        # Очищаем номер заказа от возможных пробелов и дефисов
        order_number_clean = "".join(re.findall(r'\d+', str(order_number)))
        logger.debug(f"Очищенный номер заказа: {order_number_clean}")
        
        # Получаем части номера заказа для поиска с дефисами
        order_parts = re.findall(r'\d+', order_number)
        
        # Создаем список страниц для обработки, исключая пропускаемые
        pages_to_process = [(i, page) for i, page in enumerate(self.pages) if i not in skip_pages]
        
        # Если нет страниц для обработки, возвращаем -1
        if not pages_to_process:
            logger.warning("Нет страниц для обработки")
            return -1
        
        # Обрабатываем страницы параллельно, если включен соответствующий режим
        if self.use_parallel and len(pages_to_process) > 1:
            logger.info(f"Используем параллельную обработку для {len(pages_to_process)} страниц")
            import concurrent.futures
            
            with concurrent.futures.ThreadPoolExecutor(max_workers=min(os.cpu_count(), len(pages_to_process))) as executor:
                # Запускаем обработку страниц параллельно
                future_to_page = {executor.submit(self._process_fbs_page, page_data, order_number_clean, order_parts): page_data[0] 
                                  for page_data in pages_to_process}
                
                # Получаем результаты по мере их готовности
                for future in concurrent.futures.as_completed(future_to_page):
                    page_num = future_to_page[future]
                    try:
                        result = future.result()
                        if result is not None:
                            # Нашли страницу с номером заказа
                            return result
                    except Exception as e:
                        logger.error(f"Ошибка при обработке страницы {page_num + 1}: {str(e)}")
        else:
            # Последовательная обработка страниц
            for page_data in pages_to_process:
                result = self._process_fbs_page(page_data, order_number_clean, order_parts)
                if result is not None:
                    # Нашли страницу с номером заказа
                    return result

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
        
    def _process_fbs_all_pages(self, page_data, order_number_clean, order_parts):
        """
        Обработка одной страницы для поиска номера заказа (для find_all_fbs_code_pages)
        :param page_data: Кортеж (номер_страницы, изображение_страницы)
        :param order_number_clean: Очищенный номер заказа (только цифры)
        :param order_parts: Части номера заказа для поиска с дефисами
        :return: Номер страницы, если найден номер заказа, иначе None
        """
        page_num, page = page_data
        
        try:
            # Конвертируем PIL Image в массив numpy
            img_np = np.array(page)
            
            # Быстрая проверка: если это страница с QR-кодом, обрабатываем её особым образом
            try:
                # Используем детектор QR-кодов для быстрой проверки
                gray = cv2.cvtColor(img_np, cv2.COLOR_RGB2GRAY)
                qr_detector = cv2.QRCodeDetector()
                retval, decoded_info, _, _ = qr_detector.detectAndDecodeMulti(gray)
                
                if retval:
                    logger.info(f"Обнаружены QR-коды на странице {page_num + 1}: {decoded_info}")
                    
                    # Проверяем, содержит ли QR-код нужный номер заказа
                    for info in decoded_info:
                        if order_number_clean in info:
                            logger.info(f"QR-код содержит искомый номер заказа: {info}")
                            return page_num
            except Exception as qr_error:
                logger.debug(f"QR-код не обнаружен на странице {page_num + 1}: {str(qr_error)}")
            
            # Используем оптимизированную предобработку изображения
            binary = self.preprocess_image(img_np, enhance_contrast=True)
            
            # Обрезаем верхнюю часть изображения (где находится номер заказа)
            height = binary.shape[0]
            top_section = binary[:int(height * 0.3), :]
            
            # Конвертируем обратно в PIL Image для OCR
            top_pil = Image.fromarray(top_section)
            
            # Распознаем текст с кэшированием (быстрый режим)
            text = self.perform_ocr(top_pil, config=self.ocr_config_fast)
            logger.debug(f"Распознанный текст на странице {page_num + 1}:\n{text}")
            
            # Очищаем текст от всего кроме цифр и дефисов
            text_clean = re.sub(r'[^0-9\-]', '', text)
            logger.debug(f"Очищенный текст: {text_clean}")
            
            # Проверяем разные варианты форматирования
            found = False
            text_nums_only = "".join(re.findall(r'\d+', text_clean))
            if order_number_clean in text_nums_only:
                logger.info(f"Найден номер заказа на странице {page_num + 1}")
                found = True
                
            # Проверяем с дефисами
            if not found and len(order_parts) > 1:
                order_with_dashes = "-".join(order_parts)
                if order_with_dashes in text_clean:
                    logger.info(f"Найден номер заказа (с дефисами) на странице {page_num + 1}")
                    found = True
            
            # Если не нашли в верхней части, пробуем более детальный анализ
            if not found:
                # Применяем OCR с другими настройками для повышения точности
                text_normal = self.perform_ocr(top_pil, config=self.ocr_config_normal)
                text_clean_normal = re.sub(r'[^0-9\-]', '', text_normal)
                text_nums_only_normal = "".join(re.findall(r'\d+', text_clean_normal))
                
                # Проверяем результаты детального анализа
                if order_number_clean in text_nums_only_normal:
                    logger.info(f"Найден номер заказа (детальный анализ) на странице {page_num + 1}")
                    found = True
                    
                # Проверяем с дефисами в детальном анализе
                elif len(order_parts) > 1:
                    order_with_dashes = "-".join(order_parts)
                    if order_with_dashes in text_clean_normal:
                        logger.info(f"Найден номер заказа с дефисами (детальный анализ) на странице {page_num + 1}")
                        found = True
                    
            return page_num if found else None
            
        except Exception as e:
            logger.error(f"Ошибка при обработке страницы {page_num + 1}: {str(e)}")
            return None
    
    def find_all_fbs_code_pages(self, order_number: str) -> list:
        """
        Поиск всех страниц с конкретным номером заказа
        :param order_number: Номер заказа для поиска
        :return: Список номеров страниц или пустой список, если не найдено
        """
        logger.info(f"Поиск всех страниц с номером заказа: {order_number}")

        # Очищаем номер заказа от возможных пробелов и дефисов
        order_number_clean = "".join(re.findall(r'\d+', str(order_number)))
        logger.debug(f"Очищенный номер заказа: {order_number_clean}")
        
        # Получаем части номера заказа для поиска с дефисами
        order_parts = re.findall(r'\d+', order_number)
        
        # Создаем список страниц для обработки
        pages_to_process = list(enumerate(self.pages))
        
        # Если нет страниц для обработки, возвращаем пустой список
        if not pages_to_process:
            logger.warning("Нет страниц для обработки")
            return []
        
        found_pages = []
        
        # Обрабатываем страницы параллельно, если включен соответствующий режим
        if self.use_parallel and len(pages_to_process) > 1:
            logger.info(f"Используем параллельную обработку для {len(pages_to_process)} страниц")
            import concurrent.futures
            
            with concurrent.futures.ThreadPoolExecutor(max_workers=min(os.cpu_count(), len(pages_to_process))) as executor:
                # Запускаем обработку страниц параллельно
                results = list(executor.map(
                    lambda page_data: self._process_fbs_all_pages(page_data, order_number_clean, order_parts), 
                    pages_to_process
                ))
                
                # Фильтруем None результаты
                found_pages = [page_num for page_num in results if page_num is not None]
        else:
            # Последовательная обработка страниц
            for page_data in pages_to_process:
                result = self._process_fbs_all_pages(page_data, order_number_clean, order_parts)
                if result is not None:
                    found_pages.append(result)

        if not found_pages:
            logger.warning(f"Номер заказа {order_number} не найден в документе")
        else:
            logger.info(f"Найдено {len(found_pages)} страниц с номером заказа {order_number}: {found_pages}")
            
        return found_pages


