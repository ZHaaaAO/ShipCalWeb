/**
 * SternSlamming API Client
 */
(function (window) {
    function getApiBase() {
        if (window.__API_BASE__) {
            return window.__API_BASE__.replace(/\/+$/, '');
        }
        if (window.location.protocol === 'file:') {
            return 'http://localhost:8014/api';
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
                    errorMsg = errData.detail || errData.message;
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

        async calculate(submodule, payload) {
            const res = await request(`/calculate/${submodule}`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload)
            });
            return await res.json();
        },

        async deriveZ(payload) {
            const res = await request('/calculate/stiffener-derive-z', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload)
            });
            return await res.json();
        },

        async derivePsmAshr(payload) {
            const res = await request('/calculate/psm-derive-ashr', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload)
            });
            return await res.json();
        },

        getTemplateUrl(submodule) {
            return `${API_BASE}/batch/template?submodule=${encodeURIComponent(submodule)}`;
        },

        async uploadBatchFile(file, submodule) {
            const formData = new FormData();
            formData.append('file', file);
            const res = await request(`/batch/upload?submodule=${encodeURIComponent(submodule)}`, {
                method: 'POST',
                body: formData
            });
            return await res.json();
        },

        async exportBatchResults(submodule, results) {
            const res = await request('/batch/export_excel', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ submodule: submodule, items: results, results: results })
            });
            return await res.blob();
        },

        async exportWordReport(submodule, inputs, results, projectName = "艉部砰击规范计算书", author = "Antigravity Engineer") {
            const res = await request('/export/word', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ submodule, inputs, results, project_name: projectName, author })
            });
            return await res.blob();
        },

        async exportMarkdownReport(submodule, inputs, results, projectName = "艉部砰击规范计算书", author = "Antigravity Engineer") {
            const res = await request('/export/markdown', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ submodule, inputs, results, project_name: projectName, author })
            });
            return await res.blob();
        }
    };

    window.api = api;
})(window);
