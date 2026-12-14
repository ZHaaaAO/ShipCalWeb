/**
 * SpecialHull Frontend Application Controller
 * Fully Aligned with BottomSlamming & BowImpact Golden Architecture Standard
 * Complies with DNV-RU-SHIP Pt.3 Ch.10 Sec.6 Special Hull Structures
 */

window.currentTab = 'stem-breasthook';
window.lastInputs = {};
window.lastResults = {};
window.batchResultsStore = {};
window.batchViewModeStore = {};

let currentTab = window.currentTab;
let lastInputs = window.lastInputs;
let lastResults = window.lastResults;
let batchResultsStore = window.batchResultsStore;
let batchViewModeStore = window.batchViewModeStore;

const SUBMODULE_TITLES = {
    'stem-breasthook': '首柱与制荡隔板',
    'propeller-post': '螺旋桨柱与轴包',
    'sea-chest': '海底门箱结构',
    'thruster-tunnel': '侧推器筒体',
    'machinery-foundation': '机械设备基座',
    'box-cooler': '箱式冷却器',
    'berthing-impact': '靠泊撞击校核',
    'wave-breaker': '首部防浪墙/破浪板'
};

// =============================================================================
// 0. DNV 规范图解知识库与示意图弹窗配置 (覆盖全部 8 大构件与型材推导)
// =============================================================================
const SCHEMATIC_INFO = {
    'stem-breasthook': {
        title: "📐 首柱与制荡隔板规范设计要求 (DNV Pt.3 Ch.10 Sec.6 [1]~[2])",
        img: "images/image1.png",
        desc: `
            <p style="margin: 0 0 8px 0; font-size: 14px; color: #1e3a8a;"><strong>📖 规范参数释义与边界约束 (DNV Pt.3 Ch.10 Sec.6 [1.1]~[2.2])：</strong></p>
            <ul style="margin: 0; padding-left: 20px;">
                <li><strong>板焊首柱净板厚要求</strong>：<i>t</i><sub>net</sub> = min[(0.6 + 0.4·<i>S</i><sub>B</sub>)·(0.08·<i>L</i> + 2.7)·√<i>k</i>, 22·√<i>k</i> - 1.0] (mm)。</li>
                <li><strong>实心棒首柱截面积要求</strong>：<i>A</i><sub>b</sub> = 1.25·<i>L</i> (cm²)。实心圆棒或方棒直接与外板相焊。</li>
                <li><strong>制荡隔板垂直间距约束 <i>S</i><sub>B</sub></strong>：普通首柱处 <i>S</i><sub>B</sub> ≤ 2.0 m；在球鼻首结构处最大允许 <i>S</i><sub>B</sub> ≤ 2.5 m。</li>
                <li><strong>水平制荡隔板腹板厚度</strong>：<i>t</i><sub>w</sub> = (<i>s</i> / 70)·√(<i>R</i><sub>eH</sub> / 235) (mm)，且不得低于邻近船体外板厚度。</li>
            </ul>
        `
    },
    'propeller-post': {
        title: "📐 螺旋桨柱与轴包规范尺寸与剖面模数 (DNV Pt.3 Ch.10 Sec.6 [3])",
        img: "images/image2.png",
        desc: `
            <p style="margin: 0 0 8px 0; font-size: 14px; color: #1e3a8a;"><strong>📖 规范参数释义与边界约束 (DNV Pt.3 Ch.10 Sec.6 [3.1]~[3.4])：</strong></p>
            <ul style="margin: 0; padding-left: 20px;">
                <li><strong>螺旋桨柱长宽与壁厚标准 (Table 1)</strong>：长 <i>a</i> = 1.6·<i>L</i> + 100 mm，宽 <i>b</i> = 1.25·<i>L</i> + 50 mm；壁厚 <i>t</i><sub>1</sub> = 0.1·<i>L</i> + 12 mm。</li>
                <li><strong>柱体纵向剖面模数 <i>Z</i><sub>x</sub></strong>：设有舵托支承时 <i>Z</i><sub>x</sub> = 1.35·<i>L</i><sup>1.5</sup> (cm³)；无支承悬臂式可折减 15% (系数 1.15)。</li>
                <li><strong>螺旋桨轴包轮毂毛厚度</strong>：<i>t</i><sub>boss</sub> = 5·√(<i>d</i><sub>p</sub> - 60) (mm)，其中 <i>d</i><sub>p</sub> 为螺旋桨轴颈外径。</li>
                <li><strong>舵托根部过渡圆角</strong>：过渡半径 <i>R</i> ≥ 0.15·<i>b</i>，以减小应力集中并防止疲劳裂纹。</li>
            </ul>
        `
    },
    'sea-chest': {
        title: "📐 海底门箱壁板与骨材受荷准则 (DNV Pt.3 Ch.10 Sec.6 [4])",
        img: "images/image5.png",
        desc: `
            <p style="margin: 0 0 8px 0; font-size: 14px; color: #1e3a8a;"><strong>📖 规范参数释义与边界约束 (DNV Pt.3 Ch.10 Sec.6 [4.1]~[4.3])：</strong></p>
            <ul style="margin: 0; padding-left: 20px;">
                <li><strong>吹通超压设计保底 <i>P</i><sub>o</sub></strong>：管路吹洗超压设计值取实际值与 2.0 bar (200 kPa) 之较大者，规范强制保底 <i>P</i><sub>o</sub> ≥ 2.0 bar。</li>
                <li><strong>门箱外板净厚度要求</strong>：<i>t</i><sub>net</sub> = 0.012·<i>b</i>·√(<i>P</i><sub>o</sub>·<i>k</i>) (mm)，且实选毛厚度不应低于外底板厚度。</li>
                <li><strong>门箱扶强材净截面模数</strong>：<i>Z</i><sub>net</sub> = 0.048·<i>s</i>·ℓ<sub>bdg</sub>²·<i>P</i><sub>o</sub>·<i>k</i> (cm³)。</li>
                <li><strong>吸口与格栅加强</strong>：箱体开孔边缘须设包边扁钢或加强圈，骨材两端须与内底肋板牢固跨接。</li>
            </ul>
        `
    },
    'thruster-tunnel': {
        title: "📐 侧推器筒壁厚度与打磨过渡圆角要求 (DNV Pt.3 Ch.10 Sec.6 [5])",
        img: "images/image4.png",
        desc: `
            <p style="margin: 0 0 8px 0; font-size: 14px; color: #1e3a8a;"><strong>📖 规范参数释义与边界约束 (DNV Pt.3 Ch.10 Sec.6 [5.1]~[5.3])：</strong></p>
            <ul style="margin: 0; padding-left: 20px;">
                <li><strong>筒体内径几何下限</strong>：侧推筒体直径 <i>d</i> ≥ 970 mm。</li>
                <li><strong>筒壁净厚度三控准则</strong>：<i>t</i><sub>net</sub> 取 <i>t</i><sub>1</sub> = 0.007·<i>d</i> + 4.0、<i>t</i><sub>2</sub> = 0.04·<i>L</i> + 2.0 与邻近舷侧净板厚 <i>t</i><sub>side,net</sub> 之三者最大值。</li>
                <li><strong>齿轮箱支架打磨过渡圆角 <i>R</i></strong>：<i>R</i> = 3 + 0.7·<i>t</i><sub>s,gr</sub>·cos(α<sub>W</sub> - 45°) (mm)，确保流固耦合疲劳安全。</li>
                <li><strong>叶片通过频率共振校核</strong>：叶片脉动激励频率 <i>f</i><sub>blade</sub> = <i>z</i><sub>blades</sub>·<i>n</i> / 60 (Hz)，须避开筒体固有频率。</li>
            </ul>
        `
    },
    'machinery-foundation': {
        title: "📐 主机与大型动力设备基座结构要求 (DNV Pt.3 Ch.10 Sec.6 [6])",
        img: "images/image6.png",
        desc: `
            <p style="margin: 0 0 8px 0; font-size: 14px; color: #1e3a8a;"><strong>📖 规范参数释义与边界约束 (DNV Pt.3 Ch.10 Sec.6 [6.1]~[6.4])：</strong></p>
            <ul style="margin: 0; padding-left: 20px;">
                <li><strong>穿通螺栓区内底板净厚加倍准则</strong>：主机座穿通螺栓区域的内底板净厚度须至少取内底标准最小厚度的 2.0 倍 (2.0·<i>t</i><sub>min,ib</sub>)。</li>
                <li><strong>主机座顶板毛厚度标准</strong>：根据主机额定功率 <i>P</i><sub>S</sub> 分级查表（25 ~ 45 mm），万匹以上主机推荐顶板毛厚 ≥ 40 mm。</li>
                <li><strong>连续纵桁与横向刚度</strong>：基座腹板须在双层底内部连续延伸至机舱前后端壁，并在每个肋位设置实肋板加强。</li>
            </ul>
        `
    },
    'box-cooler': {
        title: "📐 箱式冷却器分隔板与底封板强度要求 (DNV Pt.3 Ch.10 Sec.6 [7])",
        img: "images/image7.png",
        desc: `
            <p style="margin: 0 0 8px 0; font-size: 14px; color: #1e3a8a;"><strong>📖 规范参数释义与边界约束 (DNV Pt.3 Ch.10 Sec.6 [7.1]~[7.3])：</strong></p>
            <ul style="margin: 0; padding-left: 20px;">
                <li><strong>围井分隔板最小净厚度</strong>：<i>t</i><sub>divider,net</sub> = 0.018·<i>s</i>·√<i>k</i> (mm)，防海水腐蚀与渗漏冲刷。</li>
                <li><strong>管座安装底板净厚度要求</strong>：<i>t</i><sub>base,net</sub> = 9.0 + √(<i>d</i><sub>opening</sub>) (mm)，抵抗海水自重与冷却水流动冲击。</li>
                <li><strong>围壁许用应力准则</strong>：正应力 [σ] = 0.67·<i>R</i><sub>eH</sub>，剪应力 [τ] = 0.67·<i>R</i><sub>eH</sub> / √3。</li>
            </ul>
        `
    },
    'berthing-impact': {
        title: "📐 靠泊撞击舷侧加强净厚度与接触范围 (DNV Pt.3 Ch.10 Sec.6 [8])",
        img: "images/image3.png",
        desc: `
            <p style="margin: 0 0 8px 0; font-size: 14px; color: #1e3a8a;"><strong>📖 规范参数释义与边界约束 (DNV Pt.3 Ch.10 Sec.6 [8.1])：</strong></p>
            <ul style="margin: 0; padding-left: 20px;">
                <li><strong>适用船长门槛</strong>：<i>L</i> > 90 m 且型宽超过 0.9·<i>B</i> 的舷侧靠泊接触带强制适用。</li>
                <li><strong>靠泊接触带垂直范围</strong>：下界位于空载压载吃水基线下方 1.0 m (<i>T</i><sub>bal</sub> - 1.0 m)；上界位于夏季载重吃水上方 2.0 m (<i>T</i><sub>sc</sub> + 2.0 m)。</li>
                <li><strong>舷侧外板抗靠泊净厚度公式</strong>：<i>t</i><sub>net</sub> = 26·(<i>b</i> / 1000 + 0.7)·[(<i>B</i>·<i>T</i><sub>sc</sub>) / <i>R</i><sub>eH</sub>²]<sup>0.25</sup> (mm)。</li>
                <li><strong>实选毛板厚判定</strong>：实选毛板厚 <i>t</i><sub>actual,gross</sub> 须满足 ≥ <i>t</i><sub>net</sub> + <i>t</i><sub>corr</sub>。</li>
            </ul>
        `
    },
    'wave-breaker': {
        title: "📐 首部防浪墙/破浪板波浪冲击与高度约束 (DNV Pt.3 Ch.10 Sec.6 [9])",
        img: "images/image5.png",
        desc: `
            <p style="margin: 0 0 8px 0; font-size: 14px; color: #1e3a8a;"><strong>📖 规范参数释义与边界约束 (DNV Pt.3 Ch.10 Sec.6 [9.1]~[9.3])：</strong></p>
            <ul style="margin: 0; padding-left: 20px;">
                <li><strong>纵向波浪压强分布因子 <i>b</i><sub>d</sub></strong>：随站位坐标 <i>x</i> / <i>L</i> 分段分布，艏部区域甲板上涌波压剧烈。</li>
                <li><strong>防浪墙波浪冲击压强 <i>P</i><sub>BW</sub></strong>：<i>P</i><sub>BW</sub> = <i>a</i>·<i>c</i>·[<i>b</i><sub>d</sub>·<i>C</i><sub>W</sub> - (<i>z</i> - <i>T</i><sub>sc</sub>)] (kN/m²)，倾斜夹角计入 α<sub>W</sub> 投影修正。</li>
                <li><strong>扶强材净截面模数要求</strong>：<i>Z</i><sub>net</sub> = 0.07·<i>s</i>·ℓ<sub>bdg</sub>²·<i>P</i><sub>BW</sub> / <i>R</i><sub>eH</sub> (cm³)。</li>
                <li><strong>集装箱船最低防浪高度约束</strong>：集装箱船强制满足 <i>h</i><sub>W,min</sub> ≥ 0.6·[<i>b</i><sub>d</sub>·<i>C</i><sub>W</sub> - (<i>z</i><sub>b</sub> - <i>T</i><sub>sc</sub>)] (m)；散货/油船免除该高度约束。</li>
            </ul>
        `
    },
    'stiffener_flange': {
        title: "📐 骨材翼缘面板与防倾肘板力学折减 (DNV Pt.3 Ch.3 Sec.1 [1.4.5])",
        img: "images/image5.png",
        desc: `
            <p style="margin: 0 0 8px 0; font-size: 14px; color: #1e3a8a;"><strong>📖 规范参数释义与边界约束 (DNV Pt.3 Ch.3 Sec.1 [1.4.5])：</strong></p>
            <ul style="margin: 0; padding-left: 20px;">
                <li><strong>四大型材力学差异</strong>：<br>
                    • <strong>球扁钢</strong>：公称尺寸按 DNV [1.4.1] 自动转为等效角钢尺寸计算；<br>
                    • <strong>焊接 T 型钢</strong>：截面对称，β = 0.50, γ = 1.00，全截面参与抗弯；<br>
                    • <strong>角钢</strong>：无防倾肘板时计算侧扭屈曲折减 β ≤ 0.50, γ ≤ 1.00；若倾角 φ<sub>w</sub> < 75° 计入偏心折减项 -<i>b</i><sub>f-ctr</sub>·cosφ<sub>w</sub>；<br>
                    • <strong>扁钢</strong>：无翼缘面板项，由纯腹板抵抗弯矩。
                </li>
                <li><strong>翼缘面板净面积 <i>A</i><sub>f</sub></strong>：焊接 T 型钢与角钢 <i>A</i><sub>f</sub> = <i>b</i><sub>f</sub>·<i>t</i><sub>f</sub> / 100 (cm²)。</li>
                <li><strong>侧扭屈曲折减系数 β 与 γ</strong>：未设防倾肘板角钢 β = [<i>t</i><sub>w</sub>²·ℓ<sub>bdg</sub>² / (80·<i>b</i><sub>f</sub>²·<i>t</i><sub>f</sub>·<i>h</i><sub>f-ctr</sub>)]·10⁶ + <i>t</i><sub>w</sub> / (2·<i>b</i><sub>f</sub>) ≤ 0.50，γ = (1 + √(3 + 12β)) / 4。</li>
            </ul>
        `
    }
};

