# 船舶结构规范计算模块 Web 端转写标准与提示词模板 (Module Web Porting Standard & Master Prompt)

> **版本**：v1.2  
> **制定依据**：基于 **艏部冲击 (BowImpact)** 与 **底部砰击 (BottomSlamming)** 从桌面端至 Web 单体的深度重构、数轮力学精度校验与底层计算引擎缺陷修复经验总结提炼  
> **核心使命**：指导智能体与工程师将 `apps/desktop_gui/` 桌面端结构计算模块**快速、高保真、零缺陷、力学严格对齐**地转写为现代 Web 前端与 FastAPI 后端单体系统  

---

## 一、核心重构经验与避坑法则 (Key Principles & Traps)

在两轮深度排查与力学回归测试中，总结出以下必须强制遵守的六大避坑法则：

| 维度 | 常见陷阱 / 易犯错误 (Traps) | 强制执行的标准规范 (Mandatory Standard) |
| :--- | :--- | :--- |
| **型材解析与子串陷阱<br>(Profile Matching)** | 1. `elif "扁钢" in sel_prof`：因 `"球扁钢"` 包含 `"扁钢"`，导致球扁钢被误判为扁钢，计算值锁定为 498.75；<br>2. `elif "t" in sel_lower`：因 `"flat"` 包含字母 `'t'`，导致扁钢被误判为 T 型钢。 | **互斥且严格有序判定**：<br>① 先判球扁钢 (`"球扁" / "bulb" / "hp"`)；<br>② 次判扁钢 (`"扁钢" / "flat"`)；<br>③ 再判 T型钢 (`"t型" / "welded t" / "t-bar"` 或全词匹配 `'t'`)；<br>④ 最后判角钢 (`"角钢" / "angle" / "/l"` 或全词匹配 `'l'`)。 |
| **计算引擎传参陷阱<br>(Engine Swallowing)** | `core/engine/dnv_impact.py` 中函数声明了形参 `(profile_type, b_f, t_f)`，内部却写 `kwargs.get("profile_type")`。形参不会存入 `kwargs`，导致传入值全被吞掉，**T型钢与角钢全退化为默认球扁钢，算出相同数值**。 | **优先消费具名形参**：<br>`cur_p = kwargs.get("profile_type", profile_type)`；<br>`cur_bf = kwargs.get("b_f", b_f if b_f > 0 else None)`；<br>必须打通从前端表单 -> API路由 -> Engine层 -> Rules核心算法的完整传参链路。 |
| **四大型材力学差异<br>(DNV [1.4.1]&[1.4.5])** | 误以为各型材公式相同，或忽略角钢侧扭屈曲折减与偏心项。 | **严格执行 DNV Pt.3 Ch.3 Sec.1 标准**：<br>• **球扁钢**：按 [1.4.1] 转为等效角钢几何；<br>• **T型钢**：对称面板，$\beta=0.5, \gamma=1.0$；<br>• **角钢**：无防倾肘板时计算侧扭屈曲折减 $\beta \le 0.5, \gamma \le 1.0$；倾角 $\varphi_w < 75^\circ$ 时计入面板偏心折减 $-b_{f-ctr}\cos\varphi_w$；<br>• **扁钢**：面板项为 0，纯腹板抗弯。 |
| **动态 UI 栅格冲突<br>(Grid Isolation)** | 桌面端动态显隐 $b_f, t_f$ 时直接覆盖 `row=1, row=2`，将骨材间距 $s$ 和跨距 $l_{bdg}$ 压在下层，导致控件重叠错乱。 | **独立子容器隔离法**：<br>动态控件必须放置于独立的 `flange_frame` 容器内并占用专用行，显示/隐藏仅针对该 Frame 调用 `grid()` / `grid_remove()`，严禁变动主表单中固定项的行坐标。 |
| **规范基准与参数精炼<br>(Scantling Fidelity)** | 1. 盲目暴露规范默认固定常数（如 $f_{bdg}=16.0, f_{shr}=0.70$）；<br>2. 腹板毛厚 $t_w$ 与净厚 $t_{wa}$ 重复出现。 | 1. 固定系数一律由后端赋予标准值，不暴露在界面中；<br>2. 构件尺寸统一只输入**实际净厚度 `tw_act (mm)`**，截面推导直接复用该净厚；<br>3. 骨材间距 $s$、跨长 $l$ 统一标注 $(m)$，截面几何标注 $(mm)$。 |
| **工作区二分布局<br>(Workspace Layout)** | 批量 Excel 卡片随意摆放，挤占计算书展示空间。 | **左右严格二分**：<br>• **左侧列 (`workspace-col-left`)**：输入卡片 1 + 输入卡片 2 + **【📊 Excel 批量校核卡片】强制置于左侧最底部**；<br>• **右侧列 (`workspace-col-right`)**：专用于**【校核结论与计算过程】**（徽章、Markdown书、指标对比表、导出）。 |

