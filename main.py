"""
MicroPython版ESP32信息读取和固件烧录工具 - 主程序入口
"""
import tkinter as tk
from tkinter import ttk, messagebox
import threading
from serial_manager import SerialManager
from esptool_manager import ESPToolManager
from firmware_manager import FirmwareManager

class MicroPythonESPTool:
    def __init__(self, root):
        self.root = root
        self.root.title("MicroPython版ESP32信息读取和固件烧录工具")
        
        # 初始化管理器
        self.serial_manager = SerialManager(self)
        self.esptool_manager = ESPToolManager(self)
        self.firmware_manager = FirmwareManager(self)
        
        # 创建界面
        self.create_widgets()
        
        # 启动USB设备检测
        self.serial_manager.start_usb_detection()
        
        # 扫描固件目录
        self.firmware_manager.scan_firmware_dir()
    
    def create_widgets(self):
        notebook = ttk.Notebook(self.root)
        notebook.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        self.serial_manager.create_serial_tab(notebook)
        self.esptool_manager.create_flash_tab(notebook)
        self.create_log_tab(notebook)
    
    def create_log_tab(self, notebook):
        frame = ttk.Frame(notebook)
        notebook.add(frame, text="通信日志")
        
        self.log_text = tk.Text(frame, wrap=tk.WORD, height=20)
        self.log_text.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        ttk.Button(frame, text="清空日志", command=self.clear_log).pack(side=tk.RIGHT, padx=5, pady=5)
    
    def log_message(self, msg_type, message):
        """添加日志消息"""
        timestamp = self.get_timestamp()
        colors = {
            "send": "#0000FF",
            "receive": "#008800",
            "system": "#888888",
            "error": "#FF0000",
            "success": "#00AA00"
        }
        color = colors.get(msg_type, "#000000")
        
        self.log_text.tag_config(msg_type, foreground=color)
        self.log_text.insert(tk.END, f"[{timestamp}] ", "system")
        self.log_text.insert(tk.END, f"{message}\n", msg_type)
        self.log_text.see(tk.END)
        self.log_text.update()
    
    def get_timestamp(self):
        """获取时间戳"""
        from datetime import datetime
        return datetime.now().strftime("%H:%M:%S")
    
    def clear_log(self):
        """清空日志"""
        self.log_text.delete(1.0, tk.END)
    
    def run(self):
        self.root.mainloop()

if __name__ == "__main__":
    root = tk.Tk()
    app = MicroPythonESPTool(root)
    app.run()
