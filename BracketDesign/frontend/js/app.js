/**
 * BracketDesign Frontend Controller
 * DNV-RU-SHIP Pt.3 Ch.3 Sec.6, Sec.7 & Ch.10
 */

document.addEventListener('DOMContentLoaded', () => {
    // 1. 服务健康检测
    checkHealth();

    // 2. 初始化母型船主尺度同步
    initGlobalSyncBar();

    // 3. Tab 标签切换绑定
    initTabs();

    // 4. 表单提交与计算绑定
    initForms();

    // 5. 桌面端对齐功能 (复选框联动、型材切换、动态注释与圆整/厚度弹窗)
    initDesktopFeatures();

    // 6. 截面型材动态联动显隐 (Tab 4)
    initProfileSync();

    // 7. 批量操作与拖拽上传
    initBatch();

    // 8. 导出报告绑定 (Markdown / Word)
    initExportButtons();

    // 9. 规范图解帮助弹窗
    initSchematicModal();

    // 10. 顶部顶栏快捷操作
    initTopActions();

    // 11. 全局静态公式就地渲染 (DNV 厚度弹窗、屈曲帮助弹窗等)
    if (window.renderMathInElement) {
        window.renderMathInElement(document.getElementById('modal-dnv-thickness-def'));
        window.renderMathInElement(document.getElementById('modal-buckling-help'));
    }
});

// 全局计算与批量结果缓存
const currentResults = {};
const batchResults = {};
const batchViews = {
    end_bracket: 'transposed',
    bracket_check: 'transposed',
    tripping_bracket: 'transposed',
    section_properties: 'transposed',
};

// =============================================================================
// 1. 健康检测与全局同步
// =============================================================================

async function checkHealth() {
    const statusEl = document.getElementById('service-status');
    try {
        const res = await window.BracketApi.getHealth();
        if (res && res.status === 'healthy') {
            statusEl.textContent = '● 服务运行中 (Port 8016)';
            statusEl.className = 'status-badge status-success';
        } else {
            statusEl.textContent = '○ 服务状态未知';
            statusEl.className = 'status-badge status-warning';
        }
    } catch (e) {
        statusEl.textContent = '✕ 服务不可达';
        statusEl.className = 'status-badge status-danger';
    }
}

function calculateMaterialK(reh) {
    if (reh <= 235) return 1.0;
    if (reh <= 315) return 1.0 - (reh - 235) * (1.0 - 0.78) / (315 - 235);
    if (reh <= 355) return 0.78 - (reh - 315) * (0.78 - 0.72) / (355 - 315);
    if (reh <= 390) return 0.72 - (reh - 355) * (0.72 - 0.68) / (390 - 355);
    return 0.68 - (reh - 390) * (0.68 - 0.62) / (460 - 390);
}

function initGlobalSyncBar() {
    const syncReh = document.getElementById('sync-ReH');
    const syncK = document.getElementById('sync-k');
    const syncL = document.getElementById('sync-L');
    const syncTc = document.getElementById('sync-tc');
    const btnSyncAll = document.getElementById('btn-sync-all');

    if (syncReh && syncK) {
        syncReh.addEventListener('input', () => {
            const val = parseFloat(syncReh.value) || 235.0;
            syncK.value = calculateMaterialK(val).toFixed(3);
        });
    }

    if (btnSyncAll) {
        btnSyncAll.addEventListener('click', () => {
            const lVal = parseFloat(syncL.value) || 200.0;
            const rehVal = parseFloat(syncReh.value) || 235.0;
            const tcVal = parseFloat(syncTc.value) || 1.5;

            // 1. 端部肘板
            setVal('eb-L', lVal);
            setVal('eb-common-reh', String(Math.round(rehVal)));
            setVal('eb-bracket_reh', String(Math.round(rehVal)));
            setVal('eb-corrosion_margin', tcVal);

            // 2. 现有校核
            setVal('bc-L', lVal);
            setVal('bc-bracket_reh', String(Math.round(rehVal)));
            setVal('bc-corrosion_margin', tcVal);

            // 3. 防倾肘板
            setVal('tb-rule_length', lVal);
            setVal('tb-total_corrosion_addition', tcVal);

            alert(`✅ 已成功将母型船参数同步至各子模块！\n船长 L = ${lVal} m\n屈服极限 ReH = ${rehVal} N/mm²\n腐蚀裕量 tc = ${tcVal} mm`);
        });
    }
}

function setVal(id, val) {
    const el = document.getElementById(id);
    if (el) el.value = val;
}

// =============================================================================
// 2. Tab 切换
// =============================================================================

function getActiveTab() {
    const activeBtn = document.querySelector('.nav-tab-item.active');
    return activeBtn ? activeBtn.dataset.tab : 'end-bracket';
}

function initTabs() {
    const btns = document.querySelectorAll('.nav-tab-item');
    const panes = document.querySelectorAll('.tab-pane');

    btns.forEach(btn => {
        btn.addEventListener('click', () => {
            const target = btn.dataset.tab;
            btns.forEach(b => b.classList.remove('active'));
            panes.forEach(p => p.classList.remove('active'));

            btn.classList.add('active');
            const targetPane = document.getElementById(`tab-${target}`);
            if (targetPane) targetPane.classList.add('active');
        });
    });

    // Sub-tabs 切换 (规范计算书 vs 关键指标表格)
    document.querySelectorAll('.sub-tab-btn').forEach(btn => {
        btn.addEventListener('click', () => {
            const parent = btn.closest('.card-body');
            if (!parent) return;
            parent.querySelectorAll('.sub-tab-btn').forEach(b => b.classList.remove('active'));
            parent.querySelectorAll('.sub-tab-content').forEach(c => c.classList.remove('active'));

            btn.classList.add('active');
            const targetContent = document.getElementById(btn.dataset.target);
            if (targetContent) targetContent.classList.add('active');
        });
    });
}

// =============================================================================
// 3. 截面型材动态联动显隐 (Tab 4)
// =============================================================================

function initProfileSync() {
    const ptypeSelect = document.getElementById('sp-ptype');
    const flangeRow = document.getElementById('row-sp-flange');
    if (!ptypeSelect || !flangeRow) return;

    function sync() {
        const val = ptypeSelect.value;
        if (val === 'HP Bulb' || val === 'Flat Bar') {
            flangeRow.style.display = 'none';
        } else {
            flangeRow.style.display = 'grid';
        }
    }

    ptypeSelect.addEventListener('change', sync);
    sync();
}

// =============================================================================
// 4. 客户端极速截面积分与实时反馈 (DNV Pt.3 Ch.3 Sec.7)
// =============================================================================

function computeSectionZ(ptype, hw, tw, bf, tf, b, tp) {
    hw = parseFloat(hw) || 240.0;
    tw = parseFloat(tw) || 10.0;
    bf = parseFloat(bf) || 100.0;
    tf = parseFloat(tf) || 10.0;
    b = parseFloat(b) || 800.0;
    tp = parseFloat(tp) || 12.0;

    let h_w = hw, t_w = tw, b_f = bf, t_f = tf;
    if (ptype === 'Bulb bars' || ptype === 'HP Bulb' || ptype.includes('球扁钢')) {
        h_w = hw - hw / 9.2 + 2.0;
        const alpha = (hw <= 120.0) ? (1.1 + Math.pow(120.0 - hw, 2) / 3000.0) : 1.0;
        b_f = alpha * (tw + hw / 6.7 - 2.0);
        t_f = hw / 9.2 - 2.0;
    } else if (ptype === 'Flat bars' || ptype === 'Flat Bar' || ptype.includes('扁钢')) {
        b_f = 0.0;
        t_f = 0.0;
    }

    const A_p = b * tp;
    const y_p = tp / 2.0;
    const I_p = (b * Math.pow(tp, 3)) / 12.0;

    const A_w = t_w * h_w;
    const y_w = tp + h_w / 2.0;
    const I_w = (t_w * Math.pow(h_w, 3)) / 12.0;

    const A_f = b_f * t_f;
    const y_f = tp + h_w + t_f / 2.0;
    const I_f = (b_f * Math.pow(t_f, 3)) / 12.0;

    const A_tot = A_p + A_w + A_f;
    const y_na = (A_p * y_p + A_w * y_w + A_f * y_f) / (A_tot || 1.0);

    const I_tot = (I_p + A_p * Math.pow(y_p - y_na, 2)) +
                  (I_w + A_w * Math.pow(y_w - y_na, 2)) +
                  (I_f + A_f * Math.pow(y_f - y_na, 2));

    const total_height = tp + h_w + t_f;
    const dist_top = Math.max(1.0, total_height - y_na);
    const W_top = (I_tot / dist_top) * 1e-3;

    return {
        z_cm3: Math.round(W_top * 10) / 10,
        iy_cm4: Math.round((I_tot * 1e-4) * 10) / 10,
        y_na_mm: Math.round(y_na * 10) / 10
    };
}

