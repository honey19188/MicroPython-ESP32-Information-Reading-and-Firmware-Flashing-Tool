"""
esptool管理器 - 处理固件刷写和esptool命令
"""
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, simpledialog
import subprocess
import sys
import threading
import hashlib
import os
import re
import tempfile
import time

# 波特率下拉框中的“自定义”选项
CUSTOM_BAUD_OPTION = "自定义..."

# esptool复位方式（--before参数）：无自动复位电路的板子选“不复位”
RESET_MODE_OPTIONS = {
    "默认自动复位": "default-reset",
    "USB复位": "usb-reset",
    "不复位(手动下载模式)": "no-reset",
}

# 支持的芯片型号（与固件库目录名、MicroPython下载标识一致）
CHIP_OPTIONS = [
    "esp32", "esp32s2", "esp32s3", "esp32c2", "esp32c3", "esp32c5", "esp32c6",
    "esp32p4", "esp8266",
]

# MicroPython固件版本列表
MICROPYTHON_VERSIONS = [
    "latest", "v1.24.0", "v1.23.0", "v1.22.0", "v1.21.0", "v1.20.0",
    "v1.19.1", "v1.19.0", "v1.18",
]

# ESP镜像头（0xE9开头）中记录的芯片ID
CHIP_ID_NAMES = {
    0: "ESP32", 2: "ESP32-S2", 5: "ESP32-C3", 9: "ESP32-S3",
    12: "ESP32-C2", 13: "ESP32-C6", 16: "ESP32-H2", 18: "ESP32-P4",
}
CHIP_IDS = {
    "esp32": 0, "esp32s2": 2, "esp32c3": 5, "esp32s3": 9,
    "esp32c2": 12, "esp32c6": 13, "esp32p4": 18,
}

