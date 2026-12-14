# 肘板设计与截面力学校核独立应用 (BracketDesign)

基于 FastAPI + 现代纯白扁平化 UI 构建的骨材端部肘板设计、现有校核、防倾肘板与截面力学计算模块，可独立部署作为企业门户的微服务子系统，也可无缝嵌入门户 Iframe。

---

## 📌 规范与功能依据

- **依据规范**：DNV-RU-SHIP Pt.3 Ch.3 Sec.6 & Sec.7、Pt.3 Ch.10 Sec.5
- **计算功能**：
  1. **端部肘板推荐设计 (End Bracket Design)**：基于骨材腹板高度、剖面模数与位置要求，推荐最优臂长、净板厚、毛板厚及自由边加强折边建议。
  2. **现有肘板校核 (Bracket Check)**：校核既有设计图纸肘板臂长与板厚合规性，输出应力利用率与安全裕量。
  3. **防倾肘板设计 (Tripping Bracket)**：依据主干构件翼板宽度与形式，计算允许最大间距、厚度下限及背肘板要求。
  4. **组合截面力学特性 (Section Properties)**：计算扁钢、球扁钢、角钢、T型材骨材与附连带板的组合中性轴 $z_{NA}$、惯性矩 $I_y$ 与截面模数 $W_y$。
  5. **Excel 批量计算与导入导出**：支持 4 类子功能的统一批量模板与结果回写。

---

## 🚀 独立运行指南

### 1. 安装依赖
```bash
pip install -r requirements.txt
```

### 2. 启动服务 (默认端口 8016)
```bash
python run.py
```
若需自定义端口或前缀：
```bash
python run.py --port 8016 --root-path /bracket_design
```

### 3. 访问入口
- 交互界面：`http://localhost:8016/`
- API 文档：`http://localhost:8016/docs`