// =============================================================================
// 5. 桌面端对齐功能 (复选框联动、型材切换、动态注释与圆整/厚度弹窗)
// =============================================================================

function initDesktopFeatures() {
    // -------------------------------------------------------------------------
    // 5.1 Tab 1: 端部肘板控件联动
    // -------------------------------------------------------------------------
    const ebCompBuckling = document.getElementById('eb-apply_compression_buckling');
    const ebCompNote = document.getElementById('eb-compression-note');
    if (ebCompBuckling && ebCompNote) {
        ebCompBuckling.addEventListener('change', () => {
            if (ebCompBuckling.checked) {
                ebCompNote.textContent = '已假定为受压状态；计入 DNV 规范肘板受压屈曲厚度要求。';
                ebCompNote.style.borderLeftColor = '#3b82f6';
                ebCompNote.style.color = '#334155';
            } else {
                ebCompNote.textContent = '未计入受压屈曲厚度；仅按构件位置及连接最小厚度设计。';
                ebCompNote.style.borderLeftColor = '#eab308';
                ebCompNote.style.color = '#854d0e';
            }
        });
    }

    const ebSameMat = document.getElementById('eb-same_material');
    const ebCommonBox = document.getElementById('eb-common-material-box');
    const ebSepBox = document.getElementById('eb-separate-material-box');
    if (ebSameMat && ebCommonBox && ebSepBox) {
        ebSameMat.addEventListener('change', () => {
            if (ebSameMat.checked) {
                ebCommonBox.style.display = 'block';
                ebSepBox.style.display = 'none';
            } else {
                ebCommonBox.style.display = 'none';
                ebSepBox.style.display = 'block';
            }
        });
    }

    const ebZSource = document.getElementById('eb-z_source');
    const ebZReqFrame = document.getElementById('eb-z-required-frame');
    const ebZActFrame = document.getElementById('eb-z-actual-frame');
    if (ebZSource && ebZReqFrame && ebZActFrame) {
        ebZSource.addEventListener('change', () => {
            if (ebZSource.checked) {
                ebZReqFrame.style.display = 'block';
                ebZActFrame.style.display = 'none';
            } else {
                ebZReqFrame.style.display = 'none';
                ebZActFrame.style.display = 'block';
                updateEbCalculatedZ();
            }
        });
    }

    const ebStfType = document.getElementById('eb-stiffener_type');
    const ebProfileImg = document.getElementById('eb-profile-img');
    const ebProfileLabel = document.getElementById('eb-profile-img-label');
    const groupEbBf = document.getElementById('group-eb-bf');
    const groupEbTf = document.getElementById('group-eb-tf');

    function updateEbProfileImage() {
        if (!ebStfType || !ebProfileImg) return;
        const val = ebStfType.value;
        const map = {
            'Bulb bars': { img: 'images/Bulb.png', label: '球扁钢截面 (Bulb)', flange: true },
            'Flat bars': { img: 'images/FB.png', label: '扁钢截面 (Flat Bar)', flange: false },
            'Angle, L2, L3 bars': { img: 'images/angle.png', label: '角钢截面 (Angle)', flange: true },
            'T-bars': { img: 'images/Tbar.png', label: 'T型钢截面 (T-bar)', flange: true },
        };
        const item = map[val] || map['Bulb bars'];
        ebProfileImg.src = item.img;
        if (ebProfileLabel) ebProfileLabel.textContent = item.label;
        if (groupEbBf) groupEbBf.style.display = item.flange ? 'block' : 'none';
        if (groupEbTf) groupEbTf.style.display = item.flange ? 'block' : 'none';
        updateEbCalculatedZ();
    }

    function updateEbCalculatedZ() {
        if (!ebStfType) return;
        const ptype = ebStfType.value;
        const hw = document.getElementById('eb-hw')?.value || 240;
        const tw = document.getElementById('eb-tw')?.value || 10;
        const bf = document.getElementById('eb-bf')?.value || 100;
        const tf = document.getElementById('eb-tf')?.value || 10;
        const b = document.getElementById('eb-b')?.value || 800;
        const tp = document.getElementById('eb-tp')?.value || 12;

        const res = computeSectionZ(ptype, hw, tw, bf, tf, b, tp);
        const zEl = document.getElementById('eb-display-calc-z');
        const iyEl = document.getElementById('eb-display-calc-iy');
        if (zEl) zEl.textContent = res.z_cm3 + ' cm³';
        if (iyEl) iyEl.textContent = res.iy_cm4 + ' cm⁴';
    }

    if (ebStfType) {
        ebStfType.addEventListener('change', updateEbProfileImage);
    }
    ['eb-hw', 'eb-tw', 'eb-bf', 'eb-tf', 'eb-b', 'eb-tp'].forEach(id => {
        const el = document.getElementById(id);
        if (el) el.addEventListener('input', updateEbCalculatedZ);
    });

    const ebConnType = document.getElementById('eb-connection_type');
    const ebConnImg = document.getElementById('eb-conn-img');
    const ebConnDesc = document.getElementById('eb-conn-desc');
    if (ebConnType && ebConnImg && ebConnDesc) {
        ebConnType.addEventListener('change', () => {
            if (ebConnType.value === 'c') {
                ebConnImg.src = 'images/End_bracket_connection/c.png';
                ebConnDesc.textContent = 'The stiffener web is aligned with the supporting member and its end is supported. Minimum bracket arm lbkt ≥ 1.8 hstf.';
            } else {
                ebConnImg.src = 'images/End_bracket_connection/d.png';
                ebConnDesc.textContent = 'The stiffener is continuous through the supporting member or a backing bracket is fitted. Minimum bracket arm lbkt ≥ 2.2 hstf.';
            }
        });
    }

    // 腐蚀裕量与附加储备实时更新已算结果
    function updateLiveThicknessResults() {
        const cached = currentResults['end_bracket'];
        if (!cached || !cached.result) return;
        const tnet = cached.result.t_net_required_mm || 0.0;
        const tc = parseFloat(document.getElementById('eb-corrosion_margin')?.value) || 0.0;
        const vol = parseFloat(document.getElementById('eb-vol_addition')?.value) || 0.0;

        const rawGross = Math.min(tnet + tc, 1.25 * tnet);
        const tgr = Math.ceil(rawGross * 2.0) / 2.0;
        const tasbuilt = tgr + vol;

        const tgrEl = document.getElementById('res-tgr');
        const tasbuiltEl = document.getElementById('res-tasbuilt');
        const noteEl = document.getElementById('res-tasbuilt-note');

        if (tgrEl) tgrEl.value = tgr.toFixed(1) + ' mm';
        if (tasbuiltEl) tasbuiltEl.value = tasbuilt.toFixed(1) + ' mm';
        if (noteEl) noteEl.textContent = `最小完工厚度要求 = DNV 规范毛厚度 ${tgr.toFixed(2)} + 附加设计储备 ${vol.toFixed(2)} = ${tasbuilt.toFixed(2)} mm。`;
    }

    document.getElementById('eb-corrosion_margin')?.addEventListener('input', updateLiveThicknessResults);
    document.getElementById('eb-vol_addition')?.addEventListener('input', updateLiveThicknessResults);

    // -------------------------------------------------------------------------
    // 5.2 模态弹窗绑定 (DNV 厚度说明、实际圆整设计、屈曲帮助)
    // -------------------------------------------------------------------------
    setupModal('btn-open-dnv-thickness-def', 'btn-close-thickness-def', 'modal-dnv-thickness-def');
    setupModal('btn-eb-buckling-help', 'btn-close-buckling-help', 'modal-buckling-help');

    const btnOpenRounded = document.getElementById('btn-open-rounded-design');
    const modalRounded = document.getElementById('modal-rounded-design');
    const btnCloseRounded = document.getElementById('btn-close-rounded-design');
    const btnRecalcRounded = document.getElementById('btn-recalc-rounded');

    if (btnOpenRounded && modalRounded) {
        btnOpenRounded.addEventListener('click', () => {
            const cached = currentResults['end_bracket'];
            if (cached && cached.result && cached.result.rounded_design) {
                updateRoundedModalUI(cached.result.rounded_design);
            } else {
                // 如果尚未计算，自动触发一次圆整计算
                recalcRoundedDesign();
            }
            modalRounded.classList.add('active');
        });
    }

    if (btnCloseRounded && modalRounded) {
        btnCloseRounded.addEventListener('click', () => modalRounded.classList.remove('active'));
    }

    if (btnRecalcRounded) {
        btnRecalcRounded.addEventListener('click', recalcRoundedDesign);
    }

    async function recalcRoundedDesign() {
        const formEnd = document.getElementById('form-end-bracket');
        if (!formEnd) return;
        const isDirectZ = document.getElementById('eb-z_source').checked;
        const isSameMat = document.getElementById('eb-same_material').checked;
        const commonReh = parseFloat(document.getElementById('eb-common-reh').value) || 235.0;
        const sepReh = parseFloat(document.getElementById('eb-bracket-reh').value) || 235.0;

        const payload = {
            input_data: {
                L: parseFloat(document.getElementById('eb-L').value) || 200.0,
                location: document.getElementById('eb-location').value,
                smaller_stiffener_to_primary: document.getElementById('eb-smaller_stiffener_to_primary').checked,
                apply_compression_buckling: document.getElementById('eb-apply_compression_buckling').checked,
                same_material: isSameMat,
                bracket_reh: isSameMat ? commonReh : sepReh,
                stiffener_reh: isSameMat ? commonReh : (parseFloat(document.getElementById('eb-stiffener-reh')?.value) || commonReh),
                edge_reh: isSameMat ? commonReh : (parseFloat(document.getElementById('eb-edge-reh')?.value) || commonReh),
                z_source: isDirectZ ? 'required' : 'actual',
                section_modulus: parseFloat(document.getElementById('eb-section_modulus').value) || 380.0,
                hstf: parseFloat(document.getElementById('eb-hstf').value) || 240.0,
                tw_net: parseFloat(document.getElementById('eb-tw_net').value) || 10.0,
                stiffener_type: document.getElementById('eb-stiffener_type').value,
                b: parseFloat(document.getElementById('eb-b').value) || 800.0,
                tp: parseFloat(document.getElementById('eb-tp').value) || 12.0,
                hw: parseFloat(document.getElementById('eb-hw').value) || 240.0,
                tw: parseFloat(document.getElementById('eb-tw').value) || 10.0,
                bf: parseFloat(document.getElementById('eb-bf').value) || 100.0,
                tf: parseFloat(document.getElementById('eb-tf').value) || 10.0,
                connection_type: document.getElementById('eb-connection_type').value,
                bracket_edge: document.getElementById('eb-bracket_edge').value,
                edge_stiffener_type: document.getElementById('eb-edge_stiffener_type').value,
                extension_factor: parseFloat(document.getElementById('eb-extension_factor').value) || 1.0,
                corrosion_margin: parseFloat(document.getElementById('eb-corrosion_margin').value) || 1.5,
                vol_addition: parseFloat(document.getElementById('eb-vol_addition').value) || 0.0,
            },
            arm_increment: parseFloat(document.getElementById('rd-inc-arm').value) || 5.0,
            thickness_increment: parseFloat(document.getElementById('rd-inc-thick').value) || 0.5,
            edge_height_increment: parseFloat(document.getElementById('rd-inc-edge-h').value) || 5.0,
            edge_thickness_increment: parseFloat(document.getElementById('rd-inc-edge-t').value) || 0.5,
        };

        const note = document.getElementById('rd-summary-note');
        if (note) note.textContent = '⏳ 正在重新执行工程圆整迭代复核...';

        try {
            const res = await window.BracketApi.calculateRoundedDesign(payload);
            if (res && res.data) {
                updateRoundedModalUI(res.data);
            }
        } catch (e) {
            if (note) note.innerHTML = `<span style="color:#dc2626;">❌ 圆整计算失败: ${e.message}</span>`;
        }
    }

    // -------------------------------------------------------------------------
    // 5.3 Tab 2: 从端部肘板模块载入基准
    // -------------------------------------------------------------------------
    const btnLoadTab1 = document.getElementById('btn-load-basis-from-tab1');
    if (btnLoadTab1) {
        btnLoadTab1.addEventListener('click', () => {
            const lVal = document.getElementById('eb-L')?.value || 200.0;
            const locVal = document.getElementById('eb-location')?.value || 'Other structure';
            const connVal = document.getElementById('eb-connection_type')?.value || 'c';
            const smallerVal = document.getElementById('eb-smaller_stiffener_to_primary')?.checked || false;
            const compVal = document.getElementById('eb-apply_compression_buckling')?.checked || true;
            const rehVal = document.getElementById('eb-common-reh')?.value || '235';
            const tcVal = document.getElementById('eb-corrosion_margin')?.value || 1.5;
            const volVal = document.getElementById('eb-vol_addition')?.value || 0.0;
            const qVal = document.getElementById('eb-extension_factor')?.value || 1.0;

            const isDirectZ = document.getElementById('eb-z_source')?.checked || false;
            const zVal = document.getElementById('eb-section_modulus')?.value || 380.0;
            const hstfVal = document.getElementById('eb-hstf')?.value || 240.0;

            setVal('bc-L', lVal);
            setVal('bc-location', locVal);
            setVal('bc-connection_type', connVal);
            document.getElementById('bc-smaller_stiffener_to_primary').checked = smallerVal;
            document.getElementById('bc-apply_compression_buckling').checked = compVal;
            setVal('bc-bracket_reh', rehVal);
            setVal('bc-corrosion_margin', tcVal);
            setVal('bc-vol_addition', volVal);
            setVal('bc-extension_factor', qVal);

            document.getElementById('bc-z_source').checked = isDirectZ;
            setVal('bc-section_modulus', zVal);
            setVal('bc-hstf', hstfVal);

            const cached = currentResults['end_bracket'];
            if (cached && cached.result) {
                setVal('bc-actual_arm', cached.result.recommended_arm_lbkt_mm);
                setVal('bc-actual_thickness', cached.result.t_gross_required_mm);
            }

            alert('✅ 已成功从端部肘板设计模块载入基准与实际几何参数！');
        });
    }

    const bcZSource = document.getElementById('bc-z_source');
    const bcZReqFrame = document.getElementById('bc-z-required-frame');
    const bcZActFrame = document.getElementById('bc-z-actual-frame');
    if (bcZSource && bcZReqFrame && bcZActFrame) {
        bcZSource.addEventListener('change', () => {
            if (bcZSource.checked) {
                bcZReqFrame.style.display = 'block';
                bcZActFrame.style.display = 'none';
            } else {
                bcZReqFrame.style.display = 'none';
                bcZActFrame.style.display = 'block';
                updateBcCalculatedZ();
            }
        });
    }

    function updateBcCalculatedZ() {
        const ptype = document.getElementById('bc-stiffener_type')?.value || 'Bulb bars';
        const hw = document.getElementById('bc-hw')?.value || 240;
        const tw = document.getElementById('bc-tw')?.value || 10;
        const bf = document.getElementById('bc-bf')?.value || 100;
        const tf = document.getElementById('bc-tf')?.value || 10;
        const b = document.getElementById('bc-b')?.value || 800;
        const tp = document.getElementById('bc-tp')?.value || 12;

        const res = computeSectionZ(ptype, hw, tw, bf, tf, b, tp);
        const zEl = document.getElementById('bc-display-calc-z');
        if (zEl) zEl.textContent = res.z_cm3 + ' cm³';
    }

    ['bc-stiffener_type', 'bc-hw', 'bc-tw', 'bc-bf', 'bc-tf', 'bc-b', 'bc-tp'].forEach(id => {
        const el = document.getElementById(id);
        if (el) el.addEventListener('input', updateBcCalculatedZ);
        if (el) el.addEventListener('change', updateBcCalculatedZ);
    });
}

