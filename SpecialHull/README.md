# 专项船体结构校核独立应用 (SpecialHull)

基于 FastAPI + 现代纯白扁平化 UI 构建的 DNV 专项船体结构校核独立应用，涵盖 8 大特殊构件，可独立部署作为企业门户的微服务子系统，也可无缝嵌入门户 Iframe。

---

## 📌 规范与功能依据

- **依据规范**：DNV-RU-SHIP Pt.3 Ch.10 Sec.6 Special Hull Structures
- **计算功能**：
  1. **首柱与制荡隔板 (Stem & Breasthook)**：板焊首柱净板厚、首导板截面面积、首尖舱水平制荡隔板板厚。
  2. **螺旋桨柱与轴包 (Propeller Post & Shaft Boss)**：螺旋桨轴套/轴包净板厚、舵托剖面模数 $Z_x$。
  3. **海底门箱 (Sea Chest)**：吹通与水下开启设计压强、箱壁板格净/毛厚度、扶强材抗弯模数。
  4. **侧推器筒体 (Thruster Tunnel)**：筒体受载净/毛板厚、与外板相交开孔最小圆角过渡半径。
  5. **机械设备基座 (Machinery Foundation)**：主机基座面板毛厚度、基座下方双层底内底板加强板厚。
  6. **箱式冷却器 (Box Cooler)**：冷却器围井分隔板、底封板净/毛板厚度。
  7. **靠泊撞击校核 (Berthing Impact)**：靠泊水线带舷侧外板在防冲撞载荷下的最低厚度。
  8. **首部防浪墙/破浪板 (Wave Breaker)**：甲板绿色海水冲击压强、防浪墙板厚及扶强材模数。
  9. **Excel 批量计算与导入导出**：多 Sheet 统一模板下载与批量回写导出。

---

## 🚀 独立运行指南

### 1. 安装依赖
```bash
pip install -r requirements.txt
```

### 2. 启动服务 (默认端口 8018)
```bash
python run.py
```
若需自定义端口或前缀：
```bash
python run.py --port 8018 --root-path /special_hull
```

### 3. 访问入口
- 交互界面：`http://localhost:8018/`
- API 文档：`http://localhost:8018/docs`
