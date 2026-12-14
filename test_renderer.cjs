
const fs = require('fs');
const content = fs.readFileSync('BracketDesign/frontend/js/markdown_renderer.js', 'utf8');
const vm = require('vm');
const window = {};
vm.runInNewContext(content, { window, console });
const md = 'l_{bkt,min} = 1.8 \\times h_{stf} = 1.8 \\times 240.0 = 432.0\\text{ mm}';
console.log(window.MarkdownRenderer.render(md));