function setupModal(openBtnId, closeBtnId, modalId) {
    const btnOpen = document.getElementById(openBtnId);
    const btnClose = document.getElementById(closeBtnId);
    const modal = document.getElementById(modalId);
    if (btnOpen && modal) {
        btnOpen.addEventListener('click', () => {
            modal.classList.add('active');
            if (window.renderMathInElement) {
                window.renderMathInElement(modal);
            }
        });
    }
    if (btnClose && modal) {
        btnClose.addEventListener('click', () => modal.classList.remove('active'));
    }
    if (modal) {
        modal.addEventListener('click', (e) => {
            if (e.target === modal) modal.classList.remove('active');
        });
    }
}

function updateRoundedModalUI(rd) {
    if (!rd) return;
    const setF = (id, val) => {
        const el = document.getElementById(id);
        if (el) el.value = (val !== undefined && val !== null ? val : '-') + ' mm';
    };

    setF('rd-res-lbkt', rd.adopted_lbkt_mm);
    setF('rd-res-tb-gr', rd.adopted_gross_thickness_mm);
    setF('rd-res-arm-x', rd.adopted_support_arm_x_mm);
    setF('rd-res-ext-y', rd.adopted_stiffener_extension_y_mm);
    setF('rd-res-lb', rd.adopted_free_edge_lb_mm);
    setF('rd-res-db', rd.adopted_bracket_depth_db_mm);
    setF('rd-res-tb-net', rd.adopted_net_thickness_mm);

    const edgeEl = document.getElementById('rd-res-edge');
    if (edgeEl) {
        if (rd.has_edge_reinforcement) {
            edgeEl.value = `${rd.edge_hw_gross_mm || rd.edge_hw_net_mm} × ${rd.edge_tw_gross_mm || rd.edge_tw_net_mm} mm`;
        } else {
            edgeEl.value = '平边无加强';
        }
    }

    const badge = document.getElementById('rd-overall-badge');
    if (badge) {
        badge.className = rd.overall_pass ? 'tag-pass' : 'tag-fail';
        badge.textContent = rd.overall_pass ? 'PASS' : 'FAIL';
    }

    const note = document.getElementById('rd-summary-note');
    if (note) {
        note.innerHTML = `迭代收敛：经过 <strong>${rd.iterations || 1}</strong> 轮循环迭代收敛。<br>判定详情: ${rd.check_summary || '各项几何与厚度约束全部合格'}`;
    }
}

