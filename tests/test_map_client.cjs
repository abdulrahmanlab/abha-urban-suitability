const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const frontend = path.join(__dirname, "..", "src", "map_frontend");

test("colliding school and health counts are separated without moving individual points", () => {
  function badge(x, y, kind, count) {
    return {
      style: {translate: ""}, count,
      closest: () => kind === "health-cluster",
      getBoundingClientRect() {
        const [dx, dy] = this.style.translate.split(" ").map(parseFloat);
        const left = x + (dx || 0), top = y + (dy || 0);
        return {left, top, right: left + 29, bottom: top + 15};
      }
    };
  }
  const school = badge(105, 112, "school-cluster", 194);
  const health = badge(106, 113, "health-cluster", 51);
  const point = badge(202, 110, "health-point", 1);
  let visibleBadges = [school, health, point];
  const frames = [];
  const context = {
    requestAnimationFrame(action) { frames.push(action); return frames.length; }
  };
  const code = fs.readFileSync(path.join(frontend, "map_client.js"), "utf8");
  const client = vm.runInNewContext(code + "\nAbhaMap;", context);
  const container = {
    querySelectorAll: () => visibleBadges,
    querySelector: () => visibleBadges.includes(school) ? school : null,
    getBoundingClientRect: () => ({left: 0, top: 0, right: 340, bottom: 440})
  };
  const queue = client.spreadClusters({getContainer: () => container, on() {}});
  queue();
  queue();
  assert.equal(frames.length, 1);
  frames.shift()();
  const a = school.getBoundingClientRect(), b = health.getBoundingClientRect();
  assert.ok(a.bottom < b.top || b.bottom < a.top || a.right < b.left || b.right < a.left);
  assert.equal(school.count, 194);
  assert.equal(health.count, 51);
  assert.equal(point.style.translate, "");
  visibleBadges = [health, point];
  queue();
  frames.shift()();
  assert.equal(health.style.translate, "");
});

test("analysis updates reuse the same map iframe and bridge the selected zone", () => {
  const hostMessages = [], mapMessages = [], navigations = [];
  const host = {innerWidth: 390, innerHeight: 844, postMessage: message => hostMessages.push(message)};
  const map = {postMessage: message => mapMessages.push(message)};
  const frame = {
    style: {}, contentWindow: map,
    set src(url) { navigations.push(url); }
  };
  const origin = "http://localhost:8540";
  const listeners = {};
  const window = {
    parent: host, location: {origin},
    addEventListener(type, callback) { listeners[type] = callback; }
  };
  const html = fs.readFileSync(path.join(frontend, "index.html"), "utf8");
  vm.runInNewContext(html.match(/<script>([\s\S]+)<\/script>/)[1], {
    window, document: {querySelector: () => frame}, URL
  });
  const send = (source, data, from = origin) => listeners.message({source, data, origin: from});
  const render = view => send(host, {
    type: "streamlit:render", args: {document_url: "/media/map.html", view}
  });
  render({lens: "overall", selected_zone: null});
  assert.equal(frame.style.height, "455px");
  assert.equal(mapMessages.length, 0);
  send(map, {type: "abha:ready"});
  render({lens: "health", selected_zone: "3"});
  render({lens: "health", selected_zone: "3"});
  assert.deepEqual(navigations, [origin + "/media/map.html"]);
  assert.equal(mapMessages.length, 2);
  assert.equal(mapMessages[1].view.selected_zone, "3");
  const selection = {selected_zone: "14", selection_timestamp: 123.5};
  send(map, {type: "abha:selection", selection}, "https://unrelated.test");
  assert.equal(hostMessages.filter(({type}) => type === "streamlit:setComponentValue").length, 0);
  send(map, {type: "abha:selection", selection});
  assert.equal(hostMessages.at(-1).type, "streamlit:setComponentValue");
  assert.equal(hostMessages.at(-1).value.selected_zone, "14");
  host.innerWidth = 1280;
  listeners.resize();
  assert.equal(frame.style.height, "690px");
});


test("map media resolves relative to the app mount on Streamlit Cloud and custom paths", () => {
  const html = fs.readFileSync(path.join(frontend, "index.html"), "utf8");
  const script = html.match(/<script>([\s\S]+)<\/script>/)[1];
  for (const prefix of ["", "/~/+", "/custom/app"]) {
    const origin = "https://example.streamlit.app";
    const host = {innerWidth: 1280, innerHeight: 900, postMessage() {}};
    const listeners = {};
    const navigations = [];
    const frame = {style: {}, contentWindow: {}, set src(value) { navigations.push(value); }};
    const window = {parent: host, location: {origin, pathname: prefix + "/component/src.map_view.abha_map/index.html"},
      addEventListener(type, callback) { listeners[type] = callback; }};
    vm.runInNewContext(script, {window, document: {querySelector: () => frame}, URL});
    const render = document_url => listeners.message({origin, source: host, data: {
      type: "streamlit:render", args: {document_url, view: {lens: "overall"}}
    }});
    render("/media/map.html");
    assert.deepEqual(navigations, [origin + prefix + "/media/map.html"]);
    render("https://external.example/media/map.html");
    assert.equal(navigations.length, 1);
  }
});
