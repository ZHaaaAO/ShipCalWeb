/**
 * Sloshing Loads Application Frontend Controller
 * 依据 DNV-RU-SHIP Pt.3 Ch.10 Sec.4
 * 扁平化纯白风格，支持规范计算报告/指标表格双视角、Word/Markdown 导出、截面塑性模数在线推导、多工况转置矩阵批量对比与跨模块载荷传递
 */
(function () {
    let currentTab = 'pressure';
    const lastCalculations = {};
    const batchResultsStore = {};
    const batchViewModes = {
        pressure: 'transposed',
        large_tank: 'transposed',
        plating: 'transposed',
        stiffener: 'transposed',
    };

    const SUBMODULE_TITLES = {
        pressure: "液舱晃荡设计压力计算书 (Sloshing Pressure Calculation)",
        large_tank: "大型液舱冲击载荷与共振评估报告 (Large Tank Impact Assessment)",
        plating: "晃荡与冲击外板/舱壁板格校核计算书 (Plating Scantling Assessment)",
        stiffener: "晃荡与冲击骨材及支撑 PSM 校核计算书 (Stiffeners & Girders Scantling)",
    };

    /**
     * 规范参数元数据字典 (覆盖全模块设计输入、计算输出与求解状态)
     */
    const PARAM_METADATA = {
        pressure: {
            L: { name: "规范船长 L", symbol: "L", desc: "DNV 规范计算船长 (垂线间长 L_pp)", unit: "m", group: "input" },
            B: { name: "船体型宽 B", symbol: "B", desc: "船体型宽 (Moulded Breadth)", unit: "m", group: "input" },
            GM: { name: "初稳性高 GM", symbol: "GM", desc: "横稳心高度 (Metacentric Height)", unit: "m", group: "input" },
            h_tk: { name: "液舱总高度 h_tk", symbol: "h_tk", desc: "液舱内底至舱顶垂直净高", unit: "m", group: "input" },
            V_tk: { name: "液舱容积 V_tk", symbol: "V_tk", desc: "液舱理论几何满载容积", unit: "m³", group: "input" },
            tank_type: { name: "液舱类型类别", symbol: "-", desc: "常规液舱 Pmin=20 / 小型液舱 Pmin=12", unit: "-", group: "input" },
            rho_L: { name: "液体密度 ρL", symbol: "ρ_L", desc: "标准装载液体密度", unit: "t/m³", group: "input" },
            is_high_density: { name: "高密度校核标识", symbol: "-", desc: "是否进行局部高密度液货校核", unit: "-", group: "input" },
            rho_part: { name: "局部高密度 ρpart", symbol: "ρ_part", desc: "局部装载高密度液体设计值", unit: "t/m³", group: "input" },
            f_cd: { name: "联合概率系数 f_CD", symbol: "f_CD", desc: "0.88: 货油舱有限元 / 1.00: 常规", unit: "-", group: "input" },
            critical_h: { name: "指定最危险高度 (可选)", symbol: "h_crit", desc: "指定单点危险高度校核，留空则全高度扫描", unit: "m", group: "input" },
            is_trans_wash: { name: "横舱壁密闭性质", symbol: "-", desc: "水密横舱壁 / 防荡横舱壁", unit: "-", group: "input" },
            n_WT: { name: "防荡横舱壁数量", symbol: "n_WT", desc: "防荡横舱壁道数", unit: "-", group: "input" },
            alpha_WT: { name: "横舱壁折减系数", symbol: "α_WT", desc: "防荡横舱壁有效折减开孔率 (0~1)", unit: "-", group: "input" },
            n_wf: { name: "强肋骨数量", symbol: "n_wf", desc: "横向强框架/强肋骨道数", unit: "-", group: "input" },
            alpha_wf: { name: "强肋骨折减系数", symbol: "α_wf", desc: "横向强框架折减系数 (0~1)", unit: "-", group: "input" },
            s_wf: { name: "强肋骨间距", symbol: "s_wf", desc: "强肋骨距端部横舱壁距离", unit: "m", group: "input" },
            is_long_wash: { name: "纵舱壁密闭性质", symbol: "-", desc: "水密纵舱壁 / 防荡纵舱壁", unit: "-", group: "input" },
            n_WL: { name: "防荡纵舱壁数量", symbol: "n_WL", desc: "防荡纵舱壁道数", unit: "-", group: "input" },
            alpha_WL: { name: "纵舱壁折减系数", symbol: "α_WL", desc: "防荡纵舱壁有效折减开孔率 (0~1)", unit: "-", group: "input" },
            n_grd: { name: "纵桁数量", symbol: "n_grd", desc: "开孔纵桁道数", unit: "-", group: "input" },
            alpha_grd: { name: "纵桁折减系数", symbol: "α_grd", desc: "纵桁有效折减系数 (0~1)", unit: "-", group: "input" },
            s_grd: { name: "纵桁间距", symbol: "s_grd", desc: "纵桁距边舱壁距离", unit: "m", group: "input" },
            l_tk: { name: "参考舱长 l_tk", symbol: "l_tk", desc: "液舱有效计算长度", unit: "m", group: "input" },
            b_tk: { name: "参考舱宽 b_tk", symbol: "b_tk", desc: "液舱有效计算宽度", unit: "m", group: "input" },

            res_P_slh_l_max: { name: "最大纵向晃荡压力", symbol: "P_slh-l", desc: "全充盈高度范围内扫描的最大纵舱壁包络压力", unit: "kN/m²", group: "result" },
            res_P_slh_t_max: { name: "最大横向晃荡压力", symbol: "P_slh-t", desc: "全充盈高度范围内扫描的最大横舱壁包络压力", unit: "kN/m²", group: "result" },
            res_P_slh_wf: { name: "强肋骨腹板压力", symbol: "P_slh-wf", desc: "横向强框架腹板承受的纵向晃荡压力", unit: "kN/m²", group: "result" },
            res_P_slh_grd: { name: "纵桁腹板压力", symbol: "P_slh-grd", desc: "纵桁腹板承受的横向晃荡压力", unit: "kN/m²", group: "result" },
            res_P_slh_min: { name: "规范最小压力下限", symbol: "P_slh-min", desc: "规范规定的设计压力下限值", unit: "kN/m²", group: "result" },
            res_critical_hfill_l: { name: "纵向最危险充盈高", symbol: "h_fill-l", desc: "产生最大纵向晃荡压力的液位高度", unit: "m", group: "result" },
            res_critical_ratio_l: { name: "纵向最危险充盈比", symbol: "h_fill-l/h_tk", desc: "产生最大纵向晃荡压力的液位与舱高比", unit: "-", group: "result" },
            res_critical_hfill_t: { name: "横向最危险充盈高", symbol: "h_fill-t", desc: "产生最大横向晃荡压力的液位高度", unit: "m", group: "result" },
            res_critical_ratio_t: { name: "横向最危险充盈比", symbol: "h_fill-t/h_tk", desc: "产生最大横向晃荡压力的液位与舱高比", unit: "-", group: "result" },
            res_h_part: { name: "高密度最大充盈限高", symbol: "h_part", desc: "规范允许最大局部装载高度限制", unit: "m", group: "result" },
            res_rho_slh: { name: "计算液体密度", symbol: "ρ_slh", desc: "参与晃荡动力学计算的有效液体密度", unit: "t/m³", group: "result" },
            res_long_exempted: { name: "纵向是否免除", symbol: "-", desc: "l_slh < 0.03L 时免除纵向计算", unit: "-", group: "result" },
            res_trans_exempted: { name: "横向是否免除", symbol: "-", desc: "b_slh < 0.32B 时免除横向计算", unit: "-", group: "result" },
            res_liquid_impact_required: { name: "大液舱校核判据", symbol: "-", desc: "满足 0.13L < l_slh ≤ 0.16L 或 b_slh > 0.56B", unit: "-", group: "result" },
            res_special_consideration: { name: "特殊考虑要求", symbol: "-", desc: "l_slh > 0.16L 时需专项模型试验或CFD深入论证", unit: "-", group: "result" },
            res_is_compliant: { name: "计算状态判定", symbol: "-", desc: "规范计算状态评定", unit: "-", group: "result" },
        },
        large_tank: {
            L_ship: { name: "规范船长 L", symbol: "L", desc: "船长 (Rule Length)", unit: "m", group: "input" },
            B_ship: { name: "船体型宽 B", symbol: "B", desc: "型宽 (Moulded Breadth)", unit: "m", group: "input" },
            D_ship: { name: "船体型深 D", symbol: "D", desc: "型深 (Moulded Depth)", unit: "m", group: "input" },
            GM: { name: "初稳性高 GM", symbol: "GM", desc: "初稳心高", unit: "m", group: "input" },
            k_r: { name: "回转半径系数 k_r", symbol: "k_r", desc: "横摇惯性半径无量纲系数", unit: "-", group: "input" },
            T_roll: { name: "船舶横摇周期", symbol: "T_roll", desc: "横摇固有周期", unit: "s", group: "input" },
            T_pitch: { name: "船舶纵摇周期", symbol: "T_pitch", desc: "纵摇固有周期", unit: "s", group: "input" },
            H_tk: { name: "液舱设计净高 H_tk", symbol: "H_tk", desc: "液舱底至顶设计净高", unit: "m", group: "input" },
            l_slh: { name: "晃荡有效长度 l_slh", symbol: "l_slh", desc: "纵向自由液面晃荡有效长度", unit: "m", group: "input" },
            b_slh: { name: "晃荡有效宽度 b_slh", symbol: "b_slh", desc: "横向自由液面晃荡有效宽度", unit: "m", group: "input" },
            rho_liquid: { name: "充装液体密度", symbol: "ρ", desc: "液体设计充装密度", unit: "t/m³", group: "input" },
            h_fill_upper: { name: "上部计算充盈高", symbol: "h_fill-up", desc: "上部共振计算液位高度", unit: "m", group: "input" },
            gamma_deg: { name: "横壁倾角 γ", symbol: "γ", desc: "横向舱壁倾角", unit: "deg", group: "input" },
            delta_deg: { name: "纵壁倾角 δ", symbol: "δ", desc: "纵向舱壁倾角", unit: "deg", group: "input" },
            k_m_l: { name: "纵向放大系数", symbol: "k_m_l", desc: "纵向结构动力放大系数", unit: "-", group: "input" },
            k_m_t: { name: "横向放大系数", symbol: "k_m_t", desc: "横向结构动力放大系数", unit: "-", group: "input" },
            is_smooth_tank: { name: "是否光滑平壁舱", symbol: "-", desc: "光滑平壁舱校核下部冲击", unit: "-", group: "input" },
            h_fill_lower: { name: "下部冲击充盈高", symbol: "h_fill-low", desc: "下部冲击计算液位高度", unit: "m", group: "input" },
            z_panel: { name: "评估板格垂向位 z", symbol: "z", desc: "评估板格中心距底高度", unit: "m", group: "input" },
            theta_deg: { name: "航向横倾角 θ", symbol: "θ", desc: "波浪中船舶动横倾角", unit: "deg", group: "input" },
            phi_deg: { name: "动纵摇角 φ", symbol: "φ", desc: "波浪中船舶动纵摇角", unit: "deg", group: "input" },

            res_P_i_max_envelope: { name: "设计冲击包络极值", symbol: "P_i-max", desc: "全舱冲击极值包络设计载荷 (控制构件校核)", unit: "kN/m²", group: "result" },
            res_P_i_l: { name: "上部纵壁冲击压力", symbol: "P_i-l", desc: "上部顶边横舱壁处承受的纵向冲击压力", unit: "kN/m²", group: "result" },
            res_P_i_t: { name: "上部横壁冲击压力", symbol: "P_i-t", desc: "上部顶边纵舱壁处承受的横向冲击压力", unit: "kN/m²", group: "result" },
            res_P_i_corner: { name: "上部角隅冲击压力", symbol: "P_i-corner", desc: "液舱顶部四角受纵横耦合冲击极值压力", unit: "kN/m²", group: "result" },
            res_P_i_lower_l: { name: "下部纵壁冲击压力", symbol: "P_i-low-l", desc: "下部光滑平壁受纵摇动横倾冲击包络压力", unit: "kN/m²", group: "result" },
            res_P_i_lower_t: { name: "下部横壁冲击压力", symbol: "P_i-low-t", desc: "下部光滑平壁受横摇动横倾冲击包络压力", unit: "kN/m²", group: "result" },
            res_P_i_lower_corner: { name: "下部角隅冲击压力", symbol: "P_i-low-cor", desc: "下部光滑平壁角隅冲击包络压力", unit: "kN/m²", group: "result" },
            res_T_l: { name: "纵向液体晃荡周期", symbol: "T_l", desc: "液舱纵向液体一阶固有晃荡周期", unit: "s", group: "result" },
            res_T_b: { name: "横向液体晃荡周期", symbol: "T_b", desc: "液舱横向液体一阶固有晃荡周期", unit: "s", group: "result" },
            res_pitch_resonance_risk: { name: "纵向共振风险判定", symbol: "-", desc: "液体周期与船舶纵摇周期接近 (<15%)", unit: "-", group: "result" },
            res_roll_resonance_risk: { name: "横向共振风险判定", symbol: "-", desc: "液体周期与船舶横摇周期接近 (<15%)", unit: "-", group: "result" },
            res_is_compliant: { name: "计算状态判定", symbol: "-", desc: "大型液舱冲击分析计算状态", unit: "-", group: "result" },
        },
        plating: {
            P_slh: { name: "晃荡设计压力 P_slh", symbol: "P_slh", desc: "用于构件尺寸校核的晃荡设计载荷", unit: "kN/m²", group: "input" },
            P_i: { name: "冲击设计压力 P_i", symbol: "P_i", desc: "大型液舱液体冲击设计载荷", unit: "kN/m²", group: "input" },
            check_impact: { name: "冲击校核开关", symbol: "-", desc: "是否进行液体冲击载荷校核", unit: "-", group: "input" },
            b: { name: "板格短边/肋距 b", symbol: "b", desc: "板格短边布置跨距或骨材布置间距", unit: "mm", group: "input" },
            a: { name: "板格长边/肋跨 a", symbol: "a", desc: "板格长边布置跨长或主桁材间距", unit: "mm", group: "input" },
            beta_a: { name: "Table 1 系数 βa", symbol: "β_a", desc: "板格分类应力修正系数", unit: "-", group: "input" },
            alpha_a: { name: "Table 1 系数 αa", symbol: "α_a", desc: "板格总纵应力影响系数", unit: "-", group: "input" },
            ca_max: { name: "Table 1 上限 Ca_max", symbol: "Ca_max", desc: "板格许用应力系数上限", unit: "-", group: "input" },
            sigma_hg: { name: "船体梁正应力 σhg", symbol: "σ_hg", desc: "总纵弯曲产生的船体梁正应力", unit: "N/mm²", group: "input" },
            ReH: { name: "钢材屈服极限 ReH", symbol: "R_eH", desc: "船体结构钢材标准屈服强度", unit: "N/mm²", group: "input" },
            t_corr: { name: "腐蚀裕量 t_corr", symbol: "t_corr", desc: "规范规定耐腐蚀补偿增厚", unit: "mm", group: "input" },
            t_act: { name: "实际提供毛厚度 t_act", symbol: "t_act", desc: "设计实际选用的钢板毛厚度规格", unit: "mm", group: "input" },

            res_C_a: { name: "板格许用应力系数", symbol: "C_a", desc: "Table 1 规定的许用弯曲应力折减系数", unit: "-", group: "result" },
            res_alpha_p: { name: "长宽比修正系数", symbol: "α_p", desc: "长宽比板格弯曲修正系数", unit: "-", group: "result" },
            res_k_a: { name: "冲击面积动力系数", symbol: "k_a", desc: "液体冲击动载空间折减系数", unit: "-", group: "result" },
            res_t_net_slosh: { name: "晃荡要求净板厚", symbol: "t_net-slh", desc: "Sec.3.1.1 纯晃荡要求的结构净厚度", unit: "mm", group: "result" },
            res_t_gross_slosh: { name: "晃荡要求毛厚度", symbol: "t_gross-slh", desc: "Sec.3.1.1 晃荡净厚度加腐蚀裕量", unit: "mm", group: "result" },
            res_t_net_impact: { name: "冲击要求净板厚", symbol: "t_net-imp", desc: "Sec.3.2.2 液体冲击动载要求的结构净厚度", unit: "mm", group: "result" },
            res_t_gross_impact: { name: "冲击要求毛厚度", symbol: "t_gross-imp", desc: "Sec.3.2.2 冲击净厚度加腐蚀裕量", unit: "mm", group: "result" },
            res_t_gross_gov: { name: "包络要求毛板厚", symbol: "t_gross-req", desc: "max(晃荡毛厚度, 冲击毛厚度)", unit: "mm", group: "result" },
            res_ratio_plate: { name: "板厚安全裕量比", symbol: "t_act/t_req", desc: "实际提供厚度与要求厚度比值 (>= 1.0 合格)", unit: "-", group: "result" },
            res_is_compliant: { name: "板厚合格判定", symbol: "-", desc: "实际厚度是否满足包络规范要求", unit: "-", group: "result" },
        },
        stiffener: {
            P_slh: { name: "骨材晃荡压力 P_slh", symbol: "P_slh", desc: "骨材晃荡设计压力", unit: "kN/m²", group: "input" },
            P_i: { name: "冲击设计压力 P_i", symbol: "P_i", desc: "冲击极值设计载荷", unit: "kN/m²", group: "input" },
            P_trip: { name: "防倾肘板压力 P_trip", symbol: "P_trip", desc: "防倾肘板计算载荷", unit: "kN/m²", group: "input" },
            s: { name: "骨材间距 s", symbol: "s", desc: "骨材布置间距", unit: "m", group: "input" },
            l_bdg: { name: "弯曲有效跨距 l_bdg", symbol: "l_bdg", desc: "骨材有效弯曲受力跨距", unit: "m", group: "input" },
            l_shr: { name: "剪切有效跨距 l_shr", symbol: "l_shr", desc: "有效剪切抗剪跨长", unit: "m", group: "input" },
            d_shr: { name: "腹板有效剪切深度", symbol: "d_shr", desc: "腹板抗剪高度尺寸", unit: "mm", group: "input" },
            profile_type: { name: "型材截面类型", symbol: "-", desc: "bulb: 球扁 / T: 焊接T型 / angle: 角钢 / flat_bar: 扁钢", unit: "-", group: "input" },
            fu: { name: "非均匀截面系数 fu", symbol: "f_u", desc: "扁钢/T型=1.00, 球扁=1.03, 角钢=1.15", unit: "-", group: "input" },
            f_bdg: { name: "端部弯矩系数 f_bdg", symbol: "f_bdg", desc: "两端固定取 12.0，简支取 8.0", unit: "-", group: "input" },
            h_w: { name: "腹板高度 h_w", symbol: "h_w", desc: "腹板高度尺寸", unit: "mm", group: "input" },
            tw_act: { name: "实际腹板净厚 tw_act", symbol: "t_w-act", desc: "骨材腹板实际净厚度", unit: "mm", group: "input" },
            b_f: { name: "面板宽度 b_f", symbol: "b_f", desc: "翼缘面板宽度 (T型与角钢)", unit: "mm", group: "input" },
            t_f: { name: "面板净厚 t_f", symbol: "t_f", desc: "翼缘面板净厚度", unit: "mm", group: "input" },
            t_p: { name: "带板净厚 t_p", symbol: "t_p", desc: "相连外板净厚度", unit: "mm", group: "input" },
            phi_w_deg: { name: "腹板夹角 φ_w", symbol: "φ_w", desc: "腹板安装倾角", unit: "deg", group: "input" },
            has_tripping_bracket: { name: "防倾肘板配置", symbol: "-", desc: "是否设置跨中防倾倒肘板", unit: "-", group: "input" },
            s_trip: { name: "防倾肘板间距", symbol: "s_trip", desc: "防倾肘板布置间距", unit: "m", group: "input" },
            h_trip: { name: "防倾肘板高度", symbol: "h_trip", desc: "防倾肘板高度尺寸", unit: "m", group: "input" },
            ReH: { name: "钢材屈服极限 ReH", symbol: "R_eH", desc: "钢材规定屈服强度", unit: "N/mm²", group: "input" },
            t_corr: { name: "腐蚀裕量 t_corr", symbol: "t_corr", desc: "耐腐蚀补偿增厚", unit: "mm", group: "input" },
            Z_act: { name: "实际提供剖面模数", symbol: "Z_act", desc: "实际提供或截面推导的模数", unit: "cm³", group: "input" },

            res_C_s: { name: "骨材许用应力系数", symbol: "C_s", desc: "Table 3/4 规定的骨材许用应力折减系数", unit: "-", group: "result" },
            res_Z_req_slosh: { name: "晃荡要求净模数", symbol: "Z_slh-req", desc: "Sec.3.1.2 晃荡弯矩要求最小净模数", unit: "cm³", group: "result" },
            res_Z_trip_req: { name: "防倾肘板要求模数", symbol: "Z_trip-req", desc: "Sec.3.1.3 防倾肘板根部要求模数", unit: "cm³", group: "result" },
            res_A_shr_trip_req: { name: "防倾肘板要求抗剪面积", symbol: "A_shr-trip", desc: "防倾肘板抗剪要求净面积", unit: "cm²", group: "result" },
            res_tw_req_impact: { name: "冲击要求腹板净厚", symbol: "t_w-req", desc: "Sec.3.2.3 冲击抗剪要求腹板净厚", unit: "mm", group: "result" },
            res_Z_pl_impact_req: { name: "冲击要求塑性模数", symbol: "Z_pl-req", desc: "Sec.3.2.3 冲击叠加总塑性模数要求", unit: "cm³", group: "result" },
            res_t_leg_weld: { name: "角焊缝最小焊脚", symbol: "t_leg", desc: "Sec.3.2.4 骨材角焊缝焊脚要求", unit: "mm", group: "result" },
            res_Z_req_girder: { name: "PSM 桁材要求模数", symbol: "Z_req-girder", desc: "Sec.3.2.5 冲击支撑桁材要求抗弯模数", unit: "cm³", group: "result" },
            res_A_shr_girder_req: { name: "PSM 桁材要求剪切面积", symbol: "A_shr-girder", desc: "Sec.3.2.5 冲击支撑桁材要求抗剪面积", unit: "cm²", group: "result" },
            res_Z_req_gov: { name: "包络要求剖面模数", symbol: "Z_req-gov", desc: "max(晃荡模数, 冲击塑性模数)", unit: "cm³", group: "result" },
            res_ratio_Z: { name: "骨材模数安全裕量比", symbol: "Z_act/Z_req", desc: "实际模数与要求模数比值 (>= 1.0 合格)", unit: "-", group: "result" },
            res_ratio_tw: { name: "腹板厚度安全裕量比", symbol: "t_w-act/t_w-req", desc: "实际腹板厚与要求厚比值 (>= 1.0 合格)", unit: "-", group: "result" },
            res_gov_is_impact: { name: "包络控制工况", symbol: "-", desc: "尺寸由冲击载荷还是常规晃荡载荷控制", unit: "-", group: "result" },
            res_is_compliant: { name: "骨材综合合格判定", symbol: "-", desc: "模数与腹板厚度是否全部达标", unit: "-", group: "result" },
        }
    };

    /**
     * 规范释义与图例全景字典 (与桌面 GUI 保持 100% 对应)
     */
    const SCHEMATIC_INFO = {
        fcd_definition: {
            title: "【DNV-RU-SHIP Pt.3 Ch.10 Sec.4 [1.2.1] 联合概率系数 f_CD 规范定义与取值说明】",
            images: [
                { src: "images/fcd_definition.png", title: "DNV Pt.3 Ch.10 Sec.4 [1.2.1] 联合概率系数 f_CD 规范条文" }
            ],
            desc: `【1. 符号定义 (Rule Definition)】
  f_cd = factor for joint probability of occurrence of liquid cargo density
         and maximum sea state in 25 years design life
         (液货密度与25年设计寿命下最大海况同时出现的联合概率系数)

【2. 规范具体取值规定 (To be taken as)】
  • f_cd = 0.88:
    for strength assessment with FE analysis of cargo tanks filled with
    oil or oil products cargo with ρ_L ≤ 1.025 t/m³
    (装载原油或成品油且标准密度 ρ_L ≤ 1.025 t/m³ 的货油舱进行有限元结构强度评估时)

  • f_cd = 1.00:
    for other cases
    (其他所有情况，包含非货油舱、常规局部评估或未开展特定FE分析的情况)

【3. 在局部高密度装载限制中的应用】
  • 允许最大局部装载高度限制: h_part = (h_tk · ρ_L · f_CD) / ρ_part
  • 当取 f_CD = 0.88 时，装载高度限值降低约 12%，校核更加严格；
  • 只有装载高度 h ≤ h_part 的合规工况才纳入最大设计晃荡载荷的计算与校核。`,
            quickActions: [
                {
                    label: "填入 0.88 (有限元分析/货油舱 ρL≤1.025)",
                    handler: () => {
                        const el = document.getElementById('sl-f_cd');
                        if (el) el.value = "0.88";
                        showToast("已填入 f_CD = 0.88 (有限元分析/货油舱)", "success");
                        closeSchematicModal();
                    }
                },
                {
                    label: "填入 1.00 (其他常规情况/默认)",
                    handler: () => {
                        const el = document.getElementById('sl-f_cd');
                        if (el) el.value = "1.00";
                        showToast("已填入 f_CD = 1.00 (常规情况)", "success");
                        closeSchematicModal();
                    }
                }
            ]
        },
        dist_l: {
            title: "【纵向晃荡压力分布与有效晃荡长度 (Pt.3 Ch.10 Sec.4 Figure 5 & Table 1)】",
            images: [
                { src: "images/Figure_slosh_dist_l.png", title: "Figure 5: 纵向晃荡压力沿舱壁高度分布特征及防荡横舱壁与强框架折减计算" },
                { src: "images/Figure_slosh_wash.png", title: "Figure 3: 防荡横舱壁开孔折减系数 α_WT 计算曲线 (Transverse Wash Bulkhead Coefficient)" }
            ],
            desc: `【1. 纵向晃荡压力分布 (Figure 5)】
  • 规范 Figure 5 展示了纵向晃荡压力沿舱壁高度分布特征及防荡横舱壁与强肋骨折减计算准则；
  • 动水压力在静止液面附近达到最大值，底部及顶部受到折减；
  • 横向强肋骨腹板所承受的纵向晃荡压力:
    P_slh-wf = P_slh-l · (1 - s_wf / l_slh)²  (当 0 ≤ s_wf ≤ 0.25 l_slh)

【2. 有效晃荡长度 l_slh 计算准则 (Table 1)】
  • 水密横舱壁: l_slh = [ (1 + n_WT·α_WT) · (1 + f_wf·α_wf) · l_tk ] / [ (1 + n_WT) · (1 + f_wf) ]
  • 防荡横舱壁: l_slh = [ (1 + (n_WT-1)·α_WT) · (1 + f_wf·α_wf) · l_tk ] / [ (1 + n_WT) · (1 + f_wf) ]
  • 其中 f_wf = n_wf / (1 + n_WT)
  • 防荡横舱壁折减系数 α_WT 根据开孔面积比由规范图 3 确定 (Figure_slosh_wash.png)

【3. 纵向免除条件】
  • 当有效晃荡长度 l_slh < 0.03 L 时，免除纵向晃荡压力 P_slh-l 计算。`
        },
        dist_t: {
            title: "【横向晃荡压力分布与有效晃荡宽度 (Pt.3 Ch.10 Sec.4 Figure 6 & Table 2)】",
            images: [
                { src: "images/Figure_slosh_dist_t.png", title: "Figure 6: 横向晃荡压力沿纵舱壁高度分布与纵桁折减特征" }
            ],
            desc: `【1. 横向晃荡压力分布 (Figure 6)】
  • 规范 Figure 6 展示了横向晃荡压力沿纵壁高度分布特征及纵桁与防荡纵舱壁对自由液面的阻隔与折减机制；
  • 纵桁腹板承受的横向晃荡压力:
    P_slh-grd = P_slh-t · (1 - s_grd / b_slh)²  (当 0 ≤ s_grd ≤ 0.25 b_slh)

【2. 有效晃荡宽度 b_slh 计算准则 (Table 2)】
  • 水密纵舱壁: b_slh = [ (1 + n_WL·α_WL) · (1 + f_grd·α_grd) · b_tk ] / [ (1 + n_WL) · (1 + f_grd) ]
  • 防荡纵舱壁: b_slh = [ (1 + (n_WL-1)·α_WL) · (1 + f_grd·α_grd) · b_tk ] / [ (1 + n_WL) · (1 + f_grd) ]
  • 其中 f_grd = n_grd / (1 + n_WL)
  • 强制下限规定: b_slh 不得小于 0.30 B (船宽)

【3. 横向免除条件】
  • 当有效晃荡宽度 b_slh < 0.32 B 时，免除横向晃荡压力 P_slh-t 计算。`
        },
        kml_kmt: {
            title: "【大型液舱共振动力放大系数 k_m_l 与 k_m_t (Pt.3 Ch.10 Sec.4 [2.2])】",
            images: [
                { src: "images/kml_kmt_factor_definition.png", title: "DNV 动力放大系数与共振影响判定 (Dynamic Magnification Factor)" }
            ],
            desc: `【1. 共振动力放大系数定义】
  • 平壁常规液舱动力放大系数取 k_m_l = 1.0, k_m_t = 1.0；
  • 当舱内存在弹性大跨度构件且液面晃荡周期接近构件固有振动周期产生共振时，按 Table 规定取 1.0 ~ 1.3；
  • 动横倾角 θ 与动纵摇角 φ 用于评估下部光滑平壁液体冲击压力包络。

【2. 共振风险评估准则】
  • 当液体晃荡固有周期与船舶运动固有周期相差在 15% 以内时，判定存在共振风险并给出警示。`
        },
        ca_table1: {
            title: "【DNV 规范板格许用弯曲应力系数 Ca 与 Table 1 构件分类说明】",
            images: [
                { src: "images/ca_formula_definition.png", title: "公式定义: 许用弯曲应力系数 C_a 计算式" },
                { src: "images/ca_table1_definition.png", title: "DNV Table 1: 构件分类与 β_a, α_a, Ca_max 规范取值表" }
            ],
            desc: `【1. 许用弯曲应力系数计算公式 (Pt.3 Ch.10 Sec.4 [3.1.1])】
  C_a = β_a - α_a · (σ_hg / R_eH) ≤ C_a-max

【2. Table 1 构件分类与系数规定】
  ① 纵向构件-纵骨架式 (Longitudinally stiffened on longitudinal bulkheads):
     β_a = 0.90, α_a = 0.50, C_a-max = 0.80
  ② 纵向构件-横骨架式 (Transversely stiffened on longitudinal bulkheads):
     β_a = 0.90, α_a = 1.00, C_a-max = 0.80
  ③ 其他构件/横舱壁 (Transverse bulkheads & other members):
     β_a = 0.80, α_a = 0.00, C_a-max = 0.80`,
            quickActions: [
                {
                    label: "填入 ① 纵向构件-纵骨架式 (β=0.90, α=0.50, Ca-max=0.80)",
                    handler: () => {
                        const b = document.getElementById('pl-beta_a');
                        const a = document.getElementById('pl-alpha_a');
                        const m = document.getElementById('pl-ca_max');
                        if (b) b.value = "0.90";
                        if (a) a.value = "0.50";
                        if (m) m.value = "0.80";
                        showToast("已应用 ① 纵向构件-纵骨架式 参数", "success");
                        closeSchematicModal();
                    }
                },
                {
                    label: "填入 ② 纵向构件-横骨架式 (β=0.90, α=1.00, Ca-max=0.80)",
                    handler: () => {
                        const b = document.getElementById('pl-beta_a');
                        const a = document.getElementById('pl-alpha_a');
                        const m = document.getElementById('pl-ca_max');
                        if (b) b.value = "0.90";
                        if (a) a.value = "1.00";
                        if (m) m.value = "0.80";
                        showToast("已应用 ② 纵向构件-横骨架式 参数", "success");
                        closeSchematicModal();
                    }
                },
                {
                    label: "填入 ③ 其他构件/横舱壁 (β=0.80, α=0.00, Ca-max=0.80)",
                    handler: () => {
                        const b = document.getElementById('pl-beta_a');
                        const a = document.getElementById('pl-alpha_a');
                        const m = document.getElementById('pl-ca_max');
                        if (b) b.value = "0.80";
                        if (a) a.value = "0.00";
                        if (m) m.value = "0.80";
                        showToast("已应用 ③ 其他构件/横舱壁 参数", "success");
                        closeSchematicModal();
                    }
                }
            ]
        },
        cs_help: {
            title: "【DNV 规范加强筋剖面模数、Cs (Table 3/4)、fu 与弯矩系数 (Table 5) 详解】",
            images: [
                { src: "images/cs_table3_definition.png", title: "DNV Table 3: 骨材许用应力系数 C_s (准则 AC-I 与 AC-II)" },
                { src: "images/cs_table4_definition.png", title: "DNV Table 4: 骨材系数分类与极限应力折减" },
                { src: "images/fu_definition.png", title: "Table 3.1.2: 截面非均匀系数 f_u" },
                { src: "images/table5_fbdg_fm_definition.png", title: "Table 5: 支承弯矩系数 f_bdg 与弯矩折减系数 f_m" }
            ],
            desc: `【1. Table 3 & Table 4: 骨材许用应力系数 Cs】
  • 准则 AC-I 下: C_s = β_s - α_s · (σ_hg / R_eH) ≤ C_s-max
  • 纵向骨材通常取 β_s = 0.90, α_s = 0.50, C_s-max = 0.75；横向骨材 α_s = 0.00。

【2. 截面形状系数 f_u (Table 3.1.2)】
  • 扁钢 (Flat Bar) / 焊接T型钢 (Welded T-Bar): f_u = 1.00
  • 球扁钢 (HP Bulb Profile): f_u = 1.03
  • 组焊角钢 (Angle Bar): f_u = 1.15

【3. Table 5: 支承弯矩系数 f_bdg 与弯矩折减系数 f_m】
  • 两端固定-水平/上端: f_bdg = 12.0, f_m = 2.00
  • 两端固定-垂直下端: f_bdg = 10.0, f_m = 2.33
  • 一端固定一端简支: f_bdg = 8.0, f_m = 1.77
  • 两端简支: f_bdg = 8.0, f_m = 1.00`
        },
        psm_help: {
            title: "【Part B 液体冲击支撑桁材 (PSM) 规范参数与受载长度释义 (Sec. 3.2.5)】",
            images: [
                { src: "images/psm_impact_sec325_params.png", title: "DNV Sec.3.2.5 支撑桁材 PSM 受载参数与有效跨长" },
                { src: "images/psm_impact_sec325_formula.png", title: "DNV Sec.3.2.5 支撑桁材抗弯与抗剪校核计算公式" }
            ],
            desc: `【1. 受载有效长度 l_p 规范上限要求】
  • 水平桁材 (Horizontal Girder): l_p ≤ 0.1 · l_slh
  • 垂直强框架 (Vertical Web Frame): l_p ≤ 0.1 · b_slh

【2. 面积动力折减系数 k_p】
  • 考虑波浪剧烈冲击载荷在空间上的非同时发生峰值特征；
  • 根据有效承载面积进行折减计算。

【3. 桁材剖面模数与剪切面积校核】
  • 剖面模数要求: Z_req = (P_i · b · l_bdg² · k_p · f_shr) / (f_bdg · C_s · R_eH)
  • 剪切截面积要求: A_shr-req = (P_i · b · l_shr · k_p · f_shr) / (2.0 · C_s · τ_eH)`
        }
    };

    function getParamMeta(key, tab) {
        const tMeta = PARAM_METADATA[tab] || {};
        if (tMeta[key]) return tMeta[key];

        const cleanKey = key.replace(/^res_/, '').replace(/^param_/, '');
        if (tMeta[cleanKey]) return tMeta[cleanKey];

        const resKey = 'res_' + cleanKey;
        if (tMeta[resKey]) return tMeta[resKey];

        for (const mod of Object.keys(PARAM_METADATA)) {
            if (PARAM_METADATA[mod][key]) return PARAM_METADATA[mod][key];
            if (PARAM_METADATA[mod][cleanKey]) return PARAM_METADATA[mod][cleanKey];
            if (PARAM_METADATA[mod][resKey]) return PARAM_METADATA[mod][resKey];
        }

        return {
            name: key,
            symbol: key,
            desc: "规范计算参数",
            unit: "-",
        };
    }

    // Toast 提示
    function showToast(msg, type = 'info', duration = 3000) {
        const container = document.getElementById('toast-container');
        if (!container) return;
        const toast = document.createElement('div');
        toast.className = `toast toast-${type}`;
        toast.innerText = msg;
        container.appendChild(toast);
        setTimeout(() => {
            toast.style.opacity = '0';
            setTimeout(() => toast.remove(), 300);
        }, duration);
    }

    // =========================================================================
    // 模态弹窗与规范注解 (超清卡片与高清图例放大支持)
    // =========================================================================
    window.openSchematicModal = function (topic, customTitle, customImg, customDesc) {
        const modal = document.getElementById('modal-schematic');
        const modalTitle = document.getElementById('modal-title');
        const modalImgContainer = document.getElementById('modal-img-container');
        const modalDesc = document.getElementById('modal-desc');
        const quickActionsBox = document.getElementById('modal-quick-actions');

        const info = SCHEMATIC_INFO[topic];
        if (info) {
            if (modalTitle) modalTitle.innerText = info.title;
            if (modalImgContainer) {
                let imgHtml = '';
                const imgs = info.images || [];
                imgs.forEach((item, idx) => {
                    const src = (typeof item === 'string') ? item : item.src;
                    const imgTitle = (typeof item === 'string') ? `规范图例 ${idx + 1}` : item.title;
                    imgHtml += `
                    <div class="schematic-img-card">
                        <div class="schematic-img-header">
                            <span>🖼️ ${imgTitle}</span>
                        </div>
                        <div class="schematic-img-body">
                            <img src="${src}" alt="${imgTitle}" class="schematic-img"
                                 onclick="openLightbox('${src}', '${imgTitle.replace(/'/g, "\\'")}')"
                                 title="点击进入全屏灯箱放大查看细节与公式">
                            <div class="schematic-zoom-hint" onclick="openLightbox('${src}', '${imgTitle.replace(/'/g, "\\'")}')">
                                🔍 点击放大查看高清原图与标注细节
                            </div>
                        </div>
                    </div>`;
                });
                modalImgContainer.innerHTML = imgHtml;
                modalImgContainer.style.display = (imgs.length > 0) ? 'block' : 'none';
            }
            if (modalDesc) modalDesc.innerText = info.desc;

            if (quickActionsBox) {
                if (info.quickActions && info.quickActions.length > 0) {
                    quickActionsBox.style.display = 'flex';
                    let btnsHtml = '<span style="font-weight: 700; color: #1e3a8a; margin-right: 8px;">⚡ 快捷应用:</span>';
                    info.quickActions.forEach((qa, idx) => {
                        btnsHtml += `<button type="button" class="quick-action-btn" id="qa-btn-${idx}">${qa.label}</button>`;
                    });
                    quickActionsBox.innerHTML = btnsHtml;
                    info.quickActions.forEach((qa, idx) => {
                        const btn = document.getElementById(`qa-btn-${idx}`);
                        if (btn) btn.addEventListener('click', qa.handler);
                    });
                } else {
                    quickActionsBox.style.display = 'none';
                    quickActionsBox.innerHTML = '';
                }
            }
        } else {
            if (modalTitle) modalTitle.innerText = customTitle || "规范图例解读";
            if (modalImgContainer) {
                const src = customImg;
                const safeTitle = (customTitle || "规范图例").replace(/'/g, "\\'");
                modalImgContainer.innerHTML = src ? `
                <div class="schematic-img-card">
                    <div class="schematic-img-header">
                        <span>🖼️ ${customTitle || "规范图例"}</span>
                    </div>
                    <div class="schematic-img-body">
                        <img src="${src}" alt="规范图例" class="schematic-img" onclick="openLightbox('${src}', '${safeTitle}')" title="点击放大查看高清原图">
                        <div class="schematic-zoom-hint" onclick="openLightbox('${src}', '${safeTitle}')">
                            🔍 点击放大查看高清原图与标注细节
                        </div>
                    </div>
                </div>` : '';
                modalImgContainer.style.display = src ? 'block' : 'none';
            }
            if (modalDesc) modalDesc.innerText = customDesc || "";
            if (quickActionsBox) {
                quickActionsBox.style.display = 'none';
                quickActionsBox.innerHTML = '';
            }
        }

        if (modal) {
            modal.style.display = 'flex';
            modal.classList.add('open');
        }
    };

    window.closeSchematicModal = function () {
        const modal = document.getElementById('modal-schematic');
        if (modal) {
            modal.classList.remove('open');
            modal.style.display = 'none';
        }
    };

    // =========================================================================
    // 超清图例大图缩放灯箱 (Lightbox Fullscreen Zoom Viewer)
    // =========================================================================
    let currentLightboxScale = 1.0;

    window.openLightbox = function (src, title) {
        const overlay = document.getElementById('lightbox-overlay');
        const img = document.getElementById('lightbox-img');
        const titleEl = document.getElementById('lightbox-title');
        if (!overlay || !img) return;

        img.src = src;
        if (titleEl) titleEl.innerText = title || "规范图例原图";
        currentLightboxScale = 1.0;
        img.style.transform = `scale(1.0)`;
        overlay.style.display = 'flex';
        overlay.classList.add('open');
    };

    window.closeLightbox = function () {
        const overlay = document.getElementById('lightbox-overlay');
        if (overlay) {
            overlay.classList.remove('open');
            overlay.style.display = 'none';
        }
    };

    window.zoomLightbox = function (delta) {
        currentLightboxScale = Math.max(0.3, Math.min(3.5, currentLightboxScale + delta));
        const img = document.getElementById('lightbox-img');
        if (img) img.style.transform = `scale(${currentLightboxScale.toFixed(2)})`;
    };

    window.resetLightboxZoom = function () {
        currentLightboxScale = 1.0;
        const img = document.getElementById('lightbox-img');
        if (img) img.style.transform = `scale(1.0)`;
    };

    window.fitLightboxZoom = function () {
        currentLightboxScale = 0.85;
        const img = document.getElementById('lightbox-img');
        if (img) img.style.transform = `scale(0.85)`;
    };

    // =========================================================================
    // 批量计算宽屏全景视图弹窗 (Expanded Multi-Case Spreadsheet View)
    // =========================================================================
    let currentExpandedTab = 'pressure';

    window.openExpandedBatchModal = function (tab) {
        currentExpandedTab = tab;
        const modal = document.getElementById('modal-batch-expanded');
        const titleEl = document.getElementById('modal-batch-expanded-title');
        const container = document.getElementById('modal-batch-table-container');
        const toggleBar = document.getElementById('modal-batch-toggle-bar');
        const results = batchResultsStore[tab];

        if (!results || results.length === 0) {
            showToast('当前暂无批量计算数据，请先导入 Excel 或执行批量计算！', 'warning');
            return;
        }

        const tabNames = {
            pressure: "液舱晃荡设计压力 (P_slh)",
            large_tank: "大型液舱冲击载荷 (Large Tank Impact)",
            plating: "外板与舱壁板格 (Plating Scantling)",
            stiffener: "骨材与支撑桁材 (Stiffeners & Girders)"
        };
        if (titleEl) titleEl.innerText = `📊 【${tabNames[tab] || tab}】批量规范计算数据全景宽表 (${results.length} 个工况)`;

        if (toggleBar) {
            const mode = batchViewModes[tab] || 'transposed';
            toggleBar.innerHTML = `
                <button type="button" class="btn btn-sm ${mode === 'transposed' ? 'btn-primary' : 'btn-outline'}" onclick="setModalBatchMode('transposed')">🔄 转置对比表</button>
                <button type="button" class="btn btn-sm ${mode === 'flat' ? 'btn-primary' : 'btn-outline'}" onclick="setModalBatchMode('flat')">📋 标准宽表</button>
            `;
        }

        renderModalBatchTable();

        if (modal) {
            modal.style.display = 'flex';
            modal.classList.add('open');
        }
    };

    window.setModalBatchMode = function (mode) {
        setBatchViewMode(currentExpandedTab, mode);
        const toggleBar = document.getElementById('modal-batch-toggle-bar');
        if (toggleBar) {
            toggleBar.innerHTML = `
                <button type="button" class="btn btn-sm ${mode === 'transposed' ? 'btn-primary' : 'btn-outline'}" onclick="setModalBatchMode('transposed')">🔄 转置对比表</button>
                <button type="button" class="btn btn-sm ${mode === 'flat' ? 'btn-primary' : 'btn-outline'}" onclick="setModalBatchMode('flat')">📋 标准宽表</button>
            `;
        }
        renderModalBatchTable();
    };

    function renderModalBatchTable() {
        const container = document.getElementById('modal-batch-table-container');
        const tab = currentExpandedTab;
        const results = batchResultsStore[tab];
        if (!container || !results) return;

        // 克隆生成完全独立的可视宽屏表格
        const mode = batchViewModes[tab] || 'transposed';
        let tableHtml = `<div class="batch-table-wrapper" style="max-height: 72vh; border: 1px solid #cbd5e1;">
            <table class="batch-table" style="width: max-content; min-width: 100%;">
                <thead id="modal-batch-thead"></thead>
                <tbody id="modal-batch-tbody"></tbody>
            </table>
        </div>`;
        container.innerHTML = tableHtml;

        const thead = document.getElementById('modal-batch-thead');
        const tbody = document.getElementById('modal-batch-tbody');

        if (mode === 'transposed') {
            fillTransposedTableData(thead, tbody, tab, results);
        } else {
            fillFlatTableData(thead, tbody, tab, results);
        }
    }

    window.closeExpandedBatchModal = function () {
        const modal = document.getElementById('modal-batch-expanded');
        if (modal) {
            modal.classList.remove('open');
            modal.style.display = 'none';
        }
    };

    function initModalEvents() {
        const modal = document.getElementById('modal-schematic');
        if (modal) {
            modal.addEventListener('click', (e) => {
                if (e.target === modal) {
                    window.closeSchematicModal();
                }
            });
        }
        const editModal = document.getElementById('modal-edit-point');
        if (editModal) {
            editModal.addEventListener('click', (e) => {
                if (e.target === editModal) {
                    window.closeEditPointModal();
                }
            });
        }
        const lightbox = document.getElementById('lightbox-overlay');
        if (lightbox) {
            lightbox.addEventListener('click', (e) => {
                if (e.target === lightbox || e.target.id === 'lightbox-content') {
                    window.closeLightbox();
                }
            });
            // 滚轮顺畅缩放
            lightbox.addEventListener('wheel', (e) => {
                e.preventDefault();
                const delta = e.deltaY < 0 ? 0.15 : -0.15;
                window.zoomLightbox(delta);
            }, { passive: false });
        }
        const batchModal = document.getElementById('modal-batch-expanded');
        if (batchModal) {
            batchModal.addEventListener('click', (e) => {
                if (e.target === batchModal) {
                    window.closeExpandedBatchModal();
                }
            });
        }

        document.addEventListener('keydown', (e) => {
            if (e.key === 'Escape') {
                window.closeLightbox();
                window.closeSchematicModal();
                window.closeEditPointModal();
                window.closeExpandedBatchModal();
            }
        });
    }

    // 选项卡切换
    function initTabs() {
        const tabBtns = document.querySelectorAll('.nav-tab-item');
        tabBtns.forEach(btn => {
            btn.addEventListener('click', () => {
                tabBtns.forEach(b => b.classList.remove('active'));
                document.querySelectorAll('.tab-pane').forEach(p => p.classList.remove('active'));

                btn.classList.add('active');
                currentTab = btn.getAttribute('data-tab');
                const pane = document.getElementById(`tab-${currentTab}`);
                if (pane) pane.classList.add('active');

                const btnExportExcel = document.getElementById('btn-export-excel');
                if (btnExportExcel) {
                    btnExportExcel.disabled = !(batchResultsStore[currentTab] && batchResultsStore[currentTab].length > 0);
                }

                if (!lastCalculations[currentTab]) {
                    runCurrentCalculation();
                }
            });
        });
    }

    function initSubTabs() {
        document.querySelectorAll('.sub-tab-btn').forEach(btn => {
            btn.addEventListener('click', () => {
                const parent = btn.closest('.card-body');
                if (!parent) return;

                parent.querySelectorAll('.sub-tab-btn').forEach(b => b.classList.remove('active'));
                parent.querySelectorAll('.sub-tab-content').forEach(c => c.classList.remove('active'));

                btn.classList.add('active');
                const targetId = btn.getAttribute('data-target');
                const targetContent = document.getElementById(targetId);
                if (targetContent) targetContent.classList.add('active');
            });
        });
    }

    function initBatchToggleButtons() {
        document.querySelectorAll('.btn-toggle-transposed').forEach(btn => {
            btn.addEventListener('click', () => {
                const tab = btn.getAttribute('data-tab');
                setBatchViewMode(tab, 'transposed');
            });
        });

        document.querySelectorAll('.btn-toggle-flat').forEach(btn => {
            btn.addEventListener('click', () => {
                const tab = btn.getAttribute('data-tab');
                setBatchViewMode(tab, 'flat');
            });
        });

        document.querySelectorAll('.btn-expand-batch').forEach(btn => {
            btn.addEventListener('click', () => {
                const tab = btn.getAttribute('data-tab');
                window.openExpandedBatchModal(tab);
            });
        });
    }

    function setBatchViewMode(tab, mode) {
        batchViewModes[tab] = mode;
        const toggleBar = document.getElementById(`batch-toggle-${tab}`);
        if (toggleBar) {
            const btnTransposed = toggleBar.querySelector('.btn-toggle-transposed');
            const btnFlat = toggleBar.querySelector('.btn-toggle-flat');
            if (mode === 'transposed') {
                btnTransposed.className = 'btn btn-sm btn-primary btn-toggle-transposed';
                btnFlat.className = 'btn btn-sm btn-outline btn-toggle-flat';
            } else {
                btnTransposed.className = 'btn btn-sm btn-outline btn-toggle-transposed';
                btnFlat.className = 'btn btn-sm btn-primary btn-toggle-flat';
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
        const thead = document.getElementById(`batch-thead-${tab}`);
        const tbody = document.getElementById(`batch-tbody-${tab}`);
        const wrapper = document.getElementById(`batch-table-wrapper-${tab}`);
        if (!thead || !tbody || !wrapper) return;

        wrapper.style.display = 'block';
        fillTransposedTableData(thead, tbody, tab, results);
    }

    function renderBatchFlatTable(tab, results) {
        const thead = document.getElementById(`batch-thead-${tab}`);
        const tbody = document.getElementById(`batch-tbody-${tab}`);
        const wrapper = document.getElementById(`batch-table-wrapper-${tab}`);
        if (!thead || !tbody || !wrapper) return;

        wrapper.style.display = 'block';
        fillFlatTableData(thead, tbody, tab, results);
    }

    function fillTransposedTableData(thead, tbody, tab, results) {
        // 1. 提取并去重键名
        const inputKeys = [];
        const resultKeys = [];

        results.forEach(row => {
            Object.keys(row).forEach(k => {
                if (k.startsWith('_') || k === '工况编号') return;
                if (k.startsWith('res_')) {
                    const cleanK = k.replace(/^res_/, '');
                    if (!['status', 'is_discrete_geometry', 'special_consideration', 'report_md'].includes(cleanK) && !resultKeys.includes(k)) {
                        resultKeys.push(k);
                    }
                } else {
                    if (!inputKeys.includes(k)) inputKeys.push(k);
                }
            });
        });

        // 剔除与输入键重复的输出键 (例如输入有 L，则不展示 res_L)
        const filteredResultKeys = resultKeys.filter(k => {
            const cleanK = k.replace(/^res_/, '');
            return !inputKeys.includes(cleanK);
        });

        // 确保 res_is_compliant 作为最终综合指标置于末尾
        if (filteredResultKeys.includes('res_is_compliant')) {
            filteredResultKeys.splice(filteredResultKeys.indexOf('res_is_compliant'), 1);
            filteredResultKeys.push('res_is_compliant');
        }

        // 2. 表头构建
        let thHtml = `<tr>
            <th style="min-width: 150px; position: sticky; left: 0; background: #f8fafc; z-index: 12; border-right: 2px solid #cbd5e1; white-space: nowrap !important;">指标名称</th>
            <th style="min-width: 75px; text-align: center; white-space: nowrap !important;">符号</th>
            <th style="min-width: 65px; text-align: center; white-space: nowrap !important;">单位</th>
            <th style="min-width: 180px; white-space: nowrap !important;">规范说明与公式依据</th>`;

        results.forEach((row, i) => {
            const isPass = row.res_is_compliant !== false;
            const badge = isPass ? '<span class="status-badge status-success" style="font-size:11px; padding:1px 6px;">合格</span>' : '<span class="status-badge status-error" style="font-size:11px; padding:1px 6px;">未达标</span>';
            thHtml += `<th style="min-width: 120px; text-align: right; white-space: nowrap !important;">工况 #${i + 1} ${badge}</th>`;
        });
        thHtml += `</tr>`;
        thead.innerHTML = thHtml;

        // 3. 表体构建 (输入组与结果组)
        let tbHtml = '';

        if (inputKeys.length > 0) {
            tbHtml += `<tr class="batch-group-header">
                <td colspan="${4 + results.length}" style="background: #f1f5f9; font-weight: 700; color: #1e3a8a; position: sticky; left: 0; z-index: 10;">
                    📋 设计输入参数组 (Design Inputs)
                </td>
            </tr>`;
            inputKeys.forEach(k => {
                tbHtml += renderTransposedRow(k, tab, results);
            });
        }

        if (filteredResultKeys.length > 0) {
            tbHtml += `<tr class="batch-group-header">
                <td colspan="${4 + results.length}" style="background: #eff6ff; font-weight: 700; color: #1d4ed8; position: sticky; left: 0; z-index: 10;">
                    🎯 规范计算与强度校核结果组 (Calculated Results & Compliance)
                </td>
            </tr>`;
            filteredResultKeys.forEach(k => {
                tbHtml += renderTransposedRow(k, tab, results);
            });
        }

        tbody.innerHTML = tbHtml;
    }

    function renderTransposedRow(k, tab, results) {
        const meta = getParamMeta(k, tab);
        let rowHtml = `<tr>
            <td style="font-weight: 600; color: #1e293b; position: sticky; left: 0; background: #ffffff; z-index: 10; border-right: 2px solid #cbd5e1; white-space: nowrap !important;">
                ${meta.name}
            </td>
            <td style="text-align: center; white-space: nowrap !important;"><span class="param-code-pill">${meta.symbol || k}</span></td>
            <td style="text-align: center; white-space: nowrap !important;"><span class="unit-badge">${meta.unit}</span></td>
            <td class="desc-text" style="white-space: nowrap !important;">${meta.desc}</td>`;

        results.forEach(row => {
            let val = row[k];
            let displayVal = val;
            let cellStyle = "text-align: right; white-space: nowrap !important;";

            if (k === 'res_is_compliant' || k === 'is_compliant') {
                if (val === true) {
                    displayVal = '<span class="status-badge status-success">✔ 合格 (PASS)</span>';
                } else if (val === false) {
                    displayVal = '<span class="status-badge status-error">✘ 未达标 (FAIL)</span>';
                } else {
                    displayVal = '<span style="color:#64748b;">待核验</span>';
                }
                cellStyle = "text-align: center; white-space: nowrap !important;";
            } else if (typeof val === 'boolean') {
                if (k.endsWith('exempted')) {
                    displayVal = val ? '<span style="color:#15803d; font-weight:700;">✔ 满足免除条件</span>' : '<span style="color:#b91c1c; font-weight:700;">✘ 不免除 (需计算)</span>';
                } else if (k.endsWith('required')) {
                    displayVal = val ? '<span style="color:#b91c1c; font-weight:700;">⚠️ 需附加冲击校核</span>' : '<span style="color:#15803d; font-weight:700;">常规液舱 (免除)</span>';
                } else if (k.endsWith('risk')) {
                    displayVal = val ? '<span style="color:#b91c1c; font-weight:700;">⚠️ 存在共振风险</span>' : '<span style="color:#15803d; font-weight:700;">✔ 无共振风险</span>';
                } else {
                    displayVal = val ? '是' : '否';
                }
                cellStyle = "text-align: center; white-space: nowrap !important;";
            } else if (typeof val === 'number') {
                displayVal = Number.isInteger(val) ? val : Number(val.toFixed(3));
                if (k.startsWith('res_') && !k.includes('ratio')) {
                    cellStyle += " font-weight: 700; color: #1d4ed8;";
                }
                if (k.includes('ratio')) {
                    cellStyle += val >= 1.0 ? " color: #16a34a; font-weight: 700;" : " color: #dc2626; font-weight: 700;";
                }
            } else if (val === undefined || val === null || val === '') {
                displayVal = '<span style="color:#94a3b8;">-</span>';
                cellStyle = "text-align: center; white-space: nowrap !important;";
            }
            rowHtml += `<td style="${cellStyle}">${displayVal}</td>`;
        });
        rowHtml += `</tr>`;
        return rowHtml;
    }

    function fillFlatTableData(thead, tbody, tab, results) {
        // 1. 结构化提取无重复的列
        const inputKeys = [];
        const resultKeys = [];

        results.forEach(row => {
            Object.keys(row).forEach(k => {
                if (k.startsWith('_') || k === '工况编号') return;
                if (k.startsWith('res_')) {
                    const cleanK = k.replace(/^res_/, '');
                    if (!['status', 'is_discrete_geometry', 'special_consideration', 'report_md'].includes(cleanK) && !resultKeys.includes(k)) {
                        resultKeys.push(k);
                    }
                } else {
                    if (!inputKeys.includes(k)) inputKeys.push(k);
                }
            });
        });

        // 剔除与输入重复的 res_ 字段
        const filteredResultKeys = resultKeys.filter(k => {
            const cleanK = k.replace(/^res_/, '');
            return !inputKeys.includes(cleanK);
        });

        if (filteredResultKeys.includes('res_is_compliant')) {
            filteredResultKeys.splice(filteredResultKeys.indexOf('res_is_compliant'), 1);
            filteredResultKeys.push('res_is_compliant');
        }

        const keys = ['工况编号', ...inputKeys, ...filteredResultKeys];

        // 2. 表头
        let thHtml = '<tr>';
        keys.forEach(k => {
            if (k === '工况编号') {
                thHtml += `<th style="width: 70px; min-width: 70px; position: sticky; left: 0; background: #f8fafc; z-index: 12; text-align: center; border-right: 2px solid #cbd5e1; white-space: nowrap !important;">工况 (#)</th>`;
            } else if (k === 'res_is_compliant') {
                thHtml += `<th style="min-width: 125px; text-align: center; background: #ecfdf5; color: #047857; white-space: nowrap !important; border-bottom: 2px solid #059669;">综合评定 (Compliance)</th>`;
            } else {
                const meta = getParamMeta(k, tab);
                const unitLabel = (meta.unit && meta.unit !== '-') ? ` (${meta.unit})` : '';
                const symLabel = (meta.symbol && meta.symbol !== '-' && meta.symbol !== meta.name) ? ` [${meta.symbol}]` : '';
                const isRes = k.startsWith('res_');
                const headerBg = isRes ? '#eff6ff' : '#f8fafc';
                const headerColor = isRes ? '#1e40af' : '#1e293b';
                thHtml += `<th style="min-width: 110px; background: ${headerBg}; color: ${headerColor}; text-align: center; white-space: nowrap !important; border-right: 1px solid #cbd5e1;">${meta.name}${symLabel}${unitLabel}</th>`;
            }
        });
        thHtml += '</tr>';
        thead.innerHTML = thHtml;

        // 3. 表体数据
        let tbHtml = '';
        results.forEach((row, idx) => {
            tbHtml += `<tr>`;
            keys.forEach(k => {
                let val = row[k];
                if (k === '工况编号') {
                    const cid = val !== undefined ? val : idx + 1;
                    tbHtml += `<td style="position: sticky; left: 0; background: #ffffff; z-index: 11; font-weight: 700; text-align: center; color: #1e40af; border-right: 2px solid #cbd5e1; white-space: nowrap !important;">${cid}</td>`;
                    return;
                }

                let displayVal = val;
                let cellStyle = "text-align: right; white-space: nowrap !important;";

                if (k === 'res_is_compliant' || k === 'is_compliant') {
                    if (val === true) {
                        displayVal = '<span class="status-badge status-success">✔ 合格 (PASS)</span>';
                    } else if (val === false) {
                        displayVal = '<span class="status-badge status-error">✘ 未达标 (FAIL)</span>';
                    } else {
                        displayVal = '<span style="color:#64748b;">待核验</span>';
                    }
                    cellStyle = "text-align: center; white-space: nowrap !important;";
                } else if (typeof val === 'boolean') {
                    if (k.endsWith('exempted')) {
                        displayVal = val ? '<span style="color:#15803d; font-weight:700;">✔ 免除</span>' : '<span style="color:#b91c1c; font-weight:700;">✘ 不免除</span>';
                    } else if (k.endsWith('required')) {
                        displayVal = val ? '<span style="color:#b91c1c; font-weight:700;">⚠️ 需附加冲击</span>' : '<span style="color:#15803d; font-weight:700;">常规液舱</span>';
                    } else if (k.endsWith('risk')) {
                        displayVal = val ? '<span style="color:#b91c1c; font-weight:700;">⚠️ 共振风险</span>' : '<span style="color:#15803d; font-weight:700;">✔ 安全</span>';
                    } else {
                        displayVal = val ? '是' : '否';
                    }
                    cellStyle = "text-align: center; white-space: nowrap !important;";
                } else if (typeof val === 'number') {
                    displayVal = Number.isInteger(val) ? val : Number(val.toFixed(3));
                    if (k.startsWith('res_') && !k.includes('ratio')) {
                        cellStyle += " font-weight: 700; color: #1d4ed8;";
                    }
                    if (k.includes('ratio')) {
                        cellStyle += val >= 1.0 ? " color: #16a34a; font-weight: 700;" : " color: #dc2626; font-weight: 700;";
                    }
                } else if (val === undefined || val === null || val === '') {
                    displayVal = '-';
                    cellStyle = "text-align: center; color: #94a3b8; white-space: nowrap !important;";
                } else {
                    cellStyle = "text-align: center; white-space: nowrap !important;";
                }

                tbHtml += `<td style="${cellStyle}">${displayVal}</td>`;
            });
            tbHtml += `</tr>`;
        });
        tbody.innerHTML = tbHtml;
    }

    function initDynamicControls() {
        // Tab 1 高密度液货展开控制
        const selHighDensity = document.getElementById('sl-is_high_density');
        const boxHighDensity = document.getElementById('sl-high-density-box');
        if (selHighDensity && boxHighDensity) {
            selHighDensity.addEventListener('change', () => {
                boxHighDensity.style.display = (selHighDensity.value === 'true') ? 'block' : 'none';
            });
        }

        // Tab 3 Ca 预设切换
        const caTypeSel = document.getElementById('pl-ca_type');
        if (caTypeSel) {
            caTypeSel.addEventListener('change', () => {
                const val = caTypeSel.value;
                const betaInput = document.getElementById('pl-beta_a');
                const alphaInput = document.getElementById('pl-alpha_a');
                const caMaxInput = document.getElementById('pl-ca_max');
                if ("纵骨架式" in val || val.includes("纵骨架式")) {
                    if (betaInput) betaInput.value = "0.90";
                    if (alphaInput) alphaInput.value = "0.50";
                    if (caMaxInput) caMaxInput.value = "0.80";
                } else if ("横骨架式" in val || val.includes("横骨架式")) {
                    if (betaInput) betaInput.value = "0.90";
                    if (alphaInput) alphaInput.value = "1.00";
                    if (caMaxInput) caMaxInput.value = "0.80";
                } else if ("其他" in val || val.includes("横舱壁")) {
                    if (betaInput) betaInput.value = "0.80";
                    if (alphaInput) alphaInput.value = "0.00";
                    if (caMaxInput) caMaxInput.value = "0.80";
                }
            });
        }

        // Tab 4 型材类型与面板 Frame 显隐
        const profSel = document.getElementById('st-profile_type');
        const flangeFrame = document.getElementById('flange-frame-stiffener');
        const fuInput = document.getElementById('st-fu');

        function updateProfileControls() {
            if (!profSel) return;
            const val = profSel.value;
            if (flangeFrame) {
                flangeFrame.style.display = (val === 'T' || val === 'angle') ? 'block' : 'none';
            }
            if (fuInput) {
                if (val === 'bulb') fuInput.value = "1.03";
                else if (val === 'angle') fuInput.value = "1.15";
                else fuInput.value = "1.00";
            }
        }
        if (profSel) profSel.addEventListener('change', updateProfileControls);

        // Tab 4 支承条件切换
        const suppSel = document.getElementById('st-support_type');
        if (suppSel) {
            suppSel.addEventListener('change', () => {
                const val = suppSel.value;
                const fbdgInput = document.getElementById('st-f_bdg');
                const fmInput = document.getElementById('st-f_m');
                if (val.includes("两端固定-水平")) {
                    if (fbdgInput) fbdgInput.value = "12.0";
                    if (fmInput) fmInput.value = "2.00";
                } else if (val.includes("两端固定-垂直")) {
                    if (fbdgInput) fbdgInput.value = "10.0";
                    if (fmInput) fmInput.value = "2.33";
                } else if (val.includes("一端固定")) {
                    if (fbdgInput) fbdgInput.value = "8.0";
                    if (fmInput) fmInput.value = "1.77";
                } else if (val.includes("简支")) {
                    if (fbdgInput) fbdgInput.value = "8.0";
                    if (fmInput) fmInput.value = "1.00";
                }
            });
        }

        // 载荷同步按钮
        const btnSyncPslh = document.getElementById('btn-sync-pslh');
        if (btnSyncPslh) {
            btnSyncPslh.addEventListener('click', () => {
                const pRes = lastCalculations['pressure'];
                if (pRes && pRes.result && pRes.result.P_slh_l_max) {
                    const pVal = pRes.result.P_slh_l_max;
                    const plPslh = document.getElementById('pl-P_slh');
                    const stPslh = document.getElementById('st-P_slh');
                    const stPtrip = document.getElementById('st-P_trip');
                    if (plPslh) plPslh.value = pVal;
                    if (stPslh) stPslh.value = pVal;
                    if (stPtrip) stPtrip.value = pVal;
                    showToast(`✅ 已将晃荡设计压力 P_slh = ${pVal} kN/m² 同步至外板与骨材模块！`, 'success');
                } else {
                    showToast('⚠️ 请先在当前选项卡执行计算以获取最新压力！', 'warning');
                }
            });
        }

        const btnSyncPi = document.getElementById('btn-sync-pi');
        if (btnSyncPi) {
            btnSyncPi.addEventListener('click', () => {
                const ltRes = lastCalculations['large_tank'];
                if (ltRes && ltRes.result && ltRes.result.P_i_max_envelope) {
                    const piVal = ltRes.result.P_i_max_envelope;
                    const plPi = document.getElementById('pl-P_i');
                    const stPi = document.getElementById('st-P_i');
                    if (plPi) plPi.value = piVal;
                    if (stPi) stPi.value = piVal;
                    showToast(`✅ 已将冲击包络压力 P_i = ${piVal} kN/m² 同步至外板与骨材模块！`, 'success');
                } else {
                    showToast('⚠️ 请先在大型液舱选项卡执行计算以获取最新冲击压力！', 'warning');
                }
            });
        }

        // 截面模数在线推导
        const btnDeriveZ = document.getElementById('btn-derive-z');
        if (btnDeriveZ) {
            btnDeriveZ.addEventListener('click', async () => {
                try {
                    const payload = {
                        profile_type: document.getElementById('st-profile_type').value,
                        h_w: parseFloat(document.getElementById('st-h_w').value) || 250.0,
                        tw_act: parseFloat(document.getElementById('st-tw_act').value) || 15.0,
                        b_f: parseFloat(document.getElementById('st-b_f').value) || 90.0,
                        t_f: parseFloat(document.getElementById('st-t_f').value) || 12.0,
                        t_p: parseFloat(document.getElementById('st-t_p').value) || 14.0,
                        l_bdg: parseFloat(document.getElementById('st-l_bdg').value) || 2.5,
                        phi_w_deg: parseFloat(document.getElementById('st-phi_w_deg').value) || 90.0,
                        has_tripping_bracket: document.getElementById('st-has_tripping_bracket').value === 'true'
                    };

                    const res = await window.api.deriveZ(payload);
                    if (res && res.data && res.data.Z_pl !== undefined) {
                        const zVal = res.data.Z_pl;
                        const zActInput = document.getElementById('st-Z_act');
                        if (zActInput) zActInput.value = zVal;

                        showToast(`⚡ 截面推导成功: Z_pl = ${zVal} cm³ (型材: ${res.data.profile_type}, β=${res.data.beta}, γ=${res.data.gamma})`, 'success');
                        runCurrentCalculation();
                    }
                } catch (e) {
                    showToast(`❌ 截面尺寸推导失败: ${e.message}`, 'error');
                }
            });
        }
    }

    function initDropZones() {
        ['pressure', 'large_tank', 'plating', 'stiffener'].forEach(tab => {
            const dropZone = document.getElementById(`drop-zone-${tab}`);
            if (!dropZone) return;

            dropZone.addEventListener('dragover', (e) => {
                e.preventDefault();
                dropZone.classList.add('dragover');
            });

            dropZone.addEventListener('dragleave', () => {
                dropZone.classList.remove('dragover');
            });

            dropZone.addEventListener('drop', async (e) => {
                e.preventDefault();
                dropZone.classList.remove('dragover');
                const files = e.dataTransfer.files;
                if (files.length > 0) {
                    await handleBatchUpload(files[0]);
                }
            });

            dropZone.addEventListener('click', () => {
                const fileInput = document.getElementById('batch-file-input');
                if (fileInput) fileInput.click();
            });
        });
    }

    let fillingHeightsData = [];
    let selectedFillingIndex = -1;

    function initFillingHeightsTable() {
        const btnAuto = document.getElementById('btn-auto-grid');
        const btnAdd = document.getElementById('btn-add-height');
        const btnEdit = document.getElementById('btn-edit-height');
        const btnDel = document.getElementById('btn-del-height');
        const btnClear = document.getElementById('btn-clear-heights');
        const btnSavePoint = document.getElementById('btn-save-point');

        if (btnAuto) {
            btnAuto.addEventListener('click', generateStandardProfileGrid);
        }
        if (btnAdd) {
            btnAdd.addEventListener('click', () => openEditPointModal(-1));
        }
        if (btnEdit) {
            btnEdit.addEventListener('click', () => {
                if (selectedFillingIndex >= 0 && selectedFillingIndex < fillingHeightsData.length) {
                    openEditPointModal(selectedFillingIndex);
                } else {
                    showToast('请先点击选中要修改的行', 'warning');
                }
            });
        }
        if (btnDel) {
            btnDel.addEventListener('click', () => {
                if (selectedFillingIndex >= 0 && selectedFillingIndex < fillingHeightsData.length) {
                    fillingHeightsData.splice(selectedFillingIndex, 1);
                    selectedFillingIndex = -1;
                    renderFillingHeightsTable();
                    showToast('已删除选中高度层', 'info');
                } else {
                    showToast('请先点击选中要删除的行', 'warning');
                }
            });
        }
        if (btnClear) {
            btnClear.addEventListener('click', () => {
                fillingHeightsData = [];
                selectedFillingIndex = -1;
                renderFillingHeightsTable();
                showToast('已清空装载高度剖面表格', 'info');
            });
        }
        if (btnSavePoint) {
            btnSavePoint.addEventListener('click', saveEditPoint);
        }

        // 默认初始化标准网格
        generateStandardProfileGrid();
    }

    function generateStandardProfileGrid() {
        const h_tk_el = document.getElementById('sl-h_tk');
        const l_tk_el = document.getElementById('sl-l_tk');
        const b_tk_el = document.getElementById('sl-b_tk');
        const isHigh_el = document.getElementById('sl-is_high_density');
        const rho_L_el = document.getElementById('sl-rho_L');
        const rho_part_el = document.getElementById('sl-rho_part');
        const f_cd_el = document.getElementById('sl-f_cd');

        const h_tk = h_tk_el ? (parseFloat(h_tk_el.value) || 15.0) : 15.0;
        const l_tk = l_tk_el ? (parseFloat(l_tk_el.value) || 20.0) : 20.0;
        const b_tk = b_tk_el ? (parseFloat(b_tk_el.value) || 14.0) : 14.0;
        const isHigh = isHigh_el ? (isHigh_el.value === 'true') : false;
        const rho_L = rho_L_el ? (parseFloat(rho_L_el.value) || 1.025) : 1.025;
        const rho_part = rho_part_el ? (parseFloat(rho_part_el.value) || 1.25) : 1.25;
        const f_cd = f_cd_el ? (parseFloat(f_cd_el.value) || 1.0) : 1.0;

        let h_part = h_tk;
        if (isHigh && rho_part > 0) {
            h_part = (h_tk * rho_L * f_cd) / rho_part;
        }

        fillingHeightsData = [];
        for (let i = 1; i <= 19; i++) {
            const ratio = Math.round(i * 0.05 * 100) / 100;
            const h_fill = Math.round(ratio * h_tk * 100) / 100;
            if (isHigh && h_fill > h_part + 1e-4) {
                continue;
            }
            fillingHeightsData.push({
                ratio: ratio,
                h: h_fill,
                l: l_tk,
                b: b_tk
            });
        }

        if (isHigh && h_part < h_tk * 0.95) {
            const hp_ratio = Math.round((h_part / h_tk) * 100) / 100;
            if (!fillingHeightsData.some(d => Math.abs(d.h - h_part) < 0.05)) {
                fillingHeightsData.push({
                    ratio: hp_ratio,
                    h: Math.round(h_part * 100) / 100,
                    l: l_tk,
                    b: b_tk
                });
                fillingHeightsData.sort((a, b) => a.h - b.h);
            }
        }

        selectedFillingIndex = -1;
        renderFillingHeightsTable();
    }

    function renderFillingHeightsTable() {
        const tbody = document.getElementById('tbody-filling-grid');
        if (!tbody) return;
        if (fillingHeightsData.length === 0) {
            tbody.innerHTML = '<tr><td colspan="4" style="text-align: center; color: #94a3b8; padding: 16px;">表格为空，点击上方“⚡ 自动生成网格”或“➕ 增加高度”添加</td></tr>';
            return;
        }

        const h_tk_el = document.getElementById('sl-h_tk');
        const h_tk = h_tk_el ? (parseFloat(h_tk_el.value) || 15.0) : 15.0;

        let html = '';
        fillingHeightsData.forEach((row, idx) => {
            const isSelected = (idx === selectedFillingIndex);
            const ratio = (row.ratio !== undefined) ? row.ratio : (row.h / h_tk);
            html += `<tr class="${isSelected ? 'selected' : ''}" data-index="${idx}">
                <td style="text-align: center;">${ratio.toFixed(2)}</td>
                <td style="text-align: center; font-weight: 600; color: #1e3a8a;">${Number(row.h).toFixed(2)}</td>
                <td style="text-align: center;">${Number(row.l).toFixed(2)}</td>
                <td style="text-align: center;">${Number(row.b).toFixed(2)}</td>
            </tr>`;
        });
        tbody.innerHTML = html;

        tbody.querySelectorAll('tr').forEach(tr => {
            tr.addEventListener('click', () => {
                const idx = parseInt(tr.getAttribute('data-index'), 10);
                if (selectedFillingIndex === idx) {
                    selectedFillingIndex = -1;
                } else {
                    selectedFillingIndex = idx;
                }
                renderFillingHeightsTable();
            });
            tr.addEventListener('dblclick', () => {
                const idx = parseInt(tr.getAttribute('data-index'), 10);
                openEditPointModal(idx);
            });
        });
    }

    window.openEditPointModal = function (idx) {
        const modal = document.getElementById('modal-edit-point');
        const titleEl = document.getElementById('modal-edit-title');
        const idxInput = document.getElementById('edit-point-index');
        const hInput = document.getElementById('edit-h');
        const lInput = document.getElementById('edit-l');
        const bInput = document.getElementById('edit-b');

        const defL = parseFloat(document.getElementById('sl-l_tk').value) || 20.0;
        const defB = parseFloat(document.getElementById('sl-b_tk').value) || 14.0;

        idxInput.value = idx;
        if (idx >= 0 && idx < fillingHeightsData.length) {
            titleEl.innerText = `修改装载高度 (第 ${idx + 1} 层)`;
            const item = fillingHeightsData[idx];
            hInput.value = item.h;
            lInput.value = item.l;
            bInput.value = item.b;
        } else {
            titleEl.innerText = "增加自定义装载高度点";
            hInput.value = "7.5";
            lInput.value = defL;
            bInput.value = defB;
        }

        if (modal) {
            modal.style.display = 'flex';
            modal.classList.add('open');
        }
    };

    window.closeEditPointModal = function () {
        const modal = document.getElementById('modal-edit-point');
        if (modal) {
            modal.classList.remove('open');
            modal.style.display = 'none';
        }
    };

    function saveEditPoint() {
        const idx = parseInt(document.getElementById('edit-point-index').value, 10);
        const h = parseFloat(document.getElementById('edit-h').value);
        const l = parseFloat(document.getElementById('edit-l').value);
        const b = parseFloat(document.getElementById('edit-b').value);
        const h_tk = parseFloat(document.getElementById('sl-h_tk').value) || 15.0;

        if (isNaN(h) || h <= 0) {
            showToast('请输入有效的装载高度 h > 0', 'warning');
            return;
        }
        if (isNaN(l) || l <= 0 || isNaN(b) || b <= 0) {
            showToast('请输入有效的液舱长宽 l_tk, b_tk > 0', 'warning');
            return;
        }

        const ratio = Math.round((h / h_tk) * 100) / 100;
        const newPoint = { ratio, h, l, b };

        if (idx >= 0 && idx < fillingHeightsData.length) {
            fillingHeightsData[idx] = newPoint;
            showToast(`已更新第 ${idx + 1} 层高度参数`, 'success');
        } else {
            fillingHeightsData.push(newPoint);
            showToast(`已新增高度层 h = ${h.toFixed(2)}m`, 'success');
        }

        fillingHeightsData.sort((p1, p2) => p1.h - p2.h);
        closeEditPointModal();
        renderFillingHeightsTable();
    }

    function getFormValues(tab) {
        const pane = document.getElementById(`tab-${tab}`);
        const inputs = pane.querySelectorAll('input, select');
        const payload = {};
        inputs.forEach(input => {
            if (!input.id) return;
            const key = input.id.replace(/^[a-z]+-/, '');
            let val = input.value;
            if (input.type === 'number') {
                val = parseFloat(val);
                if (isNaN(val)) val = 0.0;
            } else if (val === 'true') {
                val = true;
            } else if (val === 'false') {
                val = false;
            }
            payload[key] = val;
        });

        if (tab === 'pressure' && fillingHeightsData && fillingHeightsData.length > 0) {
            payload.filling_heights = fillingHeightsData;
        }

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

            // 更新同步按钮文本
            if (currentTab === 'pressure' && data.P_slh_l_max) {
                const btnSyncPslh = document.getElementById('btn-sync-pslh');
                if (btnSyncPslh) {
                    btnSyncPslh.innerText = `🔄 将此设计压力 (${data.P_slh_l_max} kN/m²) 同步至外板与骨材模块`;
                }
            } else if (currentTab === 'large_tank' && data.P_i_max_envelope) {
                const btnSyncPi = document.getElementById('btn-sync-pi');
                if (btnSyncPi) {
                    btnSyncPi.innerText = `🔄 将此冲击包络压力 (${data.P_i_max_envelope} kN/m²) 同步至构件校核模块`;
                }
            }
        } catch (e) {
            badge.className = 'result-badge result-badge-error';
            badge.innerText = `❌ 计算异常: ${e.message}`;
            if (reportContainer) {
                reportContainer.innerHTML = `<p style="color: #dc2626;">计算发生错误: ${e.message}</p>`;
            }
        }
    }

    function renderResultBadge(badge, tab, data) {
        if (tab === 'pressure') {
            badge.className = 'result-badge result-badge-success';
            badge.innerHTML = `<div><strong>晃荡压力包络完成</strong>: 纵向 P_slh-l = <strong>${data.P_slh_l_max}</strong> kN/m² | 横向 P_slh-t = <strong>${data.P_slh_t_max}</strong> kN/m² | 强肋骨 P_wf = ${data.P_slh_wf} kN/m²</div>`;
        } else if (tab === 'large_tank') {
            const hasRisk = data.pitch_resonance_risk || data.roll_resonance_risk;
            badge.className = hasRisk ? 'result-badge result-badge-warning' : 'result-badge result-badge-success';
            const riskText = hasRisk ? '⚠️ 存在液体与船舶运动共振风险!' : '✅ 无危险共振风险';
            badge.innerHTML = `<div><strong>大型液舱冲击包络</strong>: 最大冲击压力 P_i-max = <strong>${data.P_i_max_envelope}</strong> kN/m² | 上部纵向 P_i-l = ${data.P_i_l} kN/m² (${riskText})</div>`;
        } else if (tab === 'plating') {
            const isPass = data.is_compliant !== false;
            badge.className = isPass ? 'result-badge result-badge-success' : 'result-badge result-badge-error';
            const icon = isPass ? '✅' : '❌';
            const govDesc = data.gov_is_impact ? '冲击载荷控制' : '晃荡载荷控制';
            badge.innerHTML = `<div><strong>${icon} 舱壁板厚校核${isPass ? '合格' : '不足'}</strong>: 要求毛厚度 = <strong>${data.t_gross_gov} mm</strong> | 实取 = <strong>${data.t_act} mm</strong> (裕量比: <strong>${data.ratio_plate}</strong> | ${govDesc})</div>`;
        } else if (tab === 'stiffener') {
            const isPass = data.is_compliant !== false;
            badge.className = isPass ? 'result-badge result-badge-success' : 'result-badge result-badge-error';
            const icon = isPass ? '✅' : '❌';
            badge.innerHTML = `<div><strong>${icon} 骨材与支撑构件校核${isPass ? '合格' : '不足'}</strong>: 包络模数要求 = <strong>${data.Z_req_gov} cm³</strong> | 实供 = <strong>${data.Z_act} cm³</strong> (模数裕量比: <strong>${data.ratio_Z}</strong> | 腹板厚裕量比: <strong>${data.ratio_tw}</strong>)</div>`;
        }
    }

    function renderResultTable(container, tab, data) {
        if (!container) return;
        const keys = Object.keys(data).filter(k => !k.startsWith('_') && k !== 'report_md' && k !== 'status' && k !== 'details' && k !== 'warnings' && k !== 'notes');

        // 区分输出结果组与输入参数组
        const resultKeys = [];
        const inputKeys = [];

        keys.forEach(k => {
            const meta = getParamMeta(k, tab);
            if (meta.group === 'result' || k.startsWith('res_') || k.includes('req') || k.includes('max') || k.includes('gov') || k.includes('ratio') || k.includes('compliant') || k.includes('exempted') || k.includes('risk') || k.startsWith('P_') || k.startsWith('T_') || k.startsWith('t_')) {
                resultKeys.push(k);
            } else {
                inputKeys.push(k);
            }
        });

        let html = `
        <table class="batch-table" style="table-layout: auto; width: 100%;">
            <thead>
                <tr>
                    <th style="min-width: 150px;">指标名称 / 物理含义</th>
                    <th style="width: 80px; text-align: center;">规范符号</th>
                    <th style="min-width: 100px; text-align: right;">计算数值</th>
                    <th style="width: 75px; text-align: center;">物理单位</th>
                    <th style="min-width: 220px;">规范依据与判定结论</th>
                </tr>
            </thead>
            <tbody>
        `;

        function buildRowHtml(k, val) {
            const meta = getParamMeta(k, tab);
            let displayVal = val;
            let noteDisplay = meta.desc;
            let valStyle = 'text-align: right;';

            if (val === true) {
                displayVal = '<span class="status-badge status-success">合格 (PASS)</span>';
                noteDisplay = '✔ 完全满足 DNV 规范规定要求';
            } else if (val === false) {
                displayVal = '<span class="status-badge status-error">不达标 (FAIL)</span>';
                noteDisplay = '✘ 构件尺寸不足或应力超限，需加固';
            } else if (typeof val === 'number') {
                displayVal = Number.isInteger(val) ? val : Number(val.toFixed(3));
                if (k.includes('ratio')) {
                    if (val >= 1.0) {
                        valStyle += ' color: #16a34a; font-weight: 700;';
                        noteDisplay = '✔ 满足规范要求且留有安全储备';
                    } else {
                        valStyle += ' color: #dc2626; font-weight: 700;';
                        noteDisplay = '✘ 裕量不足 (需 ≥ 1.0)';
                    }
                } else if (k.includes('req') || k.includes('max') || k.includes('gov') || k.startsWith('P_')) {
                    valStyle += ' font-weight: 700; color: #1d4ed8;';
                }
            } else if (val === undefined || val === null) {
                displayVal = '-';
            }

            return `<tr>
                <td style="font-weight:600; color:#1e293b;">${meta.name}</td>
                <td style="text-align:center;"><span class="param-code-pill">${meta.symbol || k}</span></td>
                <td style="${valStyle}">${displayVal}</td>
                <td style="text-align:center;"><span class="unit-badge">${meta.unit}</span></td>
                <td style="color: #475569; font-size: 12px;">${noteDisplay}</td>
            </tr>`;
        }

        if (resultKeys.length > 0) {
            html += `<tr class="batch-group-header">
                <td colspan="5" style="background: #eff6ff; font-weight: 700; color: #1d4ed8; padding: 7px 12px;">
                    🎯 规范计算与强度校核指标 (Calculated Results & Compliance)
                </td>
            </tr>`;
            resultKeys.forEach(k => {
                html += buildRowHtml(k, data[k]);
            });
        }

        if (inputKeys.length > 0) {
            html += `<tr class="batch-group-header">
                <td colspan="5" style="background: #f1f5f9; font-weight: 700; color: #1e3a8a; padding: 7px 12px;">
                    📋 当前设定设计参数 (Design Parameters)
                </td>
            </tr>`;
            inputKeys.forEach(k => {
                html += buildRowHtml(k, data[k]);
            });
        }

        html += '</tbody></table>';
        container.innerHTML = html;
    }

    async function handleBatchUpload(file) {
        const tab = currentTab;
        const statusEl = document.getElementById(`batch-status-${tab}`);
        const toggleBar = document.getElementById(`batch-toggle-${tab}`);
        const btnExportExcel = document.getElementById('btn-export-excel');

        if (statusEl) {
            statusEl.style.display = 'block';
            statusEl.innerHTML = `<span style="color:#2563eb;">⏳ 正在上传并计算表格 ${file.name} 中...</span>`;
        }

        try {
            const res = await window.api.uploadBatchFile(file, tab);
            const data = res.data || [];
            batchResultsStore[tab] = data;

            if (statusEl) {
                statusEl.innerHTML = `<span style="color:#16a34a;">✅ 成功导入并完成 ${data.length} 个工况批量规范计算！</span>`;
            }

            if (toggleBar) toggleBar.style.display = 'flex';
            if (btnExportExcel) btnExportExcel.disabled = false;

            renderBatchTable(tab);
            showToast(`✅ 批量计算完成，共计 ${data.length} 个工况！`, 'success');
        } catch (e) {
            if (statusEl) {
                statusEl.innerHTML = `<span style="color:#dc2626;">❌ 批量计算失败: ${e.message}</span>`;
            }
            showToast(`❌ 批量计算失败: ${e.message}`, 'error');
        }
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
            if (e.target.files.length > 0) {
                await handleBatchUpload(e.target.files[0]);
                fileInput.value = '';
            }
        });

        document.getElementById('btn-export-excel').addEventListener('click', async () => {
            const data = batchResultsStore[currentTab];
            if (!data || data.length === 0) {
                showToast('当前暂无批量计算结果可导出！', 'warning');
                return;
            }
            try {
                const blob = await window.api.exportBatchExcel(currentTab, data);
                const url = window.URL.createObjectURL(blob);
                const a = document.createElement('a');
                a.href = url;
                a.download = `SloshingLoads_${currentTab}_BatchResults.xlsx`;
                document.body.appendChild(a);
                a.click();
                a.remove();
                window.URL.revokeObjectURL(url);
                showToast('✅ 批量计算结果已导出为 Excel！', 'success');
            } catch (e) {
                showToast(`❌ 导出 Excel 失败: ${e.message}`, 'error');
            }
        });

        document.getElementById('btn-reset').addEventListener('click', () => {
            location.reload();
        });

        const btnModalExport = document.getElementById('btn-modal-export-excel');
        if (btnModalExport) {
            btnModalExport.addEventListener('click', () => {
                document.getElementById('btn-export-excel').click();
            });
        }

        // 导出 Markdown 与 Word
        document.querySelectorAll('.btn-export-md').forEach(btn => {
            btn.addEventListener('click', async () => {
                const tab = btn.getAttribute('data-tab');
                const last = lastCalculations[tab];
                if (!last || !last.result || !last.result.report_md) {
                    showToast('请先执行计算以生成报告内容！', 'warning');
                    return;
                }
                try {
                    const blob = await window.api.exportMarkdown({
                        filename: `SloshingLoads_${tab}_Report.md`,
                        markdown_content: last.result.report_md
                    });
                    const url = window.URL.createObjectURL(blob);
                    const a = document.createElement('a');
                    a.href = url;
                    a.download = `SloshingLoads_${tab}_Report.md`;
                    document.body.appendChild(a);
                    a.click();
                    a.remove();
                    window.URL.revokeObjectURL(url);
                    showToast('✅ Markdown 计算书已成功导出！', 'success');
                } catch (e) {
                    showToast(`❌ 导出 Markdown 失败: ${e.message}`, 'error');
                }
            });
        });

        document.querySelectorAll('.btn-export-docx').forEach(btn => {
            btn.addEventListener('click', async () => {
                const tab = btn.getAttribute('data-tab');
                const last = lastCalculations[tab];
                if (!last || !last.result) {
                    showToast('请先执行计算以生成报告内容！', 'warning');
                    return;
                }
                try {
                    const blob = await window.api.exportDocx({
                        submodule: tab,
                        title: SUBMODULE_TITLES[tab] || "液舱晃荡载荷与构件校核计算书",
                        input_data: last.inputs,
                        result_data: last.result,
                        report_md: last.result.report_md || ""
                    });
                    const url = window.URL.createObjectURL(blob);
                    const a = document.createElement('a');
                    a.href = url;
                    a.download = `SloshingLoads_${tab}_Report.docx`;
                    document.body.appendChild(a);
                    a.click();
                    a.remove();
                    window.URL.revokeObjectURL(url);
                    showToast('✅ Word (.docx) 规范计算书已成功导出！', 'success');
                } catch (e) {
                    showToast(`❌ 导出 Word 失败: ${e.message}`, 'error');
                }
            });
        });
    }

    document.addEventListener('DOMContentLoaded', () => {
        initTabs();
        initSubTabs();
        initBatchToggleButtons();
        initDynamicControls();
        initFillingHeightsTable();
        initDropZones();
        initActions();
        initModalEvents();

        // 默认自动触发当前选项卡首次计算
        runCurrentCalculation();
    });
})();