// =============================================================================
// 6. 表单提交与计算
// =============================================================================

function initForms() {
    // 1. 端部肘板推荐设计
    const formEnd = document.getElementById('form-end-bracket');
    if (formEnd) {
        formEnd.addEventListener('submit', async (e) => {
            e.preventDefault();
            const isDirectZ = document.getElementById('eb-z_source').checked;
            const isSameMat = document.getElementById('eb-same_material').checked;
            const commonReh = parseFloat(document.getElementById('eb-common-reh').value) || 235.0;
            const sepReh = parseFloat(document.getElementById('eb-bracket-reh').value) || 235.0;

            const data = {
                L: parseFloat(document.getElementById('eb-L').value) || 200.0,
                location: document.getElementById('eb-location').value,
                smaller_stiffener_to_primary: document.getElementById('eb-smaller_stiffener_to_primary').checked,
                apply_compression_buckling: document.getElementById('eb-apply_compression_buckling').checked,
                same_material: isSameMat,
                bracket_reh: isSameMat ? commonReh : sepReh,
                stiffener_reh: isSameMat ? commonReh : (parseFloat(document.getElementById('eb-stiffener-reh')?.value) || commonReh),
                edge_reh: isSameMat ? commonReh : (parseFloat(document.getElementById('eb-edge-reh')?.value) || commonReh),
                z_source: isDirectZ ? 'required' : 'actual',
                section_modulus: parseFloat(document.getElementById('eb-section_modulus').value) || 380.0,
                hstf: parseFloat(document.getElementById('eb-hstf').value) || 240.0,
                tw_net: parseFloat(document.getElementById('eb-tw_net').value) || 10.0,
                stiffener_type: document.getElementById('eb-stiffener_type').value,
                b: parseFloat(document.getElementById('eb-b').value) || 800.0,
                tp: parseFloat(document.getElementById('eb-tp').value) || 12.0,
                hw: parseFloat(document.getElementById('eb-hw').value) || 240.0,
                tw: parseFloat(document.getElementById('eb-tw').value) || 10.0,
                bf: parseFloat(document.getElementById('eb-bf').value) || 100.0,
                tf: parseFloat(document.getElementById('eb-tf').value) || 10.0,
                connection_type: document.getElementById('eb-connection_type').value,
                bracket_edge: document.getElementById('eb-bracket_edge').value,
                edge_stiffener_type: document.getElementById('eb-edge_stiffener_type').value,
                extension_factor: parseFloat(document.getElementById('eb-extension_factor').value) || 1.0,
                corrosion_margin: parseFloat(document.getElementById('eb-corrosion_margin').value) || 1.5,
                vol_addition: parseFloat(document.getElementById('eb-vol_addition').value) || 0.0,
            };

            const summaryEl = document.getElementById('result-summary-end-bracket');
            const reportEl = document.getElementById('report-container-end-bracket');
            summaryEl.innerHTML = '⏳ 正在计算 DNV 端部肘板几何与板厚推荐值...';
            summaryEl.className = 'result-badge badge-info';

            try {
                const res = await window.BracketApi.calculate('end-bracket', data);
                currentResults['end_bracket'] = {
                    input: data,
                    result: res.data,
                    markdown: res.markdown_report
                };

                // 更新圆整弹窗数据
                if (res.data.rounded_design) {
                    updateRoundedModalUI(res.data.rounded_design);
                }

                summaryEl.className = 'result-badge badge-pass';
                summaryEl.innerHTML = `🚀 推荐设计臂长: <strong>lbkt = ${res.data.recommended_arm_lbkt_mm} mm</strong> | 推荐毛板厚: <strong>t = ${res.data.t_gross_required_mm} mm</strong> (净厚要求 ${res.data.t_net_required_mm} mm) | 完工厚度: <strong>${res.data.t_as_built_min_mm} mm</strong>`;

                renderMarkdown(res.markdown_report, reportEl);
                renderMetricsTable('end_bracket', res.data, document.getElementById('metrics-container-end-bracket'));
            } catch (err) {
                summaryEl.className = 'result-badge badge-fail';
                summaryEl.innerHTML = `❌ 计算失败: ${err.message}`;
            }
        });
    }

    // 2. 现有肘板合规校核
    const formCheck = document.getElementById('form-bracket-check');
    if (formCheck) {
        formCheck.addEventListener('submit', async (e) => {
            e.preventDefault();
            const isDirectZ = document.getElementById('bc-z_source').checked;
            const data = {
                L: parseFloat(document.getElementById('bc-L').value) || 200.0,
                location: document.getElementById('bc-location').value,
                smaller_stiffener_to_primary: document.getElementById('bc-smaller_stiffener_to_primary').checked,
                apply_compression_buckling: document.getElementById('bc-apply_compression_buckling').checked,
                bracket_reh: parseFloat(document.getElementById('bc-bracket_reh').value) || 235.0,
                connection_type: document.getElementById('bc-connection_type').value,
                z_source: isDirectZ ? 'required' : 'actual',
                section_modulus: parseFloat(document.getElementById('bc-section_modulus').value) || 380.0,
                hstf: parseFloat(document.getElementById('bc-hstf').value) || 240.0,
                actual_arm: parseFloat(document.getElementById('bc-actual_arm').value) || 480.0,
                actual_thickness: parseFloat(document.getElementById('bc-actual_thickness').value) || 11.0,
                corrosion_margin: parseFloat(document.getElementById('bc-corrosion_margin').value) || 1.5,
                vol_addition: parseFloat(document.getElementById('bc-vol_addition').value) || 0.0,
                extension_factor: parseFloat(document.getElementById('bc-extension_factor').value) || 1.0,
                bracket_edge: document.getElementById('bc-bracket_edge').value,
                stiffener_type: document.getElementById('bc-stiffener_type')?.value || 'Bulb bars',
                b: parseFloat(document.getElementById('bc-b')?.value) || 800.0,
                tp: parseFloat(document.getElementById('bc-tp')?.value) || 12.0,
                hw: parseFloat(document.getElementById('bc-hw')?.value) || 240.0,
                tw: parseFloat(document.getElementById('bc-tw')?.value) || 10.0,
                bf: parseFloat(document.getElementById('bc-bf')?.value) || 100.0,
                tf: parseFloat(document.getElementById('bc-tf')?.value) || 10.0,
            };

            const summaryEl = document.getElementById('result-summary-bracket-check');
            const reportEl = document.getElementById('report-container-bracket-check');
            summaryEl.innerHTML = '⏳ 正在校验肘板尺寸与屈曲合规性...';
            summaryEl.className = 'result-badge badge-info';

            try {
                const res = await window.BracketApi.calculate('bracket-check', data);
                currentResults['bracket_check'] = {
                    input: data,
                    result: res.data,
                    markdown: res.markdown_report
                };

                const isPass = res.data.compliant;
                summaryEl.className = isPass ? 'result-badge badge-pass' : 'result-badge badge-fail';
                summaryEl.innerHTML = isPass
                    ? `✅ 肘板方案全部合规 (PASS) | 臂长利用率: ${(res.data.arm_utilization_ratio * 100).toFixed(1)}% | 板厚利用率: ${(res.data.thickness_utilization_ratio * 100).toFixed(1)}%`
                    : `❌ 肘板方案存在不合格项 (FAIL) | 臂长状态: ${res.data.arm_status} | 板厚状态: ${res.data.thickness_status}`;

                renderMarkdown(res.markdown_report, reportEl);
                renderMetricsTable('bracket_check', res.data, document.getElementById('metrics-container-bracket-check'));
            } catch (err) {
                summaryEl.className = 'result-badge badge-fail';
                summaryEl.innerHTML = `❌ 校核失败: ${err.message}`;
            }
        });
    }

    // 3. 防倾肘板计算与选型
    const formTrip = document.getElementById('form-tripping-bracket');
    if (formTrip) {
        formTrip.addEventListener('submit', async (e) => {
            e.preventDefault();
            const data = {
                location: formTrip.elements['location'].value,
                flange_symmetry: formTrip.elements['flange_symmetry'].value,
                face_plate_width: parseFloat(formTrip.elements['face_plate_width'].value),
                bracket_height: parseFloat(formTrip.elements['bracket_height'].value),
                rule_length: parseFloat(formTrip.elements['rule_length'].value),
                attached_plating_required_net_thickness: parseFloat(formTrip.elements['attached_plating_required_net_thickness'].value),
                total_corrosion_addition: parseFloat(formTrip.elements['total_corrosion_addition'].value),
                bracket_side_flange_outstand: parseFloat(formTrip.elements['bracket_side_flange_outstand'].value),
                opposite_side_flange_outstand: parseFloat(formTrip.elements['opposite_side_flange_outstand'].value),
            };

            const summaryEl = document.getElementById('result-summary-tripping-bracket');
            const reportEl = document.getElementById('report-container-tripping-bracket');
            summaryEl.innerHTML = '⏳ 正在计算防倾肘板跨距与构造要求...';
            summaryEl.className = 'result-badge badge-info';

            try {
                const res = await window.BracketApi.calculate('tripping-bracket', data);
                currentResults['tripping_bracket'] = {
                    input: data,
                    result: res.data,
                    markdown: res.markdown_report
                };

                summaryEl.className = 'result-badge badge-pass';
                summaryEl.innerHTML = `📐 允许最大间距: <strong>sb ≤ ${res.data.allowable_spacing_m} m</strong> | 最小连接臂长: <strong>d = ${res.data.minimum_arm_length_mm} mm</strong> | 背肘板要求: <strong>${res.data.backing_bracket_required ? '⚠️ 必须设置背肘板' : '✅ 无需背肘板'}</strong>`;

                renderMarkdown(res.markdown_report, reportEl);
                renderMetricsTable('tripping_bracket', res.data, document.getElementById('metrics-container-tripping-bracket'));
            } catch (err) {
                summaryEl.className = 'result-badge badge-fail';
                summaryEl.innerHTML = `❌ 计算失败: ${err.message}`;
            }
        });
    }

    // 4. 组合截面力学特性
    const formSec = document.getElementById('form-section-properties');
    if (formSec) {
        formSec.addEventListener('submit', async (e) => {
            e.preventDefault();
            const data = {
                ptype: formSec.elements['ptype'].value,
                hw: parseFloat(formSec.elements['hw'].value),
                tw: parseFloat(formSec.elements['tw'].value),
                bf: parseFloat(formSec.elements['bf'].value) || 0.0,
                tf: parseFloat(formSec.elements['tf'].value) || 0.0,
                b_attached: parseFloat(formSec.elements['b_attached'].value),
                t_deck: parseFloat(formSec.elements['t_deck'].value),
            };

            const summaryEl = document.getElementById('result-summary-section-properties');
            const reportEl = document.getElementById('report-container-section-properties');
            summaryEl.innerHTML = '⏳ 正在积分求解组合剖面模数与中性轴...';
            summaryEl.className = 'result-badge badge-info';

            try {
                const res = await window.BracketApi.calculate('section-properties', data);
                currentResults['section_properties'] = {
                    input: data,
                    result: res.data,
                    markdown: res.markdown_report
                };

                summaryEl.className = 'result-badge badge-pass';
                summaryEl.innerHTML = `⚡ 组合截面剖面模数: <strong>Wy = ${res.data.section_modulus_Wy_cm3} cm³</strong> | 惯性矩: <strong>Iy = ${res.data.moment_of_inertia_Iy_cm4} cm⁴</strong> | 中性轴: <strong>z = ${res.data.neutral_axis_z_mm} mm</strong>`;

                renderMarkdown(res.markdown_report, reportEl);
                renderMetricsTable('section_properties', res.data, document.getElementById('metrics-container-section-properties'));
            } catch (err) {
                summaryEl.className = 'result-badge badge-fail';
                summaryEl.innerHTML = `❌ 计算失败: ${err.message}`;
            }
        });
    }
}