// =============================================================================
// 1. 初始化入口与事件监听注册 (双保险自适应启动)
// =============================================================================

window.initSpecialHullApp = function() {
    try { checkHealth(); } catch (e) { console.error('checkHealth error:', e); }
    try { initGlobalSync(); } catch (e) { console.error('initGlobalSync error:', e); }
    try { initNavTabs(); } catch (e) { console.error('initNavTabs error:', e); }
    try { initSubTabs(); } catch (e) { console.error('initSubTabs error:', e); }
    try { initProfileDerive(); } catch (e) { console.error('initProfileDerive error:', e); }
    try { initHeaderActions(); } catch (e) { console.error('initHeaderActions error:', e); }
    try { initFormSubmits(); } catch (e) { console.error('initFormSubmits error:', e); }
    try { initExportButtons(); } catch (e) { console.error('initExportButtons error:', e); }
    try { initSubmoduleDropZones(); } catch (e) { console.error('initSubmoduleDropZones error:', e); }
    try { initModalDismiss(); } catch (e) { console.error('initModalDismiss error:', e); }

    // 页面加载即刻执行当前子模块计算，确保计算书与指标表立即呈现，杜绝空白
    window.runCurrentCalculation(window.currentTab || 'stem-breasthook');
};

if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', window.initSpecialHullApp);
} else {
    window.initSpecialHullApp();
}

// =============================================================================
// 2. 服务健康检测与主尺度同步
// =============================================================================

async function checkHealth() {
    const statusEl = document.getElementById('service-status');
    if (!statusEl) return;
    try {
        const res = await window.SpecialHullApi.getHealth();
        if (res && res.status === 'healthy') {
            statusEl.textContent = '● 服务运行中 (Port 8018)';
            statusEl.className = 'status-pill';
            statusEl.style.background = '#dcfce7';
            statusEl.style.color = '#166534';
        } else {
            statusEl.textContent = '○ 服务状态未知';
            statusEl.className = 'status-pill';
            statusEl.style.background = '#fef3c7';
            statusEl.style.color = '#92400e';
        }
    } catch (e) {
        statusEl.textContent = '✕ 服务未连接';
        statusEl.className = 'status-pill';
        statusEl.style.background = '#fee2e2';
        statusEl.style.color = '#991b1b';
    }
}

