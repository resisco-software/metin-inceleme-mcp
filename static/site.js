const form = document.getElementById("upload-form");
let worker, pending, serial = 0;

function run(type, input, onProgress) {
  if (!worker) {
    worker = new Worker(new URL("./static/worker.js", document.baseURI));
    worker.onmessage = ({ data }) => {
      if (!pending || pending.id !== data.id) return;
      if (data.progress) {
        pending.onProgress(data.progress);
        return;
      }
      const task = pending;
      pending = null;
      if (data.error) task.reject(new Error(data.error));
      else task.resolve(data);
    };
    worker.onerror = () => {
      worker.terminate();
      worker = null;
      pending?.reject(new Error("Analiz motoru açılamadı. Sayfayı yenileyip tekrar deneyin."));
      pending = null;
    };
  }
  return new Promise((resolve, reject) => {
    pending = { id: ++serial, resolve, reject, onProgress };
    worker.postMessage({ id: pending.id, type, input });
  });
}

function download(bytes, filename) {
  const url = URL.createObjectURL(new Blob([bytes], { type: "application/pdf" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = "metin-incelemesi-" + filename.replace(/\.[^.]+$/, "") + ".pdf";
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 60000);
}

function showReport(html, filename) {
  const page = new DOMParser().parseFromString(html, "text/html");
  const report = page.querySelector("main");
  document.querySelector("main").replaceWith(report);
  document.title = page.title;
  const pdfButton = report.querySelector("[data-report-download]");
  pdfButton.hidden = false;
  pdfButton.addEventListener("click", async () => {
    const error = report.querySelector("[data-pdf-error]");
    error.hidden = true;
    pdfButton.disabled = true;
    pdfButton.textContent = "PDF hazırlanıyor…";
    try {
      const result = await run("pdf", null, () => {});
      download(result.pdf, filename);
    } catch {
      error.hidden = false;
    } finally {
      pdfButton.disabled = false;
      pdfButton.textContent = "PDF indir";
    }
  });
  window.scrollTo(0, 0);
  const heading = report.querySelector("h1");
  heading.tabIndex = -1;
  heading.focus({ preventScroll: true });
}

if (form) {
  const error = document.getElementById("upload-error");
  const status = document.getElementById("analysis-status");
  const sizeError = error.textContent;
  form.addEventListener("input", () => { error.hidden = true; });
  form.addEventListener("submit", async event => {
    event.preventDefault();
    if (form.getAttribute("aria-busy") === "true") return;
    error.hidden = true;
    const fields = form.elements;
    const input = {
      body: fields.body.value, reference: fields.reference.value, language: fields.language.value,
      document: fields.document.files[0] || null, sources: Array.from(fields.sources.files),
      exampleSource: fields.example_source.checked
    };
    const buttons = Array.from(form.querySelectorAll("[type=submit]"));
    try {
      if (Boolean(input.body.trim()) === Boolean(input.document)) {
        throw new Error("İncelenecek metni yapıştırın veya bir belge seçin.");
      }
      if (input.sources.length > 8) throw new Error("En fazla sekiz kaynak dosyası seçin.");
      const files = [input.document, ...input.sources].filter(Boolean);
      if (files.some(file => file.size > 8 * 1024 * 1024)) throw new Error("Her dosya en fazla 8 MB olabilir.");
      const total = files.reduce((sum, f) => sum + f.size, 0) + new Blob([input.body, input.reference]).size;
      if (total > Number(form.dataset.uploadLimit)) throw new Error(sizeError);
      form.setAttribute("aria-busy", "true");
      buttons.forEach(button => { button.disabled = true; });
      status.textContent = "Analiz hazırlanıyor…";
      const result = await run(event.submitter?.value === "pdf" ? "pdf" : "html", input,
        message => { status.textContent = message; });
      const filename = input.document?.name || "belge";
      if (result.html) showReport(result.html, filename);
      else download(result.pdf, filename);
    } catch (failure) {
      error.textContent = failure.message;
      error.hidden = false;
    } finally {
      form.removeAttribute("aria-busy");
      buttons.forEach(button => { button.disabled = false; });
      status.textContent = "";
    }
  });
}

document.addEventListener("click", async event => {
  if (event.target.closest("[data-print-report]")) window.print();
  if (!event.target.closest("[data-share-site]")) return;
  const status = document.querySelector("[data-share-status]");
  const url = new URL("./", location.href).href;
  try {
    if (navigator.share) await navigator.share({ title: "Metin İncelemesi", url });
    else {
      await navigator.clipboard.writeText(url);
      status.textContent = "Bağlantı kopyalandı.";
    }
  } catch (error) {
    if (error.name !== "AbortError") status.textContent = url;
  }
});
