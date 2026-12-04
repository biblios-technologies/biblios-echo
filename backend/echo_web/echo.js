"use strict";
const $ = (id) => document.getElementById(id);
const element = (tag, text, className) => {
  const node = document.createElement(tag);
  if (text != null) node.textContent = text;
  if (className) node.className = className;
  return node;
};
const json = (body) => ({ method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
class ApiError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}
async function call(path, options = {}) {
  let response;
  try {
    response = await fetch(path, { ...options, cache: "no-store" });
  } catch {
    throw new Error("Couldn’t connect to Echo. Try again in a moment.");
  }
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    const message = typeof data?.detail === "string" ? data.detail : typeof data?.error === "string" ? data.error : "Echo couldn’t complete that request.";
    throw new ApiError(response.status, message);
  }
  return data || {};
}

const { searchParams } = new URL(location.href);
let demoMode = false;
let searchSerial = 0;
let pollTimer;
let polls = 0;
let staff = false;
const stageMap = {
  queued: ["Queued", 0],
  discovering: ["Checking source", 1],
  downloading: ["Fetching audio", 2],
  transcribing: ["Transcribing", 3],
  chunking: ["Chunking", 4],
  embedding: ["Embedding", 5],
  indexing: ["Indexing", 6],
  ready: ["Searchable", 7],
  failed: ["Failed", 0]
};
function formatTime(seconds) {
  const total = Math.floor(seconds);
  const hours = Math.floor(total / 3600);
  const minutes = Math.floor(total / 60) % 60;
  const secondsText = String(total % 60).padStart(2, "0");
  return hours ? [hours, String(minutes).padStart(2, "0"), secondsText].join(":") : minutes + ":" + secondsText;
}
function timestampLink(source, seconds) {
  try {
    const url = new URL(source);
    if (url.protocol !== "https:" || url.port || url.username || url.password) return null;
    let id;
    if (url.hostname === "youtu.be" && /^\/[\w-]{11}\/?$/.test(url.pathname)) {
      id = url.pathname.split("/")[1];
    } else if (["youtube.com", "www.youtube.com", "m.youtube.com"].includes(url.hostname) && url.pathname === "/watch") {
      id = url.searchParams.get("v");
    }
    if (!/^[\w-]{11}$/.test(id || "")) return null;
    const watch = new URL("https://www.youtube.com/watch");
    watch.searchParams.set("v", id);
    if (seconds != null) watch.searchParams.set("t", String(Math.floor(seconds)));
    return watch.href;
  } catch {
    return null;
  }
}
function renderCard(result, index) {
  const card = element("article", null, "card");
  const top = element("div", null, "card-head");
  const rank = element("span", "MATCH " + String(index + 1).padStart(2, "0"), "rank");
  const seconds = result.start_time_seconds;
  const hasTime = typeof seconds === "number" && Number.isFinite(seconds) && seconds >= 0;
  top.append(rank);
  if (hasTime) top.append(element("span", formatTime(seconds), "stamp"));
  card.append(top, element("h3", result.title || "Untitled sermon"));
  if (result.speaker) card.append(element("p", result.speaker, "speaker"));
  if (result.text) card.append(element("blockquote", result.text));
  const url = timestampLink(result.source_url, hasTime ? seconds : null);
  if (url) {
    const watch = element("a", hasTime ? "Watch from " + formatTime(seconds) + " ↗" : "Watch sermon ↗");
    watch.href = url;
    watch.target = "_blank";
    watch.rel = "noopener noreferrer";
    card.append(watch);
  } else {
    card.append(element("span", demoMode ? "Sample excerpt · no recording linked" : "No source video linked", "source-muted"));
  }
  return card;
}
async function search(query, scroll = true) {
  const latest = ++searchSerial;
  $("how").hidden = true;
  $("results").replaceChildren();
  $("results").setAttribute("aria-busy", "true");
  $("answer").hidden = true;
  $("catalog-label").textContent = "SERMON SEARCH";
  $("catalog-heading").textContent = "Matches for “" + query + "”";
  $("search-state").textContent = "Searching…";
  $("search-button").disabled = true;
  if (scroll) $("catalog").scrollIntoView({ block: "nearest" });
  try {
    const data = await call("/api/search", json({ query }));
    if (latest !== searchSerial) return;
    const results = Array.isArray(data.results) ? data.results.filter(v => v && typeof v === "object") : [];
    $("search-state").textContent = results.length ? results.length + (results.length === 1 ? " match" : " matches") : "No matching excerpts";
    if (results.length && typeof data.answer === "string" && data.answer.trim()) {
      $("answer").textContent = data.answer;
      $("answer").hidden = false;
    }
    if (results.length) $("results").replaceChildren(...results.map(renderCard));
    else {
      const item = element("div", null, "card");
      item.append(element("h3", "Try a shorter search."), element("p", "Try a Scripture reference or a few words you remember. If the sermon was just added, check whether processing is complete in the staff studio."));
      $("results").replaceChildren(item);
    }
  } catch (err) {
    if (latest === searchSerial) $("search-state").textContent = err.message;
  } finally {
    if (latest === searchSerial) {
      $("search-button").disabled = false;
      $("results").setAttribute("aria-busy", "false");
    }
  }
}
$("search-form").addEventListener("submit", (e) => {
  e.preventDefault();
  const query = $("query").value.trim();
  if (query) search(query);
});
for (const button of document.querySelectorAll("[data-query]")) button.addEventListener("click", () => {
  $("query").value = button.dataset.query;
  search(button.dataset.query);
});

