from PIL import Image
import io
import logging

logger = logging.getLogger(__name__)

def _convert_to_hex_line(pixels, width):
    """
    Конвертирует строку пикселей в шестнадцатеричный формат
    """
    hex_line = ""
    for i in range(0, width, 8):
        byte = 0
        for bit in range(8):
            if i + bit < width and pixels[i + bit] == 0:  # черный пиксель
                byte |= (1 << (7 - bit))
        hex_line += f"{byte:02X}"
    return hex_line

def convert_image_to_zpl(image: Image.Image) -> bytes:
    """
    Конвертирует PIL Image в формат ZPL для принтера Zebra
    :param image: PIL Image объект
    :return: bytes с ZPL командами без начала (^XA) и конца (^XZ) формата
    """
    # Конвертируем в черно-белый режим и инвертируем цвета
    image = image.convert('1')
    
    # Получаем размеры
    width, height = image.size
    logger.debug(f"Размер изображения: {width}x{height}")
    
    # Получаем пиксели
    pixels = list(image.getdata())
    
    # Преобразуем в двумерный массив
    pixels_2d = [pixels[i:i + width] for i in range(0, len(pixels), width)]
    
    # Формируем графические данные в формате ZPL
    bytes_per_row = (width + 7) // 8
    total_bytes = bytes_per_row * height
    
    hex_data = []
    for row in pixels_2d:
        hex_line = _convert_to_hex_line(row, width)
        hex_data.append(hex_line)
    
    hex_data = ''.join(hex_data)
    logger.debug(f"Размер графических данных: {len(hex_data)} символов")
    
    # Формируем ZPL команды только для графики, без начала и конца формата
    zpl_commands = [
        # Не указываем позицию объекта, она будет задана в основном коде
        f"~DG000.GRF,{total_bytes},{bytes_per_row},{hex_data}",  # Загрузка графики
        "^XGR:000.GRF,1,1",  # Печать графики, масштаб 1:1
        "^FS"  # Конец поля
    ]
    
    zpl_data = '\n'.join(zpl_commands)
    logger.debug(f"Сгенерированы ZPL команды для графики:\n{zpl_data[:200]}...")
    
    return zpl_data.encode('utf-8')