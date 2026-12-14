/**
 * Standalone Client-Side Markdown & LaTeX Renderer
 * Runs 100% offline (no external CDN required).
 * Supports:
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

    // 将简易 LaTeX 数学公式转换为直观优雅的 HTML 格式
    function formatLatex(mathStr) {
        let s = mathStr.trim();

        // 清洗不可见控制字符 (ASCII 0-31，除常规空格外的换页符、回车符等)
        s = s.replace(/[\x00-\x08\x0b\x0c\x0e-\x1f]/g, '');

        // 优先清理与转换 \left 和 \right 括号，防止干扰后续字符替换 (例如 \left 被 \le 截断误替为 ≤ft)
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

        // 希腊字母与常用数学符号 (先匹配复合带下标符号，再匹配基础符号)
        const symbols = {
            'a_{x,env}': 'a<sub>x,env</sub>',
            'a_{y,env}': 'a<sub>y,env</sub>',
            'a_{z,env}': 'a<sub>z,env</sub>',
            'a_x_env': 'a<sub>x,env</sub>',
            'a_y_env': 'a<sub>y,env</sub>',
            'a_z_env': 'a<sub>z,env</sub>',
            'a_{surge}': 'a<sub>surge</sub>',
            'a_{sway}': 'a<sub>sway</sub>',
            'a_{heave}': 'a<sub>heave</sub>',
            'a_{roll}': 'a<sub>roll</sub>',
            'a_{pitch}': 'a<sub>pitch</sub>',
            'a_surge': 'a<sub>surge</sub>',
            'a_sway': 'a<sub>sway</sub>',
            'a_heave': 'a<sub>heave</sub>',
            'a_roll': 'a<sub>roll</sub>',
            'a_pitch': 'a<sub>pitch</sub>',
            'a_{z,pitch}': 'a<sub>z,pitch</sub>',
            'a_{z,roll}': 'a<sub>z,roll</sub>',
            'a_z_pitch': 'a<sub>z,pitch</sub>',
            'a_z_roll': 'a<sub>z,roll</sub>',
            'a_{z,env,pitch}': 'a<sub>z,env,pitch</sub>',
            'a_{z,env,roll}': 'a<sub>z,env,roll</sub>',
            'k_{heave}': 'k<sub>heave</sub>',
            'k_{pitch}': 'k<sub>pitch</sub>',
            'k_heave': 'k<sub>heave</sub>',
            'k_pitch': 'k<sub>pitch</sub>',
            'f_{ps}': 'f<sub>ps</sub>',
            'f_{BK}': 'f<sub>BK</sub>',
            'f_BK': 'f<sub>BK</sub>',
            'f_ps': 'f<sub>ps</sub>',
            'f_p': 'f<sub>p</sub>',
            'f_T': 'f<sub>T</sub>',
            'f_L': 'f<sub>L</sub>',
            'f_R': 'f<sub>R</sub>',
            'f_\\beta': 'f<sub>β</sub>',
            'f_beta': 'f<sub>β</sub>',
            'L_0': 'L<sub>0</sub>',
            'L_1': 'L<sub>1</sub>',
            'C_B': 'C<sub>B</sub>',
            'T_{SC}': 'T<sub>SC</sub>',
            'T_{LC}': 'T<sub>LC</sub>',
            'T_SC': 'T<sub>SC</sub>',
            'T_LC': 'T<sub>LC</sub>',
            'a_0': 'a<sub>0</sub>',
            'a_X': 'a<sub>X</sub>',
            'a_Y': 'a<sub>Y</sub>',
            'a_Z': 'a<sub>Z</sub>',
            'k_r': 'k<sub>r</sub>',
            'C_{XS}': 'C<sub>XS</sub>',
            'C_{XP}': 'C<sub>XP</sub>',
            'C_{XG}': 'C<sub>XG</sub>',
            'C_{YS}': 'C<sub>YS</sub>',
            'C_{YR}': 'C<sub>YR</sub>',
            'C_{YG}': 'C<sub>YG</sub>',
            'C_{ZH}': 'C<sub>ZH</sub>',
            'C_{ZR}': 'C<sub>ZR</sub>',
            'C_{ZP}': 'C<sub>ZP</sub>',
            '\\ell_{slh}': 'l<sub>slh</sub>',
            '\\ell_slh': 'l<sub>slh</sub>',
            '\\ell_{bdg}': 'l<sub>bdg</sub>',
            '\\ell_bdg': 'l<sub>bdg</sub>',
            '\\ell_{shr}': 'l<sub>shr</sub>',
            '\\ell_shr': 'l<sub>shr</sub>',
            '\\ell_{p,eff}': 'l<sub>p,eff</sub>',
            '\\ell_s': 'l<sub>s</sub>',
            '\\ell': 'l',
            '\\alpha_{eff}': 'α<sub>eff</sub>',
            '\\alpha_eff': 'α<sub>eff</sub>',
            '\\alpha_p': 'α<sub>p</sub>',
            '\\alpha_s': 'α<sub>s</sub>',
            '\\alpha_a': 'α<sub>a</sub>',
            '\\alpha_{WT}': 'α<sub>WT</sub>',
            '\\alpha_{wf}': 'α<sub>wf</sub>',
            '\\alpha_{WL}': 'α<sub>WL</sub>',
            '\\alpha_{grd}': 'α<sub>grd</sub>',
            '\\beta_s': 'β<sub>s</sub>',
            '\\beta_a': 'β<sub>a</sub>',
            '\\lambda_\\phi': 'λ<sub>φ</sub>',
            '\\lambda_phi': 'λ<sub>φ</sub>',
            'T_\\theta': 'T<sub>θ</sub>',
            'T_theta': 'T<sub>θ</sub>',
            'T_\\phi': 'T<sub>φ</sub>',
            'T_phi': 'T<sub>φ</sub>',
            '\\rho_{slh}': 'ρ<sub>slh</sub>',
            '\\rho_{part}': 'ρ<sub>part</sub>',
            '\\rho_L': 'ρ<sub>L</sub>',
            '\\rho_part': 'ρ<sub>part</sub>',
            '\\rho_slh': 'ρ<sub>slh</sub>',
            '\\rho': 'ρ',
            '\\sigma_{hg}': 'σ<sub>hg</sub>',
            '\\sigma_x': 'σ<sub>x</sub>',
            '\\sigma_y': 'σ<sub>y</sub>',
            '\\sigma_{act}': 'σ<sub>act</sub>',
            '\\sigma_{perm}': 'σ<sub>perm</sub>',
            '\\sigma': 'σ',
            '\\tau_{eH}': 'τ<sub>eH</sub>',
            '\\tau_{act}': 'τ<sub>act</sub>',
            '\\tau_{perm}': 'τ<sub>perm</sub>',
            '\\tau': 'τ',
            '\\varphi_s': 'φ<sub>s</sub>',
            '\\varphi_w': 'φ<sub>w</sub>',
            '\\phi_s': 'φ<sub>s</sub>',
            '\\phi_w': 'φ<sub>w</sub>',
            '\\varphi': 'φ',
            '\\phi': 'φ',
            '\\alpha': 'α',
            '\\beta': 'β',
            '\\gamma': 'γ',
            '\\theta': 'θ',
            '\\delta': 'δ',
            '\\omega': 'ω',
            '\\Omega': 'Ω',
            '\\eta': 'η',
            '\\zeta': 'ζ',
            '\\mu': 'μ',
            '\\nu': 'ν',
            '\\xi': 'ξ',
            '\\lambda': 'λ',
            '\\pi': 'π',
            '\\Delta': 'Δ',
            '\\exp': 'exp',
            '\\sinh': 'sinh',
            '\\cosh': 'cosh',
            '\\tanh': 'tanh',
            '\\sin': 'sin',
            '\\cos': 'cos',
            '\\tan': 'tan',
            '\\max': 'max',
            '\\min': 'min',
            '\\cdot': '·',
            '\\times': '×',
            '\\approx': '≈',
            '\\sim': '～',
            '\\quad': '&nbsp;&nbsp;',
            '\\;': '&nbsp;',
            '\\text': ''
        };

        for (const [k, v] of Object.entries(symbols)) {
            s = s.split(k).join(v);
        }

        // 规范安全不等号替换，避免误伤单词前缀
        s = s.replace(/\\ge(?![a-zA-Z])/g, '≥');
        s = s.replace(/\\le(?![a-zA-Z])/g, '≤');

        // 根号转换 \sqrt{x} -> √(x) 及 \sqrt(...) -> √(..)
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

        // 清理剩余无用括号、未匹配反斜杠命令及遗留花括号
        s = s.replace(/\\left\(/g, '(').replace(/\\right\)/g, ')');
        s = s.replace(/\\left\[/g, '[').replace(/\\right\]/g, ']');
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

        // 2. 块级数学公式 $$...$$
        const mathBlocks = [];
        src = src.replace(/\$\$([\s\S]*?)\$\$/g, (match, eq) => {
            const token = `@@@MATHBLOCK${mathBlocks.length}@@@`;
            mathBlocks.push(`<div class="latex-block"><span class="latex-eq">${formatLatex(eq)}</span></div>`);
            return token;
        });

        // 3. 行内数学公式 $...$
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

        // 还原行内公式与块公式 (使用 split/join 彻底杜绝 $ 字符转义缺陷与占位符匹配异常)
        mathInlines.forEach((tk, idx) => {
            html = html.split(`@@@MATHINLINE${idx}@@@`).join(tk);
            html = html.split(`__MATH_INLINE_${idx}__`).join(tk);
        });
        mathBlocks.forEach((tk, idx) => {
            html = html.split(`@@@MATHBLOCK${idx}@@@`).join(tk);
            html = html.split(`__MATH_BLOCK_${idx}__`).join(tk);
        });

        // 还原 HTML 标记
        htmlTokens.forEach((tk, idx) => {
            html = html.split(`@@@HTMLTOKEN${idx}@@@`).join(tk);
            html = html.split(`__HTML_TOKEN_${idx}__`).join(tk);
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
        formatLatex: formatLatex
    };
})(window);

