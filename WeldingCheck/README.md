# 船体结构焊接设计与校核独立应用 (WeldingCheck)

基于 FastAPI + 现代纯白扁平化 UI 构建的船体结构焊接尺寸、相交焊缝、截面应力直接计算与形式决策系统，可独立部署作为企业门户的微服务子系统，也可无缝嵌入门户 Iframe。

---

## 📌 规范与功能依据

- **依据规范**：DNV-RU-SHIP Pt.3 Ch.13 Welding & Joint Details
- **计算与呈现能力**：
  1. **常规角焊缝尺寸校核 (General Fillet Welds)**：依据 DNV Pt.3 Ch.13 Sec.1 [2.5] 计算焊脚 $t_{leg}$ 与焊喉 $t_{throat}$，支持断续焊折减与深熔焊优惠。
  2. **骨材与 PSM 相交连接焊缝 (Stiffener-PSM Connection)**：依据 DNV Pt.3 Ch.3 Sec.7 [1.2] 计算骨材腹板、补板（Collar plate）焊脚及剪切传递承载能力。
  3. **焊缝截面应力直接计算 (Direct Calculation & Equivalent Stress)**：依据 Pt.3 Ch.13 Sec.1 [2.6] 验算焊喉截面正应力 $\sigma_{\perp}$、剪应力 $\tau_{\perp}, \tau_{\parallel}$ 及等效应力 $\sigma_{eq}$。
  4. **专项构件与节点构造焊 (Special Details)**：板厚过渡削斜比 (1:3/1:4)、搭接角焊缝重叠宽、垫板及舭龙骨构造要求。
  5. **焊缝形式与熔透等级决策 (Joint Decision)**：针对主机基座、舵叶等重点结构智能推荐焊缝形式与坡口钝边要求。
  6. **专业规范计算书与 Word 导出**：即开即算，Markdown + LaTeX 公式详细推导，关键参数高亮突出，支持一键流式导出专业 Word (.docx) 和 Markdown (.md) 计算书。
  7. **Excel 批量计算与转置矩阵对比**：多 Sheet 统一模板下载、文件解析回写导出，以及转置矩阵并排比对。

---

## 🚀 独立运行指南

### 1. 安装依赖
```bash
pip install -r requirements.txt
```

### 2. 启动服务 (默认端口 8017)
```bash
python run.py
```
若需自定义端口或前缀：
```bash
python run.py --port 8017 --root-path /welding_check
```

### 3. 访问入口
- 交互界面：`http://localhost:8017/`
- API 文档：`http://localhost:8017/docs`
