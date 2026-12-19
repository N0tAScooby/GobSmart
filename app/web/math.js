// Card text with LaTeX in it, shown as formulas. KaTeX writes MathML, which the browser draws itself:
// no fonts and no inline styles, so the content security policy stays strict.
const FORMULA = /\\\(([\s\S]+?)\\\)|\\\[([\s\S]+?)\\\]|\$\$([\s\S]+?)\$\$|\[\$\]([\s\S]+?)\[\/\$\]|\[\$\$\]([\s\S]+?)\[\/\$\$\]|\[latex\]([\s\S]+?)\[\/latex\]/g;

export function showText(element, text) {
  const nodes = [];
  let end = 0;
  for (const found of text.matchAll(FORMULA)) {
    const [whole, inline, block, dollars, anki, ankiBlock, latex] = found;
    const span = document.createElement('span');
    try {
      window.katex.render(inline ?? block ?? dollars ?? anki ?? ankiBlock ?? latex, span,
        { output: 'mathml', displayMode: Boolean(block ?? dollars ?? ankiBlock) });
    } catch {
      span.textContent = whole;   // better the source than nothing
    }
    nodes.push(text.slice(end, found.index), span);
    end = found.index + whole.length;
  }
  element.replaceChildren(...nodes, text.slice(end));
}
