# Abha Urban Suitability

A GIS-based decision-support project for comparing neighborhoods in Abha using four spatial criteria:

- Education services

- Health services

- Commercial services

- Vegetation coverage

Spatial analysis is performed in **ArcGIS Pro**, while **Google Earth Engine** is used to prepare vegetation information from Sentinel-2 imagery.

The project converts different spatial measurements into neighborhood-level indicators and later standardizes them to a common **0–100 scale** for use in an interactive Streamlit application.

The final model keeps both the original analytical values and the standardized scores. This allows the application to show not only the final score, but also the spatial measurement behind it.

---

## Analysis Structure

The general workflow is:

`Raw Data`

→ `Cleaning and Validation`

→ `Metric Projection`

→ `Criterion-Specific Spatial Analysis`

→ `Neighborhood Indicator`

→ `0–100 Standardization`

→ `Streamlit Decision Model`

Different criteria are not forced into the same spatial method.

For example:

- Education is modeled using **school concentration**

- Health is modeled using **proximity to health facilities**

- Vegetation is modeled using **percentage coverage**

The spatial method is selected according to what each criterion actually represents.

---

# Coordinate Reference System

Most source layers were originally stored in:

`WGS 84 — EPSG:4326`

Because EPSG:4326 uses degrees, it is not appropriate for metric calculations such as distance, area, raster resolution, and density.

Working copies were therefore projected to:

`WGS 84 / UTM Zone 38N — EPSG:32638`

This provides metric units and allows measurements such as:

`50 m cell size`

`750 m search radius`

and health-service distances to have direct physical meaning.

Main working layers include:

- `Abha_Neighborhoods_32638`

- `Schools_32638`

- `Health_Facilities_Clean_32638`

- `Commercial_Clean_32638`

- `Abha_Vegetation`

### CRS Transformation

![Source CRS](docs/figures/crs_before_4326.png)

![Projected CRS](docs/figures/crs_after_32638.png)

---

# Vegetation Analysis

Vegetation was derived from the **Normalized Difference Vegetation Index (NDVI)** using Sentinel-2 imagery.

Google Earth Engine was used to process:

`Sentinel-2 Surface Reflectance Harmonized`

for:

`2025-06-01 to 2025-09-01`

Images with more than:

`20% cloud cover`

were excluded.

The Sentinel-2 Scene Classification Layer (`SCL`) was also used to mask clouds, cloud shadows, cirrus, and snow or ice.

A median composite was then created to reduce the influence of isolated abnormal observations.

---

## NDVI

NDVI was calculated as:

```text

NDVI = (B8 - B4) / (B8 + B4)

```

where:

`B8 = Near Infrared`

`B4 = Red`

Vegetation generally absorbs red wavelengths and reflects near-infrared energy, allowing NDVI to distinguish vegetated surfaces from many non-vegetated surfaces.

The raster was exported at:

`10 m resolution`

using:

`EPSG:32638`

The Google Earth Engine script is stored at:

[`scripts/gee/abha_ndvi_2025.js`](scripts/gee/abha_ndvi_2025.js)

---

## Vegetation Classification

The NDVI raster was clipped to the Abha study area using **Extract by Mask**.

Vegetation was classified using:

```text

NDVI >= 0.25

```

A binary raster was then created:

```text

Con("NDVI_Abha_Clip" >= 0.25, 1, 0)

```

where:

`1 = vegetation`

`0 = non-vegetation`

The binary transformation makes it possible to calculate vegetation coverage directly as a proportion of neighborhood area.

![Before vegetation classification](docs/figures/vegetation_before.png)

![Vegetation result](docs/figures/vegetation_after.png)

---

# Neighborhood Green Coverage

The binary vegetation raster contains many 10-meter cells, while the final model requires one vegetation value per neighborhood.

Each neighborhood therefore uses a unique:

`ZONE_CODE`

as its zone identifier.

**Zonal Statistics as Table** was used with:

`Zone = Abha_Neighborhoods_32638`

`Value Raster = Abha_Vegetation`

`Statistic = MEAN`

Because the raster contains only `0` and `1`, the mean represents the proportion of vegetation cells.

