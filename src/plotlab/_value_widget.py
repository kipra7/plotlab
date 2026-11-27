"""AnyWidget view, imported only when a LatestValue is constructed."""

import anywidget
import traitlets


class ValueWidget(anywidget.AnyWidget):
    label = traitlets.Unicode().tag(sync=True)
    text = traitlets.Unicode("—").tag(sync=True)

    _esm = """
    export default { render({ model, el }) {
      el.classList.add('plotlab-latest-value');
      const label = document.createElement('div');
      label.className = 'plotlab-value-label';
      const value = document.createElement('strong');
      value.className = 'plotlab-value-text';
      el.append(label, value);
      function draw() {
        label.textContent = model.get('label');
        value.textContent = model.get('text');
      }
      model.on('change:label', draw);
      model.on('change:text', draw);
      draw();
      return () => {
        model.off('change:label', draw);
        model.off('change:text', draw);
      };
    }};
    """
    _css = """
    .plotlab-latest-value {
      box-sizing: border-box; font: inherit; padding: 12px 16px;
      border: 1px solid #8885; border-radius: 6px; background: #8881;
    }
    .plotlab-latest-value .plotlab-value-text {
      display: block; font-size: 1.6em; font-variant-numeric: tabular-nums;
      white-space: pre-wrap; overflow-wrap: anywhere;
    }
    """
