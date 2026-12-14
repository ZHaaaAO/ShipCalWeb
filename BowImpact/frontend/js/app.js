/**
 * Bow Impact Application Frontend Controller
 * 遵循现代扁平化与纯白 UI 规范，支持单工况规范报告/表格即时生成与多工况 Excel 批量转置矩阵对比分析
 */
(function () {
    let currentTab = 'pressure';
    const lastCalculations = {};
    const batchResultsStore = {};
    const batchViewModes = {
        pressure: 'transposed',
        plating: 'transposed',
        stiffener: 'transposed',
        psm: 'transposed',
    };

    const SUBMODULE_TITLES = {
        pressure: "艏部外飘砰击压力计算书 (Bow Impact Pressure)",
        plating: "艏部外板厚度校核计算书 (Bow Plating Scantling)",
        stiffener: "艏部纵骨与撑板校核计算书 (Bow Stiffener & Stay)",
        psm: "艏部强框架 PSM 尺寸校核计算书 (Bow PSM Scantling)",
    };

    /**
     * 规范参数元数据字典 (覆盖全模块设计输入、计算输出与求解状态)
     */
    const PARAM_METADATA = {
        pressure: {
            L: { name: "规范船长 L", symbol: "L", desc: "DNV 规范计算船长 (Rule Length, 垂线间长 L_pp)", unit: "m", group: "input" },
            B: { name: "型宽 B", symbol: "B", desc: "船体型宽 (Moulded Breadth)", unit: "m", group: "input" },
            T_sc: { name: "结构吃水 T_sc", symbol: "T_sc", desc: "设计满载结构吃水 (Scantling Draught)", unit: "m", group: "input" },
            T_lc: { name: "营运吃水 T_lc", symbol: "T_lc", desc: "校核工况营运吃水 (Operating Draught)", unit: "m", group: "input" },
            V: { name: "服务航速 V", symbol: "V", desc: "船舶设计服务航速 (Service Speed)", unit: "kn", group: "input" },
            fr: { name: "航区折减系数 f_R", symbol: "f_R", desc: "DNV 航区折减系数 (全球航区 R0=1.0 / 近海 R2=0.8 / 沿海 R3=0.7 / 遮蔽 R4=0.6)", unit: "-", group: "input" },
            ho: { name: "垂向计算高度 ho", symbol: "h_o", desc: "静水吃水线以上计算点垂向垂直距离", unit: "m", group: "input" },
            alpha: { name: "外板外飘角 α", symbol: "α", desc: "船体横剖面外板与水平面夹角 (Flare Angle)", unit: "deg", group: "input" },
            beta: { name: "水线进入角 β", symbol: "β", desc: "艏部水线切线与中纵剖面夹角 (Entry Angle)", unit: "deg", group: "input" },
            fbk: { name: "舭龙骨配置 f_BK", symbol: "f_BK", desc: "舭龙骨折减系数 (设置:1.0 / 未设:1.2)", unit: "-", group: "input" },
            GM: { name: "初稳性高 GM", symbol: "GM", desc: "横稳心高度 (填0为系统根据主尺度 0.07B 自动估算)", unit: "m", group: "input" },
            kr: { name: "横摇回转半径 kr", symbol: "k_r", desc: "横摇惯性半径 (填0为系统自动估算 0.39B)", unit: "m", group: "input" },
            fp_type: { name: "载荷工况系数 f_ps", symbol: "f_ps", desc: "极值海况取 1.0，压载水更换取 0.8", unit: "-", group: "input" },

            res_P_FB: { name: "砰击设计压力 P_FB", symbol: "P_FB", desc: "DNV Pt.3 Ch.4 Sec.5 [2.1] P_FB = C·(2.2 + Cf)·V_term", unit: "kN/m²", group: "result" },
            res_Cw: { name: "波浪特征系数 C_W", symbol: "C_W", desc: "根据船长 L 规范分段公式确定的波浪特征系数", unit: "-", group: "result" },
            res_C: { name: "垂向衰减影响系数 C", symbol: "C", desc: "C = max(0, min(1.0, 0.18·(fR·Cw - 0.5·ho)))", unit: "-", group: "result" },
            res_C_raw: { name: "垂向衰减未截断值 C_raw", symbol: "C_raw", desc: "0.18·(fR·Cw - 0.5·ho) 原始计算值", unit: "-", group: "result" },
            res_Cf: { name: "空间外飘影响系数 C_f", symbol: "C_f", desc: "Cf = max(0, min(10.0, 1.5·tan(α_eff)))", unit: "-", group: "result" },
            res_alpha_eff_deg: { name: "合成有效外飘角 α_eff", symbol: "α_eff", desc: "α_eff = α + γ，计入运动姿态后空间有效外飘角", unit: "deg", group: "result" },
            res_alpha_eff: { name: "合成有效外飘角 α_eff", symbol: "α_eff", desc: "α_eff = α + γ，计入运动姿态后空间有效外飘角", unit: "deg", group: "result" },
            res_gamma: { name: "运动姿态耦合角 γ", symbol: "γ", desc: "γ = 0.4·(θ·cosβ + φ·sinβ) 横纵摇耦合姿态角", unit: "deg", group: "result" },
            res_T_theta: { name: "横摇自然固有周期 T_θ", symbol: "T_θ", desc: "T_θ = 2.3·π·kr / √(g·GM) 船舶横摇固有周期", unit: "s", group: "result" },
            res_theta: { name: "横摇角特征幅值 θ", symbol: "θ", desc: "DNV 规范横摇特征角幅值", unit: "deg", group: "result" },
            res_T_phi: { name: "纵摇自然固有周期 T_φ", symbol: "T_φ", desc: "T_φ = √(2·π·λ_φ / g) 船舶纵摇固有周期", unit: "s", group: "result" },
            res_phi: { name: "纵摇角特征幅值 φ", symbol: "φ", desc: "DNV 规范纵摇特征角幅值", unit: "deg", group: "result" },
            res_Vterm: { name: "速度与尺度综合项 V_term", symbol: "V_term", desc: "V_term = (0.4·V·sinβ + 0.6·√L)²", unit: "-", group: "result" },
            res_GM: { name: "校核初稳性高 GM", symbol: "GM", desc: "规范校验后初稳心高度 (GM ≥ 0.05·B)", unit: "m", group: "result" },
            res_kr: { name: "横摇惯性半径 kr", symbol: "k_r", desc: "实际采用横摇回转半径 (0.39·B)", unit: "m", group: "result" },
            res_fr: { name: "航区系数 f_R", symbol: "f_R", desc: "航区折减系数实际取值", unit: "-", group: "result" },
            res_fbk: { name: "舭龙骨系数 f_BK", symbol: "f_BK", desc: "实际舭龙骨折减系数 (1.0 / 1.2)", unit: "-", group: "result" },
            res_fp: { name: "载荷概率系数 f_ps", symbol: "f_ps", desc: "极值海况取 1.0，压载水更换取 0.8", unit: "-", group: "result" },
            res_fp_desc: { name: "工况评估说明", symbol: "-", desc: "DNV 规范载荷工况情景说明", unit: "-", group: "status" },
        },

        plating: {
            P_FB: { name: "基础设计砰击压力 P_FB", symbol: "P_FB", desc: "外飘砰击设计载荷 (可从模块一计算结果直接导入)", unit: "kN/m²", group: "input" },
            member_type: { name: "构件类型", symbol: "-", desc: "side_shell: 舷侧外板/船底 / bulwark: 舷墙板格 (压力折减50%)", unit: "-", group: "input" },
            curvature_type: { name: "板格形态", symbol: "-", desc: "Flat plate: 平板格 / Curved plate: 曲面板格", unit: "-", group: "input" },
            R_curve: { name: "曲面板曲率半径 R", symbol: "R", desc: "曲面板格外板局部外凸曲率半径", unit: "mm", group: "input" },
            b: { name: "板格短边/肋距 b", symbol: "b", desc: "骨材布置间距或肋距之短边尺寸", unit: "mm", group: "input" },
            a: { name: "板格长边/肋跨 a", symbol: "a", desc: "强支承或肋跨之间板格长边跨距尺寸", unit: "mm", group: "input" },
            ReH: { name: "屈服极限 ReH", symbol: "R_eH", desc: "船体钢材规定标准屈服强度 (如 NV-A/NV-36)", unit: "N/mm²", group: "input" },
            Cd: { name: "许用应力系数 Cd", symbol: "C_d", desc: "DNV 极限承载许用弯曲应力折减系数 (默认1.5)", unit: "-", group: "input" },
            t_corr: { name: "腐蚀裕量 t_corr", symbol: "t_corr", desc: "DNV 规范规定耐腐蚀补偿增厚", unit: "mm", group: "input" },
            t_provided_gross: { name: "实际提供设计毛厚度", symbol: "t_act", desc: "设计实际选用的钢板毛厚度规格", unit: "mm", group: "input" },

            res_P_pl: { name: "板格计算设计压力 P_pl", symbol: "P_pl", desc: "板格实际计算压力 (舷墙按 0.5·P_FB 折减)", unit: "kN/m²", group: "result" },
            res_t_net: { name: "要求最小净厚度 t_net", symbol: "t_net", desc: "0.0158·ka·b·√(P_pl/(Cd·ReH)) 规范抗砰击净厚", unit: "mm", group: "result" },
            res_t_gross_req: { name: "要求最小毛厚度 t_req", symbol: "t_gross,req", desc: "净厚度与腐蚀裕量之和 (t_net + t_corr)", unit: "mm", group: "result" },
            res_k_a1: { name: "曲率/长宽比项 ka1", symbol: "k_a1", desc: "平板 1.10 / 曲板 clamp(1.95·(b/R)^0.25, 1.10, 1.16)", unit: "-", group: "result" },
            res_k_a2: { name: "长宽比修正项 ka2", symbol: "k_a2", desc: "板格长宽比项 ka2 = clamp(b/a, 0.4, 1.0)", unit: "-", group: "result" },
            res_k_a: { name: "长宽比与曲率综合系数 ka", symbol: "k_a", desc: "综合系数 ka = (ka1 - 0.25·ka2)²", unit: "-", group: "result" },
            res_ratio: { name: "板厚安全裕量比", symbol: "t_act/t_req", desc: "实际提供毛厚度 / 要求最小毛厚度", unit: "-", group: "result" },
            res_is_compliant: { name: "板厚校核结论 (Pass/Fail)", symbol: "-", desc: "实际厚度是否满足 DNV Pt.3 Ch.10 Sec.1 [3.2]", unit: "判定", group: "result" },
            res_notes: { name: "规范校核说明", symbol: "-", desc: "有效压力折减、板格形态与评定说明", unit: "-", group: "status" },
        },

        stiffener: {
            stiffener_type: { name: "构件形式", symbol: "-", desc: "stiffener: 普通外板骨材 / stay: 舷墙撑板", unit: "-", group: "input" },
            P_FB: { name: "设计砰击压力 P_FB", symbol: "P_FB", desc: "来自模块一或设计输入的外飘砰击设计载荷", unit: "kN/m²", group: "input" },
            s: { name: "骨材/撑板间距 s", symbol: "s", desc: "纵骨布置间距或撑板布置间距", unit: "mm", group: "input" },
            l_st: { name: "撑板高度/跨长 l_st", symbol: "l_st", desc: "舷墙撑板根部至顶部有效受力高度", unit: "mm", group: "input" },
            l_bdg: { name: "弯曲跨距 l_bdg", symbol: "l_bdg", desc: "两端主支撑或强肋骨之间的有效弯曲跨长", unit: "mm", group: "input" },
            l_shr: { name: "剪切跨距 l_shr", symbol: "l_shr", desc: "扣除端部加强肘板后的有效剪切受力跨长", unit: "mm", group: "input" },
            profile_type: { name: "型材截面类型", symbol: "-", desc: "bulb(球扁钢), t(焊接T型), angle(角钢), flat_bar(扁钢)", unit: "-", group: "input" },
            h_w: { name: "腹板高度 h_w", symbol: "h_w", desc: "骨材型材腹板全高尺寸", unit: "mm", group: "input" },
            b_f: { name: "面板宽度 b_f", symbol: "b_f", desc: "T型或角钢翼缘面板全宽", unit: "mm", group: "input" },
            t_f: { name: "面板净厚度 t_f", symbol: "t_f", desc: "T型或角钢翼缘面板净厚度", unit: "mm", group: "input" },
            d_shr: { name: "有效剪切深度 d_shr", symbol: "d_shr", desc: "骨材截面有效抗剪剪切深度", unit: "mm", group: "input" },
            t_p: { name: "附连带板净厚 t_p", symbol: "t_p", desc: "骨材相连船体外板净厚度", unit: "mm", group: "input" },
            n_s: { name: "端部支承系数 n_s", symbol: "n_s", desc: "端部固支取2.0，一端固支取1.0，简支取0.0", unit: "-", group: "input" },
            f_pl: { name: "塑性弯矩系数 f_pl", symbol: "f_pl", desc: "f_pl = 8·(1 + n_s/2)", unit: "-", group: "input" },
            f_shr: { name: "剪切分布系数 f_shr", symbol: "f_shr", desc: "端部剪力分布系数 (连续支承取0.7)", unit: "-", group: "input" },
            phi_w_deg: { name: "腹板倾角 phi_w", symbol: "φ_w", desc: "腹板与外板带板夹角 (垂直安装取90°)", unit: "deg", group: "input" },
            has_tripping_bracket: { name: "防倾肘板配置", symbol: "-", desc: "是否设置防倾倒肘板 (Tripping Bracket)", unit: "-", group: "input" },
            ReH: { name: "钢材屈服极限 ReH", symbol: "R_eH", desc: "型材材料规定屈服极限强度", unit: "N/mm²", group: "input" },
            t_corr: { name: "腐蚀裕量 t_corr", symbol: "t_corr", desc: "DNV 骨材构件腐蚀补偿增厚", unit: "mm", group: "input" },
            t_wa: { name: "实际腹板净厚 t_wa", symbol: "t_wa", desc: "设计实际提供的骨材腹板净厚度", unit: "mm", group: "input" },
            Z_pl_act: { name: "实际提供塑性模数", symbol: "Z_pl,act", desc: "骨材实际提供或推导的有效净塑性剖面模数", unit: "cm³", group: "input" },
            Z_act: { name: "实际提供撑板模数", symbol: "Z_act", desc: "舷墙撑板实际提供的弹性截面模数", unit: "cm³", group: "input" },

            res_is_stay: { name: "构件类型形态", symbol: "-", desc: "true: 舷墙撑板 / false: 普通纵骨", unit: "-", group: "result" },
            res_P_st: { name: "撑板砰击载荷 P_st", symbol: "P_st", desc: "舷墙撑板砰击压力折减 (P_st = 0.5·P_FB)", unit: "kN/m²", group: "result" },
            res_Z_stay_req: { name: "撑板要求截面模数", symbol: "Z_stay,req", desc: "按悬臂梁根部弯矩计算要求弹性剖面模数", unit: "cm³", group: "result" },
            res_t_w_req: { name: "腹板要求净厚度 tw_req", symbol: "t_w,req", desc: "抗剪承载与局部屈曲防止最小净厚度", unit: "mm", group: "result" },
            res_t_w_compliant: { name: "腹板厚度校核判定", symbol: "-", desc: "实际腹板厚度是否达到规范要求", unit: "判定", group: "result" },
            res_ratio_tw: { name: "腹板厚度裕量比", symbol: "t_wa/t_w,req", desc: "实际腹板净厚 / 要求最小腹板净厚", unit: "-", group: "result" },
            res_Z_pl_req: { name: "要求塑性模数 Z_pl_req", symbol: "Z_pl,req", desc: "DNV Pt.3 Ch.10 Sec.1 [3.3.1] 塑性抗弯剖面模数要求", unit: "cm³", group: "result" },
            res_Z_compliant: { name: "截面模数校核判定", symbol: "-", desc: "实际剖面模数是否达到规范要求", unit: "判定", group: "result" },
            res_ratio_Z: { name: "截面模数裕量比", symbol: "Z_act/Z_req", desc: "实际提供模数 / 规范要求模数", unit: "-", group: "result" },
            res_Z_pl_calc: { name: "截面推导塑性模数", symbol: "Z_pl,calc", desc: "由型材截面按 DNV Pt.3 Ch.3 Sec.1 [1.4.5] 理论推导值", unit: "cm³", group: "result" },
            res_notes: { name: "校核详细说明", symbol: "-", desc: "规范计算公式、端部约束与受力条款说明", unit: "-", group: "status" },
        },

        psm: {
            P_FB: { name: "设计砰击压力 P_FB", symbol: "P_FB", desc: "主要支撑构件承受的外飘砰击设计载荷", unit: "kN/m²", group: "input" },
            l_1: { name: "相邻主跨距 l1", symbol: "l_1", desc: "PSM 一侧相邻主支承构件跨度", unit: "m", group: "input" },
            l_2: { name: "相邻主跨距 l2", symbol: "l_2", desc: "PSM 另一侧相邻主支承构件跨度", unit: "m", group: "input" },
            l_bdg: { name: "有效弯曲跨长 l_bdg", symbol: "l_bdg", desc: "强框架主构件有效弯曲受力跨距", unit: "m", group: "input" },
            l_shr: { name: "有效剪切跨长 l_shr", symbol: "l_shr", desc: "强框架主构件有效剪切受力跨距", unit: "m", group: "input" },
            b_panel: { name: "无支撑面板宽 b_panel", symbol: "b_panel", desc: "腹板面板或带板未加筋宽度 (屈曲板格短边 b)", unit: "mm", group: "input" },
            f_bdg: { name: "端部弯矩系数 f_bdg", symbol: "f_bdg", desc: "主框架端部约束弯矩分布系数 (强制下限 >= 10.0)", unit: "-", group: "input" },
            f_shr: { name: "剪力系数 f_shr", symbol: "f_shr", desc: "主框架剪力支承分布系数 (通常取 0.50)", unit: "-", group: "input" },
            ReH: { name: "屈服极限 ReH", symbol: "R_eH", desc: "强框架材料规定屈服极限强度", unit: "N/mm²", group: "input" },
            h_w: { name: "腹板高度 h_w", symbol: "h_w", desc: "强框架腹板全高尺寸", unit: "mm", group: "input" },
            t_w_act: { name: "实际提供腹板净厚", symbol: "t_w,act", desc: "强框架腹板实际提供净厚度", unit: "mm", group: "input" },
            t_f: { name: "面板净厚度 t_f", symbol: "t_f", desc: "强框架翼缘面板净厚度", unit: "mm", group: "input" },
            t_p: { name: "附连带板净厚度 t_p", symbol: "t_p", desc: "相连船体外板有效净厚度", unit: "mm", group: "input" },
            A_shr_off: { name: "实际提供剪切面积", symbol: "A_shr,off", desc: "强框架截面实际有效剪切截面积", unit: "cm²", group: "input" },
            Z_off: { name: "实际提供截面模数", symbol: "Z_off", desc: "强框架截面实际抗弯剖面模数", unit: "cm³", group: "input" },

            // 腹板局部屈曲参数 (Sec.3.3.4)
            h: { name: "PSM构件全高 h", symbol: "h", desc: "强构件全高尺寸 (默认与腹板高一致)", unit: "mm", group: "input" },
            h_p: { name: "开孔/缺口高度 h_p", symbol: "h_p", desc: "骨材穿过处的开孔或缺口高度尺寸", unit: "mm", group: "input" },
            phi_s_deg: { name: "外板外倾角 φ_s", symbol: "φ_s", desc: "舷侧外板与水平面夹角 (外倾角)", unit: "deg", group: "input" },
            phi_w_deg: { name: "腹板与带板夹角 φ_w", symbol: "φ_w", desc: "腹板与外板带板夹角 (垂直安装为90°)", unit: "deg", group: "input" },
            S_b: { name: "外板载荷宽度 S_b", symbol: "S_b", desc: "骨材支撑跨距或外板载荷分担宽度", unit: "m", group: "input" },
            a_panel: { name: "腹板板格长边 a", symbol: "a", desc: "PSM腹板局部板格长边跨度", unit: "mm", group: "input" },
            A_ns_x: { name: "x向防屈曲筋面积", symbol: "A_ns,x", desc: "沿x向腹板防屈曲加强筋截面净面积", unit: "mm²", group: "input" },
            A_ns_y: { name: "y向防屈曲筋面积", symbol: "A_ns,y", desc: "沿y向腹板防屈曲加强筋截面净面积", unit: "mm²", group: "input" },

            res_P_PSM: { name: "PSM 计算砰击压力", symbol: "P_PSM", desc: "主要支撑构件受力折减 (0.4·P_FB)", unit: "kN/m²", group: "result" },
            res_S: { name: "主支撑有效载荷间距", symbol: "S", desc: "有效承载带宽度 S = (l1 + l2)/2", unit: "m", group: "result" },
            res_t_w_req: { name: "腹板要求净厚度 tw_req", symbol: "t_w,req", desc: "抗剪承载与抗局部屈曲最小厚度", unit: "mm", group: "result" },
            res_t_w_min: { name: "腹板最小防失稳净厚度", symbol: "t_w,min", desc: "防止腹板局部失稳最小净厚度 (b_panel/75)·√(ReH/235)", unit: "mm", group: "result" },
            res_tw_compliant: { name: "腹板厚度校核判定", symbol: "-", desc: "实际腹板厚度是否达到要求", unit: "判定", group: "result" },
            res_A_shr_0: { name: "基准剪切面积 A_shr-0", symbol: "A_shr-0", desc: "垂直基准截面抗剪面积 (hw + tf + tp)·tw·10⁻²", unit: "cm²", group: "result" },
            res_A_shr_req: { name: "要求有效剪切面积 A_shr", symbol: "A_shr,req", desc: "Q_FB / (0.5·tau_eH) 剪切面积要求", unit: "cm²", group: "result" },
            res_A_shr_compliant: { name: "剪切面积校核判定", symbol: "-", desc: "实际剪切截面积是否满足规范", unit: "判定", group: "result" },
            res_Z_req: { name: "要求剖面模数 Z_req", symbol: "Z_req", desc: "M_FB / (0.75·ReH) 弯曲截面模数要求", unit: "cm³", group: "result" },
            res_Z_compliant: { name: "剖面模数校核判定", symbol: "-", desc: "实际截面模数是否满足规范", unit: "判定", group: "result" },
            res_stress_compliant: { name: "综合强度校核判定", symbol: "-", desc: "剪切与弯曲综合强度判定", unit: "判定", group: "result" },
            res_sigma_act: { name: "实际弯曲正应力 σ_act", symbol: "σ_act", desc: "PSM 实际计算正应力", unit: "N/mm²", group: "result" },
            res_sigma_perm: { name: "许用弯曲正应力 σ_perm", symbol: "σ_perm", desc: "规范许用弯曲应力 0.75·ReH", unit: "N/mm²", group: "result" },
            res_tau_act: { name: "实际剪切切应力 τ_act", symbol: "τ_act", desc: "PSM 实际计算剪应力", unit: "N/mm²", group: "result" },
            res_tau_perm: { name: "许用剪切切应力 τ_perm", symbol: "τ_perm", desc: "规范许用剪切应力 0.50·tau_eH", unit: "N/mm²", group: "result" },
            res_buckling_stress_x: { name: "腹板x向局部屈曲应力", symbol: "σ_x", desc: "PSM腹板沿x向局部板格屈曲压应力 (Sec.3.3.4)", unit: "N/mm²", group: "result" },
            res_buckling_stress_y: { name: "腹板y向局部屈曲应力", symbol: "σ_y", desc: "PSM腹板沿y向局部板格屈曲压应力 (Sec.3.3.4)", unit: "N/mm²", group: "result" },
            res_fp_buckling: { name: "开孔有效高度折减系数", symbol: "f_p", desc: "腹板开孔折减系数 (h - hp)/h", unit: "-", group: "result" },
            res_notes: { name: "规范校核说明", symbol: "-", desc: "PSM 规范计算依据与条款评定", unit: "-", group: "status" },
        },

        common: {
            _batch_status: { name: "批量计算状态", symbol: "-", desc: "后台数据解析与算法求解状态", unit: "-", group: "status" },
            _batch_index: { name: "工况序号", symbol: "#", desc: "输入文件行号", unit: "#", group: "status" },
        }
    };

    /**
     * 标准型材库预设规格映射表
     */
    const PRESET_PROFILES = {
        hp160x7: { type: 'bulb', hw: 160, twa: 7.0, d_shr: 160, bf: 0, tf: 0 },
        hp180x8: { type: 'bulb', hw: 180, twa: 8.0, d_shr: 180, bf: 0, tf: 0 },
        hp200x9: { type: 'bulb', hw: 200, twa: 9.0, d_shr: 200, bf: 0, tf: 0 },
        hp200x10: { type: 'bulb', hw: 200, twa: 10.0, d_shr: 200, bf: 0, tf: 0 },
        hp220x10: { type: 'bulb', hw: 220, twa: 10.0, d_shr: 220, bf: 0, tf: 0 },
        hp240x10: { type: 'bulb', hw: 240, twa: 10.0, d_shr: 240, bf: 0, tf: 0 },
        hp240x12: { type: 'bulb', hw: 240, twa: 12.0, d_shr: 240, bf: 0, tf: 0 },
        hp260x10: { type: 'bulb', hw: 260, twa: 10.0, d_shr: 260, bf: 0, tf: 0 },
        hp280x11: { type: 'bulb', hw: 280, twa: 11.0, d_shr: 280, bf: 0, tf: 0 },
        hp300x11: { type: 'bulb', hw: 300, twa: 11.0, d_shr: 300, bf: 0, tf: 0 },
        hp340x12: { type: 'bulb', hw: 340, twa: 12.0, d_shr: 340, bf: 0, tf: 0 },
        hp370x13: { type: 'bulb', hw: 370, twa: 13.0, d_shr: 370, bf: 0, tf: 0 },
        hp400x14: { type: 'bulb', hw: 400, twa: 14.0, d_shr: 400, bf: 0, tf: 0 },
        t200x100x8x10: { type: 't', hw: 200, twa: 8.0, bf: 100, tf: 10.0, d_shr: 200 },
        t250x120x9x12: { type: 't', hw: 250, twa: 9.0, bf: 120, tf: 12.0, d_shr: 250 },
        t300x150x10x14: { type: 't', hw: 300, twa: 10.0, bf: 150, tf: 14.0, d_shr: 300 },
        t350x150x11x15: { type: 't', hw: 350, twa: 11.0, bf: 150, tf: 15.0, d_shr: 350 },
        t400x150x11x16: { type: 't', hw: 400, twa: 11.0, bf: 150, tf: 16.0, d_shr: 400 },
        l150x90x9x12: { type: 'angle', hw: 150, twa: 9.0, bf: 90, tf: 12.0, d_shr: 150 },
        l200x90x9x14: { type: 'angle', hw: 200, twa: 9.0, bf: 90, tf: 14.0, d_shr: 200 },
        fb150x10: { type: 'flat_bar', hw: 150, twa: 10.0, bf: 0, tf: 0, d_shr: 150 },
        fb180x12: { type: 'flat_bar', hw: 180, twa: 12.0, bf: 0, tf: 0, d_shr: 180 },
        fb200x12: { type: 'flat_bar', hw: 200, twa: 12.0, bf: 0, tf: 0, d_shr: 200 },
    };

    function getParamMeta(key, tab) {
        if (PARAM_METADATA.common && PARAM_METADATA.common[key]) {
            return PARAM_METADATA.common[key];
        }
        const tabMeta = PARAM_METADATA[tab] || {};
        if (tabMeta[key]) {
            return tabMeta[key];
        }
        // 兼容去掉 res_ 前缀的情况
        const strippedKey = key.replace(/^res_/, '');
        if (tabMeta[strippedKey]) {
            const found = tabMeta[strippedKey];
            return {
                name: found.name,
                symbol: found.symbol || strippedKey,
                desc: found.desc,
                unit: found.unit,
                group: key.startsWith('res_') ? 'result' : found.group
            };
        }
        // 智能单位推测兜底
        let unit = "-";
        const k_low = key.toLowerCase();
        if (k_low.endsWith(("_deg", "alpha", "beta", "gamma", "theta", "phi"))) unit = "deg";
        else if (k_low.includes("p_fb") || k_low.includes("p_pl") || k_low.includes("p_st") || k_low.includes("press")) unit = "kN/m²";
        else if (k_low.includes("t_net") || k_low.includes("t_w") || k_low.includes("t_gross") || k_low.includes("h_w") || k_low.includes("b_f") || k_low.includes("t_f") || k_low.includes("d_shr")) unit = "mm";
        else if (k_low.includes("ashr") || k_low.includes("area")) unit = "cm²";
        else if (k_low.includes("z_") || k_low.includes("modulus")) unit = "cm³";
        else if (k_low.includes("reh") || k_low.includes("stress")) unit = "N/mm²";

        return {
            name: key.replace(/^res_/, ''),
            symbol: key.replace(/^res_/, ''),
            desc: `参数代码: ${key}`,
            unit: unit,
            group: key.startsWith('res_') ? 'result' : (key.startsWith('_') ? 'status' : 'input')
        };
    }

    function formatDisplayValue(key, val) {
        if (val === null || val === undefined || val === '') return '<span style="color:#94a3b8;">-</span>';
        if (key === '_batch_status') {
            return val === 'SUCCESS'
                ? '<span class="status-badge status-success">SUCCESS</span>'
                : `<span class="status-badge status-error" title="${val}">ERROR</span>`;
        }
        if (key === 'is_stay' || key === 'res_is_stay') {
            return val ? '舷墙撑板 (Bulwark Stay)' : '普通外板骨材 (Shell Stiffener)';
        }
        if (typeof val === 'boolean' || key.includes('compliant') || key.endsWith('_pass')) {
            return val
                ? '<span class="status-badge status-success">✔ 合格 (PASS)</span>'
                : '<span class="status-badge status-error">✘ 不合格 (FAIL)</span>';
        }
        if (key === 'member_type') {
            if (val === 'side_shell') return '舷侧外板 (side_shell)';
            if (val === 'bulwark') return '舷墙板格 (bulwark)';
        }
        if (key === 'curvature_type') {
            if (val === 'Flat plate') return '平板格 (Flat plate)';
            if (String(val).includes('Curved')) return '曲面板格 (Curved)';
        }
        if (key === 'profile_type') {
            if (val === 'bulb') return '球扁钢 (Bulb)';
            if (val === 't') return '焊接T型 (T-bar)';
            if (val === 'angle') return '角钢 (Angle)';
            if (val === 'flat_bar') return '扁钢 (Flat Bar)';
        }
        if (key === 'stiffener_type') {
            if (val === 'stiffener') return '普通纵骨 (Stiffener)';
            if (val === 'stay') return '舷墙撑板 (Bulwark Stay)';
        }
        if (typeof val === 'number') {
            return Number.isInteger(val) ? val : Number(val.toFixed(3));
        }
        return String(val);
    }

    // 初始化事件绑定
    document.addEventListener('DOMContentLoaded', () => {
        initTabs();
        initSubTabs();
        initPlatingFormControls();
        initStiffenerFormControls();
        initPSMFormControls();
        initBatchToggleButtons();
        initActions();
        initExportReportButtons();
        initPfbSync();
        initDropZones();
        // 自动执行一次初始计算，让用户进入页面就能看到规范计算报告
        runCurrentCalculation();
    });

    function initTabs() {
        const tabBtns = document.querySelectorAll('.nav-tab-item');
        tabBtns.forEach(btn => {
            btn.addEventListener('click', () => {
                tabBtns.forEach(b => b.classList.remove('active'));
                document.querySelectorAll('.tab-pane').forEach(p => p.classList.remove('active'));

                btn.classList.add('active');
                currentTab = btn.getAttribute('data-tab');
                const pane = document.getElementById(`tab-${currentTab}`);
                if (pane) {
                    pane.classList.add('active');
                    const subTabBtns = pane.querySelectorAll('.sub-tab-btn');
                    const subTabContents = pane.querySelectorAll('.sub-tab-content');
                    subTabBtns.forEach((b, idx) => {
                        b.classList.toggle('active', idx === 0);
                    });
                    subTabContents.forEach(c => {
                        c.classList.toggle('active', c.id === `report-${currentTab}`);
                    });
                }

                const btnExportExcel = document.getElementById('btn-export-excel');
                if (btnExportExcel) {
                    btnExportExcel.disabled = !(batchResultsStore[currentTab] && batchResultsStore[currentTab].length > 0);
                }

                if (!lastCalculations[currentTab]) {
                    runCurrentCalculation();
                } else {
                    const cached = lastCalculations[currentTab];
                    const reportContainer = document.getElementById(`report-container-${currentTab}`);
                    if (cached.result && cached.result.report_md && reportContainer && window.MarkdownRenderer) {
                        const html = window.MarkdownRenderer.render(cached.result.report_md, reportContainer);
                        reportContainer.innerHTML = html;
                    }
                }
            });
        });
    }

    function initSubTabs() {
        document.addEventListener('click', (e) => {
            const btn = e.target.closest('.sub-tab-btn');
            if (!btn) return;
            const parentBar = btn.closest('.card-body');
            if (!parentBar) return;

            const targetId = btn.getAttribute('data-target');
            parentBar.querySelectorAll('.sub-tab-btn').forEach(b => b.classList.remove('active'));
            parentBar.querySelectorAll('.sub-tab-content').forEach(c => c.classList.remove('active'));

            btn.classList.add('active');
            const targetContent = document.getElementById(targetId);
            if (targetContent) targetContent.classList.add('active');

            if (targetId && targetId.startsWith('report-')) {
                const tabKey = targetId.replace('report-', '');
                const reportEl = document.getElementById(`report-container-${tabKey}`);
                const cached = lastCalculations[tabKey];
                if (cached && cached.result && cached.result.report_md && reportEl && window.MarkdownRenderer) {
                    const html = window.MarkdownRenderer.render(cached.result.report_md, reportEl);
                    reportEl.innerHTML = html;
                }
            }
        });
    }

    function initPlatingFormControls() {
        const curvSelect = document.getElementById('pl-curvature_type');
        const rGroup = document.getElementById('pl-group-rcurve');
        if (curvSelect && rGroup) {
            curvSelect.addEventListener('change', () => {
                const val = curvSelect.value;
                if (val.includes('Curved') || val.includes('曲面')) {
                    rGroup.style.display = 'block';
                } else {
                    rGroup.style.display = 'none';
                }
            });
            curvSelect.dispatchEvent(new Event('change'));
        }
    }

    function initStiffenerFormControls() {
        // 1. 构件形式单选切换: 普通外板骨材 vs 舷墙撑板
        const radios = document.querySelectorAll('input[name="st-stiffener_type"]');
        radios.forEach(radio => {
            radio.addEventListener('change', () => {
                toggleStiffenerFields();
            });
        });

        // 2. 型材类型联动 (T型钢/角钢显示翼缘 bf, tf; 球扁钢/扁钢自动隐藏)
        const profileSelect = document.getElementById('st-profile_type');
        if (profileSelect) {
            profileSelect.addEventListener('change', () => {
                const val = profileSelect.value;
                const groupBf = document.getElementById('st-group-bf');
                const groupTf = document.getElementById('st-group-tf');
                if (val === 't' || val === 'angle') {
                    if (groupBf) groupBf.style.display = 'block';
                    if (groupTf) groupTf.style.display = 'block';
                } else {
                    if (groupBf) groupBf.style.display = 'none';
                    if (groupTf) groupTf.style.display = 'none';
                }
            });
            profileSelect.dispatchEvent(new Event('change'));
        }

        // 3. 预设标准型材库快速选择联动
        const presetSelect = document.getElementById('st-preset-profile');
        if (presetSelect) {
            presetSelect.addEventListener('change', async () => {
                const key = presetSelect.value;
                if (key === 'custom' || !PRESET_PROFILES[key]) return;
                const p = PRESET_PROFILES[key];

                if (profileSelect) {
                    profileSelect.value = p.type;
                    profileSelect.dispatchEvent(new Event('change'));
                }
                document.getElementById('st-h_w').value = p.hw;
                document.getElementById('st-t_wa').value = p.twa;
                document.getElementById('st-d_shr').value = p.d_shr;
                if (document.getElementById('st-b_f')) document.getElementById('st-b_f').value = p.bf;
                if (document.getElementById('st-t_f')) document.getElementById('st-t_f').value = p.tf;

                // 自动触发一次推导并更新截面模数
                try {
                    const lbdg = parseFloat(document.getElementById('st-l_bdg').value) || 2400.0;
                    const tp = parseFloat(document.getElementById('st-t_p').value) || 12.0;
                    const phiw = parseFloat(document.getElementById('st-phi_w_deg').value) || 90.0;

                    const res = await window.api.deriveZ({
                        h_w: p.hw,
                        t_wa: p.twa,
                        t_p: tp,
                        l_bdg: lbdg,
                        profile_type: p.type,
                        b_f: p.bf,
                        t_f: p.tf,
                        phi_w_deg: phiw
                    });
                    if (res && res.data && res.data.Z_pl) {
                        const zInput = document.getElementById('st-Z_pl_act');
                        zInput.value = res.data.Z_pl;
                    }
                } catch (e) {
                    console.warn("自动推导塑性模数失败:", e);
                }

                // 自动刷新计算
                await runCurrentCalculation();
            });
        }

        // 4. 端部约束联动 ns 与 fpl
        const fixationSelect = document.getElementById('st-fixation');
        const nsInput = document.getElementById('st-n_s');
        const fplInput = document.getElementById('st-f_pl');

        if (fixationSelect && nsInput && fplInput) {
            fixationSelect.addEventListener('change', () => {
                const val = fixationSelect.value;
                if (val === 'both_fixed') {
                    nsInput.value = '2.0';
                    fplInput.value = '16.0';
                } else if (val === 'one_fixed') {
                    nsInput.value = '1.0';
                    fplInput.value = '12.0';
                } else if (val === 'simply_supported') {
                    nsInput.value = '0.0';
                    fplInput.value = '8.0';
                }
            });

            nsInput.addEventListener('input', () => {
                const ns = parseFloat(nsInput.value) || 0.0;
                const calcFpl = 8.0 * (1.0 + ns / 2.0);
                fplInput.value = calcFpl.toFixed(1);
            });
        }

        // 5. 从截面尺寸推导塑性截面模数 Z_pl 按钮
        const btnDeriveZ = document.getElementById('st-btn-derive-z');
        if (btnDeriveZ) {
            btnDeriveZ.addEventListener('click', async () => {
                try {
                    const hw = parseFloat(document.getElementById('st-h_w').value) || 200.0;
                    const twa = parseFloat(document.getElementById('st-t_wa').value) || 9.0;
                    const tp = parseFloat(document.getElementById('st-t_p').value) || 12.0;
                    const lbdg = parseFloat(document.getElementById('st-l_bdg').value) || 2400.0;
                    const prof = document.getElementById('st-profile_type').value || 'bulb';
                    const bf = parseFloat(document.getElementById('st-b_f').value) || 100.0;
                    const tf = parseFloat(document.getElementById('st-t_f').value) || 10.0;
                    const phiw = parseFloat(document.getElementById('st-phi_w_deg').value) || 90.0;

                    const originalText = btnDeriveZ.innerText;
                    btnDeriveZ.innerText = '⏳ 正在推导截面塑性模数...';
                    btnDeriveZ.disabled = true;

                    const res = await window.api.deriveZ({
                        h_w: hw,
                        t_wa: twa,
                        t_p: tp,
                        l_bdg: lbdg,
                        profile_type: prof,
                        b_f: bf,
                        t_f: tf,
                        phi_w_deg: phiw
                    });

                    btnDeriveZ.disabled = false;
                    btnDeriveZ.innerText = originalText;

                    if (res && res.data && res.data.Z_pl) {
                        const zInput = document.getElementById('st-Z_pl_act');
                        zInput.value = res.data.Z_pl;
                        zInput.style.transition = 'all 0.3s ease';
                        zInput.style.backgroundColor = '#ecfdf5';
                        zInput.style.borderColor = '#10b981';
                        setTimeout(() => {
                            zInput.style.backgroundColor = '';
                            zInput.style.borderColor = '';
                        }, 1200);
                    }
                } catch (err) {
                    alert(`推导截面模数失败: ${err.message}`);
                    btnDeriveZ.disabled = false;
                    btnDeriveZ.innerText = '⚡ 从上方截面尺寸推导实际有效净塑性模数 Z_pl (DNV Pt.3 Ch.3 Sec.1)';
                }
            });
        }
    }

    function toggleStiffenerFields() {
        const selected = document.querySelector('input[name="st-stiffener_type"]:checked');
        const isStay = selected && selected.value === 'stay';

        const groupStayLst = document.getElementById('st-group-stay-lst');
        const cardStiffGeom = document.getElementById('st-card-stiff-geom');
        const groupTwa = document.getElementById('st-group-twa');
        const groupDeriveBtn = document.getElementById('st-group-derive-btn');
        const lblZact = document.getElementById('st-lbl-zact');

        if (isStay) {
            if (groupStayLst) groupStayLst.style.display = 'block';
            if (cardStiffGeom) cardStiffGeom.style.display = 'none';
            if (groupTwa) groupTwa.style.display = 'none';
            if (groupDeriveBtn) groupDeriveBtn.style.display = 'none';
            if (lblZact) lblZact.innerText = '实际提供撑板截面模数 Z_act (cm³):';
        } else {
            if (groupStayLst) groupStayLst.style.display = 'none';
            if (cardStiffGeom) cardStiffGeom.style.display = 'block';
            if (groupTwa) groupTwa.style.display = 'block';
            if (groupDeriveBtn) groupDeriveBtn.style.display = 'block';
            if (lblZact) lblZact.innerText = '实际提供塑性模数 Z_pl_act (cm³):';
        }
    }

    function initPSMFormControls() {
        // 1. 端部支承形式预设联动
        const supportSelect = document.getElementById('psm-support-type');
        const fbdgInput = document.getElementById('psm-f_bdg');
        const fshrInput = document.getElementById('psm-f_shr');

        if (supportSelect && fbdgInput && fshrInput) {
            supportSelect.addEventListener('change', () => {
                const val = supportSelect.value;
                if (val === 'continuous_both') {
                    fbdgInput.value = '12.0';
                    fshrInput.value = '0.50';
                } else if (val === 'simply_supported') {
                    fbdgInput.value = '10.0';
                    fshrInput.value = '0.50';
                } else if (val === 'one_fixed_one_simple') {
                    fbdgInput.value = '10.0';
                    fshrInput.value = '0.63';
                } else if (val === 'cantilever') {
                    fbdgInput.value = '10.0';
                    fshrInput.value = '1.00';
                }
            });
        }

        // 2. 根据构件几何与规范计算实际剪切面积 A_shr 与模数 Z
        const btnEstimate = document.getElementById('psm-btn-estimate');
        if (btnEstimate) {
            btnEstimate.addEventListener('click', async () => {
                const hw = parseFloat(document.getElementById('psm-h_w')?.value) || 800.0;
                const tw = parseFloat(document.getElementById('psm-t_w_act')?.value) || 12.0;
                const bf = parseFloat(document.getElementById('psm-b_f')?.value) || 250.0;
                const tf = parseFloat(document.getElementById('psm-t_f')?.value) || 15.0;
                const tp = parseFloat(document.getElementById('psm-t_p')?.value) || 16.0;
                const phiw = parseFloat(document.getElementById('psm-phi_w_deg')?.value) || 90.0;
                const l1 = parseFloat(document.getElementById('psm-l_1')?.value) || 3.0;
                const l2 = parseFloat(document.getElementById('psm-l_2')?.value) || 3.0;
                const lbdg = parseFloat(document.getElementById('psm-l_bdg')?.value) || 3.0;
                const bpanel = parseFloat(document.getElementById('psm-b_panel')?.value) || 800.0;

                const ashrInput = document.getElementById('psm-A_shr_off');
                const zInput = document.getElementById('psm-Z_off');

                try {
                    const res = await window.api.derivePsmAshr({
                        h_w: hw,
                        t_w_act: tw,
                        b_f: bf,
                        t_f: tf,
                        t_p: tp,
                        phi_w_deg: phiw,
                        l_1: l1,
                        l_2: l2,
                        l_bdg: lbdg,
                        b_panel: bpanel
                    });

                    if (res && res.data) {
                        const data = res.data;
                        if (ashrInput) {
                            ashrInput.value = data.A_shr_off;
                            ashrInput.style.backgroundColor = '#ecfdf5';
                            ashrInput.style.borderColor = '#10b981';
                            setTimeout(() => { ashrInput.style.backgroundColor = ''; ashrInput.style.borderColor = ''; }, 1200);
                        }
                        if (zInput) {
                            zInput.value = data.Z_off || data.Z_off_est;
                            zInput.style.backgroundColor = '#ecfdf5';
                            zInput.style.borderColor = '#10b981';
                            setTimeout(() => { zInput.style.backgroundColor = ''; zInput.style.borderColor = ''; }, 1200);
                        }
                        btnEstimate.innerText = `✅ 理论推导: Ashr-0=${data.A_shr_0} cm², Ashr-off=${data.A_shr_off} cm², 精确Z=${data.Z_off} cm³ (中性轴=${data.z_NA}mm)`;
                    }
                } catch (e) {
                    // 前端高精度公式回退计算 (中性轴积分与移轴定理)
                    const bp = bpanel;
                    const Ap = bp * tp;
                    const yp = tp / 2.0;
                    const I0_p = bp * (tp ** 3) / 12.0;

                    const Aw = hw * tw;
                    const yw = tp + hw / 2.0;
                    const I0_w = tw * (hw ** 3) / 12.0;

                    const Af = bf * tf;
                    const yf = tp + hw + tf / 2.0;
                    const I0_f = bf * (tf ** 3) / 12.0;

                    const Atot = Ap + Aw + Af;
                    const zna = (Ap * yp + Aw * yw + Af * yf) / Atot;

                    const Iy = (
                        (I0_p + Ap * ((zna - yp) ** 2)) +
                        (I0_w + Aw * ((yw - zna) ** 2)) +
                        (I0_f + Af * ((yf - zna) ** 2))
                    );

                    const ef = (tp + hw + tf) - zna;
                    let Zf = (Iy / ef) * 1e-3;
                    if (phiw < 75.0) {
                        Zf *= Math.sin(phiw * Math.PI / 180.0);
                    }
                    const zEst = Math.round(Zf * 10) / 10;

                    const ashr0 = (hw + tf + tp) * tw * 0.01;
                    const ashrOff = phiw < 75.0 ? ashr0 * Math.sin(phiw * Math.PI / 180.0) : ashr0;
                    const ashrEst = Math.round(ashrOff * 100) / 100;

                    if (ashrInput) ashrInput.value = ashrEst;
                    if (zInput) zInput.value = zEst;

                    btnEstimate.innerText = `✅ 规范推导: Ashr-0=${Math.round(ashr0 * 100) / 100} cm², Ashr-off=${ashrEst} cm², Z=${zEst} cm³`;
                }

                setTimeout(() => {
                    btnEstimate.innerText = '📐 根据腹板及带板尺寸计算推荐剪切面积 A_shr 与模数 Z';
                }, 3500);
            });
        }
    }

    function initBatchToggleButtons() {
        document.addEventListener('click', (e) => {
            const btnTransposed = e.target.closest('.btn-toggle-transposed');
            if (btnTransposed) {
                const tab = btnTransposed.getAttribute('data-tab') || currentTab;
                setBatchViewMode(tab, 'transposed');
                return;
            }
            const btnFlat = e.target.closest('.btn-toggle-flat');
            if (btnFlat) {
                const tab = btnFlat.getAttribute('data-tab') || currentTab;
                setBatchViewMode(tab, 'flat');
                return;
            }
        });
    }

    function setBatchViewMode(tab, mode) {
        batchViewModes[tab] = mode;
        const toggleContainer = document.getElementById(`batch-toggle-${tab}`);
        if (toggleContainer) {
            const btnT = toggleContainer.querySelector('.btn-toggle-transposed');
            const btnF = toggleContainer.querySelector('.btn-toggle-flat');
            if (btnT && btnF) {
                if (mode === 'transposed') {
                    btnT.className = 'btn btn-sm btn-primary btn-toggle-transposed';
                    btnF.className = 'btn btn-sm btn-outline btn-toggle-flat';
                } else {
                    btnT.className = 'btn btn-sm btn-outline btn-toggle-transposed';
                    btnF.className = 'btn btn-sm btn-primary btn-toggle-flat';
                }
            }
        }
        renderBatchTable(tab);
    }

    function renderBatchTable(tab) {
        const results = batchResultsStore[tab];
        if (!results || results.length === 0) return;

        const mode = batchViewModes[tab] || 'transposed';
        if (mode === 'transposed') {
            renderBatchTransposedTable(tab, results);
        } else {
            renderBatchFlatTable(tab, results);
        }
    }

    function renderBatchTransposedTable(tab, results) {
        const wrapper = document.getElementById(`batch-table-wrapper-${tab}`);
        const thead = document.getElementById(`batch-thead-${tab}`);
        const tbody = document.getElementById(`batch-tbody-${tab}`);
        if (!wrapper || !thead || !tbody) return;

        const allKeysSet = new Set();
        results.forEach(row => {
            Object.keys(row).forEach(k => allKeysSet.add(k));
        });

        const inputKeys = [];
        const resultKeys = [];
        const statusKeys = [];

        allKeysSet.forEach(k => {
            const meta = getParamMeta(k, tab);
            if (meta.group === 'input') inputKeys.push(k);
            else if (meta.group === 'result') resultKeys.push(k);
            else statusKeys.push(k);
        });

        const totalCols = 5 + results.length;

        let theadHtml = '<tr>';
        theadHtml += '<th style="width: 45px; text-align: center;">#</th>';
        theadHtml += '<th style="width: 130px;">参数代码</th>';
        theadHtml += '<th style="min-width: 140px;">参数 / 指标名称</th>';
        theadHtml += '<th style="min-width: 190px;">规范定义与物理意义</th>';
        theadHtml += '<th style="width: 75px; text-align: center;">单位</th>';
        results.forEach((_, idx) => {
            theadHtml += `<th style="min-width: 110px; text-align: right;">工况 ${idx + 1}</th>`;
        });
        theadHtml += '</tr>';
        thead.innerHTML = theadHtml;

        let tbodyHtml = '';
        let rowCounter = 1;

        function renderGroup(title, keys) {
            if (keys.length === 0) return;
            tbodyHtml += `<tr class="batch-group-header"><td colspan="${totalCols}">${title}</td></tr>`;
            keys.forEach(k => {
                const meta = getParamMeta(k, tab);
                tbodyHtml += '<tr>';
                tbodyHtml += `<td style="text-align: center; color: #64748b; font-size: 11.5px;">${rowCounter++}</td>`;
                tbodyHtml += `<td><span class="param-code-pill">${k}</span></td>`;
                tbodyHtml += `<td><span style="font-weight: 600; color: #1e293b;">${meta.name}</span></td>`;
                tbodyHtml += `<td><div class="desc-text">${meta.desc}</div></td>`;
                tbodyHtml += `<td style="text-align: center;"><span class="unit-badge">${meta.unit}</span></td>`;

                results.forEach(row => {
                    const val = row[k];
                    tbodyHtml += `<td style="text-align: right;">${formatDisplayValue(k, val)}</td>`;
                });
                tbodyHtml += '</tr>';
            });
        }

        renderGroup('📥 1. 设计输入参数 (Design Input Parameters)', inputKeys);
        renderGroup('📊 2. 规范计算与指标校核 (Rule Results & Checks)', resultKeys);
        renderGroup('⚙️ 3. 求解状态与工程说明 (Status & Engineering Notes)', statusKeys);

        tbody.innerHTML = tbodyHtml;
        wrapper.style.display = 'block';
    }

    function renderBatchFlatTable(tab, results) {
        const wrapper = document.getElementById(`batch-table-wrapper-${tab}`);
        const thead = document.getElementById(`batch-thead-${tab}`);
        const tbody = document.getElementById(`batch-tbody-${tab}`);
        if (!wrapper || !thead || !tbody) return;

        const cols = Object.keys(results[0] || {});
        let theadHtml = '<tr>';
        cols.forEach(c => {
            const meta = getParamMeta(c, tab);
            theadHtml += `<th style="min-width: 100px;" title="${meta.desc} [${meta.unit}]">${meta.name}<div style="font-size:11px; font-weight:normal; color:#64748b;">${c}</div></th>`;
        });
        theadHtml += '</tr>';
        thead.innerHTML = theadHtml;

        let tbodyHtml = '';
        results.forEach(row => {
            tbodyHtml += '<tr>';
            cols.forEach(col => {
                const val = row[col];
                tbodyHtml += `<td>${formatDisplayValue(col, val)}</td>`;
            });
            tbodyHtml += '</tr>';
        });
        tbody.innerHTML = tbodyHtml;
        wrapper.style.display = 'block';
    }

    function initActions() {
        document.getElementById('btn-calc').addEventListener('click', runCurrentCalculation);

        document.getElementById('btn-download-tpl').addEventListener('click', () => {
            const url = window.api.getTemplateUrl(currentTab);
            window.open(url, '_blank');
        });

        const fileInput = document.getElementById('batch-file-input');
        document.getElementById('btn-upload-file').addEventListener('click', () => {
            fileInput.click();
        });

        fileInput.addEventListener('change', async (e) => {
            const file = e.target.files[0];
            if (!file) return;
            await handleBatchUpload(file);
            fileInput.value = '';
        });

        document.getElementById('btn-export-excel').addEventListener('click', async () => {
            const results = batchResultsStore[currentTab];
            if (!results || results.length === 0) return;
            try {
                const blob = await window.api.exportBatchExcel(currentTab, results);
                const url = URL.createObjectURL(blob);
                const a = document.createElement('a');
                a.href = url;
                a.download = `BowImpact_${currentTab}_Calculated.xlsx`;
                a.click();
                URL.revokeObjectURL(url);
            } catch (err) {
                alert(`导出 Excel 失败: ${err.message}`);
            }
        });

        document.getElementById('btn-reset').addEventListener('click', () => {
            if (confirm('确定恢复当前页面的默认参数吗？')) {
                window.location.reload();
            }
        });
    }

    function initExportReportButtons() {
        document.querySelectorAll('.btn-export-md').forEach(btn => {
            btn.addEventListener('click', async () => {
                const tab = btn.getAttribute('data-tab');
                const calc = lastCalculations[tab];
                if (!calc || !calc.result || !calc.result.report_md) {
                    alert('请先执行校核计算以生成报告内容！');
                    return;
                }

                try {
                    const blob = new Blob([calc.result.report_md], { type: 'text/markdown;charset=utf-8' });
                    const url = URL.createObjectURL(blob);
                    const a = document.createElement('a');
                    a.href = url;
                    a.download = `BowImpact_${tab}_Report.md`;
                    a.click();
                    URL.revokeObjectURL(url);
                } catch (err) {
                    alert(`导出 Markdown 失败: ${err.message}`);
                }
            });
        });

        document.querySelectorAll('.btn-export-docx').forEach(btn => {
            btn.addEventListener('click', async () => {
                const tab = btn.getAttribute('data-tab');
                const calc = lastCalculations[tab];
                if (!calc || !calc.result) {
                    alert('请先执行校核计算以生成报告内容！');
                    return;
                }

                try {
                    const originalText = btn.innerText;
                    btn.innerText = '⏳ 生成 Word...';
                    btn.disabled = true;

                    const title = SUBMODULE_TITLES[tab] || "艏部砰击校核报告";
                    const blob = await window.api.exportDocx({
                        submodule: tab,
                        title: title,
                        input_data: calc.inputs,
                        result_data: calc.result,
                        report_md: calc.result.report_md || ""
                    });

                    btn.disabled = false;
                    btn.innerText = originalText;

                    const url = URL.createObjectURL(blob);
                    const a = document.createElement('a');
                    a.href = url;
                    a.download = `BowImpact_${tab}_Report.docx`;
                    a.click();
                    URL.revokeObjectURL(url);
                } catch (err) {
                    alert(`导出 Word 计算书失败: ${err.message}`);
                    btn.disabled = false;
                    btn.innerText = '📝 导出 Word';
                }
            });
        });
    }

    function initPfbSync() {
        document.querySelectorAll('.btn-sync-pfb').forEach(btn => {
            btn.addEventListener('click', async () => {
                const targetInputId = btn.getAttribute('data-target');
                const input = document.getElementById(targetInputId);
                if (!input) return;

                let pfb = null;
                const originalText = btn.innerText;

                if (!lastCalculations['pressure'] || !lastCalculations['pressure'].result || !lastCalculations['pressure'].result.P_FB) {
                    btn.innerText = '⏳ 导入中...';
                    btn.disabled = true;
                    try {
                        const pPayload = getFormValues('pressure');
                        const res = await window.api.calculate('pressure', pPayload);
                        if (res && res.data && res.data.P_FB) {
                            lastCalculations['pressure'] = { inputs: pPayload, result: res.data };
                            pfb = res.data.P_FB;
                        }
                    } catch (e) {
                        alert(`从模块一自动计算获取 P_FB 失败: ${e.message}`);
                        btn.innerText = originalText;
                        btn.disabled = false;
                        return;
                    }
                    btn.innerText = originalText;
                    btn.disabled = false;
                } else {
                    pfb = lastCalculations['pressure'].result.P_FB;
                }

                if (pfb && pfb > 0) {
                    input.value = Number(pfb.toFixed(2));
                    input.style.transition = 'all 0.3s ease';
                    input.style.backgroundColor = '#ecfdf5';
                    input.style.borderColor = '#10b981';
                    setTimeout(() => {
                        input.style.backgroundColor = '';
                        input.style.borderColor = '';
                    }, 1200);

                    await runCurrentCalculation();
                }
            });
        });

        const btnSyncAll = document.getElementById('btn-sync-all-pfb');
        if (btnSyncAll) {
            btnSyncAll.addEventListener('click', async () => {
                let pfb = lastCalculations['pressure']?.result?.P_FB;
                if (!pfb) {
                    try {
                        const pPayload = getFormValues('pressure');
                        const res = await window.api.calculate('pressure', pPayload);
                        if (res && res.data && res.data.P_FB) {
                            lastCalculations['pressure'] = { inputs: pPayload, result: res.data };
                            pfb = res.data.P_FB;
                        }
                    } catch (e) {
                        alert(`执行模块一计算失败: ${e.message}`);
                        return;
                    }
                }

                if (pfb && pfb > 0) {
                    ['pl-P_FB', 'st-P_FB', 'psm-P_FB'].forEach(id => {
                        const el = document.getElementById(id);
                        if (el) {
                            el.value = Number(pfb.toFixed(2));
                            el.style.transition = 'all 0.3s ease';
                            el.style.backgroundColor = '#ecfdf5';
                            el.style.borderColor = '#10b981';
                            setTimeout(() => {
                                el.style.backgroundColor = '';
                                el.style.borderColor = '';
                            }, 1200);
                        }
                    });

                    const originalText = btnSyncAll.innerText;
                    btnSyncAll.innerText = `✅ 已将 P_FB = ${pfb.toFixed(2)} kN/m² 同步至外板、骨材与 PSM 模块！`;
                    setTimeout(() => {
                        btnSyncAll.innerText = originalText;
                    }, 2500);
                }
            });
        }
    }

    function initDropZones() {
        ['pressure', 'plating', 'stiffener', 'psm'].forEach(tab => {
            const dz = document.getElementById(`drop-zone-${tab}`);
            if (!dz) return;
            dz.addEventListener('click', () => {
                document.getElementById('batch-file-input').click();
            });
            dz.addEventListener('dragover', (e) => {
                e.preventDefault();
                dz.classList.add('dragover');
            });
            dz.addEventListener('dragleave', () => dz.classList.remove('dragover'));
            dz.addEventListener('drop', async (e) => {
                e.preventDefault();
                dz.classList.remove('dragover');
                if (e.dataTransfer.files.length > 0) {
                    await handleBatchUpload(e.dataTransfer.files[0]);
                }
            });
        });
    }

    function getFormValues(tab) {
        const payload = {};
        let prefix = '';
        if (tab === 'pressure') prefix = 'p-';
        else if (tab === 'plating') prefix = 'pl-';
        else if (tab === 'stiffener') prefix = 'st-';
        else if (tab === 'psm') prefix = 'psm-';

        if (tab === 'stiffener') {
            const stiffTypeRadio = document.querySelector('input[name="st-stiffener_type"]:checked');
            payload['stiffener_type'] = stiffTypeRadio ? stiffTypeRadio.value : 'stiffener';
            payload['is_bulwark_stiffener'] = (payload['stiffener_type'] === 'stay');
        }

        const inputs = document.querySelectorAll(`[id^="${prefix}"]`);
        inputs.forEach(el => {
            const key = el.id.substring(prefix.length);
            if (el.tagName === 'SELECT') {
                if (el.value === 'true') payload[key] = true;
                else if (el.value === 'false') payload[key] = false;
                else if (!isNaN(Number(el.value)) && el.value.trim() !== '') payload[key] = Number(el.value);
                else payload[key] = el.value;
            } else if (el.type === 'number') {
                payload[key] = parseFloat(el.value) || 0;
            } else if (el.type !== 'radio') {
                payload[key] = el.value;
            }
        });
        return payload;
    }

    async function runCurrentCalculation() {
        const badge = document.getElementById(`result-summary-${currentTab}`);
        const tableContainer = document.getElementById(`table-container-${currentTab}`);
        const reportContainer = document.getElementById(`report-container-${currentTab}`);

        badge.className = 'result-badge';
        badge.innerText = '⏳ 正在计算中，请稍候...';

        try {
            const payload = getFormValues(currentTab);
            const res = await window.api.calculate(currentTab, payload);
            const data = res.data || {};

            lastCalculations[currentTab] = {
                inputs: payload,
                result: data
            };

            renderResultBadge(badge, currentTab, data);
            renderResultTable(tableContainer, currentTab, data);

            if (data.report_md && reportContainer) {
                if (window.MarkdownRenderer) {
                    const html = window.MarkdownRenderer.render(data.report_md, reportContainer);
                    reportContainer.innerHTML = html;
                } else {
                    reportContainer.innerText = data.report_md;
                }
            }

            if (currentTab === 'pressure' && data.P_FB) {
                const btnSyncAll = document.getElementById('btn-sync-all-pfb');
                if (btnSyncAll) {
                    btnSyncAll.innerText = `🔄 将此 P_FB (${data.P_FB} kN/m²) 同步至外板、骨材与 PSM 模块`;
                }
            }
        } catch (err) {
            badge.className = 'result-badge danger';
            badge.innerText = `❌ 校核计算发生错误: ${err.message}`;
            tableContainer.innerHTML = '';
            if (reportContainer) {
                reportContainer.innerHTML = `<div style="color: #dc2626; padding: 12px;">❌ 计算报告生成失败: ${err.message}</div>`;
            }
        }
    }

    function renderResultBadge(badge, tab, data) {
        let text = '✅ 校核计算已完成';
        let isPass = null;

        if (data.is_compliant !== undefined) {
            isPass = Boolean(data.is_compliant);
        } else if (data.Z_compliant !== undefined) {
            isPass = (data.t_w_compliant !== false) && (data.Z_compliant !== false);
        } else if (data.tw_compliant !== undefined || data.stress_compliant !== undefined) {
            isPass = (data.tw_compliant !== false) && (data.stress_compliant !== false);
        }

        if (tab === 'pressure') {
            text = `艏部砰击设计压力 P_FB: ${data.P_FB} kN/m²  |  垂向高度衰减系数 C: ${data.C}  |  外飘影响系数 Cf: ${data.Cf}  |  合成有效外飘角 α_eff: ${data.alpha_eff_deg || data.alpha_eff || '-'}°`;
            badge.className = 'result-badge';
        } else if (tab === 'plating') {
            text = `要求最小净厚度 t_net: ${data.t_net} mm  |  要求毛厚度: ${data.t_gross_req} mm  |  实际提供: ${data.t_provided_gross || '-'} mm`;
            badge.className = isPass ? 'result-badge' : 'result-badge danger';
            text += isPass ? ' (✅ 合格满足规范)' : ' (❌ 尺寸不足/不合格)';
        } else if (tab === 'stiffener') {
            if (data.is_stay) {
                text = `撑板要求截面模数 Z_stay_req: ${data.Z_stay_req} cm³  |  实际提供: ${data.Z_act || '-'} cm³  |  砰击载荷 P_st: ${data.P_st} kN/m²`;
                badge.className = isPass ? 'result-badge' : 'result-badge danger';
                text += isPass ? ' (✅ 撑板模数合格)' : ' (❌ 撑板截面不足)';
            } else {
                text = `塑性剖面抵抗矩 Z_pl_req: ${data.Z_pl_req} cm³  |  实际提供: ${data.Z_pl_act || '-'} cm³  |  腹板净厚 tw_req: ${data.t_w_req} mm`;
                badge.className = isPass ? 'result-badge' : 'result-badge danger';
                text += isPass ? ' (✅ 骨材全合格)' : ' (❌ 骨材存在不合格项)';
            }
        } else if (tab === 'psm') {
            text = `要求剖面模数 Z_req: ${data.Z_req} cm³  |  剪切面积 A_shr_req: ${data.A_shr_req} cm²  |  腹板厚度 tw_req: ${data.t_w_req || data.t_w_min} mm`;
            badge.className = isPass ? 'result-badge' : 'result-badge danger';
            text += isPass ? ' (✅ 合格满足规范)' : ' (❌ 尺寸不足/不合格)';
        }

        badge.innerText = text;
    }

    /**
     * 专业 5 列指标表格渲染 (含中文名称、规范符号、计算数值、物理单位与规范判定结论)
     */
    function renderResultTable(container, tab, data) {
        let html = `
        <table class="batch-table" style="table-layout: auto;">
            <thead>
                <tr>
                    <th style="min-width: 150px;">指标名称 / 物理含义</th>
                    <th style="width: 80px; text-align: center;">规范符号</th>
                    <th style="min-width: 100px; text-align: right;">计算数值</th>
                    <th style="width: 80px; text-align: center;">物理单位</th>
                    <th style="min-width: 220px;">规范依据与判定结论</th>
                </tr>
            </thead>
            <tbody>
        `;

        function addRow(k, v) {
            if (k === 'report_md' || k === 'details' || k === 'warnings' || k === 'notes' || String(k).startsWith('_')) return;
            if (tab === 'psm' && ['P_FB', 'l_bdg', 'l_shr', 'b_panel', 't_w_req'].includes(k)) return;
            if (k === 'Z_pl_req' && (data.Z_stay_req !== undefined || data.is_stay)) return;
            if (k === 'alpha_eff' && data.alpha_eff_deg !== undefined) return;
            if (k === 't_w_req' && data.t_w_min !== undefined) return;

            const meta = getParamMeta(k, tab);
            let valDisplay = v;
            let noteDisplay = meta.desc;

            if (k === 'is_stay' || k === 'res_is_stay') {
                valDisplay = v ? '<span style="color:#0284c7; font-weight:700;">舷墙撑板 (Stay)</span>' : '<span style="color:#0f172a; font-weight:700;">普通外板骨材 (Stiffener)</span>';
                noteDisplay = v ? '按舷墙撑板悬臂梁受弯公式评定' : '按两端支承连续外板骨材抗弯抗剪评定';
            } else if (v === true) {
                valDisplay = '<span class="status-badge status-success">合格 (PASS)</span>';
                noteDisplay = '✔ 完全满足 DNV 规范规定要求';
            } else if (v === false) {
                valDisplay = '<span class="status-badge status-error">不合格 (FAIL)</span>';
                noteDisplay = '✘ 构件尺寸不足或应力超限，需加固';
            } else if (typeof v === 'number') {
                valDisplay = Number.isInteger(v) ? v : Number(v.toFixed(3));
                if (k.includes('ratio')) {
                    noteDisplay = v >= 1.0 ? '✔ 满足规范要求且留有安全储备' : '✘ 裕量不足 (需 ≥ 1.0)';
                }
            }

            html += `
                <tr>
                    <td><span style="font-weight:600; color:#1e293b;">${meta.name}</span></td>
                    <td style="text-align: center;"><span class="param-code-pill">${meta.symbol || k}</span></td>
                    <td style="text-align: right; font-weight: 700; color: #1d4ed8;">${valDisplay}</td>
                    <td style="text-align: center;"><span class="unit-badge">${meta.unit}</span></td>
                    <td style="color: #475569; font-size: 12px;">${noteDisplay}</td>
                </tr>
            `;
        }

        for (const [k, v] of Object.entries(data)) {
            if (v !== null && typeof v === 'object' && !Array.isArray(v)) {
                for (const [subK, subV] of Object.entries(v)) {
                    addRow(`${k}_${subK}`, subV);
                }
            } else {
                addRow(k, v);
            }
        }
        html += '</tbody></table>';
        container.innerHTML = html;
    }

    async function handleBatchUpload(file) {
        const statusBar = document.getElementById(`batch-status-${currentTab}`);
        const toggleBar = document.getElementById(`batch-toggle-${currentTab}`);
        const wrapper = document.getElementById(`batch-table-wrapper-${currentTab}`);

        statusBar.style.display = 'block';
        statusBar.style.color = '#2563eb';
        statusBar.innerText = `⏳ 正在解析 ${file.name} 并进行多工况批量计算...`;

        try {
            const res = await window.api.uploadBatchFile(file, currentTab);
            const results = res.data || [];
            batchResultsStore[currentTab] = results;

            statusBar.style.color = '#16a34a';
            statusBar.innerText = `✅ 成功解析并完成 ${results.length} 行工况批量规范计算！`;
            const btnExportExcel = document.getElementById('btn-export-excel');
            if (btnExportExcel) btnExportExcel.disabled = false;

            if (results.length > 0) {
                if (toggleBar) toggleBar.style.display = 'flex';
                renderBatchTable(currentTab);
            }
        } catch (err) {
            statusBar.style.color = '#dc2626';
            statusBar.innerText = `❌ 文件处理或批量计算失败: ${err.message}`;
            if (wrapper) wrapper.style.display = 'none';
            if (toggleBar) toggleBar.style.display = 'none';
        }
    }
})();