For example:

```text

MEAN = 0.326954

```

was converted to:

```text

Green_PCT = MEAN × 100

```

therefore:

```text

Green_PCT = 32.6954%

```

This means approximately **32.7% of the neighborhood is classified as vegetation**.

`Green_PCT` was then joined back to the neighborhood layer using:

`ZONE_CODE`

![Neighborhood green statistics](docs/figures/green_pct_table.png)

![Neighborhood green coverage](docs/figures/green_pct_map.png)

`Green_PCT` is retained as a raw indicator because it has a direct physical interpretation that can later be displayed in Streamlit.

## Vegetation Coverage Score

Green_PCT is already a directly interpretable percentage, but it cannot be combined fairly with the other criteria unless it is expressed on the same 0–100 scoring scale.

The distribution of Green_PCT was reviewed before standardization. The field contained all 97 neighborhoods with 0 Null values. A logarithmic transformation was not applied because the percentage represents a real physical quantity and the observed right-skewed distribution reflects actual differences in vegetation coverage.

A zero-anchored linear transformation was therefore used:

Green_Score = (Green_PCT / 32.695414) × 100

The ArcGIS Calculate Field expression was:

max(0, min(100, (!Green_PCT! / 32.695414) * 100))

Using zero as the lower reference preserves the physical meaning of 0% vegetation. The upper reference corresponds to the highest observed vegetation coverage in the study, while max() and min() constrain the final values to the intended 0–100 range.

Green_PCT is retained as the raw, interpretable vegetation percentage, while Green_Score is used for comparison and multi-criteria weighting in Streamlit.

The final validation confirmed:

Count = 97
Nulls = 0
Max = 100

---

# Education Analysis

## Why School Density Was Used

A simple school count inside each neighborhood was not used because polygon boundaries can create a **boundary effect**.

A school located immediately outside a neighborhood can still be spatially close to locations inside that neighborhood.

Counting only points contained within each polygon would ignore that nearby influence.

The education criterion was therefore modeled as **spatial school concentration**.

The workflow was:

`Schools`

→ `Point Density`

→ `Neighborhood Mean Density`

→ `Edu_Density`

→ `Edu_Score`

---

## School Data Preparation

The school dataset was clipped to the study area and projected to:

`EPSG:32638`

The working layer was stored as:

`Schools_32638`

Duplicates were checked using school name and location.

No verified duplicates were found.

Each school received equal weight:

```text

Population Field = NONE

```

No capacity weighting was applied because a consistent enrollment or capacity variable was not available.

Using unsupported weights would introduce assumptions that cannot be defended from the source data.

---

## Point Density

**Point Density** converts individual schools into a continuous raster showing spatial concentration.

The analysis used:

```text

Cell Size = 50 m

Population Field = NONE

Area Units = Square Kilometers

Neighborhood = Circle

```

The 50-meter cell size controls raster resolution.

It does not represent how far a school influences surrounding locations.

That is controlled separately by the **search radius**.

---

## Search Radius Selection

Three search radii were tested:

```text

500 m

750 m

1000 m

```

The 500-meter result was highly localized and produced fragmented clusters.

The 1000-meter result produced greater continuity but generalized local variation more strongly.

The 750-meter result provided a practical balance between local detail and spatial continuity and was retained for the analysis.

The final raster was:

`Education_Density_R750`

The 750-meter radius is treated as a **density-analysis parameter**, not as a formal walking-accessibility threshold.

### Final Configuration

```text

Input = Schools_32638

Cell Size = 50 m

Search Radius = 750 m

Population Field = NONE

Area Units = Square Kilometers

```

The processing extent and mask were limited to:

`Abha_Neighborhoods_32638`

### Point Density Settings

![Education Point Density parameters](docs/figures/education_point_density_parameters.png)

![Education Point Density environment](docs/figures/education_point_density_environment.png)

---

## Education Density Result

Higher `Education_Density_R750` values indicate locations surrounded by greater concentrations of schools.

The raster was checked against the original school points to confirm that areas containing larger school clusters produced correspondingly larger density values.

![Education density result](docs/figures/education_density_result.png)

