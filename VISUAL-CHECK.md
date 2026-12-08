# Workflow diagram visual check

## Files

- `WORKFLOWS.drawio` is the editable diagrams.net source with three pages.
- `WORKFLOWS-PAGE-1.png`, `WORKFLOWS-PAGE-2.png`, and `WORKFLOWS-PAGE-3.png` are inspected page previews.
- Matching `WORKFLOWS-PAGE-*.svg` files are vector exports.
- `WORKFLOWS.pdf` is a three-page PDF export.

## Checks performed

- Parsed the Draw.io XML with Python `xml.etree.ElementTree`.
- Confirmed both pages contain unique cell IDs, valid edge endpoints, and relative geometry for every edge.
- Checked every vertex bounding box against its page canvas and found no vertex overlaps.
- Exported both pages with Draw.io Desktop 32.7.4 and inspected the PNG previews. Labels fit within their nodes, connector paths do not cross unrelated nodes, and the optional desktop route is dashed.
- Confirmed the SVG outputs are SVG documents and the PDF contains two pages.

## Limits

- This was a headless Draw.io Desktop export; an interactive Draw.io window was not opened.
- Raster previews were inspected on macOS. Other platforms and font substitutions were not checked.

## Jinja incident update

- Updated the editable troubleshooting page to name the Qwen Jinja guard and show the reproduced wrapper-only request separately from plausible tool-only continuation or pruning causes.
- Re-exported the troubleshooting PNG, SVG, and two-page PDF with Draw.io Desktop 32.7.4 through its bundle executable, then inspected the PNG preview. Labels fit and arrows do not cross the updated finding.
- The PDF contains two pages. Interactive editing and exports on Windows/Linux were not checked.


## December 7 native continuation check

- The editable troubleshooting page distinguishes the historical failure transcript from a successful fresh native tool cycle. It records the observed role/tool sequence and keeps the historical outbound-body cause and any fix unconfirmed.
- Re-exported the two-page PDF and page 2 SVG/PNG with the installed Draw.io Desktop CLI. The XML parsed, and cell IDs were unique within each page.
- Inspected the updated page 2 PNG. The historical and successful native paths remain separate and labels fit. Interactive editing and Windows/Linux exports were not run.

## December 8 forced terminal comparison

- Added a third editable page that separates the forced HTTP 500 baseline, actual-user restoration, terminal result, evidence boundary, bridge scope, and launcher path.
- Parsed the Draw.io XML. Each page has unique cell IDs, valid edge endpoints, relative geometry for every edge, and in-canvas vertices. Page 3 vertex boxes do not overlap.
- Exported page 3 as PNG and SVG with Draw.io Desktop 32.7.4. Re-exported the PDF and confirmed it has three pages.
- Inspected `WORKFLOWS-PAGE-3.png`: all six labels fit, both arrows connect the intended top-row boxes, and the bottom-row cards do not overlap.
- Export and visual inspection ran headless on macOS. Interactive Draw.io editing and Linux/Windows rendering were not run.