// =============================================================================
// DNV Table 2 材料系数 k 线性插值计算 (DNV Pt.3 Ch.3 Sec.1 [2.2] Table 2)
// =============================================================================
function calcDnvK(reh) {
    if (reh === null || reh === undefined || isNaN(reh)) return 1.0;
    const r = parseFloat(reh);
    if (r <= 235.0) return 1.000;
    if (r <= 315.0) {
        return parseFloat((1.00 - ((r - 235.0) / (315.0 - 235.0)) * (1.00 - 0.78)).toFixed(3));
    }
    if (r <= 355.0) {
        return parseFloat((0.78 - ((r - 315.0) / (355.0 - 315.0)) * (0.78 - 0.72)).toFixed(3));
    }
    if (r <= 390.0) {
        return parseFloat((0.72 - ((r - 355.0) / (390.0 - 355.0)) * (0.72 - 0.68)).toFixed(3));
    }
    if (r <= 460.0) {
        return parseFloat((0.68 - ((r - 390.0) / (460.0 - 390.0)) * (0.68 - 0.62)).toFixed(3));
    }
    return parseFloat((0.62 * 460.0 / r).toFixed(3));
}

function initGlobalSync() {
    const syncReHEl = document.getElementById('sync-ReH');
    const syncKEl = document.getElementById('sync-k');
    if (syncReHEl && syncKEl) {
        syncReHEl.addEventListener('input', () => {
            const reh = parseFloat(syncReHEl.value);
            if (!isNaN(reh)) {
                syncKEl.value = calcDnvK(reh);
            }
        });
    }

    // 监听各子模块内部 ReH 改变，联动对应的 k
    const submodules = ['s1', 's3', 's4', 's5', 's6', 's7', 's8'];
    submodules.forEach(prefix => {
        const rehEl = document.getElementById(`${prefix}-ReH`);
        const kEl = document.getElementById(`${prefix}-k`);
        if (rehEl && kEl) {
            rehEl.addEventListener('input', () => {
                const reh = parseFloat(rehEl.value);
                if (!isNaN(reh)) {
                    kEl.value = calcDnvK(reh);
                }
            });
        }
    });

    const btnSync = document.getElementById('btn-sync-all');
    if (!btnSync) return;

    btnSync.addEventListener('click', () => {
        const L = document.getElementById('sync-L').value;
        const B = document.getElementById('sync-B').value;
        const TSC = document.getElementById('sync-TSC').value;
        const Cb = document.getElementById('sync-Cb').value;
        const ReH = document.getElementById('sync-ReH').value;
        const k = document.getElementById('sync-k') ? document.getElementById('sync-k').value : calcDnvK(ReH);
        const tc = document.getElementById('sync-tc').value;

        const setVal = (id, val) => {
            const el = document.getElementById(id);
            if (el && val !== undefined && val !== '') el.value = val;
        };

        // Tab 1: 首柱
        setVal('s1-L', L); setVal('s1-ReH', ReH); setVal('s1-k', k); setVal('s1-t_corr', tc);
        // Tab 2: 螺旋桨柱
        setVal('s2-L', L);
        // Tab 3: 海底门箱
        setVal('s3-L', L); setVal('s3-ReH', ReH); setVal('s3-k', k); setVal('s3-t_corr', tc);
        // Tab 4: 侧推器筒体
        setVal('s4-L', L); setVal('s4-ReH', ReH); setVal('s4-k', k);
        // Tab 5: 机械基座
        setVal('s5-L', L); setVal('s5-ReH', ReH); setVal('s5-k', k); setVal('s5-tc', tc);
        // Tab 6: 箱冷
        setVal('s6-ReH', ReH); setVal('s6-k', k); setVal('s6-tc', tc);
        // Tab 7: 靠泊撞击
        setVal('s7-L', L); setVal('s7-B', B); setVal('s7-TSC', TSC); setVal('s7-ReH', ReH); setVal('s7-k', k); setVal('s7-tc', tc);
        // Tab 8: 防浪墙
        setVal('s8-L', L); setVal('s8-B', B); setVal('s8-TSC', TSC); setVal('s8-Cb', Cb); setVal('s8-ReH', ReH); setVal('s8-k', k);

        showToast('母型船尺度与材料系数 k 已成功同步至全部 8 个子模块！');

        // 同步后自动重新计算当前模块
        runCurrentCalculation(currentTab);
    });
}

function showToast(msg) {
    const container = document.getElementById('toast-container') || document.body;
    const toast = document.createElement('div');
    toast.className = 'toast';
    toast.textContent = msg;
    container.appendChild(toast);
    setTimeout(() => {
        toast.style.opacity = '0';
        toast.style.transition = 'opacity 0.3s ease';
        setTimeout(() => toast.remove(), 300);
    }, 2500);
}

// =============================================================================
// 3. 顶部横向选项卡与 Sub-Tabs 切换
// =============================================================================

window.switchTab = function(tab) {
    if (!tab) return;
    window.currentTab = tab;
    currentTab = tab;

    const navItems = document.querySelectorAll('.nav-tabs .nav-tab-item');
    const panes = document.querySelectorAll('.tab-pane');

    navItems.forEach(item => {
        if (item.dataset.tab === tab) {
            item.classList.add('active');
        } else {
            item.classList.remove('active');
        }
    });

    panes.forEach(pane => {
        if (pane.id === `pane-${tab}`) {
            pane.classList.add('active');
        } else {
            pane.classList.remove('active');
        }
    });

    // 切换后更新顶部导出 Excel 按钮状态
    const btnExportExcel = document.getElementById('btn-export-excel');
    if (btnExportExcel) {
        const results = (window.batchResultsStore && window.batchResultsStore[tab]) || [];
        btnExportExcel.disabled = !(results && results.length > 0);
    }

    // 若该模块尚未计算过，自动执行一次计算，杜绝白板
    if (!window.lastResults[tab]) {
        window.runCurrentCalculation(tab);
    }
};

function initNavTabs() {
    const navItems = document.querySelectorAll('.nav-tabs .nav-tab-item');
    navItems.forEach(item => {
        item.addEventListener('click', () => {
            const tab = item.dataset.tab;
            window.switchTab(tab);
        });
    });
}

function initSubTabs() {
    // 全局事件委托：无缝支持所有子模块下“📝 规范计算书”与“📊 关键指标表格”选项卡切换
    document.addEventListener('click', (e) => {
        const btn = e.target.closest('.sub-tab-btn');
        if (!btn) return;
        const bar = btn.closest('.sub-tabs-bar') || btn.closest('.sub-tab-bar');
        if (!bar) return;
        const targetId = btn.dataset.target;
        const parent = bar.parentElement;
        if (!parent) return;

        bar.querySelectorAll('.sub-tab-btn').forEach(b => b.classList.remove('active'));
        parent.querySelectorAll('.sub-tab-content').forEach(c => c.classList.remove('active'));

        btn.classList.add('active');
        const targetEl = document.getElementById(targetId);
        if (targetEl) targetEl.classList.add('active');
    });
}

// =============================================================================
// 4. 骨材塑性模数在线推导 (四型材动态联动)
// =============================================================================

window.deriveStiffenerZ = async function(submodule) {
    if (submodule === 's3' || submodule === 'sea-chest') {
        const ptypeEl = document.getElementById('s3-d-ptype');
        const btn = document.getElementById('btn-derive-s3');
        const payload = {
            profile_type: ptypeEl ? ptypeEl.value : 'bulb',
            h_w: parseFloat(document.getElementById('s3-d-hw')?.value || 200.0),
            t_w: parseFloat(document.getElementById('s3-d-tw')?.value || 10.0),
            t_p: parseFloat(document.getElementById('s3-d-tp')?.value || 12.0),
            b_f: parseFloat(document.getElementById('s3-d-bf')?.value || 100.0),
            t_f: parseFloat(document.getElementById('s3-d-tf')?.value || 12.0),
            phi_w_deg: parseFloat(document.getElementById('s3-d-phi_w')?.value || 90.0),
            has_tripping_bracket: document.getElementById('s3-d-tripping')?.value === 'true',
            l_bdg: parseFloat(document.getElementById('s3-l_bdg')?.value || 2.5)
        };
        try {
            if (btn) { btn.disabled = true; btn.innerText = '⏳ 推导中...'; }
            const res = await window.SpecialHullApi.deriveZ(payload);
            if (res && res.data && res.data.Z_pl) {
                const zact = document.getElementById('s3-Zact');
                if (zact) zact.value = res.data.Z_pl;
                showToast(`推导成功！净塑性模数 Z_pl = ${res.data.Z_pl} cm³ 已回填。`);
            }
        } catch (err) {
            alert('推导失败: ' + err.message);
        } finally {
            if (btn) { btn.disabled = false; btn.innerText = '⚡ 从截面尺寸推导实际剖面模数 Z'; }
        }
    } else if (submodule === 's8' || submodule === 'wave-breaker') {
        const ptypeEl = document.getElementById('s8-d-ptype');
        const btn = document.getElementById('btn-derive-s8');
        const payload = {
            profile_type: ptypeEl ? ptypeEl.value : 'bulb',
            h_w: parseFloat(document.getElementById('s8-d-hw')?.value || 200.0),
            t_w: parseFloat(document.getElementById('s8-d-tw')?.value || 10.0),
            t_p: parseFloat(document.getElementById('s8-d-tp')?.value || 12.0),
            b_f: parseFloat(document.getElementById('s8-d-bf')?.value || 100.0),
            t_f: parseFloat(document.getElementById('s8-d-tf')?.value || 12.0),
            phi_w_deg: parseFloat(document.getElementById('s8-d-phi_w')?.value || 90.0),
            has_tripping_bracket: document.getElementById('s8-d-tripping')?.value === 'true',
            l_bdg: parseFloat(document.getElementById('s8-l_bdg')?.value || 2.5)
        };
        try {
            if (btn) { btn.disabled = true; btn.innerText = '⏳ 推导中...'; }
            const res = await window.SpecialHullApi.deriveZ(payload);
            if (res && res.data && res.data.Z_pl) {
                const zact = document.getElementById('s8-Zact');
                if (zact) zact.value = res.data.Z_pl;
                showToast(`推导成功！扶强材模数 Z_pl = ${res.data.Z_pl} cm³ 已回填。`);
            }
        } catch (err) {
            alert('推导失败: ' + err.message);
        } finally {
            if (btn) { btn.disabled = false; btn.innerText = '⚡ 从截面尺寸推导扶强材模数 Z'; }
        }
    }
};

