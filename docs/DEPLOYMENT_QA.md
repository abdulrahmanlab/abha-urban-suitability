# Deployment QA — 2026-12-04

## Local results (Linux, Python 3.12.16)
- Dependency installation and pip check: PASS, versions pinned in requirements.txt.
- Python unittest suite: 16 passed.
- Node map-client tests: 2 passed.
- Chromium: desktop (1440×900) and mobile (390×844) displayed a Leaflet map with 97 polygon paths.
- Desktop browser: education density image and school marker clusters rendered; health distance canvas tiles and health clusters rendered; vegetation image rendered; opacity changed to 50%; selecting a polygon via keyboard updated zone=1.
- Map rendering originally failed with CDN errors and L is not defined; bundled libraries fixed that failure.
- Desktop horizontal overflow: 0 pixels.
- Street/Satellite external tile imagery could not be verified due to restricted network; None basemap selection succeeded.
- 97 unique districts, 356 schools, 66 health facilities; 13 scientific data and calculation/display files verified byte-identical against source ZIP.
- All 29 local README links resolve; 33 PNG documentation images decode. The original health score statistics screenshot is absent; README notes this rather than substituting fake evidence.
- Common secret patterns checked in project text; no matches. This is not a full forensic scan of binary GIS data.
- ArcGIS desktop project and GDB are retained; ArcGIS Pro was not available for execution on Linux.

## Remote status
GitHub API and browser returned 404 for abdulrahmanlab/abha-urban-suitability; the connected account listed only another repository. No remote backup, commit, push or merge was performed.
The existing Streamlit app was awakened through a browser and returned Error running app. The corrected source has not been deployed or verified publicly.
