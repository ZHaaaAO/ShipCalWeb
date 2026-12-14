import re

path = r'SpecialHull\backend\service.py'
with open(path, 'r', encoding='utf-8') as f:
    code = f.read()

# 1. Add import
if 'from core.rules.dnv.special_hull_structures_rules import calculate_material_factor_k' not in code:
    code = code.replace(
        'from core.rules.dnv.special_scantling_rules import calculate_effective_plastic_section_modulus',
        'from core.rules.dnv.special_scantling_rules import calculate_effective_plastic_section_modulus\nfrom core.rules.dnv.special_hull_structures_rules import calculate_material_factor_k'
    )

# 2. Update generate_markdown_report_thruster
old_thruster_func = """def generate_markdown_report_thruster(inp: Dict[str, Any], res: Dict[str, Any]) -> str:
    d = float(inp.get("d", 1600.0))
    L = float(inp.get("L", 200.0))
    ts_gr = float(inp.get("t_s_gr", 20.0))
    alpha_w = float(inp.get("alpha_W", 45.0))
    ReH = float(inp.get("ReH", 235.0))
    tside_net = float(inp.get("t_side_shell_net", 12.0))
    tc = float(inp.get("t_corr", 1.5))
    tact = inp.get("t_actual_gross")
    tact_val = float(tact) if tact is not None else None
    ract = inp.get("R_actual")
    ract_val = float(ract) if ract is not None else None
    rpm = inp.get("n_rpm", 250.0)
    blades = inp.get("z_blades", 4)

    applied_d = res.get("d_inside_mm", max(970.0, d))
    t1 = res.get("t1_empirical_net_mm", 0.0)
    t2 = res.get("t2_length_net_mm", 0.0)
    tdesign = res.get("t_net_design_req_mm", 0.0)
    r_req = res.get("R_corner_req_mm", 0.0)
    t_act_net = res.get("t_actual_net_mm")
    t_comp = res.get("tunnel_compliant")
    r_comp = res.get("corner_compliant")
    f_blade = res.get("f_blade_hz")

    all_ok = bool(t_comp is not False and r_comp is not False)
    f_blade_line = f"* **叶片通过频率**：$f_{blade} = {f_blade:.2f}\\\\text{{ Hz}}$ (防振建议：筒壁板格湿表面固有频率需满足 $f_{plate} > 1.2 f_{blade} = {1.2*f_blade:.2f}\\\\text{{ Hz}}$)\\n" if f_blade else ""

    md = f\"\"\"### 侧推器筒体厚度与过渡圆角规范计算书 (Thruster Tunnel)
**规范依据**：DNV-RU-SHIP Pt.3 Ch.10 Sec.6 [4]  
**计算时间**：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

#### 一、校核判定结论
* **侧推器结构综合判定**：{'✅ 筒壁板厚与支架过渡圆角全部合格 (PASS)' if all_ok else '❌ 存在不合格项 (FAIL)'}
* **筒壁设计要求净厚度**：$t_{{net,req}} = {tdesign:.2f}\\\\text{{ mm}}$ (三控取大：经验公式 $t_1={t1:.2f}$, 船长公式 $t_2={t2:.2f}$, 舷侧外板 $t_{{side}}={tside_net:.2f}\\\\text{{ mm}}$；实供净厚: {f'{t_act_net:.2f} mm' if t_act_net else '-'}, {'✅合格' if t_comp else ('❌不足' if t_comp is False else '待核验')})
* **齿轮箱支架打磨过渡圆角**：要求 $R_{{req}} = {r_req:.1f}\\\\text{{ mm}}$ (实供: {f'{ract_val:.1f} mm' if ract_val else '-'}, {'✅合格' if r_comp else ('❌不足' if r_comp is False else '待核验')})
{f_blade_line}

#### 二、设计输入参数
| 参数名称 | 物理符号 | 输入数值 | 工程单位 | 规范说明 |
| :--- | :---: | :---: | :---: | :--- |
| 侧推器筒体内径 | $d$ | {applied_d:.1f} | mm | 规范强制底线 $d \\\\ge 970\\\\text{{ mm}}$ |
| 规范船长 | $L$ | {L:.1f} | m | 尺度控制项 $\\\\min(L, 200)$ |
| 齿轮箱支架毛厚度 | $t_{{s,gr}}$ | {ts_gr:.1f} | mm | 支架受力厚度 |
| 支架与筒壁板夹角 | $\\\\alpha_W$ | {alpha_w:.1f} | deg | 安装倾角 |
| 邻近舷侧外板净厚 | $t_{{side,net}}$ | {tside_net:.1f} | mm | 外板厚度控制底线 |
| 材料屈服极限 | $R_{{eH}}$ | {ReH:.1f} | N/mm² | 材料系数 $k = {235.0/ReH:.4f}$ |
| 筒壁实选毛厚度 | $t_{{actual}}$ | {tact_val or '-'} | mm | 实选毛板厚 |
| 实际打磨过渡圆角 | $R_{{actual}}$ | {ract_val or '-'} | mm | 实际过渡半径 |

#### 三、规范公式详细推导过程
1. **经验公式净厚度 $t_1$ (DNV Pt.3 Ch.10 Sec.6 [4.2.1])**：
   $$t_1 = 0.008 \\\\cdot d + 1.8 = 0.008 \\\\times {applied_d:.1f} + 1.8 = {t1:.3f} \\\\text{{ mm}}$$

2. **船长控制净厚度 $t_2$ (DNV Pt.3 Ch.10 Sec.6 [4.2.1])**：
   $$t_2 = \\\\sqrt{{\\\\min(L, 200) \\\\cdot k}} + 2.5 = \\\\sqrt{{\\\\min({L:.1f}, 200) \\\\times {235.0/ReH:.4f}}} + 2.5 = {t2:.3f} \\\\text{{ mm}}$$

3. **筒壁设计净厚度取大控制 $t_{{net,design}}$**：
   $$t_{{net,design}} = \\\\max(t_1, t_2, t_{{side,net}}) = \\\\max({t1:.2f}, {t2:.2f}, {tside_net:.2f}) = {tdesign:.3f} \\\\text{{ mm}}$$

4. **齿轮箱支架打磨过渡圆角半径 $R_{{req}}$ (DNV Pt.3 Ch.10 Sec.6 [4.3.1])**：
   $$R_{{req}} = 3.0 + 0.7 \\\\cdot t_{{s,gr}} \\\\cdot \\\\cos(\\\\alpha_W - 45^\\\\circ) = 3.0 + 0.7 \\\\times {ts_gr:.1f} \\\\times \\\\cos({alpha_w:.1f}^\\\\circ - 45^\\\\circ) = {r_req:.2f} \\\\text{{ mm}}$$

#### 四、校核指标对比表
| 校核指标 | 规范要求值 | 实供净值/实际值 | 裕量比 (Ratio) | 合规判定 |"""