function initProfileDerive() {
    // 海底门箱型材推导联动
    const ptypeS3 = document.getElementById('s3-d-ptype');
    const flangeFrameS3 = document.getElementById('s3-flange-frame');
    if (ptypeS3 && flangeFrameS3) {
        ptypeS3.addEventListener('change', () => {
            const val = ptypeS3.value;
            flangeFrameS3.style.display = (val === 'tee' || val === 'angle') ? 'block' : 'none';
        });
    }

    const btnDeriveS3 = document.getElementById('btn-derive-s3');
    if (btnDeriveS3) {
        btnDeriveS3.addEventListener('click', () => window.deriveStiffenerZ('s3'));
    }

    // 防浪墙型材推导联动
    const ptypeS8 = document.getElementById('s8-d-ptype');
    const flangeFrameS8 = document.getElementById('s8-flange-frame');
    if (ptypeS8 && flangeFrameS8) {
        ptypeS8.addEventListener('change', () => {
            const val = ptypeS8.value;
            flangeFrameS8.style.display = (val === 'tee' || val === 'angle') ? 'block' : 'none';
        });
    }

    const btnDeriveS8 = document.getElementById('btn-derive-s8');
    if (btnDeriveS8) {
        btnDeriveS8.addEventListener('click', () => window.deriveStiffenerZ('s8'));
    }

    // 首柱板/棒切换
    const stemTypeSelect = document.getElementById('s1-stem_type');
    if (stemTypeSelect) {
        stemTypeSelect.addEventListener('change', () => {
            const isPlate = (stemTypeSelect.value === 'plate');
            const plateGrp = document.getElementById('group-s1-plate');
            const barGrp = document.getElementById('group-s1-bar');
            if (plateGrp) plateGrp.style.display = isPlate ? 'block' : 'none';
            if (barGrp) barGrp.style.display = isPlate ? 'none' : 'block';
        });
    }
}

// =============================================================================
// 5. 顶栏操作按钮组初始化与全局方法挂载 (与 BottomSlamming 100% 对齐)
// =============================================================================

window.downloadSubmoduleTemplate = function(tab) {
    tab = tab || window.currentTab || 'stem-breasthook';
    const url = window.SpecialHullApi.getTemplateUrl(tab);
    window.open(url, '_blank');
};

window.triggerBatchUpload = function(tab) {
    if (tab) {
        window.currentTab = tab;
        currentTab = tab;
    }
    const fileInput = document.getElementById('batch-file-input');
    if (fileInput) {
        fileInput.click();
    }
};

window.handleBatchFileInput = async function(fileInputEl) {
    if (!fileInputEl || !fileInputEl.files || fileInputEl.files.length === 0) return;
    const file = fileInputEl.files[0];
    const targetTab = window.currentTab || 'stem-breasthook';
    await window.handleSubmoduleBatchUpload(file, targetTab);
    fileInputEl.value = '';
};

window.exportBatchResults = async function(tab) {
    tab = tab || window.currentTab;
    const results = (window.batchResultsStore && window.batchResultsStore[tab]) || [];
    if (!results || results.length === 0) {
        alert('当前模块暂无批量计算结果数据，请先导入 Excel 进行计算！');
        return;
    }
    const btnExportExcel = document.getElementById('btn-export-excel');
    try {
        if (btnExportExcel) {
            btnExportExcel.disabled = true;
            btnExportExcel.innerText = '⏳ 导出中...';
        }
        const blob = await window.SpecialHullApi.exportBatchExcel(tab, results);
        downloadBlob(blob, `SpecialHull_${tab}_Calculated.xlsx`);
        showToast(`已成功导出 ${results.length} 行批量计算结果！`);
    } catch (err) {
        alert(`导出 Excel 失败: ${err.message}`);
    } finally {
        if (btnExportExcel) {
            btnExportExcel.disabled = false;
            btnExportExcel.innerText = '📊 导出计算结果';
        }
    }
};

window.resetCurrentForm = function(tab) {
    tab = tab || window.currentTab;
    const title = SUBMODULE_TITLES[tab] || tab;
    if (confirm(`确定恢复【${title}】为系统初始默认参数并重新校核吗？`)) {
        resetSubmoduleInputs(tab);
        window.runCurrentCalculation(tab);
    }
};

window.calculateCurrentSubmodule = function() {
    return window.runCurrentCalculation(window.currentTab);
};

function initHeaderActions() {
    // 1. 立即校核计算
    const btnCalc = document.getElementById('btn-calc');
    if (btnCalc) {
        btnCalc.addEventListener('click', () => window.runCurrentCalculation(window.currentTab));
    }

    // 2. 下载当前子模块的单表 Excel 模板
    const btnDownloadTpl = document.getElementById('btn-download-tpl');
    if (btnDownloadTpl) {
        btnDownloadTpl.addEventListener('click', () => window.downloadSubmoduleTemplate(window.currentTab));
    }

    // 3. 导入 Excel 批量计算
    const fileInput = document.getElementById('batch-file-input');
    const btnUploadFile = document.getElementById('btn-upload-file');
    if (btnUploadFile && fileInput) {
        btnUploadFile.addEventListener('click', () => window.triggerBatchUpload(window.currentTab));
    }
    if (fileInput) {
        fileInput.addEventListener('change', async (e) => {
            await window.handleBatchFileInput(e.target);
        });
    }

    // 4. 导出当前子模块批量计算结果为 Excel
    const btnExportExcel = document.getElementById('btn-export-excel');
    if (btnExportExcel) {
        btnExportExcel.addEventListener('click', () => window.exportBatchResults(window.currentTab));
    }

    // 5. 恢复默认参数
    const btnReset = document.getElementById('btn-reset');
    if (btnReset) {
        btnReset.addEventListener('click', () => window.resetCurrentForm(window.currentTab));
    }
}

function initFormSubmits() {
    Object.keys(SUBMODULE_TITLES).forEach(tab => {
        const form = document.getElementById(`form-${tab}`);
        if (form) {
            form.addEventListener('submit', (e) => {
                e.preventDefault();
                runCurrentCalculation(tab);
            });
        }
    });
}

