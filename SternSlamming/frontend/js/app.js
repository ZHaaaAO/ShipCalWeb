/**
 * SternSlamming Frontend Application Logic
 */
(function () {
    let currentTab = 'pressure';
    const lastCalculations = {};
    const batchStore = {
        pressure: { results: [], view: 'transposed' },
        plating: { results: [], view: 'transposed' },
        stiffener: { results: [], view: 'transposed' },
        psm: { results: [], view: 'transposed' }
    };

    const SUBMODULE_NAMES = {
        pressure: 'stern_slamming_pressure',
        plating: 'stern_plating_scantling',
        stiffener: 'stern_stiffener_scantling',
        psm: 'stern_psm_scantling'
    };

    /**
     * DNV 规范多图文释义知识库 (用于各 Tab 的 ? 帮助说明弹窗)
     */
    const SCHEMATIC_INFO = {
        pressure: {
            title: "📖 DNV 规范艉部砰击压力作用区域与几何示意 (DNV Pt.3 Ch.10 Sec.4)",
            img: "images/Figure_stern_slam.png",
            desc: `
                <p style="margin: 0 0 8px 0; font-size: 14px; color: #1e3a8a;"><strong>📖 规范参数释义与边界约束：</strong></p>
                <ul style="margin: 0; padding-left: 20px;">
                    <li><strong>适用船舶范围</strong>：仅适用于船长 <i>L</i> &gt; 150 m 的船舶。若 <i>L</i> ≤ 150 m，规范不强制要求进行艉部砰击校核。</li>
                    <li><strong>纵向影响区域</strong>：0 ≤ <i>X</i> ≤ 0.55<i>L</i>（距艉端 A.E. 距离）。</li>
                    <li><strong>垂向计算距离 <i>h</i><sub>o</sub></strong>：从设计最小压载吃水 <i>T</i><sub>BA</sub> 水线到所考虑外板位置的垂直距离（向下为正）。当吃水过深导致 <i>C</i> ≤ 0 时不发生砰击。</li>
                    <li><strong>外板外飘角 α</strong>：外板切平面与垂线夹角。</li>
                    <li><strong>设计砰击压力公式</strong>：<i>P</i><sub>SS</sub> = <i>C</i><sub>W</sub> · <i>c</i> · (1 + 0.163 · <i>a</i><sub>0</sub>) · (1.25 - 0.25 · <i>a</i><sub>0</sub>) · <i>C</i> (kN/m²)。</li>
                </ul>
            `
        },
        plating: {
            title: "📖 艉部外板厚度校核与长宽比修正系数 ka (DNV Pt.3 Ch.4 Sec.5 [3.1])",
            img: "images/image3.png",
            desc: `
                <p style="margin: 0 0 8px 0; font-size: 14px; color: #1e3a8a;"><strong>📖 规范外板厚度准则：</strong></p>
                <ul style="margin: 0; padding-left: 20px;">
                    <li><strong>净厚度计算公式</strong>：<i>t</i><sub>net</sub> = 0.0158 · <i>k</i><sub>a</sub> · <i>b</i> · √(<i>P</i><sub>SS</sub> / (<i>C</i><sub>d</sub> · <i>R</i><sub>eH</sub>)) (mm)。</li>
                    <li><strong>长宽比修正系数 <i>k</i><sub>a</sub></strong>：<i>k</i><sub>a</sub> = (<i>k</i><sub>a1</sub> - 0.25 · <i>k</i><sub>a2</sub>)²，平板取 <i>k</i><sub>a1</sub> = 1.10，<i>k</i><sub>a2</sub> = min(max(<i>b</i>/<i>a</i>, 0.4), 1.0)。</li>
                    <li><strong>容许应力系数 <i>C</i><sub>d</sub></strong>：艉部砰击冲击极限状态取 <i>C</i><sub>d</sub> = 1.5。</li>
                    <li><strong>最小提供毛厚度</strong>：<i>t</i><sub>gross</sub> = <i>t</i><sub>net</sub> + <i>t</i><sub>corr</sub>。</li>
                </ul>
            `
        },
        stiffener_flange: {
            title: "📖 骨材翼缘面板参数与侧倾屈曲折减 (DNV Pt.3 Ch.3 Sec.3 [1.4.5])",
            img: "images/image6.png",
            desc: `
                <p style="margin: 0 0 8px 0; font-size: 14px; color: #1e3a8a;"><strong>📖 骨材面板与防倾肘板准则：</strong></p>
                <ul style="margin: 0; padding-left: 20px;">
                    <li><strong>型材适用类别</strong>：球扁钢 (Bulb) 与扁钢 (Flat Bar) 无独立翼缘面板；焊接 T 型钢与角钢 (Angle/L) 具有翼缘面板（需输入宽度 <i>b</i><sub>f</sub> 与厚度 <i>t</i><sub>f</sub>）。</li>
                    <li><strong>角钢翼缘非对称投影</strong>：对于角钢或倾斜角，面板形心偏心距离 <i>b</i><sub>f-ctr</sub> = (<i>b</i><sub>f</sub>² - <i>t</i><sub>w</sub>²) / (2 · <i>b</i><sub>f</sub>) 导致抗弯能力折减。</li>
                    <li><strong>防倾肘板折减系数 γ</strong>：设置跨中防倾肘板时取 γ = 1.0（无折减）；未设肘板时依据跨度比计算侧扭屈曲因子 β 并取 γ = (1 + √(3 + 12β)) / 4。</li>
                </ul>
            `
        },
        stiffener_derive: {
            title: "📖 骨材实际有效净塑性剖面抵抗矩 Z_pl 理论推导 (DNV Figure 17)",
            img: "images/image7.png",
            desc: `
                <p style="margin: 0 0 8px 0; font-size: 14px; color: #1e3a8a;"><strong>📖 塑性截面模数理论推导公式：</strong></p>
                <ul style="margin: 0; padding-left: 20px;">
                    <li>当腹板夹角 75° ≤ φ<sub>w</sub> ≤ 90° 时：<br><i>Z</i><sub>pl</sub> = [<i>h</i><sub>w</sub> · <i>t</i><sub>w</sub> · (<i>h</i><sub>w</sub> + <i>t</i><sub>p</sub>) / 2000] + [(2γ - 1) · <i>A</i><sub>f</sub> · (<i>h</i><sub>f-ctr</sub> + <i>t</i><sub>p</sub>/2) / 1000] (cm³)。</li>
                    <li>第一项为腹板与带板有效贡献，第二项为翼缘面板贡献（扁钢此项为 0）。</li>
                    <li>球扁钢自动按 DNV Pt.3 Ch.3 Sec.3 [1.4.1] 规则等效为折算角钢尺寸进行推导。</li>
                </ul>
            `
        },
        psm: {
            title: "📖 艉部主要支撑构件 PSM 尺寸与应力校核 (DNV Pt.3 Ch.4 Sec.5 [3.3])",
            img: "images/image5.png",
            desc: `
                <p style="margin: 0 0 8px 0; font-size: 14px; color: #1e3a8a;"><strong>📖 主要支撑构件校核要求：</strong></p>
                <ul style="margin: 0; padding-left: 20px;">
                    <li><strong>腹板最小厚度</strong>：<i>t</i><sub>w,req</sub> = 1000 · <i>f</i><sub>shr</sub> · <i>P</i><sub>SS</sub> · <i>S</i> · ℓ<sub>shr</sub> / (<i>d</i><sub>shr</sub> · τ<sub>eH</sub>) (mm)。</li>
                    <li><strong>要求塑性截面模数</strong>：<i>Z</i><sub>req</sub> = 1000 · <i>P</i><sub>SS</sub> · <i>S</i> · ℓ<sub>bdg</sub>² / (<i>f</i><sub>bdg</sub> · <i>R</i><sub>eH</sub>) (cm³)。</li>
                    <li><strong>剪力分布与弯矩系数</strong>：跨中弯矩系数一般取 <i>f</i><sub>bdg</sub> = 12.0，剪力系数取 <i>f</i><sub>shr</sub> = 0.50。</li>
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

    // 1. 初始化主选项卡切换
    function initNavTabs() {
        const navItems = document.querySelectorAll('.nav-tab-item');
        navItems.forEach(item => {
            item.addEventListener('click', () => {
                const tab = item.getAttribute('data-tab');
                if (tab === currentTab) return;

                navItems.forEach(n => n.classList.remove('active'));
                item.classList.add('active');

                document.querySelectorAll('.tab-pane').forEach(p => p.classList.remove('active'));
                const activePane = document.getElementById(`tab-${tab}`);
                if (activePane) activePane.classList.add('active');

                currentTab = tab;
                updateHeaderExportState();
            });
        });
    }

    // 2. 初始化子选项卡切换 (规范计算书 vs 关键指标表格)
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

    // 3. 型材选择动态显隐面板尺寸 (仅焊接 T 型钢与角钢展示)
    function initProfileChange() {
        const selProf = document.getElementById('st-profile_type');
        const flangeFrame = document.getElementById('flange-frame-stiffener');
        const grpBf = document.getElementById('st-group-bf');
        const grpTf = document.getElementById('st-group-tf');

        function updateFlange() {
            const val = (selProf ? selProf.value : '').toLowerCase();
            const needsFlange = (val === 't' || val === 'tee' || val === 'angle' || val === 'l' || val.includes('t型') || val.includes('角钢'));
            if (flangeFrame) {
                flangeFrame.style.display = needsFlange ? 'block' : 'none';
            }
            if (grpBf) grpBf.style.display = needsFlange ? 'block' : 'none';
            if (grpTf) grpTf.style.display = needsFlange ? 'block' : 'none';
        }

        if (selProf) {
            selProf.addEventListener('change', updateFlange);
            updateFlange();
        }
    }

    // 4. 材料钢级下拉联动 ReH
    function initMaterialLinkage() {
        const matConfigs = [
            { combo: 'pl-combo-mat', target: 'pl-ReH' },
            { combo: 'st-combo-mat', target: 'st-ReH' },
            { combo: 'psm-combo-mat', target: 'psm-ReH' }
        ];

        matConfigs.forEach(({ combo, target }) => {
            const cElem = document.getElementById(combo);
            const tElem = document.getElementById(target);
            if (!cElem || !tElem) return;

            cElem.addEventListener('change', () => {
                const val = cElem.value;
                if (val !== 'custom') {
                    tElem.value = val;
                }
            });
        });
    }

    // 5. 截面推导按钮 (DNV Pt.3 Ch.3 Sec.3 [1.4.1] & [1.4.5])
    function initDeriveZ() {
        const btn = document.getElementById('st-btn-derive-z');
        if (!btn) return;

        btn.addEventListener('click', async () => {
            try {
                const origText = btn.innerText;
                btn.disabled = true;
                btn.innerText = '⏳ 正在根据 DNV [1.4.5] 推导模数...';

                const pType = document.getElementById('st-profile_type').value;
                const hw = parseFloat(document.getElementById('st-h_w').value) || 200.0;
                const tw = parseFloat(document.getElementById('st-t_wa').value) || 8.0;
                const tp = parseFloat(document.getElementById('st-t_p').value) || 12.0;
                const lbdg = parseFloat(document.getElementById('st-l_bdg').value) || 2.40;
                const phiw = parseFloat(document.getElementById('st-phi_w_deg').value) || 90.0;

                const flangeFrame = document.getElementById('flange-frame-stiffener');
                const isFlangeVisible = flangeFrame && flangeFrame.style.display !== 'none';
                const tripEl = document.getElementById('st-has_tripping_bracket');
                const trip = (isFlangeVisible && tripEl) ? (tripEl.value === 'true') : false;

                let bf = null, tf = null;
                if (isFlangeVisible) {
                    bf = parseFloat(document.getElementById('st-b_f').value) || 100.0;
                    tf = parseFloat(document.getElementById('st-t_f').value) || 10.0;
                }

                const res = await window.api.deriveZ({
                    profile_type: pType,
                    h_w: hw,
                    t_w: tw,
                    t_p: tp,
                    l_bdg: lbdg,
                    b_f: bf,
                    t_f: tf,
                    phi_w_deg: phiw,
                    has_tripping_bracket: trip
                });

                btn.disabled = false;
                btn.innerText = origText;

                const zVal = (res && res.data) ? (res.data.Z_pl_calc ?? res.data.Z_pl) : null;
                if (zVal !== null && zVal !== undefined) {
                    const zActInput = document.getElementById('st-Z_pl_act');
                    zActInput.value = zVal;
                    zActInput.style.transition = 'all 0.3s ease';
                    zActInput.style.backgroundColor = '#ecfdf5';
                    zActInput.style.borderColor = '#10b981';
                    setTimeout(() => {
                        zActInput.style.backgroundColor = '';
                        zActInput.style.borderColor = '';
                    }, 1200);
                    showToast(`✅ 成功推导实际有效净塑性模数 Z_pl = ${zVal} cm³`, 'success', 3000);
                }
            } catch (err) {
                btn.disabled = false;
                btn.innerText = '⚡ 从截面尺寸推导实际有效净塑性模数 Z_pl (DNV Pt.3 Ch.3 Sec.3)';
                showToast(`❌ 截面模数推导失败: ${err.message}`, 'error', 5000);
            }
        });
    }

    // 5.2 PSM 剪切截面积与模数推导 (DNV Pt.3 Ch.3 Sec.7 [1.4.6])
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
            const l1 = parseFloat(document.getElementById('psm-l_1')?.value) || 2.40;
            const l2 = parseFloat(document.getElementById('psm-l_2')?.value) || 2.40;
            const lbdg = parseFloat(document.getElementById('psm-l_bdg')?.value) || 3.60;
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
                    showToast(`✅ 已完成含带板高精度截面推导: Z_off = ${data.Z_off} cm³, Ashr-off = ${data.A_shr_off} cm²`, 'success');
                }
            } catch (e) {
                // 前端高精度公式回退计算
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
                showToast(`✅ 已计算主要支撑构件截面参数: Z = ${zEst} cm³, Ashr = ${ashrEst} cm²`, 'success');
            }

            setTimeout(() => {
                btnEstimate.innerText = '📐 根据腹板及带板尺寸计算推荐剪切面积 A_shr 与模数 Z';
            }, 3500);
        });
    }

    // 6. 载荷同步按钮
    function initLoadSync() {
        const btnSync = document.getElementById('btn-sync-pss');
        if (!btnSync) return;

        btnSync.addEventListener('click', () => {
            const presCalc = lastCalculations['pressure'];
            let pssVal = 200.0;
            if (presCalc && presCalc.result && presCalc.result.P_SS) {
                pssVal = presCalc.result.P_SS;
            } else {
                const rawL = parseFloat(document.getElementById('ss-L').value) || 200.0;
                pssVal = (rawL > 150) ? 200.0 : 150.0;
            }

            const targets = ['pl-P_SS', 'st-P_SS', 'psm-P_SS'];
            targets.forEach(id => {
                const el = document.getElementById(id);
                if (el) el.value = pssVal;
            });

            showToast(`🔄 已成功将 P_SS = ${pssVal} kN/m² 同步至外板、纵骨与 PSM 模块！`, 'success');
        });
    }

    // 7. 规范图示弹窗
    function initHelpModal() {
        const modal = document.getElementById('modal-schematic');
        if (modal) {
            modal.addEventListener('click', (e) => {
                if (e.target === modal) window.closeSchematicModal();
            });
        }
        document.addEventListener('keydown', (e) => {
            if (e.key === 'Escape') window.closeSchematicModal();
        });
        document.querySelectorAll('.btn-help-icon, .btn-open-help').forEach(btn => {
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
                        topic = 'stiffener_flange';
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

    // 8. 收集表单输入
    function getFormValues(tab) {
        if (tab === 'pressure') {
            return {
                L: parseFloat(document.getElementById('ss-L').value) || 200.0,
                Cb: parseFloat(document.getElementById('ss-Cb').value) || 0.80,
                X: parseFloat(document.getElementById('ss-X').value) || 20.0,
                h_o: parseFloat(document.getElementById('ss-h_o').value) || 2.0,
                alpha_deg: parseFloat(document.getElementById('ss-alpha_deg').value) || 40.0,
                T_BA: parseFloat(document.getElementById('ss-T_BA').value) || 6.0
            };
        } else if (tab === 'plating') {
            return {
                P_SS: parseFloat(document.getElementById('pl-P_SS').value) || 200.0,
                b: parseFloat(document.getElementById('pl-b').value) || 600.0,
                a: parseFloat(document.getElementById('pl-a').value) || 2400.0,
                Cd: parseFloat(document.getElementById('pl-Cd').value) || 1.5,
                ReH: parseFloat(document.getElementById('pl-ReH').value) || 235.0,
                t_corr: parseFloat(document.getElementById('pl-t_corr').value) || 1.5,
                t_provided_gross: parseFloat(document.getElementById('pl-t_provided_gross').value) || 12.0
            };
        } else if (tab === 'stiffener') {
            const pType = document.getElementById('st-profile_type').value;
            const zActStr = document.getElementById('st-Z_pl_act').value.trim();
            const zAct = (zActStr && parseFloat(zActStr) > 0) ? parseFloat(zActStr) : null;
            const flangeFrame = document.getElementById('flange-frame-stiffener');
            const isFlangeVisible = flangeFrame && flangeFrame.style.display !== 'none';
            const tripEl = document.getElementById('st-has_tripping_bracket');
            const trip = (isFlangeVisible && tripEl) ? (tripEl.value === 'true') : false;

            return {
                P_SS: parseFloat(document.getElementById('st-P_SS').value) || 200.0,
                profile_type: pType,
                s: parseFloat(document.getElementById('st-s').value) || 0.60,
                l_bdg: parseFloat(document.getElementById('st-l_bdg').value) || 2.40,
                l_shr: parseFloat(document.getElementById('st-l_shr').value) || 2.00,
                d_shr: parseFloat(document.getElementById('st-d_shr').value) || 200.0,
                h_w: parseFloat(document.getElementById('st-h_w').value) || 200.0,
                t_p: parseFloat(document.getElementById('st-t_p').value) || 12.0,
                b_f: isFlangeVisible ? (parseFloat(document.getElementById('st-b_f').value) || 100.0) : null,
                t_f: isFlangeVisible ? (parseFloat(document.getElementById('st-t_f').value) || 10.0) : null,
                phi_w_deg: parseFloat(document.getElementById('st-phi_w_deg').value) || 90.0,
                has_tripping_bracket: trip,
                t_wa: parseFloat(document.getElementById('st-t_wa').value) || 8.0,
                Z_pl_act: zAct,
                ReH: parseFloat(document.getElementById('st-ReH').value) || 235.0,
                t_corr: parseFloat(document.getElementById('st-t_corr').value) || 1.5
            };
        } else if (tab === 'psm') {
            return {
                P_SS: parseFloat(document.getElementById('psm-P_SS').value) || 200.0,
                l_1: parseFloat(document.getElementById('psm-l_1').value) || 2.40,
                l_2: parseFloat(document.getElementById('psm-l_2').value) || 2.40,
                l_bdg: parseFloat(document.getElementById('psm-l_bdg').value) || 3.60,
                l_shr: parseFloat(document.getElementById('psm-l_shr').value) || 3.20,
                b_panel: parseFloat(document.getElementById('psm-b_panel').value) || 800.0,
                f_bdg: parseFloat(document.getElementById('psm-f_bdg').value) || 12.0,
                f_shr: parseFloat(document.getElementById('psm-f_shr').value) || 0.50,
                ReH: parseFloat(document.getElementById('psm-ReH').value) || 235.0,
                t_w_act: parseFloat(document.getElementById('psm-t_w_act').value) || 12.0,
                A_shr_off: parseFloat(document.getElementById('psm-A_shr_off').value) || 50.0,
                Z_off: parseFloat(document.getElementById('psm-Z_off').value) || 2000.0,
                h_w: parseFloat(document.getElementById('psm-h_w')?.value) || 800.0,
                b_f: parseFloat(document.getElementById('psm-b_f')?.value) || 250.0,
                t_f: parseFloat(document.getElementById('psm-t_f')?.value) || 15.0,
                t_p: parseFloat(document.getElementById('psm-t_p')?.value) || 16.0,
                phi_w_deg: parseFloat(document.getElementById('psm-phi_w_deg')?.value) || 90.0
            };
        }
        return {};
    }

    // 9. 单工况计算
    async function executeCalculation() {
        const badge = document.getElementById(`result-summary-${currentTab}`);
        const tableContainer = document.getElementById(`table-container-${currentTab}`);
        const reportContainer = document.getElementById(`report-container-${currentTab}`);
        const btnCalc = document.getElementById('btn-calc');

        if (btnCalc) {
            btnCalc.disabled = true;
            btnCalc.innerText = '⏳ 正在计算中...';
        }

        badge.className = 'result-badge';
        badge.innerText = '⏳ 正在计算中，请稍候...';

        try {
            const payload = getFormValues(currentTab);
            const res = await window.api.calculate(currentTab, payload);
            const data = res.data || {};

            lastCalculations[currentTab] = {
                inputs: payload,
                results: data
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

            if (currentTab === 'stiffener' && data.Z_pl_act && !document.getElementById('st-Z_pl_act').value) {
                document.getElementById('st-Z_pl_act').value = data.Z_pl_act;
            }

            const tabNameMap = {
                pressure: "艉部砰击设计压力",
                plating: "艉部外板厚度校核",
                stiffener: "艉部骨材腹板与模数",
                psm: "艉部主要支撑构件 PSM"
            };
            showToast(`✅ ${tabNameMap[currentTab] || '当前选项卡'} 规范校核计算已完成！`, 'success', 2500);
        } catch (err) {
            badge.className = 'result-badge danger';
            badge.innerText = `❌ 校核计算发生错误: ${err.message}`;
            tableContainer.innerHTML = '';
            if (reportContainer) {
                reportContainer.innerHTML = `<div style="color: #dc2626; padding: 12px;">❌ 计算报告生成失败: ${err.message}</div>`;
            }
            showToast(`❌ 计算失败: ${err.message}`, 'error', 5500);
        } finally {
            if (btnCalc) {
                btnCalc.disabled = false;
                btnCalc.innerText = '⚡ 立即校核计算';
            }
        }
    }

    function renderResultBadge(badge, tab, data) {
        let isPass = true;
        let text = '✅ 校核计算已完成';

        if (tab === 'pressure') {
            const cappedStr = data.is_capped ? ' (已触及规范允许上限削峰)' : '';
            text = `设计艉部砰击压力 P_SS: ${data.P_SS} kN/m²  |  CW: ${data.C_W}  |  a0: ${data.a_0}  |  垂向系数 C: ${data.C}${cappedStr}`;
            badge.className = data.L_applies === false ? 'result-badge warning' : 'result-badge';
        } else if (tab === 'plating') {
            isPass = Boolean(data.is_compliant);
            text = `最小净板厚要求 t_net: ${data.t_net} mm  |  要求毛厚度: ${data.t_gross_req} mm  |  实供净厚: ${data.t_provided_net} mm (裕量比: ${data.ratio})`;
            badge.className = isPass ? 'result-badge' : 'result-badge danger';
            text += isPass ? ' (✅ 合格满足规范要求)' : ' (❌ 板厚不足/不满足要求)';
        } else if (tab === 'stiffener') {
            isPass = (data.t_w_compliant !== false) && (data.Z_compliant !== false);
            text = `要求塑性模数 Z_pl_req: ${data.Z_pl_req} cm³  |  实供模数: ${data.Z_pl_act} cm³ (裕量比: ${data.ratio_Z})  |  腹板净厚 req/act: ${data.t_w_req} / ${data.t_wa} mm`;
            badge.className = isPass ? 'result-badge' : 'result-badge danger';
            text += isPass ? ' (✅ 骨材尺寸与模数全部合格)' : ' (❌ 存在不满足规范项)';
        } else if (tab === 'psm') {
            const strOk = (data.stress_compliant !== false);
            isPass = (data.tw_compliant !== false) && (data.Ashr_compliant !== false) && strOk;
            text = `PSM 载荷 PPSM: ${data.P_PSM} kN/m²  |  腹板厚 req/act: ${data.t_w_min} / ${data.t_w_act} mm  |  剪切面积 req/act: ${data.A_shr_req} / ${data.A_shr_off} cm²  |  应力: σ=${data.sigma_act}, τ=${data.tau_act} N/mm²`;
            badge.className = isPass ? 'result-badge' : 'result-badge danger';
            text += isPass ? ' (✅ PSM 构件尺寸与应力全部合格)' : ' (❌ 构件尺寸或应力超限)';
        }
        badge.innerText = text;
    }

    function renderResultTable(container, tab, data) {
        if (!container) return;
        const keys = Object.keys(data).filter(k => !['report_md', 'notes', 'warnings'].includes(k));
        let html = `
            <table class="batch-table" style="width:100%; border:1px solid #e2e8f0;">
                <thead>
                    <tr>
                        <th style="width: 220px;">规范物理量 / 参数</th>
                        <th style="width: 140px;">计算结果</th>
                        <th>说明与条款</th>
                    </tr>
                </thead>
                <tbody>
        `;
        keys.forEach(k => {
            const v = data[k];
            let vStr = (v !== null && v !== undefined) ? v : '-';
            if (typeof v === 'boolean') vStr = v ? '✅ 是 / 合格' : '❌ 否 / 不满足';
            html += `
                <tr>
                    <td style="font-weight:600; color:#334155;">${k}</td>
                    <td style="font-family:Consolas, monospace; color:#1e293b;">${vStr}</td>
                    <td style="color:#64748b; font-size:12px;">DNV Pt.3 Ch.4 Sec.5</td>
                </tr>
            `;
        });
        html += '</tbody></table>';
        container.innerHTML = html;
    }

    // 10. 导出 Word 与 Markdown 规范报告
    function initExportReports() {
        document.querySelectorAll('.btn-export-docx').forEach(btn => {
            btn.addEventListener('click', async () => {
                const tab = btn.getAttribute('data-tab');
                const calc = lastCalculations[tab];
                if (!calc || !calc.results) {
                    showToast('请先执行“⚡ 立即校核计算”后再导出计算书！', 'warning');
                    return;
                }
                try {
                    showToast('正在生成专业 Word 规范计算书...', 'info');
                    const blob = await window.api.exportWordReport(
                        SUBMODULE_NAMES[tab],
                        calc.inputs,
                        calc.results,
                        `艉部砰击规范计算书_${tab}`
                    );
                    downloadBlob(blob, `艉部砰击规范计算书_${tab}_${formatDate(new Date())}.docx`);
                    showToast('✅ Word 规范计算书已成功导出！', 'success');
                } catch (err) {
                    showToast(`Word 导出失败: ${err.message}`, 'error');
                }
            });
        });

        document.querySelectorAll('.btn-export-md').forEach(btn => {
            btn.addEventListener('click', async () => {
                const tab = btn.getAttribute('data-tab');
                const calc = lastCalculations[tab];
                if (!calc || !calc.results) {
                    showToast('请先执行“⚡ 立即校核计算”后再导出计算书！', 'warning');
                    return;
                }
                try {
                    showToast('正在生成 Markdown 规范计算书...', 'info');
                    const blob = await window.api.exportMarkdownReport(
                        SUBMODULE_NAMES[tab],
                        calc.inputs,
                        calc.results,
                        `艉部砰击规范计算书_${tab}`
                    );
                    downloadBlob(blob, `艉部砰击规范计算书_${tab}_${formatDate(new Date())}.md`);
                    showToast('✅ Markdown 计算书已成功导出！', 'success');
                } catch (err) {
                    showToast(`Markdown 导出失败: ${err.message}`, 'error');
                }
            });
        });
    }

    // 11. 批量计算与 Excel 导入导出
    function initBatchSystem() {
        ['pressure', 'plating', 'stiffener', 'psm'].forEach(tab => {
            const dropZone = document.getElementById(`drop-zone-${tab}`);
            const wrapper = document.getElementById(`batch-table-wrapper-${tab}`);
            const thead = document.getElementById(`batch-thead-${tab}`);
            const tbody = document.getElementById(`batch-tbody-${tab}`);
            const statusDiv = document.getElementById(`batch-status-${tab}`);
            const toggleDiv = document.getElementById(`batch-toggle-${tab}`);

            if (dropZone) {
                dropZone.addEventListener('dragover', (e) => {
                    e.preventDefault();
                    dropZone.classList.add('dragover');
                });
                dropZone.addEventListener('dragleave', () => dropZone.classList.remove('dragover'));
                dropZone.addEventListener('drop', (e) => {
                    e.preventDefault();
                    dropZone.classList.remove('dragover');
                    if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
                        handleFileUpload(e.dataTransfer.files[0], tab);
                    }
                });
                dropZone.addEventListener('click', () => {
                    const fileInput = document.getElementById('batch-file-input');
                    fileInput.value = '';
                    fileInput.onchange = (e) => {
                        if (e.target.files && e.target.files.length > 0) {
                            handleFileUpload(e.target.files[0], tab);
                        }
                    };
                    fileInput.click();
                });
            }

            if (toggleDiv) {
                const btnTrans = toggleDiv.querySelector('.btn-toggle-transposed');
                const btnFlat = toggleDiv.querySelector('.btn-toggle-flat');
                if (btnTrans && btnFlat) {
                    btnTrans.addEventListener('click', () => {
                        batchStore[tab].view = 'transposed';
                        btnTrans.className = 'btn btn-sm btn-primary btn-toggle-transposed';
                        btnFlat.className = 'btn btn-sm btn-outline btn-toggle-flat';
                        renderBatchTable(tab);
                    });
                    btnFlat.addEventListener('click', () => {
                        batchStore[tab].view = 'flat';
                        btnFlat.className = 'btn btn-sm btn-primary btn-toggle-flat';
                        btnTrans.className = 'btn btn-sm btn-outline btn-toggle-transposed';
                        renderBatchTable(tab);
                    });
                }
            }
        });

        const btnExportExcel = document.getElementById('btn-export-excel');
        if (btnExportExcel) {
            btnExportExcel.addEventListener('click', async () => {
                const results = batchStore[currentTab].results;
                if (!results || results.length === 0) {
                    showToast('当前子模块无批量计算结果可导出！', 'warning');
                    return;
                }
                try {
                    const blob = await window.api.exportBatchResults(SUBMODULE_NAMES[currentTab], results);
                    downloadBlob(blob, `艉部砰击批量校核结果_${currentTab}_${formatDate(new Date())}.xlsx`);
                    showToast('✅ 批量 Excel 计算书导出成功！', 'success');
                } catch (err) {
                    showToast(`导出失败: ${err.message}`, 'error');
                }
            });
        }

        const btnDownloadTpl = document.getElementById('btn-download-tpl');
        if (btnDownloadTpl) {
            btnDownloadTpl.addEventListener('click', () => {
                const url = window.api.getTemplateUrl(SUBMODULE_NAMES[currentTab]);
                window.location.href = url;
            });
        }
    }

    async function handleFileUpload(file, tab) {
        const statusDiv = document.getElementById(`batch-status-${tab}`);
        statusDiv.style.display = 'block';
        statusDiv.style.color = '#2563eb';
        statusDiv.innerText = `⏳ 正在解析并计算 ${file.name}，请稍候...`;

        try {
            const res = await window.api.uploadBatchFile(file, SUBMODULE_NAMES[tab]);
            const results = Array.isArray(res?.data) ? res.data : (res?.data?.results || res?.results || []);
            if (results && results.length > 0) {
                batchStore[tab].results = results;
                statusDiv.style.color = '#15803d';
                statusDiv.innerText = `✅ 批量校核完成！共计算 ${results.length} 行工况`;
                renderBatchTable(tab);
                updateHeaderExportState();
                showToast(`批量计算成功，共处理 ${results.length} 个工况！`, 'success');
            } else {
                statusDiv.style.color = '#b91c1c';
                statusDiv.innerText = `⚠️ 文件中未读取到有效的计算工况数据`;
                showToast(`未读取到有效工况数据`, 'warning');
            }
        } catch (err) {
            statusDiv.style.color = '#b91c1c';
            statusDiv.innerText = `❌ 批量校核失败: ${err.message}`;
            showToast(`批量计算失败: ${err.message}`, 'error');
        }
    }

    function renderBatchTable(tab) {
        const store = batchStore[tab];
        const results = store.results;
        const wrapper = document.getElementById(`batch-table-wrapper-${tab}`);
        const thead = document.getElementById(`batch-thead-${tab}`);
        const tbody = document.getElementById(`batch-tbody-${tab}`);
        const toggleDiv = document.getElementById(`batch-toggle-${tab}`);

        if (!results || results.length === 0) {
            wrapper.style.display = 'none';
            toggleDiv.style.display = 'none';
            return;
        }

        wrapper.style.display = 'block';
        toggleDiv.style.display = 'flex';

        if (store.view === 'transposed') {
            renderTransposedBatchTable(thead, tbody, results);
        } else {
            renderFlatBatchTable(thead, tbody, results);
        }
    }

    function renderTransposedBatchTable(thead, tbody, results) {
        const allKeys = [];
        results.forEach(r => {
            Object.keys(r).forEach(k => {
                if (!allKeys.includes(k) && !k.startsWith('_batch_')) {
                    allKeys.push(k);
                }
            });
        });

        let thHtml = '<tr><th style="min-width: 180px; position: sticky; left: 0; background: #f8fafc; z-index: 11;">物理量 / 参数项</th>';
        results.forEach((r, idx) => {
            const status = r._batch_status || 'SUCCESS';
            const isOk = status === 'SUCCESS';
            thHtml += `<th style="text-align: center; min-width: 140px;">工况 #${idx + 1} <span class="status-badge ${isOk ? 'status-success' : 'status-error'}">${isOk ? '合格' : '失败'}</span></th>`;
        });
        thHtml += '</tr>';
        thead.innerHTML = thHtml;

        let tbHtml = '';
        allKeys.forEach(k => {
            const isRes = k.startsWith('res_');
            tbHtml += `<tr><td style="font-weight: 600; color: ${isRes ? '#1e3a8a' : '#334155'}; position: sticky; left: 0; background: #ffffff; z-index: 5;">${k}</td>`;
            results.forEach(r => {
                const val = r[k] !== undefined ? r[k] : '-';
                let valStr = String(val);
                if (typeof val === 'number') valStr = val.toFixed(2);
                tbHtml += `<td style="font-family: Consolas, monospace; text-align: center;">${valStr}</td>`;
            });
            tbHtml += '</tr>';
        });
        tbody.innerHTML = tbHtml;
    }

    function renderFlatBatchTable(thead, tbody, results) {
        const allKeys = [];
        results.forEach(r => {
            Object.keys(r).forEach(k => {
                if (!allKeys.includes(k)) allKeys.push(k);
            });
        });

        let thHtml = '<tr>';
        allKeys.forEach(k => {
            thHtml += `<th>${k}</th>`;
        });
        thHtml += '</tr>';
        thead.innerHTML = thHtml;

        let tbHtml = '';
        results.forEach(r => {
            tbHtml += '<tr>';
            allKeys.forEach(k => {
                const val = r[k] !== undefined ? r[k] : '-';
                tbHtml += `<td>${val}</td>`;
            });
            tbHtml += '</tr>';
        });
        tbody.innerHTML = tbHtml;
    }

    function updateHeaderExportState() {
        const btn = document.getElementById('btn-export-excel');
        if (btn) {
            const hasData = batchStore[currentTab].results && batchStore[currentTab].results.length > 0;
            btn.disabled = !hasData;
        }
    }

    // 辅助函数
    function showToast(msg, type = 'info') {
        const old = document.querySelector('.toast-notice');
        if (old) old.remove();

        const toast = document.createElement('div');
        toast.className = `toast-notice toast-${type}`;
        toast.style.cssText = `
            position: fixed;
            bottom: 24px;
            right: 24px;
            padding: 12px 20px;
            border-radius: 6px;
            font-size: 13.5px;
            font-weight: 600;
            z-index: 10000;
            box-shadow: 0 4px 12px rgba(0,0,0,0.15);
            animation: fadeIn 0.3s ease;
            color: #ffffff;
            background: ${type === 'success' ? '#15803d' : type === 'error' ? '#b91c1c' : type === 'warning' ? '#d97706' : '#2563eb'};
        `;
        toast.innerText = msg;
        document.body.appendChild(toast);
        setTimeout(() => toast.remove(), 3500);
    }

    function downloadBlob(blob, filename) {
        const url = window.URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = filename;
        document.body.appendChild(a);
        a.click();
        a.remove();
        window.URL.revokeObjectURL(url);
    }

    function formatDate(d) {
        const pad = n => String(n).padStart(2, '0');
        return `${d.getFullYear()}${pad(d.getMonth() + 1)}${pad(d.getDate())}_${pad(d.getHours())}${pad(d.getMinutes())}`;
    }

    function initApp() {
        // 绑定顶部立即计算按钮
        const btnCalc = document.getElementById('btn-calc');
        if (btnCalc) {
            btnCalc.addEventListener('click', executeCalculation);
        }

        // 启动各项初始化
        initNavTabs();
        initSubTabs();
        initProfileChange();
        initMaterialLinkage();
        initDeriveZ();
        initPsmDeriveAshr();
        initLoadSync();
        initHelpModal();
        initExportReports();
        initBatchSystem();
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', initApp);
    } else {
        initApp();
    }
})();