![Education density with schools](docs/figures/education_density_with_schools.png)

---

## Neighborhood Education Density

The raster still contains thousands of cell values, so **Zonal Statistics as Table** was used to produce one value for every neighborhood.

The analysis used:

```text

Zone = Abha_Neighborhoods_32638

Zone Field = ZONE_CODE

Value Raster = Education_Density_R750

Statistic = MEAN

```

The mean represents:

**the average school-density environment across the neighborhood**

rather than the number of schools physically contained within the polygon.

The output contained:

```text

97 neighborhoods

0 Null values

```

A consistency check also confirmed that raster cell counts agreed with the expected area from the 50-meter grid.

The generic ArcGIS field:

`MEAN`

was copied to a clearer field:

```text

Edu_Density = !MEAN!

```

No mathematical transformation occurs here. `Edu_Density` is simply the neighborhood mean under a more interpretable field name.

---

## Joining Education Results

`Edu_Density` was transferred to:

`Abha_Neighborhoods_32638`

using **Join Field** and:

`ZONE_CODE`

The join was validated before execution:

```text

97 input records

97 join records

97 matched records

One-to-One

```

This confirmed that every neighborhood received exactly one education-density value.

---

## Education Standardization

Raw education density cannot be directly combined with vegetation percentage, health distance, or other criteria because they use different units.

`Edu_Density` was therefore standardized to:

`0–100`

using Min-Max normalization:

```text

Score = ((x - Min) / (Max - Min)) × 100

```

For education:

```text

Min = 0

Max = 9.3132274582

```

so the equation simplifies to:

```text

Edu_Score = (Edu_Density / 9.3132274582) × 100

```

ArcGIS expression:

```python

(*!*Edu_Density! / 9.3132274582) * 100

```

The result was validated as:

```text

Count = 97

Nulls = 0

Min = 0

Max = 100

```

The final education fields are:

`Edu_Density`

`Edu_Score`

`Edu_Density` explains the original spatial condition, while `Edu_Score` provides the standardized value used by the decision model.

![Final education score map](docs/figures/education_score_map.png)

---

# Health Analysis

## Why Health Uses a Different Method

The education methodology was not copied directly to health.

Health facilities are fewer and more spatially dispersed, so Point Density would mainly measure:

> Where are multiple health facilities clustered?

That is not necessarily the same as:

> How close is a neighborhood to healthcare?

A neighborhood close to one facility could receive a low density value simply because several other facilities are not clustered nearby.

The health criterion was therefore designed as **Health Service Proximity**.

The workflow was:

`Health Facilities`

→ `Distance Surface`

→ `Mean Distance per Neighborhood`

→ `Distribution Assessment`

→ `Health_Score`

---

## Health Facility Preparation

The original health dataset contained a mixture of treatment facilities and other health-related records.

Records that did not represent direct patient-care locations were excluded from the proximity model.

The dataset was also manually supplemented with missing hospitals and health centers after their locations were verified against map listings.

The cleaned working layer was stored as:

`Health_Facilities_Clean_32638`

Duplicate facilities were checked before analysis.

No arbitrary weighting was assigned between hospitals and health centers because consistent information such as bed capacity, physician count, or patient capacity was not available.

Without such data, assigning different weights would be subjective.

---

## Why This Is Proximity, Not Accessibility

The project currently does not contain a routable road network.

Therefore the analysis cannot calculate:

- driving time

- route distance

- traffic effects

- road restrictions

The result is consequently described as:

**Health Service Proximity**

rather than:

**Health Accessibility**

A network-based travel-time model would be a possible future improvement if suitable road-network data becomes available.

---

## Distance Accumulation

ArcGIS Pro **Distance Accumulation** was used to calculate the straight-line distance from every raster cell to the nearest health facility.

The main configuration was:

```text

Input = Health_Facilities_Clean_32638

Output = Health_Distance

Distance Method = Planar

```

No Cost Raster, Surface Raster, or Barrier Raster was used.

`Planar` distance was appropriate because all working data is projected to:

`EPSG:32638`

and therefore measured in meters.

A raster value such as:

```text

359.78

```

means approximately:

```text

359.78 meters to the nearest health facility

```

---

## Health Raster Environment

The raster was generated using:

```text

Cell Size = 50 m

Extent = Abha_Neighborhoods_32638

Mask = Abha_Neighborhoods_32638

Output CRS = EPSG:32638

Snap Raster = Education_Density_R750

```

The 50-meter cell size keeps the spatial resolution consistent with the education analysis.

The neighborhood extent and mask limit the output to the study area.

The education raster was used as the **Snap Raster** so the health raster follows the same grid alignment rather than merely using the same cell size.

### Distance Accumulation Settings

![Health distance parameters](docs/figures/health_distance_parameters.png)

![Health distance environment](docs/figures/health_distance_environment.png)

---

## Health Distance Validation

The resulting:

`Health_Distance`

raster was inspected before further analysis.

Sample values showed approximately:

```text

360 m

```

near health facilities, while peripheral areas reached several kilometers.

At the southern edge of the study area, the distance reached approximately:

```text

18.9 km

```

The raster therefore behaved as expected:

```text

closer to facility → smaller value

farther from facility → larger value

```

![Health distance result](docs/figures/health_distance_result.png)

---

## Neighborhood Health Distance

**Zonal Statistics as Table** was used to convert the raster into one value per neighborhood:

```text

Zone = Abha_Neighborhoods_32638

Zone Field = ZONE_CODE

Value Raster = Health_Distance

Statistic = MEAN

```

The mean was selected because it uses distance values across the entire neighborhood.

Using only the minimum would allow one small edge close to a facility to represent the whole neighborhood.

Using only the maximum would allow one remote edge to dominate the result.

The mean therefore provides a more representative measure of the neighborhood as a whole.

The generic:

`MEAN`

field was copied into:

```text

Health_Distance = !MEAN!

```

`Health_Distance` therefore means:

**average straight-line distance from locations across the neighborhood to the nearest health facility**

The result contained:

```text

97 neighborhoods

0 Null values

```

---

## Joining Health Results

`Health_Distance` was joined to:

`Abha_Neighborhoods_32638`

using:

`ZONE_CODE`

The join validation confirmed:

```text

97 input records

97 join records

97 matched records

One-to-One

```

---

## Initial Health Standardization

Unlike education:

```text

higher health distance = worse

```

Therefore the first tested transformation was Reverse Min-Max:

```text

Health_Score =

((MaxDistance - Health_Distance) /

(MaxDistance - MinDistance)) × 100

```

Observed neighborhood distances were:

```text

MinDistance = 195.716213 m

MaxDistance = 17026.706511 m

```

Initial ArcGIS expression:

```python

((17026.706511 - *!*Health_Distance!) /

 (17026.706511 - 195.716213)) * 100

```

The equation was mathematically correct, but the resulting scores were inspected before being accepted.

---

## Why Linear Reverse Min-Max Was Rejected

The initial score produced results such as:

```text

195.716 m → 100

262.998 m → 99.60

303.779 m → 99.36

```

Many neighborhoods with different proximity conditions were therefore compressed into almost identical scores.

A histogram of `Health_Distance` showed a strongly right-skewed distribution.

Most neighborhoods had relatively short or moderate distances, while a small number of peripheral neighborhoods had extremely large distances.

Those large values stretched the Min-Max range and pushed many typical neighborhoods close to 100.

That would weaken the health criterion in Streamlit because it would provide little differentiation between many neighborhoods.

For this reason, the linear transformation was not retained.

---

## Logarithmic Health Standardization

A logarithmic reverse transformation was used instead:

```text

Health_Score =

((ln(MaxDistance) - ln(Health_Distance)) /

(ln(MaxDistance) - ln(MinDistance))) × 100

```

Using:

```text

MinDistance = 195.716213

MaxDistance = 17026.706511

```

the ArcGIS **Calculate Field** expression was:

```python

((math.log(17026.706511) - math.log(*!*Health_Distance!)) /

 (math.log(17026.706511) - math.log(195.716213))) * 100

```

with the Code Block:

```python

import math

```

Example results became approximately:

```text

195.716 m → 100

262.998 m → 93.4

303.779 m → 90.2

```

The logarithmic transformation reduces the influence of the extreme upper-distance tail while preserving neighborhood ordering:

```text

shorter distance → higher score

longer distance → lower score

```

It also introduces a deliberate nonlinear interpretation: changes in proximity are treated as more meaningful at shorter distances, while the marginal impact of additional distance decreases as locations become increasingly remote.

---

## Final Health Score

The logarithmic result was transferred into the production field:

`Health_Score`

and constrained to the intended range using:

```python

max(0, min(100, *!*Health_Score_Log!))

```

This prevents minor floating-point precision effects from producing values slightly below 0 or above 100.

The final result was validated as:

```text

Count = 97

Nulls = 0

Min = 0

Max = 100

Mean ≈ 44.50

Median ≈ 41.49

```

The final health fields retained are:

`Health_Distance`

`Health_Score`

`Health_Distance` preserves the interpretable measurement in meters.

`Health_Score` provides the standardized value used for ranking and multi-criteria weighting.

*Health score statistics are reported above; the original statistics screenshot was not included in the supplied archive.*

![Final health score map](docs/figures/Health_Score_map.png)

![Health score with facilities](docs/figures/health_score_with_facilities.png)

---

# Data Prepared for Streamlit

The neighborhood layer currently retains both raw analytical indicators and standardized scores:

```text

ZONE_CODE

Green_PCT

Green_Score

Edu_Density

Edu_Score

Health_Distance

Health_Score

```

This structure is intentional.

Raw fields such as:

`Green_PCT`

`Edu_Density`

`Health_Distance`

allow Streamlit to explain the underlying spatial condition.

Standardized fields such as:

`Edu_Score`

`Health_Score`

allow different criteria to participate in a common decision model.

Once all four criteria are completed, the application will use:

```text

Edu_Score

Health_Score

Commercial_Score

Green_Score

```

to calculate a dynamically weighted suitability score:

```text

Final_Score =

(Edu_Score × Education_Weight)

+ (Health_Score × Health_Weight)

+ (Commercial_Score × Commercial_Weight)

+ (Green_Score × Green_Weight)

```

The individual criterion scores remain separate so users can change priorities in Streamlit without repeating the underlying GIS analysis.

All 0–100 scores should be interpreted as **relative scores within the neighborhoods included in the current study**, not as universal performance standards.

---

# GeoJSON Export for Streamlit

After the neighborhood indicators and standardized scores were finalized, a clean feature class named:

Abha_Suitability_Final

was prepared for the application.

ArcGIS Pro Features To JSON was then used to export the neighborhood polygons and their final analytical fields as a GeoJSON file:

abha_suitability_final.geojson

The export used:

Output to GeoJSON = Enabled
Project to WGS84 = Enabled
Formatted JSON = Disabled
Use Field Aliases = Disabled

Project to WGS84 was enabled because the GIS analysis was performed in EPSG:32638, while web mapping libraries expect GeoJSON coordinates in longitude and latitude. The geometry was therefore converted to WGS 84 (EPSG:4326) during export without creating a separate projected feature class.

The GeoJSON retains the neighborhood geometry together with the analytical fields required by Streamlit, allowing the application to map, compare, rank, and dynamically weight neighborhood scores directly from the final GIS output.

---

# Streamlit Application

The Streamlit application loads the final GeoJSON from `data/Abha_suitability_final.geojson` and displays 97 neighborhood zones on an interactive map. Choose an analytical lens, select a neighborhood, or adjust the priorities to explore how suitability changes.

![Streamlit overview with the four analytical lenses and balanced priorities](docs/figures/streamlit_overview_and_lenses.png)

---

## Analytical Lenses

The selected lens determines how the neighborhoods are colored in score view. Each lens uses five score classes, from **Very Low** to **Very High**. Hover over a neighborhood to see its name, score, and class for the active lens.

| Lens | What the map shows |
| --- | --- |
| **Overall** | Combined suitability under the current Education, Health, and Vegetation priorities. |
| **Education** | The standardized school-density score. |
| **Health** | The standardized score for proximity to health facilities. |
| **Vegetation** | The standardized score for neighborhood vegetation coverage. |