function renderMarkdown(mdText, container) {
    if (!container) return;
    if (window.MarkdownRenderer && typeof window.MarkdownRenderer.render === 'function') {
        container.innerHTML = window.MarkdownRenderer.render(mdText);
    } else {
        container.innerHTML = `<pre style="white-space:pre-wrap; font-family:Consolas, monospace;">${mdText}</pre>`;
    }
}

function renderMetricsTable(submodule, data, container) {
    if (!container) return;

    let rows = [];
    if (submodule === 'end_bracket') {
        rows = [
            ['推荐肘板臂长', 'lbkt,rec', `${data.recommended_arm_lbkt_mm} mm`, '推荐采用综合下限值'],
            ['连接最小臂长', 'lbkt,min', `${data.min_connection_arm_mm} mm`, 'DNV Pt.3 Ch.3 Sec.6 [4.3.1] 几何连接'],
            ['模数要求臂长', 'lbkt,Z', `${data.formula_arm_mm} mm`, '依据截面模数 W 与净厚度推导'],
            ['推荐毛板厚', 't_gross', `${data.t_gross_required_mm} mm`, '含腐蚀裕量并圆整至 0.5mm'],
            ['设计要求净厚', 't_net', `${data.t_net_required_mm} mm`, 'max(位置最小厚度, 屈曲厚度)'],
            ['受压屈曲净厚', 't_buckling', `${data.t_buckling_net_mm} mm`, '面内屈曲稳定要求'],
            ['自由边跨距', 'lb', `${data.free_edge_length_lb_mm} mm`, '直边三角形斜边有效长度'],
            ['截面有效深度', 'db', `${data.bracket_depth_db_mm} mm`, '直角高 db = l1·l2 / lb'],
            ['折边加强建议', 'Edge Stiffener', data.edge_reinforcement_suggested ? '建议设折边/加强筋' : '平直自由边', data.edge_reinforcement_suggested ? `加强筋高度 ≥ ${data.edge_stiffener_height_mm} mm` : '自由边跨距未超限'],
        ];
    } else if (submodule === 'bracket_check') {
        rows = [
            ['综合合规判定', 'Verdict', data.compliant ? '<span style="color:#16a34a; font-weight:700;">PASS (全部合格)</span>' : '<span style="color:#dc2626; font-weight:700;">FAIL (存在不合格项)</span>', '所有规范指标综合评定'],
            ['肘板臂长校核', 'lbkt Status', `<span style="font-weight:700; color:${data.arm_status === 'PASS' ? '#16a34a' : '#dc2626'}">${data.arm_status}</span>`, `实设 ${data.actual_arm_mm} mm ≥ 要求 ${data.required_arm_mm} mm (利用率 ${(data.arm_utilization_ratio * 100).toFixed(1)}%)`],
            ['肘板毛厚校核', 't_gross Status', `<span style="font-weight:700; color:${data.thickness_status === 'PASS' ? '#16a34a' : '#dc2626'}">${data.thickness_status}</span>`, `实设 ${data.actual_thickness_gross_mm} mm ≥ 要求 ${data.required_thickness_gross_mm} mm (利用率 ${(data.thickness_utilization_ratio * 100).toFixed(1)}%)`],
            ['最小连接臂长', 'lbkt,min', `${data.min_connection_arm_mm} mm`, 'DNV Pt.3 Ch.3 Sec.6 [4.3.1]'],
            ['模数计算臂长', 'lbkt,Z', `${data.formula_arm_mm} mm`, '基于实设净厚度与截面模数'],
            ['屈曲净厚要求', 't_buckling', `${data.t_buckling_net_mm} mm`, 'DNV Pt.3 Ch.3 Sec.6 [4.3.2]'],
            ['自由边长度', 'lb', `${data.free_edge_length_lb_mm} mm`, '实设直边三角形斜边'],
        ];
    } else if (submodule === 'tripping_bracket') {
        rows = [
            ['最大允许间距', 'sb,allow', `${data.allowable_spacing_m} m`, `表列上限 ${data.maximum_table_spacing_m} m`],
            ['最小连接臂长', 'd_min', `${data.minimum_arm_length_mm} mm`, '0.38h (腹板高度比例要求)'],
            ['要求毛板厚度', 't_b,gross', `${data.required_gross_thickness_mm} mm`, '含腐蚀裕量'],
            ['要求最低净厚', 't_b,net', `${data.minimum_net_thickness_mm} mm`, 'max(4.5+0.01L, 0.4*tp,net)'],
            ['背肘板设置', 'Backing Bracket', data.backing_bracket_required ? '<span style="color:#dc2626; font-weight:700;">⚠️ 必须设置背肘板</span>' : '<span style="color:#16a34a; font-weight:700;">✅ 无需设置对侧背肘板</span>', '翼板对称且总宽 > 400mm 强制设背肘板'],
            ['肘板侧翼板连接', 'Flange Conn (Bkt)', data.bracket_side_flange_connection_required ? '⚠️ 必须焊接至翼板边缘' : '✅ 无需连接边缘', '翼板外伸 > 180mm 强制要求'],
            ['反侧翼板连接', 'Flange Conn (Opp)', data.opposite_side_flange_connection_required ? '⚠️ 必须焊接至翼板边缘' : '✅ 无需连接边缘', '翼板外伸 > 180mm 强制要求'],
        ];
    } else if (submodule === 'section_properties') {
        const eq = data.equivalent_profile || {};
        rows = [
            ['组合剖面模数', 'Wy', `${data.section_modulus_Wy_cm3} cm³`, '骨材带板组合截面抵抗矩'],
            ['组合截面惯性矩', 'Iy', `${data.moment_of_inertia_Iy_cm4} cm⁴`, '平行动轴积分求和'],
            ['截面中性轴高度', 'z_NA', `${data.neutral_axis_z_mm} mm`, '自带板外表面起算'],
            ['骨材净截面面积', 'A_stiff', `${data.stiffener_area_cm2} cm²`, '不含带板骨材本身截面积'],
            ['组合总截面积', 'A_total', `${data.total_area_cm2} cm²`, '含附连带板总面积'],
            ['等效腹板尺寸', 'hw × tw', `${eq.hw_mm || data.hw_input_mm} × ${eq.tw_mm || data.tw_input_mm} mm`, 'DNV 等效几何映射'],
            ['等效翼板尺寸', 'bf × tf', `${eq.bf_mm || data.bf_input_mm} × ${eq.tf_mm || data.tf_input_mm} mm`, 'DNV 等效几何映射'],
            ['附连带板尺寸', 'b × tp', `${data.effective_flange_width_mm} × ${data.attached_plate_thickness_mm} mm`, '设计带板有效宽厚'],
        ];
    }

    let html = `<table class="metric-table">
        <thead>
            <tr>
                <th>参数指标名称</th>
                <th>物理符号</th>
                <th>计算/校核数值</th>
                <th>规范依据与说明</th>
            </tr>
        </thead>
        <tbody>`;

    rows.forEach(r => {
        html += `<tr>
            <td style="font-weight:600; color:#1e293b;">${r[0]}</td>
            <td><code class="param-code-pill">${r[1]}</code></td>
            <td style="font-weight:700; color:#0f172a;">${r[2]}</td>
            <td style="color:#64748b; font-size:12px;">${r[3]}</td>
        </tr>`;
    });

    html += `</tbody></table>`;
    container.innerHTML = html;
}