function resetSubmoduleInputs(tab) {
    const setVal = (id, val) => {
        const el = document.getElementById(id);
        if (el) el.value = val;
    };
    switch (tab) {
        case 'stem-breasthook':
            setVal('s1-L', '200.0'); setVal('s1-S_B', '1.8'); setVal('s1-s', '800.0');
            setVal('s1-stem_type', 'plate'); setVal('s1-ReH', '235.0'); setVal('s1-t_corr', '1.5');
            setVal('s1-t_plate', '22.0'); setVal('s1-A_b', '250.0'); setVal('s1-t_w', '14.0');
            document.getElementById('group-s1-plate').style.display = 'block';
            document.getElementById('group-s1-bar').style.display = 'none';
            break;
        case 'propeller-post':
            setVal('s2-L', '200.0'); setVal('s2-post_type', 'welded'); setVal('s2-dp', '320.0');
            setVal('s2-sole_piece', 'true'); setVal('s2-t_boss', '80.0'); setVal('s2-Zx', '3800.0');
            break;
        case 'sea-chest':
            setVal('s3-b', '800.0'); setVal('s3-s', '800.0'); setVal('s3-l_bdg', '2.5'); setVal('s3-Po', '2.0');
            setVal('s3-L', '200.0'); setVal('s3-ReH', '235.0'); setVal('s3-t_corr', '1.5');
            setVal('s3-tact', '16.0'); setVal('s3-Zact', '350.0');
            setVal('s3-d-ptype', 'bulb'); setVal('s3-d-hw', '200.0'); setVal('s3-d-tw', '10.0');
            setVal('s3-d-tp', '12.0'); setVal('s3-d-bf', '100.0'); setVal('s3-d-tf', '12.0');
            setVal('s3-d-phi_w', '90.0'); setVal('s3-d-tripping', 'false');
            document.getElementById('s3-flange-frame').style.display = 'none';
            break;
        case 'thruster-tunnel':
            setVal('s4-d', '1200.0'); setVal('s4-L', '200.0'); setVal('s4-ts_gr', '20.0');
            setVal('s4-alpha_W', '45.0'); setVal('s4-ReH', '235.0'); setVal('s4-tside_net', '12.0');
            setVal('s4-tact', '22.0'); setVal('s4-Ract', '18.0'); setVal('s4-rpm', '250.0'); setVal('s4-blades', '4');
            break;
        case 'machinery-foundation':
            setVal('s5-L', '200.0'); setVal('s5-PS', '4500.0'); setVal('s5-ReH', '235.0');
            setVal('s5-tc', '1.5'); setVal('s5-tib', '22.0'); setVal('s5-tseat', '35.0');
            break;
        case 'box-cooler':
            setVal('s6-s', '600.0'); setVal('s6-d_open', '800.0'); setVal('s6-ReH', '235.0');
            setVal('s6-tc', '1.5'); setVal('s6-tdiv', '12.0'); setVal('s6-tbase', '38.0');
            break;
        case 'berthing-impact':
            setVal('s7-L', '200.0'); setVal('s7-B', '32.2'); setVal('s7-TSC', '11.5'); setVal('s7-b', '800.0');
            setVal('s7-ReH', '235.0'); setVal('s7-tc', '1.5'); setVal('s7-tact', '18.0'); setVal('s7-Tbal', '6.0');
            break;
        case 'wave-breaker':
            setVal('s8-L', '200.0'); setVal('s8-B', '32.2'); setVal('s8-TSC', '11.5'); setVal('s8-Cb', '0.80');
            setVal('s8-x', '170.0'); setVal('s8-z', '15.0'); setVal('s8-zb', '18.5'); setVal('s8-alpha_W', '60.0');
            setVal('s8-b', '800.0'); setVal('s8-s', '800.0'); setVal('s8-l_bdg', '2.5'); setVal('s8-ReH', '235.0');
            setVal('s8-tact', '14.0'); setVal('s8-Zact', '350.0'); setVal('s8-is_cont', 'true');
            setVal('s8-d-ptype', 'bulb'); setVal('s8-d-hw', '200.0'); setVal('s8-d-tw', '10.0');
            setVal('s8-d-tp', '12.0'); setVal('s8-d-bf', '100.0'); setVal('s8-d-tf', '12.0');
            setVal('s8-d-phi_w', '90.0'); setVal('s8-d-tripping', 'false');
            document.getElementById('s8-flange-frame').style.display = 'none';
            break;
    }
}

// =============================================================================
// 6. DOM 安全取值与参数构造
// =============================================================================

function getVal(id, defaultVal = '') {
    const el = document.getElementById(id);
    return (el && el.value !== undefined) ? el.value.trim() : defaultVal;
}

function getFloat(id, defaultVal = 0.0) {
    const el = document.getElementById(id);
    if (!el || el.value === '' || el.value === null || el.value === undefined) return defaultVal;
    const v = parseFloat(el.value);
    return isNaN(v) ? defaultVal : v;
}

function getFloatOrNull(id) {
    const el = document.getElementById(id);
    if (!el || el.value === '' || el.value === null || el.value === undefined) return null;
    const v = parseFloat(el.value);
    return isNaN(v) ? null : v;
}

function getIntOrNull(id) {
    const el = document.getElementById(id);
    if (!el || el.value === '' || el.value === null || el.value === undefined) return null;
    const v = parseInt(el.value, 10);
    return isNaN(v) ? null : v;
}

function parseSubmoduleInputs(tab) {
    switch (tab) {
        case 'stem-breasthook':
            return {
                L: getFloat('s1-L', 200.0),
                S_B: getFloat('s1-S_B', 1.8),
                s: getFloat('s1-s', 800.0),
                stem_type: getVal('s1-stem_type', 'plate'),
                ReH: getFloat('s1-ReH', 235.0),
                k: getFloat('s1-k', getFloat('sync-k', 1.0)),
                t_corr: getFloat('s1-t_corr', 1.5),
                t_plate_stem_actual_gross: getFloatOrNull('s1-t_plate'),
                A_b_actual: getFloatOrNull('s1-A_b'),
                t_w_actual_gross: getFloatOrNull('s1-t_w')
            };
        case 'propeller-post':
            return {
                L: getFloat('s2-L', 200.0),
                post_type: getVal('s2-post_type', 'welded'),
                d_p: getFloat('s2-dp', 320.0),
                has_sole_piece: getVal('s2-sole_piece', 'true') === 'true',
                t_boss_actual_gross: getFloatOrNull('s2-t_boss'),
                Zx_actual: getFloatOrNull('s2-Zx'),
                k: getFloat('sync-k', 1.0)
            };
        case 'sea-chest':
            return {
                b: getFloat('s3-b', 800.0),
                s: getFloat('s3-s', 800.0),
                l_bdg: getFloat('s3-l_bdg', 2.5),
                P_o: getFloat('s3-Po', 2.0),
                L: getFloat('s3-L', 200.0),
                ReH: getFloat('s3-ReH', 235.0),
                k: getFloat('s3-k', getFloat('sync-k', 1.0)),
                t_corr: getFloat('s3-t_corr', 1.5),
                t_actual_gross: getFloatOrNull('s3-tact'),
                Z_actual: getFloatOrNull('s3-Zact')
            };
        case 'thruster-tunnel':
            return {
                d: getFloat('s4-d', 1200.0),
                L: getFloat('s4-L', 200.0),
                t_s_gr: getFloat('s4-ts_gr', 20.0),
                alpha_W: getFloat('s4-alpha_W', 45.0),
                ReH: getFloat('s4-ReH', 235.0),
                k: getFloat('s4-k', getFloat('sync-k', 1.0)),
                t_side_shell_net: getFloat('s4-tside_net', 0.0),
                t_actual_gross: getFloatOrNull('s4-tact'),
                t_corr: getFloat('sync-tc', 1.5),
                R_actual: getFloatOrNull('s4-Ract'),
                n_rpm: getFloatOrNull('s4-rpm') || 250.0,
                z_blades: getIntOrNull('s4-blades') || 4
            };
        case 'machinery-foundation':
            return {
                L: getFloat('s5-L', 200.0),
                P_S: getFloat('s5-PS', 4500.0),
                ReH: getFloat('s5-ReH', 235.0),
                k: getFloat('s5-k', getFloat('sync-k', 1.0)),
                t_ib_actual_gross: getFloatOrNull('s5-tib'),
                t_corr: getFloat('s5-tc', 1.5),
                t_seat_actual_gross: getFloatOrNull('s5-tseat')
            };
        case 'box-cooler':
            return {
                s: getFloat('s6-s', 600.0),
                d_opening: getFloat('s6-d_open', 800.0),
                ReH: getFloat('s6-ReH', 235.0),
                k: getFloat('s6-k', getFloat('sync-k', 1.0)),
                t_divider_actual_gross: getFloatOrNull('s6-tdiv'),
                t_base_actual_gross: getFloatOrNull('s6-tbase'),
                t_corr: getFloat('s6-tc', 1.5)
            };
        case 'berthing-impact':
            return {
                L: getFloat('s7-L', 200.0),
                B: getFloat('s7-B', 32.2),
                T_SC: getFloat('s7-TSC', 11.5),
                b: getFloat('s7-b', 800.0),
                ReH: getFloat('s7-ReH', 235.0),
                k: getFloat('s7-k', getFloat('sync-k', 1.0)),
                t_actual_gross: getFloatOrNull('s7-tact'),
                t_corr: getFloat('s7-tc', 1.5),
                T_bal: getFloat('s7-Tbal', 6.0)
            };
        case 'wave-breaker':
            return {
                L: getFloat('s8-L', 200.0),
                B: getFloat('s8-B', 32.2),
                T_SC: getFloat('s8-TSC', 11.5),
                x: getFloat('s8-x', 170.0),
                z: getFloat('s8-z', 15.0),
                z_b: getFloat('s8-zb', 18.5),
                Cb: getFloat('s8-Cb', 0.80),
                alpha_W: getFloat('s8-alpha_W', 60.0),
                b: getFloat('s8-b', 800.0),
                s: getFloat('s8-s', 800.0),
                l_bdg: getFloat('s8-l_bdg', 2.5),
                ReH: getFloat('s8-ReH', 235.0),
                k: getFloat('s8-k', getFloat('sync-k', 1.0)),
                is_container_ship: getVal('s8-is_cont', 'true') === 'true',
                t_actual_gross: getFloatOrNull('s8-tact'),
                t_corr: 1.5,
                Z_actual: getFloatOrNull('s8-Zact')
            };
        default:
            return {};
    }
}

