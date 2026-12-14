# 船舶运动与空间加速度场计算独立应用 (ShipMotion)

基于 FastAPI + 现代纯白扁平化 UI 构建的船舶运动与空间三维加速度场独立微服务系统，纯正遵循 DNV-RU-SHIP 规范，可独立部署作为企业门户的计算应用子系统，也可无缝嵌入门户 Iframe。

---

## 📌 规范与功能依据

- **依据规范**：DNV-RU-SHIP Pt.3 Ch.4 Sec.3
- **计算功能**：
  1. **空间任意位置点 $(x, y, z)$ 运动与加速度计算**：
     - 重心加速度分量：平荡 $a_{surge}$、横荡 $a_{sway}$、垂荡 $a_{heave}$、横摇 $a_{roll}$、纵摇 $a_{pitch}$；
     - 固有运动周期与特征角位移：横摇周期 $T_\theta$、横摇角 $\theta$、纵摇周期 $T_\phi$、纵摇角 $\phi$。
  2. **DNV 6 大动态极值工况组合包络表 (DNV Pt.3 Ch.4 Sec.3 [3.3.4] Table 1)**：
     - 纵向加速度包络 $a_{x,env}$；
     - 横向加速度包络 $a_{y,env}$；
     - 垂向加速度包络 $a_{z,env}$。
  3. **工况类型适配**：支持极限载荷工况 ($f_{ps}=1.0$) 与疲劳评估工况 ($f_{ps}=0.5$)。
  4. **Excel 批量计算与导入导出**：提供标准模板下载、批量上传计算与结果回写导出。

---

## 🚀 独立运行指南

### 1. 安装依赖
```bash
pip install -r requirements.txt
```

### 2. 启动服务 (默认端口 8019)
```bash
python run.py
```
若需自定义端口或前缀：
```bash
python run.py --port 8019 --root-path /ship_motion
```

### 3. 访问入口
- 交互界面：`http://localhost:8019/`
- API 文档：`http://localhost:8019/docs`
