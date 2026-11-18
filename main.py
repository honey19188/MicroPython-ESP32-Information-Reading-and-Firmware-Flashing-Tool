"""
MicroPython版ESP32信息读取和固件烧录工具 - 主程序入口
"""
import sys
import traceback
from datetime import datetime

import tkinter as tk
from tkinter import ttk, messagebox, filedialog

from serial_manager import SerialManager
from esptool_manager import ESPToolManager
from firmware_manager import FirmwareManager


def enable_high_dpi():
    """Windows 高DPI适配，避免界面发虚"""
    if sys.platform != "win32":
        return
    try:
        from ctypes import windll
        windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass


class MicroPythonESPTool:
    def __init__(self, root):
        self.root = root
        self.root.title("MicroPython版ESP32信息读取和固件烧录工具")
        self.root.geometry("1100x820")
        self.root.minsize(980, 700)
        self.root.report_callback_exception = self.report_callback_exception
        self._apply_theme()
        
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
        
        # 关闭窗口时释放串口
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
    
    def _apply_theme(self):
        """优先使用系统原生主题，界面更贴近 Windows 风格"""
        style = ttk.Style(self.root)
        if "vista" in style.theme_names():
            style.theme_use("vista")
    
    def create_widgets(self):
        notebook = ttk.Notebook(self.root)
        notebook.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        self.serial_manager.create_serial_tab(notebook)
        self.esptool_manager.create_flash_tab(notebook)
        self.create_log_tab(notebook)
    
    def create_log_tab(self, notebook):
        frame = ttk.Frame(notebook)
        notebook.add(frame, text="通信日志")
        
        btn_frame = ttk.Frame(frame)
        btn_frame.pack(side=tk.BOTTOM, fill=tk.X, padx=5, pady=5)
        ttk.Button(btn_frame, text="保存终端内容", command=self.save_log).pack(side=tk.RIGHT, padx=5)
        
        # 串口终端（串口数据、esptool输出、系统消息统一显示在这里）
        self.serial_manager.create_terminal_area(frame)
    
    def get_terminal_text(self):
        """获取终端文本控件"""
        return getattr(self.serial_manager, "term_text", None)
    
    def save_log(self):
        """保存终端内容到文件"""
        term_text = self.get_terminal_text()
        content = term_text.get(1.0, tk.END).strip() if term_text else ""
        if not content:
            messagebox.showinfo("提示", "终端内容为空")
            return
        
        path = filedialog.asksaveasfilename(
            title="保存终端内容",
            defaultextension=".txt",
            filetypes=[("文本文件", "*.txt"), ("所有文件", "*.*")]
        )
        if not path:
            return
        
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(content)
            messagebox.showinfo("成功", f"已保存到:\n{path}")
        except OSError as e:
            messagebox.showerror("错误", f"保存失败: {str(e)}")
    
    def log_message(self, msg_type, message):
        """输出一条消息到串口终端"""
        term_text = self.get_terminal_text()
        if term_text is None:
            return
        
        # 统一在GUI线程写入，避免后台线程直接操作控件
        self.root.after(0, lambda: self.serial_manager.append_terminal(msg_type, message))
    
    def report_callback_exception(self, exc, value, tb):
        """捕获界面回调中的未处理异常，写入终端而不是直接闪退"""
        detail = "".join(traceback.format_exception(exc, value, tb))
        print(detail)
        self.log_message("error", f"界面异常: {value}")
    
    def get_timestamp(self):
        """获取时间戳"""
        return datetime.now().strftime("%H:%M:%S")
    
    def on_close(self):
        """关闭窗口前释放串口资源"""
        try:
            self.serial_manager.shutdown()
        finally:
            self.root.destroy()
    
    def run(self):
        self.root.mainloop()

if __name__ == "__main__":
    enable_high_dpi()
    root = tk.Tk()
    app = MicroPythonESPTool(root)
    app.run()