// =============================================================================
// 5. 批量处理操作 (拖拽上传、模板下载、转置与宽表切换、结果导出)
// =============================================================================

function initBatch() {
    const submodules = ['end_bracket', 'bracket_check', 'tripping_bracket', 'section_properties'];

    submodules.forEach(sub => {
        const subSlug = sub.replace('_', '-');
        const dropZone = document.getElementById(`drop-zone-${subSlug}`);
        const fileInput = document.getElementById(`file-input-${subSlug}`);
        const statusEl = document.getElementById(`batch-status-${subSlug}`);
        const toggleBox = document.getElementById(`batch-toggle-${subSlug}`);
        const wrapper = document.getElementById(`batch-table-wrapper-${subSlug}`);

        if (!dropZone || !fileInput) return;

        // 点击上传
        dropZone.addEventListener('click', () => fileInput.click());

        // 拖拽
        dropZone.addEventListener('dragover', (e) => {
            e.preventDefault();
            dropZone.classList.add('dragover');
        });
        dropZone.addEventListener('dragleave', () => dropZone.classList.remove('dragover'));
        dropZone.addEventListener('drop', (e) => {
            e.preventDefault();
            dropZone.classList.remove('dragover');
            if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
                handleBatchFile(sub, e.dataTransfer.files[0]);
            }
        });

        fileInput.addEventListener('change', () => {
            if (fileInput.files && fileInput.files.length > 0) {
                handleBatchFile(sub, fileInput.files[0]);
            }
        });
    });

    // 下载模板按钮
    document.querySelectorAll('.btn-download-sub-tmpl').forEach(btn => {
        btn.addEventListener('click', () => {
            const sub = btn.dataset.submodule;
            window.location.href = window.BracketApi.getTemplateUrl(sub);
        });
    });

    // 转置对比表 vs 标准宽表 切换
    document.querySelectorAll('.btn-toggle-transposed').forEach(btn => {
        btn.addEventListener('click', () => {
            const sub = btn.dataset.submodule;
            batchViews[sub] = 'transposed';
            renderBatchTable(sub);
        });
    });

    document.querySelectorAll('.btn-toggle-flat').forEach(btn => {
        btn.addEventListener('click', () => {
            const sub = btn.dataset.submodule;
            batchViews[sub] = 'flat';
            renderBatchTable(sub);
        });
    });

    // 导出批量结果 Excel
    document.querySelectorAll('.btn-export-batch-res').forEach(btn => {
        btn.addEventListener('click', async () => {
            const sub = btn.dataset.submodule;
            const items = batchResults[sub];
            if (!items || items.length === 0) {
                alert('暂无批量计算结果可导出！');
                return;
            }
            try {
                const blob = await window.BracketApi.exportBatchExcel(sub, items);
                const url = window.URL.createObjectURL(blob);
                const a = document.createElement('a');
                a.href = url;
                a.download = `Bracket_${sub}_Batch_Calculated.xlsx`;
                document.body.appendChild(a);
                a.click();
                a.remove();
                window.URL.revokeObjectURL(url);
            } catch (err) {
                alert(`导出 Excel 失败: ${err.message}`);
            }
        });
    });
}

