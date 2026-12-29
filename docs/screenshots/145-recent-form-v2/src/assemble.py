j = open('shared.js').read().split('\n')
sel = open('selectors.js').read()
a = next(i for i, l in enumerate(j) if '/* ---------- title' in l)
b = next(i for i, l in enumerate(j) if '/* ---------- body' in l)
out = '\n'.join(j[:a]) + '\n' + sel + '\n'.join(j[b:])
def rep(x, y):
    global out
    assert out.count(x) == 1, x
    out = out.replace(x, y)
rep("  closePop(refocus) {\n    if (!this.pop) return;", "  closePop(refocus) {\n    if (this.combo) return this.closeCombo(refocus);\n    if (!this.pop) return;")
rep("this.state = el.dataset.state || 'ok';", "this.state = el.dataset.state || 'ok'; this.cmp = el.dataset.compare || null;")
rep("const vals = pts.map(p => p.v).concat(j.league != null ? [j.league] : []);",
    "const j2 = this.cmp ? this.D.series[this.w + ':' + this.cmp] : null, pts2 = j2 && j2.enough ? j2.points : null;\n    const vals = pts.map(p => p.v).concat(j.league != null ? [j.league] : [], pts2 ? pts2.map(p => p.v) : []);")
rep("    const lp = pts[pts.length - 1], cls = formClass(j);",
    "    if (pts2) { const top = pts.map((p, i) => x(p).toFixed(1) + ' ' + y(p.v).toFixed(1)), bot = pts2.map((p, i) => x(p).toFixed(1) + ' ' + y(p.v).toFixed(1)).reverse();\n      svg.insertBefore(s('path', { 'class': 'rf-gap', d: 'M' + top.join('L') + 'L' + bot.join('L') + 'Z' }), svg.querySelector('.rf-line'));\n      svg.append(s('path', { 'class': 'rf-line2', d: pts2.map((p, i) => (i ? 'L' : 'M') + x(p).toFixed(1) + ' ' + y(p.v).toFixed(1)).join('') })); }\n    const lp = pts[pts.length - 1], cls = formClass(j);")
rep("h('div', { 'class': 't-d', text: unit + ' ' + Math.max(1, p.pa - this.w + 1) + '\\u2013' + p.pa }));",
    "h('div', { 'class': 't-d', text: unit + ' ' + Math.max(1, p.pa - this.w + 1) + '\\u2013' + p.pa }));\n      if (pts2) tip.insertBefore(h('div', { 'class': 't-m', text: this.label(this.cmp) + ': ' + fmt(j2, pts2[idx].v) }), tip.children[1]);")
rep("    b.append(sum);", "    b.append(sum);\n    if (this.cmp && this.D.series[this.w + ':' + this.cmp] && this.D.series[this.w + ':' + this.cmp].enough) { const r = h('p', { 'class': 'rf-sum rf-cmprow' }, [h('span', { text: 'Dashed: ' + this.label(this.cmp) + '. Shaded: the gap.' })]); const x = h('button', { type: 'button', 'class': 'rf-retry', text: 'Remove' }); x.onclick = () => { this.cmp = null; this.draw(); }; r.append(x); b.append(r); }")
open('shared.full.js', 'w').write(out)
