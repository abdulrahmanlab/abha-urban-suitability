// Expanded extent covering Abha neighborhoods
var abhaAOI = ee.Geometry.Rectangle([
  42.05, 18.00,
  42.95, 18.70
]);

// Mask clouds and shadows using Sentinel-2 SCL
function maskS2Clouds(image) {
  var scl = image.select('SCL');

  var mask = scl.neq(3)
    .and(scl.neq(8))
    .and(scl.neq(9))
    .and(scl.neq(10))
    .and(scl.neq(11));

  return image
    .updateMask(mask)
    .divide(10000)
    .copyProperties(image, ['system:time_start']);
}

// Sentinel-2 imagery for Summer 2025
var sentinel = ee.ImageCollection(
  'COPERNICUS/S2_SR_HARMONIZED'
)
  .filterBounds(abhaAOI)
  .filterDate('2025-06-01', '2025-09-01')
  .filter(
    ee.Filter.lt('CLOUDY_PIXEL_PERCENTAGE', 20)
  )
  .map(maskS2Clouds);

// Median composite
var composite = sentinel
  .median()
  .clip(abhaAOI);

// NDVI = (NIR - Red) / (NIR + Red)
// B8 = Near Infrared
// B4 = Red
var ndvi = composite
  .normalizedDifference(['B8', 'B4'])
  .rename('NDVI');

// Vegetation threshold
var vegetation = ndvi.updateMask(
  ndvi.gte(0.25)
);

Map.centerObject(abhaAOI, 10);

Map.addLayer(
  ndvi,
  {
    min: -0.20,
    max: 0.80,
    palette: [
      'brown',
      'yellow',
      'lightgreen',
      'darkgreen'
    ]
  },
  'NDVI'
);

Map.addLayer(
  vegetation,
  {
    min: 0.25,
    max: 0.70,
    palette: [
      'lightgreen',
      'green',
      'darkgreen'
    ]
  },
  'Vegetation Only'
);

// Export raw NDVI
Export.image.toDrive({
  image: ndvi,
  description: 'Abha_NDVI_Summer_2025',
  fileNamePrefix: 'Abha_NDVI_Summer_2025',
  region: abhaAOI,
  scale: 10,
  crs: 'EPSG:32638',
  maxPixels: 1e13,
  fileFormat: 'GeoTIFF'
});