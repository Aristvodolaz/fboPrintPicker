class LabelTemplate:
    """
    Класс для создания шаблонов этикеток
    """
    def __init__(self):
        # Размеры этикетки 48×50 мм
        self.width_mm = 48
        self.height_mm = 50
        self.dpmm = 8  # dots per millimeter для GX420d (203 dpi)
        
        # Конвертируем размеры в точки
        self.width_dots = int(self.width_mm * self.dpmm)
        self.height_dots = int(self.height_mm * self.dpmm)

    def create_basic_label(self, qr_data: str, product_info: dict) -> bytes:
        """
        Создание базового шаблона этикетки
        :param qr_data: Данные для QR-кода
        :param product_info: Информация о товаре
        :return: ZPL команды в виде bytes
        """
        # Начало этикетки
        zpl_commands = [
            "^XA",  # Начало формата
            f"^PW{self.width_dots}",  # Ширина печати
            "^LH0,0",  # Начальная позиция
            "^CI28",  # Кодировка (Unicode)
            
            # QR код (позиция будет уточнена)
            "^FO10,10",  # Положение объекта
            "^BQ,2,4",  # QR код: Q=QR-Code, 2=размер (1-10), 4=уровень коррекции ошибок
            f"^FDQA,{qr_data}^FS",  # QA=автоматическое масштабирование
        ]
        
        # Добавляем информацию о товаре
        y_pos = 10
        for key, value in product_info.items():
            zpl_commands.extend([
                f"^FO200,{y_pos}",  # Положение текста
                "^A0N,20,20",  # Шрифт и размер
                f"^FD{key}: {value}^FS"  # Текст
            ])
            y_pos += 30
        
        # Конец этикетки
        zpl_commands.append("^XZ")
        
        return "\n".join(zpl_commands).encode('utf-8')

    def create_wb_label(self, qr_data: str, product_info: dict) -> bytes:
        """
        Создание шаблона этикетки Wildberries
        :param qr_data: Данные для QR-кода
        :param product_info: Информация о товаре
        :return: ZPL команды в виде bytes
        """
        # Вычисляем центр этикетки
        center_x = self.width_dots // 2
        
        # Начало этикетки
        zpl_commands = [
            "^XA",  # Начало формата
            f"^PW{self.width_dots}",  # Ширина печати
            "^LH0,0",  # Начальная позиция
            "^CI28",  # Кодировка (Unicode)
            "^BY2",  # Установка параметров штрих-кода
            
            # Маленькие QR коды по бокам сверху
            "^FO10,10",  # Левый QR
            "^BQ,2,4",
            f"^FDQA,{qr_data}^FS",
            
            f"^FO{self.width_dots - 90},10",  # Правый QR
            "^BQ,2,4",
            f"^FDQA,{qr_data}^FS",
            
            # Текст WB в центре (розовый)
            f"^FO{center_x - 50},40",
            "^A0N,60,60",
            "^FR^FDWB^FS",  # FR для инверсии цвета
            
            # Основной QR код (центральный)
            f"^FO{center_x - 100},100",  # Центрируем QR-код
            "^BQ,2,6",  # Увеличенный размер QR
            f"^FDQA,{qr_data}^FS",
            
            # Штрих-коды по бокам
            "^FO10,100^GB80,150,2^FS",  # Левый
            f"^FO{self.width_dots - 90},100^GB80,150,2^FS",  # Правый
            
            # Маленький QR код слева внизу
            "^FO10,270",
            "^BQ,2,4",
            f"^FDQA,{qr_data}^FS",
            
            # Номер внизу
            f"^FO{center_x - 50},300",
            "^A0N,40,40",
            "^FD{qr_data}^FS",
        ]
        
        # Конец этикетки
        zpl_commands.append("^XZ")
        
        return "\n".join(zpl_commands).encode('utf-8')
