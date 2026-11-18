"""
固件管理器 - 处理MicroPython固件下载和管理
"""
import os
import threading
import urllib.parse
import urllib.request

from bs4 import BeautifulSoup

# 芯片名称映射（与 MicroPython 官方固件命名一致）
CHIP_NAME_MAP = {
    "esp32": "ESP32_GENERIC",
    "esp32s2": "ESP32S2_GENERIC",
    "esp32s3": "ESP32_GENERIC_S3",
    "esp32c2": "ESP32_GENERIC_C2",
    "esp32c3": "ESP32_GENERIC_C3",
    "esp32c5": "ESP32_GENERIC_C5",
    "esp32c6": "ESP32_GENERIC_C6",
    "esp32p4": "ESP32_GENERIC_P4",
    "esp8266": "ESP8266_GENERIC",
}

USER_AGENT = "ESP32-Tool/1.0 (+https://micropython.org)"
DOWNLOAD_TIMEOUT = 30


class FirmwareManager:
    def __init__(self, app):
        self.app = app
        self.root = app.root
        self.esptool_manager = app.esptool_manager
        self._downloading = False

    def ui(self, func, *args):
        """把 Tk 控件更新切回主线程执行，避免后台线程直接操作控件"""
        self.root.after(0, lambda: func(*args))

    def _set_status(self, text):
        self.esptool_manager.status_var.set(text)

    def _set_progress(self, percent, text=None):
        self.esptool_manager.progress_bar['value'] = percent
        if text:
            self.esptool_manager.status_var.set(text)

    def scan_firmware_dir(self):
        """扫描固件目录"""
        self.app.log_message("system", "正在扫描固件目录...")

        esptool_manager = self.esptool_manager
        esptool_manager.firmware_files = []

        firmware_dir = "firmware"
        if not os.path.exists(firmware_dir):
            os.makedirs(firmware_dir)
            esptool_manager.refresh_firmware_list()
            return

        for chip_dir in sorted(os.listdir(firmware_dir)):
            chip_path = os.path.join(firmware_dir, chip_dir)
            if not os.path.isdir(chip_path):
                continue
            for file in os.listdir(chip_path):
                # 跳过下载中的临时文件
                if file.endswith('.bin'):
                    full_path = os.path.join(chip_path, file)
                    esptool_manager.firmware_files.append((f"[{chip_dir.upper()}] {file}", full_path))

        esptool_manager.refresh_firmware_list()
        self.app.log_message("system", f"找到 {len(esptool_manager.firmware_files)} 个固件文件")

    def download_micropython(self):
        """下载MicroPython固件（链接解析与下载都在后台线程，避免卡住界面）"""
        if self._downloading:
            self.app.log_message("system", "已有固件正在下载，请等待完成")
            return

        chip = self.esptool_manager.chip_var.get()
        version = self.esptool_manager.firmware_version_var.get()

        self._downloading = True
        self.esptool_manager.status_var.set("正在获取固件链接...")
        self.app.log_message("system", f"正在获取固件链接: {chip} {version}")
        threading.Thread(target=self._prepare_and_download, args=(chip, version), daemon=True).start()

    def _prepare_and_download(self, chip, version):
        """后台线程：解析固件URL并下载"""
        try:
            url = self.get_firmware_url(chip, version)
            if not url:
                self.ui(self._set_status, "下载失败")
                self.app.log_message("error", "无法获取固件链接")
                return

            chip_dir = os.path.join("firmware", chip)
            os.makedirs(chip_dir, exist_ok=True)
            save_path = os.path.join(chip_dir, os.path.basename(urllib.parse.urlparse(url).path))

            self.app.log_message("system", f"开始下载: {url}")
            self._download_file(url, save_path)

            self.ui(self._set_progress, 100, "下载完成")
            self.app.log_message("success", f"固件下载完成: {save_path}")
            # 扫描目录与更新固件路径都切回界面线程执行
            self.ui(self.scan_firmware_dir)
            self.ui(self.esptool_manager.firmware_path.set, save_path)
        except Exception as e:
            self.ui(self._set_status, "下载失败")
            self.app.log_message("error", f"下载失败: {str(e)}")
        finally:
            self._downloading = False

    def _download_file(self, url, save_path):
        """流式下载到 .part 临时文件，成功后再改名，避免留下损坏的固件"""
        tmp_path = save_path + ".part"
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        last_percent = -1
        try:
            with urllib.request.urlopen(request, timeout=DOWNLOAD_TIMEOUT) as resp, \
                    open(tmp_path, "wb") as f:
                total = int(resp.headers.get("Content-Length") or 0)
                downloaded = 0
                while True:
                    chunk = resp.read(64 * 1024)
                    if not chunk:
                        break
                    f.write(chunk)
                    downloaded += len(chunk)
                    if total > 0:
                        percent = min(100, downloaded * 100 // total)
                        if percent != last_percent:
                            last_percent = percent
                            self.ui(self._set_progress, percent, f"下载中... {percent}%")
            os.replace(tmp_path, save_path)
        except Exception:
            if os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass
            raise

    def get_firmware_url(self, chip, version):
        """获取固件下载URL"""
        chip_name = CHIP_NAME_MAP.get(chip, f"ESP{chip.upper()}")

        if version != "latest":
            # 指定版本：直接拼接 GitHub Release 地址
            version_num = version.lstrip('v')
            url = (f"https://github.com/micropython/micropython/releases/download/"
                   f"{version}/{chip_name}-{version_num}.bin")
            self.app.log_message("system", f"构建固件链接: {url}")
            return url

        # 最新版本：先探测常见命名，再从下载页提取
        urls_to_try = [
            f"https://micropython.org/resources/firmware/{chip_name}-{version}.bin",
            f"https://micropython.org/resources/firmware/{chip}-{version}.bin",
        ]
        for url in urls_to_try:
            try:
                self.app.log_message("system", f"尝试主链接: {url}")
                if self._url_exists(url):
                    self.app.log_message("system", f"找到固件链接: {url}")
                    return url
            except Exception as e:
                self.app.log_message("system", f"主链接失败: {e}")

        self.app.log_message("system", "尝试从下载页面提取...")
        page_urls = [
            f"https://micropython.org/download/{chip_name}",
            f"https://micropython.org/download/{chip.upper()}_GENERIC",
            f"https://micropython.org/download/{chip}",
        ]
        for page_url in page_urls:
            try:
                self.app.log_message("system", f"尝试页面: {page_url}")
                request = urllib.request.Request(page_url, headers={"User-Agent": USER_AGENT})
                with urllib.request.urlopen(request, timeout=10) as response:
                    html = response.read().decode('utf-8', errors='ignore')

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

    @staticmethod
    def _url_exists(url):
        """用 HEAD 请求判断远端文件是否存在"""
        request = urllib.request.Request(
            url, method='HEAD', headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(request, timeout=8) as response:
            return 200 <= response.status < 400
