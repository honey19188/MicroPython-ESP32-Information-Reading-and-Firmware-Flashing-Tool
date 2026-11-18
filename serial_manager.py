"""
串口管理器 - 处理串口连接和通信
"""
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
import serial
import serial.tools.list_ports
import codecs
import threading
import time
import re

# ESP设备相关的USB厂商ID（VID）
ESP_VENDOR_IDS = {
    0x303A,  # Espressif（原生USB）
    0x10C4,  # Silicon Labs CP210x
    0x1A86,  # WCH CH340/CH341
    0x0403,  # FTDI
    0x067B,  # Prolific PL2303
}

# 描述/hwid中可用于识别ESP串口的关键字
ESP_PORT_KEYWORDS = (
    "espressif", "cp210", "ch340", "ch341", "ch910", "ft232", "ft231", "pl2303",
)

# USB厂商ID（VID）对应的可读名称
ESP_VID_NAMES = {
    0x303A: "Espressif 原生 USB",
    0x10C4: "CP210x",
    0x1A86: "CH340/CH341",
    0x0403: "FTDI",
    0x067B: "PL2303",
}

# 波特率下拉框中的“自定义”选项
CUSTOM_BAUD_OPTION = "自定义..."

class SerialManager:
    def __init__(self, app):
        self.app = app
        self.root = app.root
        self.serial_conn = None
        self.is_reading = False
        self.read_thread = None
        self.last_ports = []
        self.current_port = None
        # USB 轮询线程的运行标志，关闭窗口时置 False 以退出循环
        self._usb_detect_running = True
        # 串口终端最多保留的行数，超出后自动裁剪，避免长时间运行越来越卡
        self.max_terminal_lines = 8000
        # 端口显示名 -> 设备名 / VID文案 的映射
        self.port_display_map = {}
        self.port_vid_map = {}
        
        # 变量
        self.port_var = tk.StringVar()
        self.baud_var = tk.StringVar(value="115200")
        self.data_bits_var = tk.StringVar(value="8")
        self.stop_bits_var = tk.StringVar(value="1")
        self.parity_var = tk.StringVar(value="None")
        
        # 设备信息变量
        self.device_model = tk.StringVar(value="--")
        self.cpu_info = tk.StringVar(value="--")
        self.usb_vid = tk.StringVar(value="--")
        self.mac_address = tk.StringVar(value="--")
        self.bt_address = tk.StringVar(value="--")
        self.flash_size = tk.StringVar(value="--")
        self.wifi_info = tk.StringVar(value="--")
        self.bt_info = tk.StringVar(value="--")
        self.crystal_info = tk.StringVar(value="--")
        self.features_info = tk.StringVar(value="--")
        self.esptool_version = tk.StringVar(value="--")
        self.boot_mode = tk.StringVar(value="--")
        self.chip_revision = tk.StringVar(value="--")
        
        self.baud_rates = [
            "1200", "2400", "4800", "9600", "14400", "19200", "28800", "38400",
            "57600", "74880", "115200", "128000", "230400", "250000", "460800",
            "500000", "921600", "1000000", "1500000", "2000000",
        ]
        # 最近一次有效的波特率，选择“自定义...”时作为默认值并在取消时恢复
        self.last_valid_baud = self.baud_var.get()
        
        # 串口终端选项（日志已并入终端，默认显示时间戳）
        self.hex_display_var = tk.BooleanVar(value=False)
        self.timestamp_var = tk.BooleanVar(value=True)
        self.autoscroll_var = tk.BooleanVar(value=True)
        self.hex_send_var = tk.BooleanVar(value=False)
        self.append_newline_var = tk.BooleanVar(value=True)
        self.terminal_paused = False
    
    def create_serial_tab(self, notebook):
        """创建串口配置标签页"""
        frame = ttk.Frame(notebook)
        notebook.add(frame, text="串口配置")
        
        # 串口设置区域
        settings_frame = ttk.LabelFrame(frame, text="串口设置")
        settings_frame.pack(fill=tk.X, padx=5, pady=5)
        
        ttk.Label(settings_frame, text="端口:").grid(row=0, column=0, padx=5, pady=5, sticky='e')
        self.port_combo = ttk.Combobox(settings_frame, textvariable=self.port_var, width=32)
        self.port_combo.grid(row=0, column=1, padx=5, pady=5)
        self.port_combo.bind('<<ComboboxSelected>>', self.on_port_selected)
        ttk.Button(settings_frame, text="刷新端口", command=self.refresh_ports).grid(row=0, column=2, padx=5, pady=5)
        
        ttk.Label(settings_frame, text="波特率:").grid(row=0, column=3, padx=5, pady=5, sticky='e')
        self.baud_combo = ttk.Combobox(settings_frame, textvariable=self.baud_var, width=10)
        self.baud_combo.grid(row=0, column=4, padx=5, pady=5)
        self.baud_combo.bind('<<ComboboxSelected>>', self.on_baud_selected)
        self.refresh_baud_rates()
        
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
            ("芯片版本:", self.chip_revision),
            ("USB VID:", self.usb_vid),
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
        
        btn_row = ttk.Frame(info_frame)
        btn_row.grid(row=row, column=0, columnspan=2, padx=5, pady=5)
        ttk.Button(btn_row, text="读取芯片信息", command=self.read_chip_info).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_row, text="读取MAC", command=self.app.esptool_manager.read_mac).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_row, text="读取分区表", command=self.app.esptool_manager.read_partition_table).pack(side=tk.LEFT, padx=5)
        
        # 串口终端与发送命令区域由通信日志页调用 create_terminal_area 创建
    
    def create_terminal_area(self, parent):
        """在指定容器中创建串口终端和发送命令区域（供通信日志页使用）"""
        term_frame = ttk.LabelFrame(parent, text="串口终端")
        term_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        toolbar = ttk.Frame(term_frame)
        toolbar.pack(fill=tk.X, padx=5, pady=2)
        ttk.Checkbutton(toolbar, text="HEX显示", variable=self.hex_display_var).pack(side=tk.LEFT, padx=3)
        ttk.Checkbutton(toolbar, text="时间戳", variable=self.timestamp_var).pack(side=tk.LEFT, padx=3)
        ttk.Checkbutton(toolbar, text="自动滚动", variable=self.autoscroll_var).pack(side=tk.LEFT, padx=3)
        
        self.pause_btn = ttk.Button(toolbar, text="暂停", width=6, command=self.toggle_pause_terminal)
        self.pause_btn.pack(side=tk.RIGHT, padx=3)
        ttk.Button(toolbar, text="清空", width=6, command=self.clear_terminal).pack(side=tk.RIGHT, padx=3)
        
        text_wrap = ttk.Frame(term_frame)
        text_wrap.pack(fill=tk.BOTH, expand=True, padx=5, pady=2)
        
        self.term_text = tk.Text(text_wrap, wrap=tk.WORD, height=12, state=tk.DISABLED)
        term_scroll = ttk.Scrollbar(text_wrap, orient=tk.VERTICAL, command=self.term_text.yview)
        self.term_text.configure(yscrollcommand=term_scroll.set)
        term_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.term_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.term_text.tag_config("send", foreground="#0000FF")
        self.term_text.tag_config("receive", foreground="#008800")
        self.term_text.tag_config("system", foreground="#888888")
        self.term_text.tag_config("error", foreground="#FF0000")
        self.term_text.tag_config("success", foreground="#00AA00")
        
        send_frame = ttk.LabelFrame(parent, text="发送命令")
        send_frame.pack(fill=tk.X, padx=5, pady=5)
        
        self.send_entry = ttk.Entry(send_frame)
        self.send_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5, pady=5)
        self.send_entry.bind("<Return>", lambda e: self.send_data())
        ttk.Button(send_frame, text="发送", command=self.send_data).pack(side=tk.RIGHT, padx=5, pady=5)
        ttk.Checkbutton(send_frame, text="HEX发送", variable=self.hex_send_var).pack(side=tk.RIGHT, padx=5, pady=5)
        ttk.Checkbutton(send_frame, text="发送回车换行", variable=self.append_newline_var).pack(side=tk.RIGHT, padx=5, pady=5)
    
    def append_terminal(self, tag, data, raw=False):
        """向串口终端追加数据；raw=True 表示原始字节流（按原样显示，不补换行）"""
        if self.terminal_paused:
            return
        
        if isinstance(data, (bytes, bytearray)):
            if self.hex_display_var.get():
                text = " ".join(f"{b:02X}" for b in data)
            else:
                text = bytes(data).decode('utf-8', errors='ignore')
        else:
            text = str(data)
        
        if not text:
            return
        
        # 逐条消息（日志、发送、系统提示）补齐换行，原始串口流按原样保留
        if not raw and not text.endswith("\n"):
            text += "\n"
        
        self.term_text.configure(state=tk.NORMAL)
        if self.timestamp_var.get() and self.is_terminal_at_line_start():
            self.term_text.insert(tk.END, f"[{self.app.get_timestamp()}] ", "system")
        self.term_text.insert(tk.END, text, tag)
        self.term_text.configure(state=tk.DISABLED)
        
        self.trim_terminal()
        if self.autoscroll_var.get():
            self.term_text.see(tk.END)
    
    def trim_terminal(self):
        """终端行数超过上限时裁掉最旧内容，避免长时间运行后界面卡顿"""
        try:
            line_count = int(self.term_text.index("end-1c").split(".")[0])
        except (tk.TclError, ValueError):
            return
        if line_count > self.max_terminal_lines:
            self.term_text.configure(state=tk.NORMAL)
            self.term_text.delete("1.0", f"{line_count - self.max_terminal_lines + 1}.0")
            self.term_text.configure(state=tk.DISABLED)
    
    def is_terminal_at_line_start(self):
        """终端当前是否处于行首（用于决定是否补时间戳，避免同一行重复打戳）"""
        return self.term_text.get("end-2c", "end-1c") in ("", "\n")
    
    def toggle_pause_terminal(self):
        """暂停/继续串口终端显示"""
        self.terminal_paused = not self.terminal_paused
        self.pause_btn.config(text="继续" if self.terminal_paused else "暂停")
    
    def clear_terminal(self):
        """清空串口终端"""
        self.term_text.configure(state=tk.NORMAL)
        self.term_text.delete(1.0, tk.END)
        self.term_text.configure(state=tk.DISABLED)
    
    def refresh_baud_rates(self):
        """刷新波特率下拉列表（末尾附带“自定义...”选项）"""
        self.baud_combo['values'] = self.baud_rates + [CUSTOM_BAUD_OPTION]
    
    def on_baud_selected(self, event=None):
        """波特率选择事件：选择“自定义...”时弹出输入框添加自定义波特率"""
        if self.baud_var.get() != CUSTOM_BAUD_OPTION:
            self.last_valid_baud = self.baud_var.get()
            return
        
        try:
            initial = int(self.last_valid_baud)
        except (TypeError, ValueError):
            initial = 115200
        
        value = simpledialog.askinteger(
            "自定义波特率", "请输入波特率:", parent=self.root,
            initialvalue=initial, minvalue=1, maxvalue=10000000
        )
        
        if not value:
            # 取消输入则恢复原波特率
            self.baud_var.set(self.last_valid_baud)
            return
        
        baud = str(value)
        if baud not in self.baud_rates:
            self.baud_rates.append(baud)
        self.refresh_baud_rates()
        self.baud_var.set(baud)
        self.last_valid_baud = baud
    
    def _is_esp_port(self, port):
        """判断串口是否为ESP设备（依据USB厂商ID或描述关键字）"""
        if port.vid is not None and port.vid in ESP_VENDOR_IDS:
            return True
        
        text = " ".join(filter(None, [
            port.description or "",
            port.manufacturer or "",
            port.product or "",
            port.hwid or "",
        ])).lower()
        return any(keyword in text for keyword in ESP_PORT_KEYWORDS)
    
    def _vid_text(self, port):
        """获取端口的VID文案，如 '0x303A (Espressif 原生 USB)'"""
        if port.vid is not None:
            vid_str = f"0x{port.vid:04X}"
            name = ESP_VID_NAMES.get(port.vid)
            return f"{vid_str} ({name})" if name else vid_str
        return port.description or ""
    
    def _format_port_label(self, port):
        """格式化端口下拉列表显示名，如 'COM3 [0x303A (Espressif 原生 USB)]'"""
        vid_text = self._vid_text(port)
        return f"{port.device} [{vid_text}]" if vid_text else port.device
    
    def refresh_ports(self):
        """刷新串口列表（仅识别ESP设备）"""
        ports = [p for p in serial.tools.list_ports.comports() if self._is_esp_port(p)]
        
        self.port_display_map = {}
        self.port_vid_map = {}
        port_list = []
        for p in ports:
            label = self._format_port_label(p)
            self.port_display_map[label] = p.device
            self.port_vid_map[label] = self._vid_text(p) or "--"
            port_list.append(label)
        
        self.port_combo['values'] = port_list
        
        if port_list:
            if self.port_var.get() not in port_list:
                self.port_var.set(port_list[0])
        else:
            self.port_var.set("")
        
        self.update_usb_vid()
    
    def on_port_selected(self, event=None):
        """端口选择事件"""
        self.update_usb_vid()
    
    def update_usb_vid(self):
        """更新设备信息面板中的USB VID显示"""
        self.usb_vid.set(self.port_vid_map.get(self.port_var.get(), "--"))
    
    def get_target_port(self):
        """获取要操作的串口：优先已连接的端口，否则用端口下拉框中选中的设备"""
        if self.current_port:
            return self.current_port
        return self.port_display_map.get(self.port_var.get()) or self.port_var.get() or None
    
    def toggle_connection(self):
        """切换连接状态"""
        if self.serial_conn and self.serial_conn.is_open:
            self.disconnect()
        else:
            self.connect()
    
    def connect(self):
        """连接串口"""
        port = self.port_display_map.get(self.port_var.get(), self.port_var.get())
        if not port:
            messagebox.showwarning("警告", "请选择串口端口")
            return
        
        try:
            baudrate = int(self.baud_var.get())
        except ValueError:
            messagebox.showwarning("警告", "波特率无效，请输入数字")
            return
        
        try:
            parity_map = {"None": serial.PARITY_NONE, "Even": serial.PARITY_EVEN, "Odd": serial.PARITY_ODD}
            stop_bits_map = {"1": serial.STOPBITS_ONE, "1.5": serial.STOPBITS_ONE_POINT_FIVE, "2": serial.STOPBITS_TWO}
            
            self.serial_conn = serial.Serial(
                port=port,
                baudrate=baudrate,
                bytesize=int(self.data_bits_var.get()),
                parity=parity_map.get(self.parity_var.get(), serial.PARITY_NONE),
                stopbits=stop_bits_map.get(self.stop_bits_var.get(), serial.STOPBITS_ONE),
                timeout=0.1
            )
            
            self.current_port = port
            self.last_valid_baud = self.baud_var.get()
            
            # 打开串口时不要置起DTR/RTS：这两根线在ESP开发板上连着EN/GPIO0，
            # 置起会把芯片一直按在复位状态，导致监视不到数据和自动复位失效
            try:
                self.serial_conn.dtr = False
                self.serial_conn.rts = False
            except OSError:
                pass
            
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
            except (serial.SerialException, OSError):
                pass
            self.serial_conn = None
        
        self.current_port = None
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
        """读取串口数据（按帧批量刷新界面，避免高波特率下事件队列被刷爆）"""
        decoder = codecs.getincrementaldecoder('utf-8')(errors='replace')
        text_buffer = ""
        byte_buffer = bytearray()
        last_flush = time.monotonic()

        while self.is_reading and self.serial_conn:
            try:
                waiting = self.serial_conn.in_waiting
                if waiting:
                    chunk = self.serial_conn.read(waiting)
                    if chunk:
                        byte_buffer.extend(chunk)
                        text_buffer += decoder.decode(chunk)
                        # 逐行解析用于启动模式识别，界面显示仍用原始字节流
                        while '\n' in text_buffer:
                            line, text_buffer = text_buffer.split('\n', 1)
                            if line.strip():
                                self.root.after(0, lambda l=line: self.detect_boot_mode(l))
                else:
                    time.sleep(0.01)

                now = time.monotonic()
                if byte_buffer and (now - last_flush >= 0.05 or len(byte_buffer) >= 4096):
                    data = bytes(byte_buffer)
                    byte_buffer.clear()
                    last_flush = now
                    self.root.after(0, lambda d=data: self.append_terminal("receive", d, raw=True))
            except (serial.SerialException, OSError):
                self.root.after(0, self.handle_serial_lost)
                break
            except Exception:
                break

        if text_buffer.strip():
            self.root.after(0, lambda l=text_buffer: self.detect_boot_mode(l))
        # 线程退出后复位标志，保证下次连接能重新启动读取
        self.is_reading = False
    
    def handle_serial_lost(self):
        """串口异常断开（拔线/驱动异常）时同步界面状态"""
        self.is_reading = False
        self.serial_conn = None
        self.current_port = None
        try:
            self.connect_btn.config(text="连接")
        except tk.TclError:
            return
        self.app.log_message("error", "串口连接已中断，请检查设备后重新连接")
    
    def detect_boot_mode(self, line):
        """从启动日志中识别启动模式（兼容 ESP32/S2/S3/C2/C3/C6 等芯片）"""
        lower = line.lower()
        
        # 固件/分区表头部损坏（通常在 boot: 日志之后单独一行打印）
        if "invalid header" in lower:
            self.boot_mode.set("正常启动(固件损坏)")
            return
        
        # ROM引导器等待下载（进入下载模式）
        if "waiting for download" in lower:
            self.boot_mode.set("下载模式")
            return
        
        # 通用匹配 boot:0xNN (MODE_NAME)，不同芯片的启动码不同（ESP32为0x13，S3为0x8等）
        match = re.search(r"boot:\s*0x[0-9a-f]+\s*\(([^)]*)\)", lower)
        if not match:
            return
        
        mode_name = match.group(1)
        if "download" in mode_name:
            self.boot_mode.set("下载模式")
        elif "flash_boot" in mode_name or "mem_boot" in mode_name:
            self.boot_mode.set("正常启动")
        else:
            self.boot_mode.set(f"正常启动 ({mode_name})")
    
    def send_data(self):
        """发送数据"""
        if not self.serial_conn or not self.serial_conn.is_open:
            messagebox.showwarning("警告", "请先连接串口")
            return
        
        data = self.send_entry.get()
        if not data:
            return
        
        try:
            if self.hex_send_var.get():
                payload = bytes.fromhex(data.replace(" ", "").replace(",", ""))
            else:
                payload = data.encode('utf-8')
                if self.append_newline_var.get():
                    payload += b"\r\n"
        except ValueError:
            messagebox.showwarning("警告", "HEX格式无效，请输入十六进制数据，如 01 A2 FF")
            return
        
        try:
            self.serial_conn.write(payload)
            self.append_terminal("send", payload)
            self.send_entry.delete(0, tk.END)
        except Exception as e:
            messagebox.showerror("错误", f"发送失败: {str(e)}")
    
    def reset_device_info(self):
        """清空上一次读取的设备信息"""
        for var in (
            self.device_model, self.cpu_info, self.chip_revision, self.mac_address, self.bt_address,
            self.flash_size, self.crystal_info, self.features_info,
            self.wifi_info, self.bt_info, self.esptool_version, self.boot_mode,
        ):
            var.set("--")
        self.update_usb_vid()
    
    def read_chip_info(self):
        """读取芯片信息"""
        if not self.get_target_port():
            messagebox.showwarning("警告", "请先选择串口端口")
            return
        
        # 已有esptool命令在跑时不要断开串口
        if self.app.esptool_manager.is_busy():
            self.app.esptool_manager.warn_command_busy("读取芯片信息")
            return
        
        # 清除上一次读取的设备数据
        self.reset_device_info()
        
        # 放到后台线程执行，避免esptool阻塞界面；完成后自动重连串口
        threading.Thread(target=self.app.esptool_manager.read_chip_info_thread, daemon=True).start()
    
    def calculate_bt_address(self, mac_addr):
        """计算蓝牙地址（ESP32蓝牙地址通常是MAC+1）"""
        try:
            parts = mac_addr.split(":")
            if len(parts) != 6:
                return None
            bytes_list = [int(part, 16) for part in parts]
            bytes_list[-1] = (bytes_list[-1] + 1) % 256
            return ":".join(f"{byte:02X}" for byte in bytes_list)
        except (ValueError, IndexError):
            return None
    
    def start_usb_detection(self):
        """启动USB设备检测"""
        self.refresh_ports()
        # 先记录当前已有端口，避免启动时把已连接的设备误报为“新设备”
        self.last_ports = [p.device for p in serial.tools.list_ports.comports()
                           if self._is_esp_port(p)]
        threading.Thread(target=self.check_usb_devices, daemon=True).start()
    
    def check_usb_devices(self):
        """检查USB设备变化（仅识别ESP设备）"""
        while self._usb_detect_running:
            try:
                time.sleep(1)
                if not self._usb_detect_running:
                    break
                ports = [p for p in serial.tools.list_ports.comports() if self._is_esp_port(p)]
                current_ports = [p.device for p in ports]
                
                added = set(current_ports) - set(self.last_ports)
                removed = set(self.last_ports) - set(current_ports)
                
                if added:
                    self.root.after(0, lambda p=added: self.on_device_added(p))
                
                if removed:
                    self.root.after(0, lambda p=removed: self.on_device_removed(p))
                
                self.last_ports = current_ports
                
            except Exception:
                # 端口枚举偶尔会抛异常（设备正在插拔），忽略后继续轮询
                pass

    def shutdown(self):
        """关闭窗口前释放串口并停止后台轮询线程"""
        self._usb_detect_running = False
        self.is_reading = False
        if self.serial_conn:
            try:
                self.serial_conn.close()
            except (serial.SerialException, OSError):
                pass
            self.serial_conn = None
    
    def on_device_added(self, ports):
        """设备添加回调"""
        for port in ports:
            self.app.log_message("system", f"检测到新设备: {port}")
        
        self.refresh_ports()
        
        if not self.serial_conn or not self.serial_conn.is_open:
            if ports:
                first_device = list(ports)[0]
                for label, device in self.port_display_map.items():
                    if device == first_device:
                        self.port_var.set(label)
                        self.update_usb_vid()
                        break
    
    def on_device_removed(self, ports):
        """设备移除回调"""
        for port in ports:
            self.app.log_message("system", f"设备已断开: {port}")
        
        self.refresh_ports()
        
        if self.current_port and self.current_port in ports:
            if self.serial_conn:
                self.disconnect()
        
        current_device = self.port_display_map.get(self.port_var.get())
        if self.port_var.get() and not current_device:
            self.port_var.set("")
        self.update_usb_vid()
