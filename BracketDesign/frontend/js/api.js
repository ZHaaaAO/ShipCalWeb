/**
 * BracketDesign API Client
 * DNV-RU-SHIP Pt.3 Ch.3 Sec.6, Sec.7 & Ch.10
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

        async calculate(submodule, payload) {
            const endpoint = submodule.replace('_', '-');
            const res = await request(`/calculate/${endpoint}`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload)
            });
            return await res.json();
        },

        async calculateRoundedDesign(payload) {
            const res = await request('/calculate/rounded-design', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload)
            });
            return await res.json();
        },

        getTemplateUrl(submodule = 'end_bracket') {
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
                body: JSON.stringify({ submodule: submodule, items: items })
            });
            return await res.blob();
        },

        async exportDocx(submodule, title, inputData, resultData, reportMd = "") {
            const res = await request('/export/docx', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    submodule: submodule,
                    title: title,
                    input_data: inputData,
                    result_data: resultData,
                    report_md: reportMd
                })
            });
            return await res.blob();
        },

        async exportMarkdown(submodule, filename, markdownContent) {
            const res = await request('/export/markdown', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    submodule: submodule,
                    filename: filename,
                    markdown_content: markdownContent
                })
            });
            return await res.blob();
        }
    };

    window.BracketApi = api;
})(window);