// =============================================================================
// 7. 校核结果汇总与关键指标生成
// =============================================================================

function summarizeSubmoduleResults(tab, d) {
    if (!d) return { isPass: true, text: '✅ 校核完成', metrics: [] };

    switch (tab) {
        case 'stem-breasthook': {
            const pOk = d.plate_stem_compliant;
            const bOk = d.bar_stem_compliant;
            const wOk = d.breasthook_compliant;
            const isPass = (pOk !== false && bOk !== false && wOk !== false);
            return {
                isPass: isPass,
                text: isPass ? '✅ 首柱与隔板校核全部合格 (PASS)' : '❌ 存在不合格指标 (FAIL)',
                metrics: [
                    { label: '板首柱净板厚要求', val: `${d.t_plate_stem_req_mm || '-'} mm`, act: d.t_plate_stem_actual_net_mm ? `${d.t_plate_stem_actual_net_mm} mm` : '-', ok: pOk },
                    { label: '首柱设计上限值', val: `${d.t_plate_stem_max_limit_mm || '-'} mm`, act: '-', ok: null },
                    { label: '棒首柱截面积要求', val: `${d.A_b_req_cm2 || '-'} cm²`, act: d.A_b_actual_cm2 ? `${d.A_b_actual_cm2} cm²` : '-', ok: bOk },
                    { label: '制荡隔板要求净厚', val: `${d.t_w_breasthook_req_mm || '-'} mm`, act: d.t_w_actual_net_mm ? `${d.t_w_actual_net_mm} mm` : '-', ok: wOk }
                ]
            };
        }
        case 'propeller-post': {
            const bOk = d.boss_compliant;
            const isPass = (bOk !== false);
            return {
                isPass: isPass,
                text: isPass ? '✅ 螺旋桨柱与轴包校核完成' : '❌ 轴包板厚度不足 (FAIL)',
                metrics: [
                    { label: '轴包轮毂要求毛厚', val: `${d.t_boss_gross_req_mm || '-'} mm`, act: d.t_boss_actual_gross_mm ? `${d.t_boss_actual_gross_mm} mm` : '-', ok: bOk },
                    { label: '柱体要求剖面模数 Zx', val: `${d.Zx_req_cm3 || '-'} cm³`, act: d.Zx_actual_cm3 ? `${d.Zx_actual_cm3} cm³` : '-', ok: true },
                    { label: '柱截面长宽 a × b', val: `${d.a_mm || '-'} × ${d.b_mm || '-'} mm`, act: '-', ok: true },
                    { label: '侧壁板毛厚度 t1', val: `${d.t1_mm || '-'} mm`, act: '-', ok: true }
                ]
            };
        }
        case 'sea-chest': {
            const pOk = d.plate_compliant;
            const sOk = d.stiffener_compliant;
            const isPass = (pOk !== false && sOk !== false);
            const po = d.P_o_bar !== undefined ? d.P_o_bar : (d.applied_P_o_bar || 2.0);
            return {
                isPass: isPass,
                text: isPass ? '✅ 海底门箱板厚与骨材全部合格 (PASS)' : '❌ 存在不合格项 (FAIL)',
                metrics: [
                    { label: '设计载荷压头 P_o', val: `${po} bar`, act: '-', ok: true },
                    { label: '门箱外板要求净厚', val: `${d.t_net_req_mm || '-'} mm`, act: d.t_actual_net_mm ? `${d.t_actual_net_mm} mm` : '-', ok: pOk },
                    { label: '扶强材净截面模数', val: `${d.Z_net_req_cm3 || '-'} cm³`, act: d.Z_actual_cm3 ? `${d.Z_actual_cm3} cm³` : '-', ok: sOk }
                ]
            };
        }
        case 'thruster-tunnel': {
            const tOk = d.tunnel_compliant;
            const rOk = d.corner_compliant;
            const isPass = (tOk !== false && rOk !== false);
            const reqT = d.t_net_design_req_mm || d.t_net_design_mm || '-';
            const reqR = d.R_corner_req_mm || d.R_req_mm || '-';
            return {
                isPass: isPass,
                text: isPass ? '✅ 筒壁板厚与打磨圆角全部合格 (PASS)' : '❌ 存在不合格指标 (FAIL)',
                metrics: [
                    { label: '筒壁设计净厚度要求', val: `${reqT} mm`, act: d.t_actual_net_mm ? `${d.t_actual_net_mm} mm` : '-', ok: tOk },
                    { label: '支架过渡圆角 R_req', val: `${reqR} mm`, act: d.R_actual_mm ? `${d.R_actual_mm} mm` : '-', ok: rOk },
                    { label: '叶片通过频率 f_blade', val: d.f_blade_hz ? `${d.f_blade_hz} Hz` : '-', act: '-', ok: true }
                ]
            };
        }
        case 'machinery-foundation': {
            const ibOk = (d.ib_compliant !== undefined) ? d.ib_compliant : d.inner_bottom_compliant;
            const stOk = (d.seat_compliant !== undefined) ? d.seat_compliant : d.seat_plate_compliant;
            const isPass = (ibOk !== false && stOk !== false);
            const reqIb = d.t_min_ib_standard_mm || d.t_ib_req_mm || '-';
            const reqSeat = d.t_seat_recommended_gross_mm || d.t_seat_req_mm || '-';
            return {
                isPass: isPass,
                text: isPass ? '✅ 动力设备基座校核合格 (PASS)' : '❌ 存在不足项 (FAIL)',
                metrics: [
                    { label: '内底板标准要求净厚', val: `${reqIb} mm`, act: d.t_ib_actual_net_mm ? `${d.t_ib_actual_net_mm} mm` : '-', ok: ibOk },
                    { label: '基座面板推荐毛厚', val: `${reqSeat} mm`, act: d.t_seat_actual_gross_mm ? `${d.t_seat_actual_gross_mm} mm` : '-', ok: stOk },
                    { label: '螺栓区垫板净厚要求', val: `${d.t_net_bolting_req_mm || '-'} mm`, act: '-', ok: true }
                ]
            };
        }
        case 'box-cooler': {
            const dOk = d.divider_compliant;
            const bOk = d.base_compliant;
            const isPass = (dOk !== false && bOk !== false);
            const reqDiv = d.t_net_divider_req_mm || d.t_divider_req_mm || '-';
            const reqBase = d.t_net_bottom_plate_req_mm || d.t_base_req_mm || '-';
            return {
                isPass: isPass,
                text: isPass ? '✅ 箱式冷却器围井校核全部合格 (PASS)' : '❌ 存在不满足项 (FAIL)',
                metrics: [
                    { label: '分隔板要求净厚', val: `${reqDiv} mm`, act: d.t_divider_actual_net_mm ? `${d.t_divider_actual_net_mm} mm` : '-', ok: dOk },
                    { label: '管座安装底板要求净厚', val: `${reqBase} mm`, act: d.t_base_actual_net_mm ? `${d.t_base_actual_net_mm} mm` : '-', ok: bOk }
                ]
            };
        }
        case 'berthing-impact': {
            const isPass = (d.compliant !== false);
            const rangeStr = (d.vertical_extent_lower_m && d.vertical_extent_upper_m)
                ? `${d.vertical_extent_lower_m} ~ ${d.vertical_extent_upper_m} m`
                : '-';
            return {
                isPass: isPass,
                text: isPass ? '✅ 舷侧外板抗靠泊撞击强度充足 (PASS)' : '❌ 舷侧板厚不足 (FAIL)',
                metrics: [
                    { label: '靠泊带垂直范围', val: rangeStr, act: '-', ok: true },
                    { label: '舷侧外板要求净厚', val: `${d.t_net_req_mm || '-'} mm`, act: (d.t_actual_net_mm !== undefined && d.t_actual_net_mm !== null) ? `${d.t_actual_net_mm} mm` : '-', ok: d.compliant },
                    { label: '舷侧外板折算毛厚', val: `${d.t_gross_req_mm || '-'} mm`, act: '-', ok: true }
                ]
            };
        }
        case 'wave-breaker': {
            const pOk = d.plate_compliant;
            const sOk = d.stiffener_compliant;
            const isPass = (pOk !== false && sOk !== false);
            return {
                isPass: isPass,
                text: isPass ? '✅ 防浪墙板厚与扶强材全部合格 (PASS)' : '❌ 存在不合格项 (FAIL)',
                metrics: [
                    { label: '设计波浪冲击压强', val: `${d.P_BW_design_kpa || '-'} kN/m²`, act: '-', ok: true },
                    { label: '墙板要求净厚度', val: `${d.t_net_req_mm || '-'} mm`, act: d.t_actual_net_mm ? `${d.t_actual_net_mm} mm` : '-', ok: pOk },
                    { label: '扶强材净截面模数', val: `${d.Z_net_req_cm3 || '-'} cm³`, act: d.Z_actual_cm3 ? `${d.Z_actual_cm3} cm³` : '-', ok: sOk },
                    { label: '防浪墙最低要求高度', val: d.h_W_min_m ? `${d.h_W_min_m} m` : '免除', act: '-', ok: true }
                ]
            };
        }
        default:
            return { isPass: true, text: '✅ 校核完成', metrics: [] };
    }
}

