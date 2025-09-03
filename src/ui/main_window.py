from PyQt5.QtWidgets import (QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
                             QPushButton, QLabel, QTextEdit, QMessageBox,
                             QFormLayout, QLineEdit, QGroupBox, QComboBox,
                             QFileDialog, QListWidget, QTabWidget)
from PyQt5.QtCore import QTimer, Qt
from PyQt5.QtGui import QMovie
from PyQt5.QtCore import Qt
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
        
        # Инициализация компонентов
        self.printer = None
        self.qr_generator = QRGenerator()
        self.template_generator = LabelTemplate()
        self.pdf_handler = PDFHandler()
        self.excel_handler = ExcelHandler()
        
        # Переменные для хранения путей к файлам
        self.current_pdf_path = "Файл PDF не загружен"
        self.current_excel_path = "Файл Excel не загружен"
        
        # Флаг для отслеживания состояния поиска
        self.is_searching = False
        
        # Таймер для автоматического обновления списка принтеров
        self.printer_update_timer = QTimer()
        self.printer_update_timer.timeout.connect(self.update_printer_list)
        self.printer_update_timer.start(5000)  # Обновление каждые 5 секунд
        
        # Настройка UI
        self.setup_ui()
        
        # Сразу обновляем список принтеров
        self.update_printer_list()
        
    def show_loading(self):
        """Показать индикатор загрузки"""
        self.is_searching = True
        self.loading_movie.start()
        self.loading_label.show()
        self.find_button.setEnabled(False)
        self.znd_input.setEnabled(False)
        
    def hide_loading(self):
        """Скрыть индикатор загрузки"""
        self.is_searching = False
        self.loading_movie.stop()
        self.loading_label.hide()
        self.find_button.setEnabled(True)
        self.znd_input.setEnabled(True)
        
    def on_znd_input_changed(self, text):
        """Обработчик изменения текста в поле ввода"""
        # Если уже идет поиск, игнорируем
        if self.is_searching:
            return
            
        # Проверяем длину введенного текста
        if len(text.strip()) >= 13:  # Достаточная длина для штрих-кода
            # Запускаем таймер (небольшая задержка для уверенности, что сканирование завершено)
            self.search_timer.start(100)  # 100 мс задержка
        
    def setup_ui(self):
        """
        Настройка пользовательского интерфейса
        """
        # Создаем центральный виджет
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        # Создаем главный layout
        main_layout = QVBoxLayout(central_widget)
        
        # Создаем вкладки
        self.tab_widget = QTabWidget()
        main_layout.addWidget(self.tab_widget)
        
        # Создаем вкладку OZON
        ozon_tab = QWidget()
        ozon_layout = QVBoxLayout(ozon_tab)
        
        # Добавляем панель управления в OZON
        control_panel = self.create_control_panel()
        ozon_layout.addWidget(control_panel)
        
        # Добавляем вкладку OZON
        self.tab_widget.addTab(ozon_tab, "OZON")
        
        # Создаем заглушки для других маркетплейсов
        wb_tab = QWidget()
        wb_layout = QVBoxLayout(wb_tab)
        wb_label = QLabel("Функционал Wildberries в разработке")
        wb_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        wb_layout.addWidget(wb_label)
        self.tab_widget.addTab(wb_tab, "Wildberries")
        
        yandex_tab = QWidget()
        yandex_layout = QVBoxLayout(yandex_tab)
        yandex_label = QLabel("Функционал Яндекс.Маркет в разработке")
        yandex_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        yandex_layout.addWidget(yandex_label)
        self.tab_widget.addTab(yandex_tab, "Яндекс.Маркет")
        
    def create_control_panel(self):
        """
        Создание панели управления
        """
        control_group = QGroupBox("Управление печатью")
        main_layout = QVBoxLayout()
        
        # Верхняя панель с файлами и принтером
        top_panel = QHBoxLayout()
        
        # Левая часть - файлы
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
        
        files_layout.addLayout(buttons_layout)
        
        # Информация о файлах
        self.pdf_label = QLabel(self.current_pdf_path)
        self.pdf_label.setStyleSheet("color: gray; font-style: italic; padding: 5px;")
        files_layout.addWidget(self.pdf_label)
        
        self.excel_label = QLabel(self.current_excel_path)
        self.excel_label.setStyleSheet("color: gray; font-style: italic; padding: 5px;")
        files_layout.addWidget(self.excel_label)
        
        files_group.setLayout(files_layout)
        top_panel.addWidget(files_group)
        
        # Правая часть - принтер
        printer_group = QGroupBox("Принтер")
        printer_layout = QVBoxLayout()
        
        # Выбор принтера
        printer_select_layout = QHBoxLayout()
        printer_select_layout.addWidget(QLabel("Принтер:"))
        self.printer_select = QComboBox()
        self.printer_select.setMinimumWidth(200)
        self.printer_select.currentTextChanged.connect(self.on_printer_changed)
        printer_select_layout.addWidget(self.printer_select)
        printer_layout.addLayout(printer_select_layout)
        
        # Статус принтера
        self.printer_status = QLabel("Статус принтера: Не подключен")
        self.printer_status.setStyleSheet("padding: 5px;")
        printer_layout.addWidget(self.printer_status)
        
        printer_group.setLayout(printer_layout)
        top_panel.addWidget(printer_group)
        
        main_layout.addLayout(top_panel)
        
        # Центральная часть - сканирование и предпросмотр
        central_layout = QHBoxLayout()
        
        # Левая часть - сканирование
        scan_group = QGroupBox("Сканирование")
        scan_layout = QVBoxLayout()
        
        # Поле для сканирования
        scan_input_layout = QHBoxLayout()
        scan_input_layout.addWidget(QLabel("Номер ЗНД:"))
        self.znd_input = QLineEdit()
        self.znd_input.setPlaceholderText("Отсканируйте штрих-код...")
        self.znd_input.setMinimumWidth(200)
        self.znd_input.textChanged.connect(self.on_znd_input_changed)
        scan_input_layout.addWidget(self.znd_input)
        
        # Индикатор загрузки и кнопка
        self.loading_label = QLabel()
        self.loading_movie = QMovie("loading.gif")
        self.loading_label.setMovie(self.loading_movie)
        self.loading_label.hide()
        scan_input_layout.addWidget(self.loading_label)
        
        self.find_button = QPushButton("Найти и напечатать")
        self.find_button.setMinimumWidth(150)
        self.find_button.clicked.connect(self.find_and_print)
        scan_input_layout.addWidget(self.find_button)
        
        scan_layout.addLayout(scan_input_layout)
        scan_group.setLayout(scan_layout)
        central_layout.addWidget(scan_group)
        
        main_layout.addLayout(central_layout)
        
        # Предпросмотр
        preview_group = QGroupBox("Предпросмотр этикетки")
        preview_layout = QVBoxLayout()
        
        self.preview_area = QLabel()
        self.preview_area.setMinimumSize(400, 300)
        self.preview_area.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_area.setStyleSheet("border: 1px solid #cccccc; background-color: white; padding: 10px;")
        preview_layout.addWidget(self.preview_area)
        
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
                QMessageBox.information(self, "Успех", "PDF файл успешно загружен")
                
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", str(e))
    
    def load_excel(self):
        """
        Загрузка Excel файла
        """
        try:
            file_path, _ = QFileDialog.getOpenFileName(
                self,
                "Выберите Excel файл",
                "",
                "Excel Files (*.xlsx *.xls)"
            )
            
            if file_path:
                self.excel_handler.load_excel(file_path)
                self.current_excel_path = os.path.basename(file_path)
                self.excel_label.setText(f"Excel: {self.current_excel_path}")
                self.excel_label.setStyleSheet("color: black; font-style: normal;")
                QMessageBox.information(self, "Успех", "Excel файл успешно загружен")
                
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", str(e))
    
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
                
            logger.info(f"Поиск этикетки для ЗНД: {znd_number}")
            
            # Получаем номер заказа из Excel
            order_number = self.excel_handler.find_order_number(znd_number)
            logger.info(f"Найден номер заказа: {order_number}")
            
            # Ищем страницу с этим номером заказа в PDF
            page_num = self.pdf_handler.find_fbs_code_page(order_number)
            if page_num == -1:
                raise ValueError(f"Этикетка с номером заказа {order_number} не найдена в PDF")
                
            logger.info(f"Найдена страница {page_num + 1}")
            
            # Получаем страницу и печатаем её
            page = self.pdf_handler.pages[page_num]
            
            # Предварительная обработка изображения
            # Увеличиваем контраст
            enhancer = ImageEnhance.Contrast(page)
            page = enhancer.enhance(2.0)
            
            # Увеличиваем резкость
            enhancer = ImageEnhance.Sharpness(page)
            page = enhancer.enhance(2.0)
            
            # Поворачиваем изображение на 90 градусов против часовой стрелки
            page = page.rotate(90, expand=True)
            logger.debug("Изображение повернуто на 90 градусов")
            
            # Масштабируем изображение до размера этикетки
            dpi = 207
            height_mm, width_mm = 59, 50  # размер этикетки
            scale_factor = 1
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
            
            # Конвертируем изображение в формат ZPL
            logger.info("Конвертируем изображение в формат ZPL")
            printer_data = convert_image_to_zpl(page)
            logger.debug(f"Получены ZPL данные размером {len(printer_data)} байт")
            
            # Сохраняем данные для отладки
            with open("debug_printer_data.bin", "wb") as f:
                f.write(printer_data)
            logger.debug("Сохранены данные для печати в debug_printer_data.bin")
            
            # Печатаем этикетку
            logger.info("Отправляем данные на принтер")
            self.printer.print_label(printer_data, is_raw_image=False)
            
            logger.info("Печать успешно завершена")
            QMessageBox.information(self, "Успех", "Этикетка отправлена на печать")
            
            # Очищаем поле ввода после успешной печати
            self.znd_input.clear()
            
        except Exception as e:
            logger.error(f"Ошибка при поиске и печати: {str(e)}", exc_info=True)
            QMessageBox.critical(self, "Ошибка", str(e))
        finally:
            # В любом случае скрываем индикатор загрузки
            self.hide_loading()