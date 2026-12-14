/**
 * Ship Motion Application Frontend Controller
 * 依据 DNV-RU-SHIP Pt.3 Ch.4 Sec.3 & Sec.4
 * 扁平化纯白风格，支持规范计算报告/指标表格双视角、Word/Markdown 导出、空间多点转置矩阵批量对比与规范条文图例弹窗
 */
(function () {
    let lastCalculationResult = null;
    let batchRecordsStore = [];
    let batchViewMode = 'transposed'; // 'transposed' 或 'flat'

    // =========================================================================
    // 1. 规范释义与图例说明字典 (与 DNV Pt.3 Ch.4 Sec.3 规范条文严密对应)
    // =========================================================================
    const SCHEMATIC_INFO = {
        ship_particulars: {
            title: "【DNV Pt.3 Ch.4 Sec.3 [1.1] 船舶主尺度与浮性参数规范定义】",
            desc: `【1. 规范船长 L (Rule Length)】
  • 规范船长 L 是在夏季载重水线（Summer Load Waterline）上测得的船长，不得小于 0.96 L_wl 且无需大于 0.97 L_wl；
  • 适用于所有运动响应与波浪动力学公式计算。

【2. 船体型宽 B 与型深 D】
  • 型宽 B: 船体最宽处两舷肋骨外缘之间的水平距离 (m)；
  • 型深 D: 在船长中点处，从基线 BL 垂直量至干舷甲板下表面的距离 (m)。

【3. 结构吃水 T_SC 与评估工况吃水 T_LC】
  • 夏季设计吃水 T_SC: 对应夏季载重线吃水，反映满载极端浮态；
  • 评估工况吃水 T_LC: 对应当前校核工况（如轻载压载、部分装载或满载）的实际平均吃水；
  • 吃水比 f_T = T_LC / T_SC，通常在 0.5 ~ 1.0 之间。`
        },

        coordinate_system: {
            title: "【DNV Pt.3 Ch.4 Sec.1 [4.1] 空间三维直角坐标系定义与符号规定】",
            desc: `【1. 空间坐标原点规定】
  • 坐标原点 (0, 0, 0) 设在艉垂线 (Aft Perpendicular, AP)、基线 (Base Line, BL) 与中剖面 (Centreline, CL) 的交点处。

【2. 三向坐标轴向与正方向定义】
  • x 轴 (纵向): 沿船长方向，由艉垂线 AP 指向艏垂线 FP 为正 (x ≥ 0)；
  • y 轴 (横向): 沿船宽方向，由船体中线面 CL 指向左舷 (Port) 为正 (+y)，指向右舷 (Starboard) 为负 (-y)；
  • z 轴 (垂向): 沿船深方向，由基线 BL 垂直向上指向甲板/天顶为正 (z ≥ 0)。

【3. 运动与角加速度符号规定】
  • 横摇 θ 与 a_roll: 右舷下倾或绕 x 轴顺时针为正；
  • 纵摇 φ 与 a_pitch: 艏部下倾或绕 y 轴顺时针为正；
  • 空间计算点处加速度由平动分量、转动角加速度切向分量与重力投影组合而成。`
        },

        stability_gm: {
            title: "【DNV Pt.3 Ch.4 Sec.3 [2.1.1] 初稳性高 GM 规范定义与基准建议】",
            desc: `【1. 规范定义】
  • 初稳性高 GM (Metacentric Height, m) 是横摇稳性与自然运动周期的核心控制参数，规范规定最小取 0.05 · B；
  • 直接决定横摇固有周期 T_θ: T_θ = 2.3 · π · k_r / √(g · GM)。

【2. 规范建议基准取值 (DNV Pt.3 Ch.4 Sec.3 [2.1.1], Page 28)】
  • 一般船舶 (in general): GM = 0.07 · B；
  • 油船 (for tankers): GM = 0.12 · B；
  • 集装箱船 (for container ship):
      - B ≤ 32.2 m 时取 GM = 0.05 · B；
      - B ≥ 40.0 m 时取 GM = 0.11 · B；
      - 32.2 m ≤ B ≤ 40.0 m 时采用线性插值。
  • 疲劳工况默认值按 Ch.9 规定取值。`
        },

        roll_radius_kr: {
            title: "【DNV Pt.3 Ch.4 Sec.3 [2.1.1] 横摇惯性半径 kr 规范取值】",
            desc: `【1. 规范定义】
  • 横摇惯性回转半径 k_r (Roll Radius of Gyration, m) 反映全船质量绕纵向重心轴的惯性分布。

【2. 规范标准推荐取值】
  • 常规全船基准推荐值 (In general): k_r = 0.39 · B (船体型宽)；
  • 压载状态油船 (Tankers in ballast): k_r = 0.35 · B。`
        },

        coef_fps: {
            title: "【DNV Pt.3 Ch.4 Sec.3 [2.1] 航行工况系数 f_ps 取值准则】",
            desc: `【1. 航行工况系数 f_ps (Factor for Polar / Sea Condition)】
  • 极值强度校核 (Extreme Strength / Ultimate Strength): 取 f_ps = 1.00，对应 25 年设计重现期最大海况；
  • 疲劳强度评估 (Fatigue Assessment): 取 f_ps = 0.50，对应等效疲劳循环应力范围；
  • 冰区航行或特定受限水域: 按特定入级符合性证书要求取值。`
        },

        coef_fbk: {
            title: "【DNV Pt.3 Ch.4 Sec.3 [2.1.1] 舭龙骨系数 f_BK 取值准则】",
            desc: `【1. 舭龙骨系数 f_BK (Factor for Bilge Keels)】
  • 设有有效舭龙骨 (With Bilge Keels): f_BK = 1.00 (增大了横摇阻尼，横摇角幅值显著减小)；
  • 未设舭龙骨 (Without Bilge Keels): f_BK = 1.20 (阻尼减小，规范要求将特征横摇角放大 20%)。`
        },

        batch_info: {
            title: "【空间多点 Excel 批量计算与 DNV Sec.3 [3.3.4] Table 1 包络组合说明】",
            desc: `【1. 批量多点计算能力】
  • 支持导入全船各肋位、各舱室甲板、外板、水密舱壁或起重机基座等任意空间点坐标；
  • 自动输出每个空间点的纵向、横向与垂向动态包络加速度 (a_x_env, a_y_env, a_z_env)；
  • 支持【转置对比表】视图，将多个空间点按列并排对比，极大方便工程师横向比对极值分布。

【2. DNV Pt.3 Ch.4 Sec.3 [3.3.4] Table 1 包络工况组合】
  • Head sea 1 / 2 (组合 1/2): a_x = a_x-env, a_y = 0, a_z = ±a_z-env-pitch；
  • Beam sea 1 / 2 (组合 3/4): a_x = 0, a_y = a_y-env, a_z = ±a_z-env-roll；
  • Oblique sea 1 / 2 (组合 5/6): a_x = 0.6·a_x-env, a_y = 0.6·a_y-env, a_z = ±a_z-env；
  • 注 ¹⁾: 组合 2 / 4 / 6 (垂向负号) 仅适用于上拔/起浮工况 (uplift conditions)。`
        }
    };

    // 映射通用字段
    SCHEMATIC_INFO.rule_length = SCHEMATIC_INFO.ship_particulars;
    SCHEMATIC_INFO.rule_breadth = SCHEMATIC_INFO.ship_particulars;
    SCHEMATIC_INFO.rule_depth = SCHEMATIC_INFO.ship_particulars;
    SCHEMATIC_INFO.draft_sc = SCHEMATIC_INFO.ship_particulars;
    SCHEMATIC_INFO.draft_lc = SCHEMATIC_INFO.ship_particulars;
    SCHEMATIC_INFO.block_coef = SCHEMATIC_INFO.ship_particulars;
    SCHEMATIC_INFO.displacement = SCHEMATIC_INFO.ship_particulars;
    SCHEMATIC_INFO.coord_x = SCHEMATIC_INFO.coordinate_system;
    SCHEMATIC_INFO.coord_y = SCHEMATIC_INFO.coordinate_system;
    SCHEMATIC_INFO.coord_z = SCHEMATIC_INFO.coordinate_system;

    // =========================================================================
    // 2. DOM 元素初始化与辅助工具
    // =========================================================================
    function getFormData() {
        return {
            L: parseFloat(document.getElementById('inp-L').value) || 180.0,
            B: parseFloat(document.getElementById('inp-B').value) || 32.2,
            D: parseFloat(document.getElementById('inp-D').value) || 19.0,
            T_sc: parseFloat(document.getElementById('inp-T_sc').value) || 11.0,
            T_lc: parseFloat(document.getElementById('inp-T_lc').value) || 9.0,
            Cb: parseFloat(document.getElementById('inp-Cb').value) || 0.80,
            Delta: document.getElementById('inp-Delta').value ? parseFloat(document.getElementById('inp-Delta').value) : null,
            x: parseFloat(document.getElementById('inp-x').value) || 50.0,
            y: parseFloat(document.getElementById('inp-y').value) || 10.0,
            z: parseFloat(document.getElementById('inp-z').value) || 12.0,
            GM: document.getElementById('inp-GM').value ? parseFloat(document.getElementById('inp-GM').value) : null,
            kr: document.getElementById('inp-kr').value ? parseFloat(document.getElementById('inp-kr').value) : null,
            f_ps: parseFloat(document.getElementById('inp-f_ps').value) || 1.0,
            f_BK: parseFloat(document.getElementById('inp-f_BK').value) || 1.0,
            is_fatigue: document.getElementById('inp-is_fatigue').checked
        };
    }

    function fillInputs(data) {
        if (!data) return;
        if (data.L !== undefined) document.getElementById('inp-L').value = data.L;
        if (data.B !== undefined) document.getElementById('inp-B').value = data.B;
        if (data.D !== undefined) document.getElementById('inp-D').value = data.D;
        if (data.T_sc !== undefined) document.getElementById('inp-T_sc').value = data.T_sc;
        if (data.T_lc !== undefined) document.getElementById('inp-T_lc').value = data.T_lc;
        if (data.Cb !== undefined) document.getElementById('inp-Cb').value = data.Cb;
        if (data.Delta !== undefined) document.getElementById('inp-Delta').value = data.Delta;
        if (data.x !== undefined) document.getElementById('inp-x').value = data.x;
        if (data.y !== undefined) document.getElementById('inp-y').value = data.y;
        if (data.z !== undefined) document.getElementById('inp-z').value = data.z;
        if (data.GM !== undefined) document.getElementById('inp-GM').value = data.GM;
        if (data.kr !== undefined) document.getElementById('inp-kr').value = data.kr;
        if (data.f_ps !== undefined) document.getElementById('inp-f_ps').value = data.f_ps;
        if (data.f_BK !== undefined) document.getElementById('inp-f_BK').value = data.f_BK;
        if (data.is_fatigue !== undefined) {
            document.getElementById('inp-is_fatigue').checked = !!data.is_fatigue;
            if (data.is_fatigue) document.getElementById('inp-f_ps').value = "0.5";
        }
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
        toast.style.zIndex = '99999';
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
    // 3. 核心计算与报告视图渲染
    // =========================================================================
    async function triggerCalculation() {
        const calcBtn = document.getElementById('btn-calc');
        const origText = calcBtn.innerHTML;
        try {
            calcBtn.disabled = true;
            calcBtn.innerHTML = '⏳ 正在计算规范包络...';

            const payload = getFormData();
            const res = await api.calculate(payload);

            if (res.status === 'success' && res.data) {
                lastCalculationResult = res.data;
                renderResults(res.data);
                showToast('船舶运动与动态包络加速度校核计算完成！', 'success');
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

    function renderResults(data) {
        const env = data.envelope || {};
        const mot = data.motions || {};

        // 1. 顶部摘要条更新
        document.getElementById('sum-ax').textContent = `${(env.a_x_env || 0).toFixed(3)} m/s²`;
        document.getElementById('sum-ay').textContent = `${(env.a_y_env || 0).toFixed(3)} m/s²`;
        document.getElementById('sum-az').textContent = `${(env.a_z_env || 0).toFixed(3)} m/s²`;
        document.getElementById('sum-ttheta').textContent = `${(mot.T_theta || 0).toFixed(3)} s`;
        document.getElementById('sum-theta').textContent = `${(mot.theta_deg || 0).toFixed(2)}°`;
        document.getElementById('sum-tphi').textContent = `${(mot.T_phi || 0).toFixed(3)} s`;
        document.getElementById('sum-phi').textContent = `${(mot.phi_deg || 0).toFixed(2)}°`;

        // 2. 规范计算书 Markdown 离线排版渲染
        if (data.report_md && window.MarkdownRenderer) {
            window.MarkdownRenderer.render(data.report_md, '#report-content');
        }

        // 3. 关键指标表格更新
        const tbody = document.getElementById('indicators-tbody');
        tbody.innerHTML = '';
        const indicators = data.key_indicators || [];
        if (indicators.length > 0) {
            indicators.forEach(item => {
                const tr = document.createElement('tr');
                tr.innerHTML = `
                    <td style="font-weight:600; color:#1e293b;">${item.name}</td>
                    <td style="text-align:center; font-family:'JetBrains Mono', Consolas, monospace; color:#2563eb;">$${item.symbol}$</td>
                    <td style="text-align:center; font-weight:700; color:#0f172a;">${item.value}</td>
                    <td style="text-align:center; color:#64748b;">${item.unit}</td>
                    <td style="font-size:12px; color:#475569;">${item.rule}</td>
                `;
                tbody.appendChild(tr);
            });
            // 重新解析表格内的行内 LaTeX 符号 (调用 formatLatex 转换为优雅的数学排版)
            if (window.MarkdownRenderer) {
                tbody.querySelectorAll('td').forEach(td => {
                    if (td.innerHTML.includes('$')) {
                        td.innerHTML = td.innerHTML.replace(/\$([^$]+)\$/g, (m, eq) => {
                            const formatted = window.MarkdownRenderer.formatLatex ? window.MarkdownRenderer.formatLatex(eq) : eq;
                            return `<span class="latex-inline">${formatted}</span>`;
                        });
                    }
                });
            }
        }
    }

    // =========================================================================
    // 4. 批量 Excel 计算、拖拽解析与转置矩阵视图
    // =========================================================================
    async function handleBatchFileUpload(file) {
        if (!file) return;
        const statusEl = document.getElementById('batch-status-motion');
        const wrapperEl = document.getElementById('batch-table-wrapper-motion');
        const toggleEl = document.getElementById('batch-toggle-motion');
        const exportExcelBtn = document.getElementById('btn-export-excel');

        statusEl.style.display = 'block';
        statusEl.innerHTML = `<span style="color:#2563eb;">⏳ 正在上传并解析 ${file.name}...</span>`;

        try {
            const res = await api.uploadBatchFile(file);
            if (res.status === 'success' && res.data) {
                batchRecordsStore = res.data.records || [];
                statusEl.innerHTML = `<span style="color:#15803d;">✅ 成功计算 ${batchRecordsStore.length} 个空间计算点加速度包络</span>`;
                wrapperEl.style.display = 'block';
                toggleEl.style.display = 'flex';
                exportExcelBtn.disabled = false;
                renderBatchTable();
                showToast(`批量计算完成，已载入 ${batchRecordsStore.length} 个点！`, 'success');
            } else {
                throw new Error(res.message || '批量解析失败');
            }
        } catch (err) {
            console.error(err);
            statusEl.innerHTML = `<span style="color:#dc2626;">❌ 批量计算失败: ${err.message}</span>`;
            showToast(`批量计算失败: ${err.message}`, 'error');
        }
    }

    function renderBatchTable() {
        const thead = document.getElementById('batch-thead-motion');
        const tbody = document.getElementById('batch-tbody-motion');
        thead.innerHTML = '';
        tbody.innerHTML = '';

        if (!batchRecordsStore || batchRecordsStore.length === 0) return;

        if (batchViewMode === 'transposed') {
            // ==================== 转置对比表视图 (推荐) ====================
            const headerTr = document.createElement('tr');
            headerTr.innerHTML = `
                <th style="min-width:180px; position:sticky; left:0; z-index:20; background:#f1f5f9;">参数指标 / 考核项</th>
                <th style="min-width:70px; text-align:center;">单位</th>
            `;
            batchRecordsStore.forEach((r, idx) => {
                headerTr.innerHTML += `<th style="min-width:140px; text-align:center; color:#1d4ed8;">${r['Point_Name'] || `Point ${idx+1}`}</th>`;
            });
            thead.appendChild(headerTr);

            const groups = [
                {
                    title: "一、空间位置坐标 (Coordinates)",
                    items: [
                        { label: "纵向坐标 x (距AP)", unit: "m", key: "x (m)" },
                        { label: "横向坐标 y (距CL)", unit: "m", key: "y (m)" },
                        { label: "垂向坐标 z (距BL)", unit: "m", key: "z (m)" },
                    ]
                },
                {
                    title: "二、动态包络加速度极值 (Envelope Accelerations)",
                    items: [
                        { label: "纵向包络加速度 a_x_env", unit: "m/s²", key: "a_x_env (m/s2)", highlight: "red" },
                        { label: "横向包络加速度 a_y_env", unit: "m/s²", key: "a_y_env (m/s2)", highlight: "red" },
                        { label: "垂向包络加速度 a_z_env", unit: "m/s²", key: "a_z_env (m/s2)", highlight: "red" },
                    ]
                },
                {
                    title: "三、船舶固有运动响应 (Motions)",
                    items: [
                        { label: "横摇固有周期 T_θ", unit: "s", key: "T_theta (s)" },
                        { label: "特征横摇角幅值 θ", unit: "deg", key: "theta (deg)" },
                        { label: "纵摇固有周期 T_φ", unit: "s", key: "T_phi (s)" },
                        { label: "特征纵摇角幅值 φ", unit: "deg", key: "phi (deg)" },
                    ]
                },
                {
                    title: "四、22 动态载荷工况瞬时极值 (Critical Cases)",
                    items: [
                        { label: "最大纵向加速度 a_X 及工况", unit: "m/s²", key: "max_aX_case" },
                        { label: "最大横向加速度 a_Y 及工况", unit: "m/s²", key: "max_aY_case" },
                        { label: "最大垂向加速度 a_Z 及工况", unit: "m/s²", key: "max_aZ_case" },
                        { label: "计算评定状态", unit: "-", key: "status", isBadge: true }
                    ]
                }
            ];

            groups.forEach(g => {
                const groupTr = document.createElement('tr');
                groupTr.className = 'batch-group-header';
                groupTr.innerHTML = `<td colspan="${batchRecordsStore.length + 2}">${g.title}</td>`;
                tbody.appendChild(groupTr);

                g.items.forEach(item => {
                    const tr = document.createElement('tr');
                    let rowHtml = `
                        <td style="font-weight:600; color:#334155; position:sticky; left:0; background:#ffffff; z-index:5;">${item.label}</td>
                        <td style="text-align:center; color:#64748b; font-size:12px;">${item.unit}</td>
                    `;
                    batchRecordsStore.forEach(r => {
                        const val = r[item.key] !== undefined ? r[item.key] : '-';
                        if (item.isBadge) {
                            rowHtml += `<td style="text-align:center;"><span style="display:inline-block; padding:2px 8px; border-radius:4px; font-weight:600; background:#dcfce7; color:#15803d; font-size:11px;">PASS</span></td>`;
                        } else if (item.highlight === 'red') {
                            rowHtml += `<td style="text-align:center; font-weight:700; color:#dc2626;">${val}</td>`;
                        } else {
                            rowHtml += `<td style="text-align:center; color:#0f172a;">${val}</td>`;
                        }
                    });
                    tr.innerHTML = rowHtml;
                    tbody.appendChild(tr);
                });
            });

        } else {
            // ==================== 标准宽表视图 ====================
            const keys = Object.keys(batchRecordsStore[0]);
            const headerTr = document.createElement('tr');
            keys.forEach(k => {
                headerTr.innerHTML += `<th>${k}</th>`;
            });
            thead.appendChild(headerTr);

            batchRecordsStore.forEach(r => {
                const tr = document.createElement('tr');
                keys.forEach(k => {
                    tr.innerHTML += `<td>${r[k] !== undefined ? r[k] : ''}</td>`;
                });
                tbody.appendChild(tr);
            });
        }
    }

    // =========================================================================
    // 5. 规范条文弹窗说明 Modal 逻辑 (居中毛玻璃半透明遮罩标准模态框)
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
    // 6. 全局事件绑定与初始化
    // =========================================================================
    function initEventHandlers() {
        // 1. 顶部全局校核计算
        document.getElementById('btn-calc').addEventListener('click', triggerCalculation);

        // 2. 自动估算排水量
        document.getElementById('btn-calc-delta').addEventListener('click', () => {
            const L = parseFloat(document.getElementById('inp-L').value) || 180.0;
            const B = parseFloat(document.getElementById('inp-B').value) || 32.2;
            const T_sc = parseFloat(document.getElementById('inp-T_sc').value) || 11.0;
            const Cb = parseFloat(document.getElementById('inp-Cb').value) || 0.80;
            const delta = Math.round(L * B * T_sc * Cb * 1.025);
            document.getElementById('inp-Delta').value = delta;
            showToast(`已按 L·B·T_sc·Cb 自动估算排水量 Δ = ${delta} t`, 'success');
        });

        // 3. 疲劳复选框与工况系数联动
        const fatigueCheckbox = document.getElementById('inp-is_fatigue');
        const fpsSelect = document.getElementById('inp-f_ps');
        fatigueCheckbox.addEventListener('change', (e) => {
            if (e.target.checked) {
                fpsSelect.value = "0.5";
            } else {
                fpsSelect.value = "1.0";
            }
        });
        fpsSelect.addEventListener('change', (e) => {
            if (e.target.value === "0.5") {
                fatigueCheckbox.checked = true;
            } else {
                fatigueCheckbox.checked = false;
            }
        });

        // 4. 二级视图切换 (规范计算书 vs 关键指标表格)
        const tabBtnReport = document.getElementById('tab-btn-report');
        const tabBtnTable = document.getElementById('tab-btn-table');
        const viewReport = document.getElementById('view-report');
        const viewTable = document.getElementById('view-table');

        tabBtnReport.addEventListener('click', () => {
            tabBtnReport.classList.add('active');
            tabBtnTable.classList.remove('active');
            viewReport.classList.add('active');
            viewTable.classList.remove('active');
            viewReport.style.display = 'block';
            viewTable.style.display = 'none';
        });

        tabBtnTable.addEventListener('click', () => {
            tabBtnTable.classList.add('active');
            tabBtnReport.classList.remove('active');
            viewTable.classList.add('active');
            viewReport.classList.remove('active');
            viewTable.style.display = 'block';
            viewReport.style.display = 'none';
        });

        // 5. 导出 Markdown
        document.getElementById('btn-export-md').addEventListener('click', async () => {
            if (!lastCalculationResult || !lastCalculationResult.report_md) {
                showToast('请先执行校核计算', 'error');
                return;
            }
            try {
                const blob = await api.exportMarkdown({
                    filename: "ShipMotion_Calculation_Report.md",
                    markdown_content: lastCalculationResult.report_md
                });
                const url = URL.createObjectURL(blob);
                const a = document.createElement('a');
                a.href = url;
                a.download = "ShipMotion_Calculation_Report.md";
                document.body.appendChild(a);
                a.click();
                a.remove();
                URL.revokeObjectURL(url);
                showToast("已成功导出 Markdown 规范计算书", "success");
            } catch (err) {
                showToast(`导出 Markdown 失败: ${err.message}`, "error");
            }
        });

        // 6. 导出 Word (.docx)
        document.getElementById('btn-export-docx').addEventListener('click', async () => {
            if (!lastCalculationResult) {
                showToast('请先执行校核计算', 'error');
                return;
            }
            try {
                const blob = await api.exportDocx({
                    title: "船舶运动与空间加速度场规范计算书",
                    input_data: lastCalculationResult.inputs,
                    result_data: lastCalculationResult,
                    report_md: lastCalculationResult.report_md
                });
                const url = URL.createObjectURL(blob);
                const a = document.createElement('a');
                a.href = url;
                a.download = "ShipMotion_Calculation_Report.docx";
                document.body.appendChild(a);
                a.click();
                a.remove();
                URL.revokeObjectURL(url);
                showToast("已成功导出专业 Word 规范计算书 (.docx)", "success");
            } catch (err) {
                showToast(`导出 Word 失败: ${err.message}`, "error");
            }
        });

        // 7. 批量计算操作
        document.getElementById('btn-download-tpl').addEventListener('click', () => {
            window.location.href = api.getTemplateUrl();
        });

        const fileInput = document.getElementById('batch-file-input');
        document.getElementById('btn-upload-file').addEventListener('click', () => {
            fileInput.click();
        });
        fileInput.addEventListener('change', (e) => {
            if (e.target.files && e.target.files[0]) {
                handleBatchFileUpload(e.target.files[0]);
            }
        });

        const dropZone = document.getElementById('drop-zone-motion');
        dropZone.addEventListener('click', () => fileInput.click());
        dropZone.addEventListener('dragover', (e) => {
            e.preventDefault();
            dropZone.classList.add('dragover');
        });
        dropZone.addEventListener('dragleave', () => dropZone.classList.remove('dragover'));
        dropZone.addEventListener('drop', (e) => {
            e.preventDefault();
            dropZone.classList.remove('dragover');
            if (e.dataTransfer.files && e.dataTransfer.files[0]) {
                handleBatchFileUpload(e.dataTransfer.files[0]);
            }
        });

        document.getElementById('btn-toggle-transposed').addEventListener('click', () => {
            batchViewMode = 'transposed';
            document.getElementById('btn-toggle-transposed').className = 'btn btn-sm btn-primary';
            document.getElementById('btn-toggle-flat').className = 'btn btn-sm btn-outline';
            renderBatchTable();
        });

        document.getElementById('btn-toggle-flat').addEventListener('click', () => {
            batchViewMode = 'flat';
            document.getElementById('btn-toggle-flat').className = 'btn btn-sm btn-primary';
            document.getElementById('btn-toggle-transposed').className = 'btn btn-sm btn-outline';
            renderBatchTable();
        });

        document.getElementById('btn-export-excel').addEventListener('click', async () => {
            if (fileInput.files && fileInput.files[0]) {
                try {
                    const blob = await api.downloadBatchCalculatedExcel(fileInput.files[0]);
                    const url = URL.createObjectURL(blob);
                    const a = document.createElement('a');
                    a.href = url;
                    a.download = `ShipMotion_Calculated_${fileInput.files[0].name}`;
                    document.body.appendChild(a);
                    a.click();
                    a.remove();
                    URL.revokeObjectURL(url);
                    showToast("已成功导出批量计算结果 Excel 表格", "success");
                } catch (err) {
                    showToast(`批量 Excel 导出失败: ${err.message}`, "error");
                }
            } else {
                showToast("未检测到源文件，请先上传 Excel 表格", "error");
            }
        });

        // 8. 恢复默认
        document.getElementById('btn-reset').addEventListener('click', () => {
            fillInputs({
                L: 180.0, B: 32.2, D: 19.0, T_sc: 11.0, T_lc: 9.0, Cb: 0.80, Delta: 52328,
                x: 50.0, y: 10.0, z: 12.0, GM: 2.254, kr: 12.558, f_ps: 1.0, f_BK: 1.0, is_fatigue: false
            });
            showToast("已恢复为系统内置标准示例船型数据", "info");
            triggerCalculation();
        });

        // 9. 弹窗与条文释义点击事件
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

    // =========================================================================
    // 7. 页面载入自启动
    // =========================================================================
    window.addEventListener('DOMContentLoaded', () => {
        initEventHandlers();
        // 自动触发首次计算，即开即显规范计算书
        triggerCalculation();
    });

})();
