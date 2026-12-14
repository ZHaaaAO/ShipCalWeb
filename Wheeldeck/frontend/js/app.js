/**
 * Wheeldeck Frontend Application Controller
 * Handles UI state, real-time GA optimization polling, Excel/JSON import-export, and offline caching.
 */

(function () {
    const api = window.wheeldeckApi;

    // 全局应用状态
    const state = {
        loads: [],
        selectedLoadIndex: -1,
        optimizationResults: null,
        activeCandidateIndex: 0,
        isOptimizing: false,
        pollTimer: null,
        manualInput: null,
        manualResponse: null,
        optViewMode: 'rendered',
        manViewMode: 'rendered'
    };

    // =========================================================================
    // DOM 元素引用
    // =========================================================================
    const dom = {
        // Tab 导航
        navTabs: document.querySelectorAll('.nav-tab-item'),
        tabPanes: document.querySelectorAll('.tab-pane'),
        subTabs: document.querySelectorAll('.sub-tab-btn'),
        subTabPanes: document.querySelectorAll('.sub-tab-content'),

        // 顶栏操作
        btnRunOptHeader: document.getElementById('btn-run-opt-header'),
        btnExportProfile: document.getElementById('btn-export-profile'),
        btnImportProfile: document.getElementById('btn-import-profile'),
        btnResetDefaults: document.getElementById('btn-reset-defaults'),
        btnExportExcelCard: document.getElementById('btn-export-excel-card'),

        // Tab 1: 总体与搜索空间输入
        optD: document.getElementById('opt-d'),
        optState: document.getElementById('opt-state'),
        optTcPlate: document.getElementById('opt-tc-plate'),
        optTcStiff: document.getElementById('opt-tc-stiff'),
        optLMin: document.getElementById('opt-l-min'),
        optLMax: document.getElementById('opt-l-max'),
        optLStep: document.getElementById('opt-l-step'),
        optBMin: document.getElementById('opt-b-min'),
        optBMax: document.getElementById('opt-b-max'),
        optBStep: document.getElementById('opt-b-step'),
        optReh: document.getElementById('opt-reh'),
        optSigmahg: document.getElementById('opt-sigmahg'),
        optAlphas: document.getElementById('opt-alphas'),
        optBetas: document.getElementById('opt-betas'),
        optCsMax: document.getElementById('opt-cs-max'),
        optAlphaa: document.getElementById('opt-alphaa'),
        optBetaa: document.getElementById('opt-betaa'),
        optCaMax: document.getElementById('opt-ca-max'),
        optG: document.getElementById('opt-g'),
        optAz: document.getElementById('opt-az'),
        optPop: document.getElementById('opt-pop'),
        optGen: document.getElementById('opt-gen'),

        // Tab 1: 载荷表操作
        btnSyncAllRows: document.getElementById('btn-sync-all-rows'),
        btnAddLoad: document.getElementById('btn-add-load'),
        btnEditLoad: document.getElementById('btn-edit-load'),
        btnDeleteLoad: document.getElementById('btn-delete-load'),
        btnImportExcel: document.getElementById('btn-import-excel'),
        tableLoadsBody: document.querySelector('#table-loads tbody'),

        // Tab 1: 结果呈现
        optStatusBadge: document.getElementById('opt-status-badge'),
        optStatusText: document.getElementById('opt-status-text'),
        optProgressBox: document.getElementById('opt-progress-box'),
        optProgressInner: document.getElementById('opt-progress-inner'),
        selectCandidate: document.getElementById('select-candidate'),
        recCardContent: document.getElementById('rec-card-content'),
        tableEnvelopesBody: document.querySelector('#table-envelopes tbody'),
        tableCasesBody: document.querySelector('#table-cases tbody'),

        // Tab 1: 规范校核书 (支持 Markdown 渲染与 Word/MD 导出)
        btnExportDocxOpt: document.getElementById('btn-export-docx-opt'),
        btnExportMdOpt: document.getElementById('btn-export-md-opt'),
        btnCopyMdOpt: document.getElementById('btn-copy-md-opt'),
        btnToggleViewOpt: document.getElementById('btn-toggle-view-opt'),
        optMarkdownRendered: document.getElementById('opt-markdown-rendered'),
        optMarkdownRaw: document.getElementById('opt-markdown-raw'),

        // Tab 2: 手动校核输入与输出
        manL: document.getElementById('man-l'),
        manB: document.getElementById('man-b'),
        manSelectDeck: document.getElementById('man-select-deck'),
        manT: document.getElementById('man-t'),
        manBhw: document.getElementById('man-bhw'),
        manBtw: document.getElementById('man-btw'),
        manTcPlate: document.getElementById('man-tc-plate'),
        manTcStiff: document.getElementById('man-tc-stiff'),
        btnRunManual: document.getElementById('btn-run-manual'),
        manStatusBadge: document.getElementById('man-status-badge'),
        manStatusText: document.getElementById('man-status-text'),
        tableManResultsBody: document.querySelector('#table-man-results tbody'),

        // Tab 2: 规范校核书 (支持 Markdown 渲染与 Word/MD 导出)
        btnExportDocxMan: document.getElementById('btn-export-docx-man'),
        btnExportMdMan: document.getElementById('btn-export-md-man'),
        btnCopyManReport: document.getElementById('btn-copy-man-report'),
        btnToggleViewMan: document.getElementById('btn-toggle-view-man'),
        manMarkdownRendered: document.getElementById('man-markdown-rendered'),
        manMarkdownRaw: document.getElementById('man-markdown-raw'),

        // 隐藏文件上传
        inputProfileFile: document.getElementById('input-profile-file'),
        inputExcelFile: document.getElementById('input-excel-file'),

        // 弹窗
        modalLoad: document.getElementById('modal-load'),
        modalLoadTitle: document.getElementById('modal-load-title'),
        btnModalClose: document.getElementById('btn-modal-close'),
        btnModalCancel: document.getElementById('btn-modal-cancel'),
        btnModalSave: document.getElementById('btn-modal-save'),
        dlgDeck: document.getElementById('dlg-deck'),
        dlgQ: document.getElementById('dlg-q'),
        dlgN0: document.getElementById('dlg-n0'),
        dlgA1: document.getElementById('dlg-a1'),
        dlgB1: document.getElementById('dlg-b1'),
        dlgReh: document.getElementById('dlg-reh'),
        dlgSigmahg: document.getElementById('dlg-sigmahg'),
        dlgAz: document.getElementById('dlg-az'),
        dlgAlphas: document.getElementById('dlg-alphas'),
        dlgBetas: document.getElementById('dlg-betas'),
        dlgCsMax: document.getElementById('dlg-cs-max'),
        dlgAlphaa: document.getElementById('dlg-alphaa'),
        dlgBetaa: document.getElementById('dlg-betaa'),
        dlgCaMax: document.getElementById('dlg-ca-max'),

        // Toast
        toastContainer: document.getElementById('toast-container')
    };

    // =========================================================================
    // Toast 通知反馈
    // =========================================================================
    function showToast(message, type = 'info', duration = 3000) {
        const toast = document.createElement('div');
        toast.className = `toast toast-${type}`;
        toast.textContent = message;
        dom.toastContainer.appendChild(toast);
        setTimeout(() => {
            toast.style.opacity = '0';
            toast.style.transform = 'translateY(12px)';
            toast.style.transition = 'all 0.25s ease';
            setTimeout(() => toast.remove(), 250);
        }, duration);
    }

    // =========================================================================
    // 初始化与本地缓存 (LocalStorage)
    // =========================================================================
    async function initApp() {
        bindEvents();
        const cached = localStorage.getItem('wheeldeck_profile_cache');
        if (cached) {
            try {
                const profile = JSON.parse(cached);
                applyProfileToForm(profile);
                showToast('已自动恢复上次填写的方案数据', 'info');
                return;
            } catch (e) {
                console.warn('读取本地缓存失败，回退至内置默认方案:', e);
            }
        }
        await loadDefaults();
    }

    async function loadDefaults() {
        try {
            const defaults = await api.getDefaults();
            applyProfileToForm(defaults);
            showToast('已加载系统内置标准演示方案', 'success');
        } catch (err) {
            showToast(`加载默认方案失败: ${err.message}`, 'error');
        }
    }

    function saveCurrentToCache() {
        try {
            const currentProfile = gatherCurrentProfile();
            localStorage.setItem('wheeldeck_profile_cache', JSON.stringify(currentProfile));
        } catch (e) {
            console.warn('缓存至 localStorage 异常:', e);
        }
    }

    // =========================================================================
    // 方案表单数据导出与导入映射
    // =========================================================================
    function gatherCurrentProfile() {
        const opt = {
            D: parseFloat(dom.optD.value) || 30.0,
            state: parseInt(dom.optState.value) || 1,
            tc_plate: parseFloat(dom.optTcPlate.value) || 1.5,
            tc_stiff: parseFloat(dom.optTcStiff.value) || 1.0,
            l_min: parseFloat(dom.optLMin.value) || 2000.0,
            l_max: parseFloat(dom.optLMax.value) || 3500.0,
            l_step: parseFloat(dom.optLStep.value) || 10.0,
            b_min: parseFloat(dom.optBMin.value) || 400.0,
            b_max: parseFloat(dom.optBMax.value) || 800.0,
            b_step: parseFloat(dom.optBStep.value) || 5.0,
            reh: parseFloat(dom.optReh.value) || 235.0,
            sigmahg: parseFloat(dom.optSigmahg.value) || 80.0,
            alphas: parseFloat(dom.optAlphas.value) || 1.0,
            betas: parseFloat(dom.optBetas.value) || 0.95,
            cs_max: parseFloat(dom.optCsMax.value) || 0.85,
            alphaa: parseFloat(dom.optAlphaa.value) || 1.0,
            betaa: parseFloat(dom.optBetaa.value) || 1.90,
            ca_max: parseFloat(dom.optCaMax.value) || 1.80,
            g: parseFloat(dom.optG.value) || 9.81,
            az: parseFloat(dom.optAz.value) || 4.5,
            pop_size: parseInt(dom.optPop.value) || 80,
            gen_max: parseInt(dom.optGen.value) || 25,
            loads: state.loads
        };

        const selLoadIdx = parseInt(dom.manSelectDeck.value);
        const selLoad = (selLoadIdx >= 0 && selLoadIdx < state.loads.length) ? state.loads[selLoadIdx] : null;

        const man = {
            l: parseFloat(dom.manL.value) || 2400.0,
            b: parseFloat(dom.manB.value) || 600.0,
            t_act: parseFloat(dom.manT.value) || 16.0,
            bhw: parseFloat(dom.manBhw.value) || 200.0,
            btw: parseFloat(dom.manBtw.value) || 10.0,
            tc_plate: parseFloat(dom.manTcPlate.value) || 1.5,
            tc_stiff: parseFloat(dom.manTcStiff.value) || 1.0,
            D: opt.D,
            state: opt.state,
            g: opt.g,
            az: opt.az,
            selected_load: selLoad,
            global_reh: opt.reh,
            global_sigmahg: opt.sigmahg,
            global_alphas: opt.alphas,
            global_betas: opt.betas,
            global_cs_max: opt.cs_max,
            global_alphaa: opt.alphaa,
            global_betaa: opt.betaa,
            global_ca_max: opt.ca_max
        };

        return {
            profile_name: "车辆甲板车轮载荷工程方案",
            version: "1.0.0",
            optimization: opt,
            manual_check: man
        };
    }

    function applyProfileToForm(profile) {
        if (!profile || !profile.optimization) return;
        const opt = profile.optimization;
        dom.optD.value = opt.D ?? 30.0;
        dom.optState.value = opt.state ?? 1;
        dom.optTcPlate.value = opt.tc_plate ?? 1.5;
        dom.optTcStiff.value = opt.tc_stiff ?? 1.0;
        dom.optLMin.value = opt.l_min ?? 2000.0;
        dom.optLMax.value = opt.l_max ?? 3500.0;
        dom.optLStep.value = opt.l_step ?? 10.0;
        dom.optBMin.value = opt.b_min ?? 400.0;
        dom.optBMax.value = opt.b_max ?? 800.0;
        dom.optBStep.value = opt.b_step ?? 5.0;
        dom.optReh.value = opt.reh ? opt.reh.toFixed(1) : "235.0";
        dom.optSigmahg.value = opt.sigmahg ?? 80.0;
        dom.optAlphas.value = opt.alphas ? opt.alphas.toFixed(1) : "1.0";
        dom.optBetas.value = opt.betas ? opt.betas.toFixed(2) : "0.95";
        dom.optCsMax.value = opt.cs_max ? opt.cs_max.toFixed(2) : "0.85";
        dom.optAlphaa.value = opt.alphaa ? opt.alphaa.toFixed(1) : "1.0";
        dom.optBetaa.value = opt.betaa ? opt.betaa.toFixed(2) : "1.90";
        dom.optCaMax.value = opt.ca_max ? opt.ca_max.toFixed(2) : "1.80";
        dom.optG.value = opt.g ?? 9.81;
        dom.optAz.value = opt.az ?? 4.5;
        dom.optPop.value = opt.pop_size ?? 80;
        dom.optGen.value = opt.gen_max ?? 25;

        state.loads = Array.isArray(opt.loads) ? [...opt.loads] : [];
        state.selectedLoadIndex = -1;
        renderLoadsTable();

        if (profile.manual_check) {
            const man = profile.manual_check;
            dom.manL.value = man.l ?? 2400.0;
            dom.manB.value = man.b ?? 600.0;
            dom.manT.value = man.t_act ?? 16.0;
            dom.manBhw.value = man.bhw ?? 200.0;
            dom.manBtw.value = man.btw ?? 10.0;
            dom.manTcPlate.value = man.tc_plate ?? (opt.tc_plate ?? 1.5);
            dom.manTcStiff.value = man.tc_stiff ?? (opt.tc_stiff ?? 1.0);
        }

        syncManualDeckOptions();
        saveCurrentToCache();
    }

    // =========================================================================
    // 载荷表格渲染与联动
    // =========================================================================
    function renderLoadsTable() {
        const tbody = dom.tableLoadsBody;
        tbody.innerHTML = '';

        if (state.loads.length === 0) {
            const tr = document.createElement('tr');
            tr.innerHTML = '<td colspan="10" style="color: var(--text-muted); padding: 20px;">暂无甲板车轮载荷工况，请点击上方【➕ 新增】添加</td>';
            tbody.appendChild(tr);
            syncManualDeckOptions();
            return;
        }

        state.loads.forEach((row, idx) => {
            const tr = document.createElement('tr');
            if (idx === state.selectedLoadIndex) {
                tr.classList.add('selected');
            }
            tr.innerHTML = `
                <td><strong>${escapeHtml(row.deck)}</strong></td>
                <td>${parseFloat(row.Q).toFixed(1)}</td>
                <td>${row.n0}</td>
                <td>${parseFloat(row.a1).toFixed(1)}</td>
                <td>${parseFloat(row.b1).toFixed(1)}</td>
                <td>${row.reh ? parseFloat(row.reh).toFixed(1) : dom.optReh.value}</td>
                <td>${row.sigmahg ? parseFloat(row.sigmahg).toFixed(1) : dom.optSigmahg.value}</td>
                <td>${row.az ? parseFloat(row.az).toFixed(2) : dom.optAz.value}</td>
                <td>${row.stiff_coef || `${dom.optAlphas.value}/${dom.optBetas.value}/${dom.optCsMax.value}`}</td>
                <td>${row.plate_coef || `${dom.optAlphaa.value}/${dom.optBetaa.value}/${dom.optCaMax.value}`}</td>
            `;

            // 点击选中
            tr.addEventListener('click', () => {
                if (state.selectedLoadIndex === idx) {
                    state.selectedLoadIndex = -1;
                    tr.classList.remove('selected');
                } else {
                    state.selectedLoadIndex = idx;
                    tbody.querySelectorAll('tr').forEach(r => r.classList.remove('selected'));
                    tr.classList.add('selected');
                }
            });

            // 双击快速编辑
            tr.addEventListener('dblclick', () => {
                state.selectedLoadIndex = idx;
                openLoadModal(true);
            });

            tbody.appendChild(tr);
        });

        syncManualDeckOptions();
        saveCurrentToCache();
    }

    function syncManualDeckOptions() {
        const select = dom.manSelectDeck;
        select.innerHTML = '';
        if (state.loads.length === 0) {
            const opt = document.createElement('option');
            opt.value = "-1";
            opt.textContent = "暂无可用载荷工况";
            select.appendChild(opt);
            return;
        }

        state.loads.forEach((ld, idx) => {
            const opt = document.createElement('option');
            opt.value = idx.toString();
            opt.textContent = `工况${idx + 1}: ${ld.deck} (Q=${ld.Q}t, a1=${ld.a1}, b1=${ld.b1})`;
            select.appendChild(opt);
        });
    }

    // =========================================================================
    // 载荷编辑/新增弹窗 Modal
    // =========================================================================
    function openLoadModal(isEdit = false) {
        if (isEdit && state.selectedLoadIndex < 0) {
            showToast('请先点击选中需要编辑的载荷行', 'error');
            return;
        }

        dom.modalLoadTitle.textContent = isEdit ? '编辑甲板车轮载荷/工况' : '新增甲板车轮载荷/工况';

        if (isEdit) {
            const item = state.loads[state.selectedLoadIndex];
            dom.dlgDeck.value = item.deck || 'Deck 1';
            dom.dlgQ.value = item.Q ?? 25.0;
            dom.dlgN0.value = item.n0 ?? 2;
            dom.dlgA1.value = item.a1 ?? 250.0;
            dom.dlgB1.value = item.b1 ?? 150.0;
            dom.dlgReh.value = item.reh ? item.reh.toFixed(1) : dom.optReh.value;
            dom.dlgSigmahg.value = item.sigmahg ?? dom.optSigmahg.value;
            dom.dlgAz.value = item.az ?? dom.optAz.value;

            if (item.stiff_coef && item.stiff_coef.includes('/')) {
                const sp = item.stiff_coef.split('/');
                dom.dlgAlphas.value = sp[0];
                dom.dlgBetas.value = sp[1];
                dom.dlgCsMax.value = sp[2];
            } else {
                dom.dlgAlphas.value = dom.optAlphas.value;
                dom.dlgBetas.value = dom.optBetas.value;
                dom.dlgCsMax.value = dom.optCsMax.value;
            }

            if (item.plate_coef && item.plate_coef.includes('/')) {
                const pp = item.plate_coef.split('/');
                dom.dlgAlphaa.value = pp[0];
                dom.dlgBetaa.value = pp[1];
                dom.dlgCaMax.value = pp[2];
            } else {
                dom.dlgAlphaa.value = dom.optAlphaa.value;
                dom.dlgBetaa.value = dom.optBetaa.value;
                dom.dlgCaMax.value = dom.optCaMax.value;
            }
        } else {
            const existingDecks = Array.from(new Set(state.loads.map(l => l.deck)));
            const nextDeck = `Deck ${existingDecks.length + 1}`;
            dom.dlgDeck.value = nextDeck;
            dom.dlgQ.value = "25.0";
            dom.dlgN0.value = "2";
            dom.dlgA1.value = "250.0";
            dom.dlgB1.value = "150.0";
            dom.dlgReh.value = dom.optReh.value;
            dom.dlgSigmahg.value = dom.optSigmahg.value;
            dom.dlgAz.value = dom.optAz.value;
            dom.dlgAlphas.value = dom.optAlphas.value;
            dom.dlgBetas.value = dom.optBetas.value;
            dom.dlgCsMax.value = dom.optCsMax.value;
            dom.dlgAlphaa.value = dom.optAlphaa.value;
            dom.dlgBetaa.value = dom.optBetaa.value;
            dom.dlgCaMax.value = dom.optCaMax.value;
        }

        dom.modalLoad.classList.add('open');
    }

    function closeLoadModal() {
        dom.modalLoad.classList.remove('open');
    }

    function saveLoadFromModal() {
        const dname = dom.dlgDeck.value.trim();
        if (!dname) {
            showToast('甲板层名称不能为空', 'error');
            return;
        }

        const newItem = {
            deck: dname,
            Q: parseFloat(dom.dlgQ.value) || 25.0,
            n0: parseInt(dom.dlgN0.value) || 2,
            a1: parseFloat(dom.dlgA1.value) || 250.0,
            b1: parseFloat(dom.dlgB1.value) || 150.0,
            reh: parseFloat(dom.dlgReh.value) || 235.0,
            sigmahg: parseFloat(dom.dlgSigmahg.value) || 80.0,
            az: parseFloat(dom.dlgAz.value) || 4.5,
            stiff_coef: `${dom.dlgAlphas.value}/${dom.dlgBetas.value}/${dom.dlgCsMax.value}`,
            plate_coef: `${dom.dlgAlphaa.value}/${dom.dlgBetaa.value}/${dom.dlgCaMax.value}`
        };

        if (dom.modalLoadTitle.textContent.includes('编辑') && state.selectedLoadIndex >= 0) {
            state.loads[state.selectedLoadIndex] = newItem;
            showToast(`已成功修改工况: ${dname}`, 'success');
        } else {
            state.loads.push(newItem);
            showToast(`已成功新增工况: ${dname}`, 'success');
        }

        closeLoadModal();
        renderLoadsTable();
    }

    // =========================================================================
    // 遗传算法全局寻优 (GA Optimization)
    // =========================================================================
    async function startOptimization() {
        if (state.isOptimizing) return;
        if (state.loads.length === 0) {
            showToast('当前未添加任何有效的甲板车轮载荷，请先新增载荷数据', 'error');
            return;
        }

        const profile = gatherCurrentProfile();
        state.isOptimizing = true;
        setOptimizationBadge('⏳ 正在启动寻优计算进程...', 'running');
        dom.optProgressBox.style.display = 'block';
        dom.optProgressInner.style.width = '5%';
        dom.btnRunOptHeader.disabled = true;
        dom.btnRunOptHeader.textContent = '⏳ 正在寻优...';

        try {
            const resp = await api.startOptimization(profile.optimization);
            const jobId = resp.job_id;
            pollOptimizationJob(jobId);
        } catch (err) {
            state.isOptimizing = false;
            setOptimizationBadge(`❌ 启动失败: ${err.message}`, 'error');
            dom.optProgressBox.style.display = 'none';
            dom.btnRunOptHeader.disabled = false;
            dom.btnRunOptHeader.textContent = '⚡ 开始寻优计算';
            showToast(`启动寻优任务失败: ${err.message}`, 'error');
        }
    }

    function pollOptimizationJob(jobId) {
        if (state.pollTimer) clearInterval(state.pollTimer);

        state.pollTimer = setInterval(async () => {
            try {
                const statusResp = await api.getOptimizationStatus(jobId);
                if (statusResp.status === 'running') {
                    if (statusResp.progress_phase === 'initializing') {
                        setOptimizationBadge('⏳ 初始种群评估与包络匹配中...', 'running');
                        dom.optProgressInner.style.width = '15%';
                    } else if (statusResp.gen && statusResp.gen_max) {
                        const pct = Math.min(95, Math.round((statusResp.gen / statusResp.gen_max) * 90) + 10);
                        dom.optProgressInner.style.width = `${pct}%`;
                        const best = statusResp.best_mass ? `${statusResp.best_mass.toFixed(1)} kg/m` : '评估中';
                        setOptimizationBadge(`⏳ GA 迭代中: 第 ${statusResp.gen}/${statusResp.gen_max} 代 | 当前最优总重: ${best}`, 'running');
                    }
                } else if (statusResp.status === 'done') {
                    clearInterval(state.pollTimer);
                    state.pollTimer = null;
                    state.isOptimizing = false;
                    dom.optProgressInner.style.width = '100%';
                    setTimeout(() => { dom.optProgressBox.style.display = 'none'; }, 600);
                    dom.btnRunOptHeader.disabled = false;
                    dom.btnRunOptHeader.textContent = '⚡ 开始寻优计算';

                    const res = statusResp.result;
                    if (res && res.success) {
                        onOptimizationSuccess(res);
                    } else {
                        setOptimizationBadge(res ? res.badge_text : '❌ 未找到可行解', 'error');
                        showToast(res ? res.message : '优化未得到可行解', 'error');
                    }
                } else if (statusResp.status === 'error') {
                    clearInterval(state.pollTimer);
                    state.pollTimer = null;
                    state.isOptimizing = false;
                    dom.optProgressBox.style.display = 'none';
                    dom.btnRunOptHeader.disabled = false;
                    dom.btnRunOptHeader.textContent = '⚡ 开始寻优计算';
                    setOptimizationBadge(`❌ 计算异常: ${statusResp.error}`, 'error');
                    showToast(`计算异常: ${statusResp.error}`, 'error');
                }
            } catch (err) {
                console.error('轮询寻优任务异常:', err);
            }
        }, 500);
    }

    function onOptimizationSuccess(res) {
        state.optimizationResults = res;
        setOptimizationBadge(res.badge_text, 'success');
        if (dom.btnExportExcelCard) dom.btnExportExcelCard.disabled = false;

        // 填充候选方案下拉框
        dom.selectCandidate.innerHTML = '';
        res.candidates.forEach((cand, idx) => {
            const opt = document.createElement('option');
            opt.value = idx.toString();
            opt.textContent = `Rank ${cand.rank}: 跨距 l=${cand.l.toFixed(0)}mm, 间距 b=${cand.b.toFixed(0)}mm (总重=${cand.total_weight.toFixed(2)} kg/m)`;
            dom.selectCandidate.appendChild(opt);
        });

        state.activeCandidateIndex = 0;
        dom.selectCandidate.value = "0";
        renderCandidateDetails(0);
        showToast('寻优计算完成！已为您推荐 Top 最优构件组合', 'success');
    }

    function renderCandidateDetails(candidateIndex) {
        if (!state.optimizationResults || !state.optimizationResults.candidates[candidateIndex]) return;
        const cand = state.optimizationResults.candidates[candidateIndex];

        // 1. 刷新卡片推荐文本
        dom.recCardContent.textContent = cand.summary_lines.join('\n');

        // 2. 刷新包络表格
        const envBody = dom.tableEnvelopesBody;
        envBody.innerHTML = '';
        cand.envelopes.forEach(env => {
            const tr = document.createElement('tr');
            tr.innerHTML = `
                <td><strong>${escapeHtml(env.deck)}</strong></td>
                <td>${env.cases_count} 组工况</td>
                <td>${env.req_z_env.toFixed(1)}</td>
                <td><strong style="color: var(--primary);">${env.act_z.toFixed(1)}</strong></td>
                <td><strong>${env.safe_gross_thickness}</strong></td>
                <td>${env.safe_net_thickness}</td>
                <td><span class="tag-pass" style="font-size: 12px;">${escapeHtml(env.safe_stiffener)}</span></td>
                <td><strong>${env.safe_weight.toFixed(2)}</strong></td>
                <td>${env.perp_thickness}</td>
                <td>${env.para_thickness}</td>
            `;
            envBody.appendChild(tr);
        });

        // 3. 刷新工况明细表
        const casesBody = dom.tableCasesBody;
        casesBody.innerHTML = '';
        cand.cases.forEach(cs => {
            const tr = document.createElement('tr');
            tr.innerHTML = `
                <td>${cs.case_no}</td>
                <td><strong>${escapeHtml(cs.deck_level)}</strong></td>
                <td>${cs.Q.toFixed(1)}</td>
                <td>${cs.req_z.toFixed(1)}</td>
                <td>${cs.act_z.toFixed(1)}</td>
                <td>${cs.safe_thickness}</td>
                <td>${escapeHtml(cs.safe_stiffener)}</td>
                <td>${cs.safe_weight.toFixed(2)}</td>
                <td>${cs.perp_thickness}</td>
                <td>${escapeHtml(cs.perp_stiffener)}</td>
                <td>${cs.para_thickness}</td>
                <td>${escapeHtml(cs.para_stiffener)}</td>
            `;
            casesBody.appendChild(tr);
        });

        // 4. 刷新规范校核书 (Markdown 渲染与导出激活)
        if (dom.optMarkdownRaw) dom.optMarkdownRaw.value = cand.report;
        if (dom.optMarkdownRendered) {
            dom.optMarkdownRendered.innerHTML = (window.MarkdownRenderer && typeof window.MarkdownRenderer.render === 'function')
                ? window.MarkdownRenderer.render(cand.report)
                : escapeHtml(cand.report).replace(/\n/g, '<br>');
        }
        if (dom.btnExportDocxOpt) dom.btnExportDocxOpt.disabled = false;
        if (dom.btnExportMdOpt) dom.btnExportMdOpt.disabled = false;
        if (dom.btnCopyMdOpt) dom.btnCopyMdOpt.disabled = false;
    }

    function setOptimizationBadge(text, type = 'idle') {
        dom.optStatusBadge.className = `status-badge ${type}`;
        dom.optStatusText.textContent = text;
    }

    // =========================================================================
    // 手工/自定义截面规范校核 (Manual Check)
    // =========================================================================
    async function runManualCheck() {
        const l = parseFloat(dom.manL.value) || 2400.0;
        const b = parseFloat(dom.manB.value) || 600.0;
        const t_act = parseFloat(dom.manT.value) || 16.0;
        const bhw = parseFloat(dom.manBhw.value) || 200.0;
        const btw = parseFloat(dom.manBtw.value) || 10.0;
        const tc_plate = parseFloat(dom.manTcPlate.value) || 1.5;
        const tc_stiff = parseFloat(dom.manTcStiff.value) || 1.0;
        const D = parseFloat(dom.optD.value) || 30.0;
        const state_var = parseInt(dom.optState.value) || 1;
        const g = parseFloat(dom.optG.value) || 9.81;
        const az = parseFloat(dom.optAz.value) || 4.5;

        const selLoadIdx = parseInt(dom.manSelectDeck.value);
        const selLoad = (selLoadIdx >= 0 && selLoadIdx < state.loads.length) ? state.loads[selLoadIdx] : null;

        const payload = {
            l, b, t_act, bhw, btw, tc_plate, tc_stiff,
            D, state: state_var, g, az,
            selected_load: selLoad,
            global_reh: parseFloat(dom.optReh.value) || 235.0,
            global_sigmahg: parseFloat(dom.optSigmahg.value) || 80.0,
            global_alphas: parseFloat(dom.optAlphas.value) || 1.0,
            global_betas: parseFloat(dom.optBetas.value) || 0.95,
            global_cs_max: parseFloat(dom.optCsMax.value) || 0.85,
            global_alphaa: parseFloat(dom.optAlphaa.value) || 1.0,
            global_betaa: parseFloat(dom.optBetaa.value) || 1.90,
            global_ca_max: parseFloat(dom.optCaMax.value) || 1.80
        };

        dom.btnRunManual.disabled = true;
        dom.btnRunManual.textContent = '⏳ 校核计算中...';

        try {
            const resp = await api.checkManual(payload);
            dom.btnRunManual.disabled = false;
            dom.btnRunManual.textContent = '⚡ 执行自定义截面规范校核';

            dom.manStatusBadge.className = `status-badge ${resp.all_pass ? 'success' : 'error'}`;
            dom.manStatusText.textContent = resp.badge_text;

            // 渲染对比表格
            const tbody = dom.tableManResultsBody;
            tbody.innerHTML = '';
            resp.rows.forEach(r => {
                const tr = document.createElement('tr');
                tr.innerHTML = `
                    <td><strong>${escapeHtml(r.cond)}</strong></td>
                    <td>${r.req_Z.toFixed(2)}</td>
                    <td><strong style="color: var(--primary);">${r.act_Z.toFixed(2)}</strong></td>
                    <td><span class="${r.z_pass ? 'tag-pass' : 'tag-fail'}">${r.z_res}</span></td>
                    <td>${r.req_t.toFixed(2)}</td>
                    <td>${r.act_t_net.toFixed(1)} (毛${r.act_t_gross.toFixed(1)})</td>
                    <td><span class="${r.t_pass ? 'tag-pass' : 'tag-fail'}">${r.t_res}</span></td>
                `;
                tbody.appendChild(tr);
            });

            state.manualInput = payload;
            state.manualResponse = resp;

            if (dom.manMarkdownRaw) dom.manMarkdownRaw.value = resp.report;
            if (dom.manMarkdownRendered) {
                dom.manMarkdownRendered.innerHTML = (window.MarkdownRenderer && typeof window.MarkdownRenderer.render === 'function')
                    ? window.MarkdownRenderer.render(resp.report)
                    : escapeHtml(resp.report).replace(/\n/g, '<br>');
            }
            if (dom.btnExportDocxMan) dom.btnExportDocxMan.disabled = false;
            if (dom.btnExportMdMan) dom.btnExportMdMan.disabled = false;
            if (dom.btnCopyManReport) dom.btnCopyManReport.disabled = false;

            showToast('自定义截面规范校核完成', resp.all_pass ? 'success' : 'error');
            saveCurrentToCache();
        } catch (err) {
            dom.btnRunManual.disabled = false;
            dom.btnRunManual.textContent = '⚡ 执行自定义截面规范校核';
            dom.manStatusBadge.className = 'status-badge error';
            dom.manStatusText.textContent = `❌ 校核异常: ${err.message}`;
            showToast(`校核异常: ${err.message}`, 'error');
        }
    }

    // =========================================================================
    // 方案导出与导入 (JSON & Excel)
    // =========================================================================
    function handleExportProfile() {
        try {
            const profile = gatherCurrentProfile();
            const dateStr = new Date().toISOString().slice(0, 10).replace(/-/g, '');
            api.exportProfile(profile, `wheeldeck_profile_${dateStr}.json`);
            showToast('已导出方案配置文件，可保存至本地随时载入', 'success');
        } catch (e) {
            showToast(`导出方案失败: ${e.message}`, 'error');
        }
    }

    async function handleImportProfileFile(e) {
        const file = e.target.files[0];
        if (!file) return;
        try {
            const profile = await api.importProfile(file);
            applyProfileToForm(profile);
            showToast(`成功导入方案文件: ${file.name}`, 'success');
        } catch (err) {
            showToast(`导入方案异常: ${err.message}`, 'error');
        } finally {
            e.target.value = '';
        }
    }

    async function handleImportExcelFile(e) {
        const file = e.target.files[0];
        if (!file) return;
        try {
            const loads = await api.importExcelLoads(file);
            state.loads = loads;
            state.selectedLoadIndex = -1;
            renderLoadsTable();
            showToast(`成功从 ${file.name} 导入 ${loads.length} 组载荷数据`, 'success');
        } catch (err) {
            showToast(`导入表格失败: ${err.message}`, 'error');
        } finally {
            e.target.value = '';
        }
    }

    function handleExportExcelResults() {
        if (!state.optimizationResults || !state.optimizationResults.candidates || state.optimizationResults.candidates.length === 0) {
            showToast('当前暂无可导出的寻优结果，请先执行寻优计算', 'error');
            return;
        }
        try {
            const dateStr = new Date().toISOString().slice(0, 10).replace(/-/g, '');
            api.exportExcelResults(state.optimizationResults.candidates, `vehicle_deck_optimization_report_${dateStr}.xlsx`);
            showToast('已生成并开始下载 Excel 计算报告', 'success');
        } catch (e) {
            showToast(`导出 Excel 失败: ${e.message}`, 'error');
        }
    }

    function handleExportDocxOpt() {
        if (!state.optimizationResults || !state.optimizationResults.candidates || !state.optimizationResults.candidates[state.activeCandidateIndex]) {
            showToast('暂无寻优结果可导出 Word', 'error');
            return;
        }
        const cand = state.optimizationResults.candidates[state.activeCandidateIndex];
        const optInput = gatherCurrentProfile().optimization;
        const dateStr = new Date().toISOString().slice(0, 10).replace(/-/g, '');
        const filename = `车辆甲板构件寻优规范计算书_Rank${cand.rank}_${dateStr}.docx`;
        showToast('正在生成专业 Word 规范计算书...', 'info');
        api.exportDocx(cand, optInput, filename)
            .then(() => showToast('Word 计算书导出成功！', 'success'))
            .catch(err => showToast(`导出 Word 失败: ${err.message}`, 'error'));
    }

    function handleExportMdOpt() {
        if (!state.optimizationResults || !state.optimizationResults.candidates || !state.optimizationResults.candidates[state.activeCandidateIndex]) {
            showToast('暂无寻优结果可导出 Markdown', 'error');
            return;
        }
        const cand = state.optimizationResults.candidates[state.activeCandidateIndex];
        const dateStr = new Date().toISOString().slice(0, 10).replace(/-/g, '');
        const filename = `车辆甲板构件寻优规范计算书_Rank${cand.rank}_${dateStr}.md`;
        api.exportMarkdown(cand.report, filename)
            .then(() => showToast('Markdown 计算书导出成功！', 'success'))
            .catch(err => showToast(`导出 Markdown 失败: ${err.message}`, 'error'));
    }

    function handleCopyMdOpt() {
        const text = dom.optMarkdownRaw ? dom.optMarkdownRaw.value : '';
        if (!text) {
            showToast('暂无内容可复制', 'info');
            return;
        }
        navigator.clipboard.writeText(text).then(() => {
            showToast('计算书 Markdown 内容已复制至剪贴板', 'success');
        }).catch(() => {
            if (dom.optMarkdownRaw) {
                dom.optMarkdownRaw.select();
                document.execCommand('copy');
                showToast('计算书已复制至剪贴板', 'success');
            }
        });
    }

    function handleToggleViewOpt() {
        if (state.optViewMode === 'rendered') {
            state.optViewMode = 'raw';
            if (dom.optMarkdownRendered) dom.optMarkdownRendered.style.display = 'none';
            if (dom.optMarkdownRaw) dom.optMarkdownRaw.style.display = 'block';
            if (dom.btnToggleViewOpt) dom.btnToggleViewOpt.innerHTML = '👁️ 富文本视图';
        } else {
            state.optViewMode = 'rendered';
            if (dom.optMarkdownRendered) dom.optMarkdownRendered.style.display = 'block';
            if (dom.optMarkdownRaw) dom.optMarkdownRaw.style.display = 'none';
            if (dom.btnToggleViewOpt) dom.btnToggleViewOpt.innerHTML = '👁️ 切换源码';
        }
    }

    function handleExportDocxMan() {
        if (!state.manualInput || !state.manualResponse) {
            showToast('暂无自定义校核结果可导出 Word', 'error');
            return;
        }
        const dateStr = new Date().toISOString().slice(0, 10).replace(/-/g, '');
        const filename = `自定义截面车轮载荷校核书_${dateStr}.docx`;
        showToast('正在生成专业 Word 规范校核书...', 'info');
        api.exportManualDocx(state.manualInput, state.manualResponse, filename)
            .then(() => showToast('Word 校核书导出成功！', 'success'))
            .catch(err => showToast(`导出 Word 失败: ${err.message}`, 'error'));
    }

    function handleExportMdMan() {
        const text = dom.manMarkdownRaw ? dom.manMarkdownRaw.value : '';
        if (!text) {
            showToast('暂无校核结果可导出 Markdown', 'error');
            return;
        }
        const dateStr = new Date().toISOString().slice(0, 10).replace(/-/g, '');
        const filename = `自定义截面车轮载荷校核书_${dateStr}.md`;
        api.exportMarkdown(text, filename)
            .then(() => showToast('Markdown 校核书导出成功！', 'success'))
            .catch(err => showToast(`导出 Markdown 失败: ${err.message}`, 'error'));
    }

    function handleCopyManReport() {
        const text = dom.manMarkdownRaw ? dom.manMarkdownRaw.value : '';
        if (!text) {
            showToast('暂无内容可复制', 'info');
            return;
        }
        navigator.clipboard.writeText(text).then(() => {
            showToast('校核书 Markdown 内容已复制至剪贴板', 'success');
        }).catch(() => {
            if (dom.manMarkdownRaw) {
                dom.manMarkdownRaw.select();
                document.execCommand('copy');
                showToast('校核书已复制至剪贴板', 'success');
            }
        });
    }

    function handleToggleViewMan() {
        if (state.manViewMode === 'rendered') {
            state.manViewMode = 'raw';
            if (dom.manMarkdownRendered) dom.manMarkdownRendered.style.display = 'none';
            if (dom.manMarkdownRaw) dom.manMarkdownRaw.style.display = 'block';
            if (dom.btnToggleViewMan) dom.btnToggleViewMan.innerHTML = '👁️ 富文本视图';
        } else {
            state.manViewMode = 'rendered';
            if (dom.manMarkdownRendered) dom.manMarkdownRendered.style.display = 'block';
            if (dom.manMarkdownRaw) dom.manMarkdownRaw.style.display = 'none';
            if (dom.btnToggleViewMan) dom.btnToggleViewMan.innerHTML = '👁️ 切换源码';
        }
    }

    // =========================================================================
    // 事件监听绑定
    // =========================================================================
    function bindEvents() {
        // 主 Tab 切换
        dom.navTabs.forEach(btn => {
            btn.addEventListener('click', () => {
                dom.navTabs.forEach(b => b.classList.remove('active'));
                dom.tabPanes.forEach(p => p.classList.remove('active'));
                btn.classList.add('active');
                const targetId = btn.getAttribute('data-tab');
                const pane = document.getElementById(targetId);
                if (pane) pane.classList.add('active');
            });
        });

        // 结果次级 Tab 切换
        dom.subTabs.forEach(btn => {
            btn.addEventListener('click', () => {
                dom.subTabs.forEach(b => b.classList.remove('active'));
                dom.subTabPanes.forEach(p => p.classList.remove('active'));
                btn.classList.add('active');
                const targetSub = btn.getAttribute('data-subtab');
                const pane = document.getElementById(targetSub);
                if (pane) pane.classList.add('active');
            });
        });

        // 顶栏按钮
        dom.btnRunOptHeader.addEventListener('click', startOptimization);
        dom.btnExportProfile.addEventListener('click', handleExportProfile);
        dom.btnImportProfile.addEventListener('click', () => dom.inputProfileFile.click());
        dom.btnResetDefaults.addEventListener('click', loadDefaults);
        if (dom.btnExportExcelCard) {
            dom.btnExportExcelCard.addEventListener('click', handleExportExcelResults);
        }

        // 载荷表操作
        dom.btnAddLoad.addEventListener('click', () => openLoadModal(false));
        dom.btnEditLoad.addEventListener('click', () => openLoadModal(true));
        dom.btnDeleteLoad.addEventListener('click', () => {
            if (state.selectedLoadIndex < 0) {
                showToast('请先选中需要删除的载荷行', 'error');
                return;
            }
            const deleted = state.loads.splice(state.selectedLoadIndex, 1);
            state.selectedLoadIndex = -1;
            renderLoadsTable();
            showToast(`已删除工况: ${deleted[0].deck}`, 'info');
        });
        dom.btnImportExcel.addEventListener('click', () => dom.inputExcelFile.click());

        // 一键同步强度应力设置到表格
        dom.btnSyncAllRows.addEventListener('click', () => {
            if (state.loads.length === 0) {
                showToast('当前载荷表格为空，无需同步', 'info');
                return;
            }
            const reh = parseFloat(dom.optReh.value) || 235.0;
            const sig = parseFloat(dom.optSigmahg.value) || 80.0;
            const az = parseFloat(dom.optAz.value) || 4.5;
            const stiff = `${dom.optAlphas.value}/${dom.optBetas.value}/${dom.optCsMax.value}`;
            const plate = `${dom.optAlphaa.value}/${dom.optBetaa.value}/${dom.optCaMax.value}`;

            state.loads.forEach(item => {
                item.reh = reh;
                item.sigmahg = sig;
                item.az = az;
                item.stiff_coef = stiff;
                item.plate_coef = plate;
            });
            renderLoadsTable();
            showToast(`已将规范应力与材质参数同步至全部 ${state.loads.length} 行载荷`, 'success');
        });

        // 候选方案切换
        dom.selectCandidate.addEventListener('change', (e) => {
            const idx = parseInt(e.target.value);
            if (!isNaN(idx) && idx >= 0) {
                state.activeCandidateIndex = idx;
                renderCandidateDetails(idx);
            }
        });

        // Tab 1 规范计算书导出与交互
        if (dom.btnExportDocxOpt) {
            dom.btnExportDocxOpt.addEventListener('click', handleExportDocxOpt);
        }
        if (dom.btnExportMdOpt) {
            dom.btnExportMdOpt.addEventListener('click', handleExportMdOpt);
        }
        if (dom.btnCopyMdOpt) {
            dom.btnCopyMdOpt.addEventListener('click', handleCopyMdOpt);
        }
        if (dom.btnToggleViewOpt) {
            dom.btnToggleViewOpt.addEventListener('click', handleToggleViewOpt);
        }

        // Tab 2 规范校核书导出与交互
        if (dom.btnExportDocxMan) {
            dom.btnExportDocxMan.addEventListener('click', handleExportDocxMan);
        }
        if (dom.btnExportMdMan) {
            dom.btnExportMdMan.addEventListener('click', handleExportMdMan);
        }
        if (dom.btnCopyManReport) {
            dom.btnCopyManReport.addEventListener('click', handleCopyManReport);
        }
        if (dom.btnToggleViewMan) {
            dom.btnToggleViewMan.addEventListener('click', handleToggleViewMan);
        }

        // 手动校核执行
        dom.btnRunManual.addEventListener('click', runManualCheck);

        // 文件上传变更监听
        dom.inputProfileFile.addEventListener('change', handleImportProfileFile);
        dom.inputExcelFile.addEventListener('change', handleImportExcelFile);

        // 弹窗关闭与保存
        dom.btnModalClose.addEventListener('click', closeLoadModal);
        dom.btnModalCancel.addEventListener('click', closeLoadModal);
        dom.btnModalSave.addEventListener('click', saveLoadFromModal);

        // 监听所有输入变动并自动保存至本地缓存
        document.querySelectorAll('.form-control').forEach(ctrl => {
            ctrl.addEventListener('change', saveCurrentToCache);
        });

        // 工况变化联动自动推荐系数
        dom.optState.addEventListener('change', (e) => {
            if (e.target.value === "1") {
                dom.optBetas.value = "0.95";
                dom.optBetaa.value = "1.90";
            } else {
                dom.optBetas.value = "1.10";
                dom.optBetaa.value = "2.00";
            }
            saveCurrentToCache();
        });
    }

    function escapeHtml(text) {
        if (!text) return '';
        return text.toString()
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;")
            .replace(/'/g, "&#039;");
    }

    // 启动前端应用
    window.addEventListener('DOMContentLoaded', initApp);
})();