---

## Map Controls

Three separate controls sit in the upper-right corner of the map.

- **Basemap** switches between **Street**, **Satellite**, and **None**. The menu shows previews of the street map and satellite imagery.
- **Map Layers** switches the available overlays on or off. The active lens determines which overlays appear in the menu.
- **Analysis Opacity** controls the transparency of the neighborhood score polygons. Lower it to see more of the basemap. Health distance mode temporarily disables the slider and restores the previous setting when the surface is turned off.

![Basemap menu with Street, Satellite, and None options](docs/figures/streamlit_basemap_menu.png)

| Active lens | Available overlays |
| --- | --- |
| Overall | Schools, Health facilities, NDVI vegetation, School density, Health distance accumulation |
| Education | Schools, School density |
| Health | Health facilities, Health distance accumulation |
| Vegetation | NDVI vegetation |

Schools use blue graduation caps and health facilities use red medical crosses. Numbered markers group nearby locations at wider map scales. Zoom in or select a group to see individual points, then select a point to see its facility name. The NDVI overlay shows cells classified as vegetation using **NDVI ≥ 0.25**.

![Overall lens on Satellite with the Map Layers menu and Analysis Opacity at 60%](docs/figures/streamlit_map_layers_and_opacity.png)

### Analytical Support Layers

Use **Analysis surfaces** in the **Map Layers** menu to display the underlying measurements across the study area. The score legends describe standardized neighborhood scores on a 0–100 scale.

**School density** shows how concentrated schools are around each location, using a 750 m search radius. Positive density uses a blue scale in schools per square kilometer. Neutral gray marks valid cells with zero density, and transparent areas mark NoData. The neighborhood’s school-density indicator is the average of the surface values across the neighborhood.

![Education lens with school markers and a School density legend showing schools per square kilometer, zero density, and transparent NoData](docs/figures/streamlit_school_density_surface.png)

**Health distance accumulation** displays the original ArcGIS proximity surface in kilometers. The study-area mask constrains the planar distance calculation. Green indicates shorter distances, and the pale end of the ramp indicates longer distances. The continuous legend shows the surface range and the 0.5% display clip at each end. Enabling the surface hides the score fills, retains neighborhood boundaries, and replaces the score legend with the distance legend.

![Health lens with facility markers, neighborhood boundaries, and the continuous Health Distance Accumulation legend in kilometers](docs/figures/streamlit_health_distance_accumulation.png)

The surfaces are display exports of the original ArcGIS rasters `Education_Density_R750` and `Health_Distance`. Turning a surface on or off leaves the calculated suitability scores and rankings unchanged.

---

## Neighborhood Indicators

Click a neighborhood on the map or choose it from the **Neighborhood / الحي** list. The selected boundary is outlined, and the panel shows the Arabic and English names, zone reference, overall suitability score, and score class under the current priorities. Selecting another neighborhood keeps the current map position and zoom.

| Criterion | What the panel shows |
| --- | --- |
| Education | The standardized education score and the average school-density indicator in schools/km². Positive indicator values below 0.01 display as `<0.01 schools/km²`. |
| Health | The standardized proximity score and the neighborhood mean of the original health-distance surface, displayed in meters or kilometers. |
| Vegetation | The share of neighborhood area classified as vegetation and its standardized vegetation score. The percentage describes land coverage, while the score puts that coverage on a 0–100 scale. |

![City Center neighborhood card with the suitability score, education, health, and vegetation indicators](docs/figures/streamlit_selected_neighborhood_indicators.png)

---

## How Suitability Is Calculated

Education, Health, and Vegetation each have a standardized score from 0 to 100. Putting the three measures on the same scale allows the application to combine them.

1. Set priorities from 0 to 100 with the three sliders.
2. The app divides each slider value by the sum of all three values. These normalized weights are shown as percentages below the sliders.
3. The app multiplies each criterion score by its normalized weight and adds the results. This is a weighted linear combination.

```text
S = (E × W_E) + (H × W_H) + (V × W_V)
```

