# 船舶结构计算微服务 - 企业门户 (图1) 快速挂载集成指南

本文档指导如何将已完成的 10 个独立计算应用挂载至企业综合门户系统（参考图 1 界面）。

---

## 一、 门户菜单与微服务端口映射表 (全量 10 大应用)

在企业门户后台的 **「菜单管理」** 或 **「应用中心」** 中，在 `应用 -> 计算应用 -> 结构计算应用` 节点下依次添加以下应用菜单项：

| 序号 | 门户菜单名称 (图1呈现) | 对应独立目录 | 默认专属端口 | 门户后台配置链接 (直接端口模式) | 反向代理路径 (Nginx子路径模式) |
| :---: | :--- | :--- | :---: | :--- | :--- |
| **0** | **车辆甲板优化** | `Wheeldeck/` | **8010** | `http://<服务器IP>:8010/` | `http://portal.company.com/apps/wheeldeck/` |
| **1** | **艏部冲击校核** | `BowImpact/` | **8011** | `http://<服务器IP>:8011/` | `http://portal.company.com/apps/bow_impact/` |
| **2** | **底部砰击校核** | `BottomSlamming/` | **8012** | `http://<服务器IP>:8012/` | `http://portal.company.com/apps/bottom_slamming/` |
| **3** | **艉部砰击校核** | `SternSlamming/` | **8013** | `http://<服务器IP>:8013/` | `http://portal.company.com/apps/stern_slamming/` |
| **4** | **液舱晃荡校核** | `SloshingLoads/` | **8014** | `http://<服务器IP>:8014/` | `http://portal.company.com/apps/sloshing/` |
| **5** | **规范最小板厚校核** | `MinThickness/` | **8015** | `http://<服务器IP>:8015/` | `http://portal.company.com/apps/min_thickness/` |
| **6** | **肘板设计与截面力学** | `BracketDesign/` | **8016** | `http://<服务器IP>:8016/` | `http://portal.company.com/apps/bracket_design/` |
| **7** | **船体结构焊接校核** | `WeldingCheck/` | **8017** | `http://<服务器IP>:8017/` | `http://portal.company.com/apps/welding_check/` |
| **8** | **专项船体结构校核** | `SpecialHull/` | **8018** | `http://<服务器IP>:8018/` | `http://portal.company.com/apps/special_hull/` |
| **9** | **船舶运动与空间加速度** | `ShipMotion/` | **8019** | `http://<服务器IP>:8019/` | `http://portal.company.com/apps/ship_motion/` |

---

## 二、 服务端一键启动与维护

### 1. 一键全量启动所有服务 (推荐)
在根目录下双击运行：
```cmd
start_all_apps.bat
```
或在终端执行：
```bash
python start_all_apps.py
```
控制台将并发启动 8010 ~ 8019 上的全部 10 个独立微服务，并实时输出各服务访问链接与监控状态。

### 2. 单个服务单独启动与调试
若仅需更新或单独重启某一个模块（例如艏部冲击）：
```bash
cd BowImpact
python run.py --port 8011
```

### 3. 一键优雅停止服务
在根目录下双击运行：
```cmd
stop_all_apps.bat
```

---

## 三、 企业门户（工作台 iframe）嵌入特性说明

所有模块均已预置企业级门户集成适配：
1. **允许外层 iframe 嵌套**：
   服务端内置 `PortalIframeMiddleware`，自动设置 `X-Frame-Options: ALLOWALL` 并解开 CSP 限制，彻底杜绝浏览器 iframe 白屏问题。
2. **免配置反向代理**：
   前端网络层采用自适应动态相对路径推导（`window.location.pathname`），无论是直接通过 `<IP>:801X` 访问，还是通过 Nginx 反向代理挂载在 `/apps/xxx/` 下，页面静态资源与 API 请求均 100% 自动对齐。
3. **无内层滚动条冲突**：
   页面严格适配工作台视口，分栏内部独立平滑滚动。
4. **Excel 批量计算与导入导出**：
   每个独立应用均提供标准 Excel 模板下载、批量上传解析计算并回写下载。

---

## 四、 Nginx 统一反向代理配置参考 (可选企业网关部署)

若企业门户需要使用统一的域名和单端口（如 80 或 443），可直接将以下配置加入 Nginx `server` 块中：

```nginx
server {
    listen 80;
    server_name portal.company.com;

    # 1. 车辆甲板优化
    location /apps/wheeldeck/ {
        proxy_pass http://127.0.0.1:8010/;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    }

    # 2. 艏部冲击校核
    location /apps/bow_impact/ {
        proxy_pass http://127.0.0.1:8011/;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }

    # 3. 底部砰击校核
    location /apps/bottom_slamming/ {
        proxy_pass http://127.0.0.1:8012/;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }

    # 4. 艉部砰击校核
    location /apps/stern_slamming/ {
        proxy_pass http://127.0.0.1:8013/;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }

    # 5. 液舱晃荡校核
    location /apps/sloshing/ {
        proxy_pass http://127.0.0.1:8014/;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }

    # 6. 规范最小板厚校核
    location /apps/min_thickness/ {
        proxy_pass http://127.0.0.1:8015/;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }

    # 7. 肘板设计与截面力学
    location /apps/bracket_design/ {
        proxy_pass http://127.0.0.1:8016/;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }

    # 8. 船体结构焊接校核
    location /apps/welding_check/ {
        proxy_pass http://127.0.0.1:8017/;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }

    # 9. 专项船体结构校核
    location /apps/special_hull/ {
        proxy_pass http://127.0.0.1:8018/;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }

    # 10. 船舶运动与空间加速度
    location /apps/ship_motion/ {
        proxy_pass http://127.0.0.1:8019/;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }
}
```