async function handleBatchFile(submodule, file) {
    const subSlug = submodule.replace('_', '-');
    const statusEl = document.getElementById(`batch-status-${subSlug}`);
    const toggleBox = document.getElementById(`batch-toggle-${subSlug}`);
    const wrapper = document.getElementById(`batch-table-wrapper-${subSlug}`);

    statusEl.style.display = 'block';
    statusEl.style.color = '#2563eb';
    statusEl.textContent = `⏳ 正在解析并计算 ${file.name}，请稍候...`;

    try {
        const res = await window.BracketApi.uploadBatchFile(submodule, file);
        batchResults[submodule] = res.data;

        statusEl.style.color = '#16a34a';
        statusEl.textContent = `✅ 成功完成 ${res.count} 行工况批量规范计算！`;

        toggleBox.style.display = 'flex';
        wrapper.style.display = 'block';

        renderBatchTable(submodule);
    } catch (err) {
        statusEl.style.color = '#dc2626';
        statusEl.textContent = `❌ 批量计算失败: ${err.message}`;
    }
}

function renderBatchTable(submodule) {
    const subSlug = submodule.replace('_', '-');
    const items = batchResults[submodule];
    if (!items || items.length === 0) return;

    const thead = document.getElementById(`batch-thead-${subSlug}`);
    const tbody = document.getElementById(`batch-tbody-${subSlug}`);
    const isTransposed = batchViews[submodule] === 'transposed';

    // 切换按钮高亮
    const parentToggle = document.getElementById(`batch-toggle-${subSlug}`);
    if (parentToggle) {
        const btnTrans = parentToggle.querySelector('.btn-toggle-transposed');
        const btnFlat = parentToggle.querySelector('.btn-toggle-flat');
        if (btnTrans && btnFlat) {
            if (isTransposed) {
                btnTrans.className = 'btn btn-sm btn-primary btn-toggle-transposed';
                btnFlat.className = 'btn btn-sm btn-outline btn-toggle-flat';
            } else {
                btnTrans.className = 'btn btn-sm btn-outline btn-toggle-transposed';
                btnFlat.className = 'btn btn-sm btn-primary btn-toggle-flat';
            }
        }
    }

    if (isTransposed) {
        // 转置对比表
        const keys = Object.keys(items[0]);
        let thHtml = `<tr><th style="min-width:180px;">参数 / 指标</th>`;
        items.forEach((item, idx) => {
            thHtml += `<th>工况 #${idx + 1}</th>`;
        });
        thHtml += `</tr>`;
        thead.innerHTML = thHtml;

        let tbHtml = '';
        keys.forEach(k => {
            const isStatus = k.toLowerCase().includes('status') || k.toLowerCase().includes('compliant');
            tbHtml += `<tr><td style="font-weight:600; background:#f8fafc;"><code class="param-code-pill">${k}</code></td>`;
            items.forEach(item => {
                const val = item[k];
                let displayVal = val !== null && val !== undefined ? val : '-';
                if (typeof val === 'boolean') {
                    displayVal = val ? 'PASS (合格)' : 'FAIL (不合格)';
                }
                const color = String(displayVal).includes('PASS') ? '#16a34a' : (String(displayVal).includes('FAIL') ? '#dc2626' : '#0f172a');
                tbHtml += `<td style="color:${color}; font-weight:${isStatus ? '700' : '400'};">${displayVal}</td>`;
            });
            tbHtml += `</tr>`;
        });
        tbody.innerHTML = tbHtml;
    } else {
        // 标准宽表
        const keys = Object.keys(items[0]);
        let thHtml = `<tr><th style="width:50px;">#</th>`;
        keys.forEach(k => {
            thHtml += `<th>${k}</th>`;
        });
        thHtml += `</tr>`;
        thead.innerHTML = thHtml;

        let tbHtml = '';
        items.forEach((item, idx) => {
            tbHtml += `<tr><td style="font-weight:700; color:#64748b;">${idx + 1}</td>`;
            keys.forEach(k => {
                const val = item[k];
                let displayVal = val !== null && val !== undefined ? val : '-';
                if (typeof val === 'boolean') {
                    displayVal = val ? 'PASS' : 'FAIL';
                }
                tbHtml += `<td>${displayVal}</td>`;
            });
            tbHtml += `</tr>`;
        });
        tbody.innerHTML = tbHtml;
    }
}

// =============================================================================
// 6. 报告导出 (Markdown / Word)
// =============================================================================

function initExportButtons() {
    // 导出 Markdown
    document.querySelectorAll('.btn-export-md').forEach(btn => {
        btn.addEventListener('click', async () => {
            const sub = btn.dataset.submodule;
            const cur = currentResults[sub];
            if (!cur || !cur.markdown) {
                alert('请先执行计算，生成规范计算书后再导出！');
                return;
            }
            try {
                const blob = await window.BracketApi.exportMarkdown(sub, `Bracket_${sub}_Report.md`, cur.markdown);
                const url = window.URL.createObjectURL(blob);
                const a = document.createElement('a');
                a.href = url;
                a.download = `Bracket_${sub}_Report.md`;
                document.body.appendChild(a);
                a.click();
                a.remove();
                window.URL.revokeObjectURL(url);
            } catch (err) {
                alert(`导出 Markdown 失败: ${err.message}`);
            }
        });
    });

    // 导出 Word
    document.querySelectorAll('.btn-export-docx').forEach(btn => {
        btn.addEventListener('click', async () => {
            const sub = btn.dataset.submodule;
            const cur = currentResults[sub];
            if (!cur || !cur.result) {
                alert('请先执行计算，生成计算结果后再导出 Word 报告！');
                return;
            }
            try {
                const blob = await window.BracketApi.exportDocx(sub, '', cur.input, cur.result, cur.markdown);
                const url = window.URL.createObjectURL(blob);
                const a = document.createElement('a');
                a.href = url;
                a.download = `Bracket_${sub}_Report.docx`;
                document.body.appendChild(a);
                a.click();
                a.remove();
                window.URL.revokeObjectURL(url);
            } catch (err) {
                alert(`导出 Word 失败: ${err.message}`);
            }
        });
    });
}

// =============================================================================
// 7. 顶部操作栏
// =============================================================================

function initTopActions() {
    const btnTopCalc = document.getElementById('btn-top-calc');
    const btnTopTmpl = document.getElementById('btn-top-template');
    const btnTopImport = document.getElementById('btn-top-import');
    const btnTopExport = document.getElementById('btn-top-export');
    const btnTopReset = document.getElementById('btn-top-reset');

    if (btnTopCalc) {
        btnTopCalc.addEventListener('click', () => {
            const activeTab = getActiveTab();
            const form = document.getElementById(`form-${activeTab}`);
            if (form) form.requestSubmit();
        });
    }

    if (btnTopTmpl) {
        btnTopTmpl.addEventListener('click', () => {
            const activeTab = getActiveTab().replace('-', '_');
            window.location.href = window.BracketApi.getTemplateUrl(activeTab);
        });
    }

    if (btnTopImport) {
        btnTopImport.addEventListener('click', () => {
            const activeTab = getActiveTab();
            const fileInput = document.getElementById(`file-input-${activeTab}`);
            if (fileInput) fileInput.click();
        });
    }

    if (btnTopExport) {
        btnTopExport.addEventListener('click', () => {
            const activeTab = getActiveTab().replace('-', '_');
            const cur = currentResults[activeTab];
            if (cur && cur.result) {
                const exportDocxBtn = document.querySelector(`.btn-export-docx[data-submodule="${activeTab}"]`);
                if (exportDocxBtn) exportDocxBtn.click();
            } else {
                alert('当前子模块尚未计算，请先点击“⚡ 立即校核计算”');
            }
        });
    }

    if (btnTopReset) {
        btnTopReset.addEventListener('click', () => {
            if (confirm('确定要将所有模块参数重置为规范默认值吗？')) {
                document.querySelectorAll('form').forEach(f => f.reset());
                initProfileSync();
                alert('已恢复所有默认参数！');
            }
        });
    }
}