// =============================================================================
// 8. 实时计算主逻辑
// =============================================================================

window.runCurrentCalculation = async function(tab) {
    if (!tab) tab = window.currentTab || currentTab || 'stem-breasthook';
    const payload = parseSubmoduleInputs(tab);
    const reportContainer = document.getElementById(`report-container-${tab}`);
    const summaryEl = document.getElementById(`result-summary-${tab}`);
    const tableContainer = document.getElementById(`table-container-${tab}`);

    if (summaryEl) {
        summaryEl.className = 'result-badge';
        summaryEl.textContent = '⏳ 正在执行 DNV Pt.3 Ch.10 Sec.6 规范校核...';
    }
    if (reportContainer) {
        reportContainer.innerHTML = '<div style="color:#2563eb; font-weight:600; padding:12px;">⏳ 正在执行规范公式运算并渲染计算书...</div>';
    }

    try {
        const res = await window.SpecialHullApi.calculate(tab, payload);
        const data = res.data || {};
        lastInputs[tab] = payload;
        lastResults[tab] = data;

        // 1. 更新顶部状态徽章
        const summary = summarizeSubmoduleResults(tab, data);
        if (summaryEl) {
            summaryEl.className = `result-badge ${summary.isPass ? 'pass' : 'fail'}`;
            summaryEl.textContent = summary.text;
        }

        // 2. 渲染规范 Markdown / LaTeX 计算书
        if (reportContainer) {
            const md = data.report_md || '# 规范计算书\n未包含推导内容。';
            renderMarkdownInto(reportContainer, md);
        }

        // 3. 渲染关键指标表格
        if (tableContainer && summary.metrics) {
            let html = '<table class="metrics-table"><thead><tr><th>校核指标项</th><th>规范要求值</th><th>实际提供值</th><th>合规状态</th></tr></thead><tbody>';
            summary.metrics.forEach(m => {
                let statusHtml = '<span style="color:#64748b;">-</span>';
                if (m.ok === true) statusHtml = '<span style="color:#16a34a; font-weight:700;">✅ 合格</span>';
                else if (m.ok === false) statusHtml = '<span style="color:#dc2626; font-weight:700;">❌ 不足</span>';

                html += `<tr>
                    <td style="font-weight:600;">${escapeHtml(m.label)}</td>
                    <td>${escapeHtml(String(m.val))}</td>
                    <td>${escapeHtml(String(m.act))}</td>
                    <td>${statusHtml}</td>
                </tr>`;
            });
            html += '</tbody></table>';
            tableContainer.innerHTML = html;
        }

    } catch (err) {
        if (summaryEl) {
            summaryEl.className = 'result-badge fail';
            summaryEl.textContent = `❌ 计算失败: ${err.message}`;
        }
        if (reportContainer) {
            reportContainer.innerHTML = `<div style="color:#dc2626; padding:12px;"><strong>计算错误:</strong> ${escapeHtml(err.message)}</div>`;
        }
    }
}

function renderMarkdownInto(container, mdText) {
    if (!container) return;
    if (window.MarkdownRenderer && typeof window.MarkdownRenderer.render === 'function') {
        const html = window.MarkdownRenderer.render(mdText, container);
        if (html) container.innerHTML = html;
    } else {
        container.innerHTML = `<pre style="white-space: pre-wrap; font-family: monospace;">${escapeHtml(mdText)}</pre>`;
    }
}

function escapeHtml(str) {
    return String(str)
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#039;");
}

// =============================================================================
// 9. 导出计算书 (Markdown & Word .docx)
// =============================================================================

function initExportButtons() {
    // 导出 Markdown
    document.querySelectorAll('.btn-export-md').forEach(btn => {
        btn.addEventListener('click', async () => {
            const tab = btn.dataset.tab || currentTab;
            const title = SUBMODULE_TITLES[tab] || tab;
            const res = lastResults[tab];
            if (!res || !res.report_md) {
                alert('请先执行校核计算后再导出计算书！');
                return;
            }
            try {
                btn.disabled = true;
                btn.innerText = '⏳ 导出中...';
                const blob = await window.SpecialHullApi.exportMarkdown(tab, lastInputs[tab], res, `DNV_${title}_规范计算书`);
                downloadBlob(blob, `DNV_${tab}_Calculation_Report.md`);
                showToast(`已成功导出【${title}】Markdown 规范计算书！`);
            } catch (err) {
                alert(`导出 Markdown 失败: ${err.message}`);
            } finally {
                btn.disabled = false;
                btn.innerText = '📄 导出 Markdown';
            }
        });
    });

    // 导出专业 Word (.docx)
    document.querySelectorAll('.btn-export-docx').forEach(btn => {
        btn.addEventListener('click', async () => {
            const tab = btn.dataset.tab || currentTab;
            const title = SUBMODULE_TITLES[tab] || tab;
            const res = lastResults[tab];
            if (!res) {
                alert('请先执行校核计算后再导出计算书！');
                return;
            }
            try {
                btn.disabled = true;
                btn.innerText = '⏳ 生成 Word...';
                const blob = await window.SpecialHullApi.exportWord(tab, lastInputs[tab], res, `DNV ${title} 规范计算报告`);
                downloadBlob(blob, `DNV_${tab}_Calculation_Report.docx`);
                showToast(`已成功导出【${title}】专业 Word 规范计算报告！`);
            } catch (err) {
                alert(`导出 Word 失败: ${err.message}`);
            } finally {
                btn.disabled = false;
                btn.innerText = '📑 导出 Word';
            }
        });
    });
}

function downloadBlob(blob, filename) {
    const url = window.URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.style.display = 'none';
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    window.URL.revokeObjectURL(url);
    a.remove();
}

// =============================================================================
// 10. 子模块独立 Excel 批量上传与对比渲染
// =============================================================================

window.switchBatchViewMode = function(tab, mode) {
    if (!tab) tab = window.currentTab;
    window.batchViewModeStore[tab] = mode;
    batchViewModeStore[tab] = mode;
    const toggleBar = document.getElementById(`batch-toggle-${tab}`);
    if (toggleBar) {
        const btnTrans = toggleBar.querySelector('.btn-toggle-transposed');
        const btnFlat = toggleBar.querySelector('.btn-toggle-flat');
        if (btnTrans && btnFlat) {
            if (mode === 'transposed') {
                btnTrans.className = 'btn btn-sm btn-primary btn-toggle-transposed';
                btnFlat.className = 'btn btn-sm btn-outline btn-toggle-flat';
            } else {
                btnFlat.className = 'btn btn-sm btn-primary btn-toggle-flat';
                btnTrans.className = 'btn btn-sm btn-outline btn-toggle-transposed';
            }
        }
    }
    renderBatchTable(tab);
};

function initSubmoduleDropZones() {
    Object.keys(SUBMODULE_TITLES).forEach(tab => {
        const dropZone = document.getElementById(`drop-zone-${tab}`);
        if (dropZone) {
            dropZone.addEventListener('click', () => {
                window.triggerBatchUpload(tab);
            });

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
                if (files && files.length > 0) {
                    await window.handleSubmoduleBatchUpload(files[0], tab);
                }
            });
        }

        // 视图切换按钮绑定
        const toggleBar = document.getElementById(`batch-toggle-${tab}`);
        if (toggleBar) {
            const btnTrans = toggleBar.querySelector('.btn-toggle-transposed');
            const btnFlat = toggleBar.querySelector('.btn-toggle-flat');
            if (btnTrans) {
                btnTrans.addEventListener('click', () => window.switchBatchViewMode(tab, 'transposed'));
            }
            if (btnFlat) {
                btnFlat.addEventListener('click', () => window.switchBatchViewMode(tab, 'flat'));
            }
        }
    });
}

window.handleSubmoduleBatchUpload = async function(file, tab) {
    tab = tab || window.currentTab || 'stem-breasthook';
    const statusBar = document.getElementById(`batch-status-${tab}`);
    const toggleBar = document.getElementById(`batch-toggle-${tab}`);
    const wrapper = document.getElementById(`batch-table-wrapper-${tab}`);

    if (statusBar) {
        statusBar.style.display = 'block';
        statusBar.style.color = '#2563eb';
        statusBar.innerText = `⏳ 正在解析 ${file.name} 并进行【${SUBMODULE_TITLES[tab] || tab}】批量规范计算...`;
    }

    try {
        const res = await window.SpecialHullApi.uploadBatchFile(file, tab);
        const rows = res.data || [];
        batchResultsStore[tab] = rows;

        if (statusBar) {
            statusBar.style.color = '#16a34a';
            statusBar.innerText = `✅ 成功完成 ${rows.length} 行工况批量规范计算！(点击任意行可查看详细计算书)`;
        }

        const btnExportExcel = document.getElementById('btn-export-excel');
        if (btnExportExcel) btnExportExcel.disabled = false;

        if (rows.length > 0) {
            if (toggleBar) toggleBar.style.display = 'flex';
            if (wrapper) wrapper.style.display = 'block';
            renderBatchTable(tab);
        }
    } catch (err) {
        if (statusBar) {
            statusBar.style.color = '#dc2626';
            statusBar.innerText = `❌ 批量计算失败: ${err.message}`;
        }
    }
}

