# 船舶规范计算工具箱 (Ship Rules Calculator Toolkit)

本项目是从 `Min_thickness_cal` 中独立提取的**专业船舶结构规范计算与合规校核工具**。
专注于纯规范数学公式（DNV-RU-SHIP、ABS Rules 等）的高性能计算、桌面端可视化交互与一键可执行文件打包。

---

## 一、 项目特性

1. **零多余负担**：彻底剔除有限元 COM 依赖与复杂动力学网格模块，专注于 DNV 与 ABS 规范计算，轻量快捷。
2. **三位一体使用形态**：
   - **桌面客户端 (GUI)**：现代深色/浅色自适应界面，包含三级树导航结构（支持 8 个专项船体结构子项与 5 个焊接子项）。
   - **纯 Python SDK / 算法库**：支持在其他 Python 工程中 `import core.engine.ShipCalcEngine`，无头运行并获取精准数据。
   - **交互式命令行 (CLI)**：提供终端交互式参数输入与即时校核。
3. **一键自动打包**：提供开箱即用的 `build_exe.py`，一键编译生成 `ShipRulesCalculator.exe`。

---

## 二、 目录结构

```text
ShipCalcTools/
├── core/                         # 【纯核心算法库】零 GUI 依赖，支持无头后台调用
│   ├── engine/                   # 综合规范计算门面 (ShipCalcEngine)
│   ├── rules/                    # 规范公式库 (DNV-RU-SHIP 各章节、ABS Rules)
│   ├── models/                   # 强类型数据模型
│   ├── registry/                 # 规范元数据注册表
│   └── assets.py                 # 资源定位器
├── apps/                         # 【应用形态层】
│   └── desktop_gui/              # CustomTkinter 桌面端界面与多级导航树
├── assets/                       # 【计算资产】
│   ├── templates/                # 标准计算模板 (如 tank bhd.xlsx)
│   └── images/                   # 规范示意图与应用图标
├── Ship_Calc_main.py             # 桌面 GUI 快捷启动入口
├── main.py                       # 桌面 GUI 默认启动入口
├── quick_demo.py                 # Python SDK 快速调用范例脚本
├── run_cli.py                    # 终端交互式命令行计算工具
├── build_exe.py                  # PyInstaller 一键打包脚本
└── requirements.txt              # 轻量依赖清单
```

---

## 三、 运行与使用方法

### 1. 启动桌面端 GUI
```powershell
python main.py
# 或
python Ship_Calc_main.py
```

### 2. 运行 Python SDK 示例
```powershell
python quick_demo.py
```

### 3. 运行交互式命令行 (CLI)
```powershell
python run_cli.py
```

---

## 四、 一键打包生成 .exe 程序

本工程自带专用的自动化打包脚本 `build_exe.py`：

```powershell
# 1. 默认独立文件夹模式 (推荐，秒级极速启动且极其稳定)
python build_exe.py

# 2. 单文件便携模式 (生成单个 .exe)
python build_exe.py --onefile

# 3. 调试模式 (保留控制台黑框查看日志)
python build_exe.py --console

# 4. 彻底清理旧编译缓存并重新打包
python build_exe.py --clean-all
```

编译完成后，可执行文件将生成在 `dist/ShipRulesCalculator/ShipRulesCalculator.exe`，双击即可直接在没有安装 Python 的 Windows 电脑上运行。