// =============================================================================
// 8. 规范图解帮助弹窗
// =============================================================================

const SCHEMATIC_KNOWLEDGE = {
    end_bracket: `
        <h3 style="margin-bottom:12px; color:#1e3a8a;">📐 DNV 骨材端部肘板几何连接与屈曲规范图解</h3>
        <p style="color:#64748b; font-size:13px; margin-bottom:14px;">依据 DNV-RU-SHIP Pt.3 Ch.3 Sec.6 [4.3] Figure 18 & 19</p>
        
        <div style="background:#f8fafc; border:1px solid #e2e8f0; border-radius:8px; padding:16px; margin-bottom:14px;">
            <h4 style="color:#0f172a; margin-bottom:8px;">1. 肘板臂长与连接形式定义</h4>
            <ul style="padding-left:20px; line-height:1.7; color:#334155; font-size:13px;">
                <li><strong>形式 c (Type c - 无背肘板)</strong>: 要求最小支承臂长 $l_{bkt,min} \\ge 1.8 h_{stf}$。适用于骨材端部终止于强构件但对侧无连续构件的节点。</li>
                <li><strong>形式 d (Type d - 连续跨或设背肘板)</strong>: 要求最小支承臂长 $l_{bkt,min} \\ge 2.2 h_{stf}$。用于连续穿越或对侧设置背肘板以提供双向刚性约束的节点。</li>
                <li><strong>模数要求臂长</strong>: $l_{bkt,Z} = c_{bkt} \\sqrt{W / t_{net}}$，其中未折边时 $c_{bkt} = 70.0$，设有效折边/加强筋时折减为 $c_{bkt} = 65.0$。</li>
            </ul>
        </div>

        <div style="background:#f8fafc; border:1px solid #e2e8f0; border-radius:8px; padding:16px; margin-bottom:14px;">
            <h4 style="color:#0f172a; margin-bottom:8px;">2. 自由边屈曲与板厚要求</h4>
            <ul style="padding-left:20px; line-height:1.7; color:#334155; font-size:13px;">
                <li>有效起始三角形自骨材趾部起算：$l_1 = l_{bkt} - h_{stf}, l_2 = q \\cdot l_1$。</li>
                <li>截面深度: $d_b = l_1 l_2 / \\sqrt{l_1^2 + l_2^2}$。自由边屈曲厚度: $t_{buckling} = \\frac{d_b}{C} \\sqrt{R_{eH} / 235}$。</li>
                <li>未加强自由边系数: $C = 20(d_b/l_b)^2 + 16$；当设有折边时 $C = 70.0$。</li>
                <li><strong>折边/加强筋判据</strong>: 当自由边长度 $l_b > 45(1 + t_{net}/1000)\\sqrt{235/R_{eH}} \\times 10$ 时，必须沿自由边设置折边或加强扁钢！</li>
            </ul>
        </div>
    `,
    tripping_bracket: `
        <h3 style="margin-bottom:12px; color:#1e3a8a;">📐 DNV 防倾肘板构造与间距规范图解</h3>
        <p style="color:#64748b; font-size:13px; margin-bottom:14px;">依据 DNV-RU-SHIP Pt.3 Ch.10 Sec.5 & Ch.3 Sec.6 [4.3.3]</p>

        <div style="background:#f8fafc; border:1px solid #e2e8f0; border-radius:8px; padding:16px; margin-bottom:14px;">
            <h4 style="color:#0f172a; margin-bottom:8px;">1. 防倾肘板允许间距与最小臂长</h4>
            <ul style="padding-left:20px; line-height:1.7; color:#334155; font-size:13px;">
                <li><strong>允许间距</strong>: $s_{b,allow} = \\min(\\max(C \\cdot b_f, 3.0), s_{b,max})$。底部/甲板对称翼板 $C = 0.020, s_{b,max} = 6.0\\text{ m}$；舷侧/舱壁 $C = 0.015, s_{b,max} = 5.0\\text{ m}$。</li>
                <li><strong>最小连接臂长</strong>: $d_{min} = 0.38 h$ (其中 $h$ 为构件腹板高度)。</li>
                <li><strong>最低净板厚</strong>: $t_{b,net} = \\max(4.5 + 0.01 \\min(L, 250), 0.4 t_{p,net})$。</li>
            </ul>
        </div>

        <div style="background:#f8fafc; border:1px solid #e2e8f0; border-radius:8px; padding:16px; margin-bottom:14px;">
            <h4 style="color:#0f172a; margin-bottom:8px;">2. 背肘板与翼板外伸连接判据</h4>
            <ul style="padding-left:20px; line-height:1.7; color:#334155; font-size:13px;">
                <li><strong>背肘板强制要求</strong>: 当翼板对称且总宽度 $b_f > 400\\text{ mm}$ 时，腹板对侧必须设置有效背肘板以抵抗侧倾扭矩！</li>
                <li><strong>翼板边缘焊接连接</strong>: 当翼板单侧外伸宽度 $b_{out} > 180\\text{ mm}$ 时，防倾肘板必须延伸并焊接到翼板外缘以提供侧向扭转约束！</li>
            </ul>
        </div>
    `,
    section_properties: `
        <h3 style="margin-bottom:12px; color:#1e3a8a;">📐 DNV 骨材与带板组合截面力学积分原理</h3>
        <p style="color:#64748b; font-size:13px; margin-bottom:14px;">依据 DNV-RU-SHIP Pt.3 Ch.3 Sec.7 [1.4]</p>

        <div style="background:#f8fafc; border:1px solid #e2e8f0; border-radius:8px; padding:16px; margin-bottom:14px;">
            <h4 style="color:#0f172a; margin-bottom:8px;">1. 球扁钢 (HP Bulb) 等效角钢精确映射</h4>
            <ul style="padding-left:20px; line-height:1.7; color:#334155; font-size:13px;">
                <li>等效腹板高: $h_w = h_w^* - \\frac{h_w^*}{9.2} + 2$</li>
                <li>翼板外伸修正: $\\alpha = 1.1 + \\frac{(120 - h_w^*)^2}{3000}$ (若 $h_w^* \\le 120$) 否则 $1.0$</li>
                <li>等效翼板宽: $b_f = \\alpha \\left(t_w^* + \\frac{h_w^*}{6.7} - 2\\right)$</li>
                <li>等效翼板厚: $t_f = \\frac{h_w^*}{9.2} - 2$</li>
            </ul>
        </div>

        <div style="background:#f8fafc; border:1px solid #e2e8f0; border-radius:8px; padding:16px; margin-bottom:14px;">
            <h4 style="color:#0f172a; margin-bottom:8px;">2. 组合截面中性轴与移轴定理</h4>
            <ul style="padding-left:20px; line-height:1.7; color:#334155; font-size:13px;">
                <li>中性轴高度: $z_{NA} = \\frac{\\sum A_i z_i}{A_{total}}$ (自带板外底面起算)</li>
                <li>主轴惯性矩: $I_y = \\sum \\left(I_{0,i} + A_i (z_i - z_{NA})^2\\right)$</li>
                <li>剖面模数: $W_y = \\frac{I_y}{H_{total} - z_{NA}}$</li>
            </ul>
        </div>
    `
};

function initSchematicModal() {
    const modal = document.getElementById('schematic-modal');
    const content = document.getElementById('schematic-content');
    const btnClose = document.getElementById('btn-close-schematic');

    if (!modal || !content) return;

    document.querySelectorAll('.btn-open-schematic').forEach(btn => {
        btn.addEventListener('click', () => {
            const key = btn.dataset.schematic;
            content.innerHTML = SCHEMATIC_KNOWLEDGE[key] || '<p>暂无相关规范图解。</p>';
            modal.classList.add('active');
            if (window.renderMathInElement) {
                window.renderMathInElement(content);
            }
        });
    });

    if (btnClose) {
        btnClose.addEventListener('click', () => modal.classList.remove('active'));
    }

    modal.addEventListener('click', (e) => {
        if (e.target === modal) modal.classList.remove('active');
    });
}
