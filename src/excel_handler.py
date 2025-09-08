import pandas as pd
import logging
import re

logger = logging.getLogger(__name__)

class ExcelHandler:
    """
    Класс для работы с Excel файлом и поиска соответствий
    """
    def __init__(self):
        self.df = None
        self.znd_column = "номер ЗНД"
        self.order_column = "номер заказа из ЛК МП "

    def load_excel(self, file_path: str):
        """
        Загрузка Excel файла
        """
        try:
            logger.info(f"Загрузка Excel файла: {file_path}")
            # Читаем все колонки как строки
            self.df = pd.read_excel(file_path, dtype=str)
            logger.debug(f"Загружены колонки: {', '.join(self.df.columns)}")
            
            # Очищаем значения от пробелов
            self.df = self.df.apply(lambda x: x.str.strip() if x.dtype == "object" else x)
            
            # Проверяем наличие необходимых колонок
            if self.znd_column not in self.df.columns:
                raise ValueError(f"Колонка '{self.znd_column}' не найдена в файле")
            if self.order_column not in self.df.columns:
                raise ValueError(f"Колонка '{self.order_column}' не найдена в файле")
            
            # Выводим первые несколько строк для отладки
            logger.debug("Первые строки файла:")
            for _, row in self.df.head().iterrows():
                logger.debug(f"ЗНД: {row[self.znd_column]}, Заказ: {row[self.order_column]}")
                
            logger.info(f"Excel файл успешно загружен. Найдено {len(self.df)} строк")
            
        except Exception as e:
            logger.error(f"Ошибка при загрузке Excel файла: {str(e)}")
            raise

    def find_order_number(self, znd_number: str) -> str:
        """
        Поиск номера заказа по номеру ЗНД
        """
        if self.df is None:
            raise ValueError("Excel файл не загружен")
            
        try:
            # Преобразуем входной номер в строку и очищаем от пробелов
            znd_number = str(znd_number).strip()
            logger.debug(f"Ищем ЗНД: {znd_number}")
            
            # Выводим все значения в колонке для отладки
            logger.debug("Значения в колонке ЗНД:")
            for value in self.df[self.znd_column].values:
                logger.debug(f"- '{value}'")
            
            # Ищем строку с нужным номером ЗНД
            # Приводим значения к строкам и очищаем от пробелов для сравнения
            mask = self.df[self.znd_column].astype(str).str.strip() == znd_number
            row = self.df[mask]
            
            if len(row) == 0:
                raise ValueError(f"Номер ЗНД {znd_number} не найден")
            if len(row) > 1:
                logger.warning(f"Найдено несколько строк с номером ЗНД {znd_number}")
                
            # Получаем номер заказа
            order_number = str(row.iloc[0][self.order_column]).strip()
            logger.debug(f"Для ЗНД {znd_number} найден заказ {order_number}")
            
            return order_number
            
        except Exception as e:
            logger.error(f"Ошибка при поиске номера заказа: {str(e)}")
            raise
            
    def get_order_parts(self, order_number: str) -> tuple:
        """
        Разделяет номер заказа на префикс и суффикс
        :param order_number: Полный номер заказа (например, '4122637/8140')
        :return: Кортеж (префикс, суффикс) или (None, None) если формат неверный
        """
        try:
            # Пытаемся разобрать полный формат XXXXXXX/YYYY
            match = re.search(r'(\d{7})/(\d{4})$', str(order_number))
            if match:
                prefix = match.group(1)
                suffix = match.group(2)
                return prefix, suffix
            else:
                # Если формат не соответствует ожидаемому, возвращаем None
                logger.warning(f"Неверный формат номера заказа: {order_number}")
                return None, None
        except Exception as e:
            logger.error(f"Ошибка при разборе номера заказа: {str(e)}")
            return None, None
