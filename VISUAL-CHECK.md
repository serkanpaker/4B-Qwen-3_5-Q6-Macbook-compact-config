# Workflow diagram visual check

## Files

- `WORKFLOWS.drawio` is the editable diagrams.net source with two pages.
- `WORKFLOWS-PAGE-1.png` and `WORKFLOWS-PAGE-2.png` are inspected page previews.
- `WORKFLOWS-PAGE-1.svg` and `WORKFLOWS-PAGE-2.svg` are vector exports.
- `WORKFLOWS.pdf` is a two-page PDF export.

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