class ESPToolManager:
    def __init__(self, app):
        self.app = app
        self.root = app.root
        
        # 固件操作变量：芯片型号、固件文件、状态全页共用，避免重复
        self.chip_var = tk.StringVar(value="esp32")
        self.firmware_version_var = tk.StringVar(value="latest")
        self.firmware_path = tk.StringVar()
        self.firmware_info_var = tk.StringVar(value="--")
        self.status_var = tk.StringVar(value="准备就绪")
        self.show_all_firmware_var = tk.BooleanVar(value=False)
        
        self.flash_addr_var = tk.StringVar(value="0x10000")
        self.flash_baud_var = tk.StringVar(value="921600")
        self.reset_mode_var = tk.StringVar(value="默认自动复位")
        self.flash_bauds = ["115200", "230400", "460800", "921600", "1500000", "2000000"]
        # 最近一次有效的刷写波特率，选择“自定义...”时作为默认值并在取消时恢复
        self.last_valid_flash_baud = self.flash_baud_var.get()
        
        # Flash读取/备份参数
        self.read_addr_var = tk.StringVar(value="0x0")
        self.read_size_var = tk.StringVar(value="0x100000")
        self.read_file_var = tk.StringVar()
        
        # esptool命令互斥锁：同一时刻只允许一条命令占用串口
        self.command_lock = threading.Lock()
        # 单条 esptool 命令的最长执行时间（秒），超时后强制结束，避免界面永久处于“忙”状态
        self.command_timeout = 600
        # 固件信息解析的防抖任务句柄
        self._info_job = None
        
        # 固件列表
        self.firmware_files = []
    
    def create_flash_tab(self, notebook):
        """创建固件操作标签页"""
        frame = ttk.Frame(notebook)
        notebook.add(frame, text="固件操作")
        
        # ===== 固件选择 =====
        select_frame = ttk.LabelFrame(frame, text="固件选择")
        select_frame.pack(fill=tk.X, padx=5, pady=5)
        select_frame.columnconfigure(1, weight=1)
        
        ttk.Label(select_frame, text="芯片型号:").grid(row=0, column=0, padx=5, pady=5, sticky='e')
        ttk.Combobox(select_frame, textvariable=self.chip_var, values=CHIP_OPTIONS, width=15).grid(row=0, column=1, padx=5, pady=5, sticky='w')
        
        ttk.Label(select_frame, text="MicroPython版本:").grid(row=0, column=2, padx=5, pady=5, sticky='e')
        ttk.Combobox(select_frame, textvariable=self.firmware_version_var, values=MICROPYTHON_VERSIONS, width=10).grid(row=0, column=3, padx=5, pady=5, sticky='w')
        ttk.Button(select_frame, text="下载MicroPython", command=self.download_micropython).grid(row=0, column=4, padx=5, pady=5)
        
        ttk.Label(select_frame, text="固件文件:").grid(row=1, column=0, padx=5, pady=5, sticky='e')
        ttk.Entry(select_frame, textvariable=self.firmware_path).grid(row=1, column=1, columnspan=3, padx=5, pady=5, sticky='ew')
        ttk.Button(select_frame, text="浏览...", command=self.browse_firmware).grid(row=1, column=4, padx=5, pady=5)
        
        ttk.Label(select_frame, text="固件库:").grid(row=2, column=0, padx=5, pady=5, sticky='e')
        self.firmware_combo = ttk.Combobox(select_frame, width=38)
        self.firmware_combo.grid(row=2, column=1, columnspan=2, padx=5, pady=5, sticky='ew')
        self.firmware_combo.bind('<<ComboboxSelected>>', self.on_firmware_selected)
        
        lib_btn = ttk.Frame(select_frame)
        lib_btn.grid(row=2, column=3, columnspan=2, padx=5, pady=5, sticky='w')
        ttk.Button(lib_btn, text="刷新", width=6, command=self.app.firmware_manager.scan_firmware_dir).pack(side=tk.LEFT, padx=2)
        ttk.Button(lib_btn, text="打开目录", width=8, command=self.open_firmware_dir).pack(side=tk.LEFT, padx=2)
        ttk.Button(lib_btn, text="重命名", width=7, command=self.rename_firmware).pack(side=tk.LEFT, padx=2)
        ttk.Button(lib_btn, text="删除", width=6, command=self.delete_firmware).pack(side=tk.LEFT, padx=2)
        
        ttk.Checkbutton(select_frame, text="显示全部固件（不按芯片过滤）", variable=self.show_all_firmware_var,
                        command=self.refresh_firmware_list).grid(row=3, column=1, padx=5, pady=2, sticky='w')
        
        ttk.Label(select_frame, text="固件信息:").grid(row=4, column=0, padx=5, pady=5, sticky='ne')
        ttk.Label(select_frame, textvariable=self.firmware_info_var, wraplength=600,
                  justify=tk.LEFT).grid(row=4, column=1, columnspan=4, padx=5, pady=5, sticky='w')
        
        # ===== 配置 =====
        config_frame = ttk.LabelFrame(frame, text="配置")
        config_frame.pack(fill=tk.X, padx=5, pady=5)
        
        ttk.Label(config_frame, text="Flash地址:").grid(row=0, column=0, padx=5, pady=5, sticky='e')
        ttk.Entry(config_frame, textvariable=self.flash_addr_var, width=12).grid(row=0, column=1, padx=5, pady=5)
        
        ttk.Label(config_frame, text="刷写波特率:").grid(row=0, column=2, padx=5, pady=5, sticky='e')
        self.flash_baud_combo = ttk.Combobox(config_frame, textvariable=self.flash_baud_var, width=10)
        self.flash_baud_combo.grid(row=0, column=3, padx=5, pady=5)
        self.flash_baud_combo.bind('<<ComboboxSelected>>', self.on_flash_baud_selected)
        self.refresh_flash_bauds()
        
        ttk.Label(config_frame, text="复位方式:").grid(row=1, column=0, padx=5, pady=5, sticky='e')
        ttk.Combobox(config_frame, textvariable=self.reset_mode_var,
                     values=list(RESET_MODE_OPTIONS.keys()), state='readonly',
                     width=18).grid(row=1, column=1, columnspan=2, padx=5, pady=5, sticky='w')
        ttk.Label(config_frame, text="无RST键/自动复位无效时选“不复位”").grid(
            row=1, column=3, padx=5, pady=5, sticky='w')
        
        # ===== 操作 =====
        op_frame = ttk.LabelFrame(frame, text="操作")
        op_frame.pack(fill=tk.X, padx=5, pady=5)
        
        ttk.Button(op_frame, text="一键烧录（擦除→刷写→校验）", command=self.one_click_flash).pack(side=tk.LEFT, padx=5, pady=5)
        ttk.Button(op_frame, text="刷写固件", command=self.flash_firmware).pack(side=tk.LEFT, padx=5, pady=5)
        ttk.Button(op_frame, text="校验固件", command=self.verify_firmware).pack(side=tk.LEFT, padx=5, pady=5)
        ttk.Button(op_frame, text="擦除Flash", command=self.erase_flash).pack(side=tk.LEFT, padx=5, pady=5)
        ttk.Button(op_frame, text="多文件烧录...", command=self.open_multi_flash_dialog).pack(side=tk.LEFT, padx=5, pady=5)
        
        self.progress_bar = ttk.Progressbar(frame, orient=tk.HORIZONTAL, mode='determinate')
        self.progress_bar.pack(fill=tk.X, padx=5, pady=5)
        ttk.Label(frame, textvariable=self.status_var).pack(anchor='w', padx=5)
        
        # ===== Flash读取/备份 =====
        read_frame = ttk.LabelFrame(frame, text="Flash 读取/备份")
        read_frame.pack(fill=tk.X, padx=5, pady=5)
        
        ttk.Label(read_frame, text="起始地址:").grid(row=0, column=0, padx=5, pady=5, sticky='e')
        ttk.Entry(read_frame, textvariable=self.read_addr_var, width=12).grid(row=0, column=1, padx=5, pady=5)
        
        ttk.Label(read_frame, text="读取长度:").grid(row=0, column=2, padx=5, pady=5, sticky='e')
        ttk.Entry(read_frame, textvariable=self.read_size_var, width=12).grid(row=0, column=3, padx=5, pady=5)
        
        ttk.Label(read_frame, text="保存文件:").grid(row=1, column=0, padx=5, pady=5, sticky='e')
        ttk.Entry(read_frame, textvariable=self.read_file_var, width=40).grid(row=1, column=1, columnspan=2, padx=5, pady=5, sticky='ew')
        ttk.Button(read_frame, text="浏览...", command=self.browse_read_file).grid(row=1, column=3, padx=5, pady=5, sticky='w')
        
        ttk.Button(read_frame, text="读取Flash", command=self.read_flash).grid(row=2, column=0, columnspan=4, padx=5, pady=5)
        
        # 芯片型号 / 固件文件变化时联动
        self.chip_var.trace_add('write', self.on_chip_changed)
        self.firmware_path.trace_add('write', self.on_firmware_path_changed)
    
    def on_chip_changed(self, *args):
        """芯片型号变化时刷新固件库列表与固件信息（芯片匹配提示）"""
        self.refresh_firmware_list()
        self.update_firmware_info(self.firmware_path.get().strip())
    
    def refresh_firmware_list(self):
        """刷新固件库下拉列表（默认只显示与当前芯片匹配的固件，版本新的在前）"""
        chip = self.chip_var.get()
        items = self.firmware_files
        if not self.show_all_firmware_var.get() and chip:
            prefix = f"[{chip.upper()}]"
            items = [item for item in items if item[0].startswith(prefix)]
        
        items = sorted(items, key=lambda item: item[0], reverse=True)
        values = [item[0] for item in items]
        self.firmware_combo['values'] = values
        
        # 下拉框与当前固件文件保持同步：能匹配上就选中，否则清空（不覆盖用户已选文件）
        current_path = self.firmware_path.get()
        matched = next((name for name, path in items if path == current_path), "")
        if matched:
            self.firmware_combo.set(matched)
        elif self.firmware_combo.get() not in values:
            self.firmware_combo.set("")
        
        # 仅在固件文件为空时自动选用第一个匹配固件
        if not current_path and values:
            self.firmware_combo.current(0)
            self.on_firmware_selected(None)
    
    def on_firmware_selected(self, event):
        """固件库选择事件：把选中的固件填入固件文件框"""
        selected = self.firmware_combo.get()
        for display_name, full_path in self.firmware_files:
            if display_name == selected:
                self.firmware_path.set(full_path)
                break
    
    def get_selected_firmware_file(self):
        """获取固件库中当前选中固件的完整路径"""
        selected = self.firmware_combo.get()
        for display_name, full_path in self.firmware_files:
            if display_name == selected:
                return full_path
        return None
    
    def on_firmware_path_changed(self, *args):
        """固件文件变化时刷新固件信息（防抖，避免输入路径时反复整文件算哈希）"""
        if self._info_job:
            self.root.after_cancel(self._info_job)
        self._info_job = self.root.after(300, self._update_firmware_info_now)
    
    def _update_firmware_info_now(self):
        self._info_job = None
        self.update_firmware_info(self.firmware_path.get().strip())
    
    def update_firmware_info(self, path):
        """解析并显示固件信息：大小、SHA256、ESP镜像头（芯片ID/入口地址）"""
        if not path or not os.path.isfile(path):
            self.firmware_info_var.set("--")
            return
        
        try:
            size = os.path.getsize(path)
            digest = hashlib.sha256()
            with open(path, "rb") as f:
                head = f.read(32)
                f.seek(0)
                for chunk in iter(lambda: f.read(65536), b""):
                    digest.update(chunk)
        except OSError as e:
            self.firmware_info_var.set(f"读取失败: {e}")
            return
        
        parts = [f"大小 {self.format_size(size)}", f"SHA256 {digest.hexdigest()[:16]}"]
        
        chip_id = None
        if len(head) >= 14 and head[0] == 0xE9:
            entry = int.from_bytes(head[4:8], "little")
            chip_id = int.from_bytes(head[12:14], "little")
            chip_name = CHIP_ID_NAMES.get(chip_id, f"未知(0x{chip_id:04X})")
            parts.append(f"ESP镜像: 芯片ID={chip_id}({chip_name}) 入口=0x{entry:08X}")
        else:
            parts.append("非ESP镜像（无0xE9镜像头，可能是分区/资源文件）")
        
        expect_id = CHIP_IDS.get(self.chip_var.get())
        if chip_id is not None and expect_id is not None and chip_id != expect_id:
            parts.append(f"⚠与所选芯片 {self.chip_var.get()} 不匹配")
        
        info = " | ".join(parts)
        self.firmware_info_var.set(info)
        self.app.log_message("system", f"固件信息: {os.path.basename(path)} | {info}")
    
    def browse_firmware(self):
        """浏览选择固件文件"""
        path = filedialog.askopenfilename(
            title="选择固件文件",
            filetypes=[("BIN文件", "*.bin"), ("所有文件", "*.*")]
        )
        
        if path:
            self.firmware_path.set(path)
            self.app.log_message("success", f"已选择固件: {os.path.basename(path)}")
    
    def open_firmware_dir(self):
        """打开固件库所在目录"""
        path = os.path.abspath("firmware")
        if not os.path.isdir(path):
            messagebox.showwarning("提示", f"固件目录不存在:\n{path}")
            return
        
        try:
            os.startfile(path)
        except OSError as e:
            messagebox.showerror("错误", f"无法打开目录: {str(e)}")
    
    def rename_firmware(self):
        """重命名固件库中选中的固件"""
        path = self.get_selected_firmware_file()
        if not path:
            messagebox.showwarning("警告", "请先在固件库中选择一个固件")
            return
        
        new_name = simpledialog.askstring(
            "重命名固件", "请输入新的文件名:",
            initialvalue=os.path.basename(path), parent=self.root
        )
        if not new_name or new_name == os.path.basename(path):
            return
        
        new_path = os.path.join(os.path.dirname(path), new_name)
        try:
            os.rename(path, new_path)
        except OSError as e:
            messagebox.showerror("错误", f"重命名失败: {str(e)}")
            return
        
        self.app.log_message("success", f"固件已重命名: {os.path.basename(path)} -> {new_name}")
        if self.firmware_path.get() == path:
            self.firmware_path.set(new_path)
        self.app.firmware_manager.scan_firmware_dir()
    
    def delete_firmware(self):
        """删除固件库中选中的固件"""
        path = self.get_selected_firmware_file()
        if not path:
            messagebox.showwarning("警告", "请先在固件库中选择一个固件")
            return
        
        if not messagebox.askyesno("确认", f"确定要删除该固件吗？\n{os.path.basename(path)}"):
            return
        
        try:
            os.remove(path)
        except OSError as e:
            messagebox.showerror("错误", f"删除失败: {str(e)}")
            return
        
        self.app.log_message("system", f"已删除固件: {os.path.basename(path)}")
        if self.firmware_path.get() == path:
            self.firmware_path.set("")
        self.app.firmware_manager.scan_firmware_dir()
    
    def refresh_flash_bauds(self):
        """刷新刷写波特率下拉列表（末尾附带“自定义...”选项）"""
        self.flash_baud_combo['values'] = self.flash_bauds + [CUSTOM_BAUD_OPTION]
    
    def on_flash_baud_selected(self, event=None):
        """刷写波特率选择事件：选择“自定义...”时弹出输入框添加自定义波特率"""
        if self.flash_baud_var.get() != CUSTOM_BAUD_OPTION:
            self.last_valid_flash_baud = self.flash_baud_var.get()
            return
        
        try:
            initial = int(self.last_valid_flash_baud)
        except (TypeError, ValueError):
            initial = 921600
        
        value = simpledialog.askinteger(
            "自定义波特率", "请输入刷写波特率:", parent=self.root,
            initialvalue=initial, minvalue=1, maxvalue=10000000
        )
        
        if not value:
            # 取消输入则恢复原波特率
            self.flash_baud_var.set(self.last_valid_flash_baud)
            return
        
        baud = str(value)
        if baud not in self.flash_bauds:
            self.flash_bauds.append(baud)
        self.refresh_flash_bauds()
        self.flash_baud_var.set(baud)
        self.last_valid_flash_baud = baud
    
    def run_esptool_command(self, args, description="执行"):
        """执行esptool命令（同一时刻只允许一条命令，避免多条命令抢占同一个串口）"""
        if not self.command_lock.acquire(blocking=False):
            self.warn_command_busy(description)
            return False
        
        try:
            self.app.log_message("system", f"正在{description}...")
            self.set_progress(0)
            
            # 源码运行时使用当前解释器，保证虚拟环境里安装的 esptool 能被调用到；
            # 打包成 EXE 后 sys.executable 指向程序自身，需改用系统 Python 运行 esptool
            python_exe = "python" if getattr(sys, "frozen", False) else sys.executable
            cmd = [python_exe, "-m", "esptool"]
            # 涉及设备的命令统一带上复位方式（--before）
            if "--port" in args:
                cmd += ["--before", RESET_MODE_OPTIONS.get(self.reset_mode_var.get(), "default-reset")]
            cmd += args
            # 回显实际执行的命令，便于排查连接问题
            self.app.log_message("system", "执行: esptool " + " ".join(cmd[3:]))
            
            process = None
            try:
                # 刚被本程序释放的串口需要一点时间才能真正重新打开，
                # 否则esptool可能报 "Cannot configure port"
                if "--port" in args:
                    time.sleep(0.5)
                
                process = subprocess.Popen(
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    cwd=os.path.dirname(os.path.abspath(__file__))
                )
                
                # 超时兜底：esptool 卡死时强制结束，避免命令锁一直被占用
                timed_out = False
                
                def on_timeout():
                    nonlocal timed_out
                    timed_out = True
                    try:
                        process.kill()
                    except OSError:
                        pass
                
                timer = threading.Timer(self.command_timeout, on_timeout)
                timer.daemon = True
                timer.start()
                
                connect_failed = False
                try:
                    for line in process.stdout:
                        line = line.strip()
                        if line:
                            self.app.log_message("receive", line)
                            self.parse_chip_info(line)
                            self.update_progress(line)
                            lower = line.lower()
                            if "no serial data received" in lower or "failed to connect" in lower:
                                connect_failed = True
                    process.wait()
                finally:
                    timer.cancel()
                
                success = process.returncode == 0
                
                if timed_out:
                    self.app.log_message(
                        "error",
                        f"{description}超时（超过 {self.command_timeout} 秒），已强制结束。"
                        "请检查串口是否被其他程序占用或设备是否处于下载模式。"
                    )
                elif success:
                    self.app.log_message("success", f"{description}成功")
                else:
                    self.app.log_message("error", f"{description}失败")
                    if connect_failed:
                        self.app.log_message(
                            "system",
                            "提示：芯片未响应复位。请手动进入下载模式后重试——按住BOOT键，"
                            "重新上电（拔插USB）或点一下RST/EN键，然后松开BOOT。"
                            "若板上没有RST键，可把“复位方式”改为“不复位(手动下载模式)”再试。"
                        )
                
                return success and not timed_out
                
            except Exception as e:
                self.app.log_message("error", f"{description}错误: {str(e)}")
                if process and process.poll() is None:
                    process.kill()
                return False
        finally:
            self.command_lock.release()
    
    def warn_command_busy(self, description):
        """提示已有esptool命令正在运行"""
        self.app.log_message("error", f"{description}未执行：已有其他esptool命令正在运行，请等待其完成")
    
    def is_busy(self):
        """是否有esptool命令正在运行"""
        return self.command_lock.locked()
    
    def set_progress(self, value):
        """线程安全地更新进度条（切回界面线程执行）"""
        self.root.after(0, self._apply_progress, value)
    
    def _apply_progress(self, value):
        self.progress_bar['value'] = value
    
    def set_status(self, text):
        """线程安全地更新状态文字"""
        self.root.after(0, self.status_var.set, text)
    
    def update_progress(self, line):
        """解析esptool输出中的进度百分比并更新进度条"""
        match = re.search(r"\((\d+)\s*%\)", line)
        if match:
            percent = int(match.group(1))
            self.set_progress(percent)
            self.set_status(f"进行中... {percent}%")
    
    def target_port(self):
        """要操作的串口：优先已连接的端口，否则用端口下拉框中选中的设备"""
        return self.app.serial_manager.get_target_port()
    
    def require_port(self):
        """检查是否已选择串口"""
        if not self.target_port():
            messagebox.showwarning("警告", "请先选择串口端口")
            return False
        return True
    
    def disconnect_for_flash(self):
        """刷写前断开串口，返回之前是否处于连接状态"""
        if self.app.serial_manager.serial_conn and self.app.serial_manager.serial_conn.is_open:
            self.app.serial_manager.disconnect()
            return True
        return False
    
    def restore_connection(self, was_connected):
        """命令结束后恢复串口连接（延迟一点，等esptool彻底释放串口）"""
        if was_connected:
            self.root.after(500, self.app.serial_manager.connect)
    
    def run_command_with_reconnect(self, args, description="执行"):
        """断开串口执行esptool命令，完成后自动复位并重新连接"""
        # 已有命令在跑时不要断开串口，直接提示
        if self.is_busy():
            self.warn_command_busy(description)
            return False
        
        was_connected = self.disconnect_for_flash()
        success = self.run_esptool_command(args, description)
        self.restore_connection(was_connected)
        return success
    
    def write_firmware(self, addr, firmware, description, erase_first=False, verify=False):
        """统一的刷写流程：断开串口 →(可选)擦除 → 写入 →(可选)校验 → 复位 → 重连"""
        if self.is_busy():
            self.warn_command_busy(description)
            return False
        
        port = self.target_port()
        baud = self.flash_baud_var.get()
        was_connected = self.disconnect_for_flash()
        
        success = True
        if erase_first:
            success = self.run_esptool_command(
                ["--port", port, "--baud", baud, "erase-flash"], "擦除Flash")
        
        if success:
            success = self.run_esptool_command([
                "--port", port, "--baud", baud, "--after", "hard-reset",
                "write-flash", addr, firmware
            ], description)
        
        if success and verify:
            success = self.run_esptool_command([
                "--port", port, "--baud", baud, "verify-flash", addr, firmware
            ], "校验固件")
        
        self.restore_connection(was_connected)
        return success
    
    def parse_chip_info(self, line):
        """解析芯片信息（兼容 esptool v3/v4/v5 的输出格式）"""
        stripped = line.strip()
        lower = stripped.lower()
        sm = self.app.serial_manager
        
        # 芯片型号与版本：兼容 "Chip is ESP32-S3 (QFN56) (revision v0.2)" 和 "Chip type: ESP32-S3"
        chip_full = None
        if "chip is " in lower:
            chip_full = stripped[lower.index("chip is ") + len("chip is "):].strip()
        elif "chip type:" in lower:
            chip_full = stripped.split(":", 1)[1].strip()
        
        if chip_full:
            sm.device_model.set(chip_full)
            sm.cpu_info.set(self.describe_cpu(chip_full))
            self.chip_var.set(self.detect_chip_key(chip_full))
            
            revision_match = re.search(r"revision\s+(v?[\w.]+)", chip_full, re.IGNORECASE)
            if revision_match:
                sm.chip_revision.set(revision_match.group(1))
            return
        
        if "mac:" in lower:
            mac_addr = stripped[lower.find("mac:") + 4:].strip()
            if mac_addr:
                sm.mac_address.set(mac_addr)
                bt_addr = sm.calculate_bt_address(mac_addr)
                if bt_addr:
                    sm.bt_address.set(bt_addr)
        
        elif "flash size" in lower:
            size = stripped.split(":", 1)[1].strip() if ":" in stripped else stripped
            sm.flash_size.set(size)
        
        elif "crystal" in lower:
            sm.crystal_info.set(stripped.split(":", 1)[1].strip() if ":" in stripped else stripped)
        
        elif "esptool" in lower and " v" in lower:
            sm.esptool_version.set(stripped)
        
        elif "features:" in lower:
            features = stripped.split(":", 1)[1].strip()
            sm.features_info.set(features)
            sm.wifi_info.set("Wi-Fi" if "wi-fi" in features.lower() or "wifi" in features.lower() else "不支持")
            sm.bt_info.set("蓝牙" if "bt" in features.lower() or "ble" in features.lower() else "不支持")
        
        elif "device:" in lower and "0x" in stripped:
            self.parse_flash_size(stripped)
    
    @staticmethod
    def describe_cpu(chip_full):
        """根据芯片型号描述处理器架构"""
        chip = chip_full.upper()
        for key, desc in (
            ("S3", "ESP32-S3 (Xtensa)"),
            ("C3", "ESP32-C3 (RISC-V)"),
            ("C6", "ESP32-C6 (RISC-V)"),
            ("C2", "ESP32-C2 (RISC-V)"),
            ("S2", "ESP32-S2 (Xtensa)"),
        ):
            if key in chip:
                return desc
        return "ESP32 (Xtensa Dual Core)"
    
    @staticmethod
    def detect_chip_key(chip_full):
        """根据芯片型号返回MicroPython芯片标识"""
        chip = chip_full.upper()
        for key in ("S3", "C3", "C6", "C2", "S2", "P4"):
            if key in chip:
                return f"esp32{key.lower()}"
        if "ESP8266" in chip:
            return "esp8266"
        return "esp32"
    
    def parse_flash_size(self, line):
        """解析Flash大小"""
        flash_size_map = {
            "0x14": "4MB (32Mb)",
            "0x15": "8MB (64Mb)",
            "0x16": "16MB (128Mb)",
            "0x17": "32MB (256Mb)",
            "0x00": "1MB (8Mb)",
            "0x01": "2MB (16Mb)",
            "0x02": "4MB (32Mb)",
            "0x03": "8MB (64Mb)",
            "0x04": "16MB (128Mb)",
            "0x05": "32MB (256Mb)",
            "0x4014": "4MB (32Mb)",
            "0x4015": "8MB (64Mb)",
            "0x4016": "16MB (128Mb)",
            "0x4017": "32MB (256Mb)",
            "0x2014": "4MB (32Mb)",
            "0x2015": "8MB (64Mb)",
            "0x2016": "16MB (128Mb)",
            "0x2017": "32MB (256Mb)",
            "0x204016": "16MB (128Mb)",
            "0x204017": "32MB (256Mb)",
        }
        
        parts = line.split()
        for part in parts:
            if part.startswith("0x") and len(part) >= 4:
                for key in flash_size_map:
                    if key in part:
                        self.app.serial_manager.flash_size.set(flash_size_map[key])
                        return
        
        self.app.serial_manager.flash_size.set("未知")
    
    def read_chip_info_thread(self):
        """读取芯片信息线程"""
        args = [
            "--port", self.target_port(),
            "--baud", "115200", "flash-id"
        ]
        self.run_command_with_reconnect(args, "读取芯片信息")
    
    def read_mac(self):
        """读取芯片MAC地址"""
        if not self.require_port():
            return
        
        args = ["--port", self.target_port(), "--baud", self.flash_baud_var.get(), "read-mac"]
        threading.Thread(
            target=self.run_command_with_reconnect,
            args=(args, "读取MAC"),
            daemon=True
        ).start()
    
    def read_partition_table(self):
        """读取并解析分区表"""
        if not self.require_port():
            return
        
        threading.Thread(target=self.read_partition_table_thread, daemon=True).start()
    
    def read_partition_table_thread(self):
        """读取分区表线程"""
        tmp_file = os.path.join(tempfile.gettempdir(), "esp_partition_dump.bin")
        args = [
            "--port", self.target_port(),
            "--baud", self.flash_baud_var.get(),
            "read-flash", "0x8000", "0xC00", tmp_file
        ]
        if not self.run_command_with_reconnect(args, "读取分区表"):
            return
        
        entries = self.parse_partition_table(tmp_file)
        if not entries:
            self.root.after(0, lambda: messagebox.showwarning(
                "提示", "未在 0x8000 找到有效分区表，设备可能使用了自定义分区表偏移"))
            return
        
        self.root.after(0, lambda: self.show_partition_table(entries))
    
    def parse_partition_table(self, path):
        """解析分区表文件（每项32字节）"""
        try:
            with open(path, "rb") as f:
                data = f.read()
        except OSError as e:
            self.app.log_message("error", f"分区表读取失败: {str(e)}")
            return []
        
        entries = []
        for i in range(0, len(data) - 31, 32):
            entry = data[i:i + 32]
            if entry[0] != 0xAA or entry[1] != 0x50:
                continue
            label = entry[12:28].split(b"\x00")[0].decode("utf-8", errors="ignore")
            entries.append({
                "label": label,
                "type": entry[2],
                "subtype": entry[3],
                "offset": int.from_bytes(entry[4:8], "little"),
                "size": int.from_bytes(entry[8:12], "little"),
            })
        return entries
    
    def show_partition_table(self, entries):
        """展示解析后的分区表"""
        type_names = {0: "app", 1: "data"}
        lines = [f"{'名称':<10}{'类型':<8}{'子类型':<8}{'偏移':<12}{'大小'}"]
        for e in entries:
            type_name = type_names.get(e["type"], f"0x{e['type']:02X}")
            lines.append(
                f"{e['label']:<10}{type_name:<8}0x{e['subtype']:02X}      0x{e['offset']:06X}    {self.format_size(e['size'])}"
            )
        
        text = "\n".join(lines)
        self.app.log_message("system", "分区表:\n" + text)
        messagebox.showinfo("分区表", text)
    
    @staticmethod
    def format_size(size):
        """格式化字节大小"""
        if size >= 1024 * 1024:
            return f"{size / (1024 * 1024):.2f} MB"
        if size >= 1024:
            return f"{size / 1024:.1f} KB"
        return f"{size} B"
    
    def browse_read_file(self):
        """选择Flash备份保存路径"""
        path = filedialog.asksaveasfilename(
            title="保存Flash备份",
            defaultextension=".bin",
            filetypes=[("BIN文件", "*.bin"), ("所有文件", "*.*")]
        )
        if path:
            self.read_file_var.set(path)
    
    def read_flash(self):
        """读取Flash并保存为bin文件"""
        if not self.require_port():
            return
        
        addr = self.read_addr_var.get().strip()
        size = self.read_size_var.get().strip()
        out_file = self.read_file_var.get().strip()
        
        if not addr or not size:
            messagebox.showwarning("警告", "请填写起始地址和读取长度")
            return
        
        if not out_file:
            messagebox.showwarning("警告", "请选择保存文件")
            return
        
        threading.Thread(target=self.read_flash_thread, args=(addr, size, out_file), daemon=True).start()
    
    def read_flash_thread(self, addr, size, out_file):
        """读取Flash线程"""
        args = [
            "--port", self.target_port(),
            "--baud", self.flash_baud_var.get(),
            "read-flash", addr, size, out_file
        ]
        success = self.run_command_with_reconnect(args, "读取Flash")
        
        if success:
            self.root.after(0, lambda: messagebox.showinfo("成功", f"Flash已保存到:\n{out_file}"))
    
    def download_micropython(self):
        """下载MicroPython固件"""
        self.app.firmware_manager.download_micropython()
    
    def flash_firmware(self):
        """刷写固件"""
        if not self.require_port():
            return
        
        firmware = self.firmware_path.get().strip()
        if not firmware or not os.path.isfile(firmware):
            messagebox.showwarning("警告", "请先选择有效的固件文件")
            return
        
        self.status_var.set("正在刷写...")
        threading.Thread(target=self.flash_firmware_thread, args=(firmware,), daemon=True).start()
    
    def flash_firmware_thread(self, firmware):
        """刷写固件线程"""
        if self.write_firmware(self.flash_addr_var.get().strip(), firmware, "刷写固件"):
            self.set_status("刷写完成，设备已自动复位")
    
    def verify_firmware(self):
        """校验Flash中的固件与文件是否一致"""
        if not self.require_port():
            return
        
        firmware = self.firmware_path.get().strip()
        if not firmware or not os.path.isfile(firmware):
            messagebox.showwarning("警告", "请先选择有效的固件文件")
            return
        
        threading.Thread(target=self.verify_firmware_thread, args=(firmware,), daemon=True).start()
    
    def verify_firmware_thread(self, firmware):
        """校验固件线程"""
        args = [
            "--port", self.target_port(),
            "--baud", self.flash_baud_var.get(),
            "verify-flash", self.flash_addr_var.get().strip(), firmware
        ]
        self.run_command_with_reconnect(args, "校验固件")
    
    def erase_flash(self):
        """擦除整片Flash"""
        if not self.require_port():
            return
        
        if messagebox.askyesno("确认", "确定要擦除整个Flash吗？此操作不可恢复！"):
            threading.Thread(target=self.erase_flash_thread, daemon=True).start()
    
    def erase_flash_thread(self):
        """擦除Flash线程"""
        args = [
            "--port", self.target_port(),
            "--baud", self.flash_baud_var.get(), "erase-flash"
        ]
        self.run_command_with_reconnect(args, "擦除Flash")
    
    def one_click_flash(self):
        """一键烧录：擦除 → 刷写 → 校验 → 复位"""
        if not self.require_port():
            return
        
        firmware = self.firmware_path.get().strip()
        if not firmware or not os.path.isfile(firmware):
            messagebox.showwarning("警告", "请先选择有效的固件文件")
            return
        
        if not messagebox.askyesno("确认", "一键烧录会先擦除整个Flash（含用户数据），再刷写并校验固件。\n确定继续吗？"):
            return
        
        self.status_var.set("一键烧录中...")
        threading.Thread(target=self.one_click_flash_thread, args=(firmware,), daemon=True).start()
    
    def one_click_flash_thread(self, firmware):
        """一键烧录线程"""
        success = self.write_firmware(
            self.flash_addr_var.get().strip(), firmware, "刷写固件",
            erase_first=True, verify=True
        )
        
        if success:
            self.set_status("一键烧录完成，设备已自动复位")
            self.root.after(0, lambda: messagebox.showinfo("成功", "一键烧录完成（擦除→刷写→校验）！"))
        else:
            self.set_status("一键烧录失败，请查看日志")
    
    def open_multi_flash_dialog(self):
        """多文件烧录：一次写入多组“地址 + 文件”"""
        if not self.require_port():
            return
        
        win = tk.Toplevel(self.root)
        win.title("多文件烧录")
        win.transient(self.root)
        
        rows_frame = ttk.Frame(win)
        rows_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        rows = []
        
        def add_row(addr="", path=""):
            row = ttk.Frame(rows_frame)
            row.pack(fill=tk.X, pady=2)
            addr_var = tk.StringVar(value=addr)
            path_var = tk.StringVar(value=path)
            
            ttk.Label(row, text="地址:").pack(side=tk.LEFT)
            ttk.Entry(row, textvariable=addr_var, width=10).pack(side=tk.LEFT, padx=3)
            ttk.Entry(row, textvariable=path_var).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=3)
            
            item = (addr_var, path_var, row)
            
            def browse():
                selected = filedialog.askopenfilename(
                    title="选择固件文件", parent=win,
                    filetypes=[("BIN文件", "*.bin"), ("所有文件", "*.*")]
                )
                if selected:
                    path_var.set(selected)
            
            def remove():
                rows.remove(item)
                row.destroy()
            
            ttk.Button(row, text="浏览...", command=browse).pack(side=tk.LEFT, padx=3)
            ttk.Button(row, text="删除", command=remove).pack(side=tk.LEFT)
            rows.append(item)
        
        add_row("0x1000")
        add_row("0x8000")
        
        btn_bar = ttk.Frame(win)
        btn_bar.pack(fill=tk.X, padx=5, pady=5)
        
        def start():
            items = []
            for addr_var, path_var, _ in rows:
                addr = addr_var.get().strip()
                path = path_var.get().strip()
                if not addr and not path:
                    continue
                if not addr or not path:
                    messagebox.showwarning("警告", "每一行都需要填写地址和文件", parent=win)
                    return
                if not os.path.isfile(path):
                    messagebox.showwarning("警告", f"文件不存在:\n{path}", parent=win)
                    return
                items.append((addr, path))
            
            if not items:
                messagebox.showwarning("警告", "请至少填写一组地址和文件", parent=win)
                return
            
            win.destroy()
            threading.Thread(target=self.multi_flash_thread, args=(items,), daemon=True).start()
        
        ttk.Button(btn_bar, text="添加一行", command=add_row).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_bar, text="开始烧录", command=start).pack(side=tk.RIGHT, padx=5)
        ttk.Button(btn_bar, text="取消", command=win.destroy).pack(side=tk.RIGHT, padx=5)
    
    def multi_flash_thread(self, items):
        """多文件烧录线程：用一条write-flash写入多组地址+文件"""
        if self.is_busy():
            self.warn_command_busy("多文件烧录")
            return
        
        port = self.target_port()
        baud = self.flash_baud_var.get()
        args = ["--port", port, "--baud", baud, "--after", "hard-reset", "write-flash"]
        for addr, path in items:
            args += [addr, path]
        
        was_connected = self.disconnect_for_flash()
        success = self.run_esptool_command(args, "多文件烧录")
        self.restore_connection(was_connected)
        
        if success:
            self.set_status("多文件烧录完成，设备已自动复位")
            self.root.after(0, lambda: messagebox.showinfo("成功", "多文件烧录完成！"))
