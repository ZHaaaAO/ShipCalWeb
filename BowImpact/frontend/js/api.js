/**
 * BowImpact API Client
 * Dynamically derives relative API base to support:
 * 1. Local development (http://localhost:8011)
 * 2. Corporate portal subpaths / reverse proxy (e.g. /bow_impact)
 * 3. Iframe nested embedding inside company portal workbench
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

        async exportDocx(payload) {
            const res = await request('/export/docx', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload)
            });
            return await res.blob();
        },

        async exportMarkdown(payload) {
            const res = await request('/export/markdown', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload)
            });
            return await res.blob();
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

        async exportBatchExcel(submodule, items) {
            const res = await request('/batch/export_excel', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ submodule: submodule, items: items })
            });
            return await res.blob();
        }
    };

    window.api = api;
})(window);
