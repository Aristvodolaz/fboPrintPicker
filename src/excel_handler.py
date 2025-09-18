import pandas as pd
import logging
import re
import numpy as np

logger = logging.getLogger(__name__)

class ExcelHandler:
    """
    Класс для работы с Excel файлом и поиска соответствий
    """
    def __init__(self):
        self.df = None
        self.znd_column = "ЗНД"
        self.order_column = "Маркировка"
        self.boxes_column = "Кол-во мест"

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
                
            # Проверяем наличие колонки "Кол-во мест", но не обязательно
            if self.boxes_column not in self.df.columns:
                logger.warning(f"Колонка '{self.boxes_column}' не найдена в файле. Будет использовано количество уникальных ЗНД.")
            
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
            
    def get_total_boxes(self) -> int:
        """
        Возвращает общее количество мест (коробов) из колонки "Кол-во мест"
        Если колонка не найдена, возвращает количество уникальных ЗНД
        :return: Общее количество мест
        """
        try:
            if self.df is None:
                raise ValueError("Excel файл не загружен")
                
            # Проверяем наличие колонки "Кол-во мест"
            if self.boxes_column in self.df.columns:
                # Преобразуем значения в числа, заменяя нечисловые значения на 1
                try:
                    # Сначала пробуем преобразовать в числа
                    boxes_values = pd.to_numeric(self.df[self.boxes_column], errors='coerce')
                    # Заменяем NaN на 1
                    boxes_values = boxes_values.fillna(1)
                    # Заменяем отрицательные значения и 0 на 1
                    boxes_values = boxes_values.apply(lambda x: 1 if x <= 0 else x)
                    # Округляем до целых
                    boxes_values = boxes_values.apply(np.ceil).astype(int)
                    
                    total_boxes = int(boxes_values.sum())
                    logger.info(f"Общее количество мест по колонке '{self.boxes_column}': {total_boxes}")
                    return total_boxes
                except Exception as e:
                    logger.error(f"Ошибка при подсчете мест: {str(e)}")
                    # В случае ошибки возвращаем количество уникальных ЗНД
                    unique_znd = len(self.df[self.znd_column].unique())
                    logger.info(f"Используется количество уникальных ЗНД: {unique_znd}")
                    return unique_znd
            else:
                # Если колонка не найдена, возвращаем количество уникальных ЗНД
                unique_znd = len(self.df[self.znd_column].unique())
                logger.info(f"Колонка '{self.boxes_column}' не найдена, используется количество уникальных ЗНД: {unique_znd}")
                return unique_znd
                
        except Exception as e:
            logger.error(f"Ошибка при подсчете общего количества мест: {str(e)}")
            return 0
            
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
