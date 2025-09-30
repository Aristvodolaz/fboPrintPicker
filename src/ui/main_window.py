from PyQt5.QtWidgets import (QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
                             QPushButton, QLabel, QTextEdit, QMessageBox,
                             QFormLayout, QLineEdit, QGroupBox, QComboBox,
                             QFileDialog, QListWidget, QTabWidget, QGridLayout,
                             QFrame)
from PyQt5.QtCore import QTimer, Qt, QSettings
from PyQt5.QtGui import QMovie
from PyQt5.QtGui import QPixmap
from PIL import Image, ImageEnhance
import tempfile
import os
import logging

# Настраиваем логирование
logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler('printer_debug.log')
    ]
)
logger = logging.getLogger(__name__)

from src.printer.zebra_handler import ZebraPrinter
from src.qr.qr_generator import QRGenerator
from src.printer.zpl_templates import LabelTemplate
from src.pdf_handler import PDFHandler
from src.image_converter import convert_image_to_zpl
from src.excel_handler import ExcelHandler

class MainWindow(QMainWindow):
    """
    Главное окно приложения
    """
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Печать этикеток")
        self.setMinimumSize(1024, 768)  # Увеличиваем минимальный размер окна
        
        # Словарь для отслеживания напечатанных этикеток Яндекс.Маркет
        # Ключ: номер ЗНД, значение: список индексов напечатанных страниц
        self.yandex_printed_labels = {}
        
        # Счетчики коробов
        self.ozon_total_boxes = 0  # Общее количество коробов OZON по плану
        self.ozon_printed_boxes = 0  # Количество напечатанных коробов OZON
        self.wb_total_boxes = 0  # Общее количество коробов Wildberries по плану
        self.wb_printed_boxes = 0  # Количество напечатанных коробов Wildberries
        self.yandex_total_boxes = 0  # Общее количество коробов Яндекс.Маркет по плану
        self.yandex_printed_boxes = 0  # Количество напечатанных коробов Яндекс.Маркет
        
        # Множества для отслеживания уникальных напечатанных ЗНД
        self.ozon_printed_znd = set()
        self.wb_printed_znd = set()
        self.yandex_printed_znd = set()
        
        # Устанавливаем стиль приложения
        self.setStyleSheet("""
            QGroupBox {
                font-weight: bold;
                border: 1px solid #cccccc;
                border-radius: 5px;
                margin-top: 10px;
                padding-top: 10px;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 5px 0 5px;
            }
            QPushButton {
                background-color: #4a86e8;
                color: white;
                border: none;
                border-radius: 3px;
                padding: 5px 10px;
            }
            QPushButton:hover {
                background-color: #3a76d8;
            }
            QPushButton:pressed {
                background-color: #2a66c8;
            }
            QPushButton:disabled {
                background-color: #cccccc;
            }
            QLineEdit {
                border: 1px solid #cccccc;
                border-radius: 3px;
                padding: 3px;
            }
            QTabWidget::pane {
                border: 1px solid #cccccc;
                border-radius: 3px;
            }
            QTabBar::tab {
                background-color: #f0f0f0;
                border: 1px solid #cccccc;
                border-bottom: none;
                border-top-left-radius: 3px;
                border-top-right-radius: 3px;
                padding: 5px 10px;
                margin-right: 2px;
            }
            QTabBar::tab:selected {
                background-color: white;
                border-bottom: 1px solid white;
            }
        """)
        
        # Инициализация компонентов
        self.printer = None
        self.qr_generator = QRGenerator()
        self.template_generator = LabelTemplate()
        self.pdf_handler = PDFHandler()
        self.excel_handler = ExcelHandler()
        
        # Инициализация настроек
        self.settings = QSettings("Komus", "FBO Label Printer")
        
        
        # Переменные для хранения путей к файлам
        self.current_pdf_path = "Файл PDF не загружен"
        self.current_excel_path = "Файл Excel не загружен"
        
        # Компоненты для Яндекс.Маркет
        self.yandex_pdf_handler = PDFHandler()  # Отдельный обработчик для Яндекс.Маркет
        self.yandex_excel_handler = ExcelHandler()  # Отдельный обработчик Excel для Яндекс.Маркет
        
        # Переменные для хранения путей к файлам Яндекс.Маркет
        self.current_yandex_pdf_path = "Файл PDF не загружен"
        self.current_yandex_excel_path = "Файл Excel не загружен"
        
        # Компоненты для Wildberries
        self.wb_pdf_handler = PDFHandler()  # Отдельный обработчик для Wildberries
        self.wb_excel_handler = ExcelHandler()  # Отдельный обработчик Excel для Wildberries
        
        # Переменные для хранения путей к файлам Wildberries
        self.current_wb_pdf_path = "Файл PDF не загружен"
        self.current_wb_excel_path = "Файл Excel не загружен"
        
        # Флаги для отслеживания состояния поиска и QR
        self.is_searching = False
        self.is_qr_scanning = False
        
        # Сообщения о статусе
        self.status_messages = {
            "qr_scanning": "Сканирование QR-кода...",
            "searching": "Поиск этикетки...",
            "processing": "Обработка изображения...",
            "printing": "Печать...",
            "success": "Готово!",
            "error": "Ошибка!"
        }
        
        # Пути к анимированным индикаторам для разных процессов
        # Используем только loading.gif, так как это единственный доступный файл
        self.loader_icons = {
            "qr_scanning": "loading.gif",
            "searching": "loading.gif",
            "processing": "loading.gif",
            "printing": "loading.gif",
            "default": "loading.gif"
        }
        
        # Таймер для автоматического обновления списка принтеров
        self.printer_update_timer = QTimer()
        self.printer_update_timer.timeout.connect(self.update_printer_list)
        self.printer_update_timer.start(5000)  # Обновление каждые 5 секунд
        
        # Настройка UI
        self.setup_ui()
        
        # Сразу обновляем список принтеров
        self.update_printer_list()
        
        # Загружаем сохраненные настройки
        self.load_settings()
        
    def show_loading(self, is_yandex=False, is_wb=False, status_type="searching"):
        """Показать индикатор загрузки с определенным статусом"""
        self.is_searching = True
        
        # Устанавливаем флаг сканирования QR, если нужно
        if status_type == "qr_scanning":
            self.is_qr_scanning = True
        
        # Получаем текст статуса
        status_text = self.status_messages.get(status_type, "Поиск...")
        
        # Получаем путь к соответствующему анимированному индикатору
        loader_icon = self.loader_icons.get(status_type, self.loader_icons["default"])
        
        # Определяем, какая вкладка активна
        current_tab_index = self.tab_widget.currentIndex()
        
        # Показываем индикатор загрузки в зависимости от активной вкладки
        if current_tab_index == 1 or is_wb:  # Вкладка Wildberries
            # Создаем новый QMovie с соответствующей анимацией
            self.wb_loading_movie = QMovie(loader_icon)
            self.wb_loading_label.setMovie(self.wb_loading_movie)
            self.wb_loading_movie.start()
            self.wb_loading_label.show()
            self.wb_status_label.setText(status_text)
            self.wb_status_label.show()
            self.wb_find_button.setEnabled(False)
            self.wb_znd_input.setEnabled(False)
        elif current_tab_index == 2 or is_yandex:  # Вкладка Яндекс.Маркет
            # Создаем новый QMovie с соответствующей анимацией
            self.yandex_loading_movie = QMovie(loader_icon)
            self.yandex_loading_label.setMovie(self.yandex_loading_movie)
            self.yandex_loading_movie.start()
            self.yandex_loading_label.show()
            self.yandex_status_label.setText(status_text)
            self.yandex_status_label.show()
            self.yandex_find_button.setEnabled(False)
            self.yandex_znd_input.setEnabled(False)
        else:  # Вкладка OZON
            # Создаем новый QMovie с соответствующей анимацией
            self.loading_movie = QMovie(loader_icon)
            self.loading_label.setMovie(self.loading_movie)
            self.loading_movie.start()
            self.loading_label.show()
            self.status_label.setText(status_text)
            self.status_label.show()
            self.find_button.setEnabled(False)
            self.znd_input.setEnabled(False)
        
    def hide_loading(self, is_yandex=False, is_wb=False, status_type="success"):
        """Скрыть индикатор загрузки и показать статус"""
        self.is_searching = False
        self.is_qr_scanning = False
        
        # Получаем текст статуса
        status_text = self.status_messages.get(status_type, "Готово!")
        
        # Определяем, какая вкладка активна
        current_tab_index = self.tab_widget.currentIndex()
        
        # Скрываем индикатор загрузки в зависимости от активной вкладки
        if current_tab_index == 1 or is_wb:  # Вкладка Wildberries
            self.wb_loading_movie.stop()
            self.wb_loading_label.hide()
            self.wb_status_label.setText(status_text)
            
            # Если успешно, показываем на короткое время и скрываем
            if status_type == "success":
                QTimer.singleShot(2000, self.wb_status_label.hide)
            
            self.wb_find_button.setEnabled(True)
            self.wb_znd_input.setEnabled(True)
            # Устанавливаем фокус на поле ввода ЗНД
            self.wb_znd_input.setFocus()
        elif current_tab_index == 2 or is_yandex:  # Вкладка Яндекс.Маркет
            self.yandex_loading_movie.stop()
            self.yandex_loading_label.hide()
            self.yandex_status_label.setText(status_text)
            
            # Если успешно, показываем на короткое время и скрываем
            if status_type == "success":
                QTimer.singleShot(2000, self.yandex_status_label.hide)
                
            self.yandex_find_button.setEnabled(True)
            self.yandex_znd_input.setEnabled(True)
            # Устанавливаем фокус на поле ввода ЗНД
            self.yandex_znd_input.setFocus()
        else:  # Вкладка OZON
            self.loading_movie.stop()
            self.loading_label.hide()
            self.status_label.setText(status_text)
            
            # Если успешно, показываем на короткое время и скрываем
            if status_type == "success":
                QTimer.singleShot(2000, self.status_label.hide)
                
            self.find_button.setEnabled(True)
            self.znd_input.setEnabled(True)
            # Устанавливаем фокус на поле ввода ЗНД
            self.znd_input.setFocus()
        
    def save_settings(self):
        """Сохранение настроек в файл"""
        # Сохраняем настройки для Яндекс.Маркет
        self.settings.setValue("yandex/width", self.yandex_width_input.text())
        self.settings.setValue("yandex/height", self.yandex_height_input.text())
        self.settings.setValue("yandex/dpi", self.yandex_dpi_input.text())
        
        # Сохраняем настройки для Ozon
        self.settings.setValue("ozon/width", self.ozon_width_input.text())
        self.settings.setValue("ozon/height", self.ozon_height_input.text())
        self.settings.setValue("ozon/dpi", self.ozon_dpi_input.text())
        
        # Добавляем подробный лог о сохраненных настройках
        logger.debug(f"Настройки сохранены: Яндекс.Маркет {self.yandex_width_input.text()}x{self.yandex_height_input.text()} мм, DPI: {self.yandex_dpi_input.text()}")
        logger.debug(f"Настройки сохранены: Ozon {self.ozon_width_input.text()}x{self.ozon_height_input.text()} мм, DPI: {self.ozon_dpi_input.text()}")
        
    def load_settings(self):
        """Загрузка настроек из файла"""
        try:
            # Загружаем настройки для Яндекс.Маркет
            if self.settings.contains("yandex/width"):
                self.yandex_width_input.setText(self.settings.value("yandex/width"))
            if self.settings.contains("yandex/height"):
                self.yandex_height_input.setText(self.settings.value("yandex/height"))
            if self.settings.contains("yandex/dpi"):
                self.yandex_dpi_input.setText(self.settings.value("yandex/dpi"))
            
            # Загружаем настройки для Ozon
            if self.settings.contains("ozon/width"):
                self.ozon_width_input.setText(self.settings.value("ozon/width"))
            if self.settings.contains("ozon/height"):
                self.ozon_height_input.setText(self.settings.value("ozon/height"))
            if self.settings.contains("ozon/dpi"):
                self.ozon_dpi_input.setText(self.settings.value("ozon/dpi"))
            
            # Добавляем подробный лог о загруженных настройках
            logger.debug(f"Настройки загружены: Яндекс.Маркет {self.yandex_width_input.text()}x{self.yandex_height_input.text()} мм, DPI: {self.yandex_dpi_input.text()}")
            logger.debug(f"Настройки загружены: Ozon {self.ozon_width_input.text()}x{self.ozon_height_input.text()} мм, DPI: {self.ozon_dpi_input.text()}")
            
            # Принудительно устанавливаем размеры этикеток на 42x59 мм
            self.yandex_width_input.setText("85")
            self.yandex_height_input.setText("56")
            self.ozon_width_input.setText("85")
            self.ozon_height_input.setText("56")
            
            logger.debug("Размеры этикеток принудительно установлены на 56x85 мм")
        except Exception as e:
            logger.error(f"Ошибка при загрузке настроек: {str(e)}")
            # Используем значения по умолчанию
        
    def load_yandex_pdf(self):
        """Загрузка PDF файла для Яндекс.Маркет"""
        try:
            file_path, _ = QFileDialog.getOpenFileName(
                self,
                "Выберите PDF файл",
                "",
                "PDF Files (*.pdf)"
            )
            
            if file_path:
                # Загружаем PDF
                self.yandex_pdf_handler.load_pdf(file_path)
                
                # Обновляем метку с именем файла
                self.yandex_pdf_label.setText(f"PDF: {os.path.basename(file_path)}")
                self.yandex_pdf_label.setStyleSheet("color: black; font-style: normal;")
                
                # Обновляем список страниц
                self.yandex_page_select.clear()
                for i in range(len(self.yandex_pdf_handler.pages)):
                    self.yandex_page_select.addItem(f"Страница {i + 1}")
                
                # Активируем кнопку печати
                self.yandex_print_button.setEnabled(True)
                
                # Показываем первую страницу
                if self.yandex_page_select.count() > 0:
                    self.yandex_page_select.setCurrentIndex(0)
                
                logger.info("PDF файл успешно загружен")
                self.yandex_znd_input.setFocus()
                
        except Exception as e:
            logger.error(f"Ошибка при загрузке PDF: {str(e)}", exc_info=True)
            QMessageBox.critical(self, "Ошибка", str(e))
            
    def on_yandex_page_changed(self, index):
        """Обработчик изменения выбранной страницы для Яндекс.Маркет"""
        try:
            if index >= 0 and self.yandex_pdf_handler.pages:
                # Получаем страницу
                page = self.yandex_pdf_handler.pages[index]
                
                # Поворачиваем изображение
                page = page.rotate(90, expand=True)
                
                # Получаем пользовательские настройки
                try:
                    width_mm = float(self.yandex_width_input.text())
                    height_mm = float(self.yandex_height_input.text())
                    dpi = float(self.yandex_dpi_input.text())
                except ValueError:
                    # Если не удалось преобразовать в число, используем значения по умолчанию
                    width_mm, height_mm = 85, 56
                    dpi = 207
                    logger.warning("Некорректные значения размеров или DPI, используются значения по умолчанию")
                
                # Масштабируем изображение до размера этикетки
                scale_factor = 1.1  # Увеличиваем масштаб для лучшего отображения
                width_dots = int(width_mm * dpi / 25.4 * scale_factor)
                height_dots = int(height_mm * dpi / 25.4 * scale_factor)
                page = page.resize((width_dots, height_dots), Image.Resampling.LANCZOS)
                
                # Сохраняем во временный файл для предпросмотра
                with tempfile.NamedTemporaryFile(suffix='.png', delete=False) as tmp_file:
                    page.save(tmp_file.name)
                
                # Загружаем изображение в QPixmap
                pixmap = QPixmap(tmp_file.name)
                scaled_pixmap = pixmap.scaled(
                    self.yandex_preview.size(),
                    Qt.AspectRatioMode.KeepAspectRatio
                )
                self.yandex_preview.setPixmap(scaled_pixmap)
                
                # Очищаем ссылки на pixmap и удаляем временный файл
                pixmap = None
                scaled_pixmap = None
                try:
                    os.unlink(tmp_file.name)
                except Exception as e:
                    logger.warning(f"Не удалось удалить временный файл: {e}")
                    
        except Exception as e:
            logger.error(f"Ошибка при обновлении предпросмотра: {str(e)}", exc_info=True)
            
    def on_wb_page_changed(self, index):
        """Обработчик изменения выбранной страницы для Wildberries"""
        try:
            if index >= 0 and self.wb_pdf_handler.pages:
                # Получаем страницу
                page = self.wb_pdf_handler.pages[index]
                
                # Поворачиваем изображение
                page = page.rotate(-90, expand=True)
                
                # Получаем пользовательские настройки
                try:
                    width_mm = float(self.wb_width_input.text())
                    height_mm = float(self.wb_height_input.text())
                    dpi = float(self.wb_dpi_input.text())
                except ValueError:
                    # Если не удалось преобразовать в число, используем значения по умолчанию
                    width_mm, height_mm = 85, 56
                    dpi = 207
                    logger.warning("Некорректные значения размеров или DPI, используются значения по умолчанию")
                
                # Масштабируем изображение до точного размера этикетки
                scale_factor = 1.0  # Используем точный масштаб
                width_dots = int(width_mm * dpi / 25.4 * scale_factor)
                height_dots = int(height_mm * dpi / 25.4 * scale_factor)
                page = page.resize((width_dots, height_dots), Image.Resampling.LANCZOS)
                
                # Сохраняем во временный файл для предпросмотра
                with tempfile.NamedTemporaryFile(suffix='.png', delete=False) as tmp_file:
                    page.save(tmp_file.name)
                
                # Загружаем изображение в QPixmap
                pixmap = QPixmap(tmp_file.name)
                scaled_pixmap = pixmap.scaled(
                    self.wb_preview.size(),
                    Qt.AspectRatioMode.KeepAspectRatio
                )
                self.wb_preview.setPixmap(scaled_pixmap)
                
                # Очищаем ссылки на pixmap и удаляем временный файл
                pixmap = None
                scaled_pixmap = None
                try:
                    os.unlink(tmp_file.name)
                except Exception as e:
                    logger.warning(f"Не удалось удалить временный файл: {e}")
                    
        except Exception as e:
            logger.error(f"Ошибка при обновлении предпросмотра: {str(e)}", exc_info=True)
            
    def reset_yandex_tracking(self):
        """Сбросить отслеживание напечатанных этикеток Яндекс.Маркет"""
        try:
            self.yandex_printed_labels = {}
            logger.info("Отслеживание напечатанных этикеток Яндекс.Маркет сброшено")
            QMessageBox.information(self, "Успех", "Отслеживание напечатанных этикеток сброшено")
            self.yandex_current_order_label.setText("-")
            self.yandex_current_znd_label.setText("-")
            self.yandex_labels_status.setText("-")
        except Exception as e:
            logger.error(f"Ошибка при сбросе отслеживания: {str(e)}", exc_info=True)
            QMessageBox.critical(self, "Ошибка", str(e))
            
    def print_yandex_page(self):
        """Печать выбранной страницы"""
        try:
            if not self.printer:
                QMessageBox.warning(self, "Предупреждение", "Выберите принтер")
                return
                
            # Получаем индекс выбранной страницы
            index = self.yandex_page_select.currentIndex()
            if index < 0:
                return
                
            # Получаем и обрабатываем страницу
            page = self.yandex_pdf_handler.pages[index]
            
            # Поворачиваем изображение
            page = page.rotate(90, expand=True)
            
            # Получаем пользовательские настройки
            try:
                width_mm = float(self.yandex_width_input.text())
                height_mm = float(self.yandex_height_input.text())
                dpi = float(self.yandex_dpi_input.text())
            except ValueError:
                # Если не удалось преобразовать в число, используем значения по умолчанию
                width_mm, height_mm = 85, 56
                dpi = 207
                logger.warning("Некорректные значения размеров или DPI, используются значения по умолчанию")
            
            # Масштабируем изображение до точного размера этикетки
            scale_factor = 1.0  # Используем точный масштаб
            width_dots = int(width_mm * dpi / 25.4 * scale_factor)
            height_dots = int(height_mm * dpi / 25.4 * scale_factor)
            page = page.resize((width_dots, height_dots), Image.Resampling.LANCZOS)
            
            # Конвертируем изображение в графические данные
            image_data = convert_image_to_zpl(page)
            
            # Формируем ZPL команды для печати с минимальными полями
            # Рассчитываем ширину и длину в точках
            width_dots_zpl = int(width_mm * dpi / 25.4)
            height_dots_zpl = int(height_mm * dpi / 25.4)
            
            # Используем точные размеры этикетки 42x59 мм
            # Без масштабирования, чтобы сохранить точные пропорции
            
            # Логируем для отладки
            logger.debug(f"Размеры для Яндекс.Маркет: {width_mm}x{height_mm} мм, DPI: {dpi}")
            logger.debug(f"Размеры в точках для ZPL: {width_dots_zpl}x{height_dots_zpl}")
            logger.debug(f"Фактический размер изображения: {page.width}x{page.height} пикселей")
            
            zpl_prefix = (
                "^XA"          # Начало формата
                "^PR8,8,8"     # Скорость печати
                "^LH0,0"       # Начало координат без смещения
                f"^PW{width_dots_zpl}"  # Ширина печати на основе пользовательских настроек
                f"^LL{height_dots_zpl}"  # Длина этикетки на основе пользовательских настроек
                "^LS0"         # Без левого сдвига
                "^PO0"         # Ориентация портретная
                "^MNY"         # Носитель без промежутков
                "^MTD"         # Тип носителя - прямая термопечать
                "^PMN"         # Зеркальная печать выключена
                "^FO0,0"      # Позиция объекта без отступов
            )
            zpl_suffix = "^XZ"  # Конец формата
            
            # Собираем полную ZPL команду
            printer_data = (zpl_prefix + image_data.decode('utf-8') + zpl_suffix).encode('utf-8')
            
            # Печатаем
            self.printer.print_label(printer_data, is_raw_image=False)
            
            logger.info("Этикетка отправлена на печать")
            
            # Возвращаем фокус на поле ЗНД
            self.yandex_znd_input.setFocus()
            
        except Exception as e:
            logger.error(f"Ошибка при печати: {str(e)}", exc_info=True)
            QMessageBox.critical(self, "Ошибка", str(e))
        
    def on_znd_input_changed(self, text):
        """Обработчик изменения текста в поле ввода для Ozon"""
        # Если уже идет поиск, игнорируем
        if self.is_searching:
            return
            
        # Проверяем длину введенного текста
        if len(text.strip()) >= 8:  # Достаточная длина для ЗНД (8 символов)
            # Запускаем таймер (небольшая задержка для уверенности, что сканирование завершено)
            self.search_timer.start(100)  # 100 мс задержка
            
    def on_yandex_znd_input_changed(self, text):
        """Обработчик изменения текста в поле ввода для Яндекс.Маркет"""
        # Если уже идет поиск, игнорируем
        if self.is_searching:
            return
            
        # Проверяем длину введенного текста
        if len(text.strip()) >= 8:  # Достаточная длина для ЗНД (8 символов)
            # Запускаем таймер (небольшая задержка для уверенности, что сканирование завершено)
            self.yandex_search_timer.start(100)  # 100 мс задержка
            
    def on_wb_znd_input_changed(self, text):
        """Обработчик изменения текста в поле ввода для Wildberries"""
        # Если уже идет поиск, игнорируем
        if self.is_searching:
            return
            
        # Проверяем длину введенного текста
        if len(text.strip()) >= 8:  # Достаточная длина для ЗНД (8 символов)
            # Запускаем таймер (небольшая задержка для уверенности, что сканирование завершено)
            self.wb_search_timer.start(100)  # 100 мс задержка
        
    def setup_ui(self):
        """
        Настройка пользовательского интерфейса
        """
        # Создаем центральный виджет
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        # Создаем главный layout
        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(10, 10, 10, 10)
        main_layout.setSpacing(10)
        
        # Создаем панель выбора принтера (общая для всех вкладок)
        printer_panel = self.create_printer_panel()
        main_layout.addWidget(printer_panel)
        
        # Создаем вкладки
        self.tab_widget = QTabWidget()
        self.tab_widget.setTabPosition(QTabWidget.TabPosition.North)
        self.tab_widget.setDocumentMode(True)
        main_layout.addWidget(self.tab_widget)
        
        # Создаем вкладку OZON
        ozon_tab = QWidget()
        ozon_layout = QVBoxLayout(ozon_tab)
        
        # Добавляем панель управления в OZON
        control_panel = self.create_control_panel()
        ozon_layout.addWidget(control_panel)
        
        # Добавляем вкладку OZON
        self.tab_widget.addTab(ozon_tab, "OZON")
        
        # Создаем вкладку Wildberries
        wb_tab = QWidget()
        wb_layout = QVBoxLayout(wb_tab)
        
        # Группа управления файлами
        wb_files_group = QGroupBox("Управление файлами Wildberries")
        wb_files_layout = QVBoxLayout()
        
        # Кнопки загрузки в одну строку
        wb_buttons_layout = QHBoxLayout()
        
        # Кнопка загрузки PDF
        wb_pdf_button = QPushButton("Загрузить PDF")
        wb_pdf_button.setMinimumWidth(150)
        wb_pdf_button.clicked.connect(self.load_wb_pdf)
        wb_buttons_layout.addWidget(wb_pdf_button)
        
        # Кнопка загрузки Excel
        wb_excel_button = QPushButton("Загрузить Excel")
        wb_excel_button.setMinimumWidth(150)
        wb_excel_button.clicked.connect(self.load_wb_excel)
        wb_buttons_layout.addWidget(wb_excel_button)
        
        wb_buttons_layout.addStretch()
        wb_files_layout.addLayout(wb_buttons_layout)
        
        # Информация о файлах
        file_info_layout = QGridLayout()
        file_info_layout.addWidget(QLabel("PDF:"), 0, 0)
        self.wb_pdf_label = QLabel(self.current_wb_pdf_path)
        self.wb_pdf_label.setStyleSheet("color: gray; font-style: italic;")
        file_info_layout.addWidget(self.wb_pdf_label, 0, 1)
        
        file_info_layout.addWidget(QLabel("Excel:"), 1, 0)
        self.wb_excel_label = QLabel(self.current_wb_excel_path)
        self.wb_excel_label.setStyleSheet("color: gray; font-style: italic;")
        file_info_layout.addWidget(self.wb_excel_label, 1, 1)
        
        # Счетчик коробов
        file_info_layout.addWidget(QLabel("Статистика:"), 2, 0)
        self.wb_boxes_label = QLabel(f"Коробов: 0/{self.wb_total_boxes}")
        self.wb_boxes_label.setStyleSheet("color: black; font-weight: bold;")
        file_info_layout.addWidget(self.wb_boxes_label, 2, 1)
        
        # Кнопка сброса счетчика
        wb_reset_button = QPushButton("Сбросить счетчик")
        wb_reset_button.setMaximumWidth(150)
        wb_reset_button.clicked.connect(self.reset_box_counters)
        file_info_layout.addWidget(wb_reset_button, 2, 2)
        
        wb_files_layout.addLayout(file_info_layout)
        wb_files_group.setLayout(wb_files_layout)
        wb_layout.addWidget(wb_files_group)
        
        # Группа сканирования и поиска
        wb_scan_group = QGroupBox("Сканирование и поиск")
        wb_scan_layout = QVBoxLayout()
        
        # Поле для сканирования
        wb_scan_input_layout = QHBoxLayout()
        wb_scan_input_layout.addWidget(QLabel("Номер ЗНД:"))
        self.wb_znd_input = QLineEdit()
        self.wb_znd_input.setPlaceholderText("Отсканируйте штрих-код...")
        self.wb_znd_input.setMinimumWidth(250)
        self.wb_znd_input.textChanged.connect(self.on_wb_znd_input_changed)
        wb_scan_input_layout.addWidget(self.wb_znd_input)
        
        # Индикатор загрузки и статус
        self.wb_loading_label = QLabel()
        self.wb_loading_movie = QMovie("loading.gif")
        self.wb_loading_label.setMovie(self.wb_loading_movie)
        self.wb_loading_label.setFixedSize(24, 24)  # Фиксированный размер для анимации
        self.wb_loading_label.hide()
        wb_scan_input_layout.addWidget(self.wb_loading_label)
        
        # Статус процесса
        self.wb_status_label = QLabel()
        self.wb_status_label.setStyleSheet("font-weight: bold; color: #3498db;")
        self.wb_status_label.hide()
        wb_scan_input_layout.addWidget(self.wb_status_label)
        
        self.wb_find_button = QPushButton("Найти и напечатать")
        self.wb_find_button.setMinimumWidth(180)
        self.wb_find_button.clicked.connect(self.find_and_print)
        wb_scan_input_layout.addWidget(self.wb_find_button)
        
        wb_scan_layout.addLayout(wb_scan_input_layout)
        
        # Добавляем пояснение
        hint_label = QLabel("Совет: Отсканируйте штрих-код ЗНД для автоматического поиска и печати этикетки")
        hint_label.setStyleSheet("color: #666666; font-style: italic;")
        wb_scan_layout.addWidget(hint_label)
        
        wb_scan_group.setLayout(wb_scan_layout)
        wb_layout.addWidget(wb_scan_group)
        
        # Таймер для задержки автопоиска
        self.wb_search_timer = QTimer()
        self.wb_search_timer.setSingleShot(True)
        self.wb_search_timer.timeout.connect(self.find_and_print)
        
        # Настройки размеров и DPI
        wb_settings_group = QGroupBox("Настройки этикетки")
        wb_settings_layout = QGridLayout()
        
        # Заголовки
        wb_settings_layout.addWidget(QLabel("Параметр"), 0, 0)
        wb_settings_layout.addWidget(QLabel("Значение"), 0, 1)
        wb_settings_layout.addWidget(QLabel("Описание"), 0, 2)
        
        # Ширина
        wb_settings_layout.addWidget(QLabel("Ширина (мм):"), 1, 0)
        self.wb_width_input = QLineEdit("85")
        self.wb_width_input.setMaximumWidth(80)
        self.wb_width_input.textChanged.connect(self.save_settings)
        wb_settings_layout.addWidget(self.wb_width_input, 1, 1)
        wb_settings_layout.addWidget(QLabel("Ширина этикетки в миллиметрах"), 1, 2)
        
        # Высота
        wb_settings_layout.addWidget(QLabel("Высота (мм):"), 2, 0)
        self.wb_height_input = QLineEdit("56")
        self.wb_height_input.setMaximumWidth(80)
        self.wb_height_input.textChanged.connect(self.save_settings)
        wb_settings_layout.addWidget(self.wb_height_input, 2, 1)
        wb_settings_layout.addWidget(QLabel("Высота этикетки в миллиметрах"), 2, 2)
        
        # DPI
        wb_settings_layout.addWidget(QLabel("DPI:"), 3, 0)
        self.wb_dpi_input = QLineEdit("207")
        self.wb_dpi_input.setMaximumWidth(80)
        self.wb_dpi_input.textChanged.connect(self.save_settings)
        wb_settings_layout.addWidget(self.wb_dpi_input, 3, 1)
        wb_settings_layout.addWidget(QLabel("Разрешение печати (точек на дюйм)"), 3, 2)
        
        # Растягиваем последний столбец
        wb_settings_layout.setColumnStretch(2, 1)
        
        wb_settings_group.setLayout(wb_settings_layout)
        wb_layout.addWidget(wb_settings_group)
        
        # Группа предпросмотра и печати
        wb_preview_group = QGroupBox("Предпросмотр и печать")
        wb_preview_layout = QVBoxLayout()
        
        # Список страниц и кнопка печати
        pages_layout = QHBoxLayout()
        pages_layout.addWidget(QLabel("Страница:"))
        self.wb_page_select = QComboBox()
        self.wb_page_select.currentIndexChanged.connect(self.on_wb_page_changed)
        pages_layout.addWidget(self.wb_page_select)
        
        # Кнопка печати
        self.wb_print_button = QPushButton("Напечатать")
        self.wb_print_button.setMinimumWidth(150)
        self.wb_print_button.clicked.connect(self.print_wb_page)
        self.wb_print_button.setEnabled(False)
        pages_layout.addWidget(self.wb_print_button)
        pages_layout.addStretch()
        
        wb_preview_layout.addLayout(pages_layout)
        
        # Добавляем информацию о текущем заказе
        info_layout = QHBoxLayout()
        info_layout.addWidget(QLabel("Текущий ЗНД:"))
        self.wb_current_znd_label = QLabel("-")
        self.wb_current_znd_label.setStyleSheet("font-weight: bold;")
        info_layout.addWidget(self.wb_current_znd_label)
        
        info_layout.addWidget(QLabel("Номер Wildberries:"))
        self.wb_current_order_label = QLabel("-")
        self.wb_current_order_label.setStyleSheet("font-weight: bold;")
        info_layout.addWidget(self.wb_current_order_label)
        
        info_layout.addStretch()
        wb_preview_layout.addLayout(info_layout)
        
        # Область предпросмотра
        preview_frame = QFrame()
        preview_frame.setFrameShape(QFrame.Shape.StyledPanel)
        preview_frame.setStyleSheet("background-color: white; border: 2px solid #dddddd; border-radius: 5px;")
        preview_frame_layout = QVBoxLayout(preview_frame)
        
        self.wb_preview = QLabel()
        self.wb_preview.setMinimumSize(400, 300)
        self.wb_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.wb_preview.setStyleSheet("border: none; background-color: white; padding: 10px;")
        preview_frame_layout.addWidget(self.wb_preview)
        
        wb_preview_layout.addWidget(preview_frame)
        
        # Добавляем статус печати
        status_layout = QHBoxLayout()
        status_layout.addWidget(QLabel("Статус:"))
        self.wb_print_status = QLabel("Готов к печати")
        self.wb_print_status.setStyleSheet("color: green; font-weight: bold;")
        status_layout.addWidget(self.wb_print_status)
        status_layout.addStretch()
        wb_preview_layout.addLayout(status_layout)
        
        wb_preview_group.setLayout(wb_preview_layout)
        wb_layout.addWidget(wb_preview_group)
        
        self.tab_widget.addTab(wb_tab, "Wildberries")
        
        # Создаем вкладку Яндекс.Маркет
        yandex_tab = QWidget()
        yandex_layout = QVBoxLayout(yandex_tab)
        
        # Группа управления файлами
        yandex_files_group = QGroupBox("Управление файлами Яндекс.Маркет")
        yandex_files_layout = QVBoxLayout()
        
        # Кнопки загрузки в одну строку
        yandex_buttons_layout = QHBoxLayout()
        
        # Кнопка загрузки PDF
        yandex_pdf_button = QPushButton("Загрузить PDF")
        yandex_pdf_button.setMinimumWidth(150)
        yandex_pdf_button.clicked.connect(self.load_yandex_pdf)
        yandex_buttons_layout.addWidget(yandex_pdf_button)
        
        # Кнопка загрузки Excel
        yandex_excel_button = QPushButton("Загрузить Excel")
        yandex_excel_button.setMinimumWidth(150)
        yandex_excel_button.clicked.connect(self.load_yandex_excel)
        yandex_buttons_layout.addWidget(yandex_excel_button)
        
        yandex_buttons_layout.addStretch()
        yandex_files_layout.addLayout(yandex_buttons_layout)
        
        # Информация о файлах
        file_info_layout = QGridLayout()
        file_info_layout.addWidget(QLabel("PDF:"), 0, 0)
        self.yandex_pdf_label = QLabel(self.current_yandex_pdf_path)
        self.yandex_pdf_label.setStyleSheet("color: gray; font-style: italic;")
        file_info_layout.addWidget(self.yandex_pdf_label, 0, 1)
        
        file_info_layout.addWidget(QLabel("Excel:"), 1, 0)
        self.yandex_excel_label = QLabel(self.current_yandex_excel_path)
        self.yandex_excel_label.setStyleSheet("color: gray; font-style: italic;")
        file_info_layout.addWidget(self.yandex_excel_label, 1, 1)
        
        # Счетчик коробов
        file_info_layout.addWidget(QLabel("Статистика:"), 2, 0)
        self.yandex_boxes_label = QLabel(f"Коробов: 0/{self.yandex_total_boxes}")
        self.yandex_boxes_label.setStyleSheet("color: black; font-weight: bold;")
        file_info_layout.addWidget(self.yandex_boxes_label, 2, 1)
        
        # Кнопка сброса счетчика
        yandex_reset_button = QPushButton("Сбросить счетчик")
        yandex_reset_button.setMaximumWidth(150)
        yandex_reset_button.clicked.connect(self.reset_box_counters)
        file_info_layout.addWidget(yandex_reset_button, 2, 2)
        
        yandex_files_layout.addLayout(file_info_layout)
        yandex_files_group.setLayout(yandex_files_layout)
        yandex_layout.addWidget(yandex_files_group)
        
        # Группа сканирования и поиска
        yandex_scan_group = QGroupBox("Сканирование и поиск")
        yandex_scan_layout = QVBoxLayout()
        
        # Поле для сканирования
        yandex_scan_input_layout = QHBoxLayout()
        yandex_scan_input_layout.addWidget(QLabel("Номер ЗНД:"))
        self.yandex_znd_input = QLineEdit()
        self.yandex_znd_input.setPlaceholderText("Отсканируйте штрих-код...")
        self.yandex_znd_input.setMinimumWidth(250)
        self.yandex_znd_input.textChanged.connect(self.on_yandex_znd_input_changed)
        yandex_scan_input_layout.addWidget(self.yandex_znd_input)
        
        # Индикатор загрузки и статус
        self.yandex_loading_label = QLabel()
        self.yandex_loading_movie = QMovie("loading.gif")
        self.yandex_loading_label.setMovie(self.yandex_loading_movie)
        self.yandex_loading_label.setFixedSize(24, 24)  # Фиксированный размер для анимации
        self.yandex_loading_label.hide()
        yandex_scan_input_layout.addWidget(self.yandex_loading_label)
        
        # Статус процесса
        self.yandex_status_label = QLabel()
        self.yandex_status_label.setStyleSheet("font-weight: bold; color: #3498db;")
        self.yandex_status_label.hide()
        yandex_scan_input_layout.addWidget(self.yandex_status_label)
        
        self.yandex_find_button = QPushButton("Найти и напечатать")
        self.yandex_find_button.setMinimumWidth(180)
        self.yandex_find_button.clicked.connect(self.find_and_print_yandex)
        yandex_scan_input_layout.addWidget(self.yandex_find_button)
        
        yandex_scan_layout.addLayout(yandex_scan_input_layout)
        
        # Добавляем пояснение
        hint_label = QLabel("Совет: Отсканируйте штрих-код ЗНД для автоматического поиска и печати этикетки")
        hint_label.setStyleSheet("color: #666666; font-style: italic;")
        yandex_scan_layout.addWidget(hint_label)
        
        yandex_scan_group.setLayout(yandex_scan_layout)
        yandex_layout.addWidget(yandex_scan_group)
        
        # Таймер для задержки автопоиска
        self.yandex_search_timer = QTimer()
        self.yandex_search_timer.setSingleShot(True)
        self.yandex_search_timer.timeout.connect(self.find_and_print_yandex)
        
        # Добавляем кнопку сброса отслеживания напечатанных этикеток
        self.yandex_reset_button = QPushButton("Сбросить отслеживание")
        self.yandex_reset_button.setMinimumWidth(180)
        self.yandex_reset_button.clicked.connect(self.reset_yandex_tracking)
        yandex_scan_input_layout.addWidget(self.yandex_reset_button)
        
        # Настройки размеров и DPI
        yandex_settings_group = QGroupBox("Настройки этикетки")
        yandex_settings_layout = QGridLayout()
        
        # Заголовки
        yandex_settings_layout.addWidget(QLabel("Параметр"), 0, 0)
        yandex_settings_layout.addWidget(QLabel("Значение"), 0, 1)
        yandex_settings_layout.addWidget(QLabel("Описание"), 0, 2)
        
        # Ширина
        yandex_settings_layout.addWidget(QLabel("Ширина (мм):"), 1, 0)
        self.yandex_width_input = QLineEdit("85")
        self.yandex_width_input.setMaximumWidth(80)
        self.yandex_width_input.textChanged.connect(self.save_settings)
        yandex_settings_layout.addWidget(self.yandex_width_input, 1, 1)
        yandex_settings_layout.addWidget(QLabel("Ширина этикетки в миллиметрах"), 1, 2)
        
        # Высота
        yandex_settings_layout.addWidget(QLabel("Высота (мм):"), 2, 0)
        self.yandex_height_input = QLineEdit("56")
        self.yandex_height_input.setMaximumWidth(80)
        self.yandex_height_input.textChanged.connect(self.save_settings)
        yandex_settings_layout.addWidget(self.yandex_height_input, 2, 1)
        yandex_settings_layout.addWidget(QLabel("Высота этикетки в миллиметрах"), 2, 2)
        
        # DPI
        yandex_settings_layout.addWidget(QLabel("DPI:"), 3, 0)
        self.yandex_dpi_input = QLineEdit("207")
        self.yandex_dpi_input.setMaximumWidth(80)
        self.yandex_dpi_input.textChanged.connect(self.save_settings)
        yandex_settings_layout.addWidget(self.yandex_dpi_input, 3, 1)
        yandex_settings_layout.addWidget(QLabel("Разрешение печати (точек на дюйм)"), 3, 2)
        
        # Растягиваем последний столбец
        yandex_settings_layout.setColumnStretch(2, 1)
        
        yandex_settings_group.setLayout(yandex_settings_layout)
        yandex_layout.addWidget(yandex_settings_group)
        
        # Группа предпросмотра и печати
        yandex_preview_group = QGroupBox("Предпросмотр и печать")
        yandex_preview_layout = QVBoxLayout()
        
        # Список страниц и кнопка печати
        pages_layout = QHBoxLayout()
        pages_layout.addWidget(QLabel("Страница:"))
        self.yandex_page_select = QComboBox()
        self.yandex_page_select.currentIndexChanged.connect(self.on_yandex_page_changed)
        pages_layout.addWidget(self.yandex_page_select)
        
        # Кнопка печати
        self.yandex_print_button = QPushButton("Напечатать")
        self.yandex_print_button.setMinimumWidth(150)
        self.yandex_print_button.clicked.connect(self.print_yandex_page)
        self.yandex_print_button.setEnabled(False)
        pages_layout.addWidget(self.yandex_print_button)
        pages_layout.addStretch()
        
        yandex_preview_layout.addLayout(pages_layout)
        
        # Добавляем информацию о текущем заказе
        info_layout = QHBoxLayout()
        info_layout.addWidget(QLabel("Текущий ЗНД:"))
        self.yandex_current_znd_label = QLabel("-")
        self.yandex_current_znd_label.setStyleSheet("font-weight: bold;")
        info_layout.addWidget(self.yandex_current_znd_label)
        
        info_layout.addWidget(QLabel("Номер заказа:"))
        self.yandex_current_order_label = QLabel("-")
        self.yandex_current_order_label.setStyleSheet("font-weight: bold;")
        info_layout.addWidget(self.yandex_current_order_label)
        
        # Добавляем информацию о текущей этикетке
        info_layout.addWidget(QLabel("Статус этикеток:"))
        self.yandex_labels_status = QLabel("-")
        self.yandex_labels_status.setStyleSheet("font-weight: bold; color: #3498db;")
        info_layout.addWidget(self.yandex_labels_status)
        
        info_layout.addStretch()
        yandex_preview_layout.addLayout(info_layout)
        
        # Область предпросмотра
        preview_frame = QFrame()
        preview_frame.setFrameShape(QFrame.Shape.StyledPanel)
        preview_frame.setStyleSheet("background-color: white; border: 2px solid #dddddd; border-radius: 5px;")
        preview_frame_layout = QVBoxLayout(preview_frame)
        
        self.yandex_preview = QLabel()
        self.yandex_preview.setMinimumSize(400, 300)
        self.yandex_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.yandex_preview.setStyleSheet("border: none; background-color: white; padding: 10px;")
        preview_frame_layout.addWidget(self.yandex_preview)
        
        yandex_preview_layout.addWidget(preview_frame)
        
        # Добавляем статус печати
        status_layout = QHBoxLayout()
        status_layout.addWidget(QLabel("Статус:"))
        self.yandex_print_status = QLabel("Готов к печати")
        self.yandex_print_status.setStyleSheet("color: green; font-weight: bold;")
        status_layout.addWidget(self.yandex_print_status)
        status_layout.addStretch()
        yandex_preview_layout.addLayout(status_layout)
        
        yandex_preview_group.setLayout(yandex_preview_layout)
        yandex_layout.addWidget(yandex_preview_group)
        
        self.tab_widget.addTab(yandex_tab, "Яндекс.Маркет")
        
    def create_printer_panel(self):
        """
        Создание панели управления принтером (общая для всех вкладок)
        """
        printer_group = QGroupBox("Управление принтером")
        printer_layout = QHBoxLayout()
        
        # Выбор принтера
        printer_select_layout = QHBoxLayout()
        printer_select_layout.addWidget(QLabel("Принтер:"))
        self.printer_select = QComboBox()
        self.printer_select.setMinimumWidth(250)
        self.printer_select.currentTextChanged.connect(self.on_printer_changed)
        printer_select_layout.addWidget(self.printer_select)
        
        # Кнопка обновления списка принтеров
        refresh_button = QPushButton("Обновить")
        refresh_button.setMaximumWidth(100)
        refresh_button.clicked.connect(self.update_printer_list)
        printer_select_layout.addWidget(refresh_button)
        
        printer_layout.addLayout(printer_select_layout, 2)  # Вес 2
        
        # Статус принтера
        status_layout = QHBoxLayout()
        status_layout.addWidget(QLabel("Статус:"))
        self.printer_status = QLabel("Не подключен")
        self.printer_status.setStyleSheet("padding: 5px; font-weight: bold; color: #cc0000;")
        status_layout.addWidget(self.printer_status)
        status_layout.addStretch()
        
        printer_layout.addLayout(status_layout, 1)  # Вес 1
        
        printer_group.setLayout(printer_layout)
        return printer_group
        
    def create_control_panel(self):
        """
        Создание панели управления для Ozon
        """
        control_group = QGroupBox("Управление печатью Ozon")
        main_layout = QVBoxLayout()
        main_layout.setSpacing(15)
        
        # Файлы
        files_group = QGroupBox("Загруженные файлы")
        files_layout = QVBoxLayout()
        
        # Кнопки загрузки в одну строку
        buttons_layout = QHBoxLayout()
        
        load_pdf_button = QPushButton("Загрузить PDF")
        load_pdf_button.setMinimumWidth(150)
        load_pdf_button.clicked.connect(self.load_pdf)
        buttons_layout.addWidget(load_pdf_button)
        
        load_excel_button = QPushButton("Загрузить Excel")
        load_excel_button.setMinimumWidth(150)
        load_excel_button.clicked.connect(self.load_excel)
        buttons_layout.addWidget(load_excel_button)
        
        buttons_layout.addStretch()
        files_layout.addLayout(buttons_layout)
        
        # Информация о файлах
        file_info_layout = QGridLayout()
        file_info_layout.addWidget(QLabel("PDF:"), 0, 0)
        self.pdf_label = QLabel(self.current_pdf_path)
        self.pdf_label.setStyleSheet("color: gray; font-style: italic;")
        file_info_layout.addWidget(self.pdf_label, 0, 1)
        
        file_info_layout.addWidget(QLabel("Excel:"), 1, 0)
        self.excel_label = QLabel(self.current_excel_path)
        self.excel_label.setStyleSheet("color: gray; font-style: italic;")
        file_info_layout.addWidget(self.excel_label, 1, 1)
        
        # Счетчик коробов
        file_info_layout.addWidget(QLabel("Статистика:"), 2, 0)
        self.ozon_boxes_label = QLabel(f"Коробов: 0/{self.ozon_total_boxes}")
        self.ozon_boxes_label.setStyleSheet("color: black; font-weight: bold;")
        file_info_layout.addWidget(self.ozon_boxes_label, 2, 1)
        
        # Кнопка сброса счетчика
        reset_button = QPushButton("Сбросить счетчик")
        reset_button.setMaximumWidth(150)
        reset_button.clicked.connect(self.reset_box_counters)
        file_info_layout.addWidget(reset_button, 2, 2)
        
        files_layout.addLayout(file_info_layout)
        files_group.setLayout(files_layout)
        main_layout.addWidget(files_group)
        
        # Сканирование
        scan_group = QGroupBox("Сканирование и поиск")
        scan_layout = QVBoxLayout()
        
        # Поле для сканирования
        scan_input_layout = QHBoxLayout()
        scan_input_layout.addWidget(QLabel("Номер ЗНД:"))
        self.znd_input = QLineEdit()
        self.znd_input.setPlaceholderText("Отсканируйте штрих-код...")
        self.znd_input.setMinimumWidth(250)
        self.znd_input.textChanged.connect(self.on_znd_input_changed)
        scan_input_layout.addWidget(self.znd_input)
        
        # Индикатор загрузки и статус
        self.loading_label = QLabel()
        self.loading_movie = QMovie("loading.gif")
        self.loading_label.setMovie(self.loading_movie)
        self.loading_label.setFixedSize(24, 24)  # Фиксированный размер для анимации
        self.loading_label.hide()
        scan_input_layout.addWidget(self.loading_label)
        
        # Статус процесса
        self.status_label = QLabel()
        self.status_label.setStyleSheet("font-weight: bold; color: #3498db;")
        self.status_label.hide()
        scan_input_layout.addWidget(self.status_label)
        
        self.find_button = QPushButton("Найти и напечатать")
        self.find_button.setMinimumWidth(180)
        self.find_button.clicked.connect(self.find_and_print)
        scan_input_layout.addWidget(self.find_button)
        
        scan_layout.addLayout(scan_input_layout)
        
        # Добавляем пояснение
        hint_label = QLabel("Совет: Отсканируйте штрих-код ЗНД для автоматического поиска и печати этикетки")
        hint_label.setStyleSheet("color: #666666; font-style: italic;")
        scan_layout.addWidget(hint_label)
        
        scan_group.setLayout(scan_layout)
        main_layout.addWidget(scan_group)
        
        # Настройки размеров и DPI
        settings_group = QGroupBox("Настройки этикетки")
        settings_layout = QGridLayout()
        
        # Заголовки
        settings_layout.addWidget(QLabel("Параметр"), 0, 0)
        settings_layout.addWidget(QLabel("Значение"), 0, 1)
        settings_layout.addWidget(QLabel("Описание"), 0, 2)
        
        # Ширина
        settings_layout.addWidget(QLabel("Ширина (мм):"), 1, 0)
        self.ozon_width_input = QLineEdit("85")
        self.ozon_width_input.setMaximumWidth(80)
        self.ozon_width_input.textChanged.connect(self.save_settings)
        settings_layout.addWidget(self.ozon_width_input, 1, 1)
        settings_layout.addWidget(QLabel("Ширина этикетки в миллиметрах"), 1, 2)
        
        # Высота
        settings_layout.addWidget(QLabel("Высота (мм):"), 2, 0)
        self.ozon_height_input = QLineEdit("56")
        self.ozon_height_input.setMaximumWidth(80)
        self.ozon_height_input.textChanged.connect(self.save_settings)
        settings_layout.addWidget(self.ozon_height_input, 2, 1)
        settings_layout.addWidget(QLabel("Высота этикетки в миллиметрах"), 2, 2)
        
        # DPI
        settings_layout.addWidget(QLabel("DPI:"), 3, 0)
        self.ozon_dpi_input = QLineEdit("207")
        self.ozon_dpi_input.setMaximumWidth(80)
        self.ozon_dpi_input.textChanged.connect(self.save_settings)
        settings_layout.addWidget(self.ozon_dpi_input, 3, 1)
        settings_layout.addWidget(QLabel("Разрешение печати (точек на дюйм)"), 3, 2)
        
        # Растягиваем последний столбец
        settings_layout.setColumnStretch(2, 1)
        
        settings_group.setLayout(settings_layout)
        main_layout.addWidget(settings_group)
        
        # Предпросмотр
        preview_group = QGroupBox("Предпросмотр этикетки")
        preview_layout = QVBoxLayout()
        
        # Добавляем информацию о текущем заказе
        info_layout = QHBoxLayout()
        info_layout.addWidget(QLabel("Текущий ЗНД:"))
        self.current_znd_label = QLabel("-")
        self.current_znd_label.setStyleSheet("font-weight: bold;")
        info_layout.addWidget(self.current_znd_label)
        
        info_layout.addWidget(QLabel("Номер заказа:"))
        self.current_order_label = QLabel("-")
        self.current_order_label.setStyleSheet("font-weight: bold;")
        info_layout.addWidget(self.current_order_label)
        
        info_layout.addStretch()
        preview_layout.addLayout(info_layout)
        
        # Область предпросмотра
        preview_frame = QFrame()
        preview_frame.setFrameShape(QFrame.Shape.StyledPanel)
        preview_frame.setStyleSheet("background-color: white; border: 2px solid #dddddd; border-radius: 5px;")
        preview_frame_layout = QVBoxLayout(preview_frame)
        
        self.preview_area = QLabel()
        self.preview_area.setMinimumSize(400, 300)
        self.preview_area.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_area.setStyleSheet("border: none; background-color: white; padding: 10px;")
        preview_frame_layout.addWidget(self.preview_area)
        
        preview_layout.addWidget(preview_frame)
        
        # Добавляем статус печати
        status_layout = QHBoxLayout()
        status_layout.addWidget(QLabel("Статус:"))
        self.print_status = QLabel("Готов к печати")
        self.print_status.setStyleSheet("color: green; font-weight: bold;")
        status_layout.addWidget(self.print_status)
        status_layout.addStretch()
        preview_layout.addLayout(status_layout)
        
        preview_group.setLayout(preview_layout)
        main_layout.addWidget(preview_group)
        
        # Таймер для задержки автопоиска
        self.search_timer = QTimer()
        self.search_timer.setSingleShot(True)
        self.search_timer.timeout.connect(self.find_and_print)
        
        control_group.setLayout(main_layout)
        return control_group
        
    def create_preview_panel(self):
        """
        Создание панели предпросмотра
        """
        preview_group = QGroupBox("Статус принтера")
        layout = QVBoxLayout()
        
        # Выбор принтера
        printer_layout = QHBoxLayout()
        self.printer_select = QComboBox()
        self.printer_select.currentTextChanged.connect(self.on_printer_changed)
        printer_layout.addWidget(QLabel("Принтер:"))
        printer_layout.addWidget(self.printer_select)
        layout.addLayout(printer_layout)
        
        # Статус принтера
        self.printer_status = QLabel("Статус принтера: Не подключен")
        layout.addWidget(self.printer_status)
        
        preview_group.setLayout(layout)
        return preview_group
        
    def load_pdf(self):
        """
        Загрузка PDF файла
        """
        try:
            file_path, _ = QFileDialog.getOpenFileName(
                self,
                "Выберите PDF файл",
                "",
                "PDF Files (*.pdf)"
            )
            
            if file_path:
                self.pdf_handler.load_pdf(file_path)
                self.current_pdf_path = os.path.basename(file_path)
                self.pdf_label.setText(f"PDF: {self.current_pdf_path}")
                self.pdf_label.setStyleSheet("color: black; font-style: normal;")
                logger.info("PDF файл успешно загружен")
                self.znd_input.setFocus()
                
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", str(e))
    
    def load_excel(self):
        """
        Загрузка Excel файла для Ozon
        """
        try:
            file_path, _ = QFileDialog.getOpenFileName(
                self,
                "Выберите Excel файл",
                "",
                "Excel Files (*.xlsx *.xls)"
            )
            
            if file_path:
                # Настраиваем колонки для OZON
                self.excel_handler.znd_column = "ЗНД"
                self.excel_handler.order_column = "Маркировка"
                self.excel_handler.boxes_column = "Кол-во мест"
                
                self.excel_handler.load_excel(file_path)
                self.current_excel_path = os.path.basename(file_path)
                self.excel_label.setText(f"Excel: {self.current_excel_path}")
                self.excel_label.setStyleSheet("color: black; font-style: normal;")
                
                # Обновляем счетчик общего количества коробов
                self.update_ozon_total_boxes()
                
                logger.info("Excel файл успешно загружен")
                self.znd_input.setFocus()
                
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", str(e))
            
    def load_yandex_excel(self):
        """
        Загрузка Excel файла для Яндекс.Маркет
        """
        try:
            file_path, _ = QFileDialog.getOpenFileName(
                self,
                "Выберите Excel файл для Яндекс.Маркет",
                "",
                "Excel Files (*.xlsx *.xls)"
            )
            
            if file_path:
                # Настраиваем колонки для Яндекс.Маркет
                self.yandex_excel_handler.znd_column = "ЗНД"
                self.yandex_excel_handler.order_column = "Маркировка"
                self.yandex_excel_handler.boxes_column = "Кол-во мест"
                
                self.yandex_excel_handler.load_excel(file_path)
                self.current_yandex_excel_path = os.path.basename(file_path)
                self.yandex_excel_label.setText(f"Excel: {self.current_yandex_excel_path}")
                self.yandex_excel_label.setStyleSheet("color: black; font-style: normal;")
                
                # Обновляем счетчик общего количества коробов
                self.update_yandex_total_boxes()
                
                logger.info("Excel файл для Яндекс.Маркет успешно загружен")
                self.yandex_znd_input.setFocus()
                
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", str(e))
            
    def load_wb_pdf(self):
        """Загрузка PDF файла для Wildberries"""
        try:
            file_path, _ = QFileDialog.getOpenFileName(
                self,
                "Выберите PDF файл для Wildberries",
                "",
                "PDF Files (*.pdf)"
            )
            
            if file_path:
                # Загружаем PDF
                self.wb_pdf_handler.load_pdf(file_path)
                
                # Обновляем метку с именем файла
                self.wb_pdf_label.setText(f"PDF: {os.path.basename(file_path)}")
                self.wb_pdf_label.setStyleSheet("color: black; font-style: normal;")
                
                # Обновляем список страниц
                self.wb_page_select.clear()
                for i in range(len(self.wb_pdf_handler.pages)):
                    self.wb_page_select.addItem(f"Страница {i + 1}")
                
                # Активируем кнопку печати
                self.wb_print_button.setEnabled(True)
                
                # Показываем первую страницу
                if self.wb_page_select.count() > 0:
                    self.wb_page_select.setCurrentIndex(0)
                
                logger.info("PDF файл успешно загружен")
                self.wb_znd_input.setFocus()
                
        except Exception as e:
            logger.error(f"Ошибка при загрузке PDF: {str(e)}", exc_info=True)
            QMessageBox.critical(self, "Ошибка", str(e))
            
    def load_wb_excel(self):
        """
        Загрузка Excel файла для Wildberries
        """
        try:
            file_path, _ = QFileDialog.getOpenFileName(
                self,
                "Выберите Excel файл для Wildberries",
                "",
                "Excel Files (*.xlsx *.xls)"
            )
            
            if file_path:
                # Настраиваем колонки для Wildberries
                self.wb_excel_handler.znd_column = "ЗНД"
                self.wb_excel_handler.order_column = "Маркировка"
                self.wb_excel_handler.boxes_column = "Кол-во мест"
                
                self.wb_excel_handler.load_excel(file_path)
                self.current_wb_excel_path = os.path.basename(file_path)
                self.wb_excel_label.setText(f"Excel: {self.current_wb_excel_path}")
                self.wb_excel_label.setStyleSheet("color: black; font-style: normal;")
                
                # Обновляем счетчик общего количества коробов
                self.update_wb_total_boxes()
                
                logger.info("Excel файл для Wildberries успешно загружен")
                self.wb_znd_input.setFocus()
                
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", str(e))
    
    def update_ozon_total_boxes(self):
        """
        Обновляет счетчик общего количества коробов OZON по плану
        """
        try:
            if self.excel_handler.df is not None:
                # Получаем общее количество мест из Excel
                self.ozon_total_boxes = self.excel_handler.get_total_boxes()
                # Обновляем отображение в интерфейсе
                self.update_box_counters_display()
                logger.info(f"Общее количество коробов OZON по плану: {self.ozon_total_boxes}")
        except Exception as e:
            logger.error(f"Ошибка при обновлении счетчика коробов OZON: {str(e)}", exc_info=True)
    
    def update_wb_total_boxes(self):
        """
        Обновляет счетчик общего количества коробов Wildberries по плану
        """
        try:
            if self.wb_excel_handler.df is not None:
                # Получаем общее количество мест из Excel
                self.wb_total_boxes = self.wb_excel_handler.get_total_boxes()
                # Обновляем отображение в интерфейсе
                self.update_box_counters_display()
                logger.info(f"Общее количество коробов Wildberries по плану: {self.wb_total_boxes}")
        except Exception as e:
            logger.error(f"Ошибка при обновлении счетчика коробов Wildberries: {str(e)}", exc_info=True)
    
    def update_yandex_total_boxes(self):
        """
        Обновляет счетчик общего количества коробов Яндекс.Маркет по плану
        """
        try:
            if self.yandex_excel_handler.df is not None:
                # Получаем общее количество мест из Excel
                self.yandex_total_boxes = self.yandex_excel_handler.get_total_boxes()
                # Обновляем отображение в интерфейсе
                self.update_box_counters_display()
                logger.info(f"Общее количество коробов Яндекс.Маркет по плану: {self.yandex_total_boxes}")
        except Exception as e:
            logger.error(f"Ошибка при обновлении счетчика коробов Яндекс.Маркет: {str(e)}", exc_info=True)
    
    def update_box_counters_display(self):
        """
        Обновляет отображение счетчиков коробов в интерфейсе
        """
        try:
            # Обновляем счетчики для OZON
            progress_ozon = 0
            if self.ozon_total_boxes > 0:
                progress_ozon = int(self.ozon_printed_boxes / self.ozon_total_boxes * 100)
            self.ozon_boxes_label.setText(f"Коробов: {self.ozon_printed_boxes}/{self.ozon_total_boxes} ({progress_ozon}%)")
            
            # Обновляем счетчики для Wildberries
            progress_wb = 0
            if self.wb_total_boxes > 0:
                progress_wb = int(self.wb_printed_boxes / self.wb_total_boxes * 100)
            self.wb_boxes_label.setText(f"Коробов: {self.wb_printed_boxes}/{self.wb_total_boxes} ({progress_wb}%)")
            
            # Обновляем счетчики для Яндекс.Маркет
            progress_yandex = 0
            if self.yandex_total_boxes > 0:
                progress_yandex = int(self.yandex_printed_boxes / self.yandex_total_boxes * 100)
            self.yandex_boxes_label.setText(f"Коробов: {self.yandex_printed_boxes}/{self.yandex_total_boxes} ({progress_yandex}%)")
            
            # Устанавливаем цвета в зависимости от прогресса
            self.update_counter_colors()
        except Exception as e:
            logger.error(f"Ошибка при обновлении отображения счетчиков: {str(e)}", exc_info=True)
            
    def update_counter_colors(self):
        """
        Обновляет цвета счетчиков в зависимости от прогресса
        """
        try:
            # OZON
            if self.ozon_total_boxes > 0:
                progress_ozon = self.ozon_printed_boxes / self.ozon_total_boxes
                if progress_ozon < 0.5:
                    self.ozon_boxes_label.setStyleSheet("color: #e74c3c; font-weight: bold;")  # Красный
                elif progress_ozon < 0.9:
                    self.ozon_boxes_label.setStyleSheet("color: #f39c12; font-weight: bold;")  # Оранжевый
                else:
                    self.ozon_boxes_label.setStyleSheet("color: #2ecc71; font-weight: bold;")  # Зеленый
            
            # Wildberries
            if self.wb_total_boxes > 0:
                progress_wb = self.wb_printed_boxes / self.wb_total_boxes
                if progress_wb < 0.5:
                    self.wb_boxes_label.setStyleSheet("color: #e74c3c; font-weight: bold;")  # Красный
                elif progress_wb < 0.9:
                    self.wb_boxes_label.setStyleSheet("color: #f39c12; font-weight: bold;")  # Оранжевый
                else:
                    self.wb_boxes_label.setStyleSheet("color: #2ecc71; font-weight: bold;")  # Зеленый
            
            # Яндекс.Маркет
            if self.yandex_total_boxes > 0:
                progress_yandex = self.yandex_printed_boxes / self.yandex_total_boxes
                if progress_yandex < 0.5:
                    self.yandex_boxes_label.setStyleSheet("color: #e74c3c; font-weight: bold;")  # Красный
                elif progress_yandex < 0.9:
                    self.yandex_boxes_label.setStyleSheet("color: #f39c12; font-weight: bold;")  # Оранжевый
                else:
                    self.yandex_boxes_label.setStyleSheet("color: #2ecc71; font-weight: bold;")  # Зеленый
        except Exception as e:
            logger.error(f"Ошибка при обновлении цветов счетчиков: {str(e)}", exc_info=True)
    
    def reset_box_counters(self):
        """
        Сбрасывает счетчики напечатанных коробов
        """
        try:
            # Сбрасываем счетчики напечатанных коробов
            self.ozon_printed_boxes = 0
            self.wb_printed_boxes = 0
            self.yandex_printed_boxes = 0
            
            # Очищаем множества напечатанных ЗНД
            self.ozon_printed_znd.clear()
            self.wb_printed_znd.clear()
            self.yandex_printed_znd.clear()
            
            # Обновляем отображение
            self.update_box_counters_display()
            
            logger.info("Счетчики коробов сброшены")
        except Exception as e:
            logger.error(f"Ошибка при сбросе счетчиков коробов: {str(e)}", exc_info=True)
    
    def update_printer_list(self):
        """
        Обновление списка доступных принтеров
        """
        try:
            import win32print
            printers = win32print.EnumPrinters(win32print.PRINTER_ENUM_LOCAL)
            
            # Сохраняем текущий выбранный принтер
            current_printer = self.printer_select.currentText()
            
            # Получаем список имен принтеров
            new_printers = [printer[2] for printer in printers]
            logger.debug(f"Найдено принтеров: {len(new_printers)}")
            
            # Проверяем, изменился ли список принтеров
            current_items = [self.printer_select.itemText(i) for i in range(self.printer_select.count())]
            if set(new_printers) == set(current_items):
                logger.debug("Список принтеров не изменился")
                return
                
            # Очищаем и заполняем список принтеров
            self.printer_select.clear()
            for printer_name in new_printers:
                self.printer_select.addItem(printer_name)
                logger.debug(f"Добавлен принтер: {printer_name}")
            
            # Пытаемся восстановить ранее выбранный принтер
            if current_printer:
                index = self.printer_select.findText(current_printer)
                if index >= 0:
                    self.printer_select.setCurrentIndex(index)
                    logger.debug(f"Восстановлен выбранный принтер: {current_printer}")
                else:
                    logger.warning(f"Ранее выбранный принтер недоступен: {current_printer}")
            
            # Если принтер не выбран, пытаемся найти Zebra
            if not self.printer_select.currentText():
                for i in range(self.printer_select.count()):
                    printer_name = self.printer_select.itemText(i).lower()
                    if 'zebra' in printer_name or 'gx420' in printer_name:
                        self.printer_select.setCurrentIndex(i)
                        logger.info(f"Автоматически выбран принтер Zebra: {self.printer_select.itemText(i)}")
                        break
            
        except Exception as e:
            logger.error(f"Ошибка при обновлении списка принтеров: {str(e)}", exc_info=True)
            # Не показываем сообщение об ошибке пользователю при автоматическом обновлении
            # QMessageBox.warning(self, "Ошибка", f"Не удалось получить список принтеров: {str(e)}")
    
    def on_printer_changed(self, printer_name):
        """
        Обработчик смены принтера
        """
        if printer_name:
            try:
                # Создаем новый экземпляр принтера с выбранным именем
                self.printer = ZebraPrinter(printer_name)
                
                # Обновляем статус
                status = self.printer.get_printer_status()
                status_text = "Статус принтера: "
                if status['is_ready']:
                    status_text += "Готов к печати"
                elif status['is_error']:
                    status_text += "Ошибка"
                elif status['is_offline']:
                    status_text += "Не подключен"
                else:
                    status_text += "Занят"
                self.printer_status.setText(status_text)
                
            except Exception as e:
                QMessageBox.warning(self, "Ошибка", f"Не удалось подключиться к принтеру: {str(e)}")
                self.printer_status.setText("Статус принтера: Ошибка подключения")
    
    def find_and_print(self):
        """
        Поиск и печать этикетки по номеру ЗНД
        """
        try:
            # Показываем индикатор загрузки
            self.show_loading()
            
            # Получаем номер ЗНД и обрабатываем его
            # Определяем, какая вкладка активна
            current_tab_index = self.tab_widget.currentIndex()
            
            # Выбираем соответствующее поле ввода в зависимости от активной вкладки
            if current_tab_index == 1:  # Вкладка Wildberries (индекс 1)
                raw_input = self.wb_znd_input.text().strip()
            elif current_tab_index == 2:  # Вкладка Яндекс.Маркет (индекс 2)
                raw_input = self.yandex_znd_input.text().strip()
            else:  # Вкладка OZON (индекс 0) или любая другая
                raw_input = self.znd_input.text().strip()
                
            if not raw_input:
                QMessageBox.warning(self, "Предупреждение", "Введите номер ЗНД")
                self.hide_loading()
                return
            
            # Извлекаем только цифры из входной строки
            digits = ''.join(filter(str.isdigit, raw_input))
            logger.debug(f"Полученные цифры из сканера: {digits}")
            
            # Берем последние 8 цифр как номер ЗНД
            znd_number = digits[-8:] if len(digits) >= 8 else digits
            logger.debug(f"Извлечен номер ЗНД: {znd_number}")
            
            if len(znd_number) != 8:
                QMessageBox.warning(self, "Предупреждение", "Неверный формат номера ЗНД")
                return
                
            # Проверяем, не была ли уже напечатана этикетка для этого ЗНД
            if current_tab_index == 1 and znd_number in self.wb_printed_znd:  # Вкладка Wildberries
                if QMessageBox.question(self, "Предупреждение", 
                                      f"Этикетка для ЗНД {znd_number} уже была напечатана. Напечатать еще раз?",
                                      QMessageBox.Yes | QMessageBox.No) == QMessageBox.No:
                    self.hide_loading()
                    return
            elif current_tab_index == 2 and znd_number in self.yandex_printed_znd:  # Вкладка Яндекс.Маркет
                if QMessageBox.question(self, "Предупреждение", 
                                      f"Этикетка для ЗНД {znd_number} уже была напечатана. Напечатать еще раз?",
                                      QMessageBox.Yes | QMessageBox.No) == QMessageBox.No:
                    self.hide_loading()
                    return
            elif current_tab_index == 0 and znd_number in self.ozon_printed_znd:  # Вкладка OZON
                if QMessageBox.question(self, "Предупреждение", 
                                      f"Этикетка для ЗНД {znd_number} уже была напечатана. Напечатать еще раз?",
                                      QMessageBox.Yes | QMessageBox.No) == QMessageBox.No:
                    self.hide_loading()
                    return
                
            logger.info(f"Поиск этикетки для ЗНД: {znd_number}")
            
            # Определяем, какие обработчики использовать в зависимости от активной вкладки
            current_tab_index = self.tab_widget.currentIndex()
            
            if current_tab_index == 1:  # Вкладка Wildberries
                # Проверяем, загружен ли Excel файл
                if self.wb_excel_handler.df is None:
                    QMessageBox.warning(self, "Предупреждение", "Excel файл Wildberries не загружен. Пожалуйста, загрузите файл.")
                    self.hide_loading()
                    return
                    
                # Проверяем, загружен ли PDF файл
                if not self.wb_pdf_handler.pages:
                    QMessageBox.warning(self, "Предупреждение", "PDF файл Wildberries не загружен. Пожалуйста, загрузите файл.")
                    self.hide_loading()
                    return
                    
                # Получаем номер заказа из Excel
                order_number = self.wb_excel_handler.find_order_number(znd_number)
                logger.info(f"Найден номер заказа Wildberries: {order_number}")
                
                # Разбираем номер заказа на префикс и суффикс для дополнительной проверки
                prefix, suffix = self.wb_excel_handler.get_order_parts(order_number)
                if prefix and suffix:
                    logger.info(f"Разобран номер заказа: префикс {prefix}, суффикс {suffix}")
                
                # Обновляем статус на сканирование QR-кода
                self.show_loading(is_wb=True, status_type="qr_scanning")
                
                # Ищем страницу с этим номером заказа в PDF, передаем также номер ЗНД для дополнительной проверки
                page_num = self.wb_pdf_handler.find_wb_code_page(order_number, znd_number)
                
                # Обновляем статус на обработку изображения
                self.show_loading(is_wb=True, status_type="processing")
                
            elif current_tab_index == 2:  # Вкладка Яндекс.Маркет
                # Проверяем, загружен ли Excel файл
                if self.yandex_excel_handler.df is None:
                    QMessageBox.warning(self, "Предупреждение", "Excel файл Яндекс.Маркет не загружен. Пожалуйста, загрузите файл.")
                    self.hide_loading()
                    return
                    
                # Проверяем, загружен ли PDF файл
                if not self.yandex_pdf_handler.pages:
                    QMessageBox.warning(self, "Предупреждение", "PDF файл Яндекс.Маркет не загружен. Пожалуйста, загрузите файл.")
                    self.hide_loading()
                    return
                    
                # Получаем номер заказа из Excel
                order_number = self.yandex_excel_handler.find_order_number(znd_number)
                logger.info(f"Найден номер заказа Яндекс.Маркет: {order_number}")
                
                # Обновляем статус на поиск этикетки
                self.show_loading(is_yandex=True, status_type="searching")
                
                # Ищем страницу с этим номером заказа в PDF
                page_num = self.yandex_pdf_handler.find_fbs_code_page(order_number)
                
                # Обновляем статус на обработку изображения
                self.show_loading(is_yandex=True, status_type="processing")
                
            else:  # Вкладка OZON (индекс 0) или любая другая
                # Проверяем, загружен ли Excel файл
                if self.excel_handler.df is None:
                    QMessageBox.warning(self, "Предупреждение", "Excel файл OZON не загружен. Пожалуйста, загрузите файл.")
                    self.hide_loading()
                    return
                    
                # Проверяем, загружен ли PDF файл
                if not self.pdf_handler.pages:
                    QMessageBox.warning(self, "Предупреждение", "PDF файл OZON не загружен. Пожалуйста, загрузите файл.")
                    self.hide_loading()
                    return
                    
                # Получаем номер заказа из Excel
                order_number = self.excel_handler.find_order_number(znd_number)
                logger.info(f"Найден номер заказа OZON: {order_number}")
                
                # Обновляем статус на поиск этикетки
                self.show_loading(status_type="searching")
                
                # Ищем страницу с этим номером заказа в PDF
                page_num = self.pdf_handler.find_fbs_code_page(order_number)
                
                # Обновляем статус на обработку изображения
                self.show_loading(status_type="processing")
            
            if page_num == -1:
                raise ValueError(f"Этикетка с номером заказа {order_number} не найдена в PDF")
                
            logger.info(f"Найдена страница {page_num + 1}")
            
            # Получаем страницу и печатаем её в зависимости от активной вкладки
            if current_tab_index == 1:  # Вкладка Wildberries
                page = self.wb_pdf_handler.pages[page_num]
            elif current_tab_index == 2:  # Вкладка Яндекс.Маркет
                page = self.yandex_pdf_handler.pages[page_num]
            else:  # Вкладка OZON
                page = self.pdf_handler.pages[page_num]
            
            # Предварительная обработка изображения
            # Увеличиваем контраст
            enhancer = ImageEnhance.Contrast(page)
            page = enhancer.enhance(2.0)
            
            # Увеличиваем резкость
            enhancer = ImageEnhance.Sharpness(page)
            page = enhancer.enhance(2.0)
            
            # Поворачиваем изображение на 90 градусов против часовой стрелки
            page = page.rotate(0, expand=True)
            logger.debug("Изображение повернуто на 90 градусов")
            
            # Получаем пользовательские настройки
            try:
                width_mm = float(self.ozon_width_input.text())
                height_mm = float(self.ozon_height_input.text())
                dpi = float(self.ozon_dpi_input.text())
            except ValueError:
                # Если не удалось преобразовать в число, используем значения по умолчанию
                width_mm, height_mm = 56, 85
                dpi = 207
                logger.warning("Некорректные значения размеров или DPI, используются значения по умолчанию")
            
            # Масштабируем изображение до точного размера этикетки
            scale_factor = 1.0  # Используем точный масштаб
            width_dots = int(width_mm * dpi / 25.4 * scale_factor)
            height_dots = int(height_mm * dpi / 25.4 * scale_factor)
            logger.debug(f"Размер этикетки в точках: {width_dots}x{height_dots}")
            page = page.resize((width_dots, height_dots), Image.Resampling.LANCZOS)
            
            # Показываем предпросмотр
            # Сохраняем во временный файл для предпросмотра
            with tempfile.NamedTemporaryFile(suffix='.png', delete=False) as tmp_file:
                page.save(tmp_file.name)
            
            # Загружаем изображение в QPixmap
            pixmap = QPixmap(tmp_file.name)
            scaled_pixmap = pixmap.scaled(
                self.preview_area.size(),
                Qt.AspectRatioMode.KeepAspectRatio
            )
            self.preview_area.setPixmap(scaled_pixmap)
            
            # Очищаем ссылки на pixmap перед удалением файла
            pixmap = None
            scaled_pixmap = None
            
            try:
                os.unlink(tmp_file.name)  # Удаляем временный файл
            except Exception as e:
                logger.warning(f"Не удалось удалить временный файл {tmp_file.name}: {e}")
                # Продолжаем выполнение, так как это некритичная ошибка
            
            # Сохраняем обработанное изображение для отладки
            debug_image_path = "debug_processed.png"
            page.save(debug_image_path)
            logger.debug(f"Сохранено обработанное изображение: {debug_image_path}")
            
            # Обновляем статус на печать
            if current_tab_index == 1:  # Вкладка Wildberries
                self.show_loading(is_wb=True, status_type="printing")
            elif current_tab_index == 2:  # Вкладка Яндекс.Маркет
                self.show_loading(is_yandex=True, status_type="printing")
            else:  # Вкладка OZON
                self.show_loading(status_type="printing")
                
            # Конвертируем изображение в графические данные
            logger.info("Конвертируем изображение в формат ZPL")
            image_data = convert_image_to_zpl(page)
            logger.debug(f"Получены ZPL данные размером {len(image_data)} байт")

            # Рассчитываем ширину и длину в точках для ZPL
            width_dots_zpl = int(width_mm * dpi / 25.4)
            height_dots_zpl = int(height_mm * dpi / 25.4)
            
            # Используем точные размеры этикетки 42x59 мм
            # Без масштабирования, чтобы сохранить точные пропорции
            
            # Логируем для отладки
            logger.debug(f"Размеры для Ozon: {width_mm}x{height_mm} мм, DPI: {dpi}")
            logger.debug(f"Размеры в точках для ZPL: {width_dots_zpl}x{height_dots_zpl}")
            logger.debug(f"Фактический размер изображения: {page.width}x{page.height} пикселей")
            
            
            zpl_prefix = (
                "^XA"  # Начало формата
                "^PR8,8,8"  # Скорость печати
                f"^PW{width_dots_zpl}"  # Ширина печати на основе пользовательских настроек
                f"^LL{height_dots_zpl}"  # Длина этикетки на основе пользовательских настроек
                "^LT0"  # Верхний отступ = 0
                "^LS0"  # Без левого сдвига
                "^LH0,0"  # Начало координат без смещения вправо
                "^PO0"  # Ориентация портретная
                "^MNY"  # Носитель — этикетки с зазором
                "^MTD"  # Прямая термопечать
                "^PMN"  # Зеркальная печать выкл
                "^FO0,0"  # Позиция первого объекта без отступов
            )
            zpl_suffix = "^XZ"

            # Собираем полную ZPL команду
            printer_data = (zpl_prefix + image_data.decode('utf-8') + zpl_suffix).encode('utf-8')
            
            # Сохраняем данные для отладки
            with open("debug_printer_data.bin", "wb") as f:
                f.write(printer_data)
            logger.debug("Сохранены данные для печати в debug_printer_data.bin")
            
            # Печатаем этикетку
            logger.info("Отправляем данные на принтер")
            self.printer.print_label(printer_data, is_raw_image=False)
            
            logger.info("Печать успешно завершена")
            logger.info("Этикетка отправлена на печать")
            
            # Очищаем поле ввода после успешной печати
            # Определяем, какая вкладка активна
            current_tab_index = self.tab_widget.currentIndex()
            
            # Обновляем счетчики напечатанных этикеток
            if current_tab_index == 1:  # Вкладка Wildberries
                # Добавляем ЗНД в множество напечатанных и обновляем счетчик
                self.wb_printed_znd.add(znd_number)
                self.wb_printed_boxes = len(self.wb_printed_znd)
                self.update_box_counters_display()
                
                # Очищаем поле ввода и устанавливаем на него фокус
                self.wb_znd_input.clear()
                self.wb_znd_input.setFocus()
            elif current_tab_index == 2:  # Вкладка Яндекс.Маркет
                # Добавляем ЗНД в множество напечатанных и обновляем счетчик
                self.yandex_printed_znd.add(znd_number)
                self.yandex_printed_boxes = len(self.yandex_printed_znd)
                self.update_box_counters_display()
                
                # Очищаем поле ввода и устанавливаем на него фокус
                self.yandex_znd_input.clear()
                self.yandex_znd_input.setFocus()
            else:  # Вкладка OZON
                # Добавляем ЗНД в множество напечатанных и обновляем счетчик
                self.ozon_printed_znd.add(znd_number)
                self.ozon_printed_boxes = len(self.ozon_printed_znd)
                self.update_box_counters_display()
                
                # Очищаем поле ввода и устанавливаем на него фокус
                self.znd_input.clear()
                self.znd_input.setFocus()
            
        except Exception as e:
            logger.error(f"Ошибка при поиске и печати: {str(e)}", exc_info=True)
            # Очищаем поле ввода в зависимости от активной вкладки
            current_tab_index = self.tab_widget.currentIndex()
            if current_tab_index == 1:  # Вкладка Wildberries
                self.wb_znd_input.clear()
                input_field = self.wb_znd_input
            elif current_tab_index == 2:  # Вкладка Яндекс.Маркет
                self.yandex_znd_input.clear()
                input_field = self.yandex_znd_input
            else:  # Вкладка OZON
                self.znd_input.clear()
                input_field = self.znd_input
                
            # Показываем сообщение об ошибке
            QMessageBox.critical(self, "Ошибка", str(e))
            # Устанавливаем фокус с небольшой задержкой
            QTimer.singleShot(100, lambda: input_field.setFocus())
            
            # В случае ошибки показываем статус ошибки
            if self.is_searching:
                self.hide_loading(status_type="error")
        else:
            # Если всё прошло успешно, показываем статус успеха
            if self.is_searching:
                self.hide_loading(status_type="success")
        finally:
            # Сбрасываем флаг поиска, если он ещё активен
            self.is_searching = False
            self.is_qr_scanning = False
            
    def print_wb_page(self):
        """Печать выбранной страницы Wildberries"""
        try:
            if not self.printer:
                QMessageBox.warning(self, "Предупреждение", "Выберите принтер")
                return
                
            # Получаем индекс выбранной страницы
            index = self.wb_page_select.currentIndex()
            if index < 0:
                return
                
            # Получаем и обрабатываем страницу
            page = self.wb_pdf_handler.pages[index]
            
            # Поворачиваем изображение
            page = page.rotate(0, expand=True)
            
            # Получаем пользовательские настройки
            try:
                width_mm = float(self.wb_width_input.text())
                height_mm = float(self.wb_height_input.text())
                dpi = float(self.wb_dpi_input.text())
            except ValueError:
                # Если не удалось преобразовать в число, используем значения по умолчанию
                width_mm, height_mm = 85, 56
                dpi = 207
                logger.warning("Некорректные значения размеров или DPI, используются значения по умолчанию")
            
            # Масштабируем изображение
            scale_factor = 1.0
            width_dots = int(width_mm * dpi / 25.4 * scale_factor)
            height_dots = int(height_mm * dpi / 25.4 * scale_factor)
            page = page.resize((width_dots, height_dots), Image.Resampling.LANCZOS)
            
            # Конвертируем изображение в графические данные
            image_data = convert_image_to_zpl(page)
            
            # Формируем ZPL команды для печати с минимальными полями
            # Рассчитываем ширину и длину в точках
            width_dots_zpl = int(width_mm * dpi / 25.4)
            height_dots_zpl = int(height_mm * dpi / 25.4)
            
            # Используем точные размеры этикетки 59x40 мм
            # Без масштабирования, чтобы сохранить точные пропорции
            
            # Логируем для отладки
            logger.debug(f"Размеры для Wildberries: {width_mm}x{height_mm} мм, DPI: {dpi}")
            logger.debug(f"Размеры в точках для ZPL: {width_dots_zpl}x{height_dots_zpl}")
            logger.debug(f"Фактический размер изображения: {page.width}x{page.height} пикселей")
            
            zpl_prefix = (
                "^XA"          # Начало формата
                "^PR8,8,8"     # Скорость печати
                "^LH0,0"       # Начало координат без смещения
                f"^PW{width_dots_zpl}"  # Ширина печати на основе пользовательских настроек
                f"^LL{height_dots_zpl}"  # Длина этикетки на основе пользовательских настроек
                "^LS0"         # Без левого сдвига
                "^PO0"         # Ориентация портретная
                "^MNY"         # Носитель без промежутков
                "^MTD"         # Тип носителя - прямая термопечать
                "^PMN"         # Зеркальная печать выключена
                "^FO0,0"      # Позиция объекта без отступов
            )
            zpl_suffix = "^XZ"  # Конец формата
            
            # Собираем полную ZPL команду
            printer_data = (zpl_prefix + image_data.decode('utf-8') + zpl_suffix).encode('utf-8')
            
            # Печатаем
            self.printer.print_label(printer_data, is_raw_image=False)
            
            logger.info("Этикетка Wildberries отправлена на печать")
            
            # Возвращаем фокус на поле ЗНД
            self.wb_znd_input.setFocus()
            
        except Exception as e:
            logger.error(f"Ошибка при печати: {str(e)}", exc_info=True)
            QMessageBox.critical(self, "Ошибка", str(e))
    
    def find_and_print_yandex(self):
        """
        Поиск и печать этикетки по номеру ЗНД для Яндекс.Маркет
        Если для одного ЗНД есть несколько этикеток, печатает следующую непечатанную
        """
        try:
            # Показываем индикатор загрузки
            self.show_loading(is_yandex=True)
            
            # Получаем номер ЗНД и обрабатываем его
            raw_input = self.yandex_znd_input.text().strip()
            if not raw_input:
                QMessageBox.warning(self, "Предупреждение", "Введите номер ЗНД")
                self.hide_loading(is_yandex=True)
                return
            
            # Извлекаем только цифры из входной строки
            digits = ''.join(filter(str.isdigit, raw_input))
            logger.debug(f"Полученные цифры из сканера (Яндекс): {digits}")
            
            # Берем последние 8 цифр как номер ЗНД
            znd_number = digits[-8:] if len(digits) >= 8 else digits
            logger.debug(f"Извлечен номер ЗНД (Яндекс): {znd_number}")
            
            if len(znd_number) != 8:
                QMessageBox.warning(self, "Предупреждение", "Неверный формат номера ЗНД")
                self.hide_loading(is_yandex=True)
                return
                
            logger.info(f"Поиск этикетки для ЗНД (Яндекс): {znd_number}")
            
            # Получаем номер заказа из Excel
            order_number = self.yandex_excel_handler.find_order_number(znd_number)
            logger.info(f"Найден номер заказа Яндекс.Маркет: {order_number}")
            
            # Проверяем, есть ли у нас уже напечатанные этикетки для этого ЗНД
            printed_pages = self.yandex_printed_labels.get(znd_number, [])
            
            # Сначала ищем все страницы с этим номером заказа
            all_pages = self.yandex_pdf_handler.find_all_fbs_code_pages(order_number)
            
            if not all_pages:
                raise ValueError(f"Этикетка с номером заказа {order_number} не найдена в PDF")
                
            # Находим страницы, которые еще не были напечатаны
            unprinted_pages = [page for page in all_pages if page not in printed_pages]
            
            # Если все страницы уже напечатаны, начинаем сначала
            if not unprinted_pages:
                logger.info(f"Все этикетки для ЗНД {znd_number} уже были напечатаны, начинаем сначала")
                unprinted_pages = all_pages
                # Сбрасываем список напечатанных страниц для этого ЗНД
                self.yandex_printed_labels[znd_number] = []
                
            # Берем первую ненапечатанную страницу
            page_num = unprinted_pages[0]
            
            # Добавляем страницу в список напечатанных
            if znd_number not in self.yandex_printed_labels:
                self.yandex_printed_labels[znd_number] = []
            self.yandex_printed_labels[znd_number].append(page_num)
            
            # Обновляем информацию о текущей этикетке
            current_label = len(self.yandex_printed_labels[znd_number])
            total_labels = len(all_pages)
            
            logger.info(f"Найдена страница {page_num + 1} (этикетка {current_label} из {total_labels})")
            
            # Обновляем информацию в интерфейсе
            self.yandex_current_order_label.setText(f"{order_number}")
            self.yandex_current_znd_label.setText(f"{znd_number}")
            self.yandex_labels_status.setText(f"Этикетка {current_label} из {total_labels}")
            
            # Получаем страницу и печатаем её
            page = self.yandex_pdf_handler.pages[page_num]
            
            # Предварительная обработка изображения
            # Увеличиваем контраст
            enhancer = ImageEnhance.Contrast(page)
            page = enhancer.enhance(2.0)
            
            # Увеличиваем резкость
            enhancer = ImageEnhance.Sharpness(page)
            page = enhancer.enhance(2.0)
            
            # Поворачиваем изображение на 90 градусов против часовой стрелки
            page = page.rotate(90, expand=True)
            logger.debug("Изображение повернуто на 90 градусов (Яндекс)")
            
            # Получаем пользовательские настройки
            try:
                width_mm = float(self.yandex_width_input.text())
                height_mm = float(self.yandex_height_input.text())
                dpi = float(self.yandex_dpi_input.text())
            except ValueError:
                # Если не удалось преобразовать в число, используем значения по умолчанию
                width_mm, height_mm = 85, 56
                dpi = 207
                logger.warning("Некорректные значения размеров или DPI, используются значения по умолчанию (Яндекс)")
            
            # Масштабируем изображение до точного размера этикетки
            scale_factor = 1.0  # Используем точный масштаб
            width_dots = int(width_mm * dpi / 25.4 * scale_factor)
            height_dots = int(height_mm * dpi / 25.4 * scale_factor)
            logger.debug(f"Размер этикетки в точках (Яндекс): {width_dots}x{height_dots}")
            page = page.resize((width_dots, height_dots), Image.Resampling.LANCZOS)
            
            # Показываем предпросмотр
            # Сохраняем во временный файл для предпросмотра
            with tempfile.NamedTemporaryFile(suffix='.png', delete=False) as tmp_file:
                page.save(tmp_file.name)
            
            # Загружаем изображение в QPixmap
            pixmap = QPixmap(tmp_file.name)
            scaled_pixmap = pixmap.scaled(
                self.yandex_preview.size(),
                Qt.AspectRatioMode.KeepAspectRatio
            )
            self.yandex_preview.setPixmap(scaled_pixmap)
            
            # Очищаем ссылки на pixmap перед удалением файла
            pixmap = None
            scaled_pixmap = None
            
            try:
                os.unlink(tmp_file.name)  # Удаляем временный файл
            except Exception as e:
                logger.warning(f"Не удалось удалить временный файл {tmp_file.name}: {e}")
                # Продолжаем выполнение, так как это некритичная ошибка
            
            # Сохраняем обработанное изображение для отладки
            debug_image_path = "debug_yandex_processed.png"
            page.save(debug_image_path)
            logger.debug(f"Сохранено обработанное изображение: {debug_image_path}")
            
            # Конвертируем изображение в графические данные
            logger.info("Конвертируем изображение в формат ZPL (Яндекс)")
            image_data = convert_image_to_zpl(page)
            logger.debug(f"Получены ZPL данные размером {len(image_data)} байт")

            # Рассчитываем ширину и длину в точках для ZPL
            width_dots_zpl = int(width_mm * dpi / 25.4)
            height_dots_zpl = int(height_mm * dpi / 25.4)
            
            # Используем точные размеры этикетки 59x40 мм
            # Без масштабирования, чтобы сохранить точные пропорции
            
            # Логируем для отладки
            logger.debug(f"Размеры для Яндекс.Маркет: {width_mm}x{height_mm} мм, DPI: {dpi}")
            logger.debug(f"Размеры в точках для ZPL: {width_dots_zpl}x{height_dots_zpl}")
            logger.debug(f"Фактический размер изображения: {page.width}x{page.height} пикселей")
            
            zpl_prefix = (
                "^XA"  # Начало формата
                "^PR8,8,8"  # Скорость печати
                f"^PW{width_dots_zpl}"  # Ширина печати на основе пользовательских настроек
                f"^LL{height_dots_zpl}"  # Длина этикетки на основе пользовательских настроек
                "^LT0"  # Верхний отступ = 0
                "^LS0"  # Без левого сдвига
                "^LH0,0"  # Начало координат без смещения вправо
                "^PO0"  # Ориентация портретная
                "^MNY"  # Носитель — этикетки с зазором
                "^MTD"  # Прямая термопечать
                "^PMN"  # Зеркальная печать выкл
                "^FO0,0"  # Позиция первого объекта без отступов
            )
            zpl_suffix = "^XZ"

            # Собираем полную ZPL команду
            printer_data = (zpl_prefix + image_data.decode('utf-8') + zpl_suffix).encode('utf-8')
            
            # Сохраняем данные для отладки
            with open("debug_yandex_printer_data.bin", "wb") as f:
                f.write(printer_data)
            logger.debug("Сохранены данные для печати в debug_yandex_printer_data.bin")
            
            # Печатаем этикетку
            logger.info("Отправляем данные на принтер (Яндекс)")
            self.printer.print_label(printer_data, is_raw_image=False)
            
            logger.info("Печать успешно завершена (Яндекс)")
            logger.info("Этикетка Яндекс.Маркет отправлена на печать")
            
            # Очищаем поле ввода после успешной печати
            # Добавляем ЗНД в множество напечатанных
            self.yandex_printed_znd.add(znd_number)
            
            # Увеличиваем счетчик напечатанных коробов на 1 при каждой печати
            # вместо подсчета только уникальных ЗНД
            self.yandex_printed_boxes += 1
            logger.info(f"Увеличен счетчик напечатанных коробов Яндекс.Маркет: {self.yandex_printed_boxes}")
            self.update_box_counters_display()
            
            self.yandex_znd_input.clear()
            self.yandex_znd_input.setFocus()
            
        except Exception as e:
            logger.error(f"Ошибка при поиске и печати (Яндекс): {str(e)}", exc_info=True)
            # При ошибке очищаем поле ввода
            self.yandex_znd_input.clear()
            # Показываем сообщение об ошибке
            QMessageBox.critical(self, "Ошибка", str(e))
            # Устанавливаем фокус с небольшой задержкой
            QTimer.singleShot(100, lambda: self.yandex_znd_input.setFocus())
        finally:
            # В любом случае скрываем индикатор загрузки
            self.hide_loading(is_yandex=True)