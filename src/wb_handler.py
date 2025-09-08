from PIL import Image
import logging
import os
import cv2
import numpy as np
import re
import pytesseract
import concurrent.futures

logger = logging.getLogger(__name__)

class WildberriesHandler:
    """
    Класс для распознавания номеров заказов Wildberries в PDF файлах
    """

    def __init__(self):
        # Проверяем наличие Tesseract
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
        
        # Настройки оптимизации
        self.debug_mode = os.environ.get('WB_DEBUG', '0') == '1'
        self.fast_mode = os.environ.get('WB_FAST', '1') == '1'  # По умолчанию включен быстрый режим
        self.use_parallel = os.environ.get('WB_PARALLEL', '1') == '1'  # По умолчанию включена параллельная обработка
        
        # Настройка уровня логирования в зависимости от режима отладки
        if self.debug_mode:
            logger.setLevel(logging.DEBUG)
        else:
            logger.setLevel(logging.INFO)
            
        # Предварительно создаем детектор QR-кодов для повторного использования
        self.qr_detector = cv2.QRCodeDetector()

    def find_wb_order_page(self, pages, order_number: str, znd_number: str = None) -> int:
        """
        Поиск страницы с конкретным номером заказа Wildberries
        :param pages: Список страниц PDF (PIL.Image объекты)
        :param order_number: Номер заказа из Excel (например, '4122637/8140')
        :param znd_number: Номер ЗНД, для которого ищем заказ (для дополнительной проверки)
        :return: Номер страницы или -1, если не найдено
        """
        logger.info(f"Поиск страницы с номером заказа Wildberries: {order_number}")
        if znd_number:
            logger.info(f"Номер ЗНД для проверки: {znd_number}")
        
        # Быстрая проверка первой страницы для WB этикеток с QR-кодами
        if len(pages) > 0 and pages[0] is not None:
            # Быстрая проверка первой страницы
            if self.fast_mode:
                # Конвертируем PIL Image в numpy
                img_np = np.array(pages[0])
                
                # Проверяем наличие текста "WB" в изображении
                try:
                    gray = cv2.cvtColor(img_np, cv2.COLOR_RGB2GRAY)
                    _, binary = cv2.threshold(gray, 150, 255, cv2.THRESH_BINARY)
                    
                    # Используем OCR без ограничения символов
                    pil_img = Image.fromarray(binary)
                    text = pytesseract.image_to_string(pil_img, config='--psm 3 --oem 3')
                    
                    # Если найден текст "WB", пробуем распознать QR-код
                    if "WB" in text or "wb" in text.lower():
                        logger.info(f"Обнаружена этикетка WB на первой странице")
                        
                        try:
                            # Используем предварительно созданный детектор QR-кодов
                            retval, decoded_info, points, straight_qrcode = self.qr_detector.detectAndDecodeMulti(gray)
                            
                            if retval:
                                logger.info(f"Обнаружены QR-коды на этикетке WB: {decoded_info}")
                                
                                # Проверяем, содержит ли QR-код нужный номер заказа
                                for info in decoded_info:
                                    if order_suffix in info or (order_prefix and order_prefix in info):
                                        logger.info(f"QR-код содержит искомый номер заказа: {info}")
                                        return 0  # Сразу возвращаем первую страницу
                        except Exception as qr_error:
                            logger.error(f"Ошибка при обработке QR-кодов: {str(qr_error)}")
                except Exception as e:
                    logger.error(f"Ошибка при быстрой проверке первой страницы: {str(e)}")
            
        # Создаем словарь для хранения найденных страниц и их оценок соответствия
        found_pages = {}
            
        # Извлекаем части номера заказа
        order_suffix = None  # 4 цифры после "/"
        order_prefix = None  # 7 цифр до "/"
        
        # Пытаемся разобрать полный формат XXXXXXX/YYYY
        match = re.search(r'(\d{7})/(\d{4})$', str(order_number))
        if match:
            order_prefix = match.group(1)
            order_suffix = match.group(2)
            logger.debug(f"Извлечен полный номер заказа: {order_prefix}/{order_suffix}")
        else:
            # Если полный формат не найден, пробуем извлечь только суффикс
            match_suffix = re.search(r'/(\d{4})$', str(order_number))
            if match_suffix:
                order_suffix = match_suffix.group(1)
                logger.debug(f"Извлечен только суффикс: {order_suffix}")
                
                # Пробуем найти префикс (7 цифр перед "/")
                match_prefix = re.search(r'(\d{7})/', str(order_number))
                if match_prefix:
                    order_prefix = match_prefix.group(1)
                    logger.debug(f"Извлечен префикс: {order_prefix}")
            else:
                # Если формат не соответствует ожидаемому, попробуем другие варианты
                # Проверяем, есть ли слеш в строке
                if '/' in str(order_number):
                    parts = str(order_number).split('/')
                    if len(parts) == 2:
                        if len(parts[0]) > 0:
                            # Берем первую часть как префикс
                            digits_prefix = re.findall(r'\d', parts[0])
                            if len(digits_prefix) >= 7:
                                order_prefix = ''.join(digits_prefix[-7:])
                                logger.debug(f"Извлечен префикс из альтернативного формата: {order_prefix}")
                        
                        if len(parts[1]) > 0:
                            # Берем последние 4 символа из второй части или всю вторую часть, если она короче
                            order_suffix = parts[1][-4:] if len(parts[1]) >= 4 else parts[1]
                            logger.debug(f"Извлечен суффикс из альтернативного формата: {order_suffix}")
                
                # Если все еще не нашли суффикс
                if not order_suffix:
                    # Просто берем последние 4 цифры из номера заказа
                    digits = re.findall(r'\d', str(order_number))
                    if len(digits) >= 4:
                        order_suffix = ''.join(digits[-4:])
                        logger.debug(f"Извлечены последние 4 цифры из номера: {order_suffix}")
                        
                        # Если есть еще цифры, берем 7 предыдущих как префикс
                        if len(digits) >= 11:  # 7 + 4 = 11
                            order_prefix = ''.join(digits[-11:-4])
                            logger.debug(f"Извлечены 7 цифр префикса из номера: {order_prefix}")
                    else:
                        logger.warning(f"Не удалось извлечь 4 цифры из номера заказа: {order_number}")
                        return -1

        if not order_suffix:
            logger.warning(f"Не удалось извлечь суффикс из номера заказа: {order_number}")
            return -1
            
        logger.debug(f"Искомые 4 цифры (суффикс): {order_suffix}")
        if order_prefix:
            logger.debug(f"Искомые 7 цифр (префикс): {order_prefix}")

        for page_num, page in enumerate(pages):
            try:
                # Проверяем, что страница не None
                if page is None:
                    logger.error(f"Страница {page_num + 1} пустая (None)")
                    continue
                    
                # Поворачиваем страницу на 90 градусов по часовой стрелке
                try:
                    rotated_page = page.rotate(-90, expand=True)
                except Exception as e:
                    logger.error(f"Ошибка при повороте страницы {page_num + 1}: {str(e)}")
                    continue

                # Конвертируем PIL Image в numpy
                img_np = np.array(rotated_page)

                # В градации серого
                gray = cv2.cvtColor(img_np, cv2.COLOR_RGB2GRAY)

                # Проверяем разные части изображения
                height = gray.shape[0]
                width = gray.shape[1]
                
                # Проверяем всю страницу для поиска суффикса и префикса
                # Это особенно важно для первой страницы, где информация может быть в любом месте
                
                # Логируем информацию о размере изображения для отладки
                logger.debug(f"Размер изображения страницы {page_num + 1}: {width}x{height}")
                
                # Специальная обработка для первой страницы (возможно этикетка WB)
                if page_num == 0:
                    # Проверяем на наличие текста "WB" в изображении
                    # Для этого конвертируем в numpy и используем OpenCV
                    img_np_orig = np.array(rotated_page)
                    
                    # Применяем бинаризацию для лучшего выделения текста
                    gray_orig = cv2.cvtColor(img_np_orig, cv2.COLOR_RGB2GRAY)
                    _, binary_orig = cv2.threshold(gray_orig, 150, 255, cv2.THRESH_BINARY)
                    
                    # Сохраняем для отладки только в режиме отладки
                    if self.debug_mode:
                        rotated_page.save(f"debug_original.png")
                        cv2.imwrite("debug_wb_check.png", binary_orig)
                    
                    # Используем OCR без ограничения символов
                    pil_img_orig = Image.fromarray(binary_orig)
                    text_orig = pytesseract.image_to_string(pil_img_orig, config='--psm 3 --oem 3')
                    
                    # Если найден текст "WB", используем специальные параметры
                    if "WB" in text_orig or "wb" in text_orig.lower():
                        logger.info(f"Обнаружена этикетка WB на первой странице")
                        # Используем более агрессивные параметры для WB этикетки
                        clahe = cv2.createCLAHE(clipLimit=3.5, tileGridSize=(3,3))
                    else:
                        # Стандартные параметры для первой страницы
                        clahe = cv2.createCLAHE(clipLimit=3.0, tileGridSize=(4,4))
                else:
                    # Стандартные параметры для остальных страниц
                    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8,8))
                    
                enhanced_full = clahe.apply(gray)
                
                # Применяем размытие по Гауссу для уменьшения шума
                blurred_full = cv2.GaussianBlur(enhanced_full, (5, 5), 0)
                
                # Пробуем разные методы бинаризации для лучшего результата
                # 1. Адаптивный порог
                binary_full = cv2.adaptiveThreshold(blurred_full, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, 
                                                  cv2.THRESH_BINARY, 11, 2)
                                                  
                # 2. Также сохраняем версию с обычной бинаризацией Оцу для сравнения
                _, binary_full_otsu = cv2.threshold(blurred_full, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
                
                    # 3. Для первой страницы дополнительно пробуем инверсную бинаризацию
                if page_num == 0:
                    # Инвертированная бинаризация (для темного текста на светлом фоне)
                    _, binary_full_inv = cv2.threshold(blurred_full, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
                    
                    # Сохраняем для отладки только в режиме отладки
                    if self.debug_mode:
                        cv2.imwrite(f"debug_binary_inv_{page_num + 1}.png", binary_full_inv)
                
                # Конвертируем все версии в PIL Image для OCR
                pil_img_full = Image.fromarray(binary_full)
                pil_img_full_otsu = Image.fromarray(binary_full_otsu)
                
                # Для первой страницы добавляем инверсную версию
                if page_num == 0:
                    pil_img_full_inv = Image.fromarray(binary_full_inv)
                
                # Сохраняем для отладки только первую страницу или если включен режим отладки
                if page_num == 0 or self.debug_mode:
                    debug_path_full = f"debug_full_page_{page_num + 1}.png"
                    pil_img_full.save(debug_path_full)
                    
                    if page_num == 0:
                        debug_path_full_inv = f"debug_full_page_{page_num + 1}_inv.png"
                        pil_img_full_inv.save(debug_path_full_inv)
                
                # OCR всей страницы с оптимизацией для цифр
                # Пробуем разные режимы PSM для лучшего результата
                text_full = pytesseract.image_to_string(pil_img_full, config='--psm 6 --oem 3 -c tessedit_char_whitelist=0123456789')
                text_full_otsu = pytesseract.image_to_string(pil_img_full_otsu, config='--psm 6 --oem 3 -c tessedit_char_whitelist=0123456789')
                
                # Для первой страницы добавляем OCR инверсной версии
                if page_num == 0:
                    text_full_inv = pytesseract.image_to_string(pil_img_full_inv, config='--psm 6 --oem 3 -c tessedit_char_whitelist=0123456789')
                    logger.debug(f"Распознанный текст на первой странице (инверсная версия):\n{text_full_inv}")
                
                # Пробуем режим PSM 3 (полная автоматическая сегментация) для всех страниц
                text_full_psm3 = pytesseract.image_to_string(pil_img_full, config='--psm 3 --oem 3 -c tessedit_char_whitelist=0123456789')
                text_full += "\n" + text_full_psm3
                
                # Добавляем текст из инверсной версии для первой страницы
                if page_num == 0:
                    text_full += "\n" + text_full_inv
                
                # Для первой страницы делаем специальную обработку для WB этикеток
                if page_num == 0:
                    # Оптимизация: выполняем дополнительные проверки только для первой страницы
                    # и только если не найдены нужные цифры в основном режиме
                    found_suffix = order_suffix in text_full or order_suffix in text_full_otsu
                    found_prefix = order_prefix and (order_prefix in text_full or order_prefix in text_full_otsu)
                    
                    # Если не нашли ни префикс, ни суффикс, пробуем дополнительные режимы
                    if not (found_suffix or found_prefix):
                        # Пробуем режим PSM 11 (разреженный текст с OSD)
                        text_full_psm11 = pytesseract.image_to_string(pil_img_full, config='--psm 11 --oem 3 -c tessedit_char_whitelist=0123456789')
                        logger.debug(f"Распознанный текст на первой странице (PSM 11):\n{text_full_psm11}")
                        text_full += "\n" + text_full_psm11
                        
                        # Пробуем режим PSM 12 (разреженный текст)
                        text_full_psm12 = pytesseract.image_to_string(pil_img_full, config='--psm 12 --oem 3 -c tessedit_char_whitelist=0123456789')
                        logger.debug(f"Распознанный текст на первой странице (PSM 12):\n{text_full_psm12}")
                        text_full += "\n" + text_full_psm12
                    
                    # Также пробуем без ограничения символов для поиска текста "WB"
                    text_full_all = pytesseract.image_to_string(pil_img_full, config='--psm 3 --oem 3')
                    
                    # Специальная обработка для WB этикеток
                    if "WB" in text_full_all or "wb" in text_full_all.lower():
                        logger.info(f"Обнаружена этикетка WB на первой странице")
                        
                        # Дополнительная обработка для этикеток WB
                        # Пробуем использовать детектор QR-кодов
                        try:
                            # Используем предварительно созданный детектор QR-кодов
                            retval, decoded_info, points, straight_qrcode = self.qr_detector.detectAndDecodeMulti(gray)
                            
                            if retval:
                                logger.info(f"Обнаружены QR-коды на этикетке WB: {decoded_info}")
                                
                                # Проверяем, содержит ли QR-код нужный номер заказа
                                for info in decoded_info:
                                    if order_suffix in info or (order_prefix and order_prefix in info):
                                        logger.info(f"QR-код содержит искомый номер заказа: {info}")
                                        found_pages[page_num] = {
                                            "score": 200,  # Высокий приоритет для QR-кода
                                            "details": f"QR-код с номером заказа: {info}",
                                            "suffix_match": True,
                                            "exact_suffix_match": True,
                                            "prefix_match": True
                                        }
                                        return page_num  # Сразу возвращаем страницу с QR-кодом
                        except Exception as qr_error:
                            logger.error(f"Ошибка при обработке QR-кодов: {str(qr_error)}")
                            
                    # Сохраняем оригинальное изображение только в режиме отладки
                    debug_mode = os.environ.get('WB_DEBUG', '0') == '1'
                    if debug_mode:
                        original_page = pages[page_num]
                        original_page.save(f"debug_original_page_{page_num + 1}.png")
                logger.debug(f"Распознанный текст на полной странице {page_num + 1}:\n{text_full}")
                
                # Также проверяем нижнюю часть изображения (30% высоты) для более детального анализа
                bottom_section = gray[int(height * 0.7):, :]
                
                # Улучшаем контраст изображения
                enhanced = clahe.apply(bottom_section)
                
                # Применяем размытие по Гауссу для уменьшения шума
                blurred = cv2.GaussianBlur(enhanced, (5, 5), 0)
                
                # Бинаризация с адаптивным порогом
                binary = cv2.adaptiveThreshold(blurred, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, 
                                             cv2.THRESH_BINARY, 11, 2)

                # В PIL
                pil_img = Image.fromarray(binary)

                # Сохраняем для отладки только в режиме отладки
                if page_num == 0 or self.debug_mode:
                    debug_path = f"debug_rotated_page_{page_num + 1}.png"
                    pil_img.save(debug_path)
                    logger.debug(f"Сохранено отладочное изображение: {debug_path}")

                # OCR - используем оптимальные настройки для распознавания цифр
                text = pytesseract.image_to_string(pil_img, config='--psm 6 --oem 3 -c tessedit_char_whitelist=0123456789')
                logger.debug(f"Распознанный текст на странице {page_num + 1}:\n{text}")

                # Извлекаем числа из текста нижней части страницы
                found_codes_3 = re.findall(r'\d{3}', text)
                found_codes_4 = re.findall(r'\d{4}', text)
                found_codes_5 = re.findall(r'\d{5}', text)
                found_codes_7 = re.findall(r'\d{7}', text)  # Для поиска 7-значного префикса
                found_codes_8 = re.findall(r'\d{8}', text)  # На случай если распознано с лишней цифрой
                
                # Также извлекаем числа из полного текста страницы (обе версии бинаризации)
                full_codes_3 = re.findall(r'\d{3}', text_full)
                full_codes_4 = re.findall(r'\d{4}', text_full)
                full_codes_5 = re.findall(r'\d{5}', text_full)
                full_codes_7 = re.findall(r'\d{7}', text_full)
                full_codes_8 = re.findall(r'\d{8}', text_full)
                
                # Добавляем коды из версии с бинаризацией Оцу
                full_codes_3.extend(re.findall(r'\d{3}', text_full_otsu))
                full_codes_4.extend(re.findall(r'\d{4}', text_full_otsu))
                full_codes_5.extend(re.findall(r'\d{5}', text_full_otsu))
                full_codes_7.extend(re.findall(r'\d{7}', text_full_otsu))
                full_codes_8.extend(re.findall(r'\d{8}', text_full_otsu))
                
                # Для первой страницы добавляем коды из инверсной версии
                if page_num == 0:
                    full_codes_3.extend(re.findall(r'\d{3}', text_full_inv))
                    full_codes_4.extend(re.findall(r'\d{4}', text_full_inv))
                    full_codes_5.extend(re.findall(r'\d{5}', text_full_inv))
                    full_codes_7.extend(re.findall(r'\d{7}', text_full_inv))
                    full_codes_8.extend(re.findall(r'\d{8}', text_full_inv))
                
                # Объединяем все найденные коды для суффикса (4 цифры)
                found_codes = found_codes_4.copy()  # Основной формат - 4 цифры
                found_codes.extend(full_codes_4)    # Добавляем коды из полной страницы
                
                # Добавляем 5-значные числа, из которых можно извлечь нужные 4 цифры
                for code in found_codes_5:
                    found_codes.append(code[:4])  # Первые 4 цифры
                    found_codes.append(code[1:])  # Последние 4 цифры
                for code in full_codes_5:
                    found_codes.append(code[:4])  # Первые 4 цифры
                    found_codes.append(code[1:])  # Последние 4 цифры
                
                # Для 3-значных чисел проверяем, могут ли они быть частью искомого кода
                if order_suffix and order_suffix.startswith('0'):
                    # Если искомый код начинается с 0, проверяем 3-значные числа
                    no_leading_zero = order_suffix.lstrip('0')
                    if len(no_leading_zero) == 3:
                        found_codes.extend(found_codes_3)
                        found_codes.extend(full_codes_3)
                
                # Собираем все найденные 7-значные коды для префикса
                found_prefixes = found_codes_7.copy()
                found_prefixes.extend(full_codes_7)  # Добавляем коды из полной страницы
                
                # Добавляем 8-значные числа, из которых можно извлечь нужные 7 цифр
                for code in found_codes_8:
                    found_prefixes.append(code[:7])  # Первые 7 цифр
                    found_prefixes.append(code[1:8])  # 7 цифр начиная со второй позиции
                for code in full_codes_8:
                    found_prefixes.append(code[:7])  # Первые 7 цифр
                    found_prefixes.append(code[1:8])  # 7 цифр начиная со второй позиции
                
                # Удаляем дубликаты
                found_codes = list(set(found_codes))
                found_prefixes = list(set(found_prefixes))
                
                logger.debug(f"Найденные коды суффикса: {found_codes}")
                logger.debug(f"Найденные коды префикса: {found_prefixes}")
                
                # Оценка соответствия для текущей страницы
                match_score = 0
                match_details = []
                
                # Проверяем наличие суффикса в найденных кодах
                suffix_match = False
                exact_suffix_match = False
                if order_suffix in found_codes:
                    logger.info(f"Найден номер заказа (суффикс) {order_suffix} на странице {page_num + 1}")
                    suffix_match = True
                    exact_suffix_match = True
                    match_score += 100  # Увеличиваем вес суффикса, так как это критически важная часть
                    match_details.append(f"суффикс {order_suffix}")
                
                # Дополнительная проверка - ищем с ведущими нулями, которые могли быть пропущены
                if order_suffix.startswith('0') and not suffix_match:
                    no_leading_zero = order_suffix.lstrip('0')
                    if no_leading_zero and no_leading_zero in found_codes:
                        logger.info(f"Найден номер заказа {no_leading_zero} (без ведущих нулей) на странице {page_num + 1}")
                        suffix_match = True
                        match_score += 70  # Немного ниже оценка, так как это не точное совпадение
                        match_details.append(f"суффикс без ведущих нулей {no_leading_zero}")
                
                # Проверяем наличие префикса
                prefix_match = False
                if order_prefix and found_prefixes and order_prefix in found_prefixes:
                    logger.info(f"Найден номер заказа (префикс) {order_prefix} на странице {page_num + 1}")
                    prefix_match = True
                    match_score += 50
                    match_details.append(f"префикс {order_prefix}")
                
                # Если есть совпадение, сохраняем страницу и оценку
                if suffix_match or prefix_match:
                    # Если совпали и префикс, и суффикс - это идеальное совпадение
                    if suffix_match and prefix_match:
                        match_score += 100  # Бонус за полное совпадение
                        logger.info(f"Найден полный номер заказа {order_prefix}/{order_suffix} на странице {page_num + 1}")
                    
                    # Сохраняем информацию о странице
                    found_pages[page_num] = {
                        "score": match_score,
                        "details": ", ".join(match_details),
                        "suffix_match": suffix_match,
                        "exact_suffix_match": exact_suffix_match,
                        "prefix_match": prefix_match
                    }
                    
                    # Если это идеальное совпадение с точным суффиксом, можем сразу вернуть страницу
                    if exact_suffix_match and prefix_match:
                        logger.info(f"Найдено идеальное совпадение с точным суффиксом на странице {page_num + 1}")
                        return page_num
                
                # Проверяем верхнюю часть изображения только если не нашли точное совпадение
                # Оптимизация: проверяем верхнюю часть только если не нашли точное совпадение в основной части
                if not (exact_suffix_match and prefix_match):
                    try:
                        # Берем верхнюю часть
                        top_section = gray[:int(height * 0.3), :]
                        
                        # Улучшаем контраст
                        enhanced_top = clahe.apply(top_section)
                        blurred_top = cv2.GaussianBlur(enhanced_top, (5, 5), 0)
                        binary_top = cv2.adaptiveThreshold(blurred_top, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, 
                                                     cv2.THRESH_BINARY, 11, 2)
                            
                        # В PIL
                        pil_img_top = Image.fromarray(binary_top)
                        
                        # Сохраняем для отладки только в режиме отладки
                        if page_num == 0 or self.debug_mode:
                            debug_path_top = f"debug_rotated_page_{page_num + 1}_top.png"
                            pil_img_top.save(debug_path_top)
                        
                        # OCR
                        text_top = pytesseract.image_to_string(pil_img_top, config='--psm 6 --oem 3 -c tessedit_char_whitelist=0123456789')
                        logger.debug(f"Распознанный текст в верхней части страницы {page_num + 1}:\n{text_top}")
                            
                        # Извлекаем все числа разной длины для верхней части
                        top_codes_4 = re.findall(r'\d{4}', text_top)  # Для суффикса
                        top_codes_7 = re.findall(r'\d{7}', text_top)  # Для префикса
                            
                        # Оценка соответствия для верхней части страницы
                        top_match_score = 0
                        top_match_details = []
                            
                        # Проверяем наличие суффикса
                        top_suffix_match = False
                        top_exact_suffix_match = False
                        if order_suffix in top_codes_4:
                            logger.info(f"Найден номер заказа (суффикс) {order_suffix} в верхней части страницы {page_num + 1}")
                            top_suffix_match = True
                            top_exact_suffix_match = True
                            top_match_score += 100  # Увеличиваем вес суффикса
                            top_match_details.append(f"суффикс {order_suffix} (верх)")
                        elif order_suffix.startswith('0') and order_suffix.lstrip('0') in top_codes_4:
                            logger.info(f"Найден номер заказа (суффикс без ведущих нулей) {order_suffix.lstrip('0')} в верхней части страницы {page_num + 1}")
                            top_suffix_match = True
                            top_match_score += 70
                            top_match_details.append(f"суффикс без ведущих нулей {order_suffix.lstrip('0')} (верх)")
                            
                        # Проверяем наличие префикса
                        top_prefix_match = False
                        if order_prefix and order_prefix in top_codes_7:
                            logger.info(f"Найден номер заказа (префикс) {order_prefix} в верхней части страницы {page_num + 1}")
                            top_prefix_match = True
                            top_match_score += 50
                            top_match_details.append(f"префикс {order_prefix} (верх)")
                            
                        # Если есть совпадение, сохраняем или обновляем информацию о странице
                        if top_suffix_match or top_prefix_match:
                            # Если совпали и префикс, и суффикс - это идеальное совпадение
                            if top_suffix_match and top_prefix_match:
                                top_match_score += 100  # Бонус за полное совпадение
                                logger.info(f"Найден полный номер заказа {order_prefix}/{order_suffix} в верхней части страницы {page_num + 1}")
                            
                            # Если страница уже в списке найденных, обновляем оценку
                            if page_num in found_pages:
                                found_pages[page_num]["score"] += top_match_score
                                found_pages[page_num]["details"] += ", " + ", ".join(top_match_details)
                                found_pages[page_num]["suffix_match"] = found_pages[page_num]["suffix_match"] or top_suffix_match
                                found_pages[page_num]["exact_suffix_match"] = found_pages[page_num].get("exact_suffix_match", False) or top_exact_suffix_match
                                found_pages[page_num]["prefix_match"] = found_pages[page_num]["prefix_match"] or top_prefix_match
                            else:
                                # Сохраняем информацию о странице
                                found_pages[page_num] = {
                                    "score": top_match_score,
                                    "details": ", ".join(top_match_details),
                                    "suffix_match": top_suffix_match,
                                    "exact_suffix_match": top_exact_suffix_match,
                                    "prefix_match": top_prefix_match
                                }
                            
                            # Если это идеальное совпадение с точным суффиксом, можем сразу вернуть страницу
                            if top_exact_suffix_match and top_prefix_match:
                                logger.info(f"Найдено идеальное совпадение с точным суффиксом в верхней части страницы {page_num + 1}")
                                return page_num
                    except Exception as e:
                        logger.error(f"Ошибка при обработке верхней части страницы {page_num + 1}: {str(e)}")
                        # Продолжаем выполнение, так как это дополнительная проверка

            except Exception as e:
                logger.error(f"Ошибка при обработке страницы {page_num + 1}: {str(e)}")
                continue

        # Если мы дошли до этого места, значит идеального совпадения не нашли
        # Проверяем, были ли найдены какие-то совпадения
        if found_pages:
            # Сначала ищем страницы с точным совпадением суффикса
            exact_suffix_pages = {page: info for page, info in found_pages.items() 
                                if info.get("exact_suffix_match", False)}
            
            if exact_suffix_pages:
                # Если есть страницы с точным совпадением суффикса, выбираем лучшую из них
                sorted_exact_pages = sorted(exact_suffix_pages.items(), 
                                          key=lambda x: x[1]["score"], reverse=True)
                best_page = sorted_exact_pages[0][0]
                best_score = sorted_exact_pages[0][1]["score"]
                best_details = sorted_exact_pages[0][1]["details"]
                logger.info(f"Найдено точное совпадение суффикса на странице {best_page + 1} с оценкой {best_score}: {best_details}")
            else:
                # Если нет страниц с точным совпадением суффикса, используем обычную сортировку по оценке
                sorted_pages = sorted(found_pages.items(), key=lambda x: x[1]["score"], reverse=True)
                best_page = sorted_pages[0][0]
                best_score = sorted_pages[0][1]["score"]
                best_details = sorted_pages[0][1]["details"]
                logger.info(f"Лучшее совпадение найдено на странице {best_page + 1} с оценкой {best_score}: {best_details}")
            
                # Если у нас есть номер ЗНД для дополнительной проверки, используем его
                if znd_number:
                    # Проверяем, есть ли соответствие между номером ЗНД и найденным номером заказа
                    # Это может быть полезно, если в Excel есть ошибки или неточности
                    logger.info(f"Выбрана страница {best_page + 1} для номера заказа {order_number} (ЗНД: {znd_number})")
                    
                    # Дополнительная проверка - если у нас есть несколько страниц с точным совпадением суффикса
                    if len(exact_suffix_pages) > 1:
                        logger.warning(f"Найдено несколько страниц с точным совпадением суффикса {order_suffix}. "
                                      f"Выбрана страница с наивысшей оценкой: {best_page + 1}")
                        
                    # Проверяем содержимое выбранной страницы перед возвратом
                    try:
                        # Получаем содержимое выбранной страницы для дополнительной проверки
                        page = pages[best_page]
                        img_np = np.array(page)
                        gray = cv2.cvtColor(img_np, cv2.COLOR_RGB2GRAY)
                        
                        # Улучшаем контраст
                        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8,8))
                        enhanced = clahe.apply(gray)
                        
                        # Применяем бинаризацию
                        _, binary = cv2.threshold(enhanced, 128, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)
                        
                        # Конвертируем в PIL Image для OCR
                        pil_img = Image.fromarray(binary)
                        
                        # OCR всей страницы
                        text = pytesseract.image_to_string(pil_img, config='--psm 6 --oem 3')
                        
                        # Проверяем, содержит ли страница ожидаемый номер заказа
                        if order_suffix in text:
                            logger.info(f"Подтверждено: страница {best_page + 1} содержит суффикс {order_suffix}")
                        elif order_prefix and order_prefix in text:
                            logger.info(f"Подтверждено: страница {best_page + 1} содержит префикс {order_prefix}")
                        else:
                            # Если на странице не найден ни префикс, ни суффикс, выводим предупреждение
                            logger.warning(f"Внимание: на выбранной странице {best_page + 1} не найден полный номер заказа {order_number}")
                    except Exception as e:
                        logger.error(f"Ошибка при проверке содержимого страницы {best_page + 1}: {str(e)}")
            
            return best_page
        
        logger.warning(f"Номер заказа Wildberries {order_number} (суффикс {order_suffix}) не найден в документе")
        return -1
