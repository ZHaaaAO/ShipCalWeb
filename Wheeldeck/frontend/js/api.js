/**
 * Wheeldeck API Client
 * Automatically resolves relative API path to support:
 * 1. Local development (http://localhost:8000)
 * 2. LAN deployment (http://<LAN_IP>:8000)
 * 3. Corporate portal reverse proxy under arbitrary subpaths (e.g. /wheeldeck or /apps/wheeldeck)
 */

(function (window) {
    // 动态推导 API 根地址：若当前在子路径下，以当前路径为基础相对请求，彻底免配置
    function getApiBase() {
        if (window.__API_BASE__) {
            return window.__API_BASE__.replace(/\/+$/, '');
        }
        // 获取当前页面的 pathname，去除尾部文件名或斜杠
        const path = window.location.pathname.replace(/\/index\.html$/i, '').replace(/\/+$/, '');
        return (path ? path : '') + '/api';
    }

    const API_BASE = getApiBase();

    async function request(url, options = {}) {
        const fullUrl = API_BASE + url;
        const res = await fetch(fullUrl, options);
        if (!res.ok) {
            let errorMsg = `HTTP ${res.status} ${res.statusText}`;
            try {
                const errData = await res.json();
                if (errData && errData.detail) {
                    errorMsg = errData.detail;
                }
            } catch (e) {
                // Ignore JSON parse error
            }
            throw new Error(errorMsg);
        }
        return res;
    }

    const api = {
        baseUrl: API_BASE,

        // 系统健康检查
        async getHealth() {
            const res = await request('/health');
            return await res.json();
        },

        // 获取系统内置默认方案
        async getDefaults() {
            const res = await request('/profile/defaults');
            return await res.json();
        },

        // 执行单截面规范校核
        async checkManual(data) {
            const res = await request('/check/manual', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(data)
            });
            return await res.json();
        },

        // 启动异步遗传算法寻优
        async startOptimization(data) {
            const res = await request('/optimize/start', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(data)
            });
            return await res.json();
        },

        // 轮询寻优任务状态
        async getOptimizationStatus(jobId) {
            const res = await request(`/optimize/status/${encodeURIComponent(jobId)}`);
            return await res.json();
        },

        // 同步寻优 (备用)
        async syncOptimization(data) {
            const res = await request('/optimize/sync', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(data)
            });
            return await res.json();
        },

        // 导出方案数据为 JSON 下载
        async exportProfile(profileData, filename = 'wheeldeck_profile.json') {
            const res = await request('/profile/export', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(profileData)
            });
            const blob = await res.blob();
            const downloadUrl = window.URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = downloadUrl;
            a.download = filename;
            document.body.appendChild(a);
            a.click();
            a.remove();
            window.URL.revokeObjectURL(downloadUrl);
        },

        // 导入方案 JSON 文件
        async importProfile(file) {
            const formData = new FormData();
            formData.append('file', file);
            const res = await request('/profile/import', {
                method: 'POST',
                body: formData
            });
            return await res.json();
        },

        // 导入 Excel/CSV 载荷表
        async importExcelLoads(file) {
            const formData = new FormData();
            formData.append('file', file);
            const res = await request('/profile/import-excel', {
                method: 'POST',
                body: formData
            });
            return await res.json();
        },

        // 导出优化结果为 Excel 文件下载
        async exportExcelResults(candidates, filename = 'vehicle_deck_wheel_loading_optimization.xlsx') {
            const res = await request('/export/excel', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(candidates)
            });
            const blob = await res.blob();
            const downloadUrl = window.URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = downloadUrl;
            a.download = filename;
            document.body.appendChild(a);
            a.click();
            a.remove();
            window.URL.revokeObjectURL(downloadUrl);
        },

        // 导出寻优方案为 Word (.docx) 文件下载
        async exportDocx(candidate, optimizationInput, filename = 'vehicle_deck_optimization_report.docx') {
            const res = await request('/export/docx', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    candidate: candidate,
                    optimization_input: optimizationInput
                })
            });
            const blob = await res.blob();
            const downloadUrl = window.URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = downloadUrl;
            a.download = filename;
            document.body.appendChild(a);
            a.click();
            a.remove();
            window.URL.revokeObjectURL(downloadUrl);
        },

        // 导出单截面校核为 Word (.docx) 文件下载
        async exportManualDocx(inputData, resultData, filename = 'vehicle_deck_manual_check.docx') {
            const res = await request('/export/docx-manual', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    input_data: inputData,
                    result_data: resultData
                })
            });
            const blob = await res.blob();
            const downloadUrl = window.URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = downloadUrl;
            a.download = filename;
            document.body.appendChild(a);
            a.click();
            a.remove();
            window.URL.revokeObjectURL(downloadUrl);
        },

        // 导出 Markdown (.md) 文件下载 (内含 LaTeX 与富文本标记)
        async exportMarkdown(markdownContent, filename = 'vehicle_deck_calculation_report.md') {
            const res = await request('/export/markdown', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    markdown_content: markdownContent,
                    filename: filename
                })
            });
            const blob = await res.blob();
            const downloadUrl = window.URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = downloadUrl;
            a.download = filename;
            document.body.appendChild(a);
            a.click();
            a.remove();
            window.URL.revokeObjectURL(downloadUrl);
        }
    };

    window.wheeldeckApi = api;
})(window);