---

## 二、艉部砰击 (SternSlamming) 专属转写 Master Prompt (深度定制版)

> **使用说明**：以下内容专为 **艉部砰击载荷与构件校核系统 (SternSlamming)** 深度定制。全面对齐桌面端 `apps/desktop_gui/views/dnv/stern_slamming_ui.py`、规则核心 `core/rules/dnv/stern_slamming_rules.py` 与引擎 `core/engine/dnv_impact.py`，确保**参数无丢失、公式无差错、计算逻辑完全同源**。

```markdown
# 任务：将船舶艉部砰击计算模块 (SternSlamming) 精准转写为现代化 Web 前端与 FastAPI 后端系统

## 1. 核心目标与黄金基准
请基于现有已交付的标准基准模板（BowImpact 与 BottomSlamming），参考桌面端既有源码与 DNV 规范底座，为 **艉部砰击载荷与构件校核系统 (SternSlamming)** 搭建完整的单体 Web 计算系统。
- **UI 与功能基准代码**：`apps/desktop_gui/views/dnv/stern_slamming_ui.py`（参数定义、默认值与输入控件的唯一黄金基准！）
- **计算逻辑与规范公式**：`core/rules/dnv/stern_slamming_rules.py` 与 `core/engine/dnv_impact.py`
- **规范标准依据**：DNV-RU-SHIP Pt.3 Ch.4 Sec.5 [2.2]（艉部砰击设计压力）与 [3]（构件尺寸校核）、Pt.3 Ch.3 Sec.1 [1.4.1]&[1.4.5]（型材塑性剖面模数）、stern_slamming.docx
- **参考架构标准**：`BottomSlamming/`（目录结构、左右二分布局、前后端接口、Markdown/Word 计算书导出完全一致）
- **默认监听端口**：`8014`

---

## 2. 目标工程目录架构
请在 `SternSlamming/` 目录下严格构建如下标准化架构：
SternSlamming/
├── backend/
│   ├── app.py              # FastAPI 应用主入口 (CORS, 静态挂载, 异常处理, 欢迎页重定向)
│   ├── models.py           # Pydantic v2 强类型模型 (四个子功能输入、批量请求模型、计算响应模型)
│   ├── service.py          # 核心业务服务 (Markdown/LaTeX 计算书生成, docx 规范导出, 截面推导, 批量计算, Excel 模板)
│   └── routers/
│       ├── calculate.py    # 单工况计算接口 (/api/calculate/pressure, /plating, /stiffener, /psm, /stiffener-derive-z)
│       ├── batch.py        # 批量模板下载与 Excel 导入处理 (/api/batch/template, /api/batch/calculate, /api/batch/export)
│       └── export_report.py# Markdown 计算书与专业 Word (.docx) 导出接口 (/api/export/markdown, /api/export/word)
├── frontend/
│   ├── index.html          # 现代化左右二分响应式 UI 页面 (四个主 Tab, 批量卡片强制置于左侧底部)
│   ├── css/style.css       # 统一样式表 (流式栅格、卡片设计、状态徽章、输入网格、KaTeX/Markdown 渲染)
│   ├── js/
│   │   ├── api.js          # REST API 异步客户端封装
│   │   ├── app.js          # 状态管理、参数校验、KaTeX 实时渲染、型材动态显隐、批量双视图渲染
│   │   └── markdown_renderer.js # KaTeX + Marked.js 富文本垂直分式计算书渲染引擎
│   └── images/
│       └── Figure_stern_slam.png # DNV 规范艉部砰击压力作用区域与几何示意图
├── requirements.txt        # 依赖项清单 (fastapi, uvicorn, pydantic, pandas, openpyxl, python-docx 等)
└── run.py                  # 一键启动脚本 (uvicorn 绑定 0.0.0.0, 自动识别本地/局域网 IP, 默认端口 8014)

---

## 3. 全模块参数字典与规范定义 (严格保证参数零丢失)

系统包含四大功能 Tab：**1. 艉部砰击设计压力 (Pressure)**、**2. 艉部外板厚度校核 (Plating)**、**3. 艉部骨材尺寸校核 (Stiffeners)**、**4. 艉部主要支撑构件校核 (Stern PSM)**。

### Tab 1: 艉部砰击设计压力 (Stern Slamming Pressure $P_{SS}$)
| 字段 Key | 中文标签与物理含义 | 规范符号 | 工程单位 | 默认值 | 校验与范围约束 | 桌面端源码来源 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `L` | 船长 (Rule Length) | $L$ | m | `200.0` | $L > 0$；若 $L \le 150\text{ m}$ 给出非强制校核规范提示 | `entry_l` |
| `Cb` / `C_B` | 方形系数 (Block Coefficient) | $C_B$ | - | `0.80` | $0 < C_B \le 1.0$ | `entry_cb` |
| `X` | 距艉端 A.E. 纵向距离 | $X$ | m | `20.0` | $0 \le X \le 0.55L$；超出范围自动提示并限值 | `entry_x` |
| `h_o` | 最小压载吃水到计算点垂向距离 | $h_o$ | m | `2.0` | 向下为正；过大导致 $C \le 0$ 时压力归零并告警 | `entry_ho` |
| `alpha_deg` | 外板外飘角 (Flare Angle) | $\alpha$ | deg | `40.0` | $0^\circ \le \alpha \le 90^\circ$ | `entry_alpha` |
| `T_BA` | A.E. 处设计最小压载吃水 | $T_{BA}$ | m | `6.0` | 参考项 (可选)，$\ge 0$ | `entry_tba` |

### Tab 2: 艉部外板厚度校核 (Stern Plating Scantling)
| 字段 Key | 中文标签与物理含义 | 规范符号 | 工程单位 | 默认值 | 校验与范围约束 | 桌面端源码来源 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `P_SS` | 艉部砰击设计压力 | $P_{SS}$ | $\text{kN/m}^2$ | `200.0` | $P_{SS} > 0$；支持从 Tab 1 一键同步 | `entry_p_ss` |
| `b` | 板格短边跨距 (肋距) | $b$ | mm | `600.0` | $b > 0$ (桌面端默认 600mm) | `plat_entry_b` |
| `a` | 板格长边跨距 (肋跨) | $a$ | mm | `2400.0` | $a \ge b > 0$ (桌面端默认 2400mm) | `plat_entry_a` |
| `ReH` | 材料屈服极限 (Yield Strength) | $R_{eH}$ | $\text{N/mm}^2$ | `235.0` | 联动钢级：NV-A(235)/A32(315)/A36(355)/A40(390) | `entry_reh` |
| `Cd` | 容许载荷系数 (Permissible Coeff) | $C_d$ | - | `1.5` | 规范固定值 1.5 | `plat_entry_cd` |
| `t_corr` | 腐蚀裕量 (Corrosion Addition) | $t_c$ | mm | `1.5` | $t_c \ge 0$ (默认 1.5mm) | `entry_tc` |
| `t_provided_gross` | 实际提供设计毛板厚 | $t_{act}$ | mm | `12.0` | 供校核；实际净厚 $t_{net,act} = t_{act} - t_c$ | `plat_entry_tact` |

### Tab 3: 艉部骨材尺寸与应力校核 (Stern Stiffener Scantling)
| 字段 Key | 中文标签与物理含义 | 规范符号 | 工程单位 | 默认值 | 校验与范围约束 | 桌面端源码来源 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `P_SS` | 艉部设计砰击压力 | $P_{SS}$ | $\text{kN/m}^2$ | `200.0` | $P_{SS} > 0$；骨材计算载荷 $P_{st} = 0.5 P_{SS}$ | `entry_p_ss` |
| `profile_type` | 型材截面类型 | - | - | `"bulb"` | `"bulb"`(球扁钢) / `"T"`(T型钢) / `"angle"`(角钢) / `"flat_bar"`(扁钢) | `stiff_combo_profile` |
| `b_f` | 面板宽度 (Flange Width) | $b_f$ | mm | `100.0` | **仅当选择 T型钢 或 角钢 时动态显隐** | `stiff_entry_bf` |
| `t_f` | 面板净厚度 (Flange Thickness) | $t_f$ | mm | `10.0` | **仅当选择 T型钢 或 角钢 时动态显隐** | `stiff_entry_tf` |
| `s` | 骨材间距 (Spacing) | $s$ | **m** | `0.60` | **必须标注为米 (m)！** (桌面端默认 0.6m) | `stiff_entry_s` |
| `l_bdg` | 有效弯曲跨长 (Bending Span) | $l_{bdg}$ | **m** | `2.40` | **必须标注为米 (m)！** (桌面端默认 2.4m) | `stiff_entry_lbdg` |
| `l_shr` | 有效剪切跨长 (Shear Span) | $l_{shr}$ | **m** | `2.00` | **必须标注为米 (m)！** (桌面端默认 2.0m) | `stiff_entry_lshr` |
| `d_shr` | 腹板剪切有效高度 | $d_{shr}$ | mm | `200.0` | $d_{shr} > 0$ (默认 200mm) | `stiff_entry_dshr` |
| `h_w` | 腹板/球扁公称高度 | $h_w$ | mm | `200.0` | $h_w > 0$ (默认 200mm) | `stiff_entry_hw` |
| `t_p` | 附连带板净厚度 (Plating Net) | $t_p$ | mm | `12.0` | $t_p > 0$ (默认 12mm) | `stiff_entry_tp` |
| `phi_w_deg` | 腹板安装夹角 (Web Angle) | $\varphi_w$ | deg | `90.0` | $< 75^\circ$ 时计入面板偏心与倾角折减 | `stiff_entry_phiw` |
| `has_tripping_bracket`| 是否设置防倾肘板 | - | bool | `False` | 影响角钢侧扭屈曲折减系数 $\beta, \gamma$ | 下拉/单选框 |
| `t_wa` | 实际腹板净厚度 | $t_{wa}$ | mm | `8.0` | 唯一净厚度输入；直接用于截面推导 | `stiff_entry_twa` |
| `Z_pl_act` | 实际有效净塑性剖面模数 | $Z_{pl,act}$ | $\text{cm}^3$ | `None` | 选填；留空或点击“⚡截面推导”由几何尺寸自动回显 | `stiff_entry_zact` |
| `ReH` | 材料屈服极限 | $R_{eH}$ | $\text{N/mm}^2$ | `235.0` | 联动材料钢级；$\tau_{eH} = R_{eH}/\sqrt{3}$ | `entry_reh` |
| *规范常数* | 弯矩/剪力/支撑系数 | $f_{pl}, f_{shr}, n_s$ | - | `16.0, 0.7, 2.0` | 后端固定默认常量，不暴露于界面 | 底层常数 |

### Tab 4: 艉部主要支撑构件校核 (Stern PSM - 纵桁 / 强肋骨)
| 字段 Key | 中文标签与物理含义 | 规范符号 | 工程单位 | 默认值 | 校验与范围约束 | 桌面端源码来源 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `P_SS` | 艉部设计砰击压力 | $P_{SS}$ | $\text{kN/m}^2$ | `200.0` | PSM 作用载荷 $P_{PSM} = 0.4 P_{SS}$ | `entry_p_ss` |
| `l_bdg` | 有效弯曲跨长 | $l_{bdg}$ | **m** | `3.60` | PSM 弯曲跨度 (桌面端默认 3.6m) | `psm_entry_lbdg` |
| `l_shr` | 有效剪切跨长 | $l_{shr}$ | **m** | `3.20` | PSM 剪切跨度 (桌面端默认 3.2m) | `psm_entry_lshr` |
| `l_1` | 相邻跨长 1 | $l_1$ | **m** | `2.40` | 计算间距 $S = (l_1 + l_2)/2$ | `psm_entry_l1` |
| `l_2` | 相邻跨长 2 | $l_2$ | **m** | `2.40` | 计算间距 $S = (l_1 + l_2)/2$ | `psm_entry_l2` |
| `b_panel` | 腹板未加强板格宽度 | $b_{panel}$ | mm | `800.0` | 腹板抗局部屈曲宽度 (默认 800mm) | `psm_entry_bpanel` |
| `f_bdg` | 弯矩系数 | $f_{bdg}$ | - | `12.0` | 规范要求 $f_{bdg} \ge 10.0$ (默认 12.0) | `psm_entry_fbdg` |
| `f_shr` | 剪力系数 | $f_{shr}$ | - | `0.5` | 规范固定取 0.5 | `psm_entry_fshr` |
| `ReH` | 材料屈服极限 | $R_{eH}$ | $\text{N/mm}^2$ | `235.0` | 许用正应力 $\sigma_{perm} = R_{eH}$, 剪切 $\tau_{perm} = R_{eH}/\sqrt{3}$ | `entry_reh` |
| `t_w_act` | 实际腹板净厚度 | $t_{w,act}$ | mm | `12.0` | 供最小腹板净厚度校核 | `psm_entry_twact` |
| `A_shr_off` | 实际提供剪切有效面积 | $A_{shr,off}$ | $\text{cm}^2$ | `50.0` | 供剪应力校核 $\tau_{act} \le \tau_{perm}$ | `psm_entry_ashr_off` |
| `Z_off` | 实际提供截面剖面模数 | $Z_{off}$ | $\text{cm}^3$ | `2000.0` | 供弯曲正应力校核 $\sigma_{act} \le \sigma_{perm}$ | `psm_entry_zoff` |

---

## 4. 核心规范公式与计算逻辑 (严格对齐源代码)

### (1) 艉部砰击设计压力计算公式 (DNV Pt.3 Ch.4 Sec.5 [2.2])
1. **波浪系数 $C_W$ 计算**：
   $$C_W = \begin{cases} 
   0.0856 L & L < 90\text{ m} \\ 
   10.75 - \left(\frac{300 - L}{100}\right)^{1.5} & 90 \le L \le 300\text{ m} \\ 
   10.75 & 300 < L \le 350\text{ m} \\ 
   10.75 - \left(\frac{L - 350}{150}\right)^{1.5} & 350 < L \le 500\text{ m} \\ 
   10.75 - \left(\frac{500 - 350}{150}\right)^{1.5} & L > 500\text{ m} 
   \end{cases}$$
2. **纵向加速度参数 $a_0$ 与垂向影响系数 $C$**：
   $$a_0 = \frac{3 \cdot C_W}{L} + 0.16$$
   $$C_{raw} = 0.18 \cdot (C_W - 2 \cdot h_o), \quad C = \max(0.0, \min(1.0, C_{raw}))$$
   *边界逻辑*：若 $C_{raw} \le 0$，说明外板吃水过深不发生砰击，$C=0$，$P_{SS}=0\text{ kN/m}^2$。
3. **基础未削峰设计压力与上限削峰约束**：
   $$\text{bracket} = \max\left(0.0, \; 0.6 + \frac{1.65 \cdot a_0 \cdot (0.55L - X) \cdot \sin^3\alpha}{C_B \cdot L}\right)$$
   $$P_{SS,raw} = 2.2 \cdot C \cdot L \cdot (\text{bracket})^2 \quad (\text{kN/m}^2)$$
   $$\text{bracket}_{max} = 0.6 + \frac{1.65 \cdot a_0 \cdot \sin^3\alpha}{2 \cdot C_B}$$
   $$P_{SS,max} = 2.2 \cdot C \cdot L \cdot (\text{bracket}_{max})^2 \quad (\text{kN/m}^2)$$
   $$P_{SS} = \min(P_{SS,raw}, P_{SS,max})$$
   若 $P_{SS,raw} > P_{SS,max}$，触发上限削峰并显示削峰警示。
4. **适用范围警告逻辑**：
   - 若 $L \le 150\text{ m}$，虽可输出理论计算值，但必须高亮展示告警：根据 DNV 规范，船长 $L \le 150\text{ m}$ 的船舶不属于艉部砰击强校核范围。
   - 若 $X > 0.55L$，提示已超出艉部砰击影响区 $(0.55L - X < 0)$。

### (2) 艉部外板厚度校核公式 (DNV Pt.3 Ch.4 Sec.5 [3.1])
1. 设计外板压力：$P_{pl} = P_{SS}$
2. 长宽比综合修正系数 $k_a$：
   $$\text{aspect\_ratio} = \frac{\min(b, a)}{\max(b, a)}, \quad k_{a1} = 1.1, \quad k_{a2} = \text{clamp}(\text{aspect\_ratio}, 0.4, 1.0)$$
   $$k_a = (k_{a1} - 0.25 \cdot k_{a2})^2$$
3. 规范最小净板厚与毛板厚：
   $$t_{net} = 0.0158 \cdot k_a \cdot \min(b, a) \cdot \sqrt{\frac{P_{pl}}{C_d \cdot R_{eH}}} \quad (\text{mm}), \quad C_d = 1.5$$
   $$t_{gross,req} = t_{net} + t_{corr} \quad (\text{mm})$$
4. 评定：实际净厚 $t_{provided,net} = \max(0.0, t_{provided,gross} - t_{corr}) \ge t_{net}$。

### (3) 艉部骨材尺寸与有效模数校核公式 (DNV Pt.3 Ch.4 Sec.5 [3.2] & Pt.3 Ch.3 Sec.1)
1. 骨材设计压力与材料剪切屈服极限：
   $$P_{st} = 0.5 \cdot P_{SS} \quad (\text{kN/m}^2), \quad \tau_{eH} = \frac{R_{eH}}{\sqrt{3}} \quad (\text{N/mm}^2)$$
2. 腹板最小净厚度要求 (剪力抗剪)：
   $$t_{w,req} = \frac{1000 \cdot f_{shr} \cdot P_{st} \cdot s \cdot l_{shr}}{d_{shr} \cdot \tau_{eH}} \quad (\text{mm}), \quad f_{shr} = 0.70$$
3. 规范要求塑性截面模数 $Z_{pl,req}$ (弯矩 + 剪力附加)：
   $$Z_{pl,bend} = \frac{1000 \cdot 1.2 \cdot P_{st} \cdot s \cdot l_{bdg}^2}{f_{pl} \cdot R_{eH}} \quad (\text{cm}^3), \quad f_{pl} = 16.0$$
   $$\text{ratio}_t = \frac{t_{w,req}}{t_{wa}}, \quad \text{shear\_factor} = \begin{cases} 1.0 & \text{ratio}_t \ge 1.0 \\ 1.0 - \sqrt{1.0 - \text{ratio}_t^2} & \text{ratio}_t < 1.0 \end{cases}$$
   $$Z_{pl,shear\_add} = \frac{n_s \cdot \text{shear\_factor} \cdot h_w \cdot t_{w,req} \cdot (h_w + t_p)}{8000} \quad (\text{cm}^3), \quad n_s = 2.0$$
   $$Z_{pl,req} = Z_{pl,bend} + Z_{pl,shear\_add} \quad (\text{cm}^3)$$
4. **四大型材有效净塑性剖面模数截面推导 ($Z_{pl,calc}$)**：
   - **球扁钢**：公称 $h_w, t_w$ 按 [1.4.1] 转为等效角钢几何，推导有效模数；
   - **T型钢**：对称截面，$\beta = 0.5, \gamma = 1.0$；
   - **角钢**：
     - 若设置防倾肘板：$\beta = 0.5, \gamma = 1.0$；
     - 若未设置防倾肘板：
       $$\beta = \min\left(0.5, \; \frac{t_w^2 \cdot l_{bdg}^2}{80 \cdot b_f^2 \cdot t_f \cdot h_{f-ctr}} \times 10^6 + \frac{t_w}{2 b_f}\right), \quad \gamma = \frac{1 + \sqrt{3 + 12\beta}}{4}$$
     - 若 $\varphi_w < 75^\circ$，面板偏心项计入 $-b_{f-ctr} \cos\varphi_w$；
   - **扁钢**：面板贡献为 0，纯腹板受弯矩贡献；
   - *自动回填机制*：用户未手动输入 `Z_pl_act` 时，直接采用 $Z_{pl,calc}$ 参与校核并回显。

### (4) 艉部主要支撑构件 PSM 校核公式 (DNV Pt.3 Ch.4 Sec.5 [3.3])
1. PSM 作用设计压力与构件支撑间距：
   $$P_{PSM} = 0.4 \cdot P_{SS} \quad (\text{kN/m}^2), \quad S = \frac{l_1 + l_2}{2} \quad (\text{m})$$
2. 腹板最小净厚度要求 (抗屈曲要求)：
   $$t_{w,min} = \frac{b_{panel}}{75} \cdot \sqrt{\frac{R_{eH}}{235}} \quad (\text{mm})$$
3. 要求有效剪切截面积与剖面模数：
   $$A_{shr,req} = \frac{10 \cdot f_{shr} \cdot P_{PSM} \cdot S \cdot l_{shr}}{\tau_{eH}} \quad (\text{cm}^2), \quad f_{shr} = 0.5, \quad \tau_{eH} = \frac{R_{eH}}{\sqrt{3}}$$
   $$Z_{req} = \frac{1000 \cdot P_{PSM} \cdot S \cdot l_{bdg}^2}{f_{bdg} \cdot R_{eH}} \quad (\text{cm}^3), \quad f_{bdg} = \max(10.0, f_{bdg})$$
4. 实际构件应力校核与防矛盾舍入：
   $$\sigma_{act} = \text{round}\left(\frac{1000 \cdot P_{PSM} \cdot S \cdot l_{bdg}^2}{f_{bdg} \cdot Z_{off}}, \; 2\right) \le \sigma_{perm} = R_{eH} \quad (\text{N/mm}^2)$$
   $$\tau_{act} = \text{round}\left(\frac{10 \cdot f_{shr} \cdot P_{PSM} \cdot S \cdot l_{shr}}{A_{shr,off}}, \; 2\right) \le \tau_{perm} = \text{round}\left(\frac{R_{eH}}{\sqrt{3}}, \; 2\right) \quad (\text{N/mm}^2)$$
   *防矛盾机制*：统一保留两位小数后再进行判定，彻底杜绝界面数值与状态徽章临界点矛盾。

---

## 5. 前端界面布局与交互约定 (严格遵守左右二分布局)

### (1) 左右二分流式工作台 (`split-workspace`)
每个子功能 Tab 必须严格遵守左右二分原则：
- **左侧工作列 (`workspace-col-left`)**：
  1. **【1. 设计载荷与几何布置卡片】**：主要载荷、跨距、板格长宽、主尺度等；
  2. **【2. 构件截面参数与材料强度卡片】**：
     - 材料级别联动下拉框（Q235/A32/A36/A40/Custom）自动带出 $R_{eH}$；
     - 腐蚀裕量 $t_c$、构件实际净厚度；
     - 型材类别选择框，T型钢与角钢下动态显隐独立的面板尺寸容器 (`flange_frame`)；
     - `⚡ 截面尺寸推导` 按钮，点击调用接口实时回显有效塑性模数；
  3. **【📊 Excel 批量校核卡片】（必须强制置于左侧列最底部！）**：
     - 包含文件拖拽/点击上传区域 (`drop-zone`)、模板下载按钮；
     - 双视图切换按钮组：`🔄 转置对比表 (推荐)` / `📋 标准宽表`；
     - 滚动表格容器 (`batch-table-wrapper`)。
- **右侧工作列 (`workspace-col-right`)**：
  - **【校核结论与计算过程卡片】（专用于展示结果，严禁放置批量卡片！）**：
    - 顶部操作栏：`📄 导出 Markdown` 与 `📑 导出 Word` 报告按钮；
    - 醒目的计算评定状态徽章（绿色 PASS 标明裕量比，红色 FAIL 标明超限项）；
    - 子选项卡切换：`📝 规范计算报告`（KaTeX 垂直分式详细推导）与 `📊 关键指标表格`（规范键值对比表）。

### (2) 交互关键细节
1. **载荷一键同步机制**：Tab 1 底部配置 `🔄 将此设计载荷同步至构件校核模块`，点击自动将计算出的 $P_{SS}$ 回填至外板、骨材与 PSM 的输入框中。
2. **规范图示帮助弹窗**：在垂向距离 $h_o$、纵向位置 $X$ 旁设置 `❓ 规范说明` 按钮，点击弹出包含 `Figure_stern_slam.png` 规范图示及公式解读的 Modal 弹窗。
3. **单位一致性保护**：骨材间距 $s$、跨长 $l_{bdg}, l_{shr}$ 在 UI 标签中明确标注为 $(m)$（默认如 0.6m、2.4m），后端 models 严格校验米制并具备自适应防错能力（输入 $>10$ 自动按 $mm$ 换算为 $m$）。

---

## 6. 后端服务与报表导出规范 (`service.py` & `routers/`)

### (1) 报表四段式标准结构 (Markdown 与 Word)
无论单工况还是批量导出，计算报告均采用标准四段式结构：
- **一、校核评定结论**（大号醒目状态、各项指标裕量比比值）；
- **二、设计输入参数表**（参数中文名、规范物理符号、输入数值、工程单位与规范条款出处）；
- **三、规范公式详细推导过程**（垂直分式 LaTeX，代入真实物理量计算，包含波浪系数 $C_W$、加速度 $a_0$、中间折减系数 $\beta, \gamma$、腹板与面板各项贡献）；
- **四、规范要求 vs 实际提供对比表**（要求值、提供值、裕量比、合规判定结论）。

### (2) 专业 Word (.docx) 导出质量要求
- 正文字体“宋体”，西文字体“Arial”，字号小四 12pt；主标题 16pt 加粗；
- 表格采用纯白背景细黑线网格（Table Grid），彻底消除未解释的占位符 `-` 或生硬灰色背景；
- 包含工程级项目信息表（计算项目、校核依据规范、计算人、校核时间）。

---

## 7. 验收标准与硬性自检清单 (Checklist)
在完成 SternSlamming 模块交付前，必须通过以下全部检查：
- [ ] **启动自检**：运行 `python run.py --help` 及 `python run.py --port 8014` 无导包错误，页面正常访问。
- [ ] **算例对齐自检**：输入桌面端基准参数（$L=200, C_B=0.8, X=20, h_o=2, \alpha=40^\circ$），计算所得压力 $P_{SS}$ 与桌面端输出**完全一致（相对误差 < 0.01%）**。
- [ ] **外板与骨材对齐**：外板在 $P_{SS}=200, b=600, a=2400, R_{eH}=235$ 下算得净板厚 $t_{net} \approx 13.91\text{ mm}$；骨材在相同尺寸下算得要求 $t_{w,req}$ 与 $Z_{pl,req}$ 严格匹配。
- [ ] **四型材独立性断言**：在骨材推导接口中输入相同尺寸分别测试球扁钢、T型钢、角钢与扁钢，四者有效净塑性模数具有明确力学梯度差异，角钢在有/无防倾肘板下有侧扭屈曲折减差异。
- [ ] **布局断言**：确认全部 4 个 Tab 的【Excel 批量卡片】均严格位于左侧工作列最下方，右侧专用于展示计算书与指标表。
- [ ] **导出功能**：Markdown 计算书 KaTeX 公式垂直分式正常渲染无反斜杠报错，Word (.docx) 导出在本地 Microsoft Word 中可正常打开且排版专业工整。
```