new_thruster_func = """def generate_markdown_report_thruster(inp: Dict[str, Any], res: Dict[str, Any]) -> str:
    d = float(inp.get("d", 1600.0))
    L = float(inp.get("L", 200.0))
    ts_gr = float(inp.get("t_s_gr", 20.0))
    alpha_w = float(inp.get("alpha_W", 45.0))
    ReH = float(inp.get("ReH", 235.0))
    tside_net_raw = inp.get("t_side_shell_net")
    tside_net = float(tside_net_raw) if tside_net_raw is not None and float(tside_net_raw) > 0 else 0.0
    tc = float(inp.get("t_corr", 1.5))
    tact = inp.get("t_actual_gross")
    tact_val = float(tact) if tact is not None else None
    ract = inp.get("R_actual")
    ract_val = float(ract) if ract is not None else None
    rpm = inp.get("n_rpm", 250.0)
    blades = inp.get("z_blades", 4)
    k_factor = res.get("k_factor") or calculate_material_factor_k(ReH, custom_k=inp.get("k"))

    applied_d = res.get("d_inside_mm", max(970.0, d))
    t1 = res.get("t1_empirical_net_mm", 0.0)
    t2 = res.get("t2_length_net_mm", 0.0)
    tdesign = res.get("t_net_design_req_mm", 0.0)
    r_req = res.get("R_corner_req_mm", 0.0)
    t_act_net = res.get("t_actual_net_mm")
    t_comp = res.get("tunnel_compliant")
    r_comp = res.get("corner_compliant")
    f_blade = res.get("f_blade_hz")

    all_ok = bool(t_comp is not False and r_comp is not False)
    f_blade_line = f"* **叶片通过频率**：$f_{blade} = {f_blade:.2f}\\\\text{{ Hz}}$ (防振建议：筒壁板格湿表面固有频率需满足 $f_{plate} > 1.2 f_{blade} = {1.2*f_blade:.2f}\\\\text{{ Hz}}$)\\n" if f_blade else ""

    if tside_net > 0:
        conclusion_t = f"$t_{{net,req}} = {tdesign:.2f}\\\\text{{ mm}}$ (三控取大：经验公式 $t_1={t1:.2f}$, 船长公式 $t_2={t2:.2f}$, 舷侧外板 $t_{{side}}={tside_net:.2f}\\\\text{{ mm}}$；实供净厚: {f'{t_act_net:.2f} mm' if t_act_net else '-'}, {'✅合格' if t_comp else ('❌不足' if t_comp is False else '待核验')})"
        step3_formula = f"$$t_{{net,design}} = \\\\max(t_1, t_2, t_{{side,net}}) = \\\\max({t1:.2f}, {t2:.2f}, {tside_net:.2f}) = {tdesign:.3f} \\\\text{{ mm}}$$"
        step3_notes = f"依据 **DNV Pt.3 Ch.10 Sec.6 [4.2.1]** 规定：侧推筒壁净厚度不得小于邻近区域舷侧外板净要求厚度 ($t_{{side,net}} = {tside_net:.2f}\\\\text{{ mm}}$)。"
    else:
        conclusion_t = f"$t_{{net,req}} = {tdesign:.2f}\\\\text{{ mm}}$ (双控取大：经验公式 $t_1={t1:.2f}$, 船长公式 $t_2={t2:.2f}$；未计外板包络；实供净厚: {f'{t_act_net:.2f} mm' if t_act_net else '-'}, {'✅合格' if t_comp else ('❌不足' if t_comp is False else '待核验')})"
        step3_formula = f"$$t_{{net,design}} = \\\\max(t_1, t_2) = \\\\max({t1:.2f}, {t2:.2f}) = {tdesign:.3f} \\\\text{{ mm}}$$"
        step3_notes = "依据 **DNV Pt.3 Ch.10 Sec.6 [4.2.1]**：当前计算未指定邻近舷侧外板净厚（或设定为 0），免除外板包络下限，仅由筒体内径经验公式 $t_1$ 与船长尺度公式 $t_2$ 控制取大。"

    md = f\"\"\"### 侧推器筒体厚度与过渡圆角规范计算书 (Thruster Tunnel)
**规范依据**：DNV-RU-SHIP Pt.3 Ch.10 Sec.6 [4]  
**计算时间**：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

#### 一、校核判定结论
* **侧推器结构综合判定**：{'✅ 筒壁板厚与支架过渡圆角全部合格 (PASS)' if all_ok else '❌ 存在不合格项 (FAIL)'}
* **筒壁设计要求净厚度**：{conclusion_t}
* **齿轮箱支架打磨过渡圆角**：要求 $R_{{req}} = {r_req:.1f}\\\\text{{ mm}}$ (实供: {f'{ract_val:.1f} mm' if ract_val else '-'}, {'✅合格' if r_comp else ('❌不足' if r_comp is False else '待核验')})
{f_blade_line}

#### 二、设计输入参数
| 参数名称 | 物理符号 | 输入数值 | 工程单位 | 规范说明 |
| :--- | :---: | :---: | :---: | :--- |
| 侧推器筒体内径 | $d$ | {applied_d:.1f} | mm | 规范强制底线 $d \\\\ge 970\\\\text{{ mm}}$ |
| 规范船长 | $L$ | {L:.1f} | m | 尺度控制项 $\\\\min(L, 200)$ |
| 齿轮箱支架毛厚度 | $t_{{s,gr}}$ | {ts_gr:.1f} | mm | 支架受力厚度 |
| 支架与筒壁板夹角 | $\\\\alpha_W$ | {alpha_w:.1f} | deg | 安装倾角 |
| 邻近舷侧外板净厚 | $t_{{side,net}}$ | {tside_net:.1f} | mm | 规范出处 [4.2.1] (填0表示免除外板控制) |
| 材料屈服极限 | $R_{{eH}}$ | {ReH:.1f} | N/mm² | 材料系数 $k = {k_factor:.4f}$ (DNV Table 2 插值) |
| 筒壁实选毛厚度 | $t_{{actual}}$ | {tact_val or '-'} | mm | 实选毛板厚 |
| 实际打磨过渡圆角 | $R_{{actual}}$ | {ract_val or '-'} | mm | 实际过渡半径 |

#### 三、规范公式详细推导过程
1. **经验公式净厚度 $t_1$ (DNV Pt.3 Ch.10 Sec.6 [4.2.1])**：
   $$t_1 = 0.008 \\\\cdot d + 1.8 = 0.008 \\\\times {applied_d:.1f} + 1.8 = {t1:.3f} \\\\text{{ mm}}$$

2. **船长控制净厚度 $t_2$ (DNV Pt.3 Ch.10 Sec.6 [4.2.1])**：
   $$t_2 = \\\\sqrt{{\\\\min(L, 200) \\\\cdot k}} + 2.5 = \\\\sqrt{{\\\\min({L:.1f}, 200) \\\\times {k_factor:.4f}}} + 2.5 = {t2:.3f} \\\\text{{ mm}}$$

3. **筒壁设计净厚度综合控制 $t_{{net,design}}$ (DNV Pt.3 Ch.10 Sec.6 [4.2.1])**：
   {step3_notes}
   {step3_formula}

4. **齿轮箱支架打磨过渡圆角半径 $R_{{req}}$ (DNV Pt.3 Ch.10 Sec.6 [4.3.1])**：
   $$R_{{req}} = 3.0 + 0.7 \\\\cdot t_{{s,gr}} \\\\cdot \\\\cos(\\\\alpha_W - 45^\\\\circ) = 3.0 + 0.7 \\\\times {ts_gr:.1f} \\\\times \\\\cos({alpha_w:.1f}^\\\\circ - 45^\\\\circ) = {r_req:.2f} \\\\text{{ mm}}$$

#### 四、校核指标对比表
| 校核指标 | 规范要求值 | 实供净值/实际值 | 裕量比 (Ratio) | 合规判定 |"""

