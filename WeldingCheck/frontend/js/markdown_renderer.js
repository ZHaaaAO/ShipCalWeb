/**
 * Standalone Client-Side Markdown & LaTeX Renderer for WeldingCheck
 * Runs 100% offline (no external CDN required).
 * Supports:
 * - Markdown headings, lists, tables, blockquotes, bold/italic
 * - Embedded HTML spans (param-red, param-blue, tag-pass, tag-fail)
 * - LaTeX math equations ($...$ and $$...$$) with styled notation
 * - DNV Pt.3 Ch.13 焊接专用符号与上下标渲染 (σ_eq, σ_perp, τ_perp, τ_parallel, t_leg, t_throat)
 */

(function (window) {
    function escapeHtml(str) {
        return str
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;")
            .replace(/'/g, "&#039;");
    }

    function extractBraced(str, startIndex) {
        if (startIndex >= str.length || str[startIndex] !== '{') return null;
        let depth = 0;
        for (let i = startIndex; i < str.length; i++) {
            if (str[i] === '{') depth++;
            else if (str[i] === '}') {
                depth--;
                if (depth === 0) {
                    return { content: str.slice(startIndex + 1, i), endIndex: i };
                }
            }
        }
        return null;
    }

    function formatLatex(mathStr) {
        let s = mathStr.trim();

        // 清洗不可见控制字符
        s = s.replace(/[\x00-\x08\x0b\x0c\x0e-\x1f]/g, '');

        // 优先清理与转换 \left 和 \right 括号
        s = s.replace(/\\left\s*\(/g, '(')
             .replace(/\\right\s*\)/g, ')')
             .replace(/\\left\s*\[/g, '[')
             .replace(/\\right\s*\]/g, ']')
             .replace(/\\left\s*\\\{/g, '{')
             .replace(/\\right\s*\\\}/g, '}')
             .replace(/\\left\s*\|/g, '|')
             .replace(/\\right\s*\|/g, '|')
             .replace(/\\left\s*\./g, '')
             .replace(/\\right\s*\./g, '');

        // 角度符号替换: 45.0^\circ 或 45.0^{\circ} -> 45.0°
        s = s.replace(/\^\{\s*\\circ\s*\}/g, '°')
             .replace(/\^\\circ/g, '°')
             .replace(/\\degree/g, '°');

        // 粗体 \mathbf{...} 与 正体 \mathrm{...}、\text{...} 支持嵌套花括号
        let guard = 0;
        while ((s.includes('\\mathbf{') || s.includes('\\boldsymbol{')) && guard++ < 20) {
            const isBoldSymbol = s.includes('\\boldsymbol{');
            const kw = isBoldSymbol ? '\\boldsymbol{' : '\\mathbf{';
            const idx = s.indexOf(kw);
            const b = extractBraced(s, idx + kw.length - 1);
            if (!b) break;
            s = s.slice(0, idx) + `<b>${formatLatex(b.content)}</b>` + s.slice(b.endIndex + 1);
        }
        guard = 0;
        while ((s.includes('\\mathrm{') || s.includes('\\text{')) && guard++ < 20) {
            const isText = s.includes('\\text{');
            const kw = isText ? '\\text{' : '\\mathrm{';
            const idx = s.indexOf(kw);
            const b = extractBraced(s, idx + kw.length - 1);
            if (!b) break;
            s = s.slice(0, idx) + formatLatex(b.content) + s.slice(b.endIndex + 1);
        }
        s = s.replace(/\\mathbf\s*/g, '');
        s = s.replace(/\\boldsymbol\s*/g, '');
        s = s.replace(/\\mathrm\s*/g, '');
        s = s.replace(/\\text\s*/g, '');

        // 希腊字母与常用焊接数学符号 (按长度降序优先替换复合符号)
        const symbols = {
            '\\sigma_{\\perp}': 'σ<sub>⊥</sub>',
            '\\sigma_\\perp': 'σ<sub>⊥</sub>',
            '\\tau_{\\perp}': 'τ<sub>⊥</sub>',
            '\\tau_\\perp': 'τ<sub>⊥</sub>',
            '\\tau_{\\parallel}': 'τ<sub>∥</sub>',
            '\\tau_\\parallel': 'τ<sub>∥</sub>',
            '\\sigma_{eq,perm}': 'σ<sub>eq,perm</sub>',
            '\\sigma_{eq}': 'σ<sub>eq</sub>',
            '\\sigma_{perp,perm}': 'σ<sub>⊥,perm</sub>',
            '\\sigma_{\\perp,perm}': 'σ<sub>⊥,perm</sub>',
            '\\tau_{perm}': 'τ<sub>perm</sub>',
            '\\tau_w': 'τ<sub>w</sub>',
            '\\beta_w': 'β<sub>w</sub>',
            '\\eta_{0w}': 'η<sub>0w</sub>',
            'R_{eH,weld}': 'R<sub>eH,weld</sub>',
            'R_eH,weld': 'R<sub>eH,weld</sub>',
            'R_{eH}': 'R<sub>eH</sub>',
            'R_eH': 'R<sub>eH</sub>',
            'f_{yd}': 'f<sub>yd</sub>',
            'f_yd': 'f<sub>yd</sub>',
            't_{leg-s,calc}': 't<sub>leg-s,calc</sub>',
            't_{leg-w,calc}': 't<sub>leg-w,calc</sub>',
            't_{leg-s,req}': 't<sub>leg-s,req</sub>',
            't_{leg-w,req}': 't<sub>leg-w,req</sub>',
            't_{leg-s,max}': 't<sub>leg-s,max</sub>',
            't_{leg-w,max}': 't<sub>leg-w,max</sub>',
            't_{leg,min,T2}': 't<sub>leg,min,T2</sub>',
            't_{leg,252}': 't<sub>leg,252</sub>',
            't_{leg,req}': 't<sub>leg,req</sub>',
            't_{throat,req}': 't<sub>throat,req</sub>',
            't_{leg,min}': 't<sub>leg,min</sub>',
            't_{leg-s}': 't<sub>leg-s</sub>',
            't_{leg-w}': 't<sub>leg-w</sub>',
            't_{leg,1}': 't<sub>leg,1</sub>',
            't_{leg,2}': 't<sub>leg,2</sub>',
            't_{leg,s}': 't<sub>leg,s</sub>',
            't_{leg,w}': 't<sub>leg,w</sub>',
            't_{leg}': 't<sub>leg</sub>',
            't_{throat}': 't<sub>throat</sub>',
            't_{gap}': 't<sub>gap</sub>',
            't_{as_built}': 't<sub>as-built</sub>',
            't_as_built': 't<sub>as-built</sub>',
            't_{as-built}': 't<sub>as-built</sub>',
            't_as-built': 't<sub>as-built</sub>',
            't_{thick}': 't<sub>thick</sub>',
            't_{thin}': 't<sub>thin</sub>',
            't_w': 't<sub>w</sub>',
            't_s': 't<sub>s</sub>',
            'd_{wc}': 'd<sub>wc</sub>',
            '\\ell_s': 'l<sub>s</sub>',
            '\\ell_d': 'l<sub>d</sub>',
            '\\ell_c': 'l<sub>c</sub>',
            '\\ell': 'l',
            '\\sigma_{perm}': 'σ<sub>perm</sub>',
            '\\alpha_a': 'α<sub>a</sub>',
            '\\phi_{w1}': 'φ<sub>w1</sub>',
            '\\phi_{w2}': 'φ<sub>w2</sub>',
            'W_1': 'W<sub>1</sub>',
            'W_2': 'W<sub>2</sub>',
            'A_1': 'A<sub>1</sub>',
            'A_w': 'A<sub>w</sub>',
            'f_{weld}': 'f<sub>weld</sub>',
            'f_weld': 'f<sub>weld</sub>',
            'f_c': 'f<sub>c</sub>',
            'f_1': 'f<sub>1</sub>',
            'f_2': 'f<sub>2</sub>',
            'f_3': 'f<sub>3</sub>',
            'f_0': 'f<sub>0</sub>',
            'L_{taper}': 'L<sub>taper</sub>',
            'b_{overlap}': 'b<sub>overlap</sub>',
            '\\perp': '⊥',
            '\\parallel': '∥',
            '\\in': '∈',
            '\\Sigma': 'Σ',
            '\\Delta': 'Δ',
            '\\sigma': 'σ',
            '\\tau': 'τ',
            '\\alpha': 'α',
            '\\beta': 'β',
            '\\gamma': 'γ',
            '\\theta': 'θ',
            '\\delta': 'δ',
            '\\omega': 'ω',
            '\\eta': 'η',
            '\\phi': 'φ',
            '\\lambda': 'λ',
            '\\pi': 'π',
            '\\rho': 'ρ',
            '\\max': 'max',
            '\\min': 'min',
            '\\cdot': '·',
            '\\times': '×',
            '\\quad': '&nbsp;&nbsp;',
            '\\;': '&nbsp;'
        };

        for (const [k, v] of Object.entries(symbols)) {
            s = s.split(k).join(v);
        }

        // 规范安全不等号替换
        s = s.replace(/\\ge(?![a-zA-Z])/g, '≥');
        s = s.replace(/\\le(?![a-zA-Z])/g, '≤');

        // 根号转换 \sqrt{x} -> √(x)
        guard = 0;
        while (s.includes('\\sqrt{') && guard++ < 20) {
            const idx = s.indexOf('\\sqrt{');
            const b = extractBraced(s, idx + 5);
            if (!b) break;
            const inner = formatLatex(b.content);
            s = s.slice(0, idx) + `<span class="math-sqrt">√(${inner})</span>` + s.slice(b.endIndex + 1);
        }
        s = s.replace(/\\sqrt\s*\(/g, '√(');

        // 分数转换 \frac{num}{den}
        guard = 0;
        while (s.includes('\\frac') && guard++ < 30) {
            const idx = s.indexOf('\\frac');
            const open1 = s.indexOf('{', idx + 5);
            if (open1 === -1) break;
            const b1 = extractBraced(s, open1);
            if (!b1) break;
            const open2 = s.indexOf('{', b1.endIndex + 1);
            if (open2 === -1) break;
            const b2 = extractBraced(s, open2);
            if (!b2) break;
            const num = formatLatex(b1.content);
            const den = formatLatex(b2.content);
            s = s.slice(0, idx) + `<span class="math-frac"><span class="math-num">${num}</span><span class="math-bar">/</span><span class="math-den">${den}</span></span>` + s.slice(b2.endIndex + 1);
        }

        // 下标转换: 先处理 _{...} 并占位，避免内部下划线被后续单字符正则干扰
        const subPlaceholders = [];
        guard = 0;
        while (s.includes('_{') && guard++ < 20) {
            const idx = s.indexOf('_{');
            const b = extractBraced(s, idx + 1);
            if (!b) break;
            let inner = b.content;
            for (const [k, v] of Object.entries(symbols)) {
                inner = inner.split(k).join(v);
            }
            inner = inner.replace(/\\([a-zA-Z]+)/g, '$1').replace(/\{|\}/g, '');
            const token = `@@@SUB${subPlaceholders.length}@@@`;
            subPlaceholders.push(`<sub>${inner}</sub>`);
            s = s.slice(0, idx) + token + s.slice(b.endIndex + 1);
        }
        // 单字符简写下标 (如 t_w, f_c, P_1)
        s = s.replace(/_([a-zA-Z0-9])/g, '<sub>$1</sub>');

        // 上标转换: 先处理 ^{...} 并占位
        const supPlaceholders = [];
        guard = 0;
        while (s.includes('^{') && guard++ < 20) {
            const idx = s.indexOf('^{');
            const b = extractBraced(s, idx + 1);
            if (!b) break;
            let inner = b.content;
            for (const [k, v] of Object.entries(symbols)) {
                inner = inner.split(k).join(v);
            }
            inner = inner.replace(/\\([a-zA-Z]+)/g, '$1').replace(/\{|\}/g, '');
            const token = `@@@SUP${supPlaceholders.length}@@@`;
            supPlaceholders.push(`<sup>${inner}</sup>`);
            s = s.slice(0, idx) + token + s.slice(b.endIndex + 1);
        }
        // 单字符简写上标 (如 x^2)
        s = s.replace(/\^([a-zA-Z0-9])/g, '<sup>$1</sup>');

        // 还原占位符
        subPlaceholders.forEach((val, i) => {
            s = s.split(`@@@SUB${i}@@@`).join(val);
        });
        supPlaceholders.forEach((val, i) => {
            s = s.split(`@@@SUP${i}@@@`).join(val);
        });

        // 清理剩余无用括号与反斜杠
        s = s.replace(/\\left\(/g, '(').replace(/\\right\)/g, ')');
        s = s.replace(/\\([a-zA-Z]+)/g, '$1');
        s = s.replace(/\{|\}/g, '');

        return s;
    }

    function renderMarkdown(mdText, targetEl) {
        if (!mdText) {
            if (targetEl) {
                const el = (typeof targetEl === 'string') ? document.querySelector(targetEl) : targetEl;
                if (el && el.nodeType === 1) el.innerHTML = '';
            }
            return '';
        }

        // 1. 保护并递归格式化已存在的 HTML 标签 (采用 @@@HTMLTOKENn@@@ 格式，不含下划线)
        const htmlTokens = [];
        let src = mdText.replace(/<span(\s+[^>]+)>([\s\S]*?)<\/span>/gi, (match, attrs, inner) => {
            const token = `@@@HTMLTOKEN${htmlTokens.length}@@@`;
            let parsedInner = formatInline(inner);
            parsedInner = parsedInner.replace(/\$([^$\n]+)\$/g, (m, eq) => {
                return `<span class="latex-inline">${formatLatex(eq)}</span>`;
            });
            htmlTokens.push(`<span${attrs}>${parsedInner}</span>`);
            return token;
        });

        // 2. 块级数学公式 $$...$$ (采用 @@@MATHBLOCKm@@@ 格式)
        const mathBlocks = [];
        src = src.replace(/\$\$([\s\S]*?)\$\$/g, (match, eq) => {
            const token = `@@@MATHBLOCK${mathBlocks.length}@@@`;
            mathBlocks.push(`<div class="latex-block"><span class="latex-eq">${formatLatex(eq)}</span></div>`);
            return token;
        });

        // 3. 行内数学公式 $...$ (采用 @@@MATHINLINEk@@@ 格式)
        const mathInlines = [];
        src = src.replace(/\$([^$\n]+)\$/g, (match, eq) => {
            const token = `@@@MATHINLINE${mathInlines.length}@@@`;
            mathInlines.push(`<span class="latex-inline">${formatLatex(eq)}</span>`);
            return token;
        });

        // 4. 按行解析 Markdown
        const lines = src.split('\n');
        const out = [];
        let inTable = false;
        let tableHeader = true;
        let inList = false;

        for (let i = 0; i < lines.length; i++) {
            let line = lines[i].trim();

            // 表格行
            if (line.startsWith('|') && line.endsWith('|')) {
                const cells = line.split('|').slice(1, -1).map(c => c.trim());
                if (cells.every(c => /^:?-+:?$/.test(c))) {
                    tableHeader = false;
                    continue;
                }
                if (!inTable) {
                    inTable = true;
                    tableHeader = true;
                    out.push('<div class="table-responsive my-3"><table class="data-table doc-table">');
                    out.push('<thead><tr>');
                    cells.forEach(c => out.push(`<th>${formatInline(c)}</th>`));
                    out.push('</tr></thead><tbody>');
                } else if (tableHeader) {
                    out.push('<tr>');
                    cells.forEach(c => out.push(`<th>${formatInline(c)}</th>`));
                    out.push('</tr>');
                } else {
                    out.push('<tr>');
                    cells.forEach(c => out.push(`<td>${formatInline(c)}</td>`));
                    out.push('</tr>');
                }
                continue;
            } else if (inTable) {
                inTable = false;
                out.push('</tbody></table></div>');
            }

            // 空行
            if (!line) {
                if (inList) {
                    out.push('</ul>');
                    inList = false;
                }
                continue;
            }

            // 标题
            if (line.startsWith('# ')) {
                out.push(`<h1 class="doc-h1">${formatInline(line.slice(2))}</h1>`);
                continue;
            }
            if (line.startsWith('## ')) {
                out.push(`<h2 class="doc-h2">${formatInline(line.slice(3))}</h2>`);
                continue;
            }
            if (line.startsWith('### ')) {
                out.push(`<h3 class="doc-h3">${formatInline(line.slice(4))}</h3>`);
                continue;
            }
            if (line.startsWith('#### ')) {
                out.push(`<h4 class="doc-h4" style="font-size:14px; font-weight:700; color:#1e293b; margin-top:14px; margin-bottom:8px;">${formatInline(line.slice(5))}</h4>`);
                continue;
            }

            // 引用块
            if (line.startsWith('> ')) {
                out.push(`<div class="doc-quote">${formatInline(line.slice(2))}</div>`);
                continue;
            }

            // 分割线
            if (line === '---' || line === '***' || line === '===') {
                out.push('<hr class="doc-divider">');
                continue;
            }

            // 无序列表
            if (line.startsWith('- ') || line.startsWith('* ')) {
                if (!inList) {
                    inList = true;
                    out.push('<ul class="doc-list">');
                }
                out.push(`<li>${formatInline(line.slice(2))}</li>`);
                continue;
            } else if (inList) {
                inList = false;
                out.push('</ul>');
            }

            // 普通段落
            out.push(`<p class="doc-p">${formatInline(line)}</p>`);
        }

        if (inTable) out.push('</tbody></table></div>');
        if (inList) out.push('</ul>');

        let html = out.join('\n');

        // 还原行内公式与块公式
        mathInlines.forEach((tk, idx) => {
            html = html.replace(`@@@MATHINLINE${idx}@@@`, () => tk);
        });
        mathBlocks.forEach((tk, idx) => {
            html = html.replace(`@@@MATHBLOCK${idx}@@@`, () => tk);
        });

        // 还原 HTML 标记
        htmlTokens.forEach((tk, idx) => {
            html = html.replace(`@@@HTMLTOKEN${idx}@@@`, () => tk);
        });

        if (targetEl) {
            const el = (typeof targetEl === 'string') ? document.querySelector(targetEl) : targetEl;
            if (el && el.nodeType === 1) {
                el.innerHTML = html;
            }
        }

        return html;
    }

    function formatInline(str) {
        let s = str;
        s = s.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
        s = s.replace(/\*([^*]+)\*/g, '<em>$1</em>');
        s = s.replace(/`([^`]+)`/g, '<code class="doc-code">$1</code>');
        return s;
    }

    window.MarkdownRenderer = {
        render: renderMarkdown
    };
})(window);