---

## 三、待转写模块索引清单 (Roadmap)

后续模块转写时可参考下表直接定位基准代码与规划端口：

| 模块标识 | 模块全称 | 桌面端 UI 基准文件 | 底层规范规则文件 | 推荐 Web 端口 |
| :--- | :--- | :--- | :--- | :--- |
| **SternSlamming** | 艉部砰击载荷与构件校核 | [stern_slamming_ui.py](file:///c:/Users/Administrator/Desktop/code/ShipCalcTools/apps/desktop_gui/views/dnv/stern_slamming_ui.py) | [stern_slamming_rules.py](file:///c:/Users/Administrator/Desktop/code/ShipCalcTools/core/rules/dnv/stern_slamming_rules.py) | `8014` |
| **SloshingLoads** | 液舱晃荡载荷与构件校核 | [sloshing_loads_ui.py](file:///c:/Users/Administrator/Desktop/code/ShipCalcTools/apps/desktop_gui/views/dnv/sloshing_loads_ui.py) | [sloshing_rules.py](file:///c:/Users/Administrator/Desktop/code/ShipCalcTools/core/rules/dnv/sloshing_rules.py) | `8015` |
| **SpecialHull** | 特殊区域外板与构件校核 | [special_scantling_ui.py](file:///c:/Users/Administrator/Desktop/code/ShipCalcTools/apps/desktop_gui/views/dnv/special_scantling_ui.py) | [special_scantling_rules.py](file:///c:/Users/Administrator/Desktop/code/ShipCalcTools/core/rules/dnv/special_scantling_rules.py) | `8016` |
| **BracketDesign** | 肘板设计与构件校核 | [bracket_design_ui.py](file:///c:/Users/Administrator/Desktop/code/ShipCalcTools/apps/desktop_gui/views/dnv/bracket_design_ui.py) | [bracket_rules.py](file:///c:/Users/Administrator/Desktop/code/ShipCalcTools/core/rules/dnv/bracket_rules.py) | `8017` |
| **MinThickness** | 规范最小厚度判定系统 | [min_thickness_ui.py](file:///c:/Users/Administrator/Desktop/code/ShipCalcTools/apps/desktop_gui/views/dnv/min_thickness_ui.py) | [min_thickness_rules.py](file:///c:/Users/Administrator/Desktop/code/ShipCalcTools/core/rules/dnv/min_thickness_rules.py) | `8018` |
| **Wheeldeck** | 车辆甲板与轮印载荷校核 | [wheel_deck_ui.py](file:///c:/Users/Administrator/Desktop/code/ShipCalcTools/apps/desktop_gui/views/dnv/wheel_deck_ui.py) | [wheel_deck_rules.py](file:///c:/Users/Administrator/Desktop/code/ShipCalcTools/core/rules/dnv/wheel_deck_rules.py) | `8019` |

---

## 四、已完成标杆模块文件参考 (Golden Examples)

转写过程如有任何疑义，请直接查阅以下两个已完全交付并通过全量验证的标准模块：
- **艏部冲击 (BowImpact)**：
  - 前端模板：[BowImpact/frontend/index.html](file:///c:/Users/Administrator/Desktop/code/ShipCalcTools/BowImpact/frontend/index.html)
  - 交互逻辑：[BowImpact/frontend/js/app.js](file:///c:/Users/Administrator/Desktop/code/ShipCalcTools/BowImpact/frontend/js/app.js)
  - 后端服务：[BowImpact/backend/service.py](file:///c:/Users/Administrator/Desktop/code/ShipCalcTools/BowImpact/backend/service.py)
- **底部砰击 (BottomSlamming)**：
  - 前端模板：[BottomSlamming/frontend/index.html](file:///c:/Users/Administrator/Desktop/code/ShipCalcTools/BottomSlamming/frontend/index.html)
  - 交互逻辑：[BottomSlamming/frontend/js/app.js](file:///c:/Users/Administrator/Desktop/code/ShipCalcTools/BottomSlamming/frontend/js/app.js)
  - 后端服务：[BottomSlamming/backend/service.py](file:///c:/Users/Administrator/Desktop/code/ShipCalcTools/BottomSlamming/backend/service.py)
- **核心计算引擎与规范规则底座**：
  - 规范引擎适配：[core/engine/dnv_impact.py](file:///c:/Users/Administrator/Desktop/code/ShipCalcTools/core/engine/dnv_impact.py)
  - 艉部砰击规则核心：[core/rules/dnv/stern_slamming_rules.py](file:///c:/Users/Administrator/Desktop/code/ShipCalcTools/core/rules/dnv/stern_slamming_rules.py)
  - 塑性截面模数规范计算：[core/rules/dnv/special_scantling_rules.py](file:///c:/Users/Administrator/Desktop/code/ShipCalcTools/core/rules/dnv/special_scantling_rules.py)
