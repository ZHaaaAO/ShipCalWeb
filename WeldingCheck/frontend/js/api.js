/**
 * WeldingCheck API Client
 * 船体结构焊接设计与校核系统 (DNV Pt.3 Ch.13)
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

        getTemplateUrl(submodule) {
            return submodule ? `${API_BASE}/batch/template?submodule=${encodeURIComponent(submodule)}` : `${API_BASE}/batch/template`;
        },

        async uploadBatch(file, submodule) {
            const formData = new FormData();
            formData.append('file', file);
            const query = submodule ? `?submodule=${encodeURIComponent(submodule)}` : '';
            const res = await request(`/batch/calculate${query}`, {
                method: 'POST',
                body: formData
            });
            return await res.blob();
        },

        async parseBatch(file, submodule) {
            const formData = new FormData();
            formData.append('file', file);
            const query = submodule ? `?submodule=${encodeURIComponent(submodule)}` : '';
            const res = await request(`/batch/parse${query}`, {
                method: 'POST',
                body: formData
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
        }
    };

    window.WeldingApi = api;
    window.api = api;
})(window);
