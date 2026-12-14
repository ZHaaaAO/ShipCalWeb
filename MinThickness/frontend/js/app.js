/**
 * MinThickness Application Logic & UI Controller
 * DNV-RU-SHIP Pt.3 Ch.6 & Pt.3 Ch.8 Sec.2
 */
(function () {
    let currentTab = 'plating';
    let lastResults = {};
    let lastInputs = {};
    let batchResults = {};
    let globalOverviewData = null;

    // =========================================================================
    // 1. 初始化 DOM 与事件绑定
    // =========================================================================
    document.addEventListener('DOMContentLoaded', () => {
        initTabs();
        initGlobalSync();
        initFormDynamicControls();
        initOverviewToggles();
        initBatchDropZones();
        initReportSubTabs();
        initActionButtons();

        // 默认加载一次全船规范对照总览表并执行默认计算
        refreshGlobalOverviewTables();
        executeCalculation('plating');
    });

    // =========================================================================
    // 2. 选项卡切换控制
    // =========================================================================
    function initTabs() {
        const tabButtons = document.querySelectorAll('.nav-tab-item');
        tabButtons.forEach(btn => {
            btn.addEventListener('click', () => {
                const targetTab = btn.getAttribute('data-tab');
                if (targetTab === currentTab) return;

                tabButtons.forEach(b => b.classList.remove('active'));
                btn.classList.add('active');

                document.querySelectorAll('.tab-pane').forEach(pane => pane.classList.remove('active'));
                const activePane = document.getElementById(`tab-${targetTab}`);
                if (activePane) activePane.classList.add('active');

                currentTab = targetTab;

                // 若该模块尚未计算，自动触发一次默认计算
                if (!lastResults[currentTab]) {
                    executeCalculation(currentTab);
                }
            });
        });
    }

    // =========================================================================
    // 3. 母型船主尺度全局参数同步
    // =========================================================================
    
    /**
     * 安全赋值 Select 元素并触发联动（通过数值比较匹配 option，解决 355 vs 355.0 导致空白的问题）
     */
    function setSelectValueSafely(selectEl, targetVal) {
        if (!selectEl) return;
        const targetNum = parseFloat(targetVal);
        let matched = false;
        for (let i = 0; i < selectEl.options.length; i++) {
            const optVal = parseFloat(selectEl.options[i].value);
            if (!isNaN(targetNum) && !isNaN(optVal) && Math.abs(targetNum - optVal) < 1e-3) {
                selectEl.selectedIndex = i;
                matched = true;
                break;
            }
        }
        if (!matched) {
            selectEl.value = String(targetVal);
        }
        selectEl.dispatchEvent(new Event('change'));
    }

    function initGlobalSync() {
        const btnSync = document.getElementById('btn-sync-global');
        if (!btnSync) return;

        btnSync.addEventListener('click', () => {
            const L = parseFloat(document.getElementById('global-L').value) || 200.0;
            const ReH = parseFloat(document.getElementById('global-ReH').value) || 355.0;
            const tc = parseFloat(document.getElementById('global-tc').value) || 1.5;

            // 同步至 Tab 1 (Plating)
            const plL = document.getElementById('pl-L');
            const plReH = document.getElementById('pl-ReH');
            const plTc = document.getElementById('pl-tc');
            if (plL) plL.value = L;
            if (plReH) setSelectValueSafely(plReH, ReH);
            if (plTc) plTc.value = tc;

            // 同步至 Tab 2 (PSM)
            const psmL = document.getElementById('psm-L');
            const psmReH = document.getElementById('psm-ReH');
            const psmTc = document.getElementById('psm-tc');
            if (psmL) psmL.value = L;
            if (psmReH) setSelectValueSafely(psmReH, ReH);
            if (psmTc) psmTc.value = tc;

            // 同步至 Tab 3 (Stiffener)
            const stL = document.getElementById('st-L');
            const stReH = document.getElementById('st-ReH');
            const stTc = document.getElementById('st-tc');
            if (stL) stL.value = L;
            if (stReH) setSelectValueSafely(stReH, ReH);
            if (stTc) stTc.value = tc;

            // 同步至 Tab 4 (PSM Web)
            const webReH = document.getElementById('web-ReH');
            if (webReH) setSelectValueSafely(webReH, ReH);

            // 重新刷新全船规范总览表
            refreshGlobalOverviewTables();

            // 自动重新计算当前模块
            executeCalculation(currentTab);

            showToast('母型船主尺度已成功一键同步至各个子模块！');
        });
    }

    // =========================================================================
    // 4. 表单动态联动控制
    // =========================================================================
    function initFormDynamicControls() {
        // --- Tab 2 (PSM) 联动 ---
        const psmCheckBuckling = document.getElementById('psm-check_buckling');
        const psmBucklingInputs = document.getElementById('psm-buckling-inputs');
        if (psmCheckBuckling && psmBucklingInputs) {
            psmCheckBuckling.addEventListener('change', () => {
                psmBucklingInputs.style.display = psmCheckBuckling.checked ? 'block' : 'none';
            });
        }

        const psmPtype = document.getElementById('psm-ptype');
        const grpPsmBf = document.getElementById('group-psm-bf');
        const grpPsmTf = document.getElementById('group-psm-tf');
        const grpPsmCf = document.getElementById('group-psm-cf');
        if (psmPtype) {
            psmPtype.addEventListener('change', () => {
                const val = psmPtype.value;
                const isFlanged = val.includes('Angle') || val.includes('T-bars');
                if (grpPsmBf) grpPsmBf.style.display = isFlanged ? 'block' : 'none';
                if (grpPsmTf) grpPsmTf.style.display = isFlanged ? 'block' : 'none';
                if (grpPsmCf) grpPsmCf.style.display = isFlanged ? 'block' : 'none';
            });
        }

        // --- Tab 3 (Stiffener) 联动 ---
        const stCheckBuckling = document.getElementById('st-check_buckling');
        const stBucklingInputs = document.getElementById('st-buckling-inputs');
        if (stCheckBuckling && stBucklingInputs) {
            stCheckBuckling.addEventListener('change', () => {
                stBucklingInputs.style.display = stCheckBuckling.checked ? 'block' : 'none';
            });
        }

        const stPtype = document.getElementById('st-ptype');
        const grpStBf = document.getElementById('group-st-bf');
        const grpStTf = document.getElementById('group-st-tf');
        const grpStCf = document.getElementById('group-st-cf');
        const grpStCw = document.getElementById('group-st-cw');
        if (stPtype) {
            stPtype.addEventListener('change', () => {
                const val = stPtype.value;
                if (val.includes('Flat')) {
                    if (grpStBf) grpStBf.style.display = 'none';
                    if (grpStTf) grpStTf.style.display = 'none';
                    if (grpStCf) grpStCf.style.display = 'none';
                    if (grpStCw) grpStCw.style.display = 'block';
                } else if (val.includes('Bulb')) {
                    if (grpStBf) grpStBf.style.display = 'none';
                    if (grpStTf) grpStTf.style.display = 'none';
                    if (grpStCf) grpStCf.style.display = 'none';
                    if (grpStCw) grpStCw.style.display = 'none';
                } else {
                    if (grpStBf) grpStBf.style.display = 'block';
                    if (grpStTf) grpStTf.style.display = 'block';
                    if (grpStCf) grpStCf.style.display = 'block';
                    if (grpStCw) grpStCw.style.display = 'none';
                }
            });
        }

        // --- Tab 4 (PSM Web) 联动 ---
        const webIterPtype = document.getElementById('web-iter_ptype');
        const grpWebIterCf = document.getElementById('group-web-iter_cf');
        const grpWebIterCw = document.getElementById('group-web-iter_cw');
        const grpWebManualBf = document.getElementById('group-web-manual_bf');
        const grpWebManualTf = document.getElementById('group-web-manual_tf');

        function updateWebProfileInputs() {
            if (!webIterPtype) return;
            const val = webIterPtype.value;
            if (val.includes('Welded T')) {
                if (grpWebIterCf) grpWebIterCf.style.display = 'block';
                if (grpWebIterCw) grpWebIterCw.style.display = 'none';
                if (grpWebManualBf) grpWebManualBf.style.display = 'block';
                if (grpWebManualTf) grpWebManualTf.style.display = 'block';
            } else if (val.includes('Flat')) {
                if (grpWebIterCf) grpWebIterCf.style.display = 'none';
                if (grpWebIterCw) grpWebIterCw.style.display = 'block';
                if (grpWebManualBf) grpWebManualBf.style.display = 'none';
                if (grpWebManualTf) grpWebManualTf.style.display = 'none';
            } else {
                if (grpWebIterCf) grpWebIterCf.style.display = 'none';
                if (grpWebIterCw) grpWebIterCw.style.display = 'none';
                if (grpWebManualBf) grpWebManualBf.style.display = 'none';
                if (grpWebManualTf) grpWebManualTf.style.display = 'none';
            }
        }
        if (webIterPtype) webIterPtype.addEventListener('change', updateWebProfileInputs);

        const webManualCheck = document.getElementById('web-manual_check');
        const webManualContainer = document.getElementById('web-manual-container');
        if (webManualCheck && webManualContainer) {
            webManualCheck.addEventListener('change', () => {
                webManualContainer.style.display = webManualCheck.checked ? 'block' : 'none';
            });
        }

        // --- Tab 5 (Section Properties) 联动 ---
        const secPtype = document.getElementById('sec-ptype');
        const grpSecHpBhw = document.getElementById('group-sec-hp_bhw');
        const grpSecHpBtw = document.getElementById('group-sec-hp_btw');
        const grpSecHw = document.getElementById('group-sec-hw');
        const grpSecTw = document.getElementById('group-sec-tw');
        const grpSecBf = document.getElementById('group-sec-bf');
        const grpSecTf = document.getElementById('group-sec-tf');

        function updateSecProfileInputs() {
            if (!secPtype) return;
            const val = secPtype.value;
            if (val.includes('HP Bulb') || val.includes('球扁钢')) {
                if (grpSecHpBhw) grpSecHpBhw.style.display = 'block';
                if (grpSecHpBtw) grpSecHpBtw.style.display = 'block';
                if (grpSecHw) grpSecHw.style.display = 'none';
                if (grpSecTw) grpSecTw.style.display = 'none';
                if (grpSecBf) grpSecBf.style.display = 'none';
                if (grpSecTf) grpSecTf.style.display = 'none';
            } else if (val.includes('Flat') || val.includes('扁钢')) {
                if (grpSecHpBhw) grpSecHpBhw.style.display = 'none';
                if (grpSecHpBtw) grpSecHpBtw.style.display = 'none';
                if (grpSecHw) grpSecHw.style.display = 'block';
                if (grpSecTw) grpSecTw.style.display = 'block';
                if (grpSecBf) grpSecBf.style.display = 'none';
                if (grpSecTf) grpSecTf.style.display = 'none';
            } else {
                // Welded T or Angle
                if (grpSecHpBhw) grpSecHpBhw.style.display = 'none';
                if (grpSecHpBtw) grpSecHpBtw.style.display = 'none';
                if (grpSecHw) grpSecHw.style.display = 'block';
                if (grpSecTw) grpSecTw.style.display = 'block';
                if (grpSecBf) grpSecBf.style.display = 'block';
                if (grpSecTf) grpSecTf.style.display = 'block';
            }
        }
        if (secPtype) secPtype.addEventListener('change', updateSecProfileInputs);
    }

    // =========================================================================
    // 5. 规范对照总览表折叠与一键填入
    // =========================================================================
    function initOverviewToggles() {
        const bindToggle = (headerId, bodyId, textId) => {
            const header = document.getElementById(headerId);
            const body = document.getElementById(bodyId);
            const text = document.getElementById(textId);
            if (!header || !body || !text) return;
            header.addEventListener('click', () => {
                const isHidden = body.style.display === 'none';
                body.style.display = isHidden ? 'block' : 'none';
                text.textContent = isHidden ? '[收起 ▲]' : '[展开 ▼]';
            });
        };

        bindToggle('header-plating-overview', 'body-plating-overview', 'plating-overview-toggle');
        bindToggle('header-psm-overview', 'body-psm-overview', 'psm-overview-toggle');
        bindToggle('header-stiff-overview', 'body-stiff-overview', 'stiff-overview-toggle');
    }

    async function refreshGlobalOverviewTables() {
        const L = parseFloat(document.getElementById('global-L').value) || 200.0;
        const ReH = parseFloat(document.getElementById('global-ReH').value) || 355.0;
        const k = ReH <= 235 ? 1.0 : (ReH <= 315 ? 0.78 : (ReH <= 355 ? 0.72 : (ReH <= 390 ? 0.68 : 0.62)));

        try {
            const res = await window.MinThicknessApi.getGlobalTables(L, k, ReH);
            if (res && res.data) {
                globalOverviewData = res.data;
                renderPlatingOverview(res.data.plating_table);
                renderPsmOverview(res.data.psm_table);
                renderStiffOverview(res.data.stiffener_table);
            }
        } catch (e) {
            console.error('获取全船总览表失败:', e);
        }
    }

    function renderPlatingOverview(rows) {
        const tbody = document.getElementById('tbody-plating-overview');
        if (!tbody || !rows) return;
        tbody.innerHTML = rows.map(r => `
            <tr>
                <td>${r.id}</td>
                <td><span class="badge-subtle">${r.element}</span></td>
                <td>${r.location}</td>
                <td style="text-align:center;">${r.a.toFixed(2)}</td>
                <td style="text-align:center;">${r.b.toFixed(3)}</td>
                <td style="text-align:center; font-weight:700; color:#1e40af;">${r.t_net.toFixed(2)}</td>
                <td style="text-align:center; font-weight:600;">${r.t_gr.toFixed(1)}</td>
                <td style="text-align:center;">
                    <button class="btn-use-row" data-loc="${r.location}">填入校核</button>
                </td>
            </tr>
        `).join('');

        tbody.querySelectorAll('.btn-use-row').forEach(btn => {
            btn.addEventListener('click', (e) => {
                e.stopPropagation();
                const loc = btn.getAttribute('data-loc');
                const sel = document.getElementById('pl-location');
                if (sel) {
                    sel.value = loc;
                    executeCalculation('plating');
                    showToast(`已选择板格构件位置: ${loc}`);
                }
            });
        });
    }

    function renderPsmOverview(rows) {
        const tbody = document.getElementById('tbody-psm-overview');
        if (!tbody || !rows) return;
        tbody.innerHTML = rows.map(r => `
            <tr>
                <td>${r.id}</td>
                <td>${r.element}</td>
                <td style="text-align:center;">${r.a.toFixed(2)}</td>
                <td style="text-align:center;">${r.b.toFixed(3)}</td>
                <td style="text-align:center; font-weight:700; color:#1e40af;">${r.t_net.toFixed(2)}</td>
                <td style="text-align:center; font-weight:600;">${r.t_gr.toFixed(1)}</td>
                <td style="text-align:center;">
                    <button class="btn-use-row" data-elem="${r.element}">填入校核</button>
                </td>
            </tr>
        `).join('');

        tbody.querySelectorAll('.btn-use-row').forEach(btn => {
            btn.addEventListener('click', (e) => {
                e.stopPropagation();
                const elem = btn.getAttribute('data-elem');
                const sel = document.getElementById('psm-element_desc');
                if (sel) {
                    sel.value = elem;
                    executeCalculation('psm');
                    showToast(`已选择主要支撑构件类别: ${elem}`);
                }
            });
        });
    }

    function renderStiffOverview(rows) {
        const tbody = document.getElementById('tbody-stiff-overview');
        if (!tbody || !rows) return;
        tbody.innerHTML = rows.map(r => `
            <tr>
                <td>${r.id}</td>
                <td>${r.location}</td>
                <td style="text-align:center;">${r.a.toFixed(2)}</td>
                <td style="text-align:center;">${r.b.toFixed(3)}</td>
                <td style="text-align:center; font-weight:700; color:#1e40af;">${r.t_net.toFixed(2)}</td>
                <td style="text-align:center; font-weight:600;">${r.t_gr.toFixed(1)}</td>
                <td style="text-align:center;">
                    <button class="btn-use-row" data-loc="${r.location}">填入校核</button>
                </td>
            </tr>
        `).join('');

        tbody.querySelectorAll('.btn-use-row').forEach(btn => {
            btn.addEventListener('click', (e) => {
                e.stopPropagation();
                const loc = btn.getAttribute('data-loc');
                const sel = document.getElementById('st-location');
                if (sel) {
                    sel.value = loc;
                    executeCalculation('stiffener');
                    showToast(`已选择骨材位置: ${loc}`);
                }
            });
        });
    }

    // =========================================================================
    // 6. 报告子选项卡切换 (规范计算书 vs 关键指标表格)
    // =========================================================================
    function initReportSubTabs() {
        document.querySelectorAll('.sub-tab-btn').forEach(btn => {
            btn.addEventListener('click', () => {
                const parentBar = btn.closest('.sub-tabs-bar');
                if (!parentBar) return;

                parentBar.querySelectorAll('.sub-tab-btn').forEach(b => b.classList.remove('active'));
                btn.classList.add('active');

                const targetId = btn.getAttribute('data-target');
                const cardBody = btn.closest('.card-body');
                if (cardBody) {
                    cardBody.querySelectorAll('.sub-tab-content').forEach(p => {
                        p.classList.remove('active');
                        p.style.display = 'none';
                    });
                    const targetPane = document.getElementById(targetId);
                    if (targetPane) {
                        targetPane.classList.add('active');
                        targetPane.style.display = 'block';
                    }
                }
            });
        });
    }

    // =========================================================================
    // 7. 顶部通用操作按钮 (计算、模板、上传、导出、恢复默认)
    // =========================================================================
    function initActionButtons() {
        // 立即计算
        const btnCalc = document.getElementById('btn-calc');
        if (btnCalc) {
            btnCalc.addEventListener('click', () => executeCalculation(currentTab));
        }

        // 下载 Excel 模板
        const btnDownloadTpl = document.getElementById('btn-download-tpl');
        if (btnDownloadTpl) {
            btnDownloadTpl.addEventListener('click', () => {
                window.location.href = window.MinThicknessApi.getTemplateUrl(currentTab);
            });
        }

        // 导入 Excel 文件
        const btnUploadFile = document.getElementById('btn-upload-file');
        const batchFileInput = document.getElementById('batch-file-input');
        if (btnUploadFile && batchFileInput) {
            btnUploadFile.addEventListener('click', () => batchFileInput.click());
            batchFileInput.addEventListener('change', (e) => {
                if (e.target.files && e.target.files.length > 0) {
                    handleBatchFileUpload(currentTab, e.target.files[0]);
                }
            });
        }

        // 导出 Excel 计算结果
        const btnExportExcel = document.getElementById('btn-export-excel');
        if (btnExportExcel) {
            btnExportExcel.addEventListener('click', () => {
                const curBatch = batchResults[currentTab];
                if (!curBatch || curBatch.length === 0) {
                    alert('当前子模块暂无批量计算结果可导出！');
                    return;
                }
                window.MinThicknessApi.exportBatchExcel(currentTab, curBatch);
            });
        }

        // 恢复默认
        const btnReset = document.getElementById('btn-reset');
        if (btnReset) {
            btnReset.addEventListener('click', () => {
                if (confirm('确定要恢复当前所有参数为系统推荐默认值吗？')) {
                    document.getElementById('global-L').value = 200.0;
                    document.getElementById('global-B').value = 32.2;
                    document.getElementById('global-D').value = 18.0;
                    document.getElementById('global-T').value = 11.5;
                    document.getElementById('global-Cb').value = 0.80;
                    document.getElementById('global-ReH').value = 355.0;
                    document.getElementById('global-tc').value = 1.5;
                    document.getElementById('btn-sync-global').click();
                }
            });
        }

        // 绑定右侧各子模块的 Markdown 与 Word 导出按钮
        const submodules = ['plating', 'psm', 'stiffener', 'psm_web', 'section'];
        submodules.forEach(sub => {
            const btnMd = document.getElementById(`btn-export-md-${sub}`);
            if (btnMd) {
                btnMd.addEventListener('click', () => {
                    const res = lastResults[sub];
                    if (!res || !res.markdown_report) {
                        alert('请先执行校核计算以生成规范计算书！');
                        return;
                    }
                    window.MinThicknessApi.exportMarkdown(res.markdown_report, `MinThickness_${sub}_Report.md`);
                });
            }

            const btnDocx = document.getElementById(`btn-export-docx-${sub}`);
            if (btnDocx) {
                btnDocx.addEventListener('click', () => {
                    const res = lastResults[sub];
                    const inp = lastInputs[sub] || {};
                    if (!res) {
                        alert('请先执行校核计算以生成规范计算书！');
                        return;
                    }
                    const titleMap = {
                        'plating': '外壳及水密舱壁板格最小厚度校核报告',
                        'psm': '主要支撑构件 PSM 最小厚度与屈曲校核报告',
                        'stiffener': '骨材及防倾肘板最小厚度与屈曲校核报告',
                        'psm_web': 'PSM 腹板加强筋刚度校核与最优选型报告',
                        'section': '组合剖面力学特性与截面模数分析报告'
                    };
                    window.MinThicknessApi.exportDocx(sub, titleMap[sub] || '规范厚度校核报告', inp, res);
                });
            }
        });
    }

    // =========================================================================
    // 8. 单工况规范校核计算与报告渲染
    // =========================================================================
    async function executeCalculation(submodule) {
        let payload = {};
        try {
            if (submodule === 'plating') {
                payload = {
                    location: document.getElementById('pl-location').value,
                    L: parseFloat(document.getElementById('pl-L').value) || 200.0,
                    ReH: parseFloat(document.getElementById('pl-ReH').value) || 235.0,
                    tc: parseFloat(document.getElementById('pl-tc').value) || 1.5,
                    t_act: parseFloat(document.getElementById('pl-t_act').value) || 16.0
                };
            } else if (submodule === 'psm') {
                payload = {
                    element_desc: document.getElementById('psm-element_desc').value,
                    L: parseFloat(document.getElementById('psm-L').value) || 200.0,
                    ReH: parseFloat(document.getElementById('psm-ReH').value) || 355.0,
                    tc: parseFloat(document.getElementById('psm-tc').value) || 1.5,
                    tw_act: parseFloat(document.getElementById('psm-tw_act').value) || 12.0,
                    check_buckling: document.getElementById('psm-check_buckling').checked,
                    sw: parseFloat(document.getElementById('psm-sw').value) || 800.0,
                    cw_type: document.getElementById('psm-cw_type').value,
                    ptype: document.getElementById('psm-ptype').value,
                    bf_out: parseFloat(document.getElementById('psm-bf_out').value) || 90.0,
                    tf_act: parseFloat(document.getElementById('psm-tf_act').value) || 14.0,
                    cf_cond: document.getElementById('psm-cf_cond').checked
                };
            } else if (submodule === 'stiffener') {
                payload = {
                    location: document.getElementById('st-location').value,
                    L: parseFloat(document.getElementById('st-L').value) || 200.0,
                    ReH: parseFloat(document.getElementById('st-ReH').value) || 355.0,
                    tc: parseFloat(document.getElementById('st-tc').value) || 1.5,
                    tw_act: parseFloat(document.getElementById('st-tw_act').value) || 9.0,
                    check_buckling: document.getElementById('st-check_buckling').checked,
                    ptype: document.getElementById('st-ptype').value,
                    hw: parseFloat(document.getElementById('st-hw').value) || 250.0,
                    bf_out: parseFloat(document.getElementById('st-bf_out').value) || 90.0,
                    tf_act: parseFloat(document.getElementById('st-tf_act').value) || 12.0,
                    cf_cond: document.getElementById('st-cf_cond').checked,
                    cw_cond: document.getElementById('st-cw_cond').value
                };
            } else if (submodule === 'psm_web') {
                payload = {
                    arrangement: document.getElementById('web-arrangement').value,
                    l_span: parseFloat(document.getElementById('web-l_span').value) || 2.4,
                    s_spacing: parseFloat(document.getElementById('web-s_spacing').value) || 800.0,
                    c_ratio: parseFloat(document.getElementById('web-c_ratio').value) || 0.72,
                    ReH: parseFloat(document.getElementById('web-ReH').value) || 355.0,
                    psm_type_sel: document.getElementById('web-psm_type_sel').value,
                    tw_psm: parseFloat(document.getElementById('web-tw_psm').value) || 12.0,
                    iter_ptype: document.getElementById('web-iter_ptype').value,
                    iter_cf_cond: document.getElementById('web-iter_cf_cond').checked,
                    iter_cw_cond: document.getElementById('web-iter_cw_cond').value,
                    manual_check: document.getElementById('web-manual_check').checked,
                    manual_hw: parseFloat(document.getElementById('web-manual_hw').value) || 160.0,
                    manual_tw: parseFloat(document.getElementById('web-manual_tw').value) || 8.0,
                    manual_bf: parseFloat(document.getElementById('web-manual_bf').value) || 90.0,
                    manual_tf: parseFloat(document.getElementById('web-manual_tf').value) || 10.0
                };
            } else if (submodule === 'section') {
                payload = {
                    ptype: document.getElementById('sec-ptype').value,
                    b: parseFloat(document.getElementById('sec-b').value) || 800.0,
                    t_deck: parseFloat(document.getElementById('sec-t_deck').value) || 12.0,
                    hp_bhw: parseFloat(document.getElementById('sec-hp_bhw').value) || 200.0,
                    hp_btw: parseFloat(document.getElementById('sec-hp_btw').value) || 10.0,
                    hw: parseFloat(document.getElementById('sec-hw').value) || 250.0,
                    tw: parseFloat(document.getElementById('sec-tw').value) || 10.0,
                    bf: parseFloat(document.getElementById('sec-bf').value) || 90.0,
                    tf: parseFloat(document.getElementById('sec-tf').value) || 14.0
                };
            }

            lastInputs[submodule] = payload;

            const res = await window.MinThicknessApi.calculate(submodule, payload);
            if (res && res.data) {
                lastResults[submodule] = res.data;
                renderReport(submodule, res.data);
            }
        } catch (e) {
            console.error(`计算子模块 ${submodule} 失败:`, e);
            alert(`计算失败: ${e.message}`);
        }
    }

    function renderReport(submodule, data) {
        // 1. 卡片标题栏状态徽章
        const badge = document.getElementById(`result-status-badge-${submodule}`);
        if (badge) {
            const isPass = data.status === 'PASS';
            badge.className = `status-badge ${isPass ? 'status-success' : 'status-error'}`;
            badge.textContent = data.status || 'DONE';
        }

        // 2. 顶部结果摘要通知栏 (严格对齐 BowImpact 黄金标准)
        renderResultBadge(submodule, data);

        // 3. Markdown 规范计算书排版渲染 (KaTeX 渲染)
        const mdContainer = document.getElementById(`report-md-${submodule}`);
        if (mdContainer && data.markdown_report) {
            if (window.MarkdownRenderer && typeof window.MarkdownRenderer.render === 'function') {
                mdContainer.innerHTML = window.MarkdownRenderer.render(data.markdown_report);
            } else {
                mdContainer.innerHTML = `<pre style="white-space: pre-wrap;">${data.markdown_report}</pre>`;
            }
        }

        // 4. 关键指标 5 列专业表格渲染
        // 关键指标已直接体现在规范计算报告中
        // renderResultTable(submodule, data);
    }

    function renderResultBadge(submodule, data) {
        const badge = document.getElementById(`result-summary-${submodule}`);
        if (!badge) return;

        const isPass = data.is_passed !== false && data.status !== 'FAIL';
        badge.className = isPass ? 'result-badge pass' : 'result-badge danger';

        let text = '';
        if (submodule === 'plating') {
            const tGrossAct = (data.t_net_act !== undefined && data.tc !== undefined) ? Number((data.t_net_act + data.tc).toFixed(1)) : (data.t_net_act || '-');
            text = `要求最小净厚度 t_net: ${data.t_net_req} mm | 规范毛厚度: ${data.t_gr_req} mm | 实供毛厚度: ${tGrossAct} mm (实供净厚: ${data.t_net_act} mm) | 富余裕量: +${data.margin} mm (+${data.margin_pct}%)`;
            text += isPass ? ' (✔️ 满足规范要求)' : ' (❌ 板厚不足/不合格)';
        } else if (submodule === 'psm') {
            text = `规范最小净厚 t_min: ${data.t_min_req} mm | 腹板控制净厚: ${data.governing_tw} mm | 实供腹板净厚: ${data.tw_act} mm | 规范控制毛厚: ${data.t_min_gr} mm`;
            text += isPass ? ' (✔️ 尺寸满足规范要求)' : ' (❌ 构件尺寸不足/不合格)';
        } else if (submodule === 'stiffener') {
            text = `规范最小净厚 t_min: ${data.t_min_req} mm | 腹板控制净厚: ${data.governing_tw} mm | 实供腹板净厚: ${data.tw_act} mm | 规范控制毛厚: ${data.t_min_gr} mm`;
            text += isPass ? ' (✔️ 骨材完全合规)' : ' (❌ 存在不合格项)';
        } else if (submodule === 'psm_web') {
            if (data.recommended_profile) {
                text = `推荐最优标准型材: ${data.recommended_profile} | 实供惯性矩: ${data.Ist_act} cm⁴ (要求: ${data.Ist_req} cm⁴) | PSM 腹板厚度: ${data.tw_psm} mm`;
            } else {
                text = `实供剖面惯性矩: ${data.Ist_act} cm⁴ (要求: ${data.Ist_req} cm⁴) | PSM 腹板厚度: ${data.tw_psm} mm`;
            }
            text += isPass ? ' (✔️ 刚度合规满足)' : ' (❌ 刚度不足/未搜到合适型材)';
        } else if (submodule === 'section') {
            text = `组合截面惯性矩 Iy: ${data.Iy_cm4} cm⁴ | 截面抵抗模数 Wy: ${data.Wy_cm3} cm³ | 截面总面积: ${data.Area_cm2} cm² | 中和轴高度: ${data.z} mm`;
        }
        badge.innerHTML = text;
    }

    const PARAM_META = {
        'element': { name: '全船结构构件类别', symbol: 'Element', unit: '-', desc: 'DNV Pt.3 Ch.6 Sec.3 Table 1 规定构件' },
        'location': { name: '具体区域位置与范围', symbol: 'Location', unit: '-', desc: '构件全船纵向与垂向分布区域' },
        'a': { name: '规范基准常数项', symbol: 'a', unit: 'mm', desc: '板格最小厚度基础常数' },
        'b': { name: '船长尺度系数', symbol: 'b', unit: '-', desc: '受船长 L 影响的增量系数' },
        'L': { name: '规范设计船长', symbol: 'L', unit: 'm', desc: '主尺度计算船长 (100m ≤ L ≤ 300m)' },
        'L1': { name: '骨材截断船长', symbol: 'L_1', unit: 'm', desc: 'min(L, 200m)' },
        'L2': { name: '规则限定有效船长', symbol: 'L_2', unit: 'm', desc: 'min(L, 300m)' },
        'k': { name: '材料强度系数', symbol: 'k', unit: '-', desc: '由材料屈服极限 ReH 查得' },
        'ReH': { name: '材料屈服极限', symbol: 'R_{eH}', unit: 'N/mm²', desc: '船体结构钢材标称屈服强度' },
        'tc': { name: '腐蚀裕量', symbol: 't_c', unit: 'mm', desc: '单面或双面规范腐蚀余量' },
        't_net_req': { name: '规范要求最小净厚度', symbol: 't_{net,min}', unit: 'mm', desc: 'DNV 规范最低净厚度设计下限' },
        't_gr_req': { name: '规范要求最低毛厚度', symbol: 't_{gr,min}', unit: 'mm', desc: '向上修约至 0.5mm 规范毛厚度' },
        't_net_act': { name: '实供有效净厚度', symbol: 't_{net,act}', unit: 'mm', desc: '实供毛板厚扣减腐蚀裕量所得净厚度' },
        'margin': { name: '实供裕量增量', symbol: '\Delta t', unit: 'mm', desc: '实供净厚度 - 要求最小净厚度' },
        'margin_pct': { name: '设计安全裕量比例', symbol: '\eta_{safe}', unit: '%', desc: '实供超出规范要求的富余百分比' },
        't_min_req': { name: '规范要求绝对最小净厚', symbol: 't_{min,req}', unit: 'mm', desc: 'DNV Pt.3 Ch.6 Sec.5 [1.1] 最小净厚要求' },
        'tw_buck_req': { name: '受压屈曲要求最小腹板净厚', symbol: 't_{w,buck}', unit: 'mm', desc: 'DNV Pt.3 Ch.8 Sec.2 [2.2.1] 腹板屈曲准则' },
        'governing_tw': { name: '设计控制腹板净厚度', symbol: 't_{w,gov}', unit: 'mm', desc: 'max(t_min_req, tw_buck_req) 控制设计值' },
        't_min_gr': { name: '控制要求最低毛厚度', symbol: 't_{gr,req}', unit: 'mm', desc: '控制净厚加腐蚀裕量向上修约至 0.5mm' },
        'tw_act': { name: '实际提供腹板净厚度', symbol: 't_{w,act}', unit: 'mm', desc: '实船采用的腹板净厚' },
        'tf_buck_req': { name: '面板屈曲要求最小净厚', symbol: 't_{f,buck}', unit: 'mm', desc: 'DNV Pt.3 Ch.8 Sec.2 [2.3.1] 面板局部屈曲要求' },
        'tf_act': { name: '实际提供面板净厚度', symbol: 't_{f,act}', unit: 'mm', desc: '实船采用的面板净厚' },
        'bf_max_allow': { name: '最大允许面板外伸宽度', symbol: 'b_{f-out,max}', unit: 'mm', desc: '根据面板厚度倒推的最大外伸限值' },
        'bf_act': { name: '实际面板外伸宽度', symbol: 'b_{f-out}', unit: 'mm', desc: '面板边缘自由伸出长度' },
        'margin_tw': { name: '腹板设计富余量', symbol: '\Delta t_w', unit: 'mm', desc: '实供腹板净厚 - 控制腹板净厚' },
        'margin_tf': { name: '面板设计富余量', symbol: '\Delta t_f', unit: 'mm', desc: '实供面板净厚 - 屈曲要求净厚' },
        'tbkt_req': { name: '防倾肘板最小净厚要求', symbol: 't_{bkt,req}', unit: 'mm', desc: 'DNV Pt.3 Ch.8 Sec.2 [2.3.5] 防倾肘板厚度准则' },
        'tbkt_act': { name: '实际提供防倾肘板净厚', symbol: 't_{bkt,act}', unit: 'mm', desc: '实船防倾肘板采用净厚' },
        'margin_bkt': { name: '防倾肘板富余量', symbol: '\Delta t_{bkt}', unit: 'mm', desc: '实供肘板厚度 - 规范要求厚度' },
        'recommended_profile': { name: '推荐最优标准型材', symbol: 'Profile', unit: '-', desc: '内置标准库优选出的最轻/最经济截面' },
        'Ist_act': { name: '实际提供截面惯性矩', symbol: 'I_{st,act}', unit: 'cm⁴', desc: '包含带板的组合截面惯性矩' },
        'Ist_req': { name: '规范要求最小惯性矩', symbol: 'I_{st,req}', unit: 'cm⁴', desc: 'DNV Pt.3 Ch.8 Sec.2 [4.1/4.2] 刚度下限要求' },
        'Aeff_act': { name: '带板组合有效截面面积', symbol: 'A_{eff}', unit: 'cm²', desc: '型材自身面积加有效带板面积' },
        'tw_psm': { name: 'PSM 腹板实际净厚度', symbol: 't_{w,PSM}', unit: 'mm', desc: '附连 PSM 主结构腹板净厚' },
        'hw': { name: '加强筋腹板高度', symbol: 'h_w', unit: 'mm', desc: '加强筋腹板高度' },
        'tw': { name: '加强筋腹板厚度', symbol: 't_w', unit: 'mm', desc: '加强筋腹板厚度' },
        'bf': { name: '加强筋翼板宽度', symbol: 'b_f', unit: 'mm', desc: '加强筋翼板宽度' },
        'tf': { name: '加强筋翼板厚度', symbol: 't_f', unit: 'mm', desc: '加强筋翼板厚度' },
        'ptype': { name: '型材截面类别', symbol: 'Type', unit: '-', desc: '平钢/球扁钢/角钢/T型材' },
        'b': { name: '附连带板宽度', symbol: 'b_p', unit: 'mm', desc: '参与受力的骨材间距带板宽度' },
        't_deck': { name: '附连带板厚度', symbol: 't_p', unit: 'mm', desc: '甲板/外板净厚度' },
        'hw_eff': { name: '计算腹板高度', symbol: 'h_w', unit: 'mm', desc: '型材腹板高度' },
        'tw_eff': { name: '计算腹板厚度', symbol: 't_w', unit: 'mm', desc: '型材腹板厚度' },
        'bf_eff': { name: '计算翼板宽度', symbol: 'b_f', unit: 'mm', desc: '型材翼板宽度' },
        'tf_eff': { name: '计算翼板厚度', symbol: 't_f', unit: 'mm', desc: '型材翼板厚度' },
        'A_stiff_cm2': { name: '型材净截面面积', symbol: 'A_{stf}', unit: 'cm²', desc: '不含带板的型材本身截面积' },
        'Area_cm2': { name: '组合剖面总截面积', symbol: 'A_{total}', unit: 'cm²', desc: '型材加附连带板总有效截面积' },
        'z': { name: '截面中和轴高度', symbol: 'z_{NA}', unit: 'mm', desc: '距带板底表面的中和轴距离' },
        'Iy_cm4': { name: '组合剖面惯性矩', symbol: 'I_y', unit: 'cm⁴', desc: '绕水平中和轴截面二次矩' },
        'Wy_cm3': { name: '组合剖面模数', symbol: 'W_y', unit: 'cm³', desc: '型材面板处的剖面模数' }
    };

    function getParamMeta(key, submodule) {
        if (key === 'b') {
            if (submodule === 'section') {
                return { name: '附连带板宽度', symbol: 'b_p', unit: 'mm', desc: '参与受力的骨材间距带板宽度' };
            } else {
                return { name: '船长尺度系数', symbol: 'b', unit: '-', desc: '受船长 L 影响的增量系数' };
            }
        }
        if (PARAM_META[key]) return PARAM_META[key];
        return {
            name: key,
            symbol: key,
            unit: '-',
            desc: '-'
        };
    }

    function renderResultTable(submodule, data) {
        const tblContainer = document.getElementById(`table-container-${submodule}`);
        if (!tblContainer) return;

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
            if (['markdown_report', 'is_passed', 'status', 'manual_mode'].includes(k)) return;
            const meta = getParamMeta(k, submodule);
            let valDisplay = v;
            let noteDisplay = meta.desc || '-';

            if (v === true) {
                valDisplay = '<span class="status-badge status-success">合格 (PASS)</span>';
                noteDisplay = '✔️ 完全满足 DNV 规范规定要求';
            } else if (v === false) {
                valDisplay = '<span class="status-badge status-error">不合格 (FAIL)</span>';
                noteDisplay = '❌ 构件尺寸不足或屈曲超限，需加固';
            } else if (typeof v === 'number') {
                valDisplay = Number.isInteger(v) ? v : Number(v.toFixed(2));
                if (k.includes('margin') || k.includes('pct')) {
                    noteDisplay = v >= 0 ? '✔️ 满足规范要求且留有安全储备' : '❌ 储备不足 (需 ≥ 0)';
                }
            } else if (v === null || v === undefined) {
                valDisplay = '-';
            }

            html += `
                <tr>
                    <td><span style="font-weight:600; color:#1e293b;">${meta.name}</span></td>
                    <td style="text-align: center;"><span class="param-code-pill">${meta.symbol || k}</span></td>
                    <td style="text-align: right; font-weight: 700; color: #1d4ed8;">${valDisplay}</td>
                    <td style="text-align: center;"><span class="unit-badge">${meta.unit || '-'}</span></td>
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

        html += `</tbody></table>`;
        tblContainer.innerHTML = html;
    }

    // =========================================================================
    // 9. 批量 Excel 拖拽上传与解析
    // =========================================================================
    function initBatchDropZones() {
        const submodules = ['plating', 'psm', 'stiffener', 'psm_web', 'section'];
        submodules.forEach(sub => {
            const dropZone = document.getElementById(`drop-zone-${sub}`);
            if (!dropZone) return;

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
                if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
                    handleBatchFileUpload(sub, e.dataTransfer.files[0]);
                }
            });
            dropZone.addEventListener('click', () => {
                const input = document.getElementById('batch-file-input');
                if (input) {
                    input.onchange = (e) => {
                        if (e.target.files && e.target.files.length > 0) {
                            handleBatchFileUpload(sub, e.target.files[0]);
                        }
                    };
                    input.click();
                }
            });
        });
    }

    async function handleBatchFileUpload(submodule, file) {
        const statusEl = document.getElementById(`batch-status-${submodule}`);
        const wrapperEl = document.getElementById(`batch-table-wrapper-${submodule}`);
        if (statusEl) {
            statusEl.style.display = 'block';
            statusEl.innerHTML = `⏳ 正在解析并批量计算 ${file.name}，请稍候...`;
            statusEl.style.color = '#2563eb';
        }

        try {
            const res = await window.MinThicknessApi.uploadBatchFile(submodule, file);
            if (res && res.data) {
                batchResults[submodule] = res.data;
                const btnExport = document.getElementById('btn-export-excel');
                if (btnExport) btnExport.disabled = false;

                if (statusEl) {
                    statusEl.innerHTML = `✅ 成功完成 ${res.data.length} 行工况批量规范计算！(点击任意行可查看详细计算书)`;
                    statusEl.style.color = '#16a34a';
                }
                renderBatchTable(submodule, res.data);
            }
        } catch (e) {
            console.error('批量计算失败:', e);
            if (statusEl) {
                statusEl.innerHTML = `❌ 批量计算失败: ${e.message}`;
                statusEl.style.color = '#dc2626';
            }
        }
    }

    function renderBatchTable(submodule, rows) {
        const thead = document.getElementById(`batch-thead-${submodule}`);
        const tbody = document.getElementById(`batch-tbody-${submodule}`);
        const wrapper = document.getElementById(`batch-table-wrapper-${submodule}`);
        if (!thead || !tbody || !wrapper || !rows || rows.length === 0) return;

        wrapper.style.display = 'block';

        const keys = Object.keys(rows[0]).filter(k => !k.startsWith('_'));
        thead.innerHTML = `
            <tr>
                <th>序号</th>
                <th>状态</th>
                ${keys.map(k => `<th>${formatParamName(k)}</th>`).join('')}
            </tr>
        `;

        tbody.innerHTML = rows.map((r, i) => {
            const isOk = r._batch_status === 'SUCCESS';
            return `
                <tr style="cursor: pointer;" data-idx="${i}">
                    <td>${i + 1}</td>
                    <td>
                        <span class="status-badge ${isOk ? 'status-success' : 'status-error'}">
                            ${isOk ? 'PASS' : 'FAIL'}
                        </span>
                    </td>
                    ${keys.map(k => `<td>${r[k] !== undefined && r[k] !== null ? r[k] : '-'}</td>`).join('')}
                </tr>
            `;
        }).join('');

        tbody.querySelectorAll('tr').forEach(tr => {
            tr.addEventListener('click', () => {
                const idx = parseInt(tr.getAttribute('data-idx'), 10);
                const rowData = rows[idx];
                if (rowData) {
                    tbody.querySelectorAll('tr').forEach(r => r.style.backgroundColor = '');
                    tr.style.backgroundColor = '#eff6ff';
                    showToast(`已选中第 ${idx + 1} 工况`);
                }
            });
        });
    }

    function showToast(msg) {
        const toast = document.createElement('div');
        toast.textContent = msg;
        toast.style.position = 'fixed';
        toast.style.bottom = '24px';
        toast.style.right = '24px';
        toast.style.backgroundColor = '#0f172a';
        toast.style.color = '#ffffff';
        toast.style.padding = '10px 18px';
        toast.style.borderRadius = '8px';
        toast.style.fontSize = '13px';
        toast.style.boxShadow = '0 4px 12px rgba(0,0,0,0.15)';
        toast.style.zIndex = '9999';
        toast.style.opacity = '0';
        toast.style.transition = 'opacity 0.25s ease';
        document.body.appendChild(toast);
        requestAnimationFrame(() => toast.style.opacity = '1');
        setTimeout(() => {
            toast.style.opacity = '0';
            setTimeout(() => toast.remove(), 250);
        }, 2200);
    }
})();
