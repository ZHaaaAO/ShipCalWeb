import subprocess

with open('test_debug.cjs', 'w', encoding='utf-8') as f:
    f.write('''
const fs = require('fs');
const content = fs.readFileSync('BracketDesign/frontend/js/markdown_renderer.js', 'utf8');
const vm = require('vm');
const window = {};
vm.runInNewContext(content, { window, console });

const md = '$$l_{bkt,min} = 1.8 \\\\times h_{stf} = 1.8 \\\\times 240.0 = 432.0\\\\text{ mm}$$';
console.log('md string:', md);
const mathBlocks = [];
let src = md.replace(/\\$\\$([\\s\\S]*?)\\$\\$/g, (match, eq) => {
    console.log('MATCHED! eq =', eq);
    return '__MATH_BLOCK_0__';
});
console.log('src after replace:', src);
console.log('Full render output:');
console.log(window.MarkdownRenderer.render(md));
''')

subprocess.run(['node', 'test_debug.cjs'])
