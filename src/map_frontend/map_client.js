/* Leaflet behavior shared by the four analytical lenses. */
const AbhaMap = (() => {
  function configureNavigation(map) {
    const container = map.getContainer();
    const touchLayout = window.matchMedia("(pointer: coarse), (max-width: 540px)");
    const updateTouch = () => {
      container.classList.toggle("abha-cooperative-touch", touchLayout.matches);
      if (touchLayout.matches) map.dragging.disable();
      else map.dragging.enable();
    };
    touchLayout.addEventListener("change", updateTouch);
    updateTouch();

    let wheelTotal = 0;
    let previousWheel = 0;
    container.addEventListener("wheel", event => {
      if ((!event.ctrlKey && !event.metaKey) || event.target.closest(".leaflet-control")) return;
      event.preventDefault();
      const now = performance.now();
      if (now - previousWheel > 160) wheelTotal = 0;
      previousWheel = now;
      wheelTotal += event.deltaY * (event.deltaMode === 1 ? 16 : 1);
      if (Math.abs(wheelTotal) < 34) return;
      const point = map.mouseEventToContainerPoint(event);
      map.setZoomAround(point, map.getZoom() - Math.sign(wheelTotal));
      wheelTotal = 0;
    }, {passive: false});
  }

  function spreadClusters(map) {
    const container = map.getContainer();
    let pending = 0;
    function place() {
      pending = 0;
      const badges = [...container.querySelectorAll(".abha-marker .abha-marker-badge")];
      const healthClusters = badges.filter(badge => badge.closest(".abha-cluster.abha-health"));
      for (const badge of healthClusters) badge.style.translate = "";
      if (!healthClusters.length || !container.querySelector(".abha-school")) return;

      const bounds = container.getBoundingClientRect();
      const reserved = badges.filter(badge => !healthClusters.includes(badge))
        .map(badge => badge.getBoundingClientRect());
      const candidates = [[0, 0]];
      for (let ring = 1; ring <= 5; ring++) {
        const x = ring * 24;
        const y = ring * 18;
        candidates.push([0, -y], [0, y], [-x, 0], [x, 0], [-x, -y], [x, -y], [-x, y], [x, y]);
      }
      for (const badge of healthClusters) {
        const rect = badge.getBoundingClientRect();
        const offset = candidates.find(([x, y]) => {
          if (rect.left + x < bounds.left || rect.right + x > bounds.right ||
              rect.top + y < bounds.top || rect.bottom + y > bounds.bottom) return false;
          return reserved.every(other =>
            rect.right + x + 2 <= other.left || rect.left + x - 2 >= other.right ||
            rect.bottom + y + 2 <= other.top || rect.top + y - 2 >= other.bottom
          );
        });
        if (offset && (offset[0] || offset[1])) {
          badge.style.translate = offset[0] + "px " + offset[1] + "px";
        }
        reserved.push(badge.getBoundingClientRect());
      }
    }
    const queue = () => {
      if (!pending) pending = requestAnimationFrame(place);
    };
    map.on("moveend zoomend layeradd layerremove resize", queue);
    return queue;
  }

  function connect(map, polygons, selectionPane, selectionColors) {
    const container = map.getContainer();
    container.setAttribute("role", "region");
    container.setAttribute("aria-label", "Abha neighborhood map");
    const legend = document.querySelector(".map-legend");
    const selection = L.layerGroup().addTo(map);
    const shapes = new Map();
    let view;
    let focusedPath;
    const origin = window.location.origin;

    function select(zone) {
      window.parent.postMessage({
        type: "abha:selection",
        selection: {selected_zone: zone, selection_timestamp: performance.timeOrigin + performance.now()}
      }, origin);
    }

    function setTabStop(path) {
      focusedPath?.setAttribute("tabindex", "-1");
      path.setAttribute("tabindex", "0");
      focusedPath = path;
    }

    function tooltip(properties, zone) {
      const table = document.createElement("table");
      const values = [
        ["الحي", properties.DISTRICTNAME_AR],
        ["Neighborhood", properties.DISTRICTNAME_EN],
        [view?.score_label ?? "Overall score", view?.readings[zone]?.[1] ?? ""]
      ];
      for (const [label, content] of values) {
        const row = table.insertRow();
        const heading = document.createElement("th");
        heading.textContent = label;
        row.append(heading);
        row.insertCell().textContent = content;
      }
      return table;
    }

    polygons.eachLayer(layer => {
      const properties = layer.feature.properties;
      const zone = properties.Zone_CODE;
      const path = layer.getElement();
      const regularStyle = {weight: .7, color: "#59564f", opacity: .78, fillOpacity: .82};
      layer.setStyle(regularStyle);
      shapes.set(zone, {layer, path});
      path.setAttribute("role", "button");
      path.setAttribute("aria-label", properties.DISTRICTNAME_AR + " — " +
        properties.DISTRICTNAME_EN + ", Zone " + zone);
      path.setAttribute("aria-pressed", "false");
      path.setAttribute("tabindex", "-1");
      if (!focusedPath) setTabStop(path);
      path.addEventListener("focus", () => {
        setTabStop(path);
        layer.openTooltip(layer.getBounds().getCenter());
      });
      path.addEventListener("blur", () => layer.closeTooltip());
      path.addEventListener("keydown", event => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          event.stopPropagation();
          select(zone);
        } else if (["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown"].includes(event.key)) {
          event.preventDefault();
          event.stopPropagation();
          const ordered = [...shapes.values()].filter(entry =>
            entry.path === path || map.getBounds().intersects(entry.layer.getBounds()));
          const direction = event.key === "ArrowRight" || event.key === "ArrowDown" ? 1 : -1;
          const index = ordered.findIndex(entry => entry.path === path);
          ordered[(index + direction + ordered.length) % ordered.length].path.focus({preventScroll: true});
        }
      });
      layer.bindTooltip(() => tooltip(properties, zone), {sticky: false});
      layer.on("mouseover", () => layer.setStyle({color: selectionColors[1], weight: 1.4}));
      layer.on("mouseout", () => layer.setStyle(regularStyle));
      layer.on("click", () => select(zone));
    });

    window.addEventListener("message", event => {
      if (event.source !== window.parent || event.origin !== origin || event.data?.type !== "abha:view") return;
      const next = event.data.view;
      const previous = view;
      view = next;
      if (next.lens !== previous?.lens) {
        legend.innerHTML = next.legend;
        map.fire("abha:lens", {lens: next.lens});
      }
      for (const [zone, [color, reading]] of Object.entries(next.readings)) {
        const shape = shapes.get(zone);
        if (color !== previous?.readings[zone]?.[0]) shape.layer.setStyle({fillColor: color});
        if (reading !== previous?.readings[zone]?.[1] && shape.layer.isTooltipOpen()) {
          shape.layer.setTooltipContent(() => tooltip(shape.layer.feature.properties, zone));
        }
      }
      if (next.selected_zone !== previous?.selected_zone) {
        selection.clearLayers();
        shapes.get(previous?.selected_zone)?.path.setAttribute("aria-pressed", "false");
        const shape = shapes.get(next.selected_zone);
        if (shape) {
          shape.path.setAttribute("aria-pressed", "true");
          selectionColors.forEach((color, i) => {
            L.geoJSON(shape.layer.feature, {
              pane: selectionPane, interactive: false, smoothFactor: .4,
              style: {fillOpacity: 0, color, weight: i === 0 ? 2.8 : 1.45, opacity: .9}
            }).addTo(selection);
          });
        }
      }
    });
    configureNavigation(map);
    window.parent.postMessage({type: "abha:ready"}, origin);
  }

  return {connect, spreadClusters};
})();