`S` is the overall suitability score. `E`, `H`, and `V` are the Education, Health, and Vegetation scores. `W_E`, `W_H`, and `W_V` are their normalized weights expressed as fractions of one.

**Balanced** gives the criteria equal weight. **Reset** restores those priorities and returns to the **Overall** lens. If the last positive priority is moved to zero, the app sets it to 1 so the calculation stays available. Changing the priorities recalculates overall suitability and the ranking using the same neighborhood indicators.

---

## Worked Examples

Priority values and normalized weights below are listed in Education, Health, and Vegetation order. The app calculates with the stored scores at full precision. Most results are displayed to one decimal place, with extra precision where needed to make the score class clear.

### Al Muruj

Al Muruj scores **24.9** in Education, **65.9** in Health, and **38.5** in Vegetation. Health is its strongest criterion. With balanced priorities, its overall score is **43.1**.

Set priorities to **33, 100, and 33**. Their sum is **166**, so the normalized weights are **19.9%, 60.2%, and 19.9%** when displayed to one decimal place.

![Al Muruj scenario with sliders at 33, 100, and 33 and their normalized weights](docs/figures/streamlit_health_priority_weights.png)

Using the displayed criterion scores and the exact weight fractions gives the same result shown in the app.

```text
(24.9 × 33/166) + (65.9 × 100/166) + (38.5 × 33/166) ≈ 52.3
```

![Al Muruj’s selected-neighborhood panel showing the 52.3 suitability score and three criterion scores](docs/figures/streamlit_al_muruj_health_priorities.png)

### Al Sawda

Al Sawda scores **1.6** in Education, **38.8** in Health, and **97.4** in Vegetation, with **31.8%** vegetation coverage. Its overall score is **45.9** with balanced priorities. Set the sliders to **33, 33, and 100** for weights of **19.9%, 19.9%, and 60.2%**. Its suitability rises to **66.7**.

![Vegetation lens with the NDVI overlay and Al Sawda’s outlined boundary](docs/figures/streamlit_ndvi_vegetation_overlay.png)

![Al Sawda’s selected-neighborhood panel showing 66.7 suitability and a vegetation score of 97.4](docs/figures/streamlit_al_sawda_vegetation_priorities.png)

### Al Faisaliyah

Al Faisaliyah scores **100.0** in Education, **82.3** in Health, and **43.4** in Vegetation. Its overall score is **75.2** with balanced priorities. Set the sliders to **100, 33, and 33** for weights of **60.2%, 19.9%, and 19.9%**. Its suitability rises to **85.2**.

![Al Faisaliyah’s selected-neighborhood panel showing 85.2 suitability and an education score of 100.0](docs/figures/streamlit_al_faisaliyah_education_priorities.png)

---

## Neighborhood Ranking and Comparison

The ranking shows the ten highest-scoring neighborhoods and the selected neighborhood’s position among all 97 zones. Select a ranked entry or use **Browse the complete ranking** to locate a neighborhood on the map. Each row reads from right to left with the rank, Arabic name, English name, and score.

Choose **Neighborhood A** and **Neighborhood B** to compare two neighborhoods side by side. The comparison shows their indicators, criterion scores, and overall suitability under the same priorities. **Methodology notes and limits** summarizes the indicators and fixed score classes.

Refreshing the page restores the analytical lens, neighborhood selections, and priorities from the URL. Map display preferences and the camera are retained in the same browser tab.

![Ranking under education-focused priorities and side-by-side comparison of Al Faisaliyah and Al Sawda](docs/figures/streamlit_rankings_and_comparison.png)

## Deployment and validation

Use Python 3.12, the pinned `requirements.txt`, and `app.py` as the Streamlit entry point. Install dependencies from the repository root. The included ArcGIS exports are retained unmodified and the web application does not require an ArcGIS installation.

Run the checks before publication:

```bash
python -m pip install -r requirements.txt
python -m pip check
python -m unittest discover -s tests -v
node --test tests/test_map_client.cjs
streamlit run app.py
```

The interactive map bundles Leaflet dependencies locally and uses external basemap imagery services; a final browser check is required after deployment.
