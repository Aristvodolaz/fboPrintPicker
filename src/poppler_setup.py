import os
import logging
import urllib.request
import zipfile
from pathlib import Path

logger = logging.getLogger(__name__)

def setup_poppler():
    """
    Автоматическая установка и настройка Poppler
    """
    try:
        # Проверяем, установлен ли уже Poppler
        path_dirs = os.environ.get('PATH', '').split(os.pathsep)
        poppler_in_path = any('poppler' in d.lower() for d in path_dirs)
        
        if poppler_in_path:
            logger.info("Poppler уже установлен")
            return True
            
        logger.info("Poppler не найден, начинаем установку")
        
        # Создаем директорию для Poppler в папке проекта
        project_dir = Path(__file__).parent.parent
        poppler_dir = project_dir / "poppler"
        poppler_dir.mkdir(exist_ok=True)
        
        # URL для скачивания Poppler
        poppler_url = "https://github.com/oschwartz10612/poppler-windows/releases/download/v23.08.0-0/Release-23.08.0-0.zip"
        
        # Скачиваем архив
        zip_path = poppler_dir / "poppler.zip"
        logger.info("Скачиваем Poppler...")
        urllib.request.urlretrieve(poppler_url, str(zip_path))
        
        # Распаковываем архив
        logger.info("Распаковываем архив...")
        with zipfile.ZipFile(zip_path, 'r') as zip_ref:
            zip_ref.extractall(poppler_dir)
        
        # Удаляем архив
        zip_path.unlink()
        
        # Добавляем путь в переменную окружения
        bin_path = poppler_dir / "Library" / "bin"
        os.environ['PATH'] = str(bin_path) + os.pathsep + os.environ.get('PATH', '')
        
        logger.info(f"Poppler успешно установлен в {bin_path}")
        return True
        
    except Exception as e:
        logger.error(f"Ошибка при установке Poppler: {str(e)}")
        return False

