/**
 * Bottom Slamming Application Frontend Controller
 * 依据 DNV-RU-SHIP Pt.3 Ch.10 Sec.1 [1], [2], [3]
 * 扁平化风格，支持规范计算报告/指标表格双视角、Word/Markdown 导出、截面塑性模数在线推导、多工况转置矩阵批量对比与实时规范约束告警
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
        pressure: "船底砰击设计压力计算书 (Bottom Slamming Pressure)",
        plating: "船底外板厚度校核计算书 (Bottom Plating Scantling)",
        stiffener: "船底纵骨腹板与模数校核计算书 (Bottom Stiffener Scantling)",
        psm: "双层底强构件 PSM 校核计算书 (Bottom PSM Scantling)",
    };

    /**
     * 规范参数元数据字典 (覆盖全模块设计输入、计算输出与求解状态)
     */
    const PARAM_METADATA = {
        pressure: {
            x: { name: "距艏端 F.E. 距离 x", symbol: "x", desc: "所校核截面距艏端 F.E. 纵向距离 (Fore End)", unit: "m", group: "input" },
            T_F: { name: "艏端设计吃水 TF", symbol: "T_F", desc: "设计底部砰击吃水 (正常压载 TF-f 或 空舱营运 TF-e)", unit: "m", group: "input" },
            B_B: { name: "船底计算宽度 BB", symbol: "B_B", desc: "基线上方 0.15 TF 高度处测得的船底宽度", unit: "m", group: "input" },
            B: { name: "船体型宽 B", symbol: "B", desc: "船体型宽 (Moulded Breadth)", unit: "m", group: "input" },
            L: { name: "规范船长 L", symbol: "L", desc: "DNV 规范计算船长 (Rule Length, 垂线间长 L_pp)", unit: "m", group: "input" },
            Cb: { name: "方形系数 Cb", symbol: "C_B", desc: "设计水线方形系数 (Block Coefficient)", unit: "-", group: "input" },
            condition: { name: "压载工况类别", symbol: "-", desc: "normal_ballast: 正常压载 / heavy_ballast: 重压载工况", unit: "-", group: "input" },
            has_ballast_reduction: { name: "扣减压载水内压力", symbol: "-", desc: "是否扣减底部装满压载舱的内水压力 (14·h)", unit: "-", group: "input" },
            h_ballast: { name: "压载水头高度 h_ballast", symbol: "h_ballast", desc: "压载舱水头垂直高度", unit: "m", group: "input" },

            res_P_SL: { name: "底部砰击设计压力 P_SL", symbol: "P_SL", desc: "DNV Pt.3 Ch.10 Sec.1 [2.1] 船底极值砰击设计载荷", unit: "kN/m²", group: "result" },
            res_P_SL_raw: { name: "基础未扣减砰击压力", symbol: "P_SL,raw", desc: "未扣减压载水前的基础底部砰击压力", unit: "kN/m²", group: "result" },
            res_c_1: { name: "船长影响系数 c1", symbol: "c_1", desc: "L<=150 取 L^(1/3); L>150 取 (225-0.5L)^(1/3)", unit: "-", group: "result" },
            res_c_2: { name: "吃水深度影响系数 c2", symbol: "c_2", desc: "c2 = 1675·(1 - 20·TF/L)", unit: "-", group: "result" },
            res_x_1: { name: "平台期起始边界 x1", symbol: "x_1", desc: "砰击纵向包络平台区长度 x1 = [1.2 - CB^(1/3) - L/2500]·L", unit: "m", group: "result" },
            res_x_applied: { name: "实际采用计算站位 x_calc", symbol: "x_calc", desc: "规范规定 x 无需小于 x1，实际计算取 max(x, x1)", unit: "m", group: "result" },
            res_x_aft_limit: { name: "砰击影响区尾界 x_aft", symbol: "x_aft", desc: "砰击影响区尾部边界 (0.56 - L/1250)·L", unit: "m", group: "result" },
            res_B_B_applied: { name: "实际采用计算底宽 BB", symbol: "B_B", desc: "受限值 min(1.35·TF, 0.55·√L) 截断后的有效计算底宽", unit: "m", group: "result" },
            res_B_B_limit: { name: "船底宽度规范上限限值", symbol: "B_B,lim", desc: "min(1.35·TF, 0.55·√L)", unit: "m", group: "result" },
            res_T_F_applied: { name: "实际采用吃水 TF", symbol: "T_F", desc: "当 Cb > 0.75 时受限值 1.15·L^(1/3) 截断后的吃水", unit: "m", group: "result" },
            res_geo_factor: { name: "几何纵向分布项", symbol: "f_geo", desc: "几何纵向分布项 0.56 - L/1250 - x/L", unit: "-", group: "result" },
            res_P_reduction: { name: "压载水扣减压力", symbol: "P_red", desc: "压载水内压力扣减量 14·h", unit: "kN/m²", group: "result" },
            res_in_slamming_region: { name: "是否位于砰击区", symbol: "-", desc: "true 位于砰击影响区 / false 超出尾界不受砰击", unit: "-", group: "result" },
        },
        plating: {
            P_SL: { name: "底部砰击压力 P_SL", symbol: "P_SL", desc: "船底外板承受的底部砰击极值设计载荷", unit: "kN/m²", group: "input" },
            b: { name: "板格短边/肋距 b", symbol: "b", desc: "板格短边布置跨距或骨材布置间距", unit: "mm", group: "input" },
            a: { name: "板格长边/肋跨 a", symbol: "a", desc: "强构件间板格长边布置跨长", unit: "mm", group: "input" },
            ReH: { name: "钢材屈服极限 ReH", symbol: "R_eH", desc: "船体结构钢材标准规定屈服极限强度", unit: "N/mm²", group: "input" },
            Cd: { name: "设计许用应力系数 Cd", symbol: "C_d", desc: "极限承载许用弯曲应力折减系数 (规范取 1.5)", unit: "-", group: "input" },
            t_corr: { name: "腐蚀裕量 t_corr", symbol: "t_corr", desc: "DNV 规范规定耐腐蚀补偿增厚", unit: "mm", group: "input" },
            t_provided_gross: { name: "实际提供毛厚度", symbol: "t_act", desc: "设计图纸实际选用的钢板毛厚度规格", unit: "mm", group: "input" },

            res_P_pl: { name: "外底板计算设计压力", symbol: "P_pl", desc: "外底板格计算压力 Ppl = PSL", unit: "kN/m²", group: "result" },
            res_t_net: { name: "规范要求最小净厚度 t_net", symbol: "t_net", desc: "依据 DNV Pt.3 Ch.10 Sec.1 [3.1] 算得的最小净厚度要求", unit: "mm", group: "result" },
            res_t_gross_req: { name: "规范要求最小毛厚度", symbol: "t_gross,req", desc: "净厚度加上腐蚀裕量 t_net + t_corr", unit: "mm", group: "result" },
            res_k_a: { name: "板格长宽比修正系数 ka", symbol: "k_a", desc: "ka = (ka1 - 0.25·ka2)²", unit: "-", group: "result" },
            res_k_a1: { name: "板格外形常数 ka1", symbol: "k_a1", desc: "船底板为平板，取 1.10", unit: "-", group: "result" },
            res_k_a2: { name: "板格长宽比因子 ka2", symbol: "k_a2", desc: "ka2 = clamp(b/a, 0.4, 1.0)", unit: "-", group: "result" },
            res_ratio: { name: "外板安全裕量比", symbol: "t_act/t_req", desc: "实际提供厚度与规范要求厚度比值 (>= 1.0 合格)", unit: "-", group: "result" },
            res_is_compliant: { name: "外板厚度合格判定", symbol: "-", desc: "true: 满足规范要求 / false: 尺寸不足", unit: "-", group: "result" },
        },
        stiffener: {
            P_SL: { name: "底部砰击压力 P_SL", symbol: "P_SL", desc: "骨材所处位置船底砰击设计载荷", unit: "kN/m²", group: "input" },
            profile_type: { name: "骨材型材类型", symbol: "-", desc: "bulb: 球扁钢 / flat: 扁钢 / tee: 组焊T型 / angle: 组焊L型", unit: "-", group: "input" },
            s: { name: "骨材间距 s", symbol: "s", desc: "骨材布置间距", unit: "m", group: "input" },
            l_bdg: { name: "有效弯曲跨距 l_bdg", symbol: "l_bdg", desc: "主支承之间的有效弯曲受力跨距", unit: "m", group: "input" },
            l_shr: { name: "有效剪切跨距 l_shr", symbol: "l_shr", desc: "扣除端部加强肘板后的有效抗剪跨距", unit: "m", group: "input" },
            d_shr: { name: "腹板剪切高度 d_shr", symbol: "d_shr", desc: "纵骨腹板有效抗剪受力高度尺寸", unit: "mm", group: "input" },
            h_w: { name: "腹板/球扁高度 h_w", symbol: "h_w", desc: "型材腹板高度尺寸", unit: "mm", group: "input" },
            t_p: { name: "带板净厚度 t_p", symbol: "t_p", desc: "骨材相连船体外底板净厚度", unit: "mm", group: "input" },
            b_f: { name: "面板宽度 b_f", symbol: "b_f", desc: "翼缘面板宽度 (T型与角钢)", unit: "mm", group: "input" },
            t_f: { name: "面板净厚度 t_f", symbol: "t_f", desc: "翼缘面板净厚度 (T型与角钢)", unit: "mm", group: "input" },
            phi_w_deg: { name: "腹板夹角 phi_w", symbol: "φ_w", desc: "腹板与外板安装夹角 (垂直安装为 90°)", unit: "deg", group: "input" },
            ReH: { name: "钢材屈服极限 ReH", symbol: "R_eH", desc: "船体结构钢材标准规定屈服极限强度", unit: "N/mm²", group: "input" },
            t_corr: { name: "腐蚀裕量 t_corr", symbol: "t_corr", desc: "DNV 规范规定耐腐蚀补偿增厚", unit: "mm", group: "input" },
            t_wa: { name: "实际腹板净厚度 t_wa", symbol: "t_wa", desc: "实际提供的骨材腹板净厚度 tw_act", unit: "mm", group: "input" },
            Z_pl_act: { name: "实际塑性模数 Z_act", symbol: "Z_act", desc: "实际提供或推导的有效净塑性剖面抵抗矩", unit: "cm³", group: "input" },
            f_pl: { name: "弯曲跨度固定系数 f_pl", symbol: "f_pl", desc: "塑性弯矩系数 (两端连续固支取 16.0，简支取 8.0)", unit: "-", group: "input" },
            f_shr: { name: "剪力分布系数 f_shr", symbol: "f_shr", desc: "连续支承取 0.70，简支取 0.50", unit: "-", group: "input" },
            n_s: { name: "端部支撑固定系数 n_s", symbol: "n_s", desc: "两端固支取 2.0，单端取 1.0，简支取 0.0", unit: "-", group: "input" },
            has_tripping_bracket: { name: "是否设置防倾肘板", symbol: "-", desc: "false: 未设防倾肘板 / true: 设置防倾肘板", unit: "-", group: "input" },

            res_P_st: { name: "骨材计算设计压力 P_st", symbol: "P_st", desc: "骨材设计压力 Pst = 0.5 · PSL", unit: "kN/m²", group: "result" },
            res_t_w_req: { name: "腹板要求最小净厚度", symbol: "t_w,req", desc: "骨材腹板抗剪净厚度要求 (DNV Pt.3 Ch.10 Sec.1 [3.2])", unit: "mm", group: "result" },
            res_Z_pl_bend: { name: "受弯要求塑性模数", symbol: "Z_pl,bend", desc: "单纯受弯所需净塑性抵抗矩", unit: "cm³", group: "result" },
            res_Z_pl_shear_add: { name: "剪力附加塑性模数", symbol: "Z_pl,shear", desc: "考虑端部剪力相互作用的附加塑性抵抗矩", unit: "cm³", group: "result" },
            res_Z_pl_req: { name: "总要求净塑性模数", symbol: "Z_pl,req", desc: "总要求塑性模数 Zpl_req = Zpl_bend + Zpl_shear_add", unit: "cm³", group: "result" },
            res_t_w_compliant: { name: "腹板抗剪合格判定", symbol: "-", desc: "实际腹板厚度是否满足抗剪要求", unit: "-", group: "result" },
            res_Z_compliant: { name: "塑性模数合格判定", symbol: "-", desc: "实际塑性模数是否满足总抗弯要求", unit: "-", group: "result" },
            res_ratio_tw: { name: "腹板厚度裕量比", symbol: "t_wa/t_w,req", desc: "腹板实测厚度 / 规范要求厚度", unit: "-", group: "result" },
            res_ratio_Z: { name: "塑性模数裕量比", symbol: "Z_act/Z_req", desc: "实际塑性模数 / 规范要求模数", unit: "-", group: "result" },
            res_is_compliant: { name: "骨材综合合格判定", symbol: "-", desc: "腹板厚度与塑性模数均合格", unit: "-", group: "result" },
        },
        psm: {
            L: { name: "规范船长 L", symbol: "L", desc: "DNV 规定双层底 PSM 规则适用于 L > 90m", unit: "m", group: "input" },
            P_SL: { name: "底部砰击压力 P_SL", symbol: "P_SL", desc: "底部砰击极值载荷 (PPSM = 0.4 · PSL)", unit: "kN/m²", group: "input" },
            l_1: { name: "相邻主跨长 l1", symbol: "l_1", desc: "实肋板/纵桁一侧相邻主支承构件跨度", unit: "m", group: "input" },
            l_2: { name: "相邻主跨长 l2", symbol: "l_2", desc: "实肋板/纵桁另一侧相邻主支承构件跨度", unit: "m", group: "input" },
            l_bdg: { name: "有效弯曲跨长 l_bdg", symbol: "l_bdg", desc: "主支承之间的有效弯曲受力跨长", unit: "m", group: "input" },
            l_shr: { name: "有效剪切跨长 l_shr", symbol: "l_shr", desc: "扣除加强肘板后的有效抗剪受力跨长", unit: "m", group: "input" },
            s_w: { name: "腹板加筋间距 s_w", symbol: "s_w", desc: "双层底强构件腹板防屈曲加强筋间距", unit: "mm", group: "input" },
            f_bdg: { name: "端部弯矩系数 f_bdg", symbol: "f_bdg", desc: "弯矩分布系数 (规范强制下限 >= 10.0，通常取 12.0)", unit: "-", group: "input" },
            f_shr: { name: "剪力系数 f_shr", symbol: "f_shr", desc: "剪力分布系数 (通常取 0.50)", unit: "-", group: "input" },
            ReH: { name: "钢材屈服极限 ReH", symbol: "R_eH", desc: "船体结构钢材标准规定屈服极限强度", unit: "N/mm²", group: "input" },
            t_w_act: { name: "实际提供腹板净厚", symbol: "t_w,act", desc: "PSM 腹板实际提供净厚度", unit: "mm", group: "input" },
            h_w: { name: "腹板高度 h_w", symbol: "h_w", desc: "实肋板/纵桁腹板设计高度", unit: "mm", group: "input" },
            t_f: { name: "面板净厚度 t_f", symbol: "t_f", desc: "翼缘面板净厚度", unit: "mm", group: "input" },
            t_p: { name: "附连带板净厚度 t_p", symbol: "t_p", desc: "相连外底板有效净厚度", unit: "mm", group: "input" },
            phi_w_deg: { name: "腹板倾角 φ_w", symbol: "φ_w", desc: "腹板与带板夹角 (垂直安装为 90°)", unit: "deg", group: "input" },
            A_shr_off: { name: "实际提供剪切面积", symbol: "A_shr,off", desc: "PSM 实际有效抗剪切截面积", unit: "cm²", group: "input" },
            Z_off: { name: "实际提供截面模数", symbol: "Z_off", desc: "PSM 实际抗弯剖面抵抗矩", unit: "cm³", group: "input" },

            res_P_PSM: { name: "PSM 设计载荷 P_PSM", symbol: "P_PSM", desc: "主要支撑构件设计砰击压力 PPSM = 0.4 · PSL", unit: "kN/m²", group: "result" },
            res_S: { name: "PSM 受力承载宽度 S", symbol: "S", desc: "有效分担承载带宽度 S = (l1 + l2) / 2", unit: "m", group: "result" },
            res_t_w_min: { name: "PSM 腹板最小净厚度", symbol: "t_w,min", desc: "tw_min = (sw/100)·sqrt(ReH/235)", unit: "mm", group: "result" },
            res_A_shr_0: { name: "基准垂直剪切面积", symbol: "A_shr-0", desc: "DNV Pt.3 Ch.3 Sec.7 [1.4.6] 截面垂直抗剪基准截面积", unit: "cm²", group: "result" },
            res_A_shr_req: { name: "要求抗剪截面积", symbol: "A_shr,req", desc: "Ashr = (10·fshr·PPSM·S·l_shr)/tau_eH", unit: "cm²", group: "result" },
            res_Z_req: { name: "要求抗弯剖面抵抗矩", symbol: "Z_req", desc: "Zreq = (1000·PPSM·S·l_bdg²)/(fbdg·ReH)", unit: "cm³", group: "result" },
            res_sigma_act: { name: "实际面板正应力", symbol: "σ_act", desc: "实肋板/纵桁面板承受的最大弯曲正应力", unit: "N/mm²", group: "result" },
            res_sigma_perm: { name: "许用正应力限值", symbol: "σ_perm", desc: "材料屈服极限 ReH", unit: "N/mm²", group: "result" },
            res_tau_act: { name: "实际腹板剪应力", symbol: "τ_act", desc: "实肋板/纵桁腹板承受的最大剪应力", unit: "N/mm²", group: "result" },
            res_tau_perm: { name: "许用剪应力限值", symbol: "τ_perm", desc: "剪切屈服极限 tau_eH = ReH / sqrt(3)", unit: "N/mm²", group: "result" },
            res_Ashr_compliant: { name: "PSM 剪切面积判定", symbol: "-", desc: "实际剪切面积是否达到规范要求", unit: "-", group: "result" },
            res_stress_compliant: { name: "PSM 综合应力判定", symbol: "-", desc: "正应力与剪应力是否均在规范许用限值以内", unit: "-", group: "result" },
            res_L_applies: { name: "规范适用范围判定", symbol: "-", desc: "是否满足 DNV 规范关于双层底强构件 L > 90m 的适用规定", unit: "-", group: "result" },
            res_is_compliant: { name: "PSM 综合合格判定", symbol: "-", desc: "腹板厚度、剪切面积与截面模数均合格", unit: "-", group: "result" },
        }
    };

    /**
     * 辅助解析单个字段的名称、符号、说明与单位
     */
    function getParamMeta(key, tab) {
        const tMeta = PARAM_METADATA[tab] || {};
        if (tMeta[key]) return tMeta[key];

        const cleanKey = key.replace(/^res_/, '').replace(/^param_/, '');
        if (tMeta[cleanKey]) return tMeta[cleanKey];

        // 跨模块回退匹配
        for (const mod of Object.keys(PARAM_METADATA)) {
            if (PARAM_METADATA[mod][key]) return PARAM_METADATA[mod][key];
            if (PARAM_METADATA[mod][cleanKey]) return PARAM_METADATA[mod][cleanKey];
        }

        return {
            name: key,
            symbol: key,
            desc: "规范计算参数",
            unit: "-",
            group: "misc"
        };
    }

    /**
     * Toast 提示函数
     */
    function showToast(message, type = 'info', duration = 4500) {
        const container = document.getElementById('toast-container');
        if (!container) return;
        const toast = document.createElement('div');
        toast.className = `toast toast-${type}`;
        toast.innerHTML = `<div style="display:flex; align-items:center; gap:8px;"><span>${message}</span></div>`;
        container.appendChild(toast);
        setTimeout(() => {
            toast.style.opacity = '0';
            toast.style.transform = 'translateY(-10px)';
            toast.style.transition = 'all 0.3s ease';
            setTimeout(() => toast.remove(), 300);
        }, duration);
    }

    /**
     * 规范参数释义图例字典 (支持多子功能全方位精准解读)
     */
    const SCHEMATIC_INFO = {
        pressure: {
            title: "📐 船底砰击关键几何变量与纵向压力分布示意图 (DNV Pt.3 Ch.10 Sec.2 Figure 2)",
            img: "images/image3.png",
            desc: `
                <p style="margin: 0 0 8px 0; font-size: 14px; color: #1e3a8a;"><strong>📖 规范参数释义与边界约束 (DNV Pt.3 Ch.10 Sec.2 [2.1])：</strong></p>
                <ul style="margin: 0; padding-left: 20px;">
                    <li><strong>0.15 <i>T</i><sub>F</sub> 垂直测量基准</strong>：船底宽度 <i>B</i><sub>B</sub> 的测量基线，位于龙骨基线上方 0.15·<i>T</i><sub>F</sub> 高度处（详见上方 Section A-A 剖面图）。</li>
                    <li><strong>F.E. (Fore End 艏端极点)</strong>：DNV 规范船长 <i>L</i> 的首垂线极点，各截面纵向距离坐标 <i>x</i> 从 F.E. 起算（向艉为正方向）。</li>
                    <li><strong><i>B</i><sub>B</sub> (船底计算宽度)</strong>：Section A-A 剖面上在龙骨基线上方 0.15·<i>T</i><sub>F</sub> 处测得的船体外底宽度。规范上限约束：<i>B</i><sub>B</sub> ≤ min(1.35·<i>T</i><sub>F</sub>, 0.55·√<i>L</i>)。</li>
                    <li><strong><i>x</i><sub>1</sub> (纵向平台期起始边界)</strong>：<i>x</i><sub>1</sub> = [1.2 - <i>C</i><sub>B</sub><sup>1/3</sup> - <i>L</i> / 2500] · <i>L</i>。当 <i>x</i> &lt; <i>x</i><sub>1</sub> 时，规范规定计算站位取 <i>x</i> = <i>x</i><sub>1</sub> 计算，砰击压力保持平台包络最大值。</li>
                    <li><strong>砰击区尾界 <i>x</i><sub>aft</sub></strong>：<i>x</i><sub>aft</sub> = (0.56 - <i>L</i> / 1250) · <i>L</i>。当 <i>x</i> &gt; <i>x</i><sub>aft</sub> 时超出船底砰击受荷区，规范规定船底砰击压力 <i>P</i><sub>SL</sub> = 0。</li>
                    <li><strong>大方系数吃水上限约束</strong>：当方形系数 <i>C</i><sub>B</sub> &gt; 0.75 时，吃水 <i>T</i><sub>F</sub> 上限不得超过 1.15·<i>L</i><sup>1/3</sup>。</li>
                    <li><strong>吃水比深免砰击条件</strong>：当 20·<i>T</i><sub>F</sub> / <i>L</i> ≥ 1.0（即 <i>T</i><sub>F</sub> ≥ 0.05·<i>L</i>）时，吃水足够深不发生船底出水砰击，规范系数 <i>c</i><sub>2</sub> = 0，<i>P</i><sub>SL</sub> = 0。</li>
                </ul>
            `
        },
        plating: {
            title: "📏 船底外板厚度校核与板格修正系数 ka 规范图解 (DNV Pt.3 Ch.10 Sec.2 [3.1])",
            img: "images/image2.png",
            desc: `
                <p style="margin: 0 0 8px 0; font-size: 14px; color: #1e3a8a;"><strong>📖 规范参数释义与边界约束 (DNV Pt.3 Ch.10 Sec.2 [3.1])：</strong></p>
                <ul style="margin: 0; padding-left: 20px;">
                    <li><strong>外底板计算设计压力</strong>：船底外板承受的局部砰击设计载荷取 <i>P</i><sub>pl</sub> = <i>P</i><sub>SL</sub> (kN/m²)。</li>
                    <li><strong>最小净厚度计算公式</strong>：<i>t</i><sub>net</sub> = 0.0158 · <i>C</i><sub>d</sub> · <i>b</i> · √(<i>P</i><sub>pl</sub> / (<i>C</i><sub>a</sub> · <i>R</i><sub>eH</sub>))。对于船底平板，许用应力系数 <i>C</i><sub>d</sub> 取 1.5。</li>
                    <li><strong>板格长宽比修正系数 <i>k</i><sub>a</sub></strong>：<i>k</i><sub>a</sub> = (<i>k</i><sub>a1</sub> - 0.25 · <i>k</i><sub>a2</sub>)²，其中平板 <i>k</i><sub>a1</sub> = 1.10，<i>k</i><sub>a2</sub> = min(1.0, max(0.4, <i>b</i>/<i>a</i>))。</li>
                    <li><strong>实际提供毛厚度校核</strong>：要求实际毛厚度 <i>t</i><sub>act</sub> ≥ <i>t</i><sub>net</sub> + <i>t</i><sub>corr</sub>（标准腐蚀裕量 <i>t</i><sub>corr</sub> = 1.5 mm）。</li>
                </ul>
            `
        },
        stiffener_flange: {
            title: "📐 骨材有效净塑性剖面模数 Z_pl 与翼缘面板/防倾肘板规范定义 (DNV Pt.3 Ch.3 Sec.1 [1.4.5])",
            img: "images/image5.png",
            desc: `
                <p style="margin: 0 0 8px 0; font-size: 14px; color: #1e3a8a;"><strong>📖 规范参数释义与边界约束 (DNV Pt.3 Ch.3 Sec.1 [1.4.5])：</strong></p>
                <ul style="margin: 0; padding-left: 20px;">
                    <li><strong>有效净塑性抵抗矩 <i>Z</i><sub>pl</sub></strong>：由腹板贡献项与翼缘面板贡献项叠加求解。对于垂直或大倾角安装（75° ≤ φ<sub>w</sub> ≤ 90°）：<br>
                    <i>Z</i><sub>pl</sub> = [<i>h</i><sub>w</sub> · <i>t</i><sub>w</sub> · (<i>h</i><sub>w</sub> + <i>t</i><sub>p</sub>)] / 2000 + [(2γ - 1) · <i>A</i><sub>f</sub> · (<i>h</i><sub>f-ctr</sub> + <i>t</i><sub>p</sub>/2)] / 1000 (cm³)。</li>
                    <li><strong>翼缘面板净面积 <i>A</i><sub>f</sub></strong>：对于焊接 T 型钢与角钢，<i>A</i><sub>f</sub> = <i>b</i><sub>f</sub> · <i>t</i><sub>f</sub> / 100 (cm²)；扁钢 <i>A</i><sub>f</sub> = 0；球扁钢按 DNV [1.4.1] 等效角钢法自动转换。</li>
                    <li><strong>侧扭屈曲折减系数 β 与 γ</strong>：γ = (1 + √(3 + 12β)) / 4。未设跨中防倾肘板的 L 型角钢：β = [<i>t</i><sub>w</sub>² · ℓ<sub>bdg</sub>² / (80 · <i>b</i><sub>f</sub>² · <i>t</i><sub>f</sub> · <i>h</i><sub>f-ctr</sub>)] · 10⁶ + <i>t</i><sub>w</sub> / (2<i>b</i><sub>f</sub>) ≤ 0.5；若设有防倾肘板、或为对称 T 型钢/扁钢，规范规定 β = 0.50, γ = 1.00（无侧扭屈曲削弱）。</li>
                    <li><strong>腹板最小抗剪净厚度要求</strong>：<i>t</i><sub>w,req</sub> = (1000 · <i>f</i><sub>shr</sub> · <i>P</i><sub>st</sub> · <i>s</i> · ℓ<sub>shr</sub>) / (<i>d</i><sub>shr</sub> · τ<sub>eH</sub>)，其中 <i>P</i><sub>st</sub> = 0.5 · <i>P</i><sub>SL</sub>，τ<sub>eH</sub> = <i>R</i><sub>eH</sub> / √3。</li>
                </ul>
            `
        },
        stiffener_derive: {
            title: "📐 骨材截面几何尺寸与实际塑性抵抗矩推导机制 (DNV Pt.3 Ch.3 Sec.1 Figure 17)",
            img: "images/image6.png",
            desc: `
                <p style="margin: 0 0 8px 0; font-size: 14px; color: #1e3a8a;"><strong>📖 截面几何尺寸推导机制 (DNV Pt.3 Ch.3 Sec.1 [1.4.1] & [1.4.5])：</strong></p>
                <ul style="margin: 0; padding-left: 20px;">
                    <li><strong>球扁钢 (HP Bulb)</strong>：依据 DNV Table 1 规定之等效角钢换算公式转换为等效腹板高度、厚度与翼缘面积。</li>
                    <li><strong>焊接T型钢 (Welded T)</strong>：对称翼缘面板，防倾系数 γ = 1.00，截面塑性抵抗矩贡献充分。</li>
                    <li><strong>角钢 (Angle/L)</strong>：非对称单侧翼缘面板，当跨长较大且未设防倾肘板时，依据 β 公式考虑侧扭屈曲对抵抗矩的削弱折减。</li>
                    <li><strong>腹板夹角 φ<sub>w</sub></strong>：当倾角 φ<sub>w</sub> &lt; 75° 时，计入受压投影及面板偏心影响项 -<i>b</i><sub>f-ctr</sub> · cosφ<sub>w</sub>。</li>
                </ul>
            `
        },
        psm: {
            title: "🏗️ 双层底主要支撑构件 PSM (实肋板与纵桁) 规范载荷与剪切面积要求 (DNV Pt.3 Ch.10 Sec.2 [3.3])",
            img: "images/image7.png",
            desc: `
                <p style="margin: 0 0 8px 0; font-size: 14px; color: #1e3a8a;"><strong>📖 规范参数释义与边界约束 (DNV Pt.3 Ch.10 Sec.2 [3.3])：</strong></p>
                <ul style="margin: 0; padding-left: 20px;">
                    <li><strong>适用船舶尺度</strong>：DNV 规范规定双层底实肋板与纵桁主要支撑构件规则适用于船长 <i>L</i> &gt; 90 m 的船舶。</li>
                    <li><strong>主要支撑构件设计砰击压力</strong>：<i>P</i><sub>PSM</sub> = 0.4 · <i>P</i><sub>SL</sub> (kN/m²)。</li>
                    <li><strong>有效承载带宽度 <i>S</i></strong>：相邻主支撑跨度的一半 <i>S</i> = (ℓ₁ + ℓ₂) / 2 (m)。</li>
                    <li><strong>腹板最小厚度与抗剪截面积要求</strong>：<i>t</i><sub>w,min</sub> = (<i>s</i><sub>w</sub> / 100) · √(<i>R</i><sub>eH</sub> / 235)；<i>A</i><sub>shr,req</sub> = (10 · <i>f</i><sub>shr</sub> · <i>P</i><sub>PSM</sub> · <i>S</i> · ℓ<sub>shr</sub>) / τ<sub>eH</sub>。</li>
                    <li><strong>截面抗弯剖面抵抗矩要求</strong>：<i>Z</i><sub>req</sub> = (1000 · <i>P</i><sub>PSM</sub> · <i>S</i> · ℓ<sub>bdg</sub>²) / (<i>f</i><sub>bdg</sub> · <i>R</i><sub>eH</sub>)，连续支承取 <i>f</i><sub>bdg</sub> = 12.0。</li>
                </ul>
            `
        }
    };

    /**
     * 弹窗控制函数 (公开至 window，同时支持主题 key 切换)
     */
    window.openSchematicModal = function (topicKey = 'pressure') {
        const info = SCHEMATIC_INFO[topicKey] || SCHEMATIC_INFO['pressure'];
        const modal = document.getElementById('modal-schematic');
        const titleEl = document.getElementById('modal-schematic-title');
        const imgEl = document.getElementById('modal-schematic-img');
        const descEl = document.getElementById('modal-schematic-desc');

        if (titleEl && info.title) titleEl.innerText = info.title;
        if (imgEl && info.img) imgEl.src = info.img;
        if (descEl && info.desc) descEl.innerHTML = info.desc;

        if (modal) {
            modal.style.display = 'flex';
            modal.style.opacity = '1';
            modal.style.visibility = 'visible';
            modal.classList.add('open');
        }
    };

    window.closeSchematicModal = function () {
        const modal = document.getElementById('modal-schematic');
        if (modal) {
            modal.style.display = 'none';
            modal.classList.remove('open');
        }
    };

    function initApp() {
        initTabs();
        initSubTabs();
        initBatchToggleButtons();
        initActions();
        initExportReportButtons();
        initPslSync();
        initStiffenerDeriveZ();
        initPsmDeriveAshr();
        initStiffenerProfileToggle();
        initDropZones();
        initModalEvents();
        initRealtimeValidation();
        runCurrentCalculation();
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', initApp);
    } else {
        initApp();
    }

    function initModalEvents() {
        const modal = document.getElementById('modal-schematic');
        if (modal) {
            modal.addEventListener('click', (e) => {
                if (e.target === modal) {
                    window.closeSchematicModal();
                }
            });
        }
        document.addEventListener('keydown', (e) => {
            if (e.key === 'Escape') {
                window.closeSchematicModal();
            }
        });
        document.querySelectorAll('.btn-help-icon').forEach(btn => {
            btn.addEventListener('click', (e) => {
                e.preventDefault();
                e.stopPropagation();
                let topic = btn.getAttribute('data-topic');
                if (!topic) {
                    const clickAttr = btn.getAttribute('onclick') || '';
                    const m = clickAttr.match(/openSchematicModal\(['"]([^'"]+)['"]\)/);
                    if (m && m[1]) {
                        topic = m[1];
                    } else if (btn.closest('#tab-plating')) {
                        topic = 'plating';
                    } else if (btn.closest('#tab-stiffener')) {
                        topic = btn.id && btn.id.includes('derive') ? 'stiffener_derive' : 'stiffener_flange';
                    } else if (btn.closest('#tab-psm')) {
                        topic = 'psm';
                    } else {
                        topic = 'pressure';
                    }
                }
                window.openSchematicModal(topic);
            });
        });
    }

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
            if (!targetId) return;

            parentBar.querySelectorAll('.sub-tab-btn').forEach(b => b.classList.remove('active'));
            parentBar.querySelectorAll('.sub-tab-content').forEach(c => c.classList.remove('active'));

            btn.classList.add('active');
            const targetEl = document.getElementById(targetId);
            if (targetEl) targetEl.classList.add('active');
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

        const keysSet = new Set();
        results.forEach(row => {
            Object.keys(row).forEach(k => {
                if (!k.startsWith('_')) keysSet.add(k);
            });
        });

        const inputKeys = [];
        const resultKeys = [];
        keysSet.forEach(k => {
            if (k.startsWith('res_')) {
                resultKeys.push(k);
            } else {
                inputKeys.push(k);
            }
        });

        let thHtml = `<tr>
            <th style="min-width: 140px; position: sticky; left: 0; background: #f8fafc; z-index: 12;">指标名称</th>
            <th style="min-width: 70px; text-align: center;">符号</th>
            <th style="min-width: 65px; text-align: center;">单位</th>
            <th style="min-width: 180px;">规范说明与公式依据</th>`;

        results.forEach((row, i) => {
            const isPass = row.res_is_compliant !== false;
            const badge = isPass ? '<span style="color:#16a34a; font-weight:700;">[合格]</span>' : '<span style="color:#dc2626; font-weight:700;">[未达标]</span>';
            thHtml += `<th style="min-width: 110px; text-align: right;">工况 #${i + 1} ${badge}</th>`;
        });
        thHtml += `</tr>`;
        thead.innerHTML = thHtml;

        let tbHtml = '';

        if (inputKeys.length > 0) {
            tbHtml += `<tr class="batch-group-header">
                <td colspan="${4 + results.length}" style="background: #f1f5f9; font-weight: 700; color: #1e3a8a;">
                    📋 设计输入参数组 (Design Inputs)
                </td>
            </tr>`;
            inputKeys.forEach(k => {
                tbHtml += renderTransposedRow(k, tab, results);
            });
        }

        if (resultKeys.length > 0) {
            tbHtml += `<tr class="batch-group-header">
                <td colspan="${4 + results.length}" style="background: #eff6ff; font-weight: 700; color: #1d4ed8;">
                    🎯 规范计算与强度校核结果组 (Calculated Results & Compliance)
                </td>
            </tr>`;
            resultKeys.forEach(k => {
                tbHtml += renderTransposedRow(k, tab, results);
            });
        }

        tbody.innerHTML = tbHtml;
    }

    function renderTransposedRow(k, tab, results) {
        const meta = getParamMeta(k, tab);
        let rowHtml = `<tr>
            <td style="font-weight: 600; color: #1e293b; position: sticky; left: 0; background: #ffffff; z-index: 10;">
                ${meta.name}
            </td>
            <td style="text-align: center;"><span class="param-code-pill">${meta.symbol || k}</span></td>
            <td style="text-align: center;"><span class="unit-badge">${meta.unit}</span></td>
            <td class="desc-text">${meta.desc}</td>`;

        results.forEach(row => {
            let val = row[k];
            let displayVal = val;
            let cellStyle = "text-align: right;";

            if (val === true) {
                displayVal = '<span class="status-badge status-success">合格 (PASS)</span>';
            } else if (val === false) {
                displayVal = '<span class="status-badge status-error">不合格 (FAIL)</span>';
            } else if (typeof val === 'number') {
                displayVal = Number.isInteger(val) ? val : Number(val.toFixed(3));
                if (k.startsWith('res_') && !k.includes('ratio')) {
                    cellStyle += " font-weight: 700; color: #1d4ed8;";
                }
                if (k.includes('ratio')) {
                    cellStyle += val >= 1.0 ? " color: #16a34a; font-weight: 700;" : " color: #dc2626; font-weight: 700;";
                }
            } else if (val === undefined || val === null) {
                displayVal = '<span style="color:#94a3b8;">-</span>';
            }
            rowHtml += `<td style="${cellStyle}">${displayVal}</td>`;
        });
        rowHtml += `</tr>`;
        return rowHtml;
    }

    function renderBatchFlatTable(tab, results) {
        const thead = document.getElementById(`batch-thead-${tab}`);
        const tbody = document.getElementById(`batch-tbody-${tab}`);
        const wrapper = document.getElementById(`batch-table-wrapper-${tab}`);
        if (!thead || !tbody || !wrapper) return;

        wrapper.style.display = 'block';

        const keys = [];
        results.forEach(row => {
            Object.keys(row).forEach(k => {
                if (!keys.includes(k) && !k.startsWith('_')) keys.push(k);
            });
        });

        let thHtml = '<tr><th style="width: 50px;">#</th>';
        keys.forEach(k => {
            const meta = getParamMeta(k, tab);
            const unitLabel = meta.unit !== '-' ? ` (${meta.unit})` : '';
            thHtml += `<th>${meta.name}${unitLabel}</th>`;
        });
        thHtml += '</tr>';
        thead.innerHTML = thHtml;

        let tbHtml = '';
        results.forEach((row, idx) => {
            tbHtml += `<tr><td>${idx + 1}</td>`;
            keys.forEach(k => {
                let val = row[k];
                if (val === true) val = '<span class="status-badge status-success">合格</span>';
                else if (val === false) val = '<span class="status-badge status-error">不合格</span>';
                else if (typeof val === 'number') val = Number.isInteger(val) ? val : val.toFixed(3);
                else if (val === undefined || val === null) val = '-';
                tbHtml += `<td>${val}</td>`;
            });
            tbHtml += '</tr>';
        });
        tbody.innerHTML = tbHtml;
    }

    function initActions() {
        const btnCalc = document.getElementById('btn-calc');
        if (btnCalc) {
            btnCalc.addEventListener('click', runCurrentCalculation);
        }

        const btnDownloadTpl = document.getElementById('btn-download-tpl');
        if (btnDownloadTpl) {
            btnDownloadTpl.addEventListener('click', () => {
                const url = window.api.getTemplateUrl(currentTab);
                window.open(url, '_blank');
            });
        }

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
                a.download = `BottomSlamming_${currentTab}_Calculated.xlsx`;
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
                    a.download = `BottomSlamming_${tab}_Report.md`;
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

                    const title = SUBMODULE_TITLES[tab] || "船底砰击校核报告";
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
                    a.download = `BottomSlamming_${tab}_Report.docx`;
                    a.click();
                    URL.revokeObjectURL(url);
                } catch (err) {
                    alert(`导出 Word 计算书失败: ${err.message}`);
                    btn.disabled = false;
                    btn.innerText = '📑 导出 Word';
                }
            });
        });
    }

    function initPslSync() {
        const btnSync = document.getElementById('btn-sync-psl');
        if (!btnSync) return;

        btnSync.addEventListener('click', async () => {
            let psl = null;
            if (lastCalculations['pressure'] && lastCalculations['pressure'].result && lastCalculations['pressure'].result.P_SL) {
                psl = lastCalculations['pressure'].result.P_SL;
            } else {
                try {
                    const pPayload = getFormValues('pressure');
                    const res = await window.api.calculate('pressure', pPayload);
                    if (res && res.data && res.data.P_SL) {
                        lastCalculations['pressure'] = { inputs: pPayload, result: res.data };
                        psl = res.data.P_SL;
                    }
                } catch (e) {
                    alert(`获取 P_SL 计算失败: ${e.message}`);
                    return;
                }
            }

            if (psl && psl > 0) {
                const targetInputs = ['pl-P_SL', 'st-P_SL', 'psm-P_SL'];
                targetInputs.forEach(id => {
                    const el = document.getElementById(id);
                    if (el) {
                        el.value = Number(psl.toFixed(1));
                        el.style.transition = 'all 0.3s ease';
                        el.style.backgroundColor = '#ecfdf5';
                        el.style.borderColor = '#10b981';
                        setTimeout(() => {
                            el.style.backgroundColor = '';
                            el.style.borderColor = '';
                        }, 1200);
                    }
                });
                showToast(`🔄 已将船底砰击设计压力 P_SL = ${psl.toFixed(1)} kN/m² 成功同步至外板、纵骨与 PSM 模块！`, 'success');
            }
        });
    }

    function initStiffenerDeriveZ() {
        const btnDeriveZ = document.getElementById('st-btn-derive-z');
        if (!btnDeriveZ) return;

        btnDeriveZ.addEventListener('click', async () => {
            try {
                const hw = parseFloat(document.getElementById('st-h_w').value) || 250.0;
                const twa = parseFloat(document.getElementById('st-t_wa').value) || 15.0;
                const tp = parseFloat(document.getElementById('st-t_p').value) || 16.0;
                const prof = document.getElementById('st-profile_type').value || 'bulb';
                const lbdg = parseFloat(document.getElementById('st-l_bdg').value) || 2.4;
                const phiwInput = document.getElementById('st-phi_w_deg') || document.getElementById('st-phi_w');
                const phiw = parseFloat(phiwInput ? phiwInput.value : 90.0) || 90.0;

                const flangeFrame = document.getElementById('flange-frame-stiffener');
                const isFlangeVisible = flangeFrame && flangeFrame.style.display !== 'none';
                const bf = isFlangeVisible ? (parseFloat(document.getElementById('st-b_f').value) || 100.0) : null;
                const tf = isFlangeVisible ? (parseFloat(document.getElementById('st-t_f').value) || 10.0) : null;
                const tripEl = document.getElementById('st-has_tripping_bracket');
                const hasTrip = (isFlangeVisible && tripEl) ? (tripEl.value === 'true') : false;

                const originalText = btnDeriveZ.innerText;
                btnDeriveZ.innerText = '⏳ 正在推导截面塑性模数...';
                btnDeriveZ.disabled = true;

                const res = await window.api.deriveZ({
                    h_w: hw,
                    t_wa: twa,
                    t_w: twa,
                    t_p: tp,
                    l_bdg: lbdg,
                    profile_type: prof,
                    b_f: bf,
                    t_f: tf,
                    phi_w_deg: phiw,
                    has_tripping_bracket: hasTrip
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

                    showToast(`✅ 截面塑性模数推导完成: Z_pl = ${res.data.Z_pl} cm³`, 'success');
                }
            } catch (err) {
                alert(`推导截面模数失败: ${err.message}`);
                btnDeriveZ.disabled = false;
                btnDeriveZ.innerText = '⚡ 从上方截面尺寸推导实际有效净塑性模数 Z_pl (DNV Pt.3 Ch.3 Sec.1)';
            }
        });
    }

    function initPsmDeriveAshr() {
        const btnEstimate = document.getElementById('psm-btn-estimate');
        if (!btnEstimate) return;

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
            const sw = parseFloat(document.getElementById('psm-s_w')?.value) || 800.0;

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
                    s_w: sw,
                    b_panel: sw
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
                    showToast(`✅ 已完成含带板高精度截面推导: Z_off = ${data.Z_off} cm³, Ashr-off = ${data.A_shr_off} cm²`, 'success');
                }
            } catch (e) {
                // 前端高精度公式回退计算 (中性轴积分与移轴定理)
                const bp = sw;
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
                showToast(`✅ 已计算主要支撑构件截面参数: Z = ${zEst} cm³, Ashr = ${ashrEst} cm²`, 'success');
            }

            setTimeout(() => {
                btnEstimate.innerText = '📐 根据腹板及带板尺寸计算推荐剪切面积 A_shr 与模数 Z';
            }, 3500);
        });
    }

    function initStiffenerProfileToggle() {
        const selProf = document.getElementById('st-profile_type');
        const flangeFrame = document.getElementById('flange-frame-stiffener');
        if (!selProf || !flangeFrame) return;

        const updateFlangeVisibility = () => {
            const val = (selProf.value || '').toLowerCase();
            const needsFlange = (val === 'tee' || val === 't' || val === 'angle' || val === 'l' || val.includes('t型') || val.includes('角钢'));
            flangeFrame.style.display = needsFlange ? 'block' : 'none';
        };

        selProf.addEventListener('change', updateFlangeVisibility);
        updateFlangeVisibility();
    }

    function initRealtimeValidation() {
        const checkPressureInputs = () => {
            const L = parseFloat(document.getElementById('bs-L').value) || 200.0;
            const TF = parseFloat(document.getElementById('bs-T_F').value) || 4.8;
            const Cb = parseFloat(document.getElementById('bs-Cb').value) || 0.8;
            const BB = parseFloat(document.getElementById('bs-B_B').value) || 11.5;
            const x = parseFloat(document.getElementById('bs-x').value) || 20.0;

            if (Cb > 0.75) {
                const tfLimit = 1.15 * Math.pow(L, 1.0 / 3.0);
                if (TF > tfLimit) {
                    showToast(`⚠️ 规范吃水警告: 当 Cb = ${Cb} > 0.75 时，规范要求 TF ≤ 1.15·L^(1/3) = ${tfLimit.toFixed(2)} m。当前 TF = ${TF} m 已超标，计算时将自动按限值截断！`, 'error', 5500);
                }
            }

            const bbLimit = Math.min(1.35 * TF, 0.55 * Math.sqrt(L));
            if (BB > bbLimit) {
                showToast(`⚠️ 规范底宽提示: 当前输入的 BB = ${BB.toFixed(2)} m 大于限值 min(1.35·TF, 0.55·√L) = ${bbLimit.toFixed(2)} m，计算将自动按限值取值。`, 'info', 5000);
            }

            const x1 = (1.2 - Math.pow(Math.max(0.01, Cb), 1.0 / 3.0) - L / 2500.0) * L;
            if (x < x1) {
                showToast(`ℹ️ 平台期提示: 当前输入 x = ${x.toFixed(1)} m 小于平台期边界 x1 = ${x1.toFixed(1)} m，规范规定此区域取 x = x1 计算，砰击压力保持平台最大值。`, 'info', 5000);
            }

            const xAft = (0.56 - L / 1250.0) * L;
            if (x > xAft) {
                showToast(`⚠️ 砰击范围提示: 当前输入 x = ${x.toFixed(1)} m 已超出船底砰击有效纵向区域 (x_aft = ${xAft.toFixed(1)} m)，规范规定此区域船底砰击压力 P_SL = 0。`, 'error', 5500);
            }

            if ((20.0 * TF / L) >= 1.0) {
                showToast(`⚠️ 吃水过深提示: 20·TF / L = ${(20.0 * TF / L).toFixed(3)} ≥ 1.0 (TF ≥ 0.05·L)，吃水足够深不发生船底出水砰击，砰击压力 P_SL = 0。`, 'info', 5000);
            }
        };

        const checkPsmInputs = () => {
            const L = parseFloat(document.getElementById('psm-L').value) || 200.0;
            if (L <= 90.0) {
                showToast(`⚠️ 适用船长提示: 规范规定双层底实肋板与纵桁主要支撑构件强度计算适用于 L > 90 m 的船舶 (当前 L = ${L} m)。`, 'error', 5500);
            }
        };

        ['bs-L', 'bs-T_F', 'bs-Cb', 'bs-B_B', 'bs-x'].forEach(id => {
            const el = document.getElementById(id);
            if (el) el.addEventListener('change', checkPressureInputs);
        });

        const psmL = document.getElementById('psm-L');
        if (psmL) psmL.addEventListener('change', checkPsmInputs);
    }

    function initDropZones() {
        ['pressure', 'plating', 'stiffener', 'psm'].forEach(tab => {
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
                if (isNaN(val)) val = null;
            } else if (val === 'true') {
                val = true;
            } else if (val === 'false') {
                val = false;
            }
            payload[key] = val;
        });

        // 针对 stiffener 模块特殊处理：若 Z_pl_act 为空或 0，则置为 null 以触发后端截面尺寸自动推导
        if (tab === 'stiffener') {
            if (!payload['Z_pl_act'] || payload['Z_pl_act'] <= 0) {
                payload['Z_pl_act'] = null;
            }
            const flangeFrame = document.getElementById('flange-frame-stiffener');
            const isFlangeVisible = flangeFrame && flangeFrame.style.display !== 'none';
            if (!isFlangeVisible) {
                payload['b_f'] = null;
                payload['t_f'] = null;
                payload['has_tripping_bracket'] = false;
            }
        }

        return payload;
    }

    async function runCurrentCalculation() {
        const badge = document.getElementById(`result-summary-${currentTab}`);
        const tableContainer = document.getElementById(`table-container-${currentTab}`);
        const reportContainer = document.getElementById(`report-container-${currentTab}`);
        const btnCalc = document.getElementById('btn-calc');

        if (btnCalc) {
            btnCalc.disabled = true;
            btnCalc.innerText = '⏳ 正在计算中...';
        }

        if (badge) {
            badge.className = 'result-badge';
            badge.innerText = '⏳ 正在计算中，请稍候...';
        }

        try {
            const payload = getFormValues(currentTab);
            const res = await window.api.calculate(currentTab, payload);
            const data = res.data || {};

            lastCalculations[currentTab] = {
                inputs: payload,
                result: data
            };

            // 1. 优先渲染规范计算书 (确保不论表格是否异常，计算书100%呈现)
            if (data.report_md && reportContainer) {
                if (window.MarkdownRenderer) {
                    const html = window.MarkdownRenderer.render(data.report_md, reportContainer);
                    reportContainer.innerHTML = html;
                } else {
                    reportContainer.innerText = data.report_md;
                }
            }

            // 2. 渲染顶部指标摘要与判定标签
            if (badge) {
                try {
                    renderResultBadge(badge, currentTab, data);
                } catch (bErr) {
                    console.error('渲染指标摘要出错:', bErr);
                }
            }

            // 3. 渲染关键指标表格
            if (tableContainer) {
                try {
                    renderResultTable(tableContainer, currentTab, data);
                } catch (tErr) {
                    console.error('渲染关键指标表格出错:', tErr);
                }
            }

            if (currentTab === 'pressure' && data.P_SL) {
                const btnSync = document.getElementById('btn-sync-psl');
                if (btnSync) {
                    btnSync.innerText = `🔄 将此 P_SL (${data.P_SL} kN/m²) 同步至外板、骨材与 PSM 模块`;
                }
            }

            const tabNameMap = {
                pressure: "船底砰击设计压力",
                plating: "船底外板厚度校核",
                stiffener: "船底纵骨腹板与模数",
                psm: "双层底强构件 PSM"
            };
            showToast(`✅ ${tabNameMap[currentTab] || '当前选项卡'} 规范校核计算已完成！`, 'success', 2500);
        } catch (err) {
            if (badge) {
                badge.className = 'result-badge danger';
                badge.innerText = `❌ 校核计算发生错误: ${err.message}`;
            }
            if (tableContainer) tableContainer.innerHTML = '';
            if (reportContainer) {
                reportContainer.innerHTML = `<div style="color: #dc2626; padding: 12px;">❌ 计算报告生成失败: ${err.message}</div>`;
            }
            showToast(`❌ 校核计算失败: ${err.message}`, 'error', 5500);
        } finally {
            if (btnCalc) {
                btnCalc.disabled = false;
                btnCalc.innerText = '⚡ 立即校核计算';
            }
        }
    }

    function renderResultBadge(badge, tab, data) {
        let text = '✅ 校核计算已完成';
        let isPass = true;

        if (data.is_compliant !== undefined) {
            isPass = Boolean(data.is_compliant);
        } else if (data.Z_compliant !== undefined) {
            isPass = (data.t_w_compliant !== false) && (data.Z_compliant !== false);
        } else if (data.Ashr_compliant !== undefined || data.stress_compliant !== undefined) {
            isPass = (data.Ashr_compliant !== false) && (data.stress_compliant !== false);
        }

        if (tab === 'pressure') {
            text = `船底砰击设计压力 P_SL: ${data.P_SL} kN/m²  |  c1: ${data.c_1}  |  c2: ${data.c_2}  |  平台区界限 x1: ${data.x_1} m  |  砰击尾界 x_aft: ${data.x_aft_limit} m`;
            badge.className = 'result-badge';
        } else if (tab === 'plating') {
            text = `要求最小净厚度 t_net: ${data.t_net} mm  |  要求毛厚度: ${data.t_gross_req} mm  |  实际提供: ${data.t_provided_gross || data.t_act || '-'} mm`;
            badge.className = isPass ? 'result-badge' : 'result-badge danger';
            text += isPass ? ' (✅ 合格满足规范)' : ' (❌ 尺寸不足/不合格)';
        } else if (tab === 'stiffener') {
            text = `要求净截面模数 Z_pl_req: ${data.Z_pl_req} cm³  |  实际提供: ${data.Z_pl_act} cm³  |  腹板净厚 req/act: ${data.t_w_req} / ${data.t_wa || data.t_w_act || '-'} mm`;
            badge.className = isPass ? 'result-badge' : 'result-badge danger';
            text += isPass ? ' (✅ 合格满足规范)' : ' (❌ 模数或腹板厚度不足)';
        } else if (tab === 'psm') {
            text = `PSM 载荷 P_PSM: ${data.P_PSM} kN/m²  |  剪切面积 req/act: ${data.A_shr_req} / ${data.A_shr_off} cm²  |  截面模数 req/act: ${data.Z_req} / ${data.Z_off} cm³  |  腹板最小厚度 t_w_min: ${data.t_w_min} mm`;
            badge.className = isPass ? 'result-badge' : 'result-badge danger';
            text += isPass ? ' (✅ 合格满足规范)' : ' (❌ 构件尺寸或剖面模数不足)';
        }

        badge.innerText = text;
    }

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
            if (tab === 'pressure' && (k === 'P_reduction' || k === 'res_P_reduction') && (!v || v === 0)) return;

            const meta = getParamMeta(k, tab);
            let valDisplay = v;
            let noteDisplay = meta.desc;

            if (v === true) {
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
