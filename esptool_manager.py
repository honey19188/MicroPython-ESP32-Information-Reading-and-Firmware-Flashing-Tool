"""
esptool管理器 - 处理固件刷写和esptool命令
"""
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import subprocess
import threading
import os
import time

class ESPToolManager:
    def __init__(self, app):
        self.app = app
        self.root = app.root
        
        # 固件操作变量
        self.micropython_chip_var = tk.StringVar(value="esp32")
        self.micropython_version_var = tk.StringVar(value="latest")
        self.micropython_file_var = tk.StringVar()
        self.micropython_status_var = tk.StringVar(value="准备就绪")
        
        self.firmware_path = tk.StringVar()
        self.flash_addr_var = tk.StringVar(value="0x10000")
        self.flash_baud_var = tk.StringVar(value="921600")
        
        # 固件列表
        self.firmware_files = []
        self.firmware_category = {}
    
    def create_flash_tab(self, notebook):
        """创建固件操作标签页"""
        frame = ttk.Frame(notebook)
        notebook.add(frame, text="固件操作")
        
        # MicroPython固件区域
        mp_frame = ttk.LabelFrame(frame, text="MicroPython固件")
        mp_frame.pack(fill=tk.X, padx=5, pady=5)
        
        ttk.Label(mp_frame, text="芯片型号:").grid(row=0, column=0, padx=5, pady=5, sticky='e')
        chips = ["esp32", "esp32s2", "esp32s3", "esp32c2", "esp32c3", "esp32c5", "esp32c6", "esp32p4", "esp8266"]
        ttk.Combobox(mp_frame, textvariable=self.micropython_chip_var, values=chips, width=15).grid(row=0, column=1, padx=5, pady=5)
        
        ttk.Label(mp_frame, text="固件版本:").grid(row=0, column=2, padx=5, pady=5, sticky='e')
        versions = ["latest", "v1.24.0", "v1.23.0", "v1.22.0", "v1.21.0", "v1.20.0", "v1.19.1", "v1.19.0", "v1.18"]
        ttk.Combobox(mp_frame, textvariable=self.micropython_version_var, values=versions, width=10).grid(row=0, column=3, padx=5, pady=5)
        
        btn_frame = ttk.Frame(mp_frame)
        btn_frame.grid(row=1, column=0, columnspan=4, padx=5, pady=5)
        
        ttk.Button(btn_frame, text="下载MicroPython", command=self.download_micropython).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="选择本地固件", command=self.select_local_firmware).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="刷入MicroPython", command=self.flash_micropython).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="擦除并刷入", command=self.erase_and_flash_micropython).pack(side=tk.LEFT, padx=5)
        
        self.mp_progress = ttk.Progressbar(mp_frame, orient=tk.HORIZONTAL, length=500, mode='determinate')
        self.mp_progress.grid(row=2, column=0, columnspan=4, padx=5, pady=5, sticky='ew')
        
        ttk.Label(mp_frame, textvariable=self.micropython_status_var).grid(row=3, column=0, columnspan=4, padx=5, pady=2)
        
        sep = ttk.Separator(frame, orient='horizontal')
        sep.pack(fill=tk.X, padx=5, pady=10)
        
        # 自定义固件区域
        custom_frame = ttk.LabelFrame(frame, text="自定义固件")
        custom_frame.pack(fill=tk.X, padx=5, pady=5)
        
        ttk.Label(custom_frame, text="固件文件:").grid(row=0, column=0, padx=5, pady=5, sticky='e')
        ttk.Entry(custom_frame, textvariable=self.firmware_path, width=40).grid(row=0, column=1, padx=5, pady=5, sticky='ew')
        ttk.Button(custom_frame, text="浏览...", command=self.browse_firmware).grid(row=0, column=2, padx=5, pady=5)
        
        ttk.Label(custom_frame, text="芯片型号:").grid(row=1, column=0, padx=5, pady=5, sticky='e')
        self.chip_filter_var = tk.StringVar(value="all")
        chip_options = ["all", "esp32", "esp32s2", "esp32s3", "esp32c2", "esp32c3", "esp32c5", "esp32c6", "esp32p4", "esp8266"]
        ttk.Combobox(custom_frame, textvariable=self.chip_filter_var, values=chip_options, width=15).grid(row=1, column=1, padx=5, pady=5)
        self.chip_filter_var.trace('w', self.on_chip_filter_changed)
        
        ttk.Label(custom_frame, text="固件列表:").grid(row=2, column=0, padx=5, pady=5, sticky='e')
        self.firmware_combo = ttk.Combobox(custom_frame, width=38)
        self.firmware_combo.grid(row=2, column=1, padx=5, pady=5, sticky='ew')
        self.firmware_combo.bind('<<ComboboxSelected>>', self.on_firmware_selected)
        ttk.Button(custom_frame, text="刷新", command=self.app.firmware_manager.scan_firmware_dir).grid(row=2, column=2, padx=5, pady=5)
        
        config_frame = ttk.LabelFrame(frame, text="配置")
        config_frame.pack(fill=tk.X, padx=5, pady=5)
        
        ttk.Label(config_frame, text="Flash地址:").grid(row=0, column=0, padx=5, pady=5, sticky='e')
        ttk.Entry(config_frame, textvariable=self.flash_addr_var, width=10).grid(row=0, column=1, padx=5, pady=5)
        
        ttk.Label(config_frame, text="刷写波特率:").grid(row=0, column=2, padx=5, pady=5, sticky='e')
        bauds = ["115200", "230400", "460800", "921600"]
        ttk.Combobox(config_frame, textvariable=self.flash_baud_var, values=bauds, width=10).grid(row=0, column=3, padx=5, pady=5)
        
        btn_frame2 = ttk.Frame(config_frame)
        btn_frame2.grid(row=1, column=0, columnspan=4, padx=5, pady=5)
        
        ttk.Button(btn_frame2, text="擦除Flash", command=self.erase_flash).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame2, text="刷写固件", command=self.flash_firmware).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame2, text="校验固件", command=self.verify_firmware).pack(side=tk.LEFT, padx=5)
    
    def run_esptool_command(self, args, description="执行"):
        """执行esptool命令"""
        self.app.log_message("system", f"正在{description}...")
        
        cmd = ["python", "-m", "esptool"] + args
        
        try:
            process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                cwd=os.path.dirname(os.path.abspath(__file__))
            )
            
            for line in process.stdout:
                line = line.strip()
                if line:
                    self.app.log_message("receive", line)
                    self.parse_chip_info(line)
            
            process.wait()
            success = process.returncode == 0
            
            if success:
                self.app.log_message("success", f"{description}成功")
            else:
                self.app.log_message("error", f"{description}失败")
            
            return success
            
        except Exception as e:
            self.app.log_message("error", f"{description}错误: {str(e)}")
            return False
    
    def parse_chip_info(self, line):
        """解析芯片信息"""
        stripped = line.strip()
        
        if "Chip type:" in stripped:
            chip_full = stripped.split(":")[1].strip()
            self.app.serial_manager.device_model.set(chip_full)
            
            chip_type = ""
            if "ESP32" in chip_full:
                if "S3" in chip_full:
                    self.app.serial_manager.cpu_info.set("ESP32-S3 (Xtensa)")
                    chip_type = "esp32s3"
                elif "C3" in chip_full:
                    self.app.serial_manager.cpu_info.set("ESP32-C3 (RISC-V)")
                    chip_type = "esp32c3"
                elif "C6" in chip_full:
                    self.app.serial_manager.cpu_info.set("ESP32-C6 (RISC-V)")
                    chip_type = "esp32c6"
                elif "S2" in chip_full:
                    self.app.serial_manager.cpu_info.set("ESP32-S2 (Xtensa)")
                    chip_type = "esp32s2"
                elif "C2" in chip_full:
                    self.app.serial_manager.cpu_info.set("ESP32-C2 (RISC-V)")
                    chip_type = "esp32c2"
                else:
                    self.app.serial_manager.cpu_info.set("ESP32 (Xtensa Dual Core)")
                    chip_type = "esp32"
            
            if chip_type:
                self.micropython_chip_var.set(chip_type)
        
        elif "MAC:" in stripped:
            mac_pos = stripped.find("MAC:")
            if mac_pos != -1:
                mac_addr = stripped[mac_pos+4:].strip()
                self.app.serial_manager.mac_address.set(mac_addr)
                bt_addr = self.app.serial_manager.calculate_bt_address(mac_addr)
                if bt_addr:
                    self.app.serial_manager.bt_address.set(bt_addr)
        
        elif "Flash size:" in stripped or "flash size:" in stripped.lower():
            size = stripped.split(":")[1].strip() if ":" in stripped else stripped
            self.app.serial_manager.flash_size.set(size)
        
        elif "Crystal" in stripped:
            self.app.serial_manager.crystal_info.set(stripped.split(":")[1].strip() if ":" in stripped else stripped)
        
        elif "esptool v" in stripped:
            self.app.serial_manager.esptool_version.set(stripped)
        
        elif "Features:" in stripped:
            features = stripped.split(":")[1].strip()
            self.app.serial_manager.features_info.set(features)
            self.app.serial_manager.wifi_info.set("Wi-Fi" if "Wi-Fi" in features or "wifi" in features.lower() else "不支持")
            self.app.serial_manager.bt_info.set("蓝牙" if "BT" in features or "BLE" in features else "不支持")
        
        elif "Device:" in stripped and "0x" in stripped:
            self.parse_flash_size(stripped)
        
        elif "flash size" in stripped.lower():
            size = stripped.split(":")[1].strip() if ":" in stripped else stripped
            self.app.serial_manager.flash_size.set(size)
    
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
    
    def download_micropython(self):
        """下载MicroPython固件"""
        self.app.firmware_manager.download_micropython()
    
    def select_local_firmware(self):
        """选择本地固件"""
        path = filedialog.askopenfilename(
            title="选择固件文件",
            filetypes=[("BIN文件", "*.bin"), ("所有文件", "*.*")]
        )
        
        if path:
            self.micropython_file_var.set(path)
            self.micropython_status_var.set(f"已选择: {os.path.basename(path)}")
            self.app.log_message("success", f"已选择本地固件: {os.path.basename(path)}")
    
    def flash_micropython(self):
        """刷写MicroPython"""
        firmware = self.micropython_file_var.get()
        if not firmware:
            messagebox.showwarning("警告", "请先下载MicroPython固件或选择本地固件文件")
            return
        
        if not self.app.serial_manager.current_port:
            messagebox.showwarning("警告", "请先连接串口")
            return
        
        threading.Thread(target=self.flash_micropython_thread, daemon=True).start()
    
    def flash_micropython_thread(self):
        """刷写MicroPython线程"""
        firmware = self.micropython_file_var.get()
        chip = self.micropython_chip_var.get()
        
        addr_map = {
            "esp32": "0x10000", "esp32s2": "0x10000", "esp32s3": "0x10000",
            "esp32c3": "0x10000", "esp32c6": "0x10000"
        }
        addr = addr_map.get(chip, "0x10000")
        
        was_connected = False
        if self.app.serial_manager.serial_conn and self.app.serial_manager.serial_conn.is_open:
            was_connected = True
            self.app.serial_manager.disconnect()
        
        args = ["--port", self.app.serial_manager.current_port, "--baud", "921600", "write-flash", addr, firmware]
        success = self.run_esptool_command(args, "刷写MicroPython")
        
        if was_connected and success:
            self.root.after(0, self.app.serial_manager.connect)
        
        if success:
            self.app.log_message("success", "MicroPython刷入成功！")
            self.root.after(0, lambda: messagebox.showinfo("成功", "MicroPython刷入成功！"))
    
    def erase_and_flash_micropython(self):
        """擦除并刷入MicroPython"""
        if not self.app.serial_manager.current_port:
            messagebox.showwarning("警告", "请先连接串口")
            return
        
        threading.Thread(target=self.erase_and_flash_micropython_thread, daemon=True).start()
    
    def erase_and_flash_micropython_thread(self):
        """擦除并刷入MicroPython线程"""
        if not self.micropython_file_var.get():
            self.download_micropython()
            time.sleep(2)
        
        firmware = self.micropython_file_var.get()
        if not firmware:
            self.app.log_message("error", "固件下载失败")
            return
        
        was_connected = False
        if self.app.serial_manager.serial_conn and self.app.serial_manager.serial_conn.is_open:
            was_connected = True
            self.app.serial_manager.disconnect()
        
        self.app.log_message("system", "正在擦除Flash...")
        erase_args = ["--port", self.app.serial_manager.current_port, "--baud", "921600", "erase-flash"]
        erase_success = self.run_esptool_command(erase_args, "擦除Flash")
        
        if erase_success:
            chip = self.micropython_chip_var.get()
            addr_map = {
                "esp32": "0x10000", "esp32s2": "0x10000", "esp32s3": "0x10000",
                "esp32c3": "0x10000", "esp32c6": "0x10000"
            }
            addr = addr_map.get(chip, "0x10000")
            
            flash_args = ["--port", self.app.serial_manager.current_port, "--baud", "921600", "write-flash", addr, firmware]
            flash_success = self.run_esptool_command(flash_args, "刷写MicroPython")
            
            if flash_success:
                self.app.log_message("success", "擦除并刷入MicroPython成功！")
                self.root.after(0, lambda: messagebox.showinfo("成功", "MicroPython刷入成功！"))
        
        if was_connected and erase_success:
            self.root.after(0, self.app.serial_manager.connect)
    
    def browse_firmware(self):
        """浏览固件文件"""
        path = filedialog.askopenfilename(
            title="选择固件文件",
            filetypes=[("BIN文件", "*.bin"), ("所有文件", "*.*")]
        )
        
        if path:
            self.firmware_path.set(path)
    
    def on_firmware_selected(self, event):
        """固件列表选择事件"""
        selected = self.firmware_combo.get()
        if selected:
            for display_name, full_path in self.firmware_files:
                if display_name == selected:
                    self.firmware_path.set(full_path)
                    break

    def on_chip_filter_changed(self, *args):
        """芯片型号过滤变化事件"""
        chip_filter = self.chip_filter_var.get()
        
        if chip_filter == "all":
            display_values = [item[0] for item in self.firmware_files]
        else:
            display_values = []
            for display_name, full_path in self.firmware_files:
                if f"[{chip_filter.upper()}]" in display_name:
                    display_values.append(display_name)
        
        self.firmware_combo['values'] = display_values
        
        if display_values:
            self.firmware_combo.current(0)
            self.on_firmware_selected(None)
        else:
            self.firmware_path.set("")

    def erase_flash(self):
        """擦除Flash"""
        if not self.app.serial_manager.current_port:
            messagebox.showwarning("警告", "请先连接串口")
            return
        
        if messagebox.askyesno("确认", "确定要擦除整个Flash吗？此操作不可恢复！"):
            threading.Thread(target=self.erase_flash_thread, daemon=True).start()
    
    def erase_flash_thread(self):
        """擦除Flash线程"""
        was_connected = False
        if self.app.serial_manager.serial_conn and self.app.serial_manager.serial_conn.is_open:
            was_connected = True
            self.app.serial_manager.disconnect()
        
        args = ["--port", self.app.serial_manager.current_port, "--baud", self.flash_baud_var.get(), "erase-flash"]
        success = self.run_esptool_command(args, "擦除Flash")
        
        if was_connected and success:
            self.root.after(0, self.app.serial_manager.connect)
    
    def flash_firmware(self):
        """刷写自定义固件"""
        if not self.app.serial_manager.current_port:
            messagebox.showwarning("警告", "请先连接串口")
            return
        
        firmware = self.firmware_path.get()
        if not firmware:
            messagebox.showwarning("警告", "请选择固件文件")
            return
        
        threading.Thread(target=self.flash_firmware_thread, daemon=True).start()
    
    def flash_firmware_thread(self):
        """刷写固件线程"""
        firmware = self.firmware_path.get()
        
        was_connected = False
        if self.app.serial_manager.serial_conn and self.app.serial_manager.serial_conn.is_open:
            was_connected = True
            self.app.serial_manager.disconnect()
        
        args = [
            "--port", self.app.serial_manager.current_port,
            "--baud", self.flash_baud_var.get(),
            "write-flash",
            self.flash_addr_var.get(),
            firmware
        ]
        success = self.run_esptool_command(args, "刷写固件")
        
        if was_connected and success:
            self.root.after(0, self.app.serial_manager.connect)
    
    def verify_firmware(self):
        """校验固件"""
        if not self.app.serial_manager.current_port:
            messagebox.showwarning("警告", "请先连接串口")
            return
        
        firmware = self.firmware_path.get()
        if not firmware:
            messagebox.showwarning("警告", "请选择固件文件")
            return
        
        threading.Thread(target=self.verify_firmware_thread, daemon=True).start()
    
    def verify_firmware_thread(self):
        """校验固件线程"""
        firmware = self.firmware_path.get()
        
        was_connected = False
        if self.app.serial_manager.serial_conn and self.app.serial_manager.serial_conn.is_open:
            was_connected = True
            self.app.serial_manager.disconnect()
        
        args = [
            "--port", self.app.serial_manager.current_port,
            "--baud", self.flash_baud_var.get(),
            "verify-flash",
            self.flash_addr_var.get(),
            firmware
        ]
        success = self.run_esptool_command(args, "校验固件")
        
        if was_connected and success:
            self.root.after(0, self.app.serial_manager.connect)