function renderBatchTable(tab) {
    const rows = batchResultsStore[tab] || [];
    const thead = document.getElementById(`batch-thead-${tab}`);
    const tbody = document.getElementById(`batch-tbody-${tab}`);
    const mode = batchViewModeStore[tab] || 'transposed';

    if (!thead || !tbody) return;

    if (rows.length === 0) {
        thead.innerHTML = '';
        tbody.innerHTML = '<tr><td colspan="5" style="text-align:center; color:#94a3b8; padding:20px;">暂无批量计算数据</td></tr>';
        return;
    }

    if (mode === 'transposed') {
        renderTransposedBatchTable(tab, rows, thead, tbody);
    } else {
        renderFlatBatchTable(tab, rows, thead, tbody);
    }
}

function renderTransposedBatchTable(tab, rows, thead, tbody) {
    const sample = rows[0] || {};
    const inputKeys = Object.keys(sample.inputs || {}).filter(k => k !== '工况名称');
    const resultKeys = Object.keys(sample.results || {}).filter(k => !['report_md', 'mandatory_checklist', 'transition_guidance', 'vibration_guidance'].includes(k));

    let thHtml = '<tr><th style="width:200px; position:sticky; left:0; background:#f1f5f9; z-index:2;">参数 / 指标</th>';
    rows.forEach((r, idx) => {
        const name = r.case_name || `工况 ${idx + 1}`;
        thHtml += `<th style="text-align:center; min-width:130px;" title="点击可查看该行规范计算书">${escapeHtml(name)}</th>`;
    });
    thHtml += '</tr>';
    thead.innerHTML = thHtml;

    let bodyHtml = '';

    // 1. 结论状态行
    bodyHtml += '<tr style="background:#f8fafc; font-weight:700;"><td style="position:sticky; left:0; background:#f8fafc; z-index:1;">综合判定</td>';
    rows.forEach(r => {
        const pass = r.is_compliant || r.status === 'PASS';
        const color = pass ? '#16a34a' : '#dc2626';
        const text = pass ? '✅ 合格 (PASS)' : '❌ 不合格 (FAIL)';
        bodyHtml += `<td style="text-align:center; color:${color}; cursor:pointer;" onclick="viewBatchRowModal('${tab}', ${r.row_index - 1})">${text}</td>`;
    });
    bodyHtml += '</tr>';

    // 2. 输入参数分组
    bodyHtml += '<tr class="batch-group-header"><td colspan="' + (rows.length + 1) + '">📥 设计输入参数</td></tr>';
    inputKeys.forEach(k => {
        bodyHtml += `<tr><td style="position:sticky; left:0; background:#ffffff; z-index:1; font-weight:600;">${k}</td>`;
        rows.forEach(r => {
            const v = r.inputs ? r.inputs[k] : '-';
            bodyHtml += `<td style="text-align:center; cursor:pointer;" onclick="viewBatchRowModal('${tab}', ${r.row_index - 1})">${v !== undefined && v !== null ? v : '-'}</td>`;
        });
        bodyHtml += '</tr>';
    });

    // 3. 输出指标分组
    bodyHtml += '<tr class="batch-group-header"><td colspan="' + (rows.length + 1) + '">📤 规范校核指标</td></tr>';
    resultKeys.forEach(k => {
        bodyHtml += `<tr><td style="position:sticky; left:0; background:#ffffff; z-index:1; font-weight:600;">${k}</td>`;
        rows.forEach(r => {
            const v = r.results ? r.results[k] : '-';
            let formatted = (typeof v === 'number') ? v.toFixed(2) : String(v !== undefined && v !== null ? v : '-');
            bodyHtml += `<td style="text-align:center; cursor:pointer;" onclick="viewBatchRowModal('${tab}', ${r.row_index - 1})">${formatted}</td>`;
        });
        bodyHtml += '</tr>';
    });

    tbody.innerHTML = bodyHtml;
}

function renderFlatBatchTable(tab, rows, thead, tbody) {
    const sample = rows[0] || {};
    const inputKeys = Object.keys(sample.inputs || {}).filter(k => k !== '工况名称');
    const resultKeys = Object.keys(sample.results || {}).filter(k => !['report_md', 'mandatory_checklist', 'transition_guidance', 'vibration_guidance'].includes(k));

    let thHtml = '<tr><th style="width:50px;">#</th><th style="min-width:130px;">工况名称</th><th>合规判定</th>';
    inputKeys.forEach(k => { thHtml += `<th>输入: ${k}</th>`; });
    resultKeys.forEach(k => { thHtml += `<th>输出: ${k}</th>`; });
    thHtml += '<th style="text-align:center;">操作</th></tr>';
    thead.innerHTML = thHtml;

    let bodyHtml = '';
    rows.forEach((r, idx) => {
        const pass = r.is_compliant || r.status === 'PASS';
        const color = pass ? '#16a34a' : '#dc2626';
        const text = pass ? '✅ PASS' : '❌ FAIL';

        bodyHtml += `<tr onclick="viewBatchRowModal('${tab}', ${idx})">
            <td>${r.row_index || idx + 1}</td>
            <td style="font-weight:600;">${escapeHtml(r.case_name || '')}</td>
            <td style="color:${color}; font-weight:700;">${text}</td>
        `;

        inputKeys.forEach(k => {
            const v = r.inputs ? r.inputs[k] : '-';
            bodyHtml += `<td>${v !== undefined && v !== null ? v : '-'}</td>`;
        });

        resultKeys.forEach(k => {
            const v = r.results ? r.results[k] : '-';
            const formatted = (typeof v === 'number') ? v.toFixed(2) : String(v !== undefined && v !== null ? v : '-');
            bodyHtml += `<td>${formatted}</td>`;
        });

        bodyHtml += `<td style="text-align:center;"><button type="button" class="btn btn-sm btn-outline" style="font-size:11px; padding:1px 6px;">查看计算书</button></td></tr>`;
    });

    tbody.innerHTML = bodyHtml;
}

// =============================================================================
// 11. 弹窗控制逻辑 (DNV 规范示意图与计算书穿透)
// =============================================================================

window.openSchematicModal = function(topicKey = 'stem-breasthook') {
    const info = SCHEMATIC_INFO[topicKey] || SCHEMATIC_INFO[currentTab] || SCHEMATIC_INFO['stem-breasthook'];
    const modal = document.getElementById('modal-schematic');
    const titleEl = document.getElementById('modal-schematic-title');
    const imgEl = document.getElementById('modal-schematic-img');
    const descEl = document.getElementById('modal-schematic-desc');

    if (titleEl && info.title) titleEl.innerText = info.title;
    if (imgEl && info.img) imgEl.src = info.img;
    if (descEl && info.desc) descEl.innerHTML = info.desc;

    if (modal) {
        modal.style.display = 'flex';
        modal.classList.add('open');
    }
};

window.closeSchematicModal = function() {
    const modal = document.getElementById('modal-schematic');
    if (modal) {
        modal.style.display = 'none';
        modal.classList.remove('open');
    }
};

window.viewBatchRowModal = function(tab, rowIndex) {
    const rows = batchResultsStore[tab] || [];
    const r = rows[rowIndex];
    if (!r) return;

    const modal = document.getElementById('modal-report');
    const title = document.getElementById('modal-title');
    const content = document.getElementById('modal-report-content');

    if (!modal || !content) return;

    if (title) {
        title.textContent = `📝 【${SUBMODULE_TITLES[tab] || tab}】${r.case_name || '工况'} - 规范计算书`;
    }

    const md = r.report_md || '# 规范计算书\n未包含推导内容。';
    renderMarkdownInto(content, md);
    modal.style.display = 'flex';
    modal.classList.add('open');
};

window.closeModal = function() {
    const modal = document.getElementById('modal-report');
    if (modal) {
        modal.style.display = 'none';
        modal.classList.remove('open');
    }
};

function initModalDismiss() {
    // 点击弹窗背景遮罩关闭
    window.addEventListener('click', (e) => {
        const schematicModal = document.getElementById('modal-schematic');
        if (schematicModal && e.target === schematicModal) {
            closeSchematicModal();
        }
        const reportModal = document.getElementById('modal-report');
        if (reportModal && e.target === reportModal) {
            closeModal();
        }
    });

    // 键盘 Escape 键关闭全部打开的弹窗
    document.addEventListener('keydown', (e) => {
        if (e.key === 'Escape') {
            closeSchematicModal();
            closeModal();
        }
    });
}