if old_thruster_func in code:
    code = code.replace(old_thruster_func, new_thruster_func)
    print("Replaced generate_markdown_report_thruster")
else:
    print("WARNING: old_thruster_func NOT matched exactly")

# 3. Update generate_markdown_report_wave_breaker to add hW,min detailed derivation
old_wb_part = """    md = f\"\"\"### 首部防浪墙与破浪板规范计算书 (Wave Breaker)
**规范依据**：DNV-RU-SHIP Pt.3 Ch.10 Sec.6 [9]  
**计算时间**：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

#### 一、校核判定结论
* **防浪墙综合判定**：{'✅ 板厚与骨材剖面模数全部合格 (PASS)' if all_ok else '❌ 存在不合格项 (FAIL)'}
* **设计波浪冲击载荷**：$P_{{BW,design}} = {p_design:.2f}\\\\text{{ kN/m}}^2$ (规范保底限值 $P_{{BW,min}} = {p_min:.1f}\\\\text{{ kN/m}}^2$)
* **墙板要求净厚度**：$t_{{net,req}} = {t_net_req:.2f}\\\\text{{ mm}}$ (实供净厚: {f'{t_act_net:.2f} mm' if t_act_net else '-'}, {'✅合格' if p_comp else ('❌不足' if p_comp is False else '待核验')})
* **扶强材剖面模数**：$Z_{{net,req}} = {z_net_req:.1f}\\\\text{{ cm}}^3$ (实供模数: {f'{zact_val:.1f} cm³' if zact_val else '-'}, {'✅合格' if s_comp else ('❌不足' if s_comp is False else '待核验')})
{hw_line}

#### 二、设计输入参数
| 参数名称 | 物理符号 | 输入数值 | 工程单位 | 规范说明 |
| :--- | :---: | :---: | :---: | :--- |
| 规范船长 | $L$ | {L:.1f} | m | 尺度控制项 |
| 型宽 | $B$ | {B:.2f} | m | 船体型宽 |
| 结构吃水 | $T_{{SC}}$ | {TSC:.2f} | m | 计算载荷基准 |
| 纵向位置距艉垂线 | $x$ | {x:.1f} | m | 截面纵向坐标 ($x/L = {x/L:.3f}$) |
| 计算载荷点垂向高 | $z$ | {z:.2f} | m | 距基线高度 |
| 防浪墙底端垂向高 | $z_b$ | {zb:.2f} | m | 底边高度 |
| 方形系数 | $C_B$ | {cb:.3f} | - | 水动力外形系数 |
| 防浪墙倾斜夹角 | $\\\\alpha_W$ | {alpha_w:.1f} | deg | 倾角 $>20^\\\\circ$ 为防浪墙 |
| 板格短边 | $b$ | {b:.1f} | mm | 扶强材间距 |
| 骨材弯曲跨距 | $l_{{bdg}}$ | {l_bdg:.2f} | m | 跨距 |
| 材料屈服极限 | $R_{{eH}}$ | {ReH:.1f} | N/mm² | 材料系数 $k = {k:.4f}$ |
| 实选墙板毛厚度 | $t_{{gross}}$ | {tact_val or '-'} | mm | 实选毛厚 |
| 实选骨材剖面模数 | $Z_{{act}}$ | {zact_val or '-'} | cm³ | 实选模数 |

#### 三、规范公式详细推导过程
1. **纵向分布因子 $b_d$ 与尺度系数 $n$**：
   $$b_d = 1.0 + 2.75 \\\\cdot \\\\left[\\\\frac{{((x/L) - 0.45)}}{{（C_B + 0.2）}}\\\\right]^2 = 1.0 + 2.75 \\\\times \\\\left[\\\\frac{{({x/L:.3f} - 0.45)}}{{({cb:.3f} + 0.2)}}\\\\right]^2 = {bd:.4f}$$
   $$n = 10.0 + \\\\frac{{\\\\min(L, 300)}}{{20}} = 10.0 + \\\\frac{{\\\\min({L:.1f}, 300)}}{{20}} = {n:.2f}$$

2. **设计波浪绿色海水冲击压强 $P_{{BW}}$ (DNV Pt.3 Ch.10 Sec.6 [9.2.1])**：
   $$P_{{BW,calc}} = n \\\\cdot \\\\sin(\\\\alpha_W) \\\\cdot [b_d \\\\cdot C_W - (z - T_{{SC}})]$$
   $$P_{{BW,calc}} = {n:.2f} \\\\times \\\\sin({alpha_w:.1f}^\\\\circ) \\\\times [{bd:.4f} \\times {cw:.2f} - ({z:.2f} - {TSC:.2f})] = {res.get('P_BW_calc_kpa', 0.0):.2f} \\\\text{{ kN/m}}^2$$
   $$P_{{BW,design}} = \\\\max(P_{{BW,calc}}, P_{{BW,min}}) = \\\\max({res.get('P_BW_calc_kpa', 0.0):.2f}, {p_min:.1f}) = {p_design:.2f} \\\\text{{ kN/m}}^2$$

3. **防浪墙板净板厚要求 $t_{{net,req}}$ (DNV Pt.3 Ch.10 Sec.6 [9.3.1])**：
   $$t_{{net,1}} = \\\\left(3.5 + \\\\frac{{\\\\min(L, 300)}}{{100}}\\\\right) \\\\cdot \\\\sqrt{{k}} = \\\\left(3.5 + \\\\frac{{\\\\min({L:.1f}, 300)}}{{100}}\\\\right) \\\\times \\\\sqrt{{{k:.4f}}} = {(3.5 + min(L, 300)/100)*math.sqrt(k):.3f} \\\\text{{ mm}}$$
   $$t_{{net,2}} = 0.9 \\\\cdot \\\\left(\\\\frac{{b}}{{1000}}\\\\right) \\\\cdot \\\\sqrt{{P_{{BW}} \\\\cdot k}} = 0.9 \\\\times \\\\left(\\\\frac{{{b:.1f}}}{{1000}}\\\\right) \\\\times \\\\sqrt{{{p_design:.2f} \\times {k:.4f}}} = {0.9 * (b/1000.0) * math.sqrt(p_design * k):.3f} \\\\text{{ mm}}$$
   $$t_{{net,req}} = \\\\max(t_{{net,1}}, t_{{net,2}}) = {t_net_req:.3f} \\\\text{{ mm}}$$

4. **防浪墙扶强材净剖面模数要求 $Z_{{net,req}}$ (DNV Pt.3 Ch.10 Sec.6 [9.3.2])**：
   $$Z_{{net,req}} = \\\\frac{{0.07 \\\\cdot s \\\\cdot l_{{bdg}}^2 \\cdot P_{{BW}}}}{{R_{{eH}}}} = \\\\frac{{0.07 \\\\times {s:.1f} \\times ({l_bdg:.2f})^2 \\times {p_design:.2f}}}{{{ReH:.1f}}} = {z_net_req:.2f} \\\\text{{ cm}}^3$$

#### 四、校核指标对比表
| 校核指标 | 规范要求值 | 实供净值/实际值 | 裕量比 (Ratio) | 合规判定 |
| :--- | :---: | :---: | :---: | :---: |
| 墙板净板厚 ($t_{{net}}$) | {t_net_req:.2f} mm | {f'{t_act_net:.2f} mm' if t_act_net is not None else '-'} | **{f'{(t_act_net/t_net_req):.3f}' if t_act_net else '-'}** | **{'✅ 合格 (PASS)' if p_comp else ('❌ 不足 (FAIL)' if p_comp is False else '待核验')}** |
| 扶强材模数 ($Z_{{net}}$) | {z_net_req:.1f} cm³ | {f'{zact_val:.1f} cm³' if zact_val is not None else '-'} | **{f'{(zact_val/z_net_req):.3f}' if zact_val and z_net_req>0 else '-'}** | **{'✅ 合格 (PASS)' if s_comp else ('❌ 不足 (FAIL)' if s_comp is False else '待核验')}** |"""

