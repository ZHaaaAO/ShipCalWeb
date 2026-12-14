/**
 * WeldingCheck Application Frontend Controller
 * 依据 DNV-RU-SHIP Pt.3 Ch.13 (Welding & Joint Details) & Ch.6 Sec.7 [1.2]
 * 扁平化纯白风格，支持规范计算报告/指标表格双视角、Word/Markdown 导出、各模块专属 Excel 批量计算与规范条文弹窗
 */
(function () {
    let currentSubmodule = 'general';
    const lastCalculationResults = {};

    // 每个子模块独立的批量数据与状态存储
    const moduleBatchState = {
        'general': { file: null, data: null, viewMode: 'transposed' },
        'stiffener-psm': { file: null, data: null, viewMode: 'transposed' },
        'direct-calc': { file: null, data: null, viewMode: 'transposed' },
        'special-details': { file: null, data: null, viewMode: 'transposed' },
        'joint-decision': { file: null, data: null, viewMode: 'transposed' }
    };

    // =========================================================================
    // 1. 规范释义与图例说明字典 (纯粹规范条文释义，无多余快捷应用)
    // =========================================================================
    const SCHEMATIC_INFO = {
        general_weld: {
            title: "【DNV Pt.3 Ch.13 Sec.1 [2.5] 常规角焊缝尺寸校核准则】",
            desc: `【1. 规范焊脚尺寸双准则计算】
  • 准则一 (最小板厚准则): t_leg1 = f_c · f_1 · f_2 · t_w
  • 准则二 (强度与间隙准则): t_leg2 = f_yd · f_c · f_weld · f_2 · f_3 · t_w + t_gap
  • 规范下限要求: t_leg,req = max(t_leg1, t_leg2, t_leg,min)
  • 要求焊喉厚度: t_throat = a_req = t_leg,req / √2

【2. 关键系数说明】
  • f_yd: 焊缝金属强度匹配系数，综合考虑母材级别与焊材规定最小屈服极限；
  • f_c: 腐蚀与介质系数，液体舱/压载舱取 1.1，普通干舱取 1.0；
  • f_weld: 焊缝设计承载系数，由构件分类 (Table 3) 查得；
  • t_gap: 间隙公差裕量 (1.0 ~ 2.0 mm)。`
        },

        member_type: {
            title: "【DNV Pt.3 Ch.13 Sec.1 Table 3 典型构件焊缝设计系数 f_weld】",
            desc: `【典型构件焊缝系数基准取值】
  • 主机基座纵桁与机舱重点承载构件: f_weld = 0.35；
  • 辅机基座支架与起重机基座: f_weld = 0.30；
  • 水密舱壁边界与液舱隔离舱壁: f_weld = 0.25；
  • 一般全船强力主受力构件: f_weld = 0.25；
  • 双层底纵桁、强甲板纵桁、舷侧强肋骨: f_weld = 0.20；
  • 舷侧纵骨、甲板纵骨、双层底肋板连接: f_weld = 0.15；
  • 舵叶内部水平隔板与垂直腹板: f_weld = 0.40。`
        },

        t_as_built: {
            title: "【DNV Pt.3 Ch.13 Sec.1 [2.5.3] 建造毛厚度 t_as_built 与有效厚度】",
            desc: `【1. 构件有效厚度 t_w 规定】
  • 常规构件: 取腹板毛厚度或被连板件厚度 t_w = t_as_built；
  • 总纵弯曲强力构件 (t > 25mm): 依据规范 [2.5.3]，有效腹板厚度折减取 t_w = 25 + 0.25 · (t - 25) mm。

【2. 根部间隙裕量 t_gap】
  • t_as_built ≤ 6.0 mm: t_gap = 1.0 mm；
  • t_as_built ≥ 12.0 mm: t_gap = 2.0 mm；
  • 6.0 < t_as_built < 12.0 mm: 线性插值。`
        },

        tank_type: {
            title: "【DNV Pt.3 Ch.13 Sec.1 [1.1] 腐蚀环境介质修正系数 f_c】",
            desc: `【介质环境分类与 f_c 取值】
  • f_c = 1.10: 适用于压载水舱 (Ballast tanks)、货油舱 (Cargo oil tanks)、干散货舱 (Cargo holds)、污水井及薄膜舱边界结构；
  • f_c = 1.00: 适用于上述区域以外的所有干舱、机舱一般区域及甲板上层建筑。`
        },

        weld_type: {
            title: "【DNV Pt.3 Ch.13 Sec.1 [2.2] & [2.3] 焊接形式规范规定】",
            desc: `【1. 双面连续角焊 (Double Continuous)】
  • 形式系数 f_1 = 0.30；
  • 适用于全船所有水密、油密、主要强力构件以及受交变动力载荷的部位。

【2. 间歇/交错焊 (Intermittent)】
  • 形式系数 f_1 = 0.38，并计入节距比修正 f_3 = p / l；
  • 严禁用于机械处所、液舱内部边界、受到周期性撞击或冲击的结构；
  • 间歇焊段落两端 75mm 范围内必须采用双面连续角焊闭合。`
        },

        material_k: {
            title: "【DNV Pt.3 Ch.3 Sec.1 钢材级别与材料系数 k】",
            desc: `【材料系数 k 规范定义】
  • NV NS (普通强度碳素钢，ReH = 235 N/mm²): k = 1.00；
  • NV 32 (高强度钢，ReH = 315 N/mm²): k = 0.78；
  • NV 36 (高强度钢，ReH = 355 N/mm²): k = 0.72；
  • NV 40 (高强度钢，ReH = 390 N/mm²): k = 0.68。`
        },

        t_leg_actual: {
            title: "【图纸设计实际焊脚与合规性判定准则】",
            desc: `【焊脚合规判定规则】
  • 合格 (PASS): 图纸实际焊脚尺寸 t_leg,act ≥ 规范要求公称焊脚 t_leg,req；
  • 不合格 (FAIL): 实际焊脚尺寸低于规范要求下限，存在强度剪切或疲劳裂纹开裂风险，必须加大焊脚；
  • 若不填写此项，系统将仅输出规范理论要求焊脚与焊喉厚度。`
        },

        deep_penetration: {
            title: "【DNV Pt.3 Ch.13 Sec.1 [2.5.4] 深熔角焊尺寸折减准则】",
            desc: `【1. 规范焊脚尺寸折减许可】
  • 依据 DNV Pt.3 Ch.13 Sec.1 [2.5.4]，对于采用埋弧焊 (SAW) 等自动化深熔焊工艺的角焊缝；
  • 计算所得的理论要求焊脚尺寸 t_leg,raw 允许折减最多 15% ~ 20% (系统默认按行业通用基准取 15% 折减，折减系数 0.85)。

【2. 工艺评定与认可前提】
  • 船厂必须持有依据 DNV Pt.2 Ch.4 Sec.5 专门评定并经船级社认可的深熔焊接工艺规程 (WPS)；
  • 必须提供宏观金相试验证明其根部具有稳定可靠且可复现的有效熔深；
  • 经折减后的最终要求焊脚尺寸仍不得小于规范 Table 2 规定的下限最小焊脚 t_leg,min。`
        },

        stiffener_psm: {
            title: "【DNV Pt.3 Ch.6 Sec.7 [1.2] & Ch.13 Sec.1 [2.5.6] 骨材与主支撑构件 (PSM) 相交连接】",
            desc: `【1. 相交连接焊缝受力机理 (Pt.3 Ch.6 Sec.7 [1.2])】
  • 纵骨穿过主支撑构件 (PSM，如横舱壁桁材或强肋骨) 时，节点设计总传递剪力 W 划分为：
    - W_1: 通过剪切连接（直接焊缝或耳板/补板 Collar Plate）传递的荷载；
    - W_2: 通过 PSM 腹板防倾筋/背板支撑传递的荷载。

【2. [2.5.6] 焊脚尺寸计算公式】
  • 最小焊脚下限不得小于 Table 2 及按 [2.5.2] (取 f_weld = 0.25) 算得的 t_leg；
  • 剪切连接焊脚: t_leg-s = √2 · f_yd · f_c · (1000·W_1) / (2·ℓ_s·τ_perm) + t_gap；上限 (√2/2)·f_yd·f_c·t_s + t_gap，其中 ℓ_s = ℓ_d + ℓ_c；
  • 防倾筋相交焊脚: t_leg-w = √2 · f_yd · f_c · (1000·W_2) / (2·d_wc·σ_perm) + t_gap；上限 (√2/2)·f_yd·f_c·t_w + t_gap。`
        },

        psm_loads: {
            title: "【相交节点总设计剪切载荷推算】",
            desc: `【剪力推算公式】
  • W = [P1 · s1 · (S1 - s1/2000) + P2 · s2 · (S2 - s2/2000)] / [2 · sin(φ_w1) · sin(φ_w2)] · 10^-3 (kN)
  • 综合考虑两舷/两侧水动力压力分布、骨材间距与跨长包络。`
        },

        direct_calc: {
            title: "【DNV Pt.3 Ch.13 Sec.1 [2.6] 焊喉截面应力直接计算与等效应力】",
            desc: `【1. 焊喉截面应力分解】
  • 垂直正应力 σ_perp 与垂直剪应力 τ_perp: 由截面弯矩 Mp 与膜应力分解形成；
  • 平行剪应力 τ_parallel: 由构件平行剪应力沿焊喉截面传递形成。

【2. DNV 等效应力合成】
  • σ_eq = √(σ_perp² + 3 · (τ_perp² + τ_parallel²))
  • 许用校核: σ_eq ≤ (Rm / β_w) · η_0w，σ_perp ≤ σ_perp,perm。`
        },

        throat_actual: {
            title: "【有效焊喉实际尺寸 a 规范定义】",
            desc: `【焊喉几何定义】
  • 焊喉厚度 a 是焊缝根部至角焊缝理论外表面的垂直距离；
  • 对于标准等腰直角角焊缝: a = t_leg / √2 ≈ 0.707 · t_leg；
  • 在直接计算中，焊喉截面有效承载高度受到间隙裕量 t_gap 的扣减。`
        },

        special_details: {
            title: "【DNV Pt.3 Ch.13 Sec.1 [3]-[5] 专项构件节点构造焊要求】",
            desc: `【1. 对接板厚差削斜 (Butt Taper)】
  • 当相连两板板厚差 Δt > 4.0 mm 时，较厚板需削斜过渡；
  • 削斜坡度不得陡于 1:3 (常规区域) 或 1:4 (疲劳敏感与强力构件)，最小长度 L_taper ≥ 3 · Δt。

【2. 搭接接头 (Lapped Joint)】
  • 重叠宽度要求: 50 mm ≤ b_overlap ≤ 100 mm 且 b_overlap ≥ 2·t1 + 25 mm；
  • 两侧角焊缝焊脚之和: Σt_leg ≥ 1.5 · (t1 + t2)/2。`
        },

        joint_decision: {
            title: "【DNV Pt.3 Ch.13 Sec.1 [2.4] & Table 1 焊缝形式与熔透等级决策】",
            desc: `【DNV Pt.3 Ch.13 Sec.1 Table 1（考虑熔透焊的连接，5 大类 12 项）】
  1. 甲板和船底区域总纵强度构件：
     • 总纵强度构件一般连接 → 部分熔透 [2.4.3]；
     • 0.6L 内强力甲板、舷顶列板、船底外板开口 >300 mm 加强或管路穿透 (Fig.5) → 全熔透 [2.4.2]（机加工切边可个案部分熔透/贴板）。
  2. 结构吃水以下外板边界（含海底门、舵套筒、部分艉封板等）：
     • 相接板格 → 部分熔透 [2.4.3]。
  3. 双层底：
     • 横向 PSM 处内舷侧/斜板与内底连接、内底处肋板与边纵桁连接、肋板/舭部强肋骨与圆弧舭部折角连接 → 均属部分熔透 [2.4.3]。
  4. 槽形舱壁 / 隔离空舱舱壁：
     • 双层底纵桁处底凳板与内底连接、槽形舱壁/底凳下方的双层底构件 → 部分熔透 [2.4.3]；
     • 货舱区不设下底凳时垂直槽形舱壁与下斜板及内底连接、垂直槽形舱壁与下底凳顶板连接 → 全熔透 [2.4.2]。
  5. 其他结构：
     • 甲板起重机基座及相关肘板 → 参见 Pt.3 Ch.11 Sec.2 [4.4.2]；
     • 螺旋桨尾轴支架与外板连接 → 全熔透 [2.4.2]。

【坡口钝边规则 ([2.4.3])】
  • 采用部分熔透焊时，坡口钝边应满足 3.0 mm ≤ f ≤ t_as-built / 3。`
        }
    };

    // =========================================================================
    // 1.5 形式与熔透等级决策：Table 1 5 大类 12 项映射表
    // =========================================================================
    const JOINT_DETAIL_OPTIONS = {
        longitudinal_strength: [
            { value: 'long_strength_general', label: '总纵强度构件的一般连接 (Connections in general → 部分熔透)' },
            { value: 'deck_bottom_opening_06L', label: '0.6L 内强力甲板/舷顶/船底大开口 >300 mm 加强或管路穿透 (Fig.5 → 全熔透)' }
        ],
        outer_shell_below_draught: [
            { value: 'outer_shell_abutting_panels', label: '相接板格：海底门、舵套筒、部分艉封板等吃水以下外板边界 (→ 部分熔透)' }
        ],
        double_bottom: [
            { value: 'inner_side_hopper_to_inner_bottom', label: '横向 PSM 处内舷侧或舭部斜板与内底板连接 (→ 部分熔透)' },
            { value: 'floor_to_margin_girder', label: '内底处肋板与边纵桁连接 (→ 部分熔透)' },
            { value: 'floor_hopper_to_curved_corner', label: '肋板/舭部强肋骨与圆弧舭部折角连接 (→ 部分熔透)' }
        ],
        corrugated_cofferdam_bhd: [
            { value: 'stool_to_inner_bottom_girder', label: '双层底纵桁处舱壁底凳板与内底板连接 (→ 部分熔透)' },
            { value: 'db_below_corrugated_stool', label: '槽形舱壁及底凳板连接下方的双层底结构构件 (→ 部分熔透)' },
            { value: 'corrugated_bhd_no_stool', label: '货舱区不设下底凳时垂直槽形舱壁与下斜板及内底板连接 (→ 全熔透)' },
            { value: 'corrugated_bhd_to_stool_top', label: '垂直槽形舱壁与下底凳顶板连接 (→ 全熔透)' }
        ],
        other_structure: [
            { value: 'crane_pedestals_deck', label: '甲板处起重机基座及相关肘板 (→ 参见 Ch.11 Sec.2 [4.4.2])' },
            { value: 'propeller_shaft_brackets', label: '螺旋桨尾轴支架与船体外板结构连接 (→ 全熔透)' }
        ]
    };

    function populateJointDetails(category) {
        const detailSelect = document.getElementById('dec-joint_detail');
        if (!detailSelect) return;
        const options = JOINT_DETAIL_OPTIONS[category] || JOINT_DETAIL_OPTIONS.longitudinal_strength;
        detailSelect.innerHTML = '';
        options.forEach((opt, idx) => {
            const el = document.createElement('option');
            el.value = opt.value;
            el.textContent = opt.label;
            if (idx === 0) el.selected = true;
            detailSelect.appendChild(el);
        });
    }

    // =========================================================================
    // 2. 表单数据收集
    // =========================================================================
    function getFormDataForCurrentModule() {
        if (currentSubmodule === 'general') {
            const legAct = document.getElementById('gen-t_leg_actual').value;
            return {
                member_type: document.getElementById('gen-member_type').value,
                t_as_built: parseFloat(document.getElementById('gen-t_as_built').value) || 12.0,
                tank_type: document.getElementById('gen-tank_type').value,
                weld_type: document.getElementById('gen-weld_type').value,
                k: parseFloat(document.getElementById('gen-k').value) || 1.0,
                is_deep_penetration: document.getElementById('gen-is_deep_penetration').checked,
                t_leg_actual: legAct ? parseFloat(legAct) : null
            };
        } else if (currentSubmodule === 'stiffener-psm') {
            return {
                P_1: parseFloat(document.getElementById('psm-P_1').value) || 50.0,
                P_2: parseFloat(document.getElementById('psm-P_2').value) || 50.0,
                S_1: parseFloat(document.getElementById('psm-S_1').value) || 2.4,
                S_2: parseFloat(document.getElementById('psm-S_1').value) || 2.4,
                s_1: parseFloat(document.getElementById('psm-s_1').value) || 800.0,
                s_2: parseFloat(document.getElementById('psm-s_1').value) || 800.0,
                connection_type: document.getElementById('psm-connection_type').value,
                l_d: parseFloat(document.getElementById('psm-l_d').value) || 120.0,
                l_c: parseFloat(document.getElementById('psm-l_c').value) || 150.0,
                t_c: parseFloat(document.getElementById('psm-t_c').value) || 10.0,
                t_w_psm: 12.0,
                ReH: 235.0,
                acceptance_criteria: 'AC-I'
            };
        } else if (currentSubmodule === 'direct-calc') {
            return {
                t_as_built: parseFloat(document.getElementById('dir-t_as_built').value) || 14.0,
                t_throat_actual: parseFloat(document.getElementById('dir-t_throat_actual').value) || 6.0,
                sigma: parseFloat(document.getElementById('dir-sigma').value) || 50.0,
                tau: parseFloat(document.getElementById('dir-tau').value) || 30.0,
                sigma_b: parseFloat(document.getElementById('dir-sigma_b').value) || 40.0,
                steel_grade: document.getElementById('dir-steel_grade').value,
                acceptance_criteria: document.getElementById('dir-acceptance_criteria').value,
                bending_mode: 'elastic'
            };
        } else if (currentSubmodule === 'special-details') {
            return {
                t_thick: parseFloat(document.getElementById('spec-t_thick').value) || 16.0,
                t_thin: parseFloat(document.getElementById('spec-t_thin').value) || 10.0,
                overlap_width: parseFloat(document.getElementById('spec-overlap_width').value) || 60.0,
                t_ground_bar: parseFloat(document.getElementById('spec-t_ground_bar').value) || 14.0,
                t_1: 10.0,
                t_2: 10.0,
                t_web_gross: 12.0,
                t_bilge_web: 12.0
            };
        } else if (currentSubmodule === 'joint-decision') {
            const rfVal = document.getElementById('dec-f_root_face_actual') ? document.getElementById('dec-f_root_face_actual').value : '';
            const detailEl = document.getElementById('dec-joint_detail');
            return {
                structural_category: document.getElementById('dec-structural_category').value,
                joint_detail: detailEl ? detailEl.value : '',
                t_as_built: parseFloat(document.getElementById('dec-t_as_built').value) || 20.0,
                f_root_face_actual: rfVal !== '' ? parseFloat(rfVal) : null
            };
        }
        return {};
    }

    // =========================================================================
    // 3. 核心计算与结果呈现
    // =========================================================================
    async function triggerCalculation() {
        const calcBtn = document.getElementById('btn-calc-top');
        const origText = calcBtn.innerHTML;
        try {
            calcBtn.disabled = true;
            calcBtn.innerHTML = '⏳ 正在求解规范算法...';

            const payload = getFormDataForCurrentModule();
            const res = await window.WeldingApi.calculate(currentSubmodule, payload);

            if (res.status === 'success' && res.data) {
                lastCalculationResults[currentSubmodule] = res.data;
                renderResults(res.data);
                showToast(`【${getSubmoduleDisplayName(currentSubmodule)}】计算完成！`, 'success');
            } else {
                throw new Error(res.message || '计算未能返回有效数据');
            }
        } catch (err) {
            console.error(err);
            showToast(`计算失败: ${err.message}`, 'error');
        } finally {
            calcBtn.disabled = false;
            calcBtn.innerHTML = origText;
        }
    }

    function getSubmoduleDisplayName(key) {
        const map = {
            'general': '常规角焊缝尺寸校核',
            'stiffener-psm': '骨材与PSM连接焊缝',
            'direct-calc': '焊缝应力直接计算',
            'special-details': '专项节点构造焊',
            'joint-decision': '形式与熔透等级决策'
        };
        return map[key] || key;
    }

    function renderResults(data) {
        // 更新卡片标题
        const titleEl = document.getElementById('report-view-title');
        if (titleEl) {
            titleEl.textContent = `【规范计算书】${getSubmoduleDisplayName(currentSubmodule)}`;
        }

        // 1. 渲染 Markdown 规范计算书
        const reportEl = document.getElementById('view-report');
        if (reportEl && data.report_md && window.MarkdownRenderer) {
            window.MarkdownRenderer.render(data.report_md, reportEl);
        }

        // 2. 渲染关键指标表格
        const tbody = document.getElementById('indicators-tbody');
        if (tbody && data.summary_table) {
            tbody.innerHTML = '';
            data.summary_table.forEach(row => {
                const tr = document.createElement('tr');
                tr.innerHTML = `
                    <td style="font-weight: 600; color: #1e293b;">${row.name}</td>
                    <td style="text-align: center; color: #1e40af; font-family: 'Cambria Math', serif;">${row.symbol}</td>
                    <td style="text-align: center; font-weight: 700; color: #0284c7; font-size: 14px;">${row.value}</td>
                    <td style="text-align: center; color: #64748b;">${row.unit}</td>
                    <td style="color: #475569; font-size: 12px;">${row.rule}</td>
                `;
                tbody.appendChild(tr);
            });
        }
    }

    // =========================================================================
    // 4. 规范条文弹窗 (纯粹条文展示，无快捷应用)
    // =========================================================================
    function openSchematicModal(key) {
        const modal = document.getElementById('modal-schematic');
        if (!modal) return;
        const info = SCHEMATIC_INFO[key];
        if (!info) return;

        const titleEl = document.getElementById('modal-title');
        const descEl = document.getElementById('modal-desc');

        if (titleEl) titleEl.textContent = info.title;
        if (descEl) descEl.textContent = info.desc;

        modal.style.display = 'flex';
        modal.classList.add('open');
    }

    function closeSchematicModal() {
        const modal = document.getElementById('modal-schematic');
        if (modal) {
            modal.classList.remove('open');
            modal.style.display = 'none';
        }
    }

    window.openSchematicModal = openSchematicModal;
    window.closeSchematicModal = closeSchematicModal;

    // =========================================================================
    // 5. 各模块专属批量处理与表格渲染
    // =========================================================================
    async function handleModuleBatchUpload(file, sm) {
        if (!file) return;
        const state = moduleBatchState[sm];
        state.file = file;

        const statusEl = document.getElementById(`batch-status-${sm}`);
        const toggleEl = document.getElementById(`batch-toggle-${sm}`);
        const containerEl = document.getElementById(`batch-container-${sm}`);

        if (statusEl) {
            statusEl.style.display = 'block';
            statusEl.style.color = '#0369a1';
            statusEl.textContent = `⏳ 正在解析并批量计算【${file.name}】...`;
        }

        try {
            const res = await window.WeldingApi.parseBatch(file, sm);
            if (res.status === 'success' && res.data && res.data.sheets) {
                state.data = res.data;

                // 统计记录总数
                let totalRecords = 0;
                Object.values(res.data.sheets).forEach(records => {
                    if (Array.isArray(records)) totalRecords += records.length;
                });

                if (statusEl) {
                    statusEl.style.color = '#15803d';
                    statusEl.textContent = `✓ 批量校核完成！共计算 ${totalRecords} 条构件工况数据`;
                }

                if (toggleEl) toggleEl.style.display = 'flex';
                if (containerEl) containerEl.style.display = 'block';

                renderModuleBatchTable(sm);
                updateTopExportButton();
                showToast(`【${getSubmoduleDisplayName(sm)}】批量计算成功，共 ${totalRecords} 条记录`, 'success');
            } else {
                throw new Error(res.message || '批量解析失败');
            }
        } catch (err) {
            console.error(err);
            if (statusEl) {
                statusEl.style.color = '#b91c1c';
                statusEl.textContent = `✕ 批量解析计算失败: ${err.message}`;
            }
            showToast(`批量计算失败: ${err.message}`, 'error');
        }
    }

    function renderModuleBatchTable(sm) {
        const state = moduleBatchState[sm];
        const thead = document.getElementById(`batch-thead-${sm}`);
        const tbody = document.getElementById(`batch-tbody-${sm}`);
        if (!thead || !tbody) return;

        thead.innerHTML = '';
        tbody.innerHTML = '';

        if (!state.data || !state.data.sheets) {
            tbody.innerHTML = '<tr><td style="text-align:center; padding:20px; color:#94a3b8;">暂无数据</td></tr>';
            return;
        }

        // 提取属于该模块的工作表数据
        const sheets = state.data.sheets;
        const sheetNames = Object.keys(sheets);
        let records = [];

        if (sheetNames.length > 0) {
            // 匹配最符合该模块名称的工作表
            let matchedSheet = sheetNames[0];
            for (const s of sheetNames) {
                const sl = s.toLowerCase();
                if ((sm === 'general' && (sl.includes('general') || s.includes('常规'))) ||
                    (sm === 'stiffener-psm' && (sl.includes('stiffener') || sl.includes('psm') || s.includes('骨材'))) ||
                    (sm === 'direct-calc' && (sl.includes('direct') || s.includes('直接'))) ||
                    (sm === 'special-details' && (sl.includes('special') || s.includes('专项'))) ||
                    (sm === 'joint-decision' && (sl.includes('joint') || sl.includes('decision') || s.includes('决策')))) {
                    matchedSheet = s;
                    break;
                }
            }
            records = sheets[matchedSheet] || [];
        }

        if (!records || records.length === 0) {
            tbody.innerHTML = '<tr><td style="text-align:center; padding:20px; color:#94a3b8;">该工作表无数据记录</td></tr>';
            return;
        }

        const keys = Object.keys(records[0]);

        if (state.viewMode === 'transposed') {
            // 🔄 转置对比表
            const headerTr = document.createElement('tr');
            headerTr.innerHTML = '<th style="width: 180px; text-align: left;">参数指标项</th>';
            records.forEach((r, idx) => {
                headerTr.innerHTML += `<th style="text-align: center;">工况/构件 #${idx + 1}</th>`;
            });
            thead.appendChild(headerTr);

            keys.forEach(k => {
                const tr = document.createElement('tr');
                let rowHtml = `<td style="font-weight: 600; color: #1e3a8a;">${k}</td>`;
                records.forEach(r => {
                    const val = r[k] !== undefined ? r[k] : '-';
                    const isPass = String(val).toUpperCase() === 'PASS';
                    const isFail = String(val).toUpperCase() === 'FAIL';
                    if (isPass) {
                        rowHtml += `<td style="text-align:center;"><span class="tag-pass">PASS</span></td>`;
                    } else if (isFail) {
                        rowHtml += `<td style="text-align:center;"><span class="tag-fail">FAIL</span></td>`;
                    } else {
                        rowHtml += `<td style="text-align:center; color:#0f172a;">${val}</td>`;
                    }
                });
                tr.innerHTML = rowHtml;
                tbody.appendChild(tr);
            });
        } else {
            // 📋 宽表视图
            const headerTr = document.createElement('tr');
            keys.forEach(k => {
                headerTr.innerHTML += `<th>${k}</th>`;
            });
            thead.appendChild(headerTr);

            records.forEach(r => {
                const tr = document.createElement('tr');
                keys.forEach(k => {
                    const val = r[k] !== undefined ? r[k] : '';
                    const isPass = String(val).toUpperCase() === 'PASS';
                    const isFail = String(val).toUpperCase() === 'FAIL';
                    if (isPass) {
                        tr.innerHTML += `<td style="text-align:center;"><span class="tag-pass">PASS</span></td>`;
                    } else if (isFail) {
                        tr.innerHTML += `<td style="text-align:center;"><span class="tag-fail">FAIL</span></td>`;
                    } else {
                        tr.innerHTML += `<td>${val}</td>`;
                    }
                });
                tbody.appendChild(tr);
            });
        }
    }

    function updateTopExportButton() {
        const btnExport = document.getElementById('btn-export-excel-top');
        if (!btnExport) return;
        const curState = moduleBatchState[currentSubmodule];
        btnExport.disabled = !(curState && curState.file);
    }

    // =========================================================================
    // 6. 全局事件绑定与初始化
    // =========================================================================
    function initEventHandlers() {
        // 1. Tab 切换 (5 个核心专业模块)
        const tabBtns = document.querySelectorAll('.tab-btn');
        tabBtns.forEach(btn => {
            btn.addEventListener('click', () => {
                const target = btn.dataset.tab;
                tabBtns.forEach(b => b.classList.remove('active'));
                btn.classList.add('active');
                currentSubmodule = target;

                // 切换左侧对应的模块组
                document.querySelectorAll('.module-group').forEach(grp => grp.classList.add('hidden-pane'));
                const targetGroup = document.getElementById(`group-${target}`);
                if (targetGroup) targetGroup.classList.remove('hidden-pane');

                // 检查顶栏导出 Excel 按钮状态
                updateTopExportButton();

                // 检查或触发规范计算
                if (lastCalculationResults[target]) {
                    renderResults(lastCalculationResults[target]);
                } else {
                    triggerCalculation();
                }
            });
        });

        // 2. 顶部计算按钮与关键输入联动
        document.getElementById('btn-calc-top').addEventListener('click', () => {
            triggerCalculation();
        });

        const chkDeep = document.getElementById('gen-is_deep_penetration');
        if (chkDeep) {
            chkDeep.addEventListener('change', () => {
                triggerCalculation();
            });
        }

        const decCategory = document.getElementById('dec-structural_category');
        const decDetail = document.getElementById('dec-joint_detail');
        if (decCategory) {
            populateJointDetails(decCategory.value);
            decCategory.addEventListener('change', () => {
                populateJointDetails(decCategory.value);
                if (currentSubmodule === 'joint-decision') {
                    triggerCalculation();
                }
            });
        }
        if (decDetail) {
            decDetail.addEventListener('change', () => {
                if (currentSubmodule === 'joint-decision') {
                    triggerCalculation();
                }
            });
        }

        // 3. 报告 vs 指标表格 视图切换
        const tabBtnReport = document.getElementById('tab-btn-report');
        const tabBtnTable = document.getElementById('tab-btn-table');
        const viewReport = document.getElementById('view-report');
        const viewTable = document.getElementById('view-table');

        tabBtnReport.addEventListener('click', () => {
            tabBtnReport.classList.add('active');
            tabBtnTable.classList.remove('active');
            viewReport.style.display = 'block';
            viewTable.style.display = 'none';
        });

        tabBtnTable.addEventListener('click', () => {
            tabBtnTable.classList.add('active');
            tabBtnReport.classList.remove('active');
            viewTable.style.display = 'block';
            viewReport.style.display = 'none';
        });

        // 4. 导出专业 Word (.docx) 规范计算书
        document.getElementById('btn-export-docx').addEventListener('click', async () => {
            const curData = lastCalculationResults[currentSubmodule];
            if (!curData) {
                showToast('请先执行校核计算', 'error');
                return;
            }
            try {
                const blob = await window.WeldingApi.exportDocx({
                    title: `船体焊接规范计算书 - ${getSubmoduleDisplayName(currentSubmodule)}`,
                    submodule: currentSubmodule,
                    input_data: curData.inputs || {},
                    result_data: curData,
                    report_md: curData.report_md
                });
                const url = URL.createObjectURL(blob);
                const a = document.createElement('a');
                a.href = url;
                a.download = `Welding_${currentSubmodule}_Calculation_Report.docx`;
                document.body.appendChild(a);
                a.click();
                a.remove();
                URL.revokeObjectURL(url);
                showToast("已成功导出专业 Word 规范计算书 (.docx)", "success");
            } catch (err) {
                showToast(`导出 Word 失败: ${err.message}`, "error");
            }
        });

        // 5. 导出 Markdown (.md)
        document.getElementById('btn-export-md').addEventListener('click', async () => {
            const curData = lastCalculationResults[currentSubmodule];
            if (!curData || !curData.report_md) {
                showToast('请先执行校核计算', 'error');
                return;
            }
            try {
                const blob = await window.WeldingApi.exportMarkdown({
                    filename: `Welding_${currentSubmodule}_Calculation_Report.md`,
                    markdown_content: curData.report_md
                });
                const url = URL.createObjectURL(blob);
                const a = document.createElement('a');
                a.href = url;
                a.download = `Welding_${currentSubmodule}_Calculation_Report.md`;
                document.body.appendChild(a);
                a.click();
                a.remove();
                URL.revokeObjectURL(url);
                showToast("已成功导出 Markdown 规范计算书", "success");
            } catch (err) {
                showToast(`导出 Markdown 失败: ${err.message}`, "error");
            }
        });

        // 6. 顶栏批量快捷操作与联动
        // 📥 下载模板
        document.getElementById('btn-download-tpl').addEventListener('click', () => {
            window.location.href = window.WeldingApi.getTemplateUrl(currentSubmodule);
        });

        // 📂 导入当前模块 Excel 文件
        document.getElementById('btn-upload-file').addEventListener('click', () => {
            const fileInput = document.getElementById(`batch-file-${currentSubmodule}`);
            if (fileInput) fileInput.click();
        });

        // 📊 导出当前模块批量计算结果
        document.getElementById('btn-export-excel-top').addEventListener('click', async () => {
            const curState = moduleBatchState[currentSubmodule];
            if (curState && curState.file) {
                try {
                    const blob = await window.WeldingApi.uploadBatch(curState.file, currentSubmodule);
                    const url = URL.createObjectURL(blob);
                    const a = document.createElement('a');
                    a.href = url;
                    a.download = `Welding_${currentSubmodule}_Calculated_${curState.file.name}`;
                    document.body.appendChild(a);
                    a.click();
                    a.remove();
                    URL.revokeObjectURL(url);
                    showToast("已成功导出批量计算结果 Excel 表格", "success");
                } catch (err) {
                    showToast(`批量 Excel 导出失败: ${err.message}`, "error");
                }
            } else {
                showToast("当前模块尚未上传批量表格，请先拖拽或导入 Excel 文件", "warning");
            }
        });

        // 7. 绑定 5 个模块各自的专属拖拽区和文件选择器
        const submodules = ['general', 'stiffener-psm', 'direct-calc', 'special-details', 'joint-decision'];
        submodules.forEach(sm => {
            const fileInput = document.getElementById(`batch-file-${sm}`);
            const dropZone = document.getElementById(`drop-zone-${sm}`);

            if (fileInput) {
                fileInput.addEventListener('change', (e) => {
                    if (e.target.files && e.target.files[0]) {
                        handleModuleBatchUpload(e.target.files[0], sm);
                    }
                });
            }

            if (dropZone) {
                dropZone.addEventListener('click', () => {
                    if (fileInput) fileInput.click();
                });
                dropZone.addEventListener('dragover', (e) => {
                    e.preventDefault();
                    dropZone.classList.add('dragover');
                });
                dropZone.addEventListener('dragleave', () => {
                    dropZone.classList.remove('dragover');
                });
                dropZone.addEventListener('drop', (e) => {
                    e.preventDefault();
                    dropZone.classList.remove('dragover');
                    if (e.dataTransfer.files && e.dataTransfer.files[0]) {
                        handleModuleBatchUpload(e.dataTransfer.files[0], sm);
                    }
                });
            }
        });

        // 8. 批量视图模式切换按钮 (转置对比表 / 宽表视图)
        document.querySelectorAll('.btn-batch-toggle').forEach(btn => {
            btn.addEventListener('click', () => {
                const sm = btn.dataset.submodule;
                const mode = btn.dataset.mode;
                if (!sm || !mode) return;

                moduleBatchState[sm].viewMode = mode;

                // 更新同组按钮激活样式
                const toggleGroup = document.getElementById(`batch-toggle-${sm}`);
                if (toggleGroup) {
                    toggleGroup.querySelectorAll('.btn-batch-toggle').forEach(b => {
                        if (b.dataset.mode === mode) {
                            b.className = 'btn btn-sm btn-primary btn-batch-toggle';
                        } else {
                            b.className = 'btn btn-sm btn-outline btn-batch-toggle';
                        }
                    });
                }

                renderModuleBatchTable(sm);
            });
        });

        // 9. 恢复默认参数
        document.getElementById('btn-reset-top').addEventListener('click', () => {
            if (currentSubmodule === 'general') {
                document.getElementById('gen-member_type').value = 'general_strength_member';
                document.getElementById('gen-t_as_built').value = '12.0';
                document.getElementById('gen-tank_type').value = 'elsewhere';
                document.getElementById('gen-weld_type').value = 'double_continuous';
                document.getElementById('gen-k').value = '1.0';
                document.getElementById('gen-t_leg_actual').value = '5.5';
                document.getElementById('gen-is_deep_penetration').checked = false;
            } else if (currentSubmodule === 'stiffener-psm') {
                document.getElementById('psm-P_1').value = '50.0';
                document.getElementById('psm-P_2').value = '50.0';
                document.getElementById('psm-S_1').value = '2.4';
                document.getElementById('psm-s_1').value = '800.0';
                document.getElementById('psm-connection_type').value = 'direct_plus_collar';
                document.getElementById('psm-l_d').value = '120.0';
                document.getElementById('psm-l_c').value = '150.0';
                document.getElementById('psm-t_c').value = '10.0';
            } else if (currentSubmodule === 'direct-calc') {
                document.getElementById('dir-t_as_built').value = '14.0';
                document.getElementById('dir-t_throat_actual').value = '6.0';
                document.getElementById('dir-sigma').value = '50.0';
                document.getElementById('dir-tau').value = '30.0';
                document.getElementById('dir-sigma_b').value = '40.0';
                document.getElementById('dir-steel_grade').value = 'NV_36';
                document.getElementById('dir-acceptance_criteria').value = 'AC-II';
            } else if (currentSubmodule === 'special-details') {
                document.getElementById('spec-t_thick').value = '16.0';
                document.getElementById('spec-t_thin').value = '10.0';
                document.getElementById('spec-overlap_width').value = '60.0';
                document.getElementById('spec-t_ground_bar').value = '14.0';
            } else if (currentSubmodule === 'joint-decision') {
                document.getElementById('dec-structural_category').value = 'longitudinal_strength';
                populateJointDetails('longitudinal_strength');
                document.getElementById('dec-t_as_built').value = '20.0';
                const rfInput = document.getElementById('dec-f_root_face_actual');
                if (rfInput) rfInput.value = '';
            }
            showToast("已恢复当前模块为系统内置标准示例数据", "info");
            triggerCalculation();
        });

        // 10. 弹窗与条文释义点击事件
        document.querySelectorAll('.btn-help-icon').forEach(btn => {
            btn.addEventListener('click', (e) => {
                e.stopPropagation();
                const key = btn.getAttribute('data-schematic');
                if (key) openSchematicModal(key);
            });
        });

        const modalCloseBtn = document.getElementById('modal-close-btn');
        if (modalCloseBtn) modalCloseBtn.addEventListener('click', closeSchematicModal);

        const btnModalConfirm = document.getElementById('btn-modal-confirm');
        if (btnModalConfirm) btnModalConfirm.addEventListener('click', closeSchematicModal);

        window.addEventListener('click', (e) => {
            const modal = document.getElementById('modal-schematic');
            if (e.target === modal) closeSchematicModal();
        });

        window.addEventListener('keydown', (e) => {
            if (e.key === 'Escape') closeSchematicModal();
        });
    }

    function showToast(msg, type = 'info') {
        const toast = document.createElement('div');
        toast.className = `toast-msg toast-${type}`;
        toast.style.position = 'fixed';
        toast.style.bottom = '24px';
        toast.style.right = '24px';
        toast.style.padding = '10px 18px';
        toast.style.background = type === 'success' ? '#15803d' : type === 'error' ? '#b91c1c' : '#1e293b';
        toast.style.color = '#ffffff';
        toast.style.borderRadius = '6px';
        toast.style.boxShadow = '0 4px 12px rgba(0,0,0,0.15)';
        toast.style.zIndex = '999999';
        toast.style.fontSize = '13.5px';
        toast.style.fontWeight = '500';
        toast.textContent = msg;
        document.body.appendChild(toast);
        setTimeout(() => {
            toast.style.opacity = '0';
            toast.style.transition = 'opacity 0.3s ease';
            setTimeout(() => toast.remove(), 300);
        }, 2500);
    }

    // =========================================================================
    // 7. 页面启动自执行
    // =========================================================================
    window.addEventListener('DOMContentLoaded', () => {
        initEventHandlers();
        // 自动触发首次计算，即开即显规范计算书
        triggerCalculation();
    });

})();
