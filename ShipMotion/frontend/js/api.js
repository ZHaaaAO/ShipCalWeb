/**
 * ShipMotion API Client
 * DNV-RU-SHIP Pt.3 Ch.4 Sec.3 (Motions & Accelerations) & Sec.4 (Dynamic Load Cases)
 */
(function (window) {
    function getApiBase() {
        if (window.__API_BASE__) {
            return window.__API_BASE__.replace(/\/+$/, '');
        }
        if (window.location.protocol === 'file:') {
            return 'http://localhost:8019/api';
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
                if (errData) {
                    if (Array.isArray(errData.detail)) {
                        errorMsg = errData.detail.map(d => {
                            const field = d.loc ? d.loc.slice(1).join('.') : '';
                            return field ? `【${field}】${d.msg}` : d.msg;
                        }).join('; ');
                    } else if (typeof errData.detail === 'string') {
                        errorMsg = errData.detail;
                    } else if (errData.message) {
                        errorMsg = errData.message;
                    }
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

        async calculate(payload) {
            const res = await request('/calculate', {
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

        getTemplateUrl() {
            return `${API_BASE}/batch/template`;
        },

        async uploadBatchFile(file) {
            const formData = new FormData();
            formData.append('file', file);
            const res = await request('/batch/parse', {
                method: 'POST',
                body: formData
            });
            return await res.json();
        },

        async downloadBatchCalculatedExcel(file) {
            const formData = new FormData();
            formData.append('file', file);
            const res = await request('/batch/calculate', {
                method: 'POST',
                body: formData
            });
            return await res.blob();
        }
    };

    window.api = api;
})(window);
