/** Small helpers for building the page. Text always goes in as text, never as markup. */

export const $ = (id) => document.getElementById(id);

/** h('button.go', { onclick }, 'text', element, ...): false and null are left out. */
export function h(what, props = {}, ...content) {
  const [tag, ...classes] = what.split('.');
  const el = document.createElement(tag || 'div');
  el.className = classes.join(' ');
  const { style, data, ...rest } = props;
  Object.assign(el, rest);
  Object.assign(el.style, style);
  Object.assign(el.dataset, data);
  el.append(...content.flat(3).filter((part) => part || part === 0));
  return el;
}

export const several = (n, one, more) => `${n} ${n === 1 ? one : more}`;

/** A short message in the corner. */
export function toast(title, detail = '') {
  const el = h('.toast', {}, title, detail && h('small', {}, detail));
  el.onanimationend = (e) => { if (e.animationName === 'toast-out') el.remove(); };
  $('toasts').append(el);
}
