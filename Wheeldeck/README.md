# Wheeldeck - 车辆甲板车轮载荷与构件寻优系统 (Web 版)

基于 **FastAPI + 现代化纯白扁平前端** 的前后端分离架构，专为 **DNV-RU-SHIP Pt.3 Ch.10 Sec.5 车辆与车轮载荷甲板规范计算与骨材寻优** 设计。

---

## 🌟 核心功能特色

1. **遗传算法多甲板全局寻优 (GA Optimization)**：
   * 自动遍历骨材跨长 $l$、间距 $b$ 与标准球扁钢型钢库（HP Bulb Flats）。
   * 智能包络同甲板多车轮载荷工况，自动扣除板厚与型钢腐蚀余量（$t_{c,plate}$ 与 $t_{c,stiff}$），输出最小综合结构重量（毛重）方案。
   * 实时流式迭代进度反馈（当前代数、评估进度与当前最优总重）。
2. **自定义截面规范校核 (Manual Check)**：
   * 工程师可自由指定任意骨材跨距、间距、实际毛板厚及球扁钢规格。
   * 毫秒级返回垂直方向、平行方向与综合包络要求下的净模数 $Z_{act}$ 与净板厚 $t_{net}$ 合规判定，并输出完整规范校核书。
3. **数据导入与导出持久化（无需每次重复输入）**：
   * **方案数据 JSON 导出与导入**：一键导出包含全部输入尺寸、应力材质系数与各甲板载荷表格的 `.json` 方案文件，任何时候一键载入恢复。
   * **离线自动保存**：浏览器端支持 `localStorage` 实时自动暂存，刷新页面或重启浏览器不丢数据。
   * **Excel / CSV 载荷表批量导入**：支持直接上传 `.xlsx` 或 `.csv` 车轮载荷清单。
   * **Excel 计算报告一键导出**：一键生成包含「各甲板最终包络选型」和「各工况详细尺寸计算」双工作表的标准专业 `.xlsx` 计算书。
4. **高适应性网络与门户部署预留**：
   * 纯白现代扁平视觉设计（`#ffffff` 底色，微边框 `#e2e8f0`，统一微软雅黑字体）。
   * 前端使用自适应相对路径，无需修改任何前端代码即可在 **本机**、**局域网（LAN）** 以及 **公司门户反向代理子路径（如 `/wheeldeck/`）** 下无缝运行。

---

## 🚀 快速启动指南

### 1. 环境依赖安装
进入项目根目录或 `Wheeldeck` 目录：
```bash
cd Wheeldeck
pip install -r requirements.txt
```

### 2. 本地与局域网一键启动
在 `Wheeldeck` 目录下执行启动命令：
```bash
python run.py --host 0.0.0.0 --port 8000
```
启动后终端将显示访问链接：
* **本机访问**：[http://localhost:8000/](http://localhost:8000/)
* **局域网访问**：`http://<您的局域网IP>:8000/`（局域网内其他同事直接输入即可访问）
* **Swagger 接口文档**：[http://localhost:8000/docs](http://localhost:8000/docs)

---

## 🏢 企业门户与反向代理部署指南 (Portal Deployment)

系统原生支持反向代理与子路径挂载。当申请到服务器端口或上传至公司门户（例如在统一网关以 `/wheeldeck` 作为子路径）时，**无需修改前端与业务代码**，仅需按以下步骤配置：

### 方式 A：通过命令行参数指定反向代理前缀
```bash
python run.py --host 0.0.0.0 --port 8000 --root-path /wheeldeck
```

### 方式 B：通过环境变量指定
```bash
export WHEELDECK_ROOT_PATH="/wheeldeck"
python run.py --port 8000
```

### Nginx 反向代理配置参考示例
在公司门户的 Nginx 配置文件中加入：
```nginx
location /wheeldeck/ {
    proxy_pass http://127.0.0.1:8000/;
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_set_header X-Forwarded-Prefix /wheeldeck;
}
```
配置完成后，员工访问 `https://portal.company.com/wheeldeck/` 即可直接使用完整系统。

---

## 📁 目录架构说明

```
Wheeldeck/
├── core/                         # 规范核心计算库 (纯 Python + NumPy)
│   ├── __init__.py
│   └── wheel_loading_rules.py    # DNV-RU-SHIP Pt.3 Ch.10 Sec.5 计算与 GA 核心
├── backend/                      # FastAPI 服务端
│   ├── __init__.py
│   ├── app.py                   # FastAPI 应用实例、CORS 与静态文件挂载
│   ├── models.py                # Pydantic 输入输出与数据交互数据模型
│   ├── service.py               # 业务逻辑编排、GA 异步任务与 Excel 导出服务
│   └── routers/
│       ├── calculate.py         # 校核与寻优计算 API
│       ├── profiles.py          # 方案导出/导入与 Excel 载荷上传 API
│       └── export_excel.py      # Excel 报告流式下载 API
├── frontend/                     # 前端静态资源 (解耦可独立部署)
│   ├── index.html               # 纯白扁平响应式单页面
│   ├── css/
│   │   └── style.css            # 现代 UI 样式系统
│   └── js/
│       ├── api.js               # 动态自适应 API 通信客户端
│       └── app.js               # 前端交互、实时进度轮询与状态管理
├── run.py                       # 一键 Web 服务启动器
├── requirements.txt             # 独立运行依赖清单
└── README.md                    # 说明文档
```

