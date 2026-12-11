const siteRoot = new URL("../", self.location.href);
const runtimeRoot = new URL("runtime/", siteRoot).href;
let startup;

async function initialize() {
  importScripts(runtimeRoot + "pyodide.js");
  const py = await loadPyodide({ indexURL: runtimeRoot });
  const response = await fetch(new URL("engine.zip", siteRoot));
  if (!response.ok) throw new Error("Model indirilemedi.");
  py.unpackArchive(new Uint8Array(await response.arrayBuffer()), "zip", { extractDir: "/app" });
  await py.loadPackage("jinja2");
  py.runPython("import sys\nsys.path.insert(0, '/app')\nimport browser\nreport = None");
  return py;
}

async function prepare(py, data) {
  const inputs = { ...data, document: null, sources: [] };
  const files = [data.document, ...data.sources].filter(Boolean);
  const types = files.map(file => file.name.toLowerCase());
  if (types.some(name => name.endsWith(".pdf"))) await py.loadPackage("pymupdf");
  if (types.some(name => name.endsWith(".docx"))) {
    await py.loadPackage(["lxml", "typing-extensions", runtimeRoot + "python_docx-1.2.0-py3-none-any.whl"]);
  }
  const staged = [];
  try {
    for (const [index, file] of files.entries()) {
      const path = "/tmp/input-" + index;
      py.FS.writeFile(path, new Uint8Array(await file.arrayBuffer()));
      staged.push(path);
      const entry = { name: file.name, path };
      if (file === data.document) inputs.document = entry;
      else inputs.sources.push(entry);
    }
    py.globals.set("input_json", JSON.stringify(inputs));
    const failure = py.runPython([
      "report = None", "try:", "    report = browser.report_view(input_json)", "    failure = ''",
      "except ValueError as error:", "    failure = str(error)", "finally:", "    del input_json", "failure"
    ].join("\n"));
    if (failure) throw new Error(failure);
  } finally {
    for (const path of staged) py.FS.unlink(path);
  }
}

async function exportPdf(py) {
  await py.loadPackage(["pillow", "charset-normalizer", runtimeRoot + "reportlab-4.4.10-py3-none-any.whl"]);
  const path = py.runPython("browser.write_pdf(report)");
  try {
    return py.FS.readFile(path).buffer;
  } finally {
    py.FS.unlink(path);
  }
}

self.onmessage = async ({ data }) => {
  const { id, type, input } = data;
  const progress = text => self.postMessage({ id, progress: text });
  try {
    if (!startup) {
      progress("İlk kullanım için analiz modeli indiriliyor…");
      startup = initialize().catch(error => { startup = null; throw error; });
    }
    const py = await startup;
    if (input) {
      progress("Belge bu tarayıcıda inceleniyor…");
      await prepare(py, input);
    }
    if (type === "pdf") {
      progress("PDF hazırlanıyor…");
      const pdf = await exportPdf(py);
      self.postMessage({ id, pdf }, [pdf]);
    } else {
      self.postMessage({ id, html: py.runPython("browser.render_html(report)") });
    }
  } catch (error) {
    const message = error.name === "Error" && !error.message.includes("\n")
      ? error.message : "Analiz tamamlanamadı. Sayfayı yenileyip tekrar deneyin.";
    self.postMessage({ id, error: message });
  }
};
