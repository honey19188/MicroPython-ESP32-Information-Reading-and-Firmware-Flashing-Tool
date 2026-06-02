# MicroPython-ESP32-Information-Reading-and-Firmware-Flashing-Tool
MicroPython版ESP32信息读取和固件烧录工具
MicroPython-ESP32-Information-Reading-and-Firmware-Flashing-Tool
MicroPython版ESP32信息读取和固件烧录工具
概述
这是一款基于Python Tkinter开发的图形化工具，用于管理ESP32系列开发板的串口通信和固件烧录。该工具集成了esptool功能，支持自动检测USB设备、读取芯片信息、下载和刷写MicroPython固件等功能。
功能特性
串口配置
自动检测USB串口设备
支持多种串口参数配置（波特率、数据位、停止位、校验位）
实时串口数据收发
自动重连功能
设备信息读取
设备型号识别
处理器类型显示（Xtensa/RISC-V）
MAC地址和蓝牙地址显示
Flash大小检测
晶振频率信息
功能特性（WiFi、蓝牙）
MicroPython固件管理
支持多种芯片型号：ESP32、ESP32-S2、ESP32-S3、ESP32-C2、ESP32-C3、ESP32-C5、ESP32-C6、ESP32-P4、ESP8266
自动下载最新版MicroPython固件
支持指定历史版本下载
本地固件文件选择
固件刷写
一键刷入MicroPython固件
擦除Flash功能
自定义固件刷写
刷写地址和波特率配置
固件校验功能
技术架构
```
┌─────────────────────────────────────────────────────────┐
│                    main.py (主程序入口)                  │
├─────────────────────────────────────────────────────────┤
│  ┌──────────────────┐  ┌──────────────────┐             │
│  │  SerialManager   │  │  ESPToolManager  │             │
│  │  (串口管理器)    │  │  (固件刷写管理)  │               │
│  └────────┬─────────┘  └────────┬─────────┘             │
│           │                     │                       │
│           └──────────┬──────────┘                       │
│                      ▼                                  │
│           ┌──────────────────┐                          │
│           │ FirmwareManager  │                          │
│           │   (固件管理器)    │                          │
│           └──────────────────┘                          │
└─────────────────────────────────────────────────────────┘
```
文件结构
文件	功能描述
`main.py`	主程序入口，创建GUI界面
`serial_manager.py`	串口管理模块，处理串口连接和通信
`esptool_manager.py`	esptool命令封装，处理固件刷写
`firmware_manager.py`	固件下载和管理模块
运行方式
方式一：双击运行
直接双击 `运行.bat` 文件启动工具
方式二：命令行运行
```bash
python main.py
```
使用说明
1. 连接设备
将ESP32开发板通过USB连接到电脑
工具会自动检测串口设备
在"串口配置"标签页中选择正确的端口
点击"连接"按钮建立串口连接
2. 读取芯片信息
连接串口后，点击"读取芯片信息"按钮
工具会使用esptool读取设备信息并显示
3. 刷写MicroPython固件
在"固件操作"标签页中选择芯片型号
选择固件版本（推荐使用latest）
点击"下载MicroPython"按钮下载固件
点击"刷入MicroPython"按钮完成刷写
4. 刷写自定义固件
在"自定义固件"区域点击"浏览..."选择固件文件
设置刷写地址（默认0x10000）
设置刷写波特率（推荐921600）
点击"刷写固件"按钮
支持的芯片型号
芯片型号	架构	支持状态
ESP32	Xtensa Dual Core	✓
ESP32-S2	Xtensa	✓
ESP32-S3	Xtensa	✓
ESP32-C2	RISC-V	✓
ESP32-C3	RISC-V	✓
ESP32-C5	RISC-V	✓
ESP32-C6	RISC-V	✓
ESP32-P4	RISC-V	✓
ESP8266	Xtensa	✓
系统要求
Windows 10/11
Python 3.8+
已安装依赖库：pyserial、esptool、beautifulsoup4
版本历史
V1.0 (2024)
初始版本发布
支持串口通信和设备检测
支持芯片信息读取
支持MicroPython固件下载和刷写
支持自定义固件刷写
许可证
MIT License
注意事项
刷写固件前请确保设备已进入下载模式
擦除Flash会清除所有数据，请谨慎操作
建议使用高质量USB数据线以保证稳定通信
刷写过程中请勿断开设备连接
