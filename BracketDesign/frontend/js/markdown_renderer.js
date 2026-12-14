/**
 * Standalone Client-Side Markdown & LaTeX Renderer
 * Runs 100% offline (no external CDN required).
 * Supports:
 * - High-precision KaTeX offline rendering when available (js/katex.min.js)
 * - Lightweight native regex math fallback when KaTeX is absent
 * - Markdown headings, lists, tables, blockquotes, bold/italic
 * - Embedded HTML spans (param-red, param-blue, tag-pass)
 * - LaTeX math equations ($...$ and $$...$$) with styled notation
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

    // 将 LaTeX 数学公式转换为优雅的 HTML 格式 (优先使用本地 KaTeX，支持备用正则解析)
    function formatLatex(mathStr, isBlock) {
        const trimmed = (mathStr || '').trim();
        if (!trimmed) return '';

        // 1. 优先使用本地离线 KaTeX 引擎渲染
        if (typeof window !== 'undefined' && window.katex && typeof window.katex.renderToString === 'function') {
            try {
                return window.katex.renderToString(trimmed, {
                    displayMode: !!isBlock,
                    throwOnError: false
                });
            } catch (err) {
                console.warn('KaTeX parse failed, falling back to regex renderer:', err);
            }
        }

        // 2. 离线备用轻量级正则渲染器
        let s = trimmed;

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
            s = s.slice(0, idx) + `<b class="math-bold-val">${formatLatex(b.content, false)}</b>` + s.slice(b.endIndex + 1);
        }
        guard = 0;
        while ((s.includes('\\mathrm{') || s.includes('\\text{')) && guard++ < 20) {
            const isText = s.includes('\\text{');
            const kw = isText ? '\\text{' : '\\mathrm{';
            const idx = s.indexOf(kw);
            const b = extractBraced(s, idx + kw.length - 1);
            if (!b) break;
            s = s.slice(0, idx) + formatLatex(b.content, false) + s.slice(b.endIndex + 1);
        }
        s = s.replace(/\\mathbf\s*/g, '');
        s = s.replace(/\\boldsymbol\s*/g, '');
        s = s.replace(/\\mathrm\s*/g, '');
        s = s.replace(/\\text\s*/g, '');

        // 希腊字母与常用数学符号
        const symbols = {
            '\\sum': '∑',
            '\\alpha_{eff}': 'α<sub>eff</sub>',
            '\\alpha_eff': 'α<sub>eff</sub>',
            '\\alpha_p': 'α<sub>p</sub>',
            '\\alpha_s': 'α<sub>s</sub>',
            '\\alpha_a': 'α<sub>a</sub>',
            '\\beta_s': 'β<sub>s</sub>',
            '\\beta_a': 'β<sub>a</sub>',
            '\\lambda_\\phi': 'λ<sub>φ</sub>',
            '\\sigma_{hg}': 'σ<sub>hg</sub>',
            '\\sigma_x': 'σ<sub>x</sub>',
            '\\sigma_y': 'σ<sub>y</sub>',
            '\\sigma_{act}': 'σ<sub>act</sub>',
            '\\sigma_{perm}': 'σ<sub>perm</sub>',
            '\\tau_{eH}': 'τ<sub>eH</sub>',
            '\\tau_{act}': 'τ<sub>act</sub>',
            '\\tau_{perm}': 'τ<sub>perm</sub>',
            '\\varphi_s': 'φ<sub>s</sub>',
            '\\varphi_w': 'φ<sub>w</sub>',
            '\\phi_s': 'φ<sub>s</sub>',
            '\\phi_w': 'φ<sub>w</sub>',
            '\\varphi': 'φ',
            '\\phi': 'φ',
            '\\sigma': 'σ',
            '\\alpha': 'α',
            '\\beta': 'β',
            '\\gamma': 'γ',
            '\\theta': 'θ',
            '\\lambda': 'λ',
            '\\tau': 'τ',
            '\\pi': 'π',
            '\\Delta': 'Δ',
            '\\delta': 'δ',
            '\\sin': 'sin',
            '\\cos': 'cos',
            '\\tan': 'tan',
            '\\max': 'max',
            '\\min': 'min',
            '\\cdot': '·',
            '\\times': '×',
            '\\approx': '≈',
            '\\neq': '≠',
            '\\ne': '≠',
            '\\pm': '±',
            '\\implies': '⇒',
            '\\Rightarrow': '⇒',
            '\\iff': '⇔',
            '\\to': '→',
            '\\quad': '&nbsp;&nbsp;',
            '\\qquad': '&nbsp;&nbsp;&nbsp;&nbsp;',
            '\\,': '&nbsp;',
            '\\;': '&nbsp;',
            '\\text': ''
        };

        for (const [k, v] of Object.entries(symbols)) {
            s = s.split(k).join(v);
        }

        // 规范安全不等号替换，避免误伤单词前缀
        s = s.replace(/\\ge(?![a-zA-Z])/g, '≥');
        s = s.replace(/\\le(?![a-zA-Z])/g, '≤');

        // 根号转换 \sqrt{x} -> √(x)
        guard = 0;
        while (s.includes('\\sqrt{') && guard++ < 20) {
            const idx = s.indexOf('\\sqrt{');
            const b = extractBraced(s, idx + 5);
            if (!b) break;
            const inner = formatLatex(b.content, false);
            s = s.slice(0, idx) + `<span class="math-sqrt">√(${inner})</span>` + s.slice(b.endIndex + 1);
        }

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
            const num = formatLatex(b1.content, false);
            const den = formatLatex(b2.content, false);
            s = s.slice(0, idx) + `<span class="math-frac"><span class="math-num">${num}</span><span class="math-bar">/</span><span class="math-den">${den}</span></span>` + s.slice(b2.endIndex + 1);
        }

        // 下标转换 _{...} -> <sub>...</sub> 与 单字符下标
        guard = 0;
        while (s.includes('_{') && guard++ < 20) {
            const idx = s.indexOf('_{');
            const b = extractBraced(s, idx + 1);
            if (!b) break;
            s = s.slice(0, idx) + `<sub>${formatLatex(b.content, false)}</sub>` + s.slice(b.endIndex + 1);
        }
        s = s.replace(/_([a-zA-Z0-9,]+)/g, '<sub>$1</sub>');

        // 上标转换 ^{...} -> <sup>...</sup> 与 简单上标 ^* 等
        guard = 0;
        while (s.includes('^{') && guard++ < 20) {
            const idx = s.indexOf('^{');
            const b = extractBraced(s, idx + 1);
            if (!b) break;
            s = s.slice(0, idx) + `<sup>${formatLatex(b.content, false)}</sup>` + s.slice(b.endIndex + 1);
        }
        s = s.replace(/\^([a-zA-Z0-9*+-]+)/g, '<sup>$1</sup>');

        // 清理剩余无用括号或遗留花括号
        s = s.replace(/\\left\(/g, '(').replace(/\\right\)/g, ')');
        s = s.replace(/\{|\}/g, '');

        return s;
    }

    // 辅助工具：对指定 DOM 容器中的 LaTeX 数学公式进行全局就地渲染
    function renderMathInElement(container) {
        if (!container) return;
        const el = (typeof container === 'string') ? document.querySelector(container) : container;
        if (!el) return;
        let html = el.innerHTML;
        if (!html.includes('$')) return;

        // 1. 块级公式 $$...$$
        html = html.replace(/\$\$([\s\S]*?)\$\$/g, (m, eq) => {
            return `<div class="latex-block">${formatLatex(eq, true)}</div>`;
        });
        // 2. 行内公式 $...$
        html = html.replace(/\$([^$\n<]+)\$/g, (m, eq) => {
            return `<span class="latex-inline">${formatLatex(eq, false)}</span>`;
        });
        el.innerHTML = html;
    }

    function renderMarkdown(mdText, targetEl) {
        if (!mdText) {
            if (targetEl) {
                const el = (typeof targetEl === 'string') ? document.querySelector(targetEl) : targetEl;
                if (el && el.nodeType === 1) el.innerHTML = '';
            }
            return '';
        }

        // 1. 保护并递归格式化已存在的 HTML 标签 (如 <span class="...">)
        const htmlTokens = [];
        let src = mdText.replace(/<span\s+class="([^"]+)">([\s\S]*?)<\/span>/gi, (match, cls, inner) => {
            const token = `__HTML_TOKEN_${htmlTokens.length}__`;
            let parsedInner = formatInline(inner);
            parsedInner = parsedInner.replace(/\$([^$\n]+)\$/g, (m, eq) => {
                return `<span class="latex-inline">${formatLatex(eq, false)}</span>`;
            });
            htmlTokens.push(`<span class="${cls}">${parsedInner}</span>`);
            return token;
        });

        // 2. 块级数学公式 $$...$$
        const mathBlocks = [];
        src = src.replace(/\$\$([\s\S]*?)\$\$/g, (match, eq) => {
            const token = `__MATH_BLOCK_${mathBlocks.length}__`;
            mathBlocks.push(`<div class="latex-block">${formatLatex(eq, true)}</div>`);
            return token;
        });

        // 3. 行内数学公式 $...$
        const mathInlines = [];
        src = src.replace(/\$([^$\n]+)\$/g, (match, eq) => {
            const token = `__MATH_INLINE_${mathInlines.length}__`;
            mathInlines.push(`<span class="latex-inline">${formatLatex(eq, false)}</span>`);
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
                    // 分隔行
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

        // 还原行内公式与块公式 (使用函数式替换，彻底杜绝 $ 字符转义缺陷)
        mathInlines.forEach((tk, idx) => {
            html = html.replace(`__MATH_INLINE_${idx}__`, () => tk);
        });
        mathBlocks.forEach((tk, idx) => {
            html = html.replace(`__MATH_BLOCK_${idx}__`, () => tk);
        });

        // 还原 HTML 标记
        htmlTokens.forEach((tk, idx) => {
            html = html.replace(`__HTML_TOKEN_${idx}__`, () => tk);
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
        s = s.replace(/\\implies/g, '⇒')
             .replace(/\\Rightarrow/g, '⇒')
             .replace(/\\iff/g, '⇔')
             .replace(/\\to/g, '→')
             .replace(/\\ge(?![a-zA-Z])/g, '≥')
             .replace(/\\le(?![a-zA-Z])/g, '≤');
        // 加粗 **...**
        s = s.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
        // 斜体 *...*
        s = s.replace(/\*([^*]+)\*/g, '<em>$1</em>');
        // 行内代码 `...`
        s = s.replace(/`([^`]+)`/g, '<code class="doc-code">$1</code>');
        return s;
    }

    window.MarkdownRenderer = {
        render: renderMarkdown,
        formatLatex: formatLatex,
        renderMathInElement: renderMathInElement
    };
    window.renderMathInElement = renderMathInElement;
})(window);
