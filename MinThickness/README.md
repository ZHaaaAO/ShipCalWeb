# 规范最小构件厚度与屈曲校核独立应用 (MinThickness)

基于 FastAPI + 现代纯白扁平化 UI 构建的规范最小构件厚度与屈曲校核模块，可独立部署作为企业门户的微服务子系统，也可无缝嵌入门户 Iframe。

---

## 📌 规范与功能依据

- **依据规范**：DNV-RU-SHIP Pt.3 Ch.6 Sec.3 / Sec.4 & Pt.3 Ch.10 Sec.4
- **计算功能**：
  1. **板格最小厚度校核 (Plating)**：外壳板、内壳板、平台板、槽形壁板、水密舱壁等各类区域最小净厚度及腐蚀余量校核。
  2. **主要支撑构件最小厚度校核 (PSM Web/Flange)**：腹板高度、厚度下限、翼缘厚度、宽厚比及有效尺寸校核。
  3. **纵骨/骨材最小厚度校核 (Stiffener Web/Flange)**：扁钢、球扁钢、角钢、T型材骨材腹板厚度、翼缘厚度、局部稳定性及净尺寸计算。
  4. **Excel 批量计算与导入导出**：提供标准模板下载、批量计算与报表导出。

---

## 🚀 独立运行指南

### 1. 安装依赖
```bash
pip install -r requirements.txt
```

### 2. 启动服务 (默认端口 8015)
```bash
python run.py
```
若需自定义端口或前缀：
```bash
python run.py --port 8015 --root-path /min_thickness
```

### 3. 访问入口
- 交互界面：`http://localhost:8015/`
- API 文档：`http://localhost:8015/docs`