function studioStatus(message) { $("studio-message").textContent = message; }
function setStaff(authenticated) {
  staff = authenticated;
  $("login").hidden = staff;
  $("workspace").hidden = !staff;
  clearTimeout(pollTimer);
  polls++;
  if (staff && $("studio").open) loadJobs();
  if (!staff) $("jobs").replaceChildren();
}
function jobCard(job) {
  const item = element("li", null, "job");
  const head = element("div", null, "job-head");
  const [label, stage] = stageMap[job.status] || ["Processing", 0];
  const badge = element("span", label, "job-state");
  badge.dataset.state = job.status;
  head.append(element("strong", job.title || "Untitled sermon"), badge);
  item.append(head);
  if (job.status !== "failed") {
    const progress = element("progress");
    progress.max = 7;
    progress.value = stage;
    progress.setAttribute("aria-label", "Pipeline progress for " + (job.title || "sermon"));
    item.append(progress);
  }
  if (job.detail) item.append(element("p", job.detail));
  return item;
}
async function loadJobs() {
  if (!staff || !$("studio").open) return;
  clearTimeout(pollTimer);
  const seq = ++polls;
  try {
    const data = await call("/api/jobs");
    if (seq !== polls || !staff || !$("studio").open) return;
    const jobs = Array.isArray(data.jobs) ? data.jobs.filter(j => j && typeof j === "object") : [];
    $("jobs").replaceChildren(...jobs.map(jobCard));
    $("jobs-state").textContent = jobs.length ? "" : "No jobs yet. Add a sermon to see it here.";
  } catch (err) {
    if (seq !== polls) return;
    if (err.status === 401 || err.status === 403) {
      setStaff(false);
      studioStatus("Your session ended. Sign in to see the processing queue.");
      return;
    }
    $("jobs-state").textContent = err.message;
  }
  if (seq === polls && staff && $("studio").open) pollTimer = setTimeout(loadJobs, 1800);
}
$("open-studio").addEventListener("click", async () => {
  $("studio").showModal();
  studioStatus("Checking your session…");
  $("login").hidden = true;
  $("workspace").hidden = true;
  try {
    const session = await call("/api/session");
    if (!$("studio").open) return;
    setStaff(session.authenticated === true);
    studioStatus(session.configured === false ? "Staff sign-in has not been configured on this server." : "");
    if (!staff) $("password").focus();
  } catch (err) {
    if (!$("studio").open) return;
    setStaff(false);
    studioStatus(err.message);
  }
});
$("studio").addEventListener("close", () => { clearTimeout(pollTimer); polls++; });
$("login").addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = $("login").querySelector("button");
  button.disabled = true;
  studioStatus("Signing in…");
  try {
    await call("/api/login", json({ password: $("password").value }));
    $("password").value = "";
    setStaff(true);
    studioStatus("");
    $("import").elements.title.focus();
  } catch (err) {
    studioStatus(err.message);
  } finally {
    button.disabled = false;
  }
});
$("logout").addEventListener("click", async () => {
  $("logout").disabled = true;
  try {
    await call("/api/logout", json({}));
    setStaff(false);
    studioStatus("Signed out.");
    $("password").focus();
  } catch (err) {
    studioStatus(err.message);
  } finally {
    $("logout").disabled = false;
  }
});
async function submitJob(path, payload, button, form) {
  button.disabled = true;
  studioStatus(path === "/api/import" ? "Uploading media…" : "Starting sample…");
  try {
    await call(path, payload);
    if (form) form.reset();
    studioStatus(path === "/api/import" ? "Sermon added to the processing queue." : "Sample added to the processing queue.");
    loadJobs();
  } catch (err) {
    studioStatus(err.message);
    if (err.status === 401 || err.status === 403) setStaff(false);
  } finally {
    button.disabled = false;
  }
}
$("import").addEventListener("submit", (event) => {
  event.preventDefault();
  const form = $("import");
  if (form.elements.media.files[0]?.size > 64 * 1024 * 1024) {
    studioStatus("That file is over the 64 MiB upload limit. Export the audio only and try again.");
    return;
  }
  submitJob("/api/import", { method: "POST", body: new FormData(form) }, form.querySelector('[type="submit"]'), form);
});
$("demo-job").addEventListener("click", () => submitJob("/api/demo", json({}), $("demo-job")));

(async () => {
  try {
    const brand = await call("/api/brand");
    const name = typeof brand.name === "string" && brand.name.trim() ? brand.name : "Biblios Echo";
    document.title = name;
    $("brand").textContent = name;
    $("footer-brand").textContent = name;
    $("open-studio").setAttribute("aria-label", name + " staff studio");
    if (brand.church && typeof brand.church === "string") $("open-studio").title = "Staff access for " + brand.church;
    demoMode = brand.demo === true;
    $("sandbox").hidden = !demoMode;
    $("demo-job").hidden = !demoMode;
  } catch { /* Keep the initial demo branding if the server isn't ready. */ }
  const fromLink = searchParams.get("q")?.trim().slice(0, 300);
  if (fromLink) { $("query").value = fromLink; search(fromLink, false); }
})();
