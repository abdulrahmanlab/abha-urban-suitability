"""Display the ArcGIS distance raster without resampling its native 50 m grid."""

from branca.element import Template
from folium.map import Layer


class NativeHealthDistance(Layer):
    _template = Template("""
        {% macro script(this, kwargs) %}
        var {{ this.get_name() }} = (() => {
          const imageUrl = {{ this.image_url | tojson }};
          const grid = {{ this.grid | tojson }};
          const radians = Math.PI / 180;
          const flattening = 1 / 298.257223563;
          const e2 = flattening * (2 - flattening);
          const e4 = e2 ** 2;
          const e6 = e2 ** 3;
          const secondEccentricity = e2 / (1 - e2);
          const semimajor = 6378137;
          const scale = 0.9996;

          // Forward transverse Mercator for this raster's WGS 84 / UTM zone 38N.
          function projectionRow(latitude) {
            const sin = Math.sin(latitude);
            const cos = Math.cos(latitude);
            const tan = Math.tan(latitude);
            const t = tan ** 2;
            const c = secondEccentricity * cos ** 2;
            const radius = semimajor / Math.sqrt(1 - e2 * sin ** 2);
            const meridian = semimajor * (
              (1 - e2 / 4 - 3 * e4 / 64 - 5 * e6 / 256) * latitude
              - (3 * e2 / 8 + 3 * e4 / 32 + 45 * e6 / 1024) * Math.sin(2 * latitude)
              + (15 * e4 / 256 + 45 * e6 / 1024) * Math.sin(4 * latitude)
              - 35 * e6 / 3072 * Math.sin(6 * latitude)
            );
            return {
              cos, radius, meridian, tan,
              east3: (1 - t + c) / 6,
              east5: (5 - 18 * t + t ** 2 + 72 * c - 58 * secondEccentricity) / 120,
              north4: (5 - t + 9 * c + 4 * c ** 2) / 24,
              north6: (61 - 58 * t + t ** 2 + 600 * c - 330 * secondEccentricity) / 720
            };
          }

          function projectUtm(row, longitudeDelta, point) {
            const a = longitudeDelta * row.cos;
            const a2 = a * a;
            point[0] = 500000 + scale * row.radius * a * (1 + a2 * (row.east3 + a2 * row.east5));
            point[1] = scale * (row.meridian + row.radius * row.tan *
              a2 * (0.5 + a2 * (row.north4 + a2 * row.north6)));
          }

          let decodedSource;
          function loadSource() {
            decodedSource ??= new Promise((resolve, reject) => {
              const image = new Image();
              image.onload = () => {
                const canvas = document.createElement("canvas");
                canvas.width = image.naturalWidth;
                canvas.height = image.naturalHeight;
                const context = canvas.getContext("2d", {willReadFrequently: true});
                context.drawImage(image, 0, 0);
                const rgba = context.getImageData(0, 0, canvas.width, canvas.height).data;
                resolve({width: canvas.width, height: canvas.height, cells: new Uint32Array(rgba.buffer)});
              };
              image.onerror = () => reject(new Error("Health Distance Accumulation raster could not be decoded."));
              image.src = imageUrl;
            });
            return decodedSource;
          }

          const RasterGrid = L.GridLayer.extend({
            createTile(coords, done) {
              const tile = document.createElement("canvas");
              const size = this.getTileSize();
              const map = this._map;
              tile.width = size.x;
              tile.height = size.y;
              loadSource().then(({width, height, cells}) => {
                const context = tile.getContext("2d");
                const image = context.createImageData(size.x, size.y);
                const pixels = new Uint32Array(image.data.buffer);
                const x = coords.x * size.x + 0.5;
                const y = coords.y * size.y + 0.5;
                const longitudes = Float64Array.from({length: size.x}, (_, col) =>
                  (map.unproject(L.point(x + col, y), coords.z).lng - 45) * radians
                );
                const utm = [0, 0];
                for (let row = 0; row < size.y; row++) {
                  const lat = map.unproject(L.point(x, y + row), coords.z).lat;
                  const coefficients = projectionRow(lat * radians);
                  for (let col = 0; col < size.x; col++) {
                    projectUtm(coefficients, longitudes[col], utm);
                    // Select the cell containing the display pixel; NoData has alpha 0.
                    const nativeCol = Math.floor((utm[0] - grid.west) / grid.cell_size);
                    const nativeRow = Math.floor((grid.north - utm[1]) / grid.cell_size);
                    if (nativeCol >= 0 && nativeCol < width && nativeRow >= 0 && nativeRow < height) {
                      pixels[row * size.x + col] = cells[nativeRow * width + nativeCol];
                    }
                  }
                }
                context.putImageData(image, 0, 0);
                done(null, tile);
              }).catch(error => done(error, tile));
              return tile;
            }
          });
          return new RasterGrid({
            pane: {{ this.pane | tojson }},
            bounds: L.latLngBounds({{ this.bounds | tojson }}),
            noWrap: true,
            className: "abha-health-native-grid"
          });
        })();
        {% endmacro %}
    """)

    def __init__(self, image_url: str, display: dict, pane: str) -> None:
        super().__init__(name="Health distance accumulation", control=False, show=False)
        self._name = "NativeHealthDistance"
        self.image_url = image_url
        self.bounds = display["bounds"]
        self.grid = display["grid"]
        self.pane = pane
