"""
固件管理器 - 处理MicroPython固件下载和管理
"""
import os
import ssl
import urllib.request
from bs4 import BeautifulSoup
import threading

class FirmwareManager:
    def __init__(self, app):
        self.app = app
        self.esptool_manager = app.esptool_manager
    
    def scan_firmware_dir(self):
        """扫描固件目录"""
        self.app.log_message("system", "正在扫描固件目录...")
        
        self.esptool_manager.firmware_files = []
        self.esptool_manager.firmware_category = {}
        
        firmware_dir = "firmware"
        if not os.path.exists(firmware_dir):
            os.makedirs(firmware_dir)
            return
        
        for chip_dir in os.listdir(firmware_dir):
            chip_path = os.path.join(firmware_dir, chip_dir)
            if os.path.isdir(chip_path):
                for file in os.listdir(chip_path):
                    if file.endswith('.bin'):
                        full_path = os.path.join(chip_path, file)
                        display_name = f"[{chip_dir.upper()}] {file}"
                        self.esptool_manager.firmware_files.append((display_name, full_path))
                        if chip_dir not in self.esptool_manager.firmware_category:
                            self.esptool_manager.firmware_category[chip_dir] = []
                        self.esptool_manager.firmware_category[chip_dir].append((display_name, full_path))
        
        display_values = [item[0] for item in self.esptool_manager.firmware_files]
        self.esptool_manager.firmware_combo['values'] = display_values
        
        if self.esptool_manager.firmware_files:
            self.esptool_manager.firmware_combo.current(0)
            self.esptool_manager.firmware_path.set(self.esptool_manager.firmware_files[0][1])
        
        self.app.log_message("system", f"找到 {len(self.esptool_manager.firmware_files)} 个固件文件，共 {len(self.esptool_manager.firmware_category)} 个型号")
    
    def download_micropython(self):
        """下载MicroPython固件"""
        chip = self.esptool_manager.micropython_chip_var.get()
        version = self.esptool_manager.micropython_version_var.get()
        
        self.app.log_message("system", f"正在获取固件链接: {chip} {version}")
        
        # 获取固件URL
        url = self.get_firmware_url(chip, version)
        if not url:
            self.app.log_message("error", "无法获取固件链接")
            self.esptool_manager.micropython_status_var.set("下载失败")
            return
        
        # 下载固件
        chip_dir = os.path.join("firmware", chip)
        if not os.path.exists(chip_dir):
            os.makedirs(chip_dir)
        
        filename = url.split('/')[-1]
        save_path = os.path.join(chip_dir, filename)
        
        self.esptool_manager.micropython_file_var.set(save_path)
        self.esptool_manager.micropython_status_var.set("正在下载...")
        
        threading.Thread(target=self.download_thread, args=(url, save_path), daemon=True).start()
    
    def get_firmware_url(self, chip, version):
        """获取固件下载URL"""
        # 芯片名称映射
        chip_map = {
            "esp32": "ESP32_GENERIC",
            "esp32s2": "ESP32S2_GENERIC",
            "esp32s3": "ESP32_GENERIC_S3",
            "esp32c2": "ESP32_GENERIC_C2",
            "esp32c3": "ESP32_GENERIC_C3",
            "esp32c5": "ESP32_GENERIC_C5",
            "esp32c6": "ESP32_GENERIC_C6",
            "esp32p4": "ESP32_GENERIC_P4",
            "esp8266": "ESP8266_GENERIC"
        }
        
        chip_name = chip_map.get(chip, f"ESP{chip.upper()}")
        
        if version == "latest":
            # 尝试从micropython.org下载页面获取最新版本URL
            urls_to_try = [
                f"https://micropython.org/resources/firmware/{chip_name}-{version}.bin",
                f"https://micropython.org/resources/firmware/{chip}-{version}.bin"
            ]
            
            for url in urls_to_try:
                try:
                    self.app.log_message("system", f"尝试主链接: {url}")
                    ssl_context = ssl._create_unverified_context()
                    opener = urllib.request.build_opener(urllib.request.HTTPSHandler(context=ssl_context))
                    urllib.request.install_opener(opener)
                    request = urllib.request.Request(url, method='HEAD')
                    response = opener.open(request, timeout=5)
                    if response.status == 200:
                        self.app.log_message("system", f"找到固件链接: {url}")
                        return url
                except Exception as e:
                    self.app.log_message("system", f"主链接失败: {e}")
            
            # 尝试从下载页面提取
            self.app.log_message("system", "尝试从下载页面提取...")
            page_urls = [
                f"https://micropython.org/download/{chip_name}",
                f"https://micropython.org/download/{chip.upper()}_GENERIC",
                f"https://micropython.org/download/{chip}"
            ]
            
            for page_url in page_urls:
                try:
                    self.app.log_message("system", f"尝试页面: {page_url}")
                    ssl_context = ssl._create_unverified_context()
                    request = urllib.request.Request(page_url, headers={'User-Agent': 'Mozilla/5.0'})
                    response = urllib.request.urlopen(request, timeout=10, context=ssl_context)
                    html = response.read().decode('utf-8')
                    
                    soup = BeautifulSoup(html, 'html.parser')
                    for link in soup.find_all('a', href=True):
                        href = link['href']
                        if href.endswith('.bin') and chip.lower() in href.lower():
                            if not href.startswith('http'):
                                href = 'https://micropython.org' + href
                            self.app.log_message("system", f"找到固件链接: {href}")
                            return href
                except Exception as e:
                    self.app.log_message("system", f"提取失败: {e}")
            
            return None
        else:
            # 指定版本
            version_num = version.lstrip('v')
            # 构建GitHub发布页面的URL
            url = f"https://github.com/micropython/micropython/releases/download/{version}/{chip_name}-{version_num}.bin"
            self.app.log_message("system", f"构建固件链接: {url}")
            return url
    
    def download_thread(self, url, save_path):
        """下载线程"""
        try:
            ssl_context = ssl._create_unverified_context()
            opener = urllib.request.build_opener(urllib.request.HTTPSHandler(context=ssl_context))
            urllib.request.install_opener(opener)
            
            def progress_callback(block_num, block_size, total_size):
                if total_size > 0:
                    percent = min(100, int(block_num * block_size * 100 / total_size))
                    self.esptool_manager.mp_progress['value'] = percent
                    self.esptool_manager.micropython_status_var.set(f"下载中... {percent}%")
            
            urllib.request.urlretrieve(url, save_path, reporthook=progress_callback)
            
            self.esptool_manager.mp_progress['value'] = 100
            self.esptool_manager.micropython_status_var.set("下载完成")
            self.app.log_message("success", f"固件下载完成: {save_path}")
            
            # 刷新固件列表
            self.scan_firmware_dir()
            
        except Exception as e:
            self.esptool_manager.micropython_status_var.set("下载失败")
            self.app.log_message("error", f"下载失败: {str(e)}")
