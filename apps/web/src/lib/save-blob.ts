/**
 * Save a fetched file through a temporary link. The link has to be in the document (Firefox
 * ignores clicks on a detached link) and the object URL has to outlive the click: the browser
 * resolves it after `click()` returns, so revoking it at once cancels the download.
 */
export function saveBlob(blob: Blob, filename: string, revokeAfterMs = 10_000): void {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.rel = "noopener";
  a.style.display = "none";
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), revokeAfterMs);
}
