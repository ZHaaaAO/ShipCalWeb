/**
 * MinThickness API Client
 * DNV-RU-SHIP Pt.3 Ch.6 & Pt.3 Ch.8 Sec.2 Minimum Scantling Thickness Module
 */
(function (window) {
    function getApiBase() {
        if (window.__API_BASE__) {
            return window.__API_BASE__.replace(/\/+$/, '');
        }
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
                if (errData && (errData.detail || errData.message)) {
                    errorMsg = typeof errData.detail === 'string' ? errData.detail : JSON.stringify(errData.detail);
                }
            } catch (e) {}
            throw new Error(errorMsg);
        }
        return res;
    }

    const api = {
        baseUrl: API_BASE,

        async getHealth() {
            const res = await request('/health');
            return await res.json();
        },

        async getGlobalTables(L, k, ReH) {
            const res = await request('/calculate/global-tables', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ L, k, ReH })
            });
            return await res.json();
        },

        async calculate(submodule, payload) {
            let endpoint = submodule.replace('_', '-');
            if (endpoint === 'psm_web') endpoint = 'psm-web';
            const res = await request(`/calculate/${endpoint}`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload)
            });
            return await res.json();
        },

        getTemplateUrl(submodule = 'plating') {
            return `${API_BASE}/batch/template?submodule=${encodeURIComponent(submodule)}`;
        },

        async uploadBatchFile(submodule, file) {
            const formData = new FormData();
            formData.append('file', file);
            const res = await request(`/batch/upload?submodule=${encodeURIComponent(submodule)}`, {
                method: 'POST',
                body: formData
            });
            return await res.json();
        },

        async exportBatchExcel(submodule, items) {
            const res = await request('/batch/export_excel', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ submodule, items })
            });
            const blob = await res.blob();
            const url = window.URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = `min_thickness_${submodule}_calculated.xlsx`;
            document.body.appendChild(a);
            a.click();
            a.remove();
            window.URL.revokeObjectURL(url);
        },

        async exportDocx(submodule, title, input_data, result_data) {
            const res = await request('/export/docx', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ submodule, title, input_data, result_data })
            });
            const blob = await res.blob();
            const url = window.URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = `MinThickness_${submodule}_Report.docx`;
            document.body.appendChild(a);
            a.click();
            a.remove();
            window.URL.revokeObjectURL(url);
        },

        async exportMarkdown(markdown_content, filename = 'MinThickness_Report.md') {
            const res = await request('/export/markdown', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ markdown_content, filename })
            });
            const blob = await res.blob();
            const url = window.URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = filename;
            document.body.appendChild(a);
            a.click();
            a.remove();
            window.URL.revokeObjectURL(url);
        }
    };

    window.MinThicknessApi = api;
})(window);
