import win32print
import logging

# Настраиваем логирование
logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger(__name__)

class ZebraPrinter:
    """
    Класс для работы с принтером Zebra GX-420D
    """
    def __init__(self, printer_name=None):
        self.printer_name = printer_name if printer_name else "Zebra GX420d"
        if not printer_name:
            self._find_printer()

    def _find_printer(self):
        """
        Поиск принтера в системе
        """
        printers = win32print.EnumPrinters(win32print.PRINTER_ENUM_LOCAL)
        
        # Выводим список всех принтеров для отладки
        print("Доступные принтеры:")
        for printer in printers:
            print(f"- {printer[2]}")
        
        # Сначала пробуем найти точное совпадение
        for printer in printers:
            if self.printer_name.lower() == printer[2].lower():
                self.printer_name = printer[2]
                return
                
        # Если точного совпадения нет, ищем частичное
        for printer in printers:
            if "zebra" in printer[2].lower() or "gx420" in printer[2].lower():
                self.printer_name = printer[2]
                print(f"Найден принтер: {self.printer_name}")
                return
                
        raise Exception(f"Принтер Zebra не найден. Пожалуйста, выберите принтер из списка выше.")

    def print_label(self, label_data: bytes, is_raw_image: bool = False):
        """
        Печать этикетки
        :param label_data: ZPL команды или сырые данные изображения в виде bytes
        :param is_raw_image: True если label_data содержит сырые данные изображения, False для ZPL
        """
        try:
            logger.info(f"Начало печати на принтер: {self.printer_name}")
            logger.debug(f"Размер данных: {len(label_data)} байт")
            logger.debug(f"Тип данных: {'RAW изображение' if is_raw_image else 'ZPL команды'}")
            logger.debug(f"Первые 100 байт данных: {label_data[:100]}")

            # Получаем список принтеров для проверки
            printers = win32print.EnumPrinters(win32print.PRINTER_ENUM_LOCAL)
            logger.info("Доступные принтеры:")
            for printer in printers:
                logger.info(f"- {printer[2]}")

            # Открываем принтер
            logger.debug(f"Открываем принтер: {self.printer_name}")
            handle = win32print.OpenPrinter(self.printer_name)
            
            try:
                # Получаем и логируем информацию о принтере
                printer_info = win32print.GetPrinter(handle, 2)
                logger.info(f"Информация о принтере:")
                logger.info(f"- Статус: {printer_info['Status']}")
                logger.info(f"- Количество заданий: {printer_info['cJobs']}")
                logger.info(f"- Расположение: {printer_info.get('pLocation', 'Не указано')}")
                logger.info(f"- Драйвер: {printer_info.get('pDriverName', 'Не указано')}")

                # Начинаем задание печати
                logger.debug("Начинаем задание печати")
                win32print.StartDocPrinter(handle, 1, ("Label", None, "RAW"))
                
                try:
                    logger.debug("Начинаем страницу")
                    win32print.StartPagePrinter(handle)
                    
                    logger.debug("Отправляем данные на принтер")
                    bytes_written = win32print.WritePrinter(handle, label_data)
                    logger.info(f"Записано байт: {bytes_written} из {len(label_data)}")
                    
                    logger.debug("Завершаем страницу")
                    win32print.EndPagePrinter(handle)
                    
                except Exception as e:
                    logger.error(f"Ошибка при печати страницы: {str(e)}")
                    raise
                finally:
                    logger.debug("Завершаем задание печати")
                    win32print.EndDocPrinter(handle)
                    
            except Exception as e:
                logger.error(f"Ошибка при работе с принтером: {str(e)}")
                raise
            finally:
                logger.debug("Закрываем принтер")
                win32print.ClosePrinter(handle)

            logger.info("Печать успешно завершена")
            
        except Exception as e:
            error_msg = f"Ошибка при печати: {str(e)}"
            logger.error(error_msg)
            raise Exception(error_msg)

    def get_printer_status(self):
        """
        Получение статуса принтера
        :return: Словарь с информацией о статусе принтера
        """
        try:
            handle = win32print.OpenPrinter(self.printer_name)
            try:
                status = win32print.GetPrinter(handle, 2)
                # Определяем статусы принтера
                status_value = status['Status']
                return {
                    'status': status_value,
                    'jobs_count': status['cJobs'],
                    'is_printing': bool(status_value & 0x00000200),  # Printing
                    'is_ready': not bool(status_value & 0x00000400),  # Printer is not busy
                    'is_error': bool(status_value & 0x00000002),  # Error
                    'is_paper_out': bool(status_value & 0x00000010),  # Paper out
                    'is_paper_jam': bool(status_value & 0x00000008),  # Paper jam
                    'is_offline': bool(status_value & 0x00000080),  # Offline
                }
            finally:
                win32print.ClosePrinter(handle)
        except Exception as e:
            raise Exception(f"Ошибка при получении статуса принтера: {str(e)}")
