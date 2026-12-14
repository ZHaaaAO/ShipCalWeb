/**
 * SpecialHull API Client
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

        getTemplateUrl(submodule) {
            if (submodule) {
                return `${API_BASE}/batch/template?submodule=${encodeURIComponent(submodule)}`;
            }
            return `${API_BASE}/batch/template`;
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
        },

        async previewBatch(file) {
            const formData = new FormData();
            formData.append('file', file);
            const res = await request(`/batch/preview`, {
                method: 'POST',
                body: formData
            });
            return await res.json();
        },

        async uploadBatch(file) {
            const formData = new FormData();
            formData.append('file', file);
            const res = await request(`/batch/calculate`, {
                method: 'POST',
                body: formData
            });
            return await res.blob();
        },

        async exportWord(submodule, inputs, results, projectName = '专项船体结构规范计算书', author = 'Antigravity Engineer') {
            const res = await request('/export/word', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    submodule: submodule,
                    inputs: inputs,
                    results: results,
                    project_name: projectName,
                    author: author
                })
            });
            return await res.blob();
        },

        async exportMarkdown(submodule, inputs, results, projectName = '专项船体结构规范计算书') {
            const res = await request('/export/markdown', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    submodule: submodule,
                    inputs: inputs,
                    results: results,
                    project_name: projectName
                })
            });
            return await res.blob();
        }
    };

    window.SpecialHullApi = api;
    window.api = api;
})(window);
