"""
串口管理器 - 处理串口连接和通信
"""
import tkinter as tk
from tkinter import ttk, messagebox
import serial
import serial.tools.list_ports
import threading
import time
import re

class SerialManager:
    def __init__(self, app):
        self.app = app
        self.root = app.root
        self.serial_conn = None
        self.is_reading = False
        self.read_thread = None
        self.last_ports = []
        self.current_port = None
        
        # 变量
        self.port_var = tk.StringVar()
        self.baud_var = tk.StringVar(value="115200")
        self.data_bits_var = tk.StringVar(value="8")
        self.stop_bits_var = tk.StringVar(value="1")
        self.parity_var = tk.StringVar(value="None")
        
        # 设备信息变量
        self.device_model = tk.StringVar(value="--")
        self.cpu_info = tk.StringVar(value="--")
        self.mac_address = tk.StringVar(value="--")
        self.bt_address = tk.StringVar(value="--")
        self.flash_size = tk.StringVar(value="--")
        self.wifi_info = tk.StringVar(value="--")
        self.bt_info = tk.StringVar(value="--")
        self.crystal_info = tk.StringVar(value="--")
        self.features_info = tk.StringVar(value="--")
        self.esptool_version = tk.StringVar(value="--")
        self.boot_mode = tk.StringVar(value="--")
        
        self.baud_rates = ["9600", "19200", "38400", "57600", "115200", "230400", "460800", "921600"]
    
    def create_serial_tab(self, notebook):
        """创建串口配置标签页"""
        frame = ttk.Frame(notebook)
        notebook.add(frame, text="串口配置")
        
        # 串口设置区域
        settings_frame = ttk.LabelFrame(frame, text="串口设置")
        settings_frame.pack(fill=tk.X, padx=5, pady=5)
        
        ttk.Label(settings_frame, text="端口:").grid(row=0, column=0, padx=5, pady=5, sticky='e')
        self.port_combo = ttk.Combobox(settings_frame, textvariable=self.port_var, width=15)
        self.port_combo.grid(row=0, column=1, padx=5, pady=5)
        ttk.Button(settings_frame, text="刷新端口", command=self.refresh_ports).grid(row=0, column=2, padx=5, pady=5)
        
        ttk.Label(settings_frame, text="波特率:").grid(row=0, column=3, padx=5, pady=5, sticky='e')
        ttk.Combobox(settings_frame, textvariable=self.baud_var, values=self.baud_rates, width=10).grid(row=0, column=4, padx=5, pady=5)
        
        ttk.Label(settings_frame, text="数据位:").grid(row=0, column=5, padx=5, pady=5, sticky='e')
        ttk.Combobox(settings_frame, textvariable=self.data_bits_var, values=["5", "6", "7", "8"], width=5).grid(row=0, column=6, padx=5, pady=5)
        
        ttk.Label(settings_frame, text="停止位:").grid(row=1, column=0, padx=5, pady=5, sticky='e')
        ttk.Combobox(settings_frame, textvariable=self.stop_bits_var, values=["1", "1.5", "2"], width=5).grid(row=1, column=1, padx=5, pady=5)
        
        ttk.Label(settings_frame, text="校验位:").grid(row=1, column=2, padx=5, pady=5, sticky='e')
        ttk.Combobox(settings_frame, textvariable=self.parity_var, values=["None", "Even", "Odd"], width=8).grid(row=1, column=3, padx=5, pady=5)
        
        self.connect_btn = ttk.Button(settings_frame, text="连接", command=self.toggle_connection)
        self.connect_btn.grid(row=1, column=4, padx=5, pady=5, columnspan=2, sticky='ew')
        
        # 设备信息区域
        info_frame = ttk.LabelFrame(frame, text="设备信息")
        info_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        row = 0
        fields = [
            ("设备型号:", self.device_model),
            ("处理器:", self.cpu_info),
            ("MAC地址:", self.mac_address),
            ("蓝牙地址:", self.bt_address),
            ("Flash大小:", self.flash_size),
            ("晶振频率:", self.crystal_info),
            ("Features:", self.features_info),
            ("WiFi:", self.wifi_info),
            ("蓝牙:", self.bt_info),
            ("esptool版本:", self.esptool_version),
            ("启动模式:", self.boot_mode),
        ]
        
        for label_text, var in fields:
            ttk.Label(info_frame, text=label_text).grid(row=row, column=0, padx=5, pady=2, sticky='e')
            ttk.Label(info_frame, textvariable=var, width=70).grid(row=row, column=1, padx=5, pady=2, sticky='w')
            row += 1
        
        ttk.Button(info_frame, text="读取芯片信息", command=self.read_chip_info).grid(row=row, column=0, columnspan=2, padx=5, pady=5)
        
        # 发送命令区域
        send_frame = ttk.LabelFrame(frame, text="发送命令")
        send_frame.pack(fill=tk.X, padx=5, pady=5)
        
        self.send_entry = ttk.Entry(send_frame)
        self.send_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5, pady=5)
        self.send_entry.bind("<Return>", lambda e: self.send_data())
        ttk.Button(send_frame, text="发送", command=self.send_data).pack(side=tk.RIGHT, padx=5, pady=5)
        ttk.Checkbutton(send_frame, text="发送回车换行", variable=tk.BooleanVar(value=True)).pack(side=tk.RIGHT, padx=5, pady=5)
    
    def refresh_ports(self):
        """刷新串口列表"""
        ports = serial.tools.list_ports.comports()
        port_list = [p.device for p in ports]
        self.port_combo['values'] = port_list
        
        if port_list:
            if self.port_var.get() not in port_list:
                self.port_var.set(port_list[0])
        else:
            self.port_var.set("")
    
    def toggle_connection(self):
        """切换连接状态"""
        if self.serial_conn and self.serial_conn.is_open:
            self.disconnect()
        else:
            self.connect()
    
    def connect(self):
        """连接串口"""
        port = self.port_var.get()
        if not port:
            messagebox.showwarning("警告", "请选择串口端口")
            return
        
        try:
            parity_map = {"None": serial.PARITY_NONE, "Even": serial.PARITY_EVEN, "Odd": serial.PARITY_ODD}
            stop_bits_map = {"1": serial.STOPBITS_ONE, "1.5": serial.STOPBITS_ONE_POINT_FIVE, "2": serial.STOPBITS_TWO}
            
            self.serial_conn = serial.Serial(
                port=port,
                baudrate=int(self.baud_var.get()),
                bytesize=int(self.data_bits_var.get()),
                parity=parity_map.get(self.parity_var.get(), serial.PARITY_NONE),
                stopbits=stop_bits_map.get(self.stop_bits_var.get(), serial.STOPBITS_ONE),
                timeout=0.1
            )
            
            self.current_port = port
            self.connect_btn.config(text="断开")
            self.app.log_message("system", f"已连接到 {port}")
            
            self.start_reading()
            
        except Exception as e:
            messagebox.showerror("错误", f"连接失败: {str(e)}")
            self.app.log_message("error", f"连接失败: {str(e)}")
    
    def disconnect(self):
        """断开连接"""
        self.stop_reading()
        
        if self.serial_conn:
            try:
                self.serial_conn.close()
            except:
                pass
            self.serial_conn = None
        
        self.connect_btn.config(text="连接")
        self.app.log_message("system", "已断开连接")
    
    def start_reading(self):
        """开始读取串口数据"""
        if self.is_reading:
            return
        
        self.is_reading = True
        self.read_thread = threading.Thread(target=self.read_serial, daemon=True)
        self.read_thread.start()
    
    def stop_reading(self):
        """停止读取串口数据"""
        self.is_reading = False
        if self.read_thread:
            self.read_thread.join(timeout=1)
    
    def read_serial(self):
        """读取串口数据"""
        buffer = ""
        while self.is_reading and self.serial_conn:
            try:
                if self.serial_conn.in_waiting > 0:
                    data = self.serial_conn.read(self.serial_conn.in_waiting)
                    try:
                        text = data.decode('utf-8', errors='ignore')
                        buffer += text
                        
                        while '\n' in buffer:
                            line, buffer = buffer.split('\n', 1)
                            self.root.after(0, lambda l=line: self.process_serial_line(l))
                    except:
                        pass
                time.sleep(0.01)
            except Exception as e:
                break
        
        if buffer:
            self.root.after(0, lambda l=buffer: self.process_serial_line(l))
    
    def process_serial_line(self, line):
        """处理串口接收的行"""
        line = line.strip()
        if not line:
            return
        
        self.app.log_message("receive", line)
        
        # 检测启动模式
        if "waiting for download" in line.lower() or "boot:0x3" in line.lower():
            self.boot_mode.set("下载模式")
        elif "boot:0x13" in line.lower():
            if "invalid header" in line.lower():
                self.boot_mode.set("正常启动(固件损坏)")
            else:
                self.boot_mode.set("正常启动")
        elif "DOWNLOAD" in line.upper():
            self.boot_mode.set("下载模式")
    
    def send_data(self):
        """发送数据"""
        if not self.serial_conn or not self.serial_conn.is_open:
            messagebox.showwarning("警告", "请先连接串口")
            return
        
        data = self.send_entry.get()
        if not data:
            return
        
        try:
            self.serial_conn.write(data.encode('utf-8'))
            self.app.log_message("send", data)
            self.send_entry.delete(0, tk.END)
        except Exception as e:
            messagebox.showerror("错误", f"发送失败: {str(e)}")
    
    def read_chip_info(self):
        """读取芯片信息"""
        if not self.current_port:
            messagebox.showwarning("警告", "请先连接串口")
            return
        
        self.app.log_message("system", "正在使用esptool读取芯片信息...")
        
        if self.serial_conn and self.serial_conn.is_open:
            self.disconnect()
        
        self.app.esptool_manager.run_esptool_command([
            "--port", self.current_port,
            "--baud", "115200",
            "flash_id"
        ], "读取芯片信息")
    
    def calculate_bt_address(self, mac_addr):
        """计算蓝牙地址（ESP32蓝牙地址通常是MAC+1）"""
        try:
            parts = mac_addr.split(":")
            if len(parts) != 6:
                return None
            bytes_list = [int(part, 16) for part in parts]
            bytes_list[-1] = (bytes_list[-1] + 1) % 256
            return ":".join(f"{byte:02X}" for byte in bytes_list)
        except:
            return None
    
    def start_usb_detection(self):
        """启动USB设备检测"""
        self.refresh_ports()
        threading.Thread(target=self.check_usb_devices, daemon=True).start()
    
    def check_usb_devices(self):
        """检查USB设备变化"""
        while True:
            try:
                time.sleep(1)
                ports = serial.tools.list_ports.comports()
                current_ports = [p.device for p in ports]
                
                added = set(current_ports) - set(self.last_ports)
                removed = set(self.last_ports) - set(current_ports)
                
                if added:
                    self.root.after(0, lambda p=added: self.on_device_added(p))
                
                if removed:
                    self.root.after(0, lambda p=removed: self.on_device_removed(p))
                
                self.last_ports = current_ports
                
            except:
                pass
    
    def on_device_added(self, ports):
        """设备添加回调"""
        for port in ports:
            self.app.log_message("system", f"检测到新设备: {port}")
        
        self.refresh_ports()
        
        if not self.serial_conn or not self.serial_conn.is_open:
            if ports:
                first_port = list(ports)[0]
                if first_port in self.port_combo['values']:
                    self.port_var.set(first_port)
    
    def on_device_removed(self, ports):
        """设备移除回调"""
        for port in ports:
            self.app.log_message("system", f"设备已断开: {port}")
        
        self.refresh_ports()
        
        if self.current_port and self.current_port in ports:
            if self.serial_conn:
                self.disconnect()
        
        current_selected = self.port_var.get()
        if current_selected and current_selected not in self.last_ports:
            self.port_var.set("")
