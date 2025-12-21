const $ = (id) => document.getElementById(id);

function safeJson(obj) {
  return JSON.stringify(obj, null, 2);
}

function setError(msg) {
  const el = $("error");
  if (!msg) {
    el.style.display = "none";
    el.textContent = "";
    return;
  }
  el.style.display = "block";
  el.textContent = msg;
}

function setStatus(msg) {
  $("status").textContent = msg || "";
}

function renderSections(sections) {
  const root = $("sections");
  root.innerHTML = "";
  for (const s of sections || []) {
    const details = document.createElement("details");
    details.className = "sec";

    const summary = document.createElement("summary");
    const left = document.createElement("div");
    left.textContent = s.label || s.id || "Section";
    const right = document.createElement("div");
    right.className = "pill";
    right.textContent = s.type || "unknown";
    summary.appendChild(left);
    summary.appendChild(right);

    const body = document.createElement("div");
    body.className = "body";

    const grid = document.createElement("div");
    grid.className = "grid2";

    const pre1 = document.createElement("pre");
    pre1.className = "pre";
    pre1.textContent = safeJson({
      id: s.id,
      type: s.type,
      label: s.label,
      sourceUrl: s.sourceUrl,
      content: s.content,
      truncated: s.truncated,
    });

    const pre2 = document.createElement("pre");
    pre2.className = "pre";
    pre2.textContent = s.rawHtml || "";

    const htmlLabel = document.createElement("div");
    htmlLabel.className = "muted";
    htmlLabel.style.marginBottom = "6px";
    htmlLabel.textContent = "rawHtml";

    const jsonLabel = document.createElement("div");
    jsonLabel.className = "muted";
    jsonLabel.style.marginBottom = "6px";
    jsonLabel.textContent = "section JSON";

    const col1 = document.createElement("div");
    col1.appendChild(jsonLabel);
    col1.appendChild(pre1);

    const col2 = document.createElement("div");
    col2.appendChild(htmlLabel);
    col2.appendChild(pre2);

    grid.appendChild(col1);
    grid.appendChild(col2);
    body.appendChild(grid);

    details.appendChild(summary);
    details.appendChild(body);
    root.appendChild(details);
  }
}

function downloadJson(obj, filename = "scrape-result.json") {
  const blob = new Blob([safeJson(obj)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

async function scrape() {
  const url = $("url").value.trim();
  setError("");
  setStatus("Scraping…");
  $("scrapeBtn").disabled = true;
  $("downloadBtn").disabled = true;
  $("rawJson").textContent = "";
  $("meta").textContent = "";
  $("strategy").textContent = "";
  $("sections").innerHTML = "";

  try {
    const res = await fetch("/scrape", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url }),
    });
    const data = await res.json().catch(() => null);
    if (!res.ok) {
      throw new Error((data && safeJson(data)) || `HTTP ${res.status}`);
    }
    const result = data.result;
    $("rawJson").textContent = safeJson(data);
    $("downloadBtn").disabled = false;
    $("downloadBtn").onclick = () => downloadJson(data, "scrape-result.json");

    const m = result.meta || {};
    $("meta").textContent = `title: ${m.title || ""}\n` +
      `description: ${(m.description || "").slice(0, 180)}\n` +
      `language: ${m.language || ""}\n` +
      `canonical: ${m.canonical || "null"}\n` +
      `scrapedAt: ${result.scrapedAt || ""}\n` +
      `pages: ${(result.interactions && result.interactions.pages && result.interactions.pages.length) || 0}, ` +
      `scrolls: ${(result.interactions && result.interactions.scrolls) || 0}, ` +
      `clicks: ${(result.interactions && result.interactions.clicks && result.interactions.clicks.length) || 0}`;

    $("strategy").textContent = `strategy: ${result.strategy || "static"}`;

    if (result.errors && result.errors.length) {
      setError(result.errors.map((e) => `${e.phase}: ${e.message}`).join("\n"));
    }

    renderSections(result.sections || []);
    setStatus("Done.");
  } catch (e) {
    setError(String(e && e.message ? e.message : e));
    setStatus("Failed.");
  } finally {
    $("scrapeBtn").disabled = false;
  }
}

window.addEventListener("DOMContentLoaded", () => {
  $("scrapeBtn").addEventListener("click", scrape);
  $("url").addEventListener("keydown", (e) => {
    if (e.key === "Enter") scrape();
  });
  $("url").value = "https://en.wikipedia.org/wiki/Artificial_intelligence";
});