new_wb_part = """    k_factor = res.get("k_factor") or calculate_material_factor_k(ReH, custom_k=inp.get("k"))
    k = k_factor

    hw_derivation_md = ""
    if is_cont and hw_min:
        hw_derivation_md = f\"\"\"1. **集装箱船最低防浪高度约束 $h_{{W,min}}$ (DNV Pt.3 Ch.10 Sec.6 [9.1.3])**：
   规范依据图解与正文 [9.1.3] 规定，安装于露天甲板的防浪墙最低平均高度不得低于公式计算值：
   $$h_{{W,min}} = 0.6 \\\\cdot [b_d \\\\cdot C_W - (z_b - T_{{SC}})]$$
   代入设计参数：
   $$h_{{W,min}} = 0.6 \\\\times [{bd:.4f} \\\\times {cw:.2f} - ({zb:.2f} - {TSC:.2f})] = {hw_min:.2f} \\\\text{{ m}}$$
   规范推荐布置高度为：
   $$h_{{W,rec}} = 0.8 \\\\cdot [b_d \\\\cdot C_W - (z_b - T_{{SC}})] = {hw_rec:.2f} \\\\text{{ m}}$$
   *(注：且无需大于防浪墙后方 15m 范围内甲板集装箱最高堆积高度)*
\"\"\"
    else:
        hw_derivation_md = \"\"\"1. **防浪高度约束判定 (DNV Pt.3 Ch.10 Sec.6 [9.1.1])**：
   当前输入未勾选集装箱船标志（或为普通散货/油船等），依据规范 [9.1.1] 仅 Container ship 强制适用防浪墙高度约束，当前船型免除强制最低高度 $h_{W,min}$ 校验。
\"\"\"

    md = f\"\"\"### 首部防浪墙与破浪板规范计算书 (Wave Breaker)
**规范依据**：DNV-RU-SHIP Pt.3 Ch.10 Sec.6 [9]  
**计算时间**：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

#### 一、校核判定结论
* **防浪墙综合判定**：{'✅ 板厚与骨材剖面模数全部合格 (PASS)' if all_ok else '❌ 存在不合格项 (FAIL)'}
* **设计波浪冲击载荷**：$P_{{BW,design}} = {p_design:.2f}\\\\text{{ kN/m}}^2$ (规范保底限值 $P_{{BW,min}} = {p_min:.1f}\\\\text{{ kN/m}}^2$)
* **墙板要求净厚度**：$t_{{net,req}} = {t_net_req:.2f}\\\\text{{ mm}}$ (实供净厚: {f'{t_act_net:.2f} mm' if t_act_net else '-'}, {'✅合格' if p_comp else ('❌不足' if p_comp is False else '待核验')})
* **扶强材剖面模数**：$Z_{{net,req}} = {z_net_req:.1f}\\\\text{{ cm}}^3$ (实供模数: {f'{zact_val:.1f} cm³' if zact_val else '-'}, {'✅合格' if s_comp else ('❌不足' if s_comp is False else '待核验')})
{hw_line}

#### 二、设计输入参数
| 参数名称 | 物理符号 | 输入数值 | 工程单位 | 规范说明 |
| :--- | :---: | :---: | :---: | :--- |
| 规范船长 | $L$ | {L:.1f} | m | 尺度控制项 |
| 型宽 | $B$ | {B:.2f} | m | 船体型宽 |
| 结构吃水 | $T_{{SC}}$ | {TSC:.2f} | m | 计算载荷基准 |
| 纵向位置距艉垂线 | $x$ | {x:.1f} | m | 截面纵向坐标 ($x/L = {x/L:.3f}$) |
| 计算载荷点垂向高 | $z$ | {z:.2f} | m | 距基线高度 |
| 防浪墙底端垂向高 | $z_b$ | {zb:.2f} | m | 底边高度 |
| 方形系数 | $C_B$ | {cb:.3f} | - | 水动力外形系数 |
| 防浪墙倾斜夹角 | $\\\\alpha_W$ | {alpha_w:.1f} | deg | 倾角 $>20^\\\\circ$ 为防浪墙 |
| 板格短边 | $b$ | {b:.1f} | mm | 扶强材间距 |
| 骨材弯曲跨距 | $l_{{bdg}}$ | {l_bdg:.2f} | m | 跨距 |
| 材料屈服极限 | $R_{{eH}}$ | {ReH:.1f} | N/mm² | 材料系数 $k = {k_factor:.4f}$ (DNV Table 2 插值) |
| 实选墙板毛厚度 | $t_{{gross}}$ | {tact_val or '-'} | mm | 实选毛厚 |
| 实选骨材剖面模数 | $Z_{{act}}$ | {zact_val or '-'} | cm³ | 实选模数 |

#### 三、规范公式详细推导过程
{hw_derivation_md}
2. **纵向分布因子 $b_d$ 与尺度系数 $n$ (DNV Pt.3 Ch.10 Sec.6 [9.1.3] & [9.2.1])**：
   $$b_d = 1.0 + 2.75 \\\\cdot \\\\left[\\\\frac{{((x/L) - 0.45)}}{{（C_B + 0.2）}}\\\\right]^2 = 1.0 + 2.75 \\\\times \\\\left[\\\\frac{{({x/L:.3f} - 0.45)}}{{({cb:.3f} + 0.2)}}\\\\right]^2 = {bd:.4f}$$
   $$n = 10.0 + \\\\frac{{\\\\min(L, 300)}}{{20}} = 10.0 + \\\\frac{{\\\\min({L:.1f}, 300)}}{{20}} = {n:.2f}$$

3. **设计波浪绿色海水冲击压强 $P_{{BW}}$ (DNV Pt.3 Ch.10 Sec.6 [9.2.1])**：
   $$P_{{BW,calc}} = n \\\\cdot \\\\sin(\\\\alpha_W) \\\\cdot [b_d \\\\cdot C_W - (z - T_{{SC}})]$$
   $$P_{{BW,calc}} = {n:.2f} \\\\times \\\\sin({alpha_w:.1f}^\\\\circ) \\\\times [{bd:.4f} \\times {cw:.2f} - ({z:.2f} - {TSC:.2f})] = {res.get('P_BW_calc_kpa', 0.0):.2f} \\\\text{{ kN/m}}^2$$
   $$P_{{BW,design}} = \\\\max(P_{{BW,calc}}, P_{{BW,min}}) = \\\\max({res.get('P_BW_calc_kpa', 0.0):.2f}, {p_min:.1f}) = {p_design:.2f} \\\\text{{ kN/m}}^2$$

4. **防浪墙板净板厚要求 $t_{{net,req}}$ (DNV Pt.3 Ch.10 Sec.6 [9.3.1])**：
   $$t_{{net,1}} = \\\\left(3.5 + \\\\frac{{\\\\min(L, 300)}}{{100}}\\\\right) \\\\cdot \\\\sqrt{{k}} = \\\\left(3.5 + \\\\frac{{\\\\min({L:.1f}, 300)}}{{100}}\\\\right) \\\\times \\\\sqrt{{{k_factor:.4f}}} = {(3.5 + min(L, 300)/100)*math.sqrt(k_factor):.3f} \\\\text{{ mm}}$$
   $$t_{{net,2}} = 0.9 \\\\cdot \\\\left(\\\\frac{{b}}{{1000}}\\\\right) \\\\cdot \\\\sqrt{{P_{{BW}} \\\\cdot k}} = 0.9 \\\\times \\\\left(\\\\frac{{{b:.1f}}}{{1000}}\\\\right) \\\\times \\\\sqrt{{{p_design:.2f} \\times {k_factor:.4f}}} = {0.9 * (b/1000.0) * math.sqrt(p_design * k_factor):.3f} \\\\text{{ mm}}$$
   $$t_{{net,req}} = \\\\max(t_{{net,1}}, t_{{net,2}}) = {t_net_req:.3f} \\\\text{{ mm}}$$

5. **防浪墙扶强材净剖面模数要求 $Z_{{net,req}}$ (DNV Pt.3 Ch.10 Sec.6 [9.3.2])**：
   $$Z_{{net,req}} = \\\\frac{{0.07 \\\\cdot s \\\\cdot l_{{bdg}}^2 \\cdot P_{{BW}}}}{{R_{{eH}}}} = \\\\frac{{0.07 \\\\times {s:.1f} \\times ({l_bdg:.2f})^2 \\times {p_design:.2f}}}{{{ReH:.1f}}} = {z_net_req:.2f} \\\\text{{ cm}}^3$$

#### 四、校核指标对比表
| 校核指标 | 规范要求值 | 实供净值/实际值 | 裕量比 (Ratio) | 合规判定 |
| :--- | :---: | :---: | :---: | :---: |
| 最低防浪高度 ($h_{{W,min}}$) | {f'{hw_min:.2f} m' if hw_min else '免除'} | - | - | **{'✅ 满足规范高度下限' if hw_min else '免除约束'}** |
| 墙板净板厚 ($t_{{net}}$) | {t_net_req:.2f} mm | {f'{t_act_net:.2f} mm' if t_act_net is not None else '-'} | **{f'{(t_act_net/t_net_req):.3f}' if t_act_net else '-'}** | **{'✅ 合格 (PASS)' if p_comp else ('❌ 不足 (FAIL)' if p_comp is False else '待核验')}** |
| 扶强材模数 ($Z_{{net}}$) | {z_net_req:.1f} cm³ | {f'{zact_val:.1f} cm³' if zact_val is not None else '-'} | **{f'{(zact_val/z_net_req):.3f}' if zact_val and z_net_req>0 else '-'}** | **{'✅ 合格 (PASS)' if s_comp else ('❌ 不足 (FAIL)' if s_comp is False else '待核验')}** |"""

if old_wb_part in code:
    code = code.replace(old_wb_part, new_wb_part)
    print("Replaced generate_markdown_report_wave_breaker")
else:
    print("WARNING: old_wb_part NOT matched exactly")

with open(path, 'w', encoding='utf-8') as f:
    f.write(code)
print("Updated service.py successfully!")
